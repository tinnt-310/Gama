"""Run deterministic audits and report only after the fresh producer and qualified pair pass."""
import json
import os
from pathlib import Path
import subprocess
import time

BASE = Path(__file__).resolve().parent


def save(status, **fields):
    fields.update(status=status,observed_at=time.time(),scientific_acceptance=False)
    temporary = BASE/'FINALIZATION_STATE.tmp'
    temporary.write_text(json.dumps(fields,indent=2)+'\n')
    temporary.replace(BASE/'FINALIZATION_STATE.json')


def main():
    save('WAITING_FOR_VERIFIED_RECOVERY_PAIR')
    while True:
        state = json.loads((BASE/'CAMPAIGN_STATE.json').read_text())
        if state['status']=='COMPLETE':
            break
        if state['status']!='RUNNING':
            save('COLLECTION_REQUIRES_REVIEW',campaign_status=state['status'])
            return
        time.sleep(60)
    save('ANALYZING_VERIFIED_PAIR')
    source = BASE/'source'
    environment = dict(os.environ,RANR_WORKSPACE=str(source),PYTHONPATH=str(source/'src'),
                       PYTHONDONTWRITEBYTECODE='1')
    with (BASE/'POST_ANALYSIS.log').open('a') as log:
        result = subprocess.run([str(source/'.venv/bin/python'),'-B',str(BASE/'post_analysis.py')],
                                cwd=BASE,env=environment,stdout=log,stderr=subprocess.STDOUT)
    save('COMPLETE' if result.returncode==0 else 'ANALYSIS_REQUIRES_REVIEW',returncode=result.returncode)


if __name__=='__main__':
    main()
