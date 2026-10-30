"""Engineering-only mode and stale-receipt checks; no GAMA or training."""
from pathlib import Path
import copy
import unittest
from unittest.mock import patch
import mc_supervisor as supervisor


class SupervisorGuards(unittest.TestCase):
    def test_fresh_inputs_use_run(self):
        self.assertEqual(supervisor.choose_mode(dict(status='running'),False),'run')

    def test_existing_inputs_use_resume(self):
        self.assertEqual(supervisor.choose_mode(dict(status='running'),True),'resume')

    def test_failed_state_cannot_retry(self):
        for state in ('failed','blocked','complete','budget_limited'):
            with self.subTest(state=state),self.assertRaises(ValueError):
                supervisor.choose_mode(dict(status=state),True)

    def test_stale_script_receipt_rejected(self):
        c=supervisor.c
        proof=dict(passed=True,native_acceptance=False,source=c.provenance(),script_sha256='stale')
        with patch.object(c,'load',return_value=proof),self.assertRaises(ValueError):supervisor.receipt()

    def test_wrong_source_receipt_rejected(self):
        c=supervisor.c
        proof=dict(passed=True,native_acceptance=False,source={'old':True},script_sha256=c.digest(Path(supervisor.__file__)))
        with patch.object(c,'load',return_value=proof),self.assertRaises(ValueError):supervisor.receipt()

    def test_receipt_never_claims_native_acceptance(self):
        c=supervisor.c
        proof=dict(passed=True,native_acceptance=True,source=c.provenance(),script_sha256=c.digest(Path(supervisor.__file__)))
        with patch.object(c,'load',return_value=proof),self.assertRaises(ValueError):supervisor.receipt()
