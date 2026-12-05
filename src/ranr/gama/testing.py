"""Isolated engineering verification; this process cannot launch a simulator."""
from pathlib import Path
import hashlib,json,os,shutil,sys,tempfile,time,unittest
try:
    import resource
except ImportError:
    resource=None
from ranr.paths import ROOT,digest,write_json
from .headless import provenance


def execute():
    folder=ROOT.parent/'engineering_tests'
    for name in ('tmp','cache/mpl','results'):(folder/name).mkdir(parents=True,exist_ok=True)
    os.environ.update(RECOVERY_TEST_OUTPUT=str(folder/'results'),TMPDIR=str(folder/'tmp'),
        MPLCONFIGDIR=str(folder/'cache/mpl'),PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    tempfile.tempdir=str(folder/'tmp')
    sys.dont_write_bytecode=True
    sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tests/recovery_integration')]
    if resource is not None:
        resource.setrlimit(resource.RLIMIT_AS,(1536*1024**2,1536*1024**2))
    from .execution import assert_checkout_modules
    assert_checkout_modules()
    def writable(path):
        if isinstance(path,int):return
        path=Path(os.fsdecode(path)).resolve()
        if path==Path('/dev/null'):return
        if path!=folder and folder not in path.parents:raise PermissionError('Engineering write outside isolated folder: '+str(path))
    def audit(event,args):
        if event=='open' and args[2]&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):writable(args[0])
        elif event in {'os.remove','os.rmdir','os.mkdir','os.chmod','os.utime','os.truncate'}:writable(args[0])
        elif event in {'os.rename','os.link'}:writable(args[0]);writable(args[1])
        elif event=='subprocess.Popen':
            executable=Path(shutil.which(os.fsdecode(args[0])) or os.fsdecode(args[0])).resolve()
            command=[str(x) for x in args[1]]
            if executable not in {Path(sys.executable).resolve(),Path('/usr/bin/ps').resolve()} or any(x.endswith('/scripts/gama.py') for x in command):
                raise PermissionError('Engineering tests refuse native/external execution')
        elif event in {'os.system','os.exec','os.posix_spawn','os.fork'}:raise PermissionError('Unregistered engineering execution')
        elif event in {'os.kill','os.killpg'}:
            fields=(Path('/proc')/str(int(args[0]))/'stat').read_text().rsplit(')',1)[1].split()
            if int(fields[1])!=os.getpid():raise PermissionError('Signal is not for a directly owned test child')
    sys.addaudithook(audit)
    history=folder/'history'/str(time.time_ns())
    for previous in (folder/'engineering.log',folder/'results/canonical_regression.json'):
        if previous.exists():
            history.mkdir(parents=True,exist_ok=True)
            shutil.copy2(previous,history/previous.name)
    from . import long_collection
    long_collection.COLLECTION_ROOT=folder/'tmp/collection_locks'
    before=provenance();started=time.monotonic()
    suite=unittest.defaultTestLoader.discover(str(ROOT/'tests'),pattern='test_*.py')
    with (folder/'engineering.log').open('w') as out:
        result=unittest.TextTestRunner(stream=out,verbosity=2).run(suite)
    if provenance()!=before:raise ValueError('Canonical source changed during engineering tests')
    proof=dict(kind='canonical_engineering_regression',passed=result.wasSuccessful() and not result.skipped and not result.expectedFailures,
        source=before,tests=result.testsRun,failures=[(str(t),s) for t,s in result.failures],
        errors=[(str(t),s) for t,s in result.errors],skipped=[str(t) for t,_ in result.skipped],
        expected_failures=[str(t) for t,_ in result.expectedFailures],native_acceptance=False,
        native_gama_invoked=False,elapsed_seconds=time.monotonic()-started,log=str(folder/'engineering.log'))
    write_json(folder/'results/canonical_regression.json',proof)
    if not proof['passed']:raise ValueError('Canonical engineering regression failed; inspect engineering.log')
    return proof
