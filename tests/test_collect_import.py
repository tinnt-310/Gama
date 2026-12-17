"""Scope regressions: a raw import cannot redefine physical/scientific contracts."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ranr.gama import collect_import as gate
from ranr.gama.evidence import validate_compatibility_sources
from ranr.gama.headless import provenance


class ScopedRawSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.current = provenance()
        data = Path(os.environ.get('RANR_DATA_ROOT', gate.ROOT/'results/raw'))
        roots = json.loads((data/'ranr-v12-unified-20261209/TRUSTED_IMPORT_INPUTS.json').read_text())
        # Recorded paths are historical Vinuni locations; resolve them in the local data root.
        recorded = Path(roots['robot_manifest']['path'])
        local = data/'legacy'/recorded.relative_to('/home/tinnt/Vinuni/research')
        cls.baseline = json.loads(local.read_text())['source']
        cls.actual_successor = cls.current
        # The old optional-hook contract is tested with a supported synthetic
        # projection; actual changed physics must be rejected separately.
        cls.current = copy.deepcopy(cls.baseline)
        for name in ('src/ranr/gama/evidence.py','src/ranr/gama/collect_import.py'):
            cls.current['orchestrator'][name] = cls.actual_successor['orchestrator'][name]


    def test_new_physical_source_is_not_import_equivalent(self):
        with self.assertRaises(ValueError):
            gate.verify_target(self.actual_successor, self.baseline)

    def test_only_optional_gate_projection_is_accepted(self):
        gate.verify_target(self.current, self.baseline)

    def test_input_and_clock_contract_mutations_rejected(self):
        for category in ('configuration_fixtures','gaml','gis','gama_config','dependencies'):
            with self.subTest(category=category):
                changed = copy.deepcopy(self.current)
                changed[category] = {'changed':True}
                with self.assertRaises(ValueError):
                    gate.verify_target(changed, self.baseline)

    def test_kernel_mutation_rejected(self):
        changed = copy.deepcopy(self.current)
        changed['native_kernel']['sha256'] = 'changed'
        with self.assertRaisesRegex(ValueError,'kernel content'):
            gate.verify_target(changed, self.baseline)

    def test_optimizer_or_ledger_change_cannot_hide_in_gate(self):
        for name in ('training.py','contracts.py','infrastructure.py','headless.py'):
            with self.subTest(name=name):
                changed = copy.deepcopy(self.current)
                changed['orchestrator']['src/ranr/gama/'+name] = 'changed'
                with self.assertRaisesRegex(ValueError,'orchestration delta'):
                    gate.verify_target(changed, self.baseline)

    def test_validation_removal_is_rejected_even_with_exact_hook(self):
        code = (gate.ROOT/'src/ranr/gama/evidence.py').read_text()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root/'src/ranr/gama/evidence.py'
            path.parent.mkdir(parents=True)
            path.write_text(code.replace('    validate_charging_files(folder)\n',''))
            with patch.object(gate,'ROOT',root):
                with self.assertRaisesRegex(ValueError,'Ordinary validation'):
                    gate.verify_target(self.current, self.baseline)

    def test_unreviewed_evidence_root_rejected(self):
        with self.assertRaisesRegex(ValueError,'Complete anchored'):
            gate.verify_inputs({})
        records = {k:dict(path='unused',sha256='changed') for k in gate.TRUSTED}
        with self.assertRaisesRegex(ValueError,'Unreviewed evidence root'):
            gate.verify_inputs(records)

    def test_legacy_generic_physics_rule_stays_strict(self):
        old = {'gaml':{'models/ranr/Runtime.gaml':'old'}}
        new = {'gaml':{'models/ranr/Runtime.gaml':'new'}}
        with self.assertRaisesRegex(ValueError,'Physical GAML changed'):
            validate_compatibility_sources(old,new,{})


if __name__ == '__main__':
    unittest.main()
