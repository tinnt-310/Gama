"""Adversarial checks for the read-only pending-generation verifier."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

import numpy as np

spec = importlib.util.spec_from_file_location('resume_audit', Path(__file__).resolve().parents[1] / 'scripts/ranr_resume_audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class ResumeGuards(unittest.TestCase):
    def test_unknown_failure_is_not_retried(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'Unexplained'):
                audit.recovery_action(Path(tmp) / 'burst', dict(status='failed', error_type='ValueError'))

    def test_running_manifest_cannot_be_assumed_controlled_interruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'Unexplained'):
                audit.recovery_action(Path(tmp) / 'burst', dict(status='running'))

    def test_exhausted_partials_cannot_be_restarted(self):
        with tempfile.TemporaryDirectory() as tmp:
            archives = Path(tmp) / '_incomplete'
            archives.mkdir()
            for i in range(2):
                (archives / f'burst_{i}').mkdir()
            with self.assertRaisesRegex(ValueError, 'limit'):
                audit.recovery_action(Path(tmp) / 'burst', dict(status='failed', error_type='InterruptedError'))

    def test_sealed_reuse_survives_prior_partial_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            archives = Path(tmp) / '_incomplete'
            archives.mkdir()
            for i in range(2):
                (archives / f'burst_{i}').mkdir()
            self.assertEqual(audit.recovery_action(Path(tmp) / 'burst', dict(status='complete')), 'REUSE_AFTER_STRICT_F04')

    def test_audit_does_not_archive_interrupted_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'burst'
            folder.mkdir()
            (folder / 'manifest.json').write_text('original')
            action = audit.recovery_action(folder, dict(status='failed', error_type='InterruptedError'))
            self.assertIn('NEW_GRANT', action)
            self.assertEqual((folder / 'manifest.json').read_text(), 'original')
            self.assertFalse((Path(tmp) / '_incomplete').exists())

    def test_artifact_traversal_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'escapes'):
                audit.safe_artifact(Path(tmp) / 'burst', '../metrics.json')

    def test_artifact_symlink_escape_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'burst'
            folder.mkdir()
            (Path(tmp) / 'external').write_text('secret')
            (folder / 'metrics.json').symlink_to(Path(tmp) / 'external')
            with self.assertRaisesRegex(ValueError, 'escapes'):
                audit.safe_artifact(folder, 'metrics.json')

    def test_rng_position_change_detected(self):
        rng = np.random.RandomState(41001)
        before = rng.get_state()
        rng.normal()
        self.assertFalse(audit.same_rng(before, rng.get_state()))

    def test_journal_tuple_encoding_not_false_identity_change(self):
        self.assertTrue(audit.same_identity({'design': [('burst', 11003)]}, {'design': [['burst', 11003]]}))
        self.assertFalse(audit.same_identity({'design': [('burst', 11003)]}, {'design': [['burst', 21003]]}))

    def test_nan_identity_cannot_be_certified(self):
        with self.assertRaises(ValueError):
            audit.same_identity({'budget': float('nan')}, {'budget': float('nan')})


if __name__ == '__main__':
    unittest.main()
