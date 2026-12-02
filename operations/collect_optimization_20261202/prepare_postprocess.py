"""Append post-collection tasks after the verified profile producer registers data runs."""
import hashlib
import json
from pathlib import Path
H=Path(__file__).resolve().parent
P=json.loads((H/'BENCHMARK_PLAN.json').read_text())

def ref(p):return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())

full=json.loads((H/'FULL_COLLECTION_TASKS.json').read_text());tasks=[];python='/home/tinnt/Gama_Workspace/Nha Trang CSs planning/.venv/bin/python'
for parent in full['tasks']:
    mode=parent['command'][parent['command'].index('--mode')+1];identity='W03_TRAIN_PRIOR_'+mode.upper()+'_9B0_20261202';out=H/'train_prior_v1'/mode
    tasks.append(dict(id=identity,worker='W03',priority=0,execution_type='OFFLINE',source=P['source'],dependencies=[parent['id']],
        command=[python,'-B',str(H/'postprocess_data.py'),'--mode',mode],cwd=str(H),environment=parent['environment'],
        resources=dict(RAM_bytes=2*1024**3,JVMs=0,CPU_affinity=[30]),retry_policy=dict(maximum_retries=0),
        input_refs=[ref(H/n) for n in ['postprocess_data.py','run_collection_v2.py','audit_feasibility.py','BENCHMARK_PLAN.json']],
        checkpoint_writes=[str(out)],outputs=[dict(path=str(out/'RECEIPT.json'),kind='SEALED_DIAGNOSTIC_MANIFEST',accepted_states=['SINGLE_EPISODE_TRAIN_PRIOR_BUILT'],expected_identity=dict(passed=True,independent_episodes=1,MODEL=False,calibration_acceptance=False))],
        claim_scope='Build separate experimental train-only prior from exactly one complete Shortest Path episode; no calibration or predictive acceptance.'))
out=H/'data_summary_v1';template={**tasks[0]};template.update(id='W03_PAIRED_SHORTEST_DATA_SUMMARY_9B0_20261202',dependencies=[t['id'] for t in tasks],command=[python,'-B',str(H/'postprocess_data.py'),'--summary'],checkpoint_writes=[str(out)],outputs=[dict(path=str(out/'RECEIPT.json'),kind='SEALED_DIAGNOSTIC_MANIFEST',accepted_states=['PAIRED_SHORTEST_TRAIN_DATA_VERIFIED'],expected_identity=dict(passed=True,physical_minutes_total=8640,exogenous_inputs_matched=True,MODEL=False,calibration_acceptance=False))],claim_scope='Verify paired exogenous inputs and consolidate resource, raw data and experimental prior counts. No method superiority or scientific acceptance.');tasks.append(template)
(H/'POSTPROCESS_TASKS.json').write_text(json.dumps(dict(mission=full['mission'],tasks=tasks),indent=2)+'\n')
