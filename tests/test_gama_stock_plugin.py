from pathlib import Path
import hashlib
import zipfile
from unittest.mock import patch
import pytest
from ranr.gama.stock_plugin import install
from ranr.gama.native_kernel import bind_private_bundle


def make_installation(tmp_path):
    root=tmp_path/'GAMA';info=root/'configuration/org.eclipse.equinox.simpleconfigurator/bundles.info'
    info.parent.mkdir(parents=True);info.write_text('org.eclipse.equinox.p2.reconciler.dropins,1.0,plugins/reconciler.jar,5,true\n')
    jar=tmp_path/'kernel.jar'
    with zipfile.ZipFile(jar,'w') as z:
        z.writestr('META-INF/MANIFEST.MF','Bundle-SymbolicName: evstation.ranrkernel;singleton:=true\nBundle-Version: 1.0.0\n')
        z.writestr('plugin.xml','<plugin/>')
    return root,dict(jar=str(jar),sha256=hashlib.sha256(jar.read_bytes()).hexdigest(),build_sha256='build')


def test_dropin_installation_is_exact_and_idempotent(tmp_path):
    root,proof=make_installation(tmp_path)
    with patch('ranr.gama.stock_plugin.registration',return_value=proof):
        first=install(root);stamp=Path(first['target']).stat().st_mtime_ns
        again=install(root)
    target=Path(first['target'])
    assert target.read_bytes()==Path(proof['jar']).read_bytes()
    assert first['changed'] and not again['changed'] and target.stat().st_mtime_ns==stamp
    assert not (root/'configuration/config.ini').exists()


def test_foreign_installed_bundle_is_preserved(tmp_path):
    root,proof=make_installation(tmp_path);folder=root/'dropins';folder.mkdir();target=folder/'evstation.ranrkernel_1.0.0.jar';target.write_bytes(b'foreign')
    with patch('ranr.gama.stock_plugin.registration',return_value=proof),pytest.raises(FileExistsError):install(root)
    assert target.read_bytes()==b'foreign'


def test_invalid_source_hash_cannot_install(tmp_path):
    root,proof=make_installation(tmp_path);proof['sha256']='incorrect'
    with patch('ranr.gama.stock_plugin.registration',return_value=proof),pytest.raises(ValueError,match='changed'):install(root)
    assert not (root/'dropins').exists()


def test_private_launch_replaces_only_stock_kernel_registration():
    other='other.bundle,1.0,plugins/a.jar,4,false'
    info=other+'\norg.eclipse.equinox.p2.reconciler.dropins,1.0,plugins/reconciler.jar,5,true\nevstation.ranrkernel,1.0.0,file:/stock.jar,4,false\n'
    bound=bind_private_bundle(info,'/research/kernel.jar')
    assert bound.count('evstation.ranrkernel,')==1 and '/stock.jar' not in bound
    from pathlib import Path
    expected_uri = 'file:/' + Path('/research/kernel.jar').resolve().as_posix().lstrip('/')
    assert other in bound and expected_uri in bound
    assert 'org.eclipse.equinox.p2.reconciler.dropins,' not in bound
