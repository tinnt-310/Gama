"""Fresh-worker regression for real-size quoted robot snapshots."""
import os
from pathlib import Path
import subprocess
import sys
from ranr.paths import ROOT


def test_large_robot_snapshot_preserves_payload_and_exact_timestamp():
    code = r'''import csv, io, json
csv.field_size_limit(131072)
import ranr.gama
payload = json.dumps({"robots": [{"id": i, "state": "CHARGING_EV", "request": "x"*256} for i in range(700)], "time_seconds_hex": float(4.125).hex()})
assert len(payload) > 131072
stream = io.StringIO()
writer = csv.writer(stream)
writer.writerow(["station", "snapshot", "timestamp"])
writer.writerow(["cs_1", payload, "4.125"])
stream.seek(0)
row = next(csv.DictReader(stream))
assert row["snapshot"] == payload and row["timestamp"] == "4.125"
assert json.loads(row["snapshot"])["time_seconds_hex"] == float(4.125).hex()
'''
    env = dict(os.environ, PYTHONPATH=str(ROOT/"src"), RANR_WORKSPACE=str(ROOT))
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
