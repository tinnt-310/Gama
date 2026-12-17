"""Meaningful safety/state tests; no Codex inference or native simulation."""
import importlib.util
from pathlib import Path
import unittest
import tempfile
import json
from unittest.mock import patch
from types import SimpleNamespace

spec=importlib.util.spec_from_file_location('autonomy',Path(__file__).resolve().parents[1]/'scripts/ranr_autonomy.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
NOW=1000


def response(primary=0,secondary=None,**changes):
    bucket=dict(limitId='codex',primary=dict(usedPercent=primary,resetsAt=2000,windowDurationMins=300),secondary=None,
        credits=dict(hasCredits=False,unlimited=False,balance='0'),rateLimitReachedType=None,spendControlReached=False)
    if secondary is not None:bucket['secondary']=dict(usedPercent=secondary,resetsAt=3000,windowDurationMins=10080)
    bucket.update(changes)
    return dict(rateLimits=bucket,ordinaryUsageAllowed=True,rateLimitsByLimitId={'codex':bucket})


class QuotaTests(unittest.TestCase):
    def classify(self,value):return module.classify_quota(value,NOW)
    def test_normal_real_windows_not_credit_balance(self):
        d=self.classify(response(26,17));self.assertEqual((d['mode'],d['remaining_percent']),('NORMAL',74))
        self.assertNotIn('credits',d)
    def test_economy_boundary(self):self.assertEqual(self.classify(response(80))['mode'],'ECONOMY')
    def test_handoff_boundary(self):self.assertEqual(self.classify(response(95))['mode'],'CHECKPOINT_HANDOFF')
    def test_exhausted(self):self.assertEqual(self.classify(response(100))['mode'],'WAIT')
    def test_secondary_binds(self):self.assertEqual(self.classify(response(10,96))['remaining_percent'],4)
    def test_other_bucket_not_applicable(self):
        d=response(26);d['rateLimitsByLimitId']['other']=dict(primary=dict(usedPercent=100))
        self.assertEqual(self.classify(d)['mode'],'NORMAL')
    def test_api_error_is_unknown(self):self.assertEqual(self.classify(dict(error='429'))['mode'],'UNKNOWN')
    def test_missing_percentage_is_unknown(self):self.assertEqual(self.classify(response(primary=None,secondary=None,primaryX=None))['mode'],'UNKNOWN')
    def test_no_windows_not_assumed_unlimited(self):
        d=response();d['rateLimits']['primary']=None
        self.assertEqual(self.classify(d)['mode'],'UNKNOWN')
    def test_invalid_percentages(self):
        for value in [-1,101,True,'95',float('nan'),float('inf')]:
            with self.subTest(value=value):self.assertEqual(self.classify(response(value))['mode'],'UNKNOWN')
    def test_server_denial_waits(self):
        d=response(20);d['ordinaryUsageAllowed']=False;self.assertEqual(self.classify(d)['mode'],'WAIT')
    def test_spend_control_waits(self):self.assertEqual(self.classify(response(20,spendControlReached=True))['mode'],'WAIT')
    def test_backend_limit_state_waits(self):self.assertEqual(self.classify(response(20,rateLimitReachedType='rate_limit_reached'))['mode'],'WAIT')
    def test_past_reset_not_invented_recovery(self):
        d=response(100);d['rateLimits']['primary']['resetsAt']=900
        self.assertEqual(self.classify(d)['mode'],'UNKNOWN')
    def test_time_alone_not_restore(self):
        old=self.classify(response(100));new={**old,'observed_at':1100}
        self.assertFalse(module.officially_restored(old,new))
    def test_new_official_quota_confirms_restore(self):
        old=self.classify(response(100));new=module.classify_quota(response(2),1100)
        self.assertTrue(module.officially_restored(old,new))
    def test_unknown_cannot_restore(self):
        self.assertFalse(module.officially_restored(self.classify(response(100)),self.classify({})))
    def test_unrelated_bucket_not_restore(self):
        old=self.classify(response(100));new=module.classify_quota(response(2),1100);new['bucket']='other'
        self.assertFalse(module.officially_restored(old,new))
    def test_residual_weekly_exhaustion_blocks_resume(self):
        old=self.classify(response(100,100));new=module.classify_quota(response(0,100),1100)
        self.assertFalse(module.officially_restored(old,new))
    def test_observation_contains_no_account_reset_credit_ids(self):
        d=response(20);d['accountId']='private';d['rateLimitResetCredits']={'credits':[{'id':'do-not-consume'}]}
        observed=self.classify(d)
        self.assertNotIn('accountId',observed);self.assertNotIn('rateLimitResetCredits',observed)


class DispatchTests(unittest.TestCase):
    def setUp(self):self.config=dict(auto_resume=True,quota_ttl_seconds=600);self.quota=module.classify_quota(response(20),NOW)
    def guard(self,state=None,workers=(),now=NOW):return module.dispatch_guard(self.config,self.quota,state or {},workers,now)
    def test_live_harness_prevents_duplicate(self):self.assertFalse(self.guard(workers=[{'pid':1}])[0])
    def test_owned_unit_prevents_duplicate_even_no_app_server_process(self):self.assertFalse(self.guard({'active_agent_unit':'owned.service'})[0])
    def test_missing_current_quota_prevents_agent_start(self):
        for mode in ['UNKNOWN','WAIT','CHECKPOINT_HANDOFF']:
            self.quota['mode']=mode;self.assertFalse(self.guard()[0])
    def test_stale_quota_prevents_start(self):self.assertFalse(self.guard(now=NOW+601)[0])
    def test_explicit_disabled_prevents_start(self):self.config['auto_resume']=False;self.assertFalse(self.guard()[0])
    def test_economy_rate_bounded(self):
        self.quota['mode']='ECONOMY';self.assertFalse(self.guard({'dispatches':[{'at':NOW-1}]})[0])
    def test_normal_rate_bounded(self):self.assertFalse(self.guard({'dispatches':[{'at':NOW-1}]*4})[0])
    def test_safe_supported_state_can_dispatch(self):self.assertTrue(self.guard()[0])
    def test_task_queue_preserves_original_mission(self):
        q=module.seed_queue(dict(mission_id='existing',original_requests=['old','new'],native_deadline_epoch=1234))
        self.assertEqual(q['mission_id'],'existing');self.assertGreaterEqual(len(q['tasks']),18)
        self.assertTrue({'optimization','accuracy_research','scientific_pipeline','resume_rng','quota_supervisor'}<={t['id'] for t in q['tasks']})
        for t in q['tasks']:self.assertTrue({'objective','priority','state','dependencies','evidence','checkpoint','next_action'}<=t.keys())
    def test_gui_evidence_precedes_model_acceptance(self):
        q=module.seed_queue(dict(mission_id='existing',original_requests=['old'],native_deadline_epoch=1234))
        tasks={t['id']:t for t in q['tasks']}
        self.assertIn('gui_headless_acceptance',tasks['model_acceptance']['dependencies'])
        self.assertNotIn('model_acceptance',tasks['gui_headless_acceptance']['dependencies'])
        self.assertEqual(tasks['model_acceptance']['state'],'PENDING')
        self.assertFalse(q['official_training'])
    def test_rpc_whitelist_forbids_native_models_and_reset_redemption(self):
        self.assertNotIn('turn/start',module.RPC_METHODS);self.assertNotIn('account/rateLimitResetCredit/consume',module.RPC_METHODS)
    def test_explicit_handoff_pins_mission_thread_and_unfinished_tasks(self):
        c=dict(mission_id='old',thread_id='exact');q=dict(tasks=[dict(id='research',state='RUNNING')])
        good=dict(ready=True,mission_id='old',thread_id='exact',continuation_id='once',next_task_ids=['research'])
        self.assertIsNotNone(module.explicit_handoff_trigger(c,q,good))
        for changed in [dict(ready=False),dict(mission_id='new'),dict(thread_id='other'),dict(next_task_ids=['missing'])]:
            self.assertIsNone(module.explicit_handoff_trigger(c,q,{**good,**changed}))
        q['tasks'][0]['state']='PASS';self.assertIsNone(module.explicit_handoff_trigger(c,q,good))
    def test_quota_does_not_stop_native_or_ide(self):
        with patch.object(module.subprocess,'run') as run:
            self.assertEqual(module.checkpoint_owned_agent(dict(active_agent_unit='gama-ranr-native.service'),'WAIT'),'REFUSED_UNOWNED_UNIT')
            self.assertEqual(module.checkpoint_owned_agent({},'WAIT'),'NO_OWNED_AGENT')
            run.assert_not_called()
    def test_unknown_or_normal_quota_never_cancels_agent(self):
        with patch.object(module.subprocess,'run') as run:
            for mode in ['NORMAL','ECONOMY','UNKNOWN']:
                self.assertEqual(module.checkpoint_owned_agent({},mode),'NO_QUOTA_STOP')
            run.assert_not_called()
    def test_only_claimed_codex_unit_may_stop_after_handoff(self):
        unit='ranr-codex-continuation-owned.service';state=dict(active_agent_unit=unit,dispatches=[dict(unit=unit)])
        with patch.object(module.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as run:
            self.assertEqual(module.checkpoint_owned_agent(state,'CHECKPOINT_HANDOFF'),'OWNED_CODEX_STOP_REQUESTED')
            self.assertEqual(run.call_args.args[0],['systemctl','--user','stop','--no-block',unit])
            self.assertEqual(module.checkpoint_owned_agent(state,'WAIT'),'STOP_ALREADY_REQUESTED')
            self.assertEqual(run.call_count,1)
    def test_matching_prefix_without_claim_is_not_ownership(self):
        with patch.object(module.subprocess,'run') as run:
            state=dict(active_agent_unit='ranr-codex-continuation-other.service')
            self.assertEqual(module.checkpoint_owned_agent(state,'WAIT'),'REFUSED_UNOWNED_UNIT');run.assert_not_called()
    def test_completed_postdeadline_trigger_does_not_starve_new_handoff(self):
        config=dict(mission_id='same');old=dict(type='POST_DEADLINE_OFFLINE_HANDOFF',deadline=2000)
        new=dict(type='EXPLICIT_EXISTING_MISSION_HANDOFF',continuation_id='new-evidence')
        state=dict(dispatches=[dict(key=module.trigger_key(config,old))])
        self.assertEqual(module.first_unhandled(config,state,[old,new]),new)
    def test_ambiguous_claim_never_blindly_relaunched(self):
        config=dict(mission_id='same');t=dict(type='repair',reason='same')
        state=dict(dispatches=[dict(key=module.trigger_key(config,t),state='CLAIMED')])
        self.assertIsNone(module.first_unhandled(config,state,[t]))


class MissionTests(unittest.TestCase):
    def setUp(self):
        self.config=dict(mission_id='original',original_requests=['old','new'],native_deadline_epoch=2000)
        self.native=dict(proofs=dict(preflight='PASS',pilot='NOT_RUN',resume='INTERRUPTION_VERIFIED'),
            status='RUNNING',stage='NATIVE_PILOT',unit='native.service',owner_alive=True,clock_active=True,
            java_pids=[123],service=dict(ActiveState='active'),remaining_seconds=1000,jobs=[],
            checkpoint=dict(exists=True,slots=[dict(updates=1,validated_generations=0,pending_validation=True,best_vector=None,best_parameters=None)]))
        self.quota=module.classify_quota(response(26,17),NOW)
    def test_native_update_is_separate_from_validation_and_official_gates(self):
        q=module.seed_queue(self.config);module.update_tasks(q,self.native,self.quota,NOW);t={x['id']:x for x in q['tasks']}
        self.assertEqual(t['first_update']['state'],'PASS');self.assertEqual(t['fixed_validation']['state'],'RUNNING')
        self.assertEqual(t['pilot']['state'],'PENDING');self.assertEqual(t['resume_rng']['state'],'PENDING')
        self.assertEqual(t['scientific_pipeline']['state'],'BLOCKED');self.assertEqual(t['official_training']['state'],'AUTHORIZATION_REQUIRED')
    def test_failed_stop_is_not_safety_pass(self):
        q=module.seed_queue(self.config);self.native.update(status='FAILED',owner_alive=False,clock_active=False,java_pids=[],service=dict(ActiveState='failed'))
        module.update_tasks(q,self.native,self.quota,NOW)
        self.assertEqual(next(x for x in q['tasks'] if x['id']=='deadline_stop')['state'],'BLOCKED')
    def test_expired_registered_lanes_do_not_grant_future_native_budget(self):
        q=module.seed_queue(self.config)
        with patch.object(module,'registered_lane_states',return_value={'A':dict(state='AUTHORIZATION_EXPIRED'),'B':dict(state='AUTHORIZATION_EXPIRED')}):
            module.update_tasks(q,self.native,self.quota,2100)
        self.assertEqual(next(x for x in q['tasks'] if x['id']=='future_native_grant')['state'],'AUTHORIZATION_REQUIRED')
    def test_deleted_original_task_not_silently_reset(self):
        q=module.seed_queue(self.config);q['tasks']=[x for x in q['tasks'] if x['id']!='accuracy_research']
        with self.assertRaises(ValueError):module.update_tasks(q,self.native,self.quota,NOW)
    def test_duplicate_id_rejected(self):
        q=module.seed_queue(self.config);q['tasks'].append(dict(q['tasks'][0]))
        with self.assertRaises(ValueError):module.update_tasks(q,self.native,self.quota,NOW)
    def test_extension_keeps_existing_progress(self):
        q=module.seed_queue(self.config);q['tasks']=q['tasks'][:18]
        q['tasks'][9]['evidence']=['existing'];q['tasks'][9]['state']='RUNNING'
        module.update_tasks(q,self.native,self.quota,NOW)
        self.assertEqual(q['tasks'][9]['evidence'],['existing']);self.assertEqual(len(q['tasks']),len(module.TASKS))
    def test_task_dependencies_are_acyclic_and_complete(self):
        tasks={i:deps for i,_,_,deps,_ in module.TASKS}
        visited=set();active=set()
        def visit(key):
            self.assertIn(key,tasks);self.assertNotIn(key,active)
            if key in visited:return
            active.add(key)
            for dependency in tasks[key]:visit(dependency)
            active.remove(key);visited.add(key)
        for key in tasks:visit(key)


class RegisteredLaneTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='ranr-grant-view-');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.contract=self.root/'contract.json';self.contract.write_text('{}')
        self.decision=self.root/'decision.md';self.decision.write_text('synthetic engineering authority fixture')
        self.grant=self.root/'grant.json'
        self.record=dict(approved=True,lane='A',official_training=False,max_native_JVMs=1,
            contract=dict(path=str(self.contract),sha256=module.sha(self.contract.read_bytes())),
            user_decision=dict(path=str(self.decision),sha256=module.sha(self.decision.read_bytes())),
            starts_at=900,deadline_epoch=2000,allowance_seconds=1100)
    def queue(self):
        self.grant.write_text(json.dumps(self.record))
        return dict(active_native_grants={'A':dict(path=str(self.grant),sha256=module.sha(self.grant.read_bytes()))})
    def test_future_window_is_waiting_not_expired(self):
        self.assertEqual(module.registered_lane_states(self.queue(),800)['A']['state'],'REGISTERED_WAITING')
    def test_current_window_does_not_imply_native_acceptance(self):
        (self.root/'state.json').write_text(json.dumps(dict(status='RUNNING',phase='A1')))
        result=module.registered_lane_states(self.queue(),1000)['A']
        self.assertEqual((result['state'],result['execution_status']),('AUTHORIZED_WINDOW','RUNNING'))
        self.assertNotIn('MODEL',result)
    def test_deadline_never_extended(self):
        self.assertEqual(module.registered_lane_states(self.queue(),2000)['A']['state'],'AUTHORIZATION_EXPIRED')
    def test_changed_bound_contract_invalidates_view(self):
        queue=self.queue();self.contract.write_text('{"changed":true}')
        self.assertEqual(module.registered_lane_states(queue,1000)['A']['state'],'INVALID_GRANT_BINDING')
    def test_extra_jvm_or_official_scope_rejected(self):
        for change in (dict(max_native_JVMs=2),dict(official_training=True),dict(approved=False)):
            old=dict(self.record);self.record.update(change)
            self.assertEqual(module.registered_lane_states(self.queue(),1000)['A']['state'],'INVALID_GRANT_BINDING')
            self.record=old


class PostCompletionHandoffTests(unittest.TestCase):
    def render(self,queue):
        quota=dict(mode='NORMAL',remaining_percent=22,source='engineering_fixture',observed_at=1000)
        with patch.object(module,'atomic') as write:module.handoff(queue,quota,{})
        return write.call_args.args[1]
    def queue(self):
        state=dict(status='COMPLETE',stage='EXPLORATORY_OPTIMIZATION',service='ended.service',updates=7,
                   validated_generations=7,candidate_sealed=28,native_remaining_seconds=0,checkpoint='checkpoint.pkl',
                   deadline_epoch=900,best_fitness=[0,0,0,0,.1],best_parameters=[0]*20)
        return dict(mission_id='same',updated_at=1000,native_deadline_epoch=900,native_state=state,
                    live_native_state=state,tasks=[])
    def test_terminal_fork_does_not_claim_live_service_ownership(self):
        text=self.render(self.queue());self.assertIn('CURRENT GRANT B RECORD: COMPLETE',text)
        self.assertIn('No active native execution owner',text);self.assertNotIn('LIVE GRANT B',text)
    def test_hash_bound_recovered_reference_counts_without_erasing_original_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'state.json').write_text(json.dumps(dict(status='TECHNICAL_FAIL',phase='A_full_1',deadline=900,jobs=[dict(status='SEALED')]*8)))
            receipt=root/'RECOVERY.json';receipt.write_text(json.dumps(dict(status='SEALED_RECOVERED_FULL_NATIVE_F04')))
            q=self.queue();q.update(focused_execution_root=str(root),scientific_recovered_reference=dict(path=str(receipt),sha256=module.sha(receipt.read_bytes())))
            text=self.render(q);self.assertIn('PARTIAL_RECOVERED_GRANT_EXPIRED',text);self.assertIn('sealed/recovered=9',text)
            self.assertIn('original controller status=TECHNICAL_FAIL preserved',text)


class LiveForkViewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='ranr-live-fork-');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'execution').mkdir()
        self.owner=dict(pid=123,start_ticks='456',boot_id='boot',service='gama-ranr-exploratory-e0fork-test.service')
        self.grant=dict(contract=dict(path=str(self.root/'contract.json')),deadline_epoch=2000)
        (self.root/'grant.json').write_text(json.dumps(self.grant))
        self.report=dict(mission='same-mission',at=NOW,B=dict(status='RUNNING',stage='NATIVE_FORK',deadline=2000,
            checkpoint=dict(updates=6,validated_generations=5,checkpoint_sha256='snapshot'),
            new_sealed_candidates=[{},{},{},{}],best=dict(fitness=[0,0,0,0,.1],parameters=[0]*20)))
        self.queue=dict(mission_id='same-mission',current_report=str(self.root/'CURRENT_VI.md'),
            active_native_grants={'B':dict(path=str(self.root/'grant.json'))})
        self.lanes={'B':dict(state='AUTHORIZED_WINDOW')}
        self.original=Path.read_text
    def view(self,alive=True):
        (self.root/'CURRENT.json').write_text(json.dumps(self.report))
        (self.root/'execution/owner.json').write_text(json.dumps(self.owner))
        def read(path,*args,**kwargs):
            if str(path)=='/proc/123/cgroup':return '0::/user.slice/'+self.owner['service']+'\n'
            return self.original(path,*args,**kwargs)
        with patch.object(Path,'read_text',read),patch.object(module,'alive',return_value=alive) as check:
            result=module.registered_live_native(self.queue,self.lanes,NOW)
            if check.called:self.assertEqual(set(check.call_args.args[0]),{'pid','start_ticks','boot_id'})
            return result
    def test_owned_fork_has_current_counts_separate_from_parent(self):
        d=self.view();self.assertEqual((d['updates'],d['candidate_sealed'],d['deadline_epoch']),(6,24,2000))
    def test_dead_process_or_reused_pid_does_not_imply_running(self):self.assertIsNone(self.view(False))
    def test_stale_and_future_reports_rejected(self):
        for at in (NOW-121,NOW+6):self.report['at']=at;self.assertIsNone(self.view())
    def test_expired_grant_cannot_report_authorized_live_fork(self):
        self.lanes['B']['state']='AUTHORIZATION_EXPIRED';self.assertIsNone(self.view())
    def test_wrong_mission_rejected(self):self.report['mission']='other';self.assertIsNone(self.view())
    def test_report_cannot_extend_actual_deadline(self):
        self.report['B']['deadline']=3000;self.assertIsNone(self.view())
    def test_unowned_service_rejected(self):
        self.owner['service']='other.service';self.assertIsNone(self.view())
    def test_terminal_fork_remains_visible_after_grant_expiry_only_with_shutdown_proofs(self):
        self.lanes['B']['state']='AUTHORIZATION_EXPIRED';self.report['B']['status']='COMPLETE';self.report['at']=NOW-1000
        (self.root/'execution/optimizer').mkdir();(self.root/'execution/optimizer/checkpoint.pkl').write_bytes(b'fixture')
        self.report['B']['checkpoint']['checkpoint_sha256']=module.sha(b'fixture')
        (self.root/'execution/budget_fork').mkdir();journal=self.root/'execution/budget_fork/training_time.json'
        journal.write_text(json.dumps(dict(active=False)))
        def run(command,**kwargs):
            return SimpleNamespace(returncode=0,stdout='inactive\n' if command[0]=='systemctl' else '')
        with patch.object(module.subprocess,'run',side_effect=run):
            self.assertTrue(self.view(False)['shutdown_verified'])
            journal.write_text(json.dumps(dict(active=True)));self.assertIsNone(self.view(False))


