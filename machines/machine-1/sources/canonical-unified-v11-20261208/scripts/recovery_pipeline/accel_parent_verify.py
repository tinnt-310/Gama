"""Run the frozen MCv2 verifier in its own checkout, without altered modules."""
import json
import os
from pathlib import Path
import sys

PARENT=Path(__file__).resolve().parents[4]/'mc_v2_recovery_20261030/source'
os.environ.update(RANR_WORKSPACE=str(PARENT),PYTHONDONTWRITEBYTECODE='1')
sys.path.insert(0,str(PARENT/'src'))
from ranr.gama.mc_transition import verify_certificate
from ranr.gama.headless import provenance
from ranr.paths import digest

path=PARENT.parent/'certificate.json'
verify_certificate(json.loads(path.read_text()))
print(json.dumps(dict(passed=True,source=provenance(),certificate_sha256=digest(path))))
