"""Synthetic orchestration contracts; never launches GAMA or grants gates."""
from dataclasses import asdict
from pathlib import Path
import json,tempfile,threading,unittest
from unittest.mock import patch
from ranr.gama import predictive as p,benchmarking as b
from ranr.gama.headless import RunConfig,METHODS
from ranr.paths import write_json
from ranr.gama.evidence import reference


class Orchestration(unittest.TestCase):
    def test_full_physical_grid_and_failure_gate_preserved(self):
        for failed in (False,True):
            seen=[];lock=threading.Lock()
            def engine(config,parameters,target,**kw):
                with lock:seen.append((config,parameters))
                return {'step':config.step_seconds}
            def compare(row,ref):return dict(passed=not(failed and row['step']==60),reasons=[])
            with tempfile.TemporaryDirectory() as td,patch.object(b,'run',engine),patch.object(b,'physical_comparison',compare):
                if failed:
                    with self.assertRaisesRegex(ValueError,'60-second'):b.physical_accuracy(RunConfig(development=True),Path(td))
                else:b.physical_accuracy(RunConfig(development=True),Path(td))
                self.assertEqual(len(seen),20)
                self.assertEqual({(c.method,c.step_seconds) for c,_ in seen},{(m,s) for m in METHODS for s in (1,5,10,30,60)})
                self.assertTrue(all(c.seed==900101 and c.case=='burst' and c.warmup_minutes==10 and c.measure_minutes==180 for c,_ in seen))
                self.assertTrue(all(len(t)==(4 if c.method=='Fixed-Weights' else 20) for c,t in seen))

    def predictive(self,base,workers,mismatch=False):
        folder=base/str(workers)
        protocol=dict(kind='preregistered_physical_predictive_validation',validation_seeds=list(range(920001,920007)),cases=['normal','high','burst'],methods=['RANR-AW','No-Prediction'])
        write_json(base/'R01_R03_PREREGISTRATION.json',protocol)
        write_json(base/'R01_EXECUTION_DESIGN.json',dict(kind='locked_execution_design',protocol=reference(base/'R01_R03_PREREGISTRATION.json')))
        for name in ['calibration.json','certificate.json']:write_json(base/name,{})
        def engine(config,theta,target,**kw):
            write_json(target/'manifest.json',{'synthetic_engineering_fixture':True})
            # Only the canonical per-result F04 receipt exists. A dependency on
            # an old external review path must fail through real hashing.
            write_json(target/'fitness_validation.json',{'synthetic_engineering_fixture':True})
            return dict(exogenous_hash=config.method if mismatch else str(config.seed),planned_ev_days=4)
        def extract(target):
            relative=target.relative_to(folder/'runs')
            return [dict(case=relative.parts[0],seed=int(relative.parts[1]),method=relative.parts[2],arrival_min=0.,horizon_end=1.,observation_end=2.,request_id='synthetic',leg=0)],{'sample_count':1}
        def summarize(rows,counts):return dict(passed=True,status='SYNTHETIC',row_order=rows,count_order=counts)
        config=RunConfig(development=True,calibration=str(base/'calibration.json'),calibration_import_certificate=str(base/'certificate.json'))
        with patch.multiple(p,BASE=base,run=engine,extract=extract,select_counterfactuals=lambda *a:[],summarize=summarize):
            return p.execute(config,folder,lambda *a,**k:None,lambda:None,workers)

    def test_36_episode_parallel_reduction_matches_serial_with_canonical_receipts(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            serial=self.predictive(base,1);parallel=self.predictive(base,2)
            self.assertEqual(serial['row_order'],parallel['row_order'])
            self.assertEqual(len(parallel['row_order']),36)
            self.assertEqual(serial['count_order'],parallel['count_order'])

    def test_exogenous_mismatch_between_methods_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError,'exogenous'):self.predictive(Path(td),2,True)


if __name__=='__main__':unittest.main()
