"""Independent energy/driver checks for the no-outage common-connector profile."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import time


def audit(folder,source):
    folder,source=Path(folder),Path(source);config=json.loads((folder/'configuration.json').read_text())
    if config['station_events']:raise ValueError('This independent feasibility audit is restricted to no-outage runs')
    environment=json.loads((source/'configs/gama/environment.json').read_text());reserve=float(environment['safety_soc_reserve'])
    traits={v['id']:v for v in json.loads((folder/'vehicle_traits.json').read_text())};stations=json.loads((folder/'station_inventory.json').read_text())
    for station in stations:
        powers=list(station['ports'].values()) if config['charging_system_mode']=='fixed_station' else [station['robot_config']['ev_power_kw']]
        assert powers and all(v>0 for v in powers)
    responses={}
    with (folder/'driver_responses.csv').open() as stream:
        for row in csv.DictReader(stream):
            r=json.loads(row['response']);identity=(r['request_id'],r['leg']);assert identity not in responses;responses[identity]=r
    contexts=0;infeasible=0;uncertain=[];counts=Counter()
    if config['behavior_case']!='moderate' or config['case']!='normal':raise ValueError('Register separate behavior-probability oracle for this condition')
    response_count=len(responses)
    for response in responses.values():
        assert abs(response['compliance_probability']-config['compliance'])<1e-8
        assert abs(response['defer_probability']-config['defer_probability'])<1e-8 and abs(response['decline_probability']-config['decline_probability'])<1e-8
        counts[response['response_status']]+=1
    with (folder/'calibration_contexts.csv').open() as stream:
        for row in csv.DictReader(stream):
            c=json.loads(row['context']);t=traits[c['vehicle_id']];response=responses.pop((c['request_id'],c['leg']))
            assert c['capacity']==t['battery_capacity_kwh'] and c['max_kw']==t['max_kw']
            assert c['recommended']==response['recommended'] and c['chosen']==response['chosen'] and c['participating']==response['participating']
            if config['behavior_case']!='moderate' or config['case']!='normal':raise ValueError('Register separate behavior-probability oracle for this condition')
            assert abs(response['compliance_probability']-config['compliance'])<1e-8
            assert abs(response['defer_probability']-config['defer_probability'])<1e-8 and abs(response['decline_probability']-config['decline_probability'])<1e-8
            for sid,(distance,travel) in enumerate(zip(c['distances'],c['travel'])):
                surplus=c['soc']*c['capacity']/100-distance*t['consumption_kwh_km']/1000-reserve*c['capacity']/100
                feasible=distance>=0 and sid not in c['unavailable_sids'] and surplus>=0
                if distance>=0 and abs(surplus)<1e-7:uncertain.append(dict(request_id=c['request_id'],leg=c['leg'],sid=sid,surplus=surplus));continue
                if (travel>=0)!=feasible:raise ValueError('Energy/reachability feasibility mask mismatch: '+c['request_id']+':'+str(sid))
                if feasible and abs(travel-distance/(config['ev_speed_kmh']*1000/60))>1e-7:raise ValueError('Travel units or speed mismatch')
                infeasible+=not feasible
            if c['chosen']>=0:assert c['travel'][c['chosen']]>=0
            contexts+=1
    unmatched=[r for r in responses.values() if config['warmup_minutes']<=r['at']<config['warmup_minutes']+config['measure_minutes']]
    if unmatched:raise ValueError('Measured driver responses missing paired contexts')
    if uncertain:raise ValueError('Serialized energy boundary unresolved: '+repr(uncertain[:3]))
    return dict(passed=True,contexts=contexts,total_driver_responses=response_count,warmup_responses_without_context=len(responses),infeasible_station_entries=infeasible,response_statuses=dict(counts),energy_boundary_unresolved=0,
                scope='No outage, positive station power and common CCS2 connector profile. Independent per-EV energy reserve, reachable/blocked station masks, travel units, response/context join and moderate compliance/defer/decline probabilities. Graph and keyed behavior branch oracles are separate.')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--folder',type=Path,required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args();result=audit(args.folder,args.source);result['at']=time.time();args.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
