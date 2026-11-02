"""Synthetic engineering tests; never invokes GAMA or creates fitness evidence."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ranr.gama import headless as h, monitoring as m, native_kernel as k
from ranr.gama import kernel_transition as kt


class PhysicalTimeoutEngineering(unittest.TestCase):
    def temporary(self):
        return tempfile.TemporaryDirectory(dir=os.environ['RECOVERY_TEST_OUTPUT'])

    def progress(self, folder, **changes):
        data=dict(schema=1,phase='request_complete',cycle=0,simulated_minutes=0.0,
                  step_seconds=1.0,completed_requests=43,queue_calls=704,scenario_generations=32)
        data.update(changes)
        (folder/'native_progress.json').write_text(json.dumps(data))
        return data

    def test_request_work_at_minute_zero_is_not_simulation_clock_advance(self):
        with self.temporary() as temp:
            folder=Path(temp);self.progress(folder)
            self.assertEqual(h.last_simulation_minute(folder),0.0)
            self.assertEqual(h.native_progress(folder)['completed_requests'],43)

    def test_partial_invalid_or_nonfinite_native_progress_is_rejected(self):
        with self.temporary() as temp:
            folder=Path(temp)
            (folder/'native_progress.json').write_text('{"phase":')
            self.assertIsNone(h.native_progress(folder))
            for bad in [dict(cycle=True),dict(queue_calls=-1),dict(simulated_minutes=float('nan')),
                        dict(phase='MODEL_PASS'),dict(schema=99)]:
                self.progress(folder,**bad)
                self.assertIsNone(h.native_progress(folder))

    def test_existing_csv_progress_and_partial_final_line_are_preserved(self):
        with self.temporary() as temp:
            folder=Path(temp);self.progress(folder)
            (folder/'population_population.csv').write_text('time_min,n\n2.5,4700\n9.0,')
            self.assertEqual(h.last_simulation_minute(folder),2.5)

    def test_default_no_stall_mode_still_records_telemetry(self):
        with self.temporary() as temp:
            folder=Path(temp);data=self.progress(folder);log=folder/'launch.log';log.touch()
            class Process:
                pid=123456;args=['synthetic-owned-fixture']
                def wait(self,timeout):return 0
            with patch.object(m,'process_group',return_value=[]):
                self.assertEqual(m.wait_for_gama(Process(),log,5,{}),0)
            heartbeat=json.loads((folder/'heartbeat.json').read_text())
            self.assertEqual(heartbeat['native_progress'],data)
            self.assertFalse(heartbeat['stall_watchdog_enabled'])
            self.assertEqual(heartbeat['wall_limit_seconds'],5)

    def test_default_wall_timeout_keeps_allowance_and_diagnoses(self):
        with self.temporary() as temp:
            folder=Path(temp);log=folder/'launch.log';log.touch()
            class Process:
                pid=123456;args=['synthetic-owned-fixture']
                def wait(self,timeout):raise subprocess.TimeoutExpired(self.args,timeout)
            with patch.object(m.time,'monotonic',side_effect=[0.,0.,1.]), \
                 patch.object(m,'process_group',return_value=[]), \
                 patch.object(m,'diagnose',return_value=folder) as diagnose:
                with self.assertRaises(subprocess.TimeoutExpired) as error:
                    m.wait_for_gama(Process(),log,.5,{})
                self.assertEqual(error.exception.timeout,.5)
                diagnose.assert_called_once_with(folder,123456,'wall timeout; bounded allowance unchanged')

    def make_kernel(self, folder):
        source=folder/'source';build=folder/'kernel';(source/'scripts/java').mkdir(parents=True)
        (build/'classes').mkdir(parents=True)
        files=[source/'scripts/java/RanrKernel.java',source/'scripts/java/RanrGamlAdditions.java',
               build/'ranrkernel.jar',build/'MANIFEST.MF',build/'classes/plugin.xml']
        for path in files:path.write_bytes(path.name.encode())
        proof=dict(artifacts=[dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for path in files])
        (build/'build.json').write_text(json.dumps(proof))
        return source,build

    def test_native_bundle_hash_drift_rejected(self):
        with self.temporary() as temp:
            source,build=self.make_kernel(Path(temp))
            with patch.object(k,'ROOT',source), patch.dict(os.environ,{},clear=False):
                os.environ.pop('RANR_EXPERIMENTAL_KERNEL_JAR',None)
                self.assertEqual(k.registration()['kind'],'native_GAMA_Java_operator')
                (build/'ranrkernel.jar').write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'drift'):k.registration()

    def test_foreign_runtime_injection_and_missing_inventory_rejected(self):
        with self.temporary() as temp:
            source,build=self.make_kernel(Path(temp))
            with patch.object(k,'ROOT',source),patch.dict(os.environ,{'RANR_EXPERIMENTAL_KERNEL_JAR':'/tmp/foreign-kernel.jar'}):
                with self.assertRaisesRegex(ValueError,'injection'):k.registration()
            with patch.object(k,'ROOT',source),patch.dict(os.environ,{},clear=False):
                os.environ.pop('RANR_EXPERIMENTAL_KERNEL_JAR',None)
                path=build/'build.json';data=json.loads(path.read_text());data['artifacts'].pop();path.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError,'inventory'):k.registration()

    def test_stale_missing_or_policy_relaxed_certificate_is_rejected(self):
        source=h.provenance()
        for change in [dict(kind='legacy'),dict(passed=False),dict(source={'stale':True}),
                       dict(scope={**kt.SCOPE,'bounded_timeout_seconds':86400})]:
            proof=dict(kind=kt.KIND,passed=True,source=source,scope=kt.SCOPE)
            proof.update(change)
            with self.subTest(change=tuple(change)),self.assertRaisesRegex(ValueError,'typed native-kernel certificate'):
                kt.verify_certificate(proof)

    def test_input_physics_or_optimizer_drift_is_not_a_kernel_optimization(self):
        import copy
        parent=json.loads((kt.PARENT/'certificate.json').read_text())['source']
        for category,key in [('configuration_fixtures','configs/gama/environment.json'),
                             ('gis','includes/line.shp'),
                             ('orchestrator','src/ranr/gama/training.py')]:
            current=copy.deepcopy(h.provenance());current[category][key]='changed'
            with self.subTest(category=category),self.assertRaises(ValueError):
                kt.source_scope(parent,current)


if __name__=='__main__':unittest.main()
