"""GAMA GUI bridge; performs provenance/analysis only, never simulates vehicles."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ranr.gama.gui_collection import main

if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1] in ('session_prepare','session_configure','session_complete','session_build'):
        from ranr.gama.session import main as session_main
        session_main(*sys.argv[1:])
    else:
        main()
