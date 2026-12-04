#!/usr/bin/env python3
"""One-time branch consolidation, preserving original remote commits under tags."""
from datetime import datetime
import argparse
from pathlib import Path
import json
import sys

import gama_sync as g


def branches():
    return {r['name']:r['commit']['sha'] for r in g.api_list('branches?per_page=100')}


def main(apply=False, prepared_receipt=None):
    state=g.Sync(g.ROOT/'ops/gama-sync/config.json').state
    folder=state/'branch-archive'/datetime.now().strftime('%Y%m%dT%H%M%S')
    folder.mkdir(parents=True)
    before=branches()
    if apply:
        g.require(prepared_receipt is not None,'--apply requires the exact approved --receipt')
        prepared=g.read(prepared_receipt)
        g.require(prepared.get('prepared_only') is True,'Receipt is not a prepared branch plan')
        g.require(g.digest(Path(prepared['bundle']))==prepared['bundle_sha256'],'Prepared backup checksum mismatch')
        targets={n:prepared['before'][n] for n in prepared['proposed_removals']}
        g.require(not set(targets)&{'main','linux','windows'},'Protected branch in removal plan')
    else:
        targets={n:sha for n,sha in before.items() if n not in {'main','linux','windows'}}
    g.require('main' in before and 'linux' in before,'Publish Linux before branch consolidation')
    bare=folder/'archive.git'
    g.run('git','init','--bare',bare)
    # Fetch exact existing remote heads. This archive repository never pushes.
    g.git(bare,'fetch','--no-tags',g.URL,'refs/heads/*:refs/heads/*')
    for name,sha in before.items():
        g.require(g.git(bare,'rev-parse','refs/heads/'+name).stdout.strip()==sha,
                  'Remote changed during archival; rerun before removing any refs')
    bundle=folder/'Gama-remote-branches.bundle'
    g.git(bare,'bundle','create',bundle,'--all')
    g.git(bare,'bundle','verify',bundle)
    bundled={line.split(' ',1)[1]:line.split(' ',1)[0]
             for line in g.git(bare,'bundle','list-heads',bundle).stdout.splitlines()}
    g.require(all(bundled.get('refs/heads/'+name)==sha for name,sha in before.items()),'Bundle refs mismatch')
    report=dict(before=before,bundle=str(bundle),bundle_sha256=g.digest(bundle),archived={},removed=[],skipped=[])
    g.save(folder/'receipt.json',report)
    if 'windows' not in before:
        g.api('git/refs','--method','POST','-f','ref=refs/heads/windows','-f','sha='+before['main'])
        g.require(branches()['windows']==before['main'],'Windows initial ref mismatch')
    for name,sha in targets.items():
        if before.get(name)!=sha:
            report['skipped'].append(name)
            continue
        tag='archive/branches/'+name+'/'+sha[:12]
        existing=g.api('git/ref/tags/'+tag,missing=True)
        if not existing:
            g.api('git/refs','--method','POST','-f','ref=refs/tags/'+tag,'-f','sha='+sha)
        g.require(g.api('git/ref/tags/'+tag)['object']['sha']==sha,'Archive tag mismatch: '+name)
        report['archived'][name]=dict(tag=tag,sha=sha)
        g.save(folder/'receipt.json',report)
    report['proposed_removals']=list(targets)
    report['prepared_only']=not apply
    # All identities exist in a verified bundle AND remote tags. Deletion is a
    # separate operation and requires explicit approval for these existing refs.
    if apply:
        for name,sha in targets.items():
            if name not in report['archived']:continue
            current=branches()
            if current.get(name)!=sha:
                report['skipped'].append(name)
                g.save(folder/'receipt.json',report)
                continue
            g.api('git/refs/heads/'+name,'--method','DELETE')
            g.require(name not in branches(),'Remote branch deletion verification failed')
            report['removed'].append(name)
            g.save(folder/'receipt.json',report)
    report['after']=branches()
    g.require(report['after']['main']==before['main'],'main changed during consolidation')
    g.save(folder/'receipt.json',report)
    g.save(state/'branch-archive-receipt.json',report)
    print(json.dumps(dict(branches=report['after'],archived=len(report['archived']),
                         removed=len(report['removed']),receipt=str(folder/'receipt.json')),indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',help='Delete archived remote branches; explicit user approval required')
    parser.add_argument('--receipt',help='Exact prepared receipt the user approved for deletion')
    args=parser.parse_args()
    try:main(apply=args.apply,prepared_receipt=args.receipt)
    except (ValueError,OSError) as error:
        print('Branch consolidation stopped: '+str(error),file=sys.stderr);sys.exit(1)
