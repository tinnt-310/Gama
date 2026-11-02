"""Review raw completed native MC only; never inherits the failed v1 gate."""
from pathlib import Path
import csv
import json
import shutil
from ranr.paths import ROOT as SOURCE,write_json,digest
from ranr.gama.headless import provenance
from ranr.gama.evidence import reference,verify_reference
from ranr.gama.kernel_transition import verify_certificate,require

ROOT=SOURCE.parent
BASE=ROOT.parent


def prepare_cache():
    proof=verify_certificate(json.loads((ROOT/'certificate.json').read_text()))
    producer=ROOT/'native_producer'
    result=json.loads((producer/'result_32768.json').read_text())
    require(result.get('passed') and result['source']==proof['reviewer_parent_source']
        and result['samples']==32768 and result['rows']==165 and result['full_N_per_probe'],
        'Complete native execution identity/full-N reference missing')
    for item in result['dependencies']:verify_reference(item)
    original=BASE/'heap8_revalidation_20261027/benchmark'
    sources=[*sorted(original.glob('probes_*.csv')),verify_reference(result['merged'])]
    require({int(p.stem.split('_')[-1]) for p in sources}==
        {32,64,128,256,512,1024,2048,4096,8192,16384,32768},'Missing/extra MC sample level')
    folder=ROOT/'benchmark';folder.mkdir(exist_ok=True)
    items=[]
    for path in sources:
        n=int(path.stem.split('_')[-1])
        with path.open() as stream:rows=list(csv.DictReader(stream))
        expected=[(m,str(s),str(p)) for m in ('RANR-AW','No-P2P','No-Prediction')
            for s in range(11) for p in range(5)]
        require([(r['method'],r['station'],r['probe']) for r in rows]==expected
            and int(rows[-1]['queue_calls'])==275*n,'Native reference keys/counts changed')
        target=folder/path.name
        if target.exists():require(digest(target)==digest(path),'Existing MC cache differs')
        else:shutil.copyfile(path,target)
        items.extend([reference(path),reference(target)])
    review=dict(kind='approved_MC_v2_native_cache_review',passed=True,source=provenance(),
        new_reference_execution_source=result['source'],historical_raw_execution_source=proof['parent_source'],
        execution_sources_by_samples={str(int(p.stem.split('_')[-1])):
            (result['source'] if int(p.stem.split('_')[-1])==32768 else proof['parent_source']) for p in sources},
        scope='native_MC_cache_only_not_gate_transfer',
        original_MC_failure_preserved=True,old_gate_adopted=False,calibration=proof['calibration'],
        dependencies=[reference(ROOT/'certificate.json'),reference(producer/'result_32768.json'),
            reference(producer/'cache_preflight.json'),reference(original/'reference_stability.json'),*items])
    write_json(ROOT/'native_MC_review.json',review)
    return review
