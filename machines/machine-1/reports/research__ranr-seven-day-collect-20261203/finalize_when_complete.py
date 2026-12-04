"""Complete the registered read-only analysis after the Collect controller seals both runs."""
from pathlib import Path
import hashlib
import json
import subprocess
import time

BASE = Path(__file__).resolve().parent


def save(record):
    record['observed_at'] = time.time()
    temporary = BASE / 'FINALIZATION_STATE.tmp'
    temporary.write_text(json.dumps(record, indent=2) + '\n')
    temporary.replace(BASE / 'FINALIZATION_STATE.json')


def main():
    save({'status': 'WAITING_FOR_SEALED_PAIR'})
    while True:
        state = json.loads((BASE / 'CAMPAIGN_STATE.json').read_text())
        if state['status'] == 'COMPLETE':
            break
        if state['status'] != 'RUNNING':
            save({'status': 'COLLECTION_REQUIRES_REVIEW', 'campaign_status': state['status']})
            return
        time.sleep(60)
    analysis = BASE / 'analyze_completed.py'
    identity = hashlib.sha256(analysis.read_bytes()).hexdigest()
    save({'status': 'ANALYZING_SEALED_PAIR', 'analysis_sha256': identity})
    with (BASE / 'FINAL_ANALYSIS.log').open('a') as log:
        result = subprocess.run([str(BASE / 'source/.venv/bin/python'), '-B', str(analysis)],
                                cwd=BASE, stdout=log, stderr=subprocess.STDOUT)
    save({'status': 'COMPLETE' if result.returncode == 0 else 'ANALYSIS_REQUIRES_REVIEW',
          'analysis_returncode': result.returncode, 'analysis_sha256': identity,
          'scientific_acceptance': False})


if __name__ == '__main__':
    main()
