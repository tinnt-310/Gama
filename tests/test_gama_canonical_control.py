"""Canonical scheduling, output ownership, cached F04 and launch guards."""
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
import copy,json,os,tempfile,threading,time,unittest
from gama_ledger_fixture import fitness_fixture
from ranr.paths import write_json,digest
from ranr.gama import concurrency as s,headless as h,controller as c,acceptance as a


class Scheduling(unittest.TestCase):
    def test_completed_job_refills_slot_while_first_job_is_still_running(self):
        third=threading.Event()
        def job(i):
            if i==0:self.assertTrue(third.wait(2),'Unused worker slot')
            if i==2:third.set()
            return i
        self.assertEqual(s.ordered_map(job,range(7)),list(range(7)))

    def test_concurrency_bound_and_order(self):
        live=0;peak=0;lock=threading.Lock()
        def job(i):
            nonlocal live,peak
            with lock:live+=1;peak=max(peak,live)
            time.sleep(.002 if i%2 else .01)
            with lock:live-=1
            return i*i
        self.assertEqual(s.ordered_map(job,range(12)),[i*i for i in range(12)])
        self.assertEqual(peak,2)

    def test_failure_stops_admission(self):
        seen=[]
        def job(i):
            seen.append(i)
            if i==0:raise ValueError('F04')
            time.sleep(.01)
        with self.assertRaisesRegex(ValueError,'F04'):s.ordered_map(job,range(20))
        self.assertTrue(set(seen)<={0,1})

    def test_source_drift_check_before_every_admission(self):
        count=[0];seen=[]
        def check():
            count[0]+=1
            if count[0]==3:raise ValueError('source drift')
        with self.assertRaisesRegex(ValueError,'source drift'):
            s.ordered_map(seen.append,range(10),before_launch=check)
        self.assertEqual(sorted(seen),[0,1])

    def test_batches_aggregate_in_registered_order(self):
        self.assertEqual(list(s.ordered_batches(str,range(5))),[['0','1'],['2','3'],['4']])

    def test_invalid_worker_count_and_serial_mode(self):
        for workers in (0,3):
            with self.assertRaises(ValueError):s.ordered_map(str,[1],workers)
        self.assertEqual(s.ordered_map(str,[1,2],1),['1','2'])

    def test_one_output_owner_and_headless_cannot_launch_duplicate(self):
        with tempfile.TemporaryDirectory() as td:
            target=Path(td)/'run'
            with s.output_lock(target),patch.object(h,'_launch') as launch:
                with self.assertRaises(BlockingIOError):h.run(h.RunConfig(development=True),[0.]*20,target)
                launch.assert_not_called()


