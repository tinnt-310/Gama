"""Run the unmodified5da canonical certificate verifier in its own checkout."""
from pathlib import Path
import json
import os
import sys
BASE=Path(__file__).resolve().parents[4]
PARENT=BASE/'autonomous_integration_20261027/source'
os.environ['RANR_WORKSPACE']=str(PARENT)
os.environ['PYTHONPATH']=str(PARENT/'src')
sys.path.insert(0,str(PARENT/'src'))
from ranr.gama.calibration_import import verify_calibration_import
from ranr.gama.headless import provenance
from ranr.paths import digest
certificate=PARENT.parent/'certificate.json'
proof=verify_calibration_import(certificate)
print(json.dumps(dict(passed=True,source=provenance(),certificate_sha256=digest(certificate))))