class StandingAuthorityTests(unittest.TestCase):
    def test_valid_bound_decision_and_reject_tamper(self):
        with tempfile.TemporaryDirectory() as folder:
            d=Path(folder)/'decision';d.write_text('user grants native execution')
            p=Path(folder)/'authority';p.write_text(json.dumps(dict(approved=True,mission='same',user_decision=dict(path=str(d),sha256=module.sha(d.read_bytes())))))
            q=dict(mission_id='same',standing_authorization=dict(path=str(p),sha256=module.sha(p.read_bytes())))
            self.assertIsNotNone(module.standing_authority(q));d.write_text('tampered');self.assertIsNone(module.standing_authority(q))
    def test_new_authority_does_not_close_scientific_gates(self):
        q=module.seed_queue(dict(mission_id='same',original_requests=[],native_deadline_epoch=0))
        q['standing_authorization']=dict(path='actual-authority')
        tasks={t['id']:t for t in q['tasks']};tasks['official_training']['state']='AUTHORIZATION_REQUIRED'
        with patch.object(module,'standing_authority',return_value=dict(approved=True)):module.apply_standing_authority(q,1234)
        self.assertEqual(tasks['future_native_grant']['state'],'PASS')
        self.assertEqual(tasks['official_training']['state'],'BLOCKED')
        self.assertFalse(q['official_training']);self.assertTrue(q['official_training_authorized'])
    def test_does_not_reset_actual_official_execution(self):
        q=module.seed_queue(dict(mission_id='same',original_requests=[],native_deadline_epoch=0))
        q['standing_authorization']=dict(path='actual-authority');q['official_training']=True
        task=next(t for t in q['tasks'] if t['id']=='official_training');task['state']='RUNNING'
        with patch.object(module,'standing_authority',return_value=dict(approved=True)):module.apply_standing_authority(q,1234)
        self.assertEqual(task['state'],'RUNNING');self.assertTrue(q['official_training'])
    def test_missing_authority_cannot_override_old_scope(self):
        q=dict(tasks=[],mission_id='same');module.apply_standing_authority(q,1234)
        self.assertNotIn('official_training_authorized',q)


if __name__=='__main__':unittest.main()
