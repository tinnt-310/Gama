"""Advance only hard-gate-valid profiles from screening to longer matched runs."""
from collections import defaultdict
import json
from pathlib import Path
import random
import statistics
import time
from campaign_v3 import H,P,execute,parity,write,sha


def main():
    screen=json.loads((H/'screen_v3/RECEIPT.json').read_text())
    assert screen['stage_complete'] and screen['source']==P['source']
    groups=defaultdict(list)
    for row in screen['results']:groups[(row['mode'],row['variant'])].append(row)
    candidates={};medians={}
    for mode in ['fixed_station','mobile_robot']:
        valid={variant:rows for (m,variant),rows in groups.items() if m==mode and len(rows)==2 and all(r['valid'] for r in rows)}
        if 'baseline_serial_4g' not in valid:raise ValueError('Screening baseline is not verified for '+mode)
        medians[mode]={v:statistics.median(r['native_simulation_wall_seconds'] for r in rows) for v,rows in valid.items()}
        ranked=sorted([v for v in valid if v!='baseline_serial_4g'],key=lambda v:(medians[mode][v],v))
        candidates[mode]=['baseline_serial_4g',*ranked[:2]]
    runs=[]
    for mode,variants in candidates.items():
        for hour,condition in [(0.,'normal'),(5.5,'rush')]:
            for variant in variants:
                runs.append(dict(mode=mode,variant=variant,seed=810003,initial_hour=hour,condition=condition,minutes=720,
                                 output=str(H/'long_v3'/f'{mode}_{condition}_{variant}')))
    random.Random(20261203).shuffle(runs)
    out=H/'long_v3';out.mkdir(exist_ok=False)
    write(out/'REGISTRATION.json',dict(candidates=candidates,screen_medians=medians,runs=runs,screen_receipt_sha256=sha(H/'screen_v3/RECEIPT.json'),source=P['source'],
        interpretation='Rush is a prespecified stress window, not a claim every station is overloaded. Queue occupancy and waiting evidence must establish actual congestion.'))
    results=[]
    for i,spec in enumerate(runs):
        write(out/'PROGRESS.json',dict(state='RUNNING',index=i,total=len(runs),current=spec,updated_at=time.time(),completed=results))
        results.append(execute(spec));write(out/'RESULTS.json',results)
    baseline={(r['mode'],r['initial_hour']):r for r in results if r['variant']=='baseline_serial_4g'}
    for row in results:
        base=baseline[(row['mode'],row['initial_hour'])]
        row['parity_mismatches']=parity(base['output'],row['output']) if row['valid'] and base['valid'] else ['paired valid baseline missing']
        row['valid']=row['valid'] and not row['parity_mismatches']
    eligible={}
    for mode in candidates:
        eligible[mode]=[v for v in candidates[mode] if all(r['valid'] for r in results if r['mode']==mode and r['variant']==v)]
        if 'baseline_serial_4g' not in eligible[mode]:raise ValueError('Long-run baseline failed; retain evidence, require diagnosis')
    write(out/'RECEIPT.json',dict(status='LONG_BENCHMARK_ANALYZED',stage_complete=True,artifact_hashes={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file() and p!=out/'RECEIPT.json' and p.name!='PROGRESS.json'},source=P['source'],results=results,eligible=eligible,
                                 MODEL=False,calibration_acceptance=False,full_collection_complete=False,official_training=False))
    write(out/'PROGRESS.json',dict(state='SEALED',completed=len(results),updated_at=time.time()))
    print(json.dumps(dict(status='LONG_BENCHMARK_ANALYZED',runs=len(results),eligible=eligible)))


if __name__=='__main__':main()
