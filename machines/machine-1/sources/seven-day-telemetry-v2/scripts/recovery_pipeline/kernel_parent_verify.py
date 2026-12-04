"""Validate the predecessor using its unchanged code and checkout."""
import os,sys,json
from pathlib import Path
SOURCE=Path(__file__).resolve().parents[2].parent.parent/'mc_accelerated_recovery_20261030/source'
os.environ['RANR_WORKSPACE']=str(SOURCE)
sys.path.insert(0,str(SOURCE/'src'))
from ranr.gama.acceleration_transition import verify_certificate
from ranr.gama.headless import provenance
from ranr.paths import digest
path=SOURCE.parent/'certificate.json'
verify_certificate(json.loads(path.read_text()))
print(json.dumps(dict(passed=True,source=provenance(),certificate_sha256=digest(path))))
