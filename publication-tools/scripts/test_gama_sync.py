#!/usr/bin/env python3
"""Safety and local-remote integration tests; never contact GitHub."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import gama_sync as g


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def dataset(self):
        folder=self.root/'collection_test_800001';folder.mkdir()
        conf=dict(charging_system_mode='fixed_station',seed=800001,measure_minutes=10080,
                  warmup_minutes=360,deadline_minutes=360,step_seconds=60)
        source=dict(frozen='test')
        records={
            'verification_receipt.json':dict(status='NATIVE_SESSION_VERIFIED',dataset_verified=True,
                source_sha256=g.canonical_hash(source),configuration_sha256=g.canonical_hash(conf)),
            'physical_validation.json':dict(passed=True),
            'measurement_validation.json':dict(measurement_minutes=10080),
            'completion.json':dict(status='complete',run_id=folder.name,finished_min=10800),
            'configuration.json':conf,'collection_audit.json':dict(passed=True),
            'day_validation.json':dict(passed=True),'gateway_validation.json':dict(passed=True),
            'payload_validation.json':dict(passed=True),'metrics.json':dict(communication_bytes=0)}
        for name,data in records.items():g.save(folder/name,data)
        m=dict(status='complete',dataset_verified=True,experiment_kind='collection',protocol_eligible=True,
               native_verification=True,config=conf,source=source,run_id=folder.name,
               configuration_sha256=g.canonical_hash(conf),source_sha256=g.canonical_hash(source),
               artifact_hashes={name:g.digest(folder/name) for name in records})
        g.save(folder/'manifest.json',m)
        return folder

    def test_completed_dataset_and_hash_tampering(self):
        folder=self.dataset()
        self.assertEqual(g.verify_dataset(folder/'manifest.json',quiet=0)['mode'],'fixed_station')
        (folder/'metrics.json').write_text('{"communication_bytes": 9}')
        with self.assertRaisesRegex(ValueError,'SHA256 mismatch'):
            g.verify_dataset(folder/'manifest.json',quiet=0)

    def test_running_failed_and_unquiet_dataset(self):
        folder=self.dataset();p=folder/'manifest.json';m=g.read(p)
        with self.assertRaisesRegex(ValueError,'quiescent'):g.verify_dataset(p,quiet=120)
        m['status']='running';g.save(p,m)
        with self.assertRaisesRegex(ValueError,'Not complete'):g.verify_dataset(p,quiet=0)
        m['status']='verification_failed';g.save(p,m)
        with self.assertRaisesRegex(ValueError,'Not complete'):g.verify_dataset(p,quiet=0)

    def test_open_writer_and_symlink_refused(self):
        folder=self.dataset();p=folder/'metrics.json'
        with p.open('a'):
            with self.assertRaisesRegex(ValueError,'active writers'):
                g.verify_dataset(folder/'manifest.json',quiet=0)
        contents=p.read_bytes();p.unlink();q=self.root/'elsewhere';q.write_bytes(contents);p.symlink_to(q)
        with self.assertRaisesRegex(ValueError,'Missing/unsafe'):
            g.verify_dataset(folder/'manifest.json',quiet=0)

    def test_failed_validator_and_known_bad_counter_refused(self):
        folder=self.dataset();p=folder/'day_validation.json'
        g.save(p,dict(passed=False))
        with self.assertRaisesRegex(ValueError,'reports failure'):
            g.verify_dataset(folder/'manifest.json',quiet=0)
        g.save(p,dict(passed=True));g.save(folder/'metrics.json',dict(communication_bytes=-1))
        with self.assertRaisesRegex(ValueError,'negative communication'):
            g.verify_dataset(folder/'manifest.json',quiet=0)

    def test_secrets_in_data_and_path_traversal_refused(self):
        folder=self.dataset();p=folder/'configuration.json'
        g.save(p,dict(token='ghp_'+'A'*36))
        with self.assertRaisesRegex(ValueError,'Possible credential'):
            g.verify_dataset(folder/'manifest.json',quiet=0)
        g.save(p,{})
        m=g.read(folder/'manifest.json');m['artifact_hashes']['../outside']='0'*64;g.save(folder/'manifest.json',m)
        # Restore the modified configuration's hash to reach traversal validation.
        m['artifact_hashes']['configuration.json']=g.digest(p);g.save(folder/'manifest.json',m)
        with self.assertRaisesRegex(ValueError,'Unsafe dataset'):
            g.verify_dataset(folder/'manifest.json',quiet=0)

    def git(self, path, *args):
        return g.run('git','-C',path,*args).stdout.strip()

    def setup_remote(self):
        project=self.root/'project';project.mkdir()
        self.git(project,'init','-b','simulation-keep')
        self.git(project,'config','user.name','Test');self.git(project,'config','user.email','test@example.org')
        (project/'models').mkdir();(project/'models/main.gaml').write_text('model fixture\n')
        (project/'.gitignore').write_text('outputs/\n')
        self.git(project,'add','.');self.git(project,'commit','-m','initial')
        remote=self.root/'remote.git';g.run('git','init','--bare',remote)
        self.git(project,'push',str(remote),'HEAD:refs/heads/main')
        (project/'models/main.gaml').write_text('model dirty\n')
        (project/'new.py').write_text('print("uncommitted")\n')
        (project/'outputs').mkdir();(project/'outputs/raw.csv').write_text('never in Git\n')
        config=self.root/'config.json';g.save(config,dict(machine_id='machine-1',repository=g.REPOSITORY,
            project=str(project),state=str(self.root/'state'),source_snapshots={},report_directories=[],dataset_roots=[]))
        self.addCleanup(patch.stopall)
        patch.object(g,'URL',str(remote)).start()
        patch.object(g.Sync,'permission',return_value=dict(private=False,permissions=dict(push=True))).start()
        patch.object(g,'api',side_effect=lambda endpoint,*a,**kw:dict(sha=endpoint.split('/')[-1])).start()
        return project,remote,g.Sync(config)

    def test_publication_preserves_dirty_source_and_main_and_is_idempotent(self):
        project,remote,s=self.setup_remote()
        before=self.git(project,'status','--porcelain');head=self.git(project,'rev-parse','HEAD')
        main=self.git(remote,'rev-parse','refs/heads/main')
        first=s.push_source();second=s.push_source()
        self.assertEqual(first,second)
        self.assertEqual(self.git(remote,'rev-parse','refs/heads/main'),main)
        self.assertEqual(self.git(remote,'rev-parse','refs/heads/linux'),first)
        self.assertEqual(self.git(s.work,'rev-parse','--abbrev-ref','@{upstream}'),'origin/linux')
        self.assertEqual(self.git(project,'rev-parse','HEAD'),head)
        self.assertEqual(self.git(project,'status','--porcelain'),before)
        self.assertEqual(self.git(project,'branch','--show-current'),'simulation-keep')
        self.assertNotIn('outputs/raw.csv',self.git(remote,'ls-tree','-r','--name-only','linux'))
        # The installed hook rejects even an explicit accidental push to main.
        self.assertNotEqual(g.git(s.work,'push','origin','HEAD:refs/heads/main',check=False).returncode,0)

    def test_remote_advance_refused_without_overwriting(self):
        project,remote,s=self.setup_remote();s.push_source()
        clone=self.root/'other';g.run('git','clone','--branch','linux',remote,clone)
        self.git(clone,'config','user.name','Other');self.git(clone,'config','user.email','other@example.org')
        (clone/'other.txt').write_text('preserve remote contribution')
        self.git(clone,'add','.');self.git(clone,'commit','-m','external update');self.git(clone,'push','origin','linux')
        sha=self.git(remote,'rev-parse','linux')
        with self.assertRaisesRegex(ValueError,'Remote advanced'):s.push_source()
        self.assertEqual(self.git(remote,'rev-parse','linux'),sha)
        with patch.object(g,'simulation_running',return_value=False):s.pull()
        with self.assertRaisesRegex(ValueError,'must be reconciled'):s.push_source()
        self.assertEqual(self.git(remote,'rev-parse','linux'),sha)
        (project/'other.txt').write_text('preserve remote contribution')
        reconciled=s.push_source()
        self.assertEqual(self.git(remote,'rev-parse','linux'),reconciled)

    def test_branch_readme_survives_republication_without_changing_source(self):
        project,remote,s=self.setup_remote()
        (project/'README.md').write_text('Original simulation documentation\n')
        template=self.root/'linux-readme.md'
        template.write_text('# Linux machine-1\nUse Bash pushgama.\n')
        s.c['documentation_overlays']={'README.md':str(template)}
        before=self.git(project,'status','--porcelain')
        first=s.push_source()
        self.assertEqual(self.git(remote,'show','linux:README.md'),template.read_text().strip())
        self.assertEqual((project/'README.md').read_text(),'Original simulation documentation\n')
        self.assertEqual(self.git(project,'status','--porcelain'),before)
        self.assertEqual(s.push_source(),first)

    def test_pull_blocked_while_simulation_running(self):
        _,_,s=self.setup_remote()
        with patch.object(g,'simulation_running',return_value=True):
            with self.assertRaisesRegex(ValueError,'Simulation is running'):s.pull()

    def test_os_machine_mismatch_rejected(self):
        config=self.root/'config.json'
        g.save(config,dict(repository=g.REPOSITORY,machine_id='machine-2'))
        with self.assertRaisesRegex(ValueError,'OS disagree'):g.Sync(config)

    def test_source_worktree_gitfile_is_excluded(self):
        project,_,_=self.setup_remote()
        worktree=self.root/'source-worktree'
        self.git(project,'worktree','add','-b','frozen-source',str(worktree))
        target=self.root/'copy'
        target.mkdir()
        record=g.copy_source(worktree,target)
        self.assertTrue((target/'models/main.gaml').is_file())
        self.assertNotIn('.git',record['files'])
        self.assertFalse((target/'.git').exists())

    def test_paginated_api_works_with_old_github_cli(self):
        with patch.object(g,'run',return_value=SimpleNamespace(stdout='[{"id":1}]\n[{"id":2}]\n')):
            self.assertEqual(g.api_list('releases'),[dict(id=1),dict(id=2)])

    def test_asset_digest_mismatch_is_rejected(self):
        _,_,s=self.setup_remote()
        asset=dict(size=42,state='uploaded',digest='sha256:'+'a'*64)
        s.verify_asset(asset,'a'*64,42)
        with self.assertRaisesRegex(ValueError,'digest mismatch'):s.verify_asset(asset,'b'*64,42)
        with self.assertRaisesRegex(ValueError,'size/state'):s.verify_asset(asset,'a'*64,43)

    def test_existing_dataset_release_prevents_duplicate_upload(self):
        _,_,s=self.setup_remote()
        s.c['allow_public_datasets']=True
        identity='a'*64
        release=dict(tag_name='existing-from-other-machine',draft=False,body='dataset_sha256='+identity)
        with patch.object(g,'api_list',return_value=[release]), \
             patch.object(s,'verify_remote_release') as verify, \
             patch.object(s,'record_uploaded',return_value=dict(existing=True)):
            self.assertEqual(s.upload(dict(dataset_sha256=identity,mode='fixed_station',seed=1,run_id='run'), 'b'*40),dict(existing=True))
            verify.assert_called_once_with(release,identity)


if __name__=='__main__':unittest.main()
