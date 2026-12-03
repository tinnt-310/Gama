"""Build the project-owned GAMA 1.9.3 bundle and its relocatable source inventory."""
from pathlib import Path
import hashlib
import json
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))


def package():
    from ranr.gama.native_kernel import build, portable_registration
    proof = build()
    destination = ROOT / 'extensions/ranrkernel'
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / 'evstation.ranrkernel_1.0.0.jar'
    with zipfile.ZipFile(proof['jar']) as original:
        payloads = {name: original.read(name) for name in original.namelist() if not name.endswith('/')}
    payloads['META-INF/LICENSE.txt'] = (ROOT / 'scripts/java/GAMA_TRAFFIC_LICENSE.txt').read_bytes()
    payloads['META-INF/SOURCE_NOTICE.txt'] = (ROOT / 'scripts/java/GAMA_TRAFFIC_SOURCE.md').read_bytes()
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(payloads):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, payloads[name])
    paths = [ROOT / 'scripts/java' / name for name in (
        'RanrKernel.java', 'RanrGamlAdditions.java', 'NativeRoadDriving.java', 'NativeMobil.java',
        'VinfastInfrastructure.java', 'GAMA_TRAFFIC_LICENSE.txt', 'GAMA_TRAFFIC_SOURCE.md')]
    paths.append(target)
    inventory = dict(kind='portable_native_GAMA_1.9.3_bundle', gama_version='1.9.3', java_release=17,
        artifacts=[dict(path=path.relative_to(ROOT).as_posix(), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                   for path in paths], scientific_acceptance=False)
    (destination / 'build.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')
    return portable_registration()


if __name__ == '__main__':
    print(json.dumps(package(), indent=2))
