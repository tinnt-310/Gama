"""GAMA GUI bridge; performs provenance/analysis only, never simulates vehicles."""
from pathlib import Path
import sys
import os
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ['RANR_WORKSPACE'] = str(ROOT)
platform_config = ROOT / '.gama_gui/platform.json'
if platform_config.exists():
    config = json.loads(platform_config.read_text(encoding='utf-8-sig'))
    os.environ.setdefault('GAMA_HOME', config['gama_home'])
from ranr.gama.gui_collection import main

if __name__ == "__main__":
    if sys.argv[1:] == ['--environment-request']:
        operation = os.environ.pop('RANR_BRIDGE_OPERATION')
        if operation not in ('prepare', 'complete', 'candidate', 'model', 'build',
                             'session_prepare', 'session_configure', 'session_complete', 'session_build'):
            raise ValueError('Unknown GUI bridge operation')
        os.environ.setdefault('RANR_EXECUTION_FRONTEND', 'GUI')
        sys.argv[1:] = [operation, os.environ.pop('RANR_BRIDGE_ARGUMENT')]
    if len(sys.argv)==3 and sys.argv[1] in ('session_prepare','session_configure','session_complete','session_build'):
        from ranr.gama.session import main as session_main
        session_main(*sys.argv[1:])
    else:
        main()
