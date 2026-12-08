"""Identity of the local GAMA operator bundle; never an untracked JVM injection."""
import json
import os
from pathlib import Path
from ranr.paths import ROOT, digest


def development_folder():
    """Sibling worktrees must never overwrite another worktree's loaded jar."""
    return ROOT.parent/('kernel-'+ROOT.name)


def registration():
    """Prefer the actual source-bound build; retain read-only legacy support."""
    for folder in (development_folder(),ROOT.parent/'kernel'):
        proof=folder/'build.json'
        if proof.is_file():
            inventory=json.loads(proof.read_text(encoding='utf-8'))
            if any(ref.get('path')==str(ROOT/'scripts/java/RanrKernel.java')
                   for ref in inventory.get('artifacts',[])):
                return local_registration(folder)
    return portable_registration()


def portable_registration():
    folder = ROOT / 'extensions/ranrkernel'
    if folder.exists():
        proof_path = folder / 'build.json'
        proof = json.loads(proof_path.read_text(encoding='utf-8'))
        expected = {'scripts/java/' + name for name in (
            'RanrKernel.java', 'RanrGamlAdditions.java', 'NativeRoadDriving.java',
            'NativeMobil.java', 'VinfastInfrastructure.java',
            'GAMA_TRAFFIC_LICENSE.txt', 'GAMA_TRAFFIC_SOURCE.md')}
        jar_relative = 'extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar'
        expected.add(jar_relative)
        refs = proof['artifacts']
        if (proof.get('kind') != 'portable_native_GAMA_1.9.3_bundle'
                or len(refs) != len(expected) or {ref['path'] for ref in refs} != expected):
            raise ValueError('Portable native kernel build inventory changed')
        resolved = []
        for ref in refs:
            path = ROOT / ref['path']
            if digest(path) != ref['sha256']:
                raise ValueError('Portable native kernel source/build drift: ' + ref['path'])
            resolved.append(dict(path=str(path), sha256=ref['sha256']))
        path = ROOT / jar_relative
        override = os.environ.get('RANR_EXPERIMENTAL_KERNEL_JAR')
        if override and Path(override).resolve() != path.resolve():
            raise ValueError('Foreign native kernel injection refused')
        return dict(kind='native_GAMA_Java_operator', jar=str(path), sha256=digest(path),
                    build_sha256=digest(proof_path), artifacts=resolved)
    return local_registration()


def local_registration(folder=None):
    folder = development_folder() if folder is None else Path(folder)
    path = folder / 'ranrkernel.jar'
    override = os.environ.get('RANR_EXPERIMENTAL_KERNEL_JAR')
    if override and Path(override).resolve() != path.resolve():
        raise ValueError('Foreign native kernel injection refused')
    proof = json.loads((folder / 'build.json').read_text())
    expected = {ROOT / 'scripts/java/RanrKernel.java', ROOT / 'scripts/java/RanrGamlAdditions.java', ROOT/'scripts/java/NativeRoadDriving.java', ROOT/'scripts/java/NativeMobil.java', ROOT/'scripts/java/VinfastInfrastructure.java',
                ROOT/'scripts/java/GAMA_TRAFFIC_LICENSE.txt', ROOT/'scripts/java/GAMA_TRAFFIC_SOURCE.md', path, folder / 'MANIFEST.MF', folder / 'classes/plugin.xml'}
    refs = proof['artifacts']
    if len(refs) != len(expected) or {Path(ref['path']) for ref in refs} != expected:
        raise ValueError('Native kernel build inventory changed')
    for ref in refs:
        if digest(Path(ref['path'])) != ref['sha256']:
            raise ValueError('Native kernel source/build drift: ' + ref['path'])
    return dict(kind='native_GAMA_Java_operator', jar=str(path), sha256=digest(path),
                build_sha256=digest(folder / 'build.json'), artifacts=refs)



def bind_private_bundle(info, kernel):
    """A research launch always binds its own verified bundle, even after stock installation."""
    # Isolated launches must not let p2 reconcile unrelated global dropins later.
    excluded = {"evstation.ranrkernel", "org.eclipse.equinox.p2.reconciler.dropins"}
    rows = [row for row in info.splitlines() if row.split(",", 1)[0] not in excluded]
    return "\n".join(rows).rstrip() + "\nevstation.ranrkernel,1.0.0,file:" + str(kernel) + ",4,false\n"


def build():
    """Compile the authoritative Java source in this checkout into its own bundle."""
    import subprocess
    from ranr.paths import write_json
    installation = Path(os.environ.get('GAMA_HOME', '/opt/gama-platform')).resolve()
    folder = development_folder()
    classes = folder / 'classes'
    classes.mkdir(parents=True, exist_ok=True)
    api = ROOT / 'scripts/java/RanrGamlAdditions.java'
    generated = folder / 'gaml/additions/ranrkernel/GamlAdditions.java'
    generated.parent.mkdir(parents=True, exist_ok=True)
    generated.write_text(api.read_text().replace('class RanrGamlAdditions ', 'class GamlAdditions '))
    # OSGi exposes nested dependencies at runtime; javac needs their actual jars.
    import zipfile
    dependencies=folder/'compiler_dependencies';dependencies.mkdir(exist_ok=True)
    extension,=installation.glob('plugins/msi.gama.ext_*.jar')
    with zipfile.ZipFile(extension) as archive:
        for stem in ('jgrapht-core-', 'jts-core-'):
            name,=[n for n in archive.namelist() if Path(n).name.startswith(stem) and n.endswith('.jar')]
            (dependencies/Path(name).name).write_bytes(archive.read(name))
    classpath=os.pathsep.join((str(installation/'plugins/*'),str(dependencies/'*')))
    subprocess.run([str(installation/'jdk/bin/javac'), '-proc:none', '-cp', classpath,
        '-d', str(classes), str(ROOT/'scripts/java/RanrKernel.java'), str(ROOT/'scripts/java/NativeRoadDriving.java'), str(ROOT/'scripts/java/NativeMobil.java'), str(ROOT/'scripts/java/VinfastInfrastructure.java'), str(generated)], check=True)
    (classes/'plugin.xml').write_text('<plugin><extension point="gaml.extension"/></plugin>\n')
    manifest = folder/'MANIFEST.MF'
    manifest.write_text('Manifest-Version: 1.0\nBundle-ManifestVersion: 2\n'
        'Bundle-SymbolicName: evstation.ranrkernel;singleton:=true\n'
        'Bundle-Version: 1.0.0\nDynamicImport-Package: *\n\n')
    jar = folder/'ranrkernel.jar'
    subprocess.run([str(installation/'jdk/bin/jar'), 'cfm', str(jar), str(manifest), '-C', str(classes), '.'], check=True)
    files = [ROOT/'scripts/java/RanrKernel.java',api,ROOT/'scripts/java/NativeRoadDriving.java', ROOT/'scripts/java/NativeMobil.java', ROOT/'scripts/java/VinfastInfrastructure.java',
        ROOT/'scripts/java/GAMA_TRAFFIC_LICENSE.txt',ROOT/'scripts/java/GAMA_TRAFFIC_SOURCE.md',jar,manifest,classes/'plugin.xml']
    write_json(folder/'build.json', dict(kind='canonical_native_GAMA_operator_build',
        artifacts=[dict(path=str(p), sha256=digest(p)) for p in files]))
    return local_registration()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', action='store_true')
    args = parser.parse_args()
    print(json.dumps(build() if args.build else registration(), indent=2))
