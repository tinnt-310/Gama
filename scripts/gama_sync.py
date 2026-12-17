#!/usr/bin/env python3
"""Deterministic GAMA publisher. Simulation checkouts are read-only inputs.

Only the OS branch may be pushed. Research data is published as hash-verified
Release assets, after the native producer's full collection gates have passed.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = 'tinnt-310/Gama'
URL = 'https://github.com/' + REPOSITORY + '.git'
WEB = 'https://github.com/' + REPOSITORY
MAX_ASSET = 1900 * 1024 * 1024  # strictly below GitHub's 2 GiB cap
MAX_BLOB = 95 * 1024 * 1024
BLOCKED = {'.git', '.aws', '.ssh', '.gnupg', '.codex', '.agents', '.gama_gui',
           'outputs', 'output', 'datasets', 'dataset', 'cache', '.cache', '.venv',
           'venv', 'env', '__pycache__', '.pytest_cache', '.ruff_cache', '.mypy_cache',
           'node_modules', 'build', 'dist', '.tox', '.nox', '.local-data',
           'runtime_monitor', 'resume_history', 'first_native_check'}
DATA_SUFFIXES = {'.jsonl', '.log', '.pyc', '.pyo', '.parquet', '.arrow', '.feather',
                 '.npy', '.npz', '.pkl', '.pickle', '.tmp', '.pending', '.lock', '.bak',
                 '.tar','.gz','.bz2','.xz','.7z','.rar'}
SECRET = re.compile(rb'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|'
                    rb'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|'
                    rb'AKIA[A-Z0-9]{16}|ASIA[A-Z0-9]{16}|'
                    rb'(?i:(?:password|passwd|api_key|access_token|client_secret|'
                    rb'aws_secret_access_key))[\x22\x27]?\s*[=:]\s*[\x22\x27][A-Za-z0-9+/=_\-]{8,}[\x22\x27]')
IGNORE = '''# GAMA publication: data belongs in GitHub Releases
outputs/
output/
datasets/
dataset/
.gama_gui/
.venv/
venv/
env/
__pycache__/
.pytest_cache/
.ruff_cache/
.mypy_cache/
node_modules/
build/
dist/
*.egg-info/
*.py[cod]
*.jsonl
*.log
*.tmp
*.pending
*.lock
*.bak
.env
.env.*
.aws/
.ssh/
.gnupg/
.codex/
.agents/
*.pem
*.key
*.p12
*.pfx
id_rsa*
id_ed25519*
credentials*
'''


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args, check=True, cwd=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GH_PROMPT_DISABLED='1',
               GIT_ASKPASS='/bin/false', GIT_OPTIONAL_LOCKS='0', GH_DEBUG='', GH_HOST='github.com')
    env.pop('GH_DEBUG',None)
    result = subprocess.run([str(x) for x in args], cwd=cwd, env=env,
                            capture_output=True, text=True)
    if check and result.returncode:
        # Never include command input or credential data in diagnostics.
        raise ValueError(f'{args[0]} {args[1] if len(args)>1 else ""}: '
                         + (result.stderr or result.stdout).strip()[-2500:])
    return result


def git(path, *args, check=True):
    return run('git', '-C', path, '-c', 'credential.helper=', '-c',
               'credential.helper=!gh auth git-credential', *args, check=check)


def api(endpoint, *args, missing=False):
    r = run('gh', 'api', 'repos/' + REPOSITORY + ('/' + endpoint if endpoint else ''), *args, check=False)
    if r.returncode:
        if missing and '(HTTP 404)' in r.stderr:
            return None
        raise ValueError('GitHub API failed: ' + r.stderr.strip()[-1500:])
    return json.loads(r.stdout) if r.stdout.strip() else None


def api_list(endpoint):
    # gh 2.x before --slurp prints concatenated JSON arrays when paginating.
    raw = run('gh','api','--paginate','repos/'+REPOSITORY+'/'+endpoint).stdout
    decoder, offset, result = json.JSONDecoder(), 0, []
    while offset < len(raw):
        if raw[offset].isspace():
            offset += 1
            continue
        page, offset = decoder.raw_decode(raw, offset)
        require(isinstance(page,list),'Expected a paginated GitHub array')
        result.extend(page)
    return result


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + '.pending')
    pending.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    pending.replace(path)


def digest(path, scan=False):
    h, tail = hashlib.sha256(), b''
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            if scan:
                require(not SECRET.search(tail + block), 'Possible credential in ' + str(path))
                tail = block[-512:]
            h.update(block)
    return h.hexdigest()


def secret_name(path):
    name = Path(path).name.lower()
    return (name == '.env' or name.startswith(('.env.', 'id_rsa', 'id_ed25519', 'credentials'))
            or name.endswith(('.pem', '.key', '.p12', '.pfx', '.kdbx'))
            or name in {'hosts.yml', '.netrc', '.git-credentials', '.npmrc', '.pypirc'})


def canonical_hash(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def scan_archive(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            require(sum(i.file_size for i in archive.infolist()) < 256 * 1024 * 1024,
                    'Archive needs separate review: ' + str(path))
            for item in archive.infolist():
                require(not secret_name(item.filename), 'Credential filename in archive: ' + str(path))
                require(not SECRET.search(archive.read(item)), 'Possible credential in archive: ' + str(path))


def file_signature(path):
    s = path.stat(follow_symlinks=False)
    return s.st_ino, s.st_size, s.st_mtime_ns, s.st_mode


def same_entry(left, right):
    le, re = left.exists() or left.is_symlink(), right.exists() or right.is_symlink()
    if not le or not re:
        return le == re
    if left.is_symlink() or right.is_symlink():
        return left.is_symlink() and right.is_symlink() and os.readlink(left)==os.readlink(right)
    return (left.is_file() and right.is_file() and digest(left)==digest(right)
            and bool(left.stat().st_mode&0o111)==bool(right.stat().st_mode&0o111))


def copy_source(source, destination, gama=True):
    """Read a complete working folder, including dirty/untracked source; prune data."""
    source = source.resolve()
    files, skipped = {}, 0
    require(source.is_dir(), 'Missing source directory: ' + str(source))
    if gama:
        require((source / 'models/main.gaml').is_file(), 'Not a GAMA project: ' + str(source))
    for folder, dirs, names in os.walk(source, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in BLOCKED and not d.endswith('.egg-info')
                         and not (Path(folder)/d).is_symlink())
        for name in sorted(names):
            p = Path(folder)/name
            relative = p.relative_to(source)
            if (name in BLOCKED or p.is_symlink() or secret_name(p) or p.suffix.lower() in DATA_SUFFIXES
                    or p.stat().st_size >= MAX_BLOB):
                skipped += 1
                continue
            require(p.is_file(), 'Unsupported source entry: ' + str(p))
            before = file_signature(p)
            sha = digest(p, scan=True)
            scan_archive(p)
            target = destination/relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, target)
            target.chmod(0o755 if before[3] & 0o111 else 0o644)
            require(before == file_signature(p) and digest(target) == sha,
                    'Source changed during snapshot: ' + str(p))
            files[str(relative)] = dict(sha256=sha, bytes=before[1], executable=bool(before[3] & 0o111))
    # Ignore rules are generated only in the publication, never in live source.
    with (destination/'.gitignore').open('a') as stream:
        stream.write('\n' + IGNORE)
    return dict(path=str(source), files=files, excluded_files=skipped,
                branch=git(source, 'branch', '--show-current',check=False).stdout.strip(),
                commit=git(source, 'rev-parse', 'HEAD',check=False).stdout.strip())


def assert_sources_unchanged(manifests):
    for record in manifests.values():
        for relative, expected in record['files'].items():
            p = Path(record['path']) / relative
            require(p.is_file() and not p.is_symlink() and digest(p) == expected['sha256'],
                    'Source changed before push: ' + str(p))


@contextmanager
def lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            stream.write(b'0'); stream.flush(); stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def writers(folder):
    """Reject writable open descriptors; caller also requires terminal hash-bound evidence."""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        create = kernel.CreateFileW
        create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                           wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        create.restype = wintypes.HANDLE
        close = kernel.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        for path in folder.rglob('*'):
            if not path.is_file(): continue
            handle = create(str(path), 0x80000000, 0, None, 3, 0x80, None)
            require(handle != wintypes.HANDLE(-1).value,
                    'Dataset has an open handle or cannot be locked exclusively: ' + str(path))
            close(handle)
        return
    found = []
    for process in Path('/proc').iterdir():
        if not process.name.isdigit():
            continue
        try:
            if process.stat().st_uid != os.getuid():
                continue
            for fd in (process/'fd').iterdir():
                try:
                    target = Path(os.readlink(fd))
                    if target.is_absolute() and target.is_relative_to(folder):
                        info = (process/'fdinfo'/fd.name).read_text()
                        flags = int(re.search(r'^flags:\s+(\d+)', info, re.M)[1], 8)
                        if flags & os.O_ACCMODE:
                            found.append(int(process.name))
                except (FileNotFoundError, ProcessLookupError):
                    pass
        except (FileNotFoundError, ProcessLookupError):
            continue
        except PermissionError:
            # systemd's PAM helper disables ptrace even for its user; it cannot
            # be a GAMA producer. Unknown inaccessible user processes fail closed.
            if (process/'comm').read_text().strip() == '(sd-pam)':
                continue
            raise
    require(not found, 'Dataset still has active writers: ' + str(found))


def verify_dataset(manifest_path, quiet=120, full=True):
    folder = manifest_path.parent.resolve()
    require(not manifest_path.is_symlink(), 'Symlink manifest')
    m = read(manifest_path)
    require(m.get('status') in {'complete', 'VERIFIED', 'SEALED'}
            and m.get('dataset_verified') is True, 'Not complete and VERIFIED/SEALED')
    require(m.get('experiment_kind') == 'collection' and m.get('protocol_eligible') is True,
            'Not a protocol-verified Collect dataset')
    require(m.get('native_verification') is True, 'Native verification missing')
    conf = m['config']
    mode, seed, run_id = conf['charging_system_mode'], conf['seed'], m['run_id']
    require(mode in {'fixed_station', 'mobile_robot'} and isinstance(seed, int), 'Invalid mode/seed')
    require(run_id == folder.name and re.fullmatch(r'[A-Za-z0-9_.-]+', run_id), 'Invalid Run ID')
    require(canonical_hash(conf) == m['configuration_sha256']
            and canonical_hash(m['source']) == m['source_sha256'], 'Manifest identity mismatch')
    hashes = m.get('artifact_hashes', {})
    required = {'verification_receipt.json', 'physical_validation.json', 'measurement_validation.json',
                'completion.json', 'configuration.json', 'collection_audit.json', 'day_validation.json',
                'gateway_validation.json', 'payload_validation.json', 'metrics.json'}
    require(required <= hashes.keys(), 'Mandatory validation artifacts missing')
    receipt = read(folder/'verification_receipt.json')
    require(receipt.get('status') == 'NATIVE_SESSION_VERIFIED' and receipt.get('dataset_verified') is True
            and receipt.get('source_sha256') == m['source_sha256']
            and receipt.get('configuration_sha256') == m['configuration_sha256'], 'Receipt identity mismatch')
    require(read(folder/'physical_validation.json').get('passed') is True, 'Physical validation failed')
    for name in required - {'configuration.json','metrics.json','completion.json'}:
        validation = read(folder/name)
        require(not failed_validation(validation), 'Validation reports failure: ' + name)
    coverage = read(folder/'measurement_validation.json')
    require(coverage.get('measurement_minutes') == conf['measure_minutes'], 'Incomplete measurement')
    end = read(folder/'completion.json')
    total = sum(conf[k] for k in ('warmup_minutes', 'measure_minutes', 'deadline_minutes'))
    require(end.get('status') == 'complete' and end.get('run_id') == run_id
            and abs(end['finished_min']-total) <= conf['step_seconds']/60+1e-8,
            'Incomplete native duration')
    metrics = read(folder/'metrics.json')
    require(metrics.get('communication_bytes', 0) >= 0, 'Known invalid negative communication_bytes')
    inventory = dict(hashes, **{'manifest.json': digest(manifest_path)})
    total_bytes = 0
    for relative, sha in inventory.items():
        p = Path(relative)
        require(not p.is_absolute() and '..' not in p.parts and not (set(p.parts)&BLOCKED)
                and not secret_name(p), 'Unsafe dataset artifact: ' + relative)
        actual = folder/p
        require(actual.resolve().is_relative_to(folder) and not actual.is_symlink()
                and not any(a.is_symlink() for a in actual.parents if a != folder)
                and actual.is_file(), 'Missing/unsafe artifact: ' + relative)
        require(re.fullmatch('[0-9a-f]{64}', sha), 'Invalid artifact SHA256')
        require(time.time()-actual.stat().st_mtime >= quiet, 'Dataset not yet quiescent')
        if full:
            require(digest(actual, scan=True) == sha, 'Artifact SHA256 mismatch: ' + relative)
            scan_archive(actual)
        total_bytes += actual.stat().st_size
    writers(folder)
    identity = canonical_hash(dict(artifacts=inventory))
    return dict(folder=str(folder), mode=mode, seed=seed, run_id=run_id,
                dataset_sha256=identity, files=inventory, bytes=total_bytes)


def failed_validation(value):
    if isinstance(value, dict):
        if value.get('passed') is False or value.get('status') in {'failed','FAILED','FAIL','verification_failed'}:
            return True
        return any(failed_validation(v) for v in value.values())
    if isinstance(value, list):
        return any(failed_validation(v) for v in value)
    return False


class Sync:
    def __init__(self, config):
        self.config_path = Path(config).resolve()
        self.c = read(self.config_path)
        require(self.c['repository'] == REPOSITORY, 'Unexpected GitHub repository')
        self.branch = {'Linux': 'linux', 'Windows': 'windows'}.get(platform.system())
        require(self.branch, 'Supported operating systems: Linux and Windows')
        self.machine = self.c['machine_id']
        require(re.fullmatch(r'machine-[12]', self.machine), 'Invalid Machine ID')
        require((self.branch, self.machine) in {('linux','machine-1'), ('windows','machine-2')},
                'Machine ID and OS disagree')
        self.state = Path(self.c['state']).expanduser().resolve()
        self.bare = self.state/'repository.git'
        self.work = self.state/'publisher'
        self.state.mkdir(parents=True, exist_ok=True)

    def permission(self):
        r = api('')
        require(r['full_name'] == REPOSITORY and r.get('permissions', {}).get('push'),
                'GitHub authentication lacks push permission')
        return r

    def configure_project_git(self):
        """Change only Git metadata, never source files/index/checked-out branch."""
        self.permission()
        project=Path(self.c['project'])
        remote=git(project,'remote','get-url','origin',check=False)
        if remote.returncode or remote.stdout.strip()!=URL:
            print('Source has no matching Gama origin; only publication Git metadata is managed.')
            return
        branch=git(project,'branch','--show-current').stdout.strip()
        require(branch,'Detached source HEAD: leave source Git metadata unchanged')
        hook_path=Path(git(project,'rev-parse','--git-path','hooks/pre-push').stdout.strip())
        if not hook_path.is_absolute():hook_path=project/hook_path
        marker='# Managed by GAMA sync: OS branch only'
        require(not hook_path.exists() or marker in hook_path.read_text(),
                'Existing source pre-push hook requires manual integration; it was preserved')
        common=Path(git(project,'rev-parse','--git-common-dir').stdout.strip())
        if not common.is_absolute():common=project/common
        backup=self.state/'project-git-backup'/datetime.now().strftime('%Y%m%dT%H%M%S%f')
        backup.mkdir(parents=True)
        if (common/'config').exists():shutil.copy2(common/'config',backup/'config')
        if hook_path.exists():shutil.copy2(hook_path,backup/'pre-push')
        git(project,'fetch','--no-tags',URL,f'refs/heads/{self.branch}:refs/remotes/origin/{self.branch}')
        git(project,'config',f'branch.{branch}.remote','origin')
        git(project,'config',f'branch.{branch}.merge','refs/heads/'+self.branch)
        git(project,'config','push.default','nothing')
        hook_path.parent.mkdir(parents=True,exist_ok=True)
        hook_path.write_text('#!/bin/sh\n'+marker+'\n'
            'case "$2" in\n'
            '  https://github.com/tinnt-310/Gama|https://github.com/tinnt-310/Gama.git|git@github.com:tinnt-310/Gama.git) ;;\n'
            '  *) exit 0;;\nesac\n'
            'while read local_ref local_sha remote_ref remote_sha; do\n'
            f'  test "$remote_ref" = refs/heads/{self.branch} || exit 1\n'
            '  test "$local_sha" != 0000000000000000000000000000000000000000 || exit 1\n'
            '  if test "$remote_sha" != 0000000000000000000000000000000000000000; then\n'
            '    git merge-base --is-ancestor "$remote_sha" "$local_sha" || exit 1\n'
            '  fi\ndone\n',newline='\n')
        hook_path.chmod(0o755)
        print(f'Source branch {branch} now tracks origin/{self.branch}; branch/source/index unchanged. Backup: {backup}')

    def remote_sha(self, branch=None):
        rows = git(ROOT, 'ls-remote', URL, 'refs/heads/' + (branch or self.branch)).stdout.split()
        return rows[0] if rows else None

    def initialize(self):
        self.permission()
        if not self.bare.exists():
            run('git', 'init', '--bare', self.bare)
            git(self.bare, 'remote', 'add', 'origin', URL)
        require(git(self.bare, 'remote', 'get-url', 'origin').stdout.strip() == URL,
                'Publication remote mismatch')
        if not self.work.exists():
            sha = self.remote_sha()
            target = self.branch if sha else 'main'
            git(self.bare, 'fetch', '--no-tags', 'origin', 'refs/heads/'+target)
            git(self.bare, 'worktree', 'add', '-b', self.branch, self.work, 'FETCH_HEAD')
            save(self.state/'baseline.json', dict(remote=sha))
        require(git(self.work, 'branch', '--show-current').stdout.strip() == self.branch,
                'Publisher is on the wrong branch')
        require(git(self.work, 'status', '--porcelain').stdout == '',
                'Publisher has local modifications; preserve and review them first')
        for option, value in [('push.default','nothing'), ('core.autocrlf','false'),
                              ('core.safecrlf','false'), ('commit.gpgsign','false'),
                              ('core.hooksPath',str(self.bare/'hooks')),
                              ('remote.origin.fetch',f'refs/heads/{self.branch}:refs/remotes/origin/{self.branch}'),
                              (f'branch.{self.branch}.remote','origin'),
                              (f'branch.{self.branch}.merge',f'refs/heads/{self.branch}')]:
            git(self.bare, 'config', option, value)
        require(git(self.bare,'remote','get-url','--push','origin').stdout.strip()==URL,
                'Publication push URL mismatch')
        for field in ('name','email'):
            value = git(ROOT, 'config', 'user.'+field, check=False).stdout.strip()
            git(self.bare, 'config', 'user.'+field, value or ('GAMA '+self.machine if field=='name' else 'gama@localhost'))
        hook = self.bare/'hooks/pre-push'
        hook.write_text('#!/bin/sh\nwhile read local_ref local_sha remote_ref remote_sha; do\n'
                        f'  test "$remote_ref" = refs/heads/{self.branch} || exit 1\n'
                        '  case "$local_sha" in 0000000000000000000000000000000000000000) exit 1;; esac\n'
                        '  if test "$remote_sha" != 0000000000000000000000000000000000000000; then\n'
                        '    git merge-base --is-ancestor "$remote_sha" "$local_sha" || exit 1\n'
                        '  fi\n'
                        'done\n',newline='\n')
        hook.chmod(0o755)

    def candidates(self, full=False):
        good, blocked, seen = [], [], set()
        receipts = read(self.state/'datasets.json') if (self.state/'datasets.json').exists() else {}
        for root in self.c['dataset_roots']:
            root = Path(root)
            if not root.exists():
                continue
            for folder, dirs, names in os.walk(root, followlinks=False):
                dirs[:] = [d for d in dirs if not (Path(folder)/d).is_symlink()]
                if 'manifest.json' not in names:
                    continue
                p = Path(folder)/'manifest.json'
                if str(p.resolve()) in seen:
                    continue
                seen.add(str(p.resolve()))
                try:
                    record = verify_dataset(p, self.c.get('quiet_seconds',120), full=False)
                    record['uploaded'] = record['dataset_sha256'] in receipts
                    if full and not record['uploaded']:
                        verified = verify_dataset(p,self.c.get('quiet_seconds',120),full=True)
                        record.update(verified)
                    good.append(record)
                except (ValueError, KeyError, OSError, TypeError) as error:
                    blocked.append(dict(path=str(p.parent), reason=str(error)))
        return good, blocked

    def snapshot(self, destination):
        manifests = {'project': copy_source(Path(self.c['project']), destination)}
        for label, path in self.c.get('source_snapshots', {}).items():
            require(re.fullmatch(r'[A-Za-z0-9_-]+',label), 'Invalid snapshot name')
            manifests[label] = copy_source(Path(path), destination/'machines'/self.machine/'sources'/label)
        for label, path in self.c.get('asset_snapshots', {}).items():
            require(re.fullmatch(r'[A-Za-z0-9_-]+',label), 'Invalid asset snapshot name')
            manifests[label] = copy_source(Path(path),destination/'machines'/self.machine/'kernels'/label,gama=False)
        for directory in self.c.get('report_directories', []):
            directory = Path(directory)
            label = directory.parent.name + '__' + directory.name
            # Reports and deterministic control programs, never execution outputs.
            for p in directory.iterdir():
                if (not p.is_file() or p.is_symlink() or p.suffix not in {'.md','.json','.py'}
                        or p.stat().st_size > 5*1024*1024 or secret_name(p)):
                    continue
                before = file_signature(p)
                sha = digest(p,scan=True)
                target = destination/'machines'/self.machine/'reports'/label/p.name
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(p,target)
                require(before==file_signature(p) and digest(target)==sha,'Report changed while copying: '+str(p))
        overlays={}
        for relative,template in self.c.get('documentation_overlays',{}).items():
            name=Path(relative)
            require(not name.is_absolute() and '..' not in name.parts and name.suffix=='.md'
                    and not set(name.parts)&BLOCKED,'Unsafe documentation overlay: '+relative)
            source=Path(template)
            if not source.is_absolute():source=ROOT/source
            require(source.is_file() and not source.is_symlink(),'Missing documentation overlay: '+str(source))
            sha=digest(source,scan=True)
            target=destination/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target)
            require(digest(target)==sha,'Documentation changed while copying: '+relative)
            overlays[relative]=dict(template=template,sha256=sha)
        target = destination/'publication-tools'
        for name in ('scripts/gama_sync.py','scripts/gama_sync_install.py','scripts/test_gama_sync.py',
                     'scripts/gama_archive_branches.py',
                     'docs/PUSHGAMA.md',
                     'pushgama','pullgama','statusgama','operations/gama-sync/README.md',
                     'operations/gama-sync/ACCEPTANCE.json',
                     'operations/gama-sync/linux/README.md','operations/gama-sync/linux/README_GAMA.md',
                     'operations/gama-sync/linux/README_LENH.md',
                     'operations/gama-sync/Install-GamaSync.ps1'):
            p = ROOT/name
            if p.exists():
                digest(p,scan=True)
                (target/name).parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(p,target/name)
        save(target/'operations/gama-sync/config.json', self.c)
        save(destination/'docs/publication/source-manifest.json', manifests)
        save(destination/'docs/publication/identity.json', dict(machine_id=self.machine,
             os=platform.system(), branch=self.branch, repository=REPOSITORY,
             scientific_acceptance=False,documentation_overlays=overlays,
             source_inputs={k:dict(path=v['path'],commit=v['commit'],branch=v['branch'])
                                                       for k,v in manifests.items()}))
        receipts=read(self.state/'datasets.json') if (self.state/'datasets.json').exists() else {}
        save(destination/'docs/publication/datasets.json',
             {sha:dict(tag=r['tag'],url=r['url']) for sha,r in sorted(receipts.items())})
        archive=self.state/'branch-archive-receipt.json'
        if archive.exists():
            record=read(archive)
            save(destination/'docs/publication/branch-archive.json',
                 {k:record[k] for k in ('before','after','archived','removed','bundle_sha256')})
        return manifests

    def push_source(self, check=False):
        self.initialize()
        remote = self.remote_sha()
        baseline = read(self.state/'baseline.json')['remote']
        require(remote == baseline, 'Remote advanced since last push/pull; run statusgama and explicitly pullgama when simulation is stopped')
        with tempfile.TemporaryDirectory(prefix='snapshot-',dir=self.state) as temp:
            staged = Path(temp)
            manifests = self.snapshot(staged)
            previous=self.state/'last-push.json'
            if previous.exists() and remote:
                own=read(previous)['commit']
                incoming=[p for p in git(self.work,'diff','--name-only','-z',own,remote).stdout.split('\0') if p]
                conflicts=[p for p in incoming if not same_entry(staged/p,self.work/p)]
                require(not conflicts,'Incoming remote changes must be reconciled into the source before publishing: '
                        + ', '.join(conflicts[:15]))
            # Only this dedicated publication worktree is synchronized/deleted.
            for p in self.work.iterdir():
                if p.name == '.git':
                    continue
                if p.is_dir() and not p.is_symlink():
                    shutil.rmtree(p)
                else:
                    p.unlink()
            shutil.copytree(staged,self.work,dirs_exist_ok=True,symlinks=True)
            git(self.work,'add','--all','--force','--','.')
            require(not any(line.startswith('160000 ') for line in
                            git(self.work,'ls-files','--stage').stdout.splitlines()),
                    'Publication contains a gitlink; source snapshot must contain actual files')
            changes = git(self.work,'diff','--cached','--stat').stdout.strip()
            assert_sources_unchanged(manifests)
            changed = bool(git(self.work,'diff','--cached','--name-only').stdout)
            if changed:
                when = datetime.now(timezone(timedelta(hours=7))).isoformat(timespec='seconds')
                summary = git(self.work,'diff','--cached','--shortstat').stdout.strip()
                git(self.work,'commit','-m',f'{self.machine} [{self.branch}] {when}: {summary}')
            sha = git(self.work,'rev-parse','HEAD').stdout.strip()
            require(self.remote_sha() == remote, 'Remote changed during snapshot; no push performed')
            args = ['push'] + (['--dry-run'] if check else []) + ['origin',f'HEAD:refs/heads/{self.branch}']
            git(self.work,*args)
            if not check:
                require(self.remote_sha()==sha,'Remote branch SHA verification failed')
                api_commit = api('commits/'+sha)
                require(api_commit['sha']==sha,'GitHub commit verification failed')
                git(self.work,'fetch','--no-tags','origin',f'refs/heads/{self.branch}:refs/remotes/origin/{self.branch}')
                require(git(self.work,'rev-parse','FETCH_HEAD^{tree}').stdout.strip()
                        ==git(self.work,'rev-parse','HEAD^{tree}').stdout.strip(),'Remote tree mismatch')
                save(self.state/'baseline.json',dict(remote=sha))
                save(self.state/'last-push.json',dict(machine=self.machine,branch=self.branch,commit=sha,
                     verified_at=time.time(),url=WEB+'/tree/'+self.branch,changes=changes))
            print(json.dumps(dict(action='dry-run' if check else 'source-verified',machine=self.machine,
                  branch=self.branch,commit=sha,changed=changed,url=WEB+'/tree/'+self.branch),ensure_ascii=False))
            return sha

    def upload(self, record, commit):
        privacy = self.permission()
        require(privacy['private'] or self.c.get('allow_public_datasets') is True,
                'Public dataset upload requires explicit authorization')
        identity = record['dataset_sha256']
        tag = f'{self.branch}-{self.machine}-{record["mode"]}-seed{record["seed"]}-{record["run_id"]}-{identity[:12]}'
        releases = api_list('releases?per_page=100')
        # A deterministic dataset identity also deduplicates after local state loss.
        matches = [r for r in releases if ('dataset_sha256='+identity) in (r.get('body') or '')]
        existing = next((r for r in matches if r['tag_name']==tag),None)
        completed = next((r for r in matches if not r['draft']),None)
        if completed:
            self.verify_remote_release(completed, identity)
            return self.record_uploaded(identity, completed)
        if existing:
            # Preserve the draft's original publication identity across retries.
            commit = existing['target_commitish']
            require(re.fullmatch('[0-9a-f]{40}',commit),'Draft target must be an exact publication commit')
        folder=Path(record['folder'])
        with tempfile.TemporaryDirectory(prefix='dataset-',dir=self.state) as temp:
            temp=Path(temp)
            archive=temp/'dataset.tar.gz'
            with archive.open('wb') as output:
                import gzip
                with gzip.GzipFile(filename='',fileobj=output,mode='wb',mtime=0,compresslevel=1) as zipped:
                    with tarfile.open(fileobj=zipped,mode='w|',format=tarfile.PAX_FORMAT) as tar:
                        for relative in sorted(record['files']):
                            p=folder/relative
                            info=tar.gettarinfo(str(p),arcname=record['run_id']+'/'+relative)
                            info.uid=info.gid=0; info.uname=info.gname=''; info.mtime=0; info.mode=0o644
                            with p.open('rb') as content:
                                tar.addfile(info,content)
            verified=verify_dataset(folder/'manifest.json',self.c.get('quiet_seconds',120),full=True)
            require(verified['dataset_sha256']==identity,'Dataset changed during compression')
            archive_sha=digest(archive)
            parts=[]
            with archive.open('rb') as stream:
                index=1
                while True:
                    block=stream.read(min(MAX_ASSET,1024*1024))
                    if not block:
                        break
                    part=temp/f'dataset.tar.gz.part{index:04d}'
                    with part.open('wb') as output:
                        output.write(block)
                        remaining=MAX_ASSET-len(block)
                        while remaining:
                            chunk=stream.read(min(remaining,1024*1024))
                            if not chunk: break
                            output.write(chunk); remaining-=len(chunk)
                    parts.append(part); index+=1
            assets={p.name:dict(sha256=digest(p),bytes=p.stat().st_size) for p in parts}
            manifest=dict(schema='gama-release-dataset-v1',dataset_sha256=identity,
                machine=self.machine,os_branch=self.branch,charging_system=record['mode'],seed=record['seed'],
                run_id=record['run_id'],source_publication_commit=commit,
                archive_sha256=archive_sha,archive_format='concatenated gzip tar parts',assets=assets,
                artifact_hashes=record['files'],scientific_acceptance=False)
            save(temp/'dataset-manifest.json',manifest)
            checksums=''.join(f'{digest(p)}  {p.name}\n' for p in parts+[temp/'dataset-manifest.json'])
            (temp/'SHA256SUMS').write_text(checksums)
            if not existing:
                notes=temp/'release-notes.txt'
                notes.write_text(f'dataset_sha256={identity}\n\nMachine: {self.machine}; branch: {self.branch}.\n'
                    f'Collect: {record["mode"]}; seed: {record["seed"]}; run: {record["run_id"]}.\n'
                    f'Publication commit: {commit}.\n\nNative collection verification passed; scientific acceptance is not granted.\n'
                    'Concatenate dataset.tar.gz.part* in numeric order; verify archive SHA-256 from dataset-manifest.json; extract with tar.\n')
                run('gh','release','create',tag,'--repo',REPOSITORY,'--target',commit,'--draft',
                    '--title',tag,'--notes-file',notes)
                existing=next((r for r in api_list('releases?per_page=100') if r['tag_name']==tag),None)
                require(existing is not None,'Draft Release was not found after creation')
            expected=parts+[temp/'dataset-manifest.json',temp/'SHA256SUMS']
            release=api('releases/'+str(existing['id']))
            current={a['name']:a for a in release['assets']}
            require(set(current)<=set(p.name for p in expected),'Unexpected assets on draft release')
            for p in expected:
                privacy = self.permission()  # checked immediately before each upload
                require(privacy['private'] or self.c.get('allow_public_datasets') is True,
                        'Public dataset upload requires explicit authorization')
                verify_dataset(folder/'manifest.json',self.c.get('quiet_seconds',120),full=False)
                if p.name in current:
                    self.verify_asset(current[p.name],digest(p),p.stat().st_size)
                else:
                    run('gh','release','upload',tag,str(p),'--repo',REPOSITORY)
            release=api('releases/'+str(existing['id']))
            require(len(release['assets'])==len(expected),'Release asset count mismatch')
            for p in expected:
                asset=next(a for a in release['assets'] if a['name']==p.name)
                self.verify_asset(asset,digest(p),p.stat().st_size)
            # GitHub creates a draft's tag when publishing, not when drafting.
            require(release['target_commitish']==commit,'Draft Release commit mismatch')
            api('releases/'+str(release['id']),'--method','PATCH','-F','draft=false')
            release=api('releases/'+str(existing['id']))
            require(not release['draft'],'Release is still a draft')
            require(api('git/ref/tags/'+tag)['object']['sha']==commit,'Release tag commit mismatch')
            return self.record_uploaded(identity,release)

    def verify_asset(self, asset, sha, size):
        require(asset['size']==size and asset['state']=='uploaded' and size<2*1024**3,'Asset size/state mismatch')
        remote_digest=asset.get('digest')
        if remote_digest:
            require(remote_digest=='sha256:'+sha,'GitHub asset digest mismatch')
        else:
            with tempfile.TemporaryDirectory(dir=self.state) as temp:
                p=Path(temp)/'asset'
                with p.open('wb') as out:
                    result=subprocess.run(['gh','api',f'repos/{REPOSITORY}/releases/assets/{asset["id"]}',
                                           '-H','Accept: application/octet-stream'],stdout=out,stderr=subprocess.PIPE)
                require(result.returncode==0 and digest(p)==sha,'Downloaded asset SHA256 mismatch')

    def verify_remote_release(self, release, identity):
        with tempfile.TemporaryDirectory(dir=self.state) as temp:
            run('gh','release','download',release['tag_name'],'--repo',REPOSITORY,
                '--pattern','dataset-manifest.json','--pattern','SHA256SUMS','--dir',temp)
            m=read(Path(temp)/'dataset-manifest.json')
            require(m['dataset_sha256']==identity,'Remote dataset manifest identity mismatch')
            require(api('git/ref/tags/'+release['tag_name'])['object']['sha']==m['source_publication_commit'],
                    'Existing Release tag does not match its publication commit')
            sums={line.split('  ',1)[1]:line.split('  ',1)[0]
                  for line in (Path(temp)/'SHA256SUMS').read_text().splitlines()}
            require(sums.get('dataset-manifest.json')==digest(Path(temp)/'dataset-manifest.json'),
                    'Remote checksum manifest mismatch')
            expected=dict(m['assets'])
            expected['dataset-manifest.json']=dict(sha256=digest(Path(temp)/'dataset-manifest.json'),
                                                   bytes=(Path(temp)/'dataset-manifest.json').stat().st_size)
            expected['SHA256SUMS']=dict(sha256=digest(Path(temp)/'SHA256SUMS'),
                                      bytes=(Path(temp)/'SHA256SUMS').stat().st_size)
            require(set(expected)=={a['name'] for a in release['assets']},'Incomplete remote release')
            for a in release['assets']:
                self.verify_asset(a,expected[a['name']]['sha256'],expected[a['name']]['bytes'])

    def record_uploaded(self, identity, release):
        path=self.state/'datasets.json'
        records=read(path) if path.exists() else {}
        records[identity]=dict(tag=release['tag_name'],url=release['html_url'],verified_at=time.time())
        save(path,records)
        print(json.dumps(dict(action='dataset-verified',dataset_sha256=identity,url=release['html_url'])))
        return records[identity]

    def push(self, check=False, automatic=False):
        # The automatic adapter only invokes publication for completed new datasets.
        good,blocked=self.candidates(full=automatic)
        if automatic and not any(not r['uploaded'] for r in good):
            print('No new verified Collect dataset; automatic publisher idle.')
            return
        sha=self.push_source(check=check)
        if not check:
            good,blocked=self.candidates(full=True)
            for record in good:
                self.upload(record,sha)
        save(self.state/'dataset-scan.json',dict(at=time.time(),eligible=good,blocked=blocked))
        print(f'{self.machine} / {self.branch}: {len(good)} eligible datasets; {len(blocked)} blocked or still running. '+WEB+'/releases')

    def pull(self):
        require(not simulation_running(), 'Simulation is running; pull/merge is blocked')
        self.initialize()
        require(not simulation_running(), 'Simulation started; pull is blocked')
        git(self.work,'fetch','--no-tags','origin',f'refs/heads/{self.branch}:refs/remotes/origin/{self.branch}')
        git(self.work,'merge','--ff-only','FETCH_HEAD')
        sha=git(self.work,'rev-parse','HEAD').stdout.strip()
        require(self.remote_sha()==sha,'Remote moved during pull; retry explicitly')
        save(self.state/'baseline.json',dict(remote=sha))
        print(f'Downloaded {self.branch} {sha} into {self.work}. Live simulation sources were preserved; review incoming files before applying.')

    def status(self):
        self.permission()
        remote=self.remote_sha()
        local=git(self.work,'rev-parse','HEAD').stdout.strip() if self.work.exists() else None
        delta=None
        if local and remote:
            git(self.work,'fetch','--no-tags','origin','refs/heads/'+self.branch)
            delta=git(self.work,'rev-list','--left-right','--count','HEAD...FETCH_HEAD').stdout.strip()
        good,blocked=self.candidates(full=False)
        projects={label:git(Path(path),'status','--short',check=False).stdout.splitlines()
                  for label,path in dict(project=self.c['project'],**self.c.get('source_snapshots',{})).items()}
        unpublished={}
        published=self.work/'docs/publication/source-manifest.json'
        if published.exists():
            for label,record in read(published).items():
                source=Path(record['path']);actual={}
                for directory,dirs,names in os.walk(source,followlinks=False):
                    dirs[:]=[d for d in dirs if d not in BLOCKED and not d.endswith('.egg-info')
                             and not (Path(directory)/d).is_symlink()]
                    for name in names:
                        p=Path(directory)/name
                        if (name in BLOCKED or p.is_symlink() or secret_name(p)
                                or p.suffix.lower() in DATA_SUFFIXES or p.stat().st_size>=MAX_BLOB):continue
                        actual[str(p.relative_to(source))]=digest(p)
                expected={p:r['sha256'] for p,r in record['files'].items()}
                unpublished[label]=sorted(p for p in set(actual)|set(expected) if actual.get(p)!=expected.get(p))
        print(json.dumps(dict(machine=self.machine,os=platform.system(),branch=self.branch,
            project=self.c['project'],publisher=str(self.work),local_commit=local,remote_commit=remote,
            ahead_behind=delta,source_git_changes=projects,unpublished_source_files=unpublished,
            simulation_running=simulation_running(),
            datasets_pending=[{k:v for k,v in r.items() if k!='files'} for r in good if not r['uploaded']],
            datasets_uploaded=sum(r['uploaded'] for r in good),blocked_datasets=blocked),indent=2,ensure_ascii=False))


def simulation_running():
    if os.name=='nt':
        result=run('tasklist','/FO','CSV','/NH')
        return bool(re.search(r'(?i)"(?:javaw?|gama)[.]exe"',result.stdout))
    for p in Path('/proc').iterdir():
        if p.name.isdigit():
            try:
                name=(p/'comm').read_text().strip().lower()
                command=(p/'cmdline').read_bytes().replace(b'\0',b' ').lower()
                if name.startswith(('java','gama')) and (b'gama' in command or b'equinox' in command):
                    return True
                if name.startswith('python') and any(x in command for x in
                       (b'run_session.py',b'campaign.py',b'recovery_pipeline/supervisor')):
                    return True
            except (OSError,ProcessLookupError):
                pass
    return False


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['push','pull','status','auto','configure'],nargs='?',default='push')
    default_cfg = ROOT/'operations/gama-sync/config.json'
    if not default_cfg.exists():
        default_cfg = ROOT/'ops/gama-sync/config.json'
    parser.add_argument('--config',default=str(default_cfg))
    parser.add_argument('--check',action='store_true',help='Prepare source commit and dry-run push; upload nothing')
    args=parser.parse_args()
    try:
        sync=Sync(args.config)
        with lock(sync.state/'sync.lock'):
            if args.action in {'push','auto'}: sync.push(args.check,automatic=args.action=='auto')
            elif args.action=='pull': sync.pull()
            elif args.action=='configure':sync.configure_project_git()
            else: sync.status()
    except BlockingIOError:
        print('GAMA publisher already active; '+('automatic check skipped.' if args.action=='auto' else 'retry after it finishes.'),file=sys.stderr)
        return 0 if args.action=='auto' else 1
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as error:
        print('GAMA sync stopped: '+str(error),file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    sys.exit(main())
