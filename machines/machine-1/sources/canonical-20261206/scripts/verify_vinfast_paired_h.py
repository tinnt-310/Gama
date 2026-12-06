import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from pathlib import Path
from ranr.paths import ROOT,write_json,digest
from ranr.gama.counterfactual import execute
from ranr.gama.infrastructure import station_config
from ranr.gama.headless import provenance
import json,traceback
import argparse
p=argparse.ArgumentParser(description='Independent closed-form native paired service replay; no global acceptance')
p.add_argument('--output',type=Path,required=True)
a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
source=provenance();write_json(out/'registration.json',{'scope':'independent closed-form fractional paired replay, not full episode H acceptance','source':source})
results=[]
for mode in ['fixed_station','mobile_robot']:
 c={**station_config('cs_1'),'robots':1,'parking':2}
 operations=[dict(operation='arrival',identity='probe',at=.125/60,station_index=0,energy=1.,max_kw=24.,capacity=18.64,soc=50.),
             dict(operation='arrival',identity='inserted_other',at=30.125/60,station_index=0,energy=1.,max_kw=24.,capacity=18.64,soc=50.),
             dict(operation='arrival',identity='control_other',at=30.125/60,station_index=1,energy=1.,max_kw=24.,capacity=18.64,soc=50.)]
 if mode=='mobile_robot':
  expected={'probe':70/60,'inserted_other':(70+3600/(.9*24)+30+6+30-30)/60,'control_other':70/60}
 else:expected={'probe':0.,'inserted_other':(3600/(.9*24)-30)/60,'control_other':0.}
 payload=dict(input_identity=mode,charging_system_mode=mode,last_operation_min=30.125/60,seed=123,charge_efficiency=.9,taper_soc=[0.,100.],taper_factors=[1.,1.],
  stations=[dict(index=i,powers=[60.],aggregate_kw=60.,robot_config=c) for i in [0,1]],operations=operations,expected_waits=expected,
  comparisons=[dict(request_id='analytical_fixture',leg=1,probe_identity='probe',branches={'0':['inserted_other'],'1':['control_other']})])
 folder=out/mode;folder.mkdir();write_json(folder/'input.json',payload)
 try:
  result=execute(folder/'input.json',folder/'output.json',folder/'proof.json')
  h_expected=expected['inserted_other']-expected['control_other']
  actual=result['rows'][0]['physical_H'];assert abs(actual-h_expected)<1e-7,(actual,h_expected)
  results.append(dict(mode=mode,passed=True,H_min=actual,expected_H_min=h_expected))
 except Exception as error:
  (folder/'failure.log').write_text(traceback.format_exc());results.append(dict(mode=mode,passed=False,error=str(error)[-500:]))
write_json(out/'receipt.json',dict(source_unchanged=provenance()==source,results=results,scientific_acceptance=False));print(results)
