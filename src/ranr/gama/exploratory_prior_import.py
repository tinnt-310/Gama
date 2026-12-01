"""Unchanged train priors for explicitly developmental research, never acceptance.

The original producer revalidates and exactly rebuilds the sealed calibration.
This certificate permits data reuse across an explicit source change, makes no
claim of physical equivalence and cannot authorize collection or official use.
"""
from pathlib import Path
import json,os,subprocess,sys
from ranr.paths import ROOT,digest,write_json
KIND='exploratory_train_prior_import_v1'
SCOPE=dict(calibration_import_only=True,exploratory_only=True,development_required=True,
 raw_validation=True,calibration_bytes_unchanged=True,original_execution_identities_retained=True,
 physical_equivalence=False,downstream_gate_transfer=False,calibration_acceptance=False,
 global_prediction_acceptance=False,MODEL=False,official_training=False)
FLAGS=('calibration_acceptance','global_prediction_acceptance','MODEL','official_training')
def require(ok,reason):
 if not ok:raise ValueError(reason)
def load(p):return json.loads(Path(p).read_text())
def reference(p):
 p=Path(p).resolve();return dict(path=str(p),sha256=digest(p))
def checked(item):
 p=Path(item['path']).resolve();require(p.is_file() and digest(p)==item['sha256'],'Exploratory import artifact changed');return p
def original_validation(historical,helper):
 producer=Path(historical['producer_checkout']['path']);calibration=checked(historical['calibration']);helper=checked(helper)
 require(helper.name=='matched_calibration_import.py','Explicit original raw verifier required')
 adapter=helper.parents[3]
 require(subprocess.check_output(['git','-C',str(producer),'rev-parse','HEAD'],text=True).strip()==historical['producer_checkout']['commit'],'Original producer checkout changed')
 env=dict(os.environ,RANR_WORKSPACE=str(adapter),PYTHONPATH=str(adapter/'src'),PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1');env.pop('RANR_EXPERIMENTAL_KERNEL_JAR',None)
 code='from pathlib import Path; import json; from ranr.gama.matched_calibration_import import original_validation; print(json.dumps(original_validation(Path('+repr(str(producer))+'),Path('+repr(str(calibration))+'))))'
 result=subprocess.run([sys.executable,'-B','-c',code],env=env,cwd=adapter,text=True,capture_output=True,check=True);data=json.loads(result.stdout)
 require(data.get('raw_validation') is True and data.get('collector_reproduces_entire_calibration') is True and data==historical['producer_validation'],'Original raw data or exact calibration reconstruction differs')
 return data

def verify_record(proof,calibration_path=None):
 from .headless import provenance
 require(proof.get('kind')==KIND and proof.get('passed') is True and proof.get('scope')==SCOPE,'Exploratory import kind/scope changed')
 require(all(proof.get(k) is False for k in FLAGS),'Exploratory data import grants no scientific/training acceptance')
 require(proof.get('source')==provenance(),'Exploratory import target source changed')
 original=load(checked(proof['historical_certificate']));cal=checked(proof['calibration']);data=load(cal)
 require(original.get('kind')=='matched_coupled_train_calibration_import' and original.get('passed') is True and all(original.get(k) is False for k in FLAGS),'Original typed train import identity changed')
 require(original['calibration']==proof['calibration'] and data.get('backend')=='GAMA' and data.get('split')=='train' and data.get('source')==original['execution_source'] and data.get('runs')==original['runs'],'Original train data/source inventory changed')
 require(len(data['runs'])==3,'Three original train collections required')
 if calibration_path is not None:require(Path(calibration_path).resolve()==cal,'Exploratory certificate covers another calibration')
 for item in proof['dependencies']:checked(item)
 raw=original_validation(original,proof['original_verifier'])
 require(raw==proof.get('producer_validation'),'Exploratory raw validation record changed')
 return proof

def verify_config(config,proof):
 require(config.development is True and config.calibrating is False,'Exploratory prior is development-only; collection and official use prohibited')
 require(config.coupled_physics is True and config.step_seconds==60 and config.physical_substep_seconds==1 and config.prediction_physical_clock is True,'Exploratory prior requires the registered coupled temporal profile')
 require(config.station_events=='','This exploratory import has no outage-calibration compatibility evidence')
 return proof

def build(historical_certificate,original_verifier,output):
 from .headless import provenance
 output=Path(output);require(not output.exists(),'Existing exploratory import certificate preserved')
 historical=load(historical_certificate);helper=reference(original_verifier);raw=original_validation(historical,helper)
 proof=dict(kind=KIND,passed=True,scope=SCOPE,source=provenance(),historical_certificate=reference(historical_certificate),original_verifier=helper,calibration=historical['calibration'],producer_validation=raw,dependencies=[reference(historical_certificate),helper,historical['calibration']],**{k:False for k in FLAGS})
 verify_record(proof);write_json(output,proof);return proof
