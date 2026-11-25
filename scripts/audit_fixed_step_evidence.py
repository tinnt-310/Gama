"""Offline recheck of historical finite native physics; never transfers MODEL.

Reuses exact physical code or explicitly disabled diagnostic hooks, preserving
the historical execution identity. Full-fleet/prediction/calibration acceptance
is deliberately outside the finite fixture scope.
"""
from pathlib import Path
from types import SimpleNamespace
import argparse
import ast
import hashlib
import json
import time

from ranr.paths import ROOT, digest, write_json
from ranr.gama.evidence import reference, verify_reference
from ranr.gama.fixed_step import verify_fixed_step_physics
from ranr.gama.monitoring import classify_console


def normalized_diagnostics(path):
    lines = path.read_text().splitlines()
    return '\n'.join(line.strip() for line in lines if line.strip() and
        'if world.ranr_phase_trace { ask world { do ranr_phase_record(' not in line and
        'if ranr_phase_trace { do ranr_phase_record(v,"spawn_after_configure"); }' not in line and
        line.strip() not in ('bool ranr_phase_trace <- false;', 'action ranr_phase_record(vehicle observed,string phase) {}'))


def action(path, name):
    text = path.read_text()
    start = text.index('action '+name)
    end = text.index('{', start)+1
    depth = 1
    while depth:
        depth += (text[end]=='{')-(text[end]=='}')
        end += 1
    return text[start:end]


def functions(path):
    return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(path.read_text()).body
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}


def sha_text(value):
    return hashlib.sha256(value.encode()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--historical',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--step-seconds',type=float,default=60.)
    args=parser.parse_args()
    old=args.historical.resolve()/'source'
    native_path=old/'outputs/gama_ranr/validation.json'
    energy_path=args.historical.resolve()/'energy_regression.json'
    native=json.loads(native_path.read_text());energy=json.loads(energy_path.read_text())
    within=verify_fixed_step_physics(SimpleNamespace(step_seconds=args.step_seconds),native,energy)
    checked=[];python_metadata_drift={}
    for ref in native['dependencies']:
        fixture=json.loads(verify_reference(ref).read_text())
        if (fixture.get('parameters') or {}).get('step',[None,None])[1]!=args.step_seconds:
            continue
        if (fixture['source']!=native['source'] or fixture['marker'] not in fixture['console']
                or classify_console(fixture['console'])[0]
                or fixture['model_sha256']!=digest(old/fixture['model'])
                or not fixture['resources'] or any(r['exit_code']!=0 for r in fixture['resources'])):
            raise ValueError('Historical native fixture identity/console/resources changed: '+ref['path'])
        for module in fixture['python_execution'].values():
            path=Path(module['path']);relative=str(path.relative_to(old))
            if module['sha256']!=fixture['source']['orchestrator'][relative]:
                raise ValueError('Historical Python execution changed: '+str(path))
            if digest(path)!=module['sha256']:
                # Preserve executed hashes rather than relabel later reporting
                # edits as the executable. Native GAML/model assertions, launcher,
                # actual validation.py, contracts.py, and Java remain strict.
                if relative not in ('src/ranr/gama/evidence.py','src/ranr/gama/controller.py'):
                    raise ValueError('Historical native execution boundary changed: '+str(path))
                python_metadata_drift[relative]=dict(executed_sha256=module['sha256'],
                    current_historical_file=reference(path),scope='Historical reporting/orchestration module changed after suite; retained execution source hash is authoritative. No current-source whole-suite verification claimed.')
        checked.append(ref)
    projections=[]
    def add(relative,a,b,scope):
        projections.append(dict(file=relative,scope=scope,old_sha256=sha_text(a),current_sha256=sha_text(b),
            identical=a==b,original=reference(old/relative),current=reference(ROOT/relative)))
    for relative in ('scripts/java/NativeRoadDriving.java','scripts/java/NativeMobil.java',
                     'configs/gama/environment.json','configs/gama/objective.json','configs/gama/calibration.json'):
        add(relative,(old/relative).read_text(),(ROOT/relative).read_text(),'exact file')
    for relative in ('models/Mobility.gaml','models/ChargingService.gaml','models/ranr/Fleet.gaml'):
        add(relative,normalized_diagnostics(old/relative),normalized_diagnostics(ROOT/relative),
            'exact nonblank stripped source after removing only named inactive phase trace hooks; phase_trace must remain false')
    for name in ('ranr_advance_physics','ranr_register_attempt','ranr_collect_terminal_events'):
        relative='models/ranr/Runtime.gaml'
        add(relative,action(old/relative,name),action(ROOT/relative,name),'exact physical action '+name)
    relative='src/ranr/gama/contracts.py'
    before,after=functions(old/relative),functions(ROOT/relative)
    for name in ('validate_charging_ledger','validate_physical_records','validate_fitness','recompute_intent_metrics',
                 'aggregate_fitness','rank_fitness_vectors','validate_objective_identity'):
        add(relative,before[name],after[name],'exact validator/objective AST '+name)
    for ref in checked:
        fixture=json.loads(verify_reference(ref).read_text());relative=fixture['model']
        add(relative,(old/relative).read_text(),(ROOT/relative).read_text(),'exact native fixture')
    reusable=all(p['identical'] for p in projections)
    record=dict(kind='bounded_fixed_step_native_evidence_audit',at=time.time(),
        status='FINITE_WITHIN_STEP_REUSE_COMPATIBLE' if reusable else 'SOURCE_DELTA_REQUIRES_TARGETED_REVIEW',
        historical_execution_source=native['source'],historical_native_validation=reference(native_path),
        historical_energy_regression=reference(energy_path),within_step_recheck=within,
        selected_native_fixture_count=len(checked),native_fixtures=checked,source_projection=projections,
        historical_python_metadata_drift=python_metadata_drift,
        scope='Historical finite physical fixture PASS, unchanged physical implementation and strict F04/objective bodies only; no empirical prediction/calibration acceptance transfer',
        conditions=['ranr_phase_trace=false','P03 source reorder not integrated',
                    'Whole-fleet chronology/cohort evidence comes from separately sealed same-source60s native outcomes'],
        native_runs_started=0,Java_compilation_performed=False,global_source_equivalence=False,
        MODEL=False,canonical_timestep_frozen=False,official_training=False)
    write_json(args.output,record)
    print(json.dumps(dict(status=record['status'],selected_native_fixture_count=len(checked),
        nonmatching_projections=[p['scope']+':'+p['file'] for p in projections if not p['identical']],output=str(args.output))))


if __name__=='__main__':
    main()
