#!/usr/bin/env python3
"""Execute source-bound engineering evidence. Never grants scientific acceptance."""
import argparse
from dataclasses import replace,asdict
import json
from pathlib import Path
import sys
import traceback
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from ranr.paths import ROOT,write_json,digest
from ranr.gama.headless import RunConfig,provenance,run
from ranr.gama.validation import run_model
from ranr.gama.infrastructure import validate_fleet_traits,validate_robot_state


def execute(folder, suite, modes):
    folder=folder.resolve()
    if folder.exists():
        raise ValueError('Use a new evidence directory; existing evidence is immutable')
    folder.mkdir(parents=True)
    source=provenance()
    write_json(folder/'registration.json',{'kind':'vinfast_infrastructure_engineering','source':source,
        'suite':suite,'modes':modes,'scientific_acceptance':False,
        'criteria':'native assertion markers, exact fleet allocation, independent energy audit, unchanged execution source'})
    results=[]
    for mode in modes:
        jobs=[('episode',None,None,None)] if suite=='smoke' else [
            ('fleet','models/tests/VinfastFleetNative.gaml','vinfast_fleet_native','VINFAST_NATIVE_FLEET_PASS'),
            ('service','models/tests/VinfastServiceNative.gaml','vinfast_service_native','VINFAST_NATIVE_SERVICE_PASS'),
            ('prediction','models/tests/VinfastPredictionNative.gaml','vinfast_prediction_native','VINFAST_NATIVE_PREDICTION_PASS')]
        if suite=='fixtures' and mode=='mobile_robot':
            jobs.append(('recharge','models/tests/VinfastRechargeNative.gaml','vinfast_native_recharge','VINFAST_NATIVE_RECHARGE_PASS'))
        for kind,model,experiment,marker in jobs:
            name=mode+'_'+kind
            try:
                if kind=='episode':
                    config=replace(RunConfig.load(ROOT/'configs/gama/S01_smoke.json'),charging_system_mode=mode)
                    write_json(folder/(name+'_config.json'),asdict(config))
                    from ranr.gama.native_dispatch import NativeDispatcher
                    metrics=NativeDispatcher(source=source).evaluate(config,[0.]*20,folder/name)
                    result={'mode':mode,'kind':kind,'passed':True,'metrics':metrics}
                else:
                    output=folder/(name+'.json')
                    parameters={'fixture_output':('STRING',str(output)),'charging_system_mode':('STRING',mode)}
                    if kind=='fleet':
                        parameters.update(ranr_managed_session=('BOOLEAN','false'),ranr_output=('STRING',str(folder/(name+'_raw'))),ranr_run_id=('STRING',name))
                    console=run_model(model,experiment,2,marker,parameters,seed=77123,resource_output=folder/(name+'_resources.json'))
                    (folder/(name+'.console.log')).write_text(console)
                    record=json.loads(output.read_text())
                    if kind=='fleet':validate_fleet_traits(record['traits'],1000,700)
                    if kind=='service' and mode=='mobile_robot':validate_robot_state(record['robot_state'])
                    if kind=='recharge':validate_robot_state(record)
                    result={'mode':mode,'kind':kind,'passed':True,'sha256':digest(output)}
            except Exception as error:
                (folder/(name+'.failure.log')).write_text(traceback.format_exc())
                result={'mode':mode,'kind':kind,'passed':False,'error':str(error)[-2000:]}
            results.append(result);write_json(folder/'results.json',results)
            print(json.dumps({k:v for k,v in result.items() if k!='metrics'}),flush=True)
    unchanged=provenance()==source
    receipt={'kind':'engineering_verification','source_unchanged':unchanged,'passed':unchanged and all(r['passed'] for r in results),
             'results':results,'scientific_acceptance':False,'registration_sha256':digest(folder/'registration.json')}
    write_json(folder/'receipt.json',receipt)
    return receipt

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--suite',choices=['fixtures','smoke'],default='fixtures')
    p.add_argument('--mode',choices=['both','fixed_station','mobile_robot'],default='both')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();result=execute(a.output,a.suite,['fixed_station','mobile_robot'] if a.mode=='both' else [a.mode])
    raise SystemExit(0 if result['passed'] else 1)
