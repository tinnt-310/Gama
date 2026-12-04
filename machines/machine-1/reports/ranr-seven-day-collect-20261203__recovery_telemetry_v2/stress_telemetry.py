"""Differential native engine experiment; no city episode, calibration or raw repair."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import subprocess
import time
from ranr.gama.infrastructure import TELEMETRY_TOTALS, station_config, validate_robot_state

BASE = Path(__file__).resolve().parent
OLD = BASE.parent / 'source'
NEW = BASE / 'source'
JDK = Path('/opt/gama-platform/jdk/bin')
config = dict(station_config('cs_6'), metric_from_seconds=21600, metric_until_seconds=626400)
commands = ['C,'+k+','+str(v) for k,v in config.items() if type(v) in (int,float)]
commands += ['I'] + [f'J,v{i},{i*613+.125},24,{[24,50,80,100][i%4]},1e100' for i in range(700)]
commands += ['T,648000,1','S']
payload = '\n'.join(commands) + '\n'
(BASE/'STRESS_INPUT.txt').write_text(payload)


def execute(name, source):
    folder = BASE / ('stress_' + name)
    folder.mkdir(exist_ok=False)
    subprocess.run([str(JDK/'javac'),'-d',str(folder),
                    str(source/'scripts/java/VinfastInfrastructure.java'),
                    str(NEW/'scripts/java/VinfastHarness.java')],check=True,capture_output=True)
    start = time.time()
    with (folder/'state.json').open('w') as out, (folder/'stderr.log').open('w') as err:
        process = subprocess.run(['nice','-n','10',str(JDK/'java'),'-Xmx1024m','-cp',str(folder),
                                  'evstation.ranrkernel.VinfastHarness'],input=payload,text=True,
                                 stdout=out,stderr=err)
    if process.returncode:
        raise ValueError('Native stress failed: '+name)
    state = json.loads((folder/'state.json').read_text())
    failures = None
    try:
        validate_robot_state(state)
    except ValueError as error:
        failures = str(error)
    totals = {}
    for key in TELEMETRY_TOTALS:
        exact = sum((Decimal.from_float(float(r.get(key,0))) for r in state['robots']),Decimal(0))
        totals[key] = dict(reference_decimal=str(exact),
            difference=float(Decimal.from_float(state.get(key,0.))-exact))
    return dict(folder=str(folder),wall_seconds=time.time()-start,
                validation_failure=failures,totals=totals,state=state)


with ThreadPoolExecutor(max_workers=2) as pool:
    futures = {name:pool.submit(execute,name,source) for name,source in [('old',OLD),('new',NEW)]}
    results = {name:future.result() for name,future in futures.items()}

def physical(state):
    return {k:v for k,v in state.items() if k not in TELEMETRY_TOTALS}

equivalent = physical(results['old']['state']) == physical(results['new']['state'])
for result in results.values():
    value = json.dumps(physical(result.pop('state')),sort_keys=True,separators=(',',':')).encode()
    result['physical_digest'] = hashlib.sha256(value).hexdigest()
report = dict(physical_state_jobs_events_bitwise_equivalent=equivalent,
              seconds=648000,physical_substep_seconds=1,scheduled_jobs=700,
              input_sha256=hashlib.sha256(payload.encode()).hexdigest(),results=results,
              original_failed_city_dataset_unchanged=True,scientific_acceptance=False)
(BASE/'NUMERICAL_STRESS_REPORT.json').write_text(json.dumps(report,indent=2)+'\n')
if not equivalent or results['new']['validation_failure']:
    raise ValueError('Corrected numerical implementation lacks strict parity/validity')
print(json.dumps(report),flush=True)
