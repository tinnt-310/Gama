"""A new grant must never read consumption from the historical account."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('monitor',Path(__file__).resolve().parents[1]/'scripts/ranr-status.py')
monitor=importlib.util.module_from_spec(spec);spec.loader.exec_module(monitor)


class GrantMonitorTests(unittest.TestCase):
    def test_explicit_new_clock_wins_over_old_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            grant=Path(tmp)/'new-account/training_time.json'
            self.assertEqual(monitor.budget_journal_path(root,{'budget_journal':str(grant)},{}),grant)

    def test_contract_clock_used_before_status_publishes_it(self):
        root=Path('/temporary/test')
        self.assertEqual(monitor.budget_journal_path(root,{},dict(grant_continuation={'budget_folder':str(root/'new')})),root/'new/training_time.json')
        self.assertEqual(monitor.budget_journal_path(root,{},{}),root/'execution/budget/training_time.json')

    def test_remaining_time_uses_only_new_grant_consumption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            new=root/'new/training_time.json';old=root/'execution/budget/training_time.json'
            contract=root/'contract.json';grant=root/'grant.json'
            mapping={root/'EXPLORATORY_TRAINING_STATUS.json':dict(status='RUNNING',execution_contract={'path':str(contract)},budget_journal=str(new)),
                contract:dict(authority_path=str(grant),resources={'JVMs':1}),
                grant:dict(starts_at=900,deadline_epoch=50000,allowance_seconds=43200),
                new:dict(consumed_seconds=100,active=False),old:dict(consumed_seconds=28306,active=False)}
            with patch.object(monitor,'read',side_effect=lambda p:mapping.get(Path(p))),patch.object(monitor.time,'time',return_value=1000),patch.object(monitor,'service_info',return_value={'unavailable':True}):
                data=monitor.snapshot(root,include_checkpoint=False)
            self.assertEqual(data['remaining_seconds'],43100)
            self.assertEqual(data['consumed_seconds'],100)
            self.assertEqual(data['maximum_native_JVMs'],1)
            self.assertEqual(mapping[old]['consumed_seconds'],28306)


if __name__=='__main__':unittest.main()