class CachedF04(unittest.TestCase):
    def fixture(self,folder,source,config=None,parameters=None,extra=None,before=True):
        folder.mkdir()
        write_json(folder/'metrics.json',fitness_fixture())
        write_json(folder/'physical_validation.json',{})
        write_json(folder/'fitness_validation.json',dict(kind='native_fitness_validation',passed=True,
            before_fitness=before,source=source,validator_sha256=digest(h.ROOT/'src/ranr/gama/contracts.py')))
        manifest=dict(source=source,status='complete',config=config or {},parameters=parameters or {},**(extra or {}))
        manifest['artifact_hashes']={p.name:digest(p) for p in folder.iterdir()}
        write_json(folder/'manifest.json',manifest)

    def test_valid_sealed_cache_is_revalidated_without_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)/'run';self.fixture(folder,{'unit_fixture':True})
            before={p.name:digest(p) for p in folder.iterdir()}
            with patch.object(h,'validate_native_result',return_value={}) as raw:
                h.checked_result(folder,{'source':{'unit_fixture':True}},validate_raw=True)
                raw.assert_called_once_with(folder,{})
            self.assertEqual(before,{p.name:digest(p) for p in folder.iterdir()})

    def test_self_consistently_resealed_false_before_fitness_proof_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)/'run';self.fixture(folder,{'unit_fixture':True},before=False)
            with patch.object(h,'validate_native_result',return_value={}):
                with self.assertRaisesRegex(ValueError,'F04 acceptance'):
                    h.checked_result(folder,{'source':{'unit_fixture':True}},validate_raw=True)

    def test_public_run_cannot_bypass_failed_raw_validation_on_cache_hit(self):
        with tempfile.TemporaryDirectory() as td,patch.object(h,'provenance',return_value={'unit_fixture':True}):
            folder=Path(td)/'run';config=h.RunConfig(development=True)
            parameters=h.parameter_record(config.method,[0.]*20)
            self.fixture(folder,{'unit_fixture':True},asdict(config),parameters,
                dict(calibration_import_sha256=None,station_events_sha256=None,calibration_sha256=None))
            with patch.object(h,'validate_native_result',side_effect=ValueError('invalid raw energy')),patch.object(h,'_launch') as launch:
                with self.assertRaisesRegex(ValueError,'invalid raw energy'):h.run(config,[0.]*20,folder,resume=True)
                launch.assert_not_called()

    def test_scoped_historical_adoption_cannot_bypass_raw_acceptance(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            write_json(folder/'manifest.json',dict(kind='scoped_native_result_review'))
            with patch('ranr.gama.recovery_transition.checked_adopted_result') as old:
                with self.assertRaisesRegex(ValueError,'canonical strict fitness'):
                    h.checked_result(folder,{},validate_raw=True)
                old.assert_not_called()


class LaunchGuards(unittest.TestCase):
    def record(self):
        paths=[c.ROOT/'base_config.json',c.ROOT/'authorization.json',c.ROOT/c.UNIT,
            c.BASE/'physical_fifo_recovery_20261102/registration.json',c.BASE/'R01_R03_PREREGISTRATION.json',
            c.BASE/'R01_EXECUTION_DESIGN.json',c.BASE/'accepted_data_v5/calibration.json',c.BASE/'accepted_data_v5/acceptance.json']
        return dict(kind='canonical_native_end_to_end',source={'unit_fixture':True},source_commit='frozen',source_sha256=c.source_fingerprint({'unit_fixture':True}),
            resources=dict(heap_mib=8192,native_overhead_mib=1024,host_reserve_gib=2,memory_max_gib=24),
            hours=72,worker_options=[1,2],held_out_720=False,stages=list(c.STAGES),
            dependencies=[{'path':str(p),'sha256':'fixture'} for p in paths])

    def check(self,record):
        with patch.object(c,'provenance',return_value={'unit_fixture':True}), \
             patch.object(c.subprocess,'check_output',side_effect=lambda args,**kw:'frozen\n' if 'rev-parse' in args else ''), \
             patch.object(c,'verify_reference'), \
             patch.dict(os.environ,dict(RANR_JAVA_HEAP_MIB='8192',JAVA_TOOL_OPTIONS='',_JAVA_OPTIONS='',JDK_JAVA_OPTIONS='')):
            c.check(record,require_hold=False)

    def test_frozen_positive_registration(self):self.check(self.record())

    def test_source_drift_rejected(self):
        row=self.record();row['source']={'different':True}
        with self.assertRaisesRegex(ValueError,'source/runtime changed'):self.check(row)

    def test_lowered_memory_reserve_or_changed_budget_and_seed_policy_rejected(self):
        for mutate in [lambda r:r['resources'].update(host_reserve_gib=0),lambda r:r.update(hours=73),
                       lambda r:r.update(held_out_720=True),lambda r:r.update(worker_options=[1,4]),
                       lambda r:r.update(stages=['accuracy','official_training'])]:
            row=self.record();mutate(row)
            with self.assertRaisesRegex(ValueError,'policy changed'):self.check(row)

    def test_missing_immutable_dependency_inventory_rejected(self):
        row=self.record();row['dependencies']=[]
        with self.assertRaisesRegex(ValueError,'inventory incomplete'):self.check(row)

    def test_stage_requires_live_controller_owner(self):
        with patch.dict(os.environ,{'RANR_CONTROLLER_OWNER':'null','RANR_STAGE':'accuracy'}):
            with self.assertRaisesRegex(ValueError,'ownership'):c.verify_action_ownership('accuracy')

    def test_stage_positive_owner_and_negative_control_group(self):
        owner=dict(pid=123,start_ticks='1',boot_id='fixture')
        with patch.dict(os.environ,{'RANR_CONTROLLER_OWNER':json.dumps(owner),'RANR_STAGE':'accuracy'}), \
             patch.object(c,'still_alive',return_value=True),patch.object(c,'load',return_value={'owner':owner}), \
             patch.object(c,'unit_properties',return_value={'ControlGroup':'/canonical'}), \
             patch.object(Path,'read_text',return_value='0::/canonical\n'):
            c.verify_action_ownership('accuracy')
            with patch.object(Path,'read_text',return_value='0::/foreign\n'):
                with self.assertRaisesRegex(ValueError,'outside canonical'):c.verify_action_ownership('accuracy')

    def test_boolean_model_proof_without_dependencies_rejected(self):
        with tempfile.TemporaryDirectory() as td,patch.object(a,'provenance',return_value={'unit_fixture':True}), \
             patch('ranr.gama.evidence.provenance',return_value={'unit_fixture':True}):
            path=Path(td)/'model.json'
            write_json(path,dict(kind='model_validation_acceptance',passed=True,source={'unit_fixture':True},dependencies=[]))
            with self.assertRaisesRegex(ValueError,'model acceptance'):a.verify_model_proof(path)

    def test_dirty_source_cannot_be_registered(self):
        with tempfile.TemporaryDirectory() as td,patch.object(c,'ROOT',Path(td)), \
             patch.object(c.subprocess,'check_output',return_value=' M models/ChargingService.gaml\n'):
            with self.assertRaisesRegex(ValueError,'Commit reviewed'):c.initialize(Path(td)/'authority.txt')

    def test_dead_controller_cannot_overlap_a_surviving_stage(self):
        with tempfile.TemporaryDirectory() as td,patch.object(c,'ROOT',Path(td)),              patch.object(c,'BASE',Path(td)),patch.object(c,'still_alive',return_value=False):
            c.assert_no_surviving_stage()
            write_json(Path(td)/'active_process.json',dict(owner={'pid':123}))
            c.assert_no_surviving_stage()
            with patch.object(c,'still_alive',return_value=True):
                with self.assertRaisesRegex(ValueError,'no duplicate recovery'):c.assert_no_surviving_stage()


class NativeNegativeAndRevision(unittest.TestCase):
    def test_native_rejection_requires_caught_state_and_both_markers(self):
        from ranr.gama.validation import validate_clock_rejection
        good={'caught':True,'returned':False,'service_clock':1.0}
        console='RANR_STATION_SERVICE_CLOCK_REVERSED\nRANR_CLOCK_GUARD_REJECTION_PASS\n'
        validate_clock_rejection(good,console)
        for row,text in [({**good,'caught':False},console),({**good,'returned':True},console),
                         ({**good,'service_clock':.5},console),(good,console.splitlines()[0]),
                         (good,console+'Runtime error: unrelated'),(good,console+'CLOCK_GUARD_DID_NOT_REJECT')]:
            with self.assertRaisesRegex(ValueError,'exact caught'):validate_clock_rejection(row,text)

    def revision(self,**overrides):
        source=dict(gaml={'models/ChargingService.gaml':'physics','models/tests/fixture.gaml':'old'},
                    orchestrator={'controller':'old'},configuration_fixtures={'objective':'fixed'})
        current=copy.deepcopy(source);current['gaml']['models/tests/fixture.gaml']='new';current['orchestrator']['controller']='new'
        previous=dict(source=source,source_sha256='failed_source')
        state=dict(status='failed');diagnostic=dict(classification='technical_root_cause_repair_required')
        review=dict(kind='canonical_technical_repair_review',passed=True,source=current,root_cause='negative evidence mismatch',
                    scientific_protocol_changed=False,previous_source_sha256='failed_source')
        return dict(previous=previous,state=state,diagnostic=diagnostic,review=review,current=current,**overrides)

    def test_reviewed_test_repair_can_revalidate_all_gates(self):c.verify_technical_revision(**self.revision())

    def test_scientific_failure_and_physics_or_protocol_changes_cannot_be_revised(self):
        for kind in ('scientific','physics','protocol','identity'):
            data=self.revision()
            if kind=='scientific':data['state']['status']='scientific_blocked'
            elif kind=='physics':data['current']['gaml']['models/ChargingService.gaml']='changed'
            elif kind=='protocol':data['current']['configuration_fixtures']['objective']='changed'
            else:data['review']['previous_source_sha256']='different'
            with self.assertRaises(ValueError):c.verify_technical_revision(**data)


class CalibrationBinding(unittest.TestCase):
    def test_input_receipt_and_native_load_state_establish_binding_without_nonexported_field(self):
        from ranr.gama.adoption import verify_native_calibration_binding
        from ranr.paths import ROOT
        configuration=dict(calibration_source='GAMA_train',method='RANR-AW',calibrating=False)
        resources=dict(model='tests/native_reviews/RanrCalibrationBinding.gaml',
            model_sha256=digest(ROOT/'tests/native_reviews/RanrCalibrationBinding.gaml'),experiment='calibration_binding',
            marker='RANR_ORIGINAL_CALIBRATION_BINDING_PASS',parameters={'ranr_calibration_file':['STRING','/tmp/registered_calibration.json']})
        verify_native_calibration_binding(configuration,resources,Path('/tmp/registered_calibration.json'),'RANR-AW')
        for target in ('input','source','method','model'):
            c=copy.deepcopy(configuration);record=copy.deepcopy(resources)
            if target=='input':record['parameters']['ranr_calibration_file'][1]='/tmp/different.json'
            elif target=='source':c['calibration_source']='development'
            elif target=='method':c['method']='No-P2P'
            else:record['model_sha256']='modified'
            with self.assertRaises(ValueError):
                verify_native_calibration_binding(c,record,Path('/tmp/registered_calibration.json'),'RANR-AW')


class RevisionSnapshots(unittest.TestCase):
    def test_native_and_compatibility_receipts_survive_current_pointer_replacement(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);output=root/'source/outputs/gama_ranr';archive=root/'history/attempt'
            archive.mkdir(parents=True)
            write_json(root/'registration.json',{'source':'prior'})
            write_json(root/'domain_equivalence.json',{'source':'prior','passed':True})
            write_json(output/'validation.json',{'source':'prior','native':True})
            with patch.object(c,'ROOT',root),patch.object(c,'OUTPUT',output):c.snapshot_revision_receipts(archive)
            before=digest(archive/'source/outputs/gama_ranr/validation.json')
            write_json(output/'validation.json',{'source':'new'})
            self.assertEqual(before,digest(archive/'source/outputs/gama_ranr/validation.json'))
            index=json.loads((archive/'receipt_snapshots.json').read_text())
            self.assertEqual(len(index['items']),3)
            for row in index['items']:self.assertEqual(row['original']['sha256'],row['snapshot']['sha256'])


if __name__=='__main__':unittest.main()
