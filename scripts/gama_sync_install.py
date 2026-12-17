#!/usr/bin/env python3
"""Install Linux commands and a separate deterministic systemd publication timer."""
from datetime import datetime
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    home = Path.home()
    backup = ROOT/'outputs/gama_sync/install-backup'/datetime.now().strftime('%Y%m%dT%H%M%S')
    backup.mkdir(parents=True,exist_ok=True)
    binary = home/'.local/bin'
    binary.mkdir(parents=True,exist_ok=True)
    for name in ('pushgama','pullgama','statusgama'):
        source=ROOT/name
        source.chmod(0o755)
        target=binary/name
        if target.is_symlink():
            (backup/(name+'.link')).write_text(str(target.readlink()))
            target.unlink()
        elif target.exists():
            shutil.copy2(target,backup/name)
            target.unlink()
        target.symlink_to(source)
    bashrc=home/'.bashrc'
    block='\n# GAMA sync commands (Linux machine-1)\nexport PATH="$HOME/.local/bin:$PATH"\n'
    if '# GAMA sync commands (Linux machine-1)' not in bashrc.read_text():
        shutil.copy2(bashrc,backup/'bashrc')
        with bashrc.open('a') as stream: stream.write(block)
    units=home/'.config/systemd/user'
    units.mkdir(parents=True,exist_ok=True)
    service='''[Unit]
Description=Publish newly verified GAMA Collect datasets (no LLM)
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -B "@ROOT@/scripts/gama_sync.py" auto
WorkingDirectory=@ROOT@
Environment=GH_DEBUG=
Environment=PATH=/usr/local/bin:/usr/bin:/bin
Nice=15
IOSchedulingClass=idle
CPUWeight=10
MemoryMax=1G
TimeoutStartSec=infinity
UMask=0077
'''.replace('@ROOT@',str(ROOT))
    timer='''[Unit]
Description=Check completed GAMA datasets independently of simulation

[Timer]
OnBootSec=2min
OnUnitInactiveSec=2min
AccuracySec=15s
Unit=gama-publish.service

[Install]
WantedBy=timers.target
'''
    for name,content in [('gama-publish.service',service),('gama-publish.timer',timer)]:
        target=units/name
        if target.exists(): shutil.copy2(target,backup/name)
        target.write_text(content)
    subprocess.run(['systemd-analyze','--user','verify',str(units/'gama-publish.service'),
                    str(units/'gama-publish.timer')],check=True)
    subprocess.run(['systemctl','--user','daemon-reload'],check=True)
    subprocess.run(['systemctl','--user','enable','--now','gama-publish.timer'],check=True)
    subprocess.run(['/usr/bin/python3','-B',str(ROOT/'scripts/gama_sync.py'),'configure'],check=True)
    print(json.dumps(dict(commands=str(binary),timer='gama-publish.timer',backup=str(backup))))


if __name__=='__main__': main()
