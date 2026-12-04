"""Record inexpensive runtime evidence without attaching to or controlling any JVM."""
import json
from pathlib import Path
import shutil
import time

BASE = Path(__file__).resolve().parent


def main():
    while True:
        state = json.loads((BASE / 'CAMPAIGN_STATE.json').read_text())
        memory = {}
        for line in Path('/proc/meminfo').read_text().splitlines():
            name, value = line.split(':', 1)
            if name in {'MemAvailable', 'SwapFree', 'SwapTotal'}:
                memory[name + '_kib'] = int(value.split()[0])
        pressure = {}
        for kind in ('cpu', 'memory', 'io'):
            path = Path('/proc/pressure') / kind
            if path.exists():
                pressure[kind] = path.read_text().strip()
        record = dict(observed_at=time.time(), controller_updated_at=state['updated_at'],
                      status=state['status'], memory=memory, pressure=pressure,
                      disk_free_bytes=shutil.disk_usage(BASE).free, jobs={})
        for mode, job in state['jobs'].items():
            record['jobs'][mode] = dict(status=job['status'],
                progress=job.get('native_progress'), processes=job.get('owned_processes', []))
        with (BASE / 'RUNTIME_HISTORY.jsonl').open('a') as stream:
            stream.write(json.dumps(record) + '\n')
        if state['status'] != 'RUNNING':
            return
        time.sleep(60)


if __name__ == '__main__':
    main()
