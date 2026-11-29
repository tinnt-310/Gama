"""Registered new-source R01/R03 and paired native H; no fitting or held-out."""
from pathlib import Path
from dataclasses import asdict,replace
import json
import time

from ranr.paths import write_json,digest
from ranr.gama.headless import provenance,run
from ranr.gama.evidence import reference,verify_reference
from ranr.gama.predictive_validation import extract,select_counterfactuals,summarize
from .counterfactual import prepare,execute as replay,MODEL

from ranr.paths import ROOT
BASE=ROOT.parent.parent


def protocol_inputs(protocol_path=None, execution_design_path=None):
    """Resolve explicitly registered artifacts without changing scientific scope.

    Historical checkouts keep their original relative defaults. Relocated
    research checkouts must pass the authoritative files explicitly; the design
    must still reference the exact preregistration path and bytes.
    """
    protocol_path=Path(protocol_path) if protocol_path is not None else BASE/'R01_R03_PREREGISTRATION.json'
    design_path=Path(execution_design_path) if execution_design_path is not None else BASE/'R01_EXECUTION_DESIGN.json'
    protocol=json.loads(protocol_path.read_text())
    if (protocol.get('kind')!='preregistered_physical_predictive_validation'
            or protocol['validation_seeds']!=list(range(920001,920007)) or protocol['cases']!=['normal','high','burst']
            or protocol['methods']!=['RANR-AW','No-Prediction']):
        raise ValueError('Registered predictive split/methods/scenarios changed')
    design=json.loads(design_path.read_text())
    if design.get('kind')!='locked_execution_design' or design.get('protocol')!=reference(protocol_path):
        raise ValueError('Predictive execution design must bind the exact preregistration')
    return protocol_path,design_path,protocol


def execute(config,folder,status,check,workers=2,*,protocol_path=None,execution_design_path=None):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    protocol_path,design_path,protocol=protocol_inputs(protocol_path,execution_design_path)
    settings=[replace(config,seed=seed,case=case,method=method,trace=True,development=True,calibrating=False)
        for case in protocol['cases'] for seed in protocol['validation_seeds'] for method in protocol['methods']]
    registration=dict(source=provenance(),protocol=reference(protocol_path),execution_design=reference(design_path),
        configs=[asdict(c) for c in settings],parameter_policy='zero 20-dimensional pre-training vector; no fitting',
        calibration_sha256=digest(Path(config.calibration)),
        calibration_import=reference(Path(config.calibration_import_certificate)) if config.calibration_import_certificate else None)
    registered=folder/'registration.json'
    if registered.exists() and json.loads(registered.read_text())!=registration:
        raise ValueError('New-source predictive registration changed')
    if not registered.exists():write_json(registered,registration)
    runner=run
    rows=[];counts=[];dependencies=[reference(registered)];paired={}
    def episode(setting):
        check();target=folder/'runs'/setting.case/str(setting.seed)/setting.method
        status('native_predictive_episode',case=setting.case,seed=setting.seed,method=setting.method,output=str(target))
        metrics=runner(setting,[0.]*20,target,resume=target.exists())
        exog=[metrics['exogenous_hash'],metrics['planned_ev_days']]
        extracted,cohort=extract(target)
        selected=select_counterfactuals(extracted,setting.seed,setting.case,setting.method)
        cohort.update(counterfactual_selected=len(selected),counterfactual_ineligible=sum(
            r['arrival_min']>r['horizon_end'] or r['horizon_end']>r['observation_end'] for r in extracted))
        count=dict(seed=setting.seed,case=setting.case,method=setting.method,counts=cohort)
        episode_dependencies=[]
        physical={}
        for index in range(0,len(selected),8):
            check();batch=folder/'counterfactual'/setting.case/str(setting.seed)/setting.method/f'{index:04d}'
            batch.mkdir(parents=True,exist_ok=True)
            input_path=batch/'input.json';output_path=batch/'output.json';proof_path=batch/'evidence.json'
            status('native_paired_counterfactual',case=setting.case,seed=setting.seed,method=setting.method,batch=index//8)
            if proof_path.exists():
                proof=json.loads(proof_path.read_text())
                if (proof.get('passed') is not True or proof['source']!=provenance()
                        or proof['input_sha256']!=digest(input_path) or proof['output_sha256']!=digest(output_path)
                        or proof['model_sha256']!=digest(MODEL)):
                    raise ValueError('Paired native evidence changed')
                verify_reference(proof['resources'])
            else:
                if input_path.exists() or output_path.exists():
                    archive=batch.parent/'_incomplete'/f'{batch.name}_{time.time_ns()}'
                    archive.parent.mkdir(parents=True,exist_ok=True);batch.rename(archive);batch.mkdir()
                prepare(target,selected[index:index+8],input_path)
                proof=replay(input_path,output_path,proof_path)
            episode_dependencies.append(reference(proof_path))
            for row in proof['rows']:physical[(row['request_id'],row['leg'])]=row['physical_H']
        for row in extracted:
            key=(row['request_id'],row['leg'])
            if key in physical:row['physical_H']=physical[key]
        summary=folder/'extracted'/setting.case/str(setting.seed)/(setting.method+'.json')
        write_json(summary,dict(rows=extracted,counts=cohort,source=provenance(),manifest=reference(target/'manifest.json')))
        review=target/'fitness_validation.json'
        episode_dependencies.extend([reference(target/'manifest.json'),reference(review),reference(summary)])
        return setting,exog,extracted,count,episode_dependencies
    from .concurrency import ordered_batches
    for batch in ordered_batches(episode,settings,workers,before_launch=check):
        for setting,exog,extracted,count,episode_dependencies in batch:
            key=(setting.case,setting.seed)
            if key in paired and paired[key]!=exog:
                raise ValueError('Predictive methods do not share exogenous conditions')
            paired[key]=exog
            rows.extend(extracted);counts.append(count);dependencies.extend(episode_dependencies)
        write_json(folder/'progress.json',dict(source=provenance(),completed_episodes=len(counts),registered_episodes=36,
            last=dict(case=setting.case,seed=setting.seed,method=setting.method),updated_at=time.time()))
    result=summarize(rows,counts)
    result.update(source=provenance(),protocol=reference(protocol_path),execution_design=reference(design_path),
                  registration=reference(registered),dependencies=dependencies)
    write_json(folder/'acceptance.json',result)
    if not result['passed']:
        raise ValueError('Scientific R01/R03 gate '+result['status']+'; see '+str(folder/'acceptance.json'))
    return result
