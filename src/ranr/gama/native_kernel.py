"""Identity of the local GAMA operator bundle; never an untracked JVM injection."""
import json
import os
from pathlib import Path
from ranr.paths import ROOT, digest


def registration():
    folder = ROOT.parent / 'kernel'
    path = folder / 'ranrkernel.jar'
    override = os.environ.get('RANR_EXPERIMENTAL_KERNEL_JAR')
    if override and Path(override).resolve() != path.resolve():
        raise ValueError('Foreign native kernel injection refused')
    proof = json.loads((folder / 'build.json').read_text())
    expected = {ROOT / 'scripts/java/RanrKernel.java', ROOT / 'scripts/java/RanrGamlAdditions.java',
                path, folder / 'MANIFEST.MF', folder / 'classes/plugin.xml'}
    refs = proof['artifacts']
    if len(refs) != len(expected) or {Path(ref['path']) for ref in refs} != expected:
        raise ValueError('Native kernel build inventory changed')
    for ref in refs:
        if digest(Path(ref['path'])) != ref['sha256']:
            raise ValueError('Native kernel source/build drift: ' + ref['path'])
    return dict(kind='native_GAMA_Java_operator', jar=str(path), sha256=digest(path),
                build_sha256=digest(folder / 'build.json'), artifacts=refs)
