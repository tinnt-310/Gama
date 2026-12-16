import json
from unittest.mock import patch
from ranr.gama import native_kernel as k


def test_sibling_worktrees_have_distinct_build_folders(tmp_path):
    with patch.object(k,'ROOT',tmp_path/'source'):
        first=k.development_folder()
    with patch.object(k,'ROOT',tmp_path/'source-next'):
        assert first!=k.development_folder()


def test_new_source_bound_build_is_used_before_portable(tmp_path):
    root=tmp_path/'source-next';folder=tmp_path/'kernel-source-next';folder.mkdir()
    (folder/'build.json').write_text(json.dumps({'artifacts':[{'path':str(root/'scripts/java/RanrKernel.java')}]}))
    with patch.object(k,'ROOT',root),patch.object(k,'local_registration',return_value='own') as local:
        assert k.registration()=='own'
        local.assert_called_once_with(folder)


def test_foreign_legacy_build_cannot_shadow_portable(tmp_path):
    root=tmp_path/'source-next';folder=tmp_path/'kernel';folder.mkdir()
    (folder/'build.json').write_text(json.dumps({'artifacts':[{'path':str(tmp_path/'source/scripts/java/RanrKernel.java')}]}))
    with patch.object(k,'ROOT',root),patch.object(k,'portable_registration',return_value='portable'),patch.object(k,'local_registration',side_effect=AssertionError('foreign build')):
        assert k.registration()=='portable'


def test_source_bound_legacy_still_verified_read_only(tmp_path):
    root=tmp_path/'source-next';folder=tmp_path/'kernel';folder.mkdir()
    (folder/'build.json').write_text(json.dumps({'artifacts':[{'path':str(root/'scripts/java/RanrKernel.java')}]}))
    with patch.object(k,'ROOT',root),patch.object(k,'local_registration',return_value='legacy') as local:
        assert k.registration()=='legacy';local.assert_called_once_with(folder)
