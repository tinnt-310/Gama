"""OS-locked GAMA safety tests plus regressions for the separate Vinuni command.

Legacy tests requiring automated main/feature pushes were replaced by the
publication safety suite matching the OS-branch policy.
"""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from test_gama_sync import Fixture as GamaPublicationSafety

REAL_GIT = shutil.which('git')


class CommandRegression(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / 'workspace'
        self.root.mkdir()
        names = ['.gitignore', 'pushvinuni', 'pushgama', 'pullgama', 'statusgama', 'push-gama.sh',
                 'scripts/ranr-push-common.sh', 'scripts/ranr-push-gama.py',
                 'scripts/gama_sync.py', 'scripts/gama_sync_install.py',
                 'scripts/gama_archive_branches.py', 'scripts/test_gama_sync.py',
                 'docs/PUSH_COMMANDS_VI.md', 'scripts/tests/test_ranr_push_commands.py']
        names += [str(p.relative_to(ROOT)) for p in (ROOT/'ops/gama-sync').iterdir() if p.is_file()]
        for name in names:
            target = self.root/name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT/name, target)
        self.git('init', '-b', 'review')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        (self.root/'baseline').write_text('baseline')
        self.git('add', 'baseline'); self.git('commit', '-m', 'baseline')
        (self.root/'outputs/gama_ranr/work_end_to_end').mkdir(parents=True)
        self.bin = Path(self.temporary.name)/'bin'; self.bin.mkdir()
        self.trace = Path(self.temporary.name)/'pushes.jsonl'
        wrapper = self.bin/'git'
        wrapper.write_text('#!/usr/bin/python3\nimport json,os,sys\n'
            "args=sys.argv[1:]\nif 'push' in args:\n"
            " with open(os.environ['PUSH_TEST_TRACE'],'a') as f: f.write(json.dumps(args)+'\\n')\n"
            " sys.exit(0)\n"
            f'os.execv({REAL_GIT!r},[{REAL_GIT!r},*args])\n')
        wrapper.chmod(0o755)
        gh = self.bin/'gh'
        gh.write_text('#!/usr/bin/python3\nimport os\n'
            "assert os.environ['GIT_TERMINAL_PROMPT']=='0'\n"
            "assert os.environ['GH_PROMPT_DISABLED']=='1'\n"
            "print('false' if os.environ.get('PUSH_TEST_DENY') else 'true')\n")
        gh.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.bin)+':'+os.environ['PATH'],
                        PUSH_TEST_TRACE=str(self.trace))

    def git(self, *args):
        return subprocess.check_output([REAL_GIT,'-C',str(self.root),*args],
                                       text=True,stderr=subprocess.DEVNULL).strip()

    def invoke(self, name, *args, env=None):
        return subprocess.run(['bash',str(self.root/name),*args],env=env or self.env,
                              cwd='/tmp',capture_output=True,text=True)

    def test_vinuni_check_does_not_commit_or_stage(self):
        before=self.git('rev-parse','HEAD')
        result=self.invoke('pushvinuni','--check')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.git('rev-parse','HEAD'),before)
        self.assertEqual(self.git('diff','--cached','--name-only'),'')
        call=json.loads(self.trace.read_text().splitlines()[-1])
        self.assertIn('--dry-run',call)
        self.assertIn('https://github.com/tinnt-310/Vinuni.git',call)

    def test_vinuni_preserves_unrelated_staging(self):
        report=self.root/'outputs/gama_ranr/work_end_to_end/REPORT.md'
        report.write_text('progress')
        (self.root/'ros.txt').write_text('unrelated robot work')
        self.git('add','ros.txt')
        result=self.invoke('pushvinuni')
        self.assertEqual(result.returncode,0,result.stderr)
        committed=self.git('show','--format=','--name-only','HEAD').splitlines()
        self.assertIn(str(report.relative_to(self.root)),committed)
        self.assertNotIn('ros.txt',committed)
        self.assertEqual(self.git('diff','--cached','--name-only'),'ros.txt')
        before=self.git('rev-parse','HEAD')
        self.assertEqual(self.invoke('pushvinuni').returncode,0)
        self.assertEqual(self.git('rev-parse','HEAD'),before)

    def test_missing_permission_never_commits_or_pushes_vinuni(self):
        before=self.git('rev-parse','HEAD')
        result=self.invoke('pushvinuni',env=dict(self.env,PUSH_TEST_DENY='1'))
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(self.git('rev-parse','HEAD'),before)
        self.assertFalse(self.trace.exists())

    def fake_runner(self):
        (self.root/'scripts/gama_sync.py').write_text(
            "import json,os,sys\ndef main():\n"
            " with open(os.environ['PUSH_TEST_TRACE'],'a') as f: f.write(json.dumps(sys.argv[1:])+'\\n')\n"
            " return 0\nif __name__=='__main__': sys.exit(main())\n")

    def test_global_commands_and_legacy_shell_name_resolve_from_tmp(self):
        self.fake_runner()
        for name,action in [('pushgama','push'),('pullgama','pull'),('statusgama','status'),('push-gama.sh','push')]:
            target=self.bin/name
            target.symlink_to(self.root/name)
            (self.root/name).chmod(0o755)
            result=subprocess.run([name,'--check'],env=self.env,cwd='/tmp',capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(self.trace.read_text().splitlines()[-1]),[action,'--check'])

    def test_legacy_python_entry_forwards_to_os_locked_publisher(self):
        self.fake_runner()
        result=subprocess.run([sys.executable,str(self.root/'scripts/ranr-push-gama.py'),'--check'],
                              env=self.env,cwd='/tmp',capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(self.trace.read_text().splitlines()[-1]),['push','--check'])


if __name__=='__main__': unittest.main(verbosity=2)
