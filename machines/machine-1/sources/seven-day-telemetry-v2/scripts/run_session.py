"""Run the canonical main.gaml session without opening the GAMA Workbench."""
from pathlib import Path
import argparse
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from ranr.gama.headless import RunConfig
from ranr.gama.session import run_headless

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--kind',choices=['manual','preview','collection','scientific_evaluation'],default='manual')
    p.add_argument('--parameters-file',type=Path)
    a=p.parse_args()
    result=run_headless(RunConfig.load(a.config),a.output,kind=a.kind,parameters_file=a.parameters_file)
    print(json.dumps({'status':result['manifest']['status'],'output':result['output'],'dataset_verified':result['manifest']['dataset_verified']},indent=2))
