import json
from pathlib import Path
import sys
import time
H=Path(__file__).resolve().parent;P=json.loads((H/'BENCHMARK_PLAN.json').read_text());sys.path.insert(0,P['source']['path']+'/src')
from ranr.gama.validation import run_model
from ranr.paths import digest,write_json
from run_collection_v2 import bound

bound();out=H/'reachability_verified_v1';out.mkdir(exist_ok=False)
console=run_model('models/tests/CollectReachabilityNative.gaml','collect_reachability_native',1,'COLLECT_REACHABILITY_NATIVE_PASS',parameters={'fixture_output':('STRING',str(out/'result.json'))},resource_output=out/'resources.json');(out/'console.log').write_text(console);bound()
write_json(out/'RECEIPT.json',dict(status='REACHABILITY_CALLER_VERIFIED',passed=True,at=time.time(),source=P['source'],MODEL=False,calibration_acceptance=False,
    artifact_hashes={str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file()}))
