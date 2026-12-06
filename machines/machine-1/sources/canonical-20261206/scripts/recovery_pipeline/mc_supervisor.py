
if __name__ == '__main__':
    raise SystemExit('Historical recovery entry retired in this checkout. Use scripts/ranr_checked.py pipeline.')

"""Persistent MC v2 entry; official recovery never creates a fresh budget.

The historical controller's fresh ownership boundary forbids existing official
inputs. Official resume uses its strict official() verifier under the same
legacy locks, with a separate explicit non-fresh boundary here.
"""
from pathlib import Path
import fcntl
import json
import os
import sys
import time
import traceback
import controller as c


def choose_mode(state,official_exists):
    c.require(state.get('status') not in ('failed','blocked','complete','budget_limited'),
        'Terminal/failure state needs reconciliation; no automatic retry')
    return 'resume' if official_exists else 'run'


def receipt():
    path=c.ROOT/'supervisor_engineering.json'
    proof=c.load(path)
    c.require(proof.get('passed') is True and proof.get('native_acceptance') is False
        and proof['source']==c.provenance()
        and proof['script_sha256']==c.digest(Path(__file__)),
        'MC supervisor engineering receipt missing/stale')
    for item in proof['dependencies']:c.verify_reference(item)


def resume_official():
    from ranr.gama.training_time import still_alive
    reg=c.load(c.ROOT/'registration.json')
    with (c.ROOT/'.worker.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        c.check(reg,require_hold=False)
        snapshot=c.ownership_snapshot()
        c.require(not c.original_busy(snapshot),'Existing owner prevents official recovery')
        c.check_scientific_stop(snapshot)
        producer=c.load(c.ROOT/'native_producer/state.json')
        c.require(producer['status']=='complete' and not still_alive(producer['owner']),
            'Native producer still owns pending MC work')
        c.require((c.BASE/'official_training/inputs_frozen.json').is_file(),
            'Official resume requires existing frozen inputs; cannot initialize a new budget')
        c.wait_capacity(c.load(c.ROOT/'benchmark/budget.json')['workers'])
        with c.legacy_locks() as streams:
            c.require(not c.original_busy(c.ownership_snapshot()),'Owner changed during official recovery')
            c.official(reg,streams,resume=True)


def main():
    receipt()
    state=c.load(c.ROOT/'state.json')
    mode=choose_mode(state,(c.BASE/'official_training/inputs_frozen.json').exists())
    if mode=='run':
        # Prevent the crash window between a rejected native result and the
        # parent's terminal state from silently replaying a failed evaluation.
        for phase in ('benchmark','predictive','native_smoke','development','design'):
            for path in (c.ROOT/phase).rglob('manifest.json'):
                row=c.load(path)
                reason=row.get('failure_reason',row.get('error',''))
                c.require(row.get('status')!='failed' or 'Training termination requested' in reason,
                    'Recorded failed native evaluation needs review: '+str(path))
        sys.argv=[str(Path(c.__file__)),'run']
        c.main()
    else:
        try:resume_official()
        except BaseException as error:
            c.write_json(c.ROOT/'diagnostic.json',dict(error=str(error),at=time.time(),
                traceback=traceback.format_exc(),automatic_retry=False))
            c.status('fail_stop',status='failed',training_ready=False,official_training='BLOCKED',
                reason=str(error),automatic_retry=False)
            raise


if __name__=='__main__':main()
