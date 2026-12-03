"""Install the verified native GAML extension through Eclipse's dropins mechanism."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import tempfile
import zipfile

from .native_kernel import registration
from ranr.paths import ROOT

BUNDLE = 'evstation.ranrkernel'


def install(installation):
    installation = Path(installation).resolve()
    info = installation/'configuration/org.eclipse.equinox.simpleconfigurator/bundles.info'
    if not info.exists() or not any(row.startswith('org.eclipse.equinox.p2.reconciler.dropins,') for row in info.read_text().splitlines()):
        raise ValueError('This GAMA installation does not register the Eclipse dropins reconciler')
    proof = registration()
    source = Path(proof['jar'])
    payload = source.read_bytes()
    if hashlib.sha256(payload).hexdigest() != proof['sha256']:
        raise ValueError('Native bundle changed during installation')
    with zipfile.ZipFile(source) as archive:
        manifest = archive.read('META-INF/MANIFEST.MF').decode()
        if 'Bundle-SymbolicName: '+BUNDLE+';singleton:=true' not in manifest or 'Bundle-Version: 1.0.0' not in manifest:
            raise ValueError('Unexpected native bundle identity')
        archive.getinfo('plugin.xml')
    folder = installation/'dropins'
    folder.mkdir(exist_ok=True)
    target = folder/(BUNDLE+'_1.0.0.jar')
    # Refuse an unrelated or newer copy rather than replacing scientific source silently.
    if target.exists() and target.read_bytes() != payload:
        raise FileExistsError('A different native bundle is installed: '+str(target))
    changed = not target.exists()
    if changed:
        with tempfile.NamedTemporaryFile(dir=folder, prefix='.ranr-install-', delete=False) as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
            staging = Path(temporary.name)
        try:
            staging.chmod(0o644)
            os.replace(staging, target)
        finally:
            staging.unlink(missing_ok=True)
    assert hashlib.sha256(target.read_bytes()).hexdigest() == proof['sha256']
    return dict(kind='verified_native_GAMA_dropin', target=str(target), source=str(source),
        sha256=proof['sha256'], build_sha256=proof['build_sha256'], changed=changed,
        activation='Requires GAMA restart and actual stock-launch verification',
        stock_executable_modified=False, GAMA_JARs_modified=False, scientific_acceptance=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--installation', type=Path, default=Path(os.environ.get('GAMA_HOME','/opt/gama-platform')))
    args = parser.parse_args()
    receipt = install(args.installation)
    directory = ROOT/'.gama_gui'
    directory.mkdir(exist_ok=True)
    (directory/'stock_plugin_installation.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt,indent=2))


if __name__ == '__main__':
    main()
