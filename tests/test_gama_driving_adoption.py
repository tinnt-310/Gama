"""Synthetic engineering guards; these tests grant no native/scientific acceptance."""
import copy,json,tempfile,unittest,shutil
from pathlib import Path
from unittest.mock import patch
from ranr.gama import adoption as a,controller as c,validation


class DrivingReviewGuards(unittest.TestCase):
    def setUp(self):
        # Portable synthetic source/byte guards; no historical acceptance is imported.
        from ranr.paths import digest,write_json
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.parent=Path(temporary.name)/'execution';self.parent.mkdir()
        old=copy.deepcopy(a.provenance())
        for relative in old['orchestrator']:
            destination=self.parent/'source'/relative;destination.parent.mkdir(parents=True,exist_ok=True)
            data=(a.ROOT/relative).read_bytes()
            if relative in a.DRIVING_REVIEW_FILES:data+=b'\n# Synthetic predecessor: comments only.\n'
            destination.write_bytes(data);old['orchestrator'][relative]=digest(destination)
        for name in ('RanrKernel.java','RanrGamlAdditions.java','NativeRoadDriving.java','GAMA_TRAFFIC_LICENSE.txt','GAMA_TRAFFIC_SOURCE.md'):
            destination=self.parent/'source/scripts/java'/name;destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(a.ROOT/'scripts/java'/name,destination)
        write_json(self.parent/'native_registration.json',dict(source_commit=a.DRIVING_COMMIT,dependencies=[],source=old,synthetic_engineering_fixture=True))
        patcher=patch.object(a,'driving_execution',return_value=self.parent);patcher.start();self.addCleanup(patcher.stop)

    def test_binary_review_keeps_only_explicit_python_scope(self):
        review=a.review_native_orchestration(a.driving_execution())
        self.assertEqual(set(review['changed_python']),a.DRIVING_REVIEW_FILES)
        self.assertTrue(review['native_classes_equal'])
        self.assertFalse(review['scientific_gate_transfer'])

    def test_prior_107_fixture_execution_cannot_be_inherited_as_the_road_fix(self):
        prior=self.parent/'prior';prior.mkdir();(prior/'native_registration.json').write_text(json.dumps(dict(source_commit='prior_107')))
        with self.assertRaisesRegex(ValueError,'Unexpected driving execution commit'):
            a.review_native_orchestration(prior)

    def test_frozen_verifier_refuses_a_prior_suite_marker(self):
        from types import SimpleNamespace
        stale=SimpleNamespace(returncode=0,stdout='FROZEN_NATIVE107_VERIFIED',stderr='')
        with patch.object(a.subprocess,'run',return_value=stale):
            with self.assertRaisesRegex(ValueError,'Immutable native execution failed verification'):
                a.verify_frozen_native(a.driving_execution())

    def test_native_review_rejects_physical_and_optimizer_drift(self):
        actual=a.provenance()
        for category,name in [('gaml','models/ChargingService.gaml'),
                              ('orchestrator','src/ranr/gama/training.py')]:
            changed=copy.deepcopy(actual);changed[category][name]='0'*64
            with self.subTest(category=category),patch.object(a,'provenance',return_value=changed):
                with self.assertRaises(ValueError):a.review_native_orchestration(a.driving_execution())

    def test_whitelisted_file_does_not_allow_accuracy_guard_changes(self):
        path=a.ROOT/'src/ranr/gama/acceptance.py';original=Path.read_text
        modified=original(path).replace('def verify_accuracy(config):','def verify_accuracy(config):\n    return True')
        def read(target,*args,**kwargs):
            return modified if target==path else original(target,*args,**kwargs)
        with patch.object(Path,'read_text',read):
            with self.assertRaisesRegex(ValueError,'function scope: acceptance.py'):
                a.review_native_orchestration(a.driving_execution())

    def test_scope_is_not_a_calibration_acceptance_boolean(self):
        record=dict(kind=a.DRIVING_KIND,passed=True,source=a.provenance(),scope={})
        with self.assertRaisesRegex(ValueError,'scoped canonical calibration'):
            a.verify_certificate(record)

    def test_native_stage_reuses_only_the_explicit_review_path(self):
        with patch.object(c,'load',return_value={'recovery_profile':'native_driving_integration'}),\
             patch.object(c,'check'),patch.object(c,'verify_action_ownership'),\
             patch.object(a,'publish_native_review') as review,\
             patch.object(validation,'validate_suite') as suite:
            c.action('native_validation')
        review.assert_called_once();suite.assert_not_called()

    def test_python_stage_reuses_only_current_complete_engineering_evidence(self):
        from ranr.gama import testing
        proof=dict(kind='canonical_engineering_regression',tests=222,native_gama_invoked=False,
            failures=[],errors=[],skipped=[],expected_failures=[])
        with patch.object(c,'load',return_value={'recovery_profile':'native_driving_integration'}),\
             patch.object(c,'check'),patch.object(c,'verify_action_ownership'),\
             patch.object(Path,'exists',return_value=True),patch.object(c,'read_evidence',return_value=proof),\
             patch.object(testing,'execute') as execute:
            c.action('python_tests');execute.assert_not_called()
            proof['failures']=['synthetic failure']
            with self.assertRaisesRegex(ValueError,'Complete current-source engineering'):
                c.action('python_tests')
            execute.assert_not_called()

    def test_service_migration_reuses_canonical_unit_and_retargets_boot_link(self):
        from unittest.mock import Mock
        reg=dict(recovery_profile='native_driving_integration',source_commit='synthetic')
        with patch.object(c,'load',return_value=reg),patch.object(c,'check'),\
             patch.object(c,'unit_properties',side_effect=[{'MainPID':'0'},{'MainPID':'0'},
                 {'MainPID':'99','ActiveState':'active'}]),\
             patch.object(c.subprocess,'run') as run,patch.object(c.time,'sleep'),\
             patch.object(c,'durable_json'),patch.object(c,'reference',side_effect=lambda p:{'path':str(p),'sha256':'synthetic'}),\
             patch.object(c,'provenance',return_value={'synthetic':True}):
            c.install_service()
        commands=[call.args[0] for call in run.call_args_list]
        self.assertIn(['systemctl','--user','link','--force',str(c.ROOT/c.UNIT)],commands)
        self.assertIn(['systemctl','--user','enable','--force',c.UNIT],commands)
        self.assertEqual(commands[-1],['systemctl','--user','start',c.UNIT])

    def test_service_migration_refuses_a_live_canonical_owner(self):
        with patch.object(c,'load',return_value={}),patch.object(c,'check'),\
             patch.object(c,'unit_properties',side_effect=[{'MainPID':'0'},{'MainPID':'77'}]),\
             patch.object(c.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'already running'):c.install_service()
        run.assert_not_called()

    def test_incomplete_driving_review_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'review.json'
            p.write_text(json.dumps(dict(kind='bounded_native_driving_repair_review',
                passed=False,source=a.provenance())))
            with self.assertRaisesRegex(ValueError,'Complete driving repair review'):
                a.verify_driving_repair(p)

    def write_motion(self,folder,*,moving=False,session='en_route'):
        for at in range(0,33001,600):
            row=dict(id=1,x=float(at) if moving else 1.0,y=1.0,metres=float(at) if moving else 1.0,
                soc=50.0,active=True,session=session,request='synthetic_1')
            (folder/f'movement_{at}.json').write_text(json.dumps(dict(time_seconds=at,ev_count=1,rows=[row])))

    def test_motion_screen_recomputes_stationary_identity(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td);self.write_motion(folder)
            (folder/'movement_analysis.json').write_text('{"synthetic_summary":true}')
            flags=a._stationary_motion_review(folder)
            self.assertEqual(len(flags),1);self.assertEqual(flags[0]['seconds'],33000)
            self.write_motion(folder,moving=True)
            self.assertEqual(a._stationary_motion_review(folder),[])
            self.write_motion(folder,session='charging')
            self.assertEqual(a._stationary_motion_review(folder),[])

    def test_motion_screen_rejects_missing_horizon_and_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td);self.write_motion(folder)
            path=folder/'movement_33000.json';path.unlink()
            with self.assertRaisesRegex(ValueError,'horizon/inventory'):
                a._stationary_motion_review(folder)
            self.write_motion(folder)
            record=json.loads(path.read_text());record['rows']*=2;record['ev_count']=2
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError,'Duplicate vehicle identity'):
                a._stationary_motion_review(folder)


if __name__=='__main__':unittest.main()
