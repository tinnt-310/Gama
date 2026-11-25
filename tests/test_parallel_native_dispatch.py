"""Engineering-only fake episodes exercise the real CMA, dispatch and recovery."""
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import json
import pickle
import threading
import time
import unittest
import cma
import test_gama_optimizer_resume as fixture
SOURCE, fp = fixture.SOURCE, fixture.fp
from ranr.gama import training as tr, headless as hd
from ranr.gama.native_dispatch import NativeDispatcher, immutable_json
from ranr.gama.standing_authority import bind_authority
from ranr.gama.concurrency import ordered_map, output_lock
from ranr.paths import digest


class DispatchTests(unittest.TestCase):
    setUp = fixture.OptimizerTests.setUp
    validate = fixture.OptimizerTests.validate
    native = fixture.OptimizerTests.native
    run_train = fixture.OptimizerTests.run_train
    checkpoint = fixture.OptimizerTests.checkpoint

    def authority(self):
        decision=self.base/'decision.txt';decision.write_text('Explicit engineering authority fixture')
        path=self.base/'authority.json'
        path.write_text(json.dumps(dict(mission='gama-ranr-exploratory-20261121',approved=True,
            scientific_acceptance_required=True,
            user_decision=dict(path=str(decision),sha256=digest(decision)))))
        return path

    def test_atomic_receipt_conflict_never_overwrites(self):
        path=self.base/'receipt.json';immutable_json(path,dict(value=1));before=path.read_bytes()
        immutable_json(path,dict(value=1))
        with self.assertRaisesRegex(ValueError,'conflict'):immutable_json(path,dict(value=2))
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(list(self.base.glob('.receipt.json*')),[])

    def test_sealed_run_before_receipt_crash_reuses_without_native_episode(self):
        dispatcher=NativeDispatcher(source=SOURCE,native_runner=self.native)
        target=self.base/'episode'
        with patch('ranr.gama.native_dispatch.immutable_json',side_effect=OSError('publication crash')):
            with self.assertRaisesRegex(OSError,'publication crash'):
                dispatcher.evaluate(self.config,[0.]*20,target)
        self.assertEqual(len(self.new),1)
        before=digest(target/'manifest.json')
        dispatcher.evaluate(self.config,[0.]*20,target)
        self.assertEqual(len(self.new),1);self.assertEqual(len(self.reused),1)
        self.assertEqual(digest(target/'manifest.json'),before)
        receipt=target.parent/'.evaluation_receipts'/'episode.json'
        self.assertTrue(json.loads(receipt.read_text())['engineering_fixture'])
        # Subsequent reuse verifies the receipt plus strict raw artifacts itself.
        dispatcher.evaluate(self.config,[0.]*20,target)
        self.assertEqual(len(self.new),1)

    def test_receipt_config_seed_and_artifact_tamper_fail_closed(self):
        dispatcher=NativeDispatcher(source=SOURCE,native_runner=self.native)
        target=self.base/'episode';dispatcher.evaluate(self.config,[0.]*20,target)
        with self.assertRaisesRegex(ValueError,'identity changed'):
            dispatcher.evaluate(replace(self.config,seed=self.config.seed+1),[0.]*20,target)
        (target/'metrics.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'artifact changed'):
            dispatcher.evaluate(self.config,[0.]*20,target)
        self.assertEqual(len(self.new),1)

    def test_duplicate_outputs_and_live_dispatch_owner_rejected(self):
        dispatcher=NativeDispatcher(source=SOURCE,native_runner=self.native)
        target=self.base/'episode';job=(self.config,[0.]*20,target)
        with self.assertRaisesRegex(ValueError,'Duplicate'):dispatcher.map([job,job],2)
        with output_lock(target.parent/('.'+target.name+'.dispatch')):
            with self.assertRaises(BlockingIOError):dispatcher.evaluate(*job)
        self.assertEqual(self.new,[])

    def test_bounded_three_workers_ordered_results_and_revocation(self):
        authority=bind_authority(self.authority());active=0;peak=0;lock=threading.Lock()
        def execute(index):
            nonlocal active,peak
            with lock:active+=1;peak=max(peak,active)
            time.sleep(.01*(4-index%3))
            with lock:active-=1
            return index
        self.assertEqual(ordered_map(execute,range(9),3,standing_authority=authority),list(range(9)))
        self.assertEqual(peak,3)
        with self.assertRaisesRegex(ValueError,'one or two'):ordered_map(execute,[],3)
        Path(authority['path']).write_text('{}')
        with self.assertRaisesRegex(ValueError,'authority changed'):
            ordered_map(execute,[1],3,standing_authority=authority)

    def test_training_allowance_legacy_cap_and_bound_authority(self):
        with self.assertRaises(ValueError):tr.training_limit(dict(hours=73))
        authority=bind_authority(self.authority())
        self.assertEqual(tr.training_limit(dict(hours=100),standing_authority=authority),360000)
        for hours in [0,-1,float('inf'),float('nan')]:
            with self.assertRaises(ValueError):tr.training_limit(dict(hours=hours),standing_authority=authority)

    def test_exception_after_tell_mutation_never_persists_partial_update(self):
        original=cma.CMAEvolutionStrategy.tell
        def fail_after_mutation(optimizer,*args,**kwargs):
            original(optimizer,*args,**kwargs)
            raise RuntimeError('after tell mutation')
        with patch.object(cma.CMAEvolutionStrategy,'tell',fail_after_mutation):
            with self.assertRaisesRegex(RuntimeError,'after tell mutation'):self.run_train()
        state=self.checkpoint();slot=state['slots'][0]
        self.assertEqual(slot['optimizer'].countiter,0)
        self.assertEqual(slot['generation'],0);self.assertEqual(slot['evaluations'],0)
        self.assertIsNotNone(slot['pending']);self.assertEqual(len(self.new),96)
        pending=fp(slot['pending']);rng=fp(slot['rng'])
        self.run_train(resume=True)
        state=self.checkpoint()
        self.assertEqual([s['optimizer'].countiter for s in state['slots']],[1]*4)
        self.assertEqual(len(self.new),408)
        self.assertEqual(len(list(self.out.rglob('.evaluation_receipts/*.json'))),408)
        self.assertTrue(list((self.out/'checkpoint_receipts').glob('*.pkl')))

    def test_exception_after_ask_mutation_never_persists_partial_ask(self):
        original=cma.CMAEvolutionStrategy.ask
        def fail_after_mutation(optimizer,*args,**kwargs):
            original(optimizer,*args,**kwargs)
            raise RuntimeError('after ask mutation')
        with patch.object(cma.CMAEvolutionStrategy,'ask',fail_after_mutation):
            with self.assertRaisesRegex(RuntimeError,'after ask mutation'):self.run_train()
        slot=self.checkpoint()['slots'][0]
        self.assertIsNone(slot['pending']);self.assertEqual(slot['optimizer'].countiter,0)
        self.assertEqual(len(self.new),0)
        self.run_train(resume=True)
        self.assertEqual([s['optimizer'].countiter for s in self.checkpoint()['slots']],[1]*4)

    def test_worker_failure_stops_admission_and_joins_live_work(self):
        started=[];finished=[];gate=threading.Event()
        def execute(index):
            started.append(index)
            if index==0:
                gate.wait(1)
                raise RuntimeError('worker failed')
            gate.set();time.sleep(.02);finished.append(index);return index
        with self.assertRaisesRegex(RuntimeError,'worker failed'):
            ordered_map(execute,range(20),2)
        self.assertEqual(set(started),{0,1})
        self.assertEqual(finished,[1])

    def test_official_training_rejects_engineering_executor_before_checkpoint(self):
        with self.assertRaisesRegex(ValueError,'native headless runner'):
            tr.train(self.config,self.out,self.budget,native_runner=self.native)
        self.assertFalse((self.out/'checkpoint.pkl').exists())

    def test_evaluation_locks_models_before_dispatch_and_rejects_drift(self):
        from ranr.gama import evaluation as ev
        calibration=self.base/'calibration.json';calibration.write_text('{}')
        config=replace(self.config,development=False,calibration=str(calibration))
        models=self.base/'models';models.mkdir()
        (models/'registration.json').write_text(json.dumps(dict(status='complete',profile='research',source=SOURCE)))
        for method in hd.METHODS:
            (models/method).mkdir();(models/method/'parameters.json').write_text('{}')
        folder=self.base/'heldout'
        def jobs(*args,**kwargs):
            lock=json.loads((folder/'model_protocol_lock.json').read_text())
            self.assertEqual(lock['seeds'],list(ev.EVALUATION_SEEDS))
            self.assertEqual(lock['source'],SOURCE)
            self.assertEqual(set(lock['models_sha256']),set(hd.METHODS))
            return []
        with patch.object(ev,'provenance',return_value=SOURCE),patch.object(ev,'load_model',return_value=[0.]*20),patch.object(ev,'jobs',side_effect=jobs) as dispatch,patch.object(ev,'check_evaluation_grid',return_value=True),patch.object(ev,'report'):
            ev.evaluate_models(config,models,folder)
            self.assertEqual(dispatch.call_count,1)
            (models/'RANR-AW'/'parameters.json').write_text('{"changed":true}')
            with self.assertRaisesRegex(ValueError,'receipt conflict'):
                ev.evaluate_models(config,models,folder)
            self.assertEqual(dispatch.call_count,1)

    def test_official_preflight_rejects_development_without_native_work(self):
        with self.assertRaisesRegex(ValueError,'calibrated configuration'):
            tr.verify_official_prerequisites(self.config,self.budget)
        self.assertEqual(self.new,[])
        self.assertFalse(self.out.exists())
