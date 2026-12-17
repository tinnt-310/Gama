#!/usr/bin/env python3
"""Offline evidence and pending-generation audit. Never executes or modifies training.

Run with the registered Python and PYTHONPATH from the frozen optimizer checkout.
Only load the trusted local controller checkpoint. Reports go outside execution/.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import pickle
from statistics import median
from zoneinfo import ZoneInfo

import cma
import numpy as np


def load(path):
    return json.loads(Path(path).read_text())


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


def same_rng(a, b):
    return (a[0] == b[0] and np.array_equal(a[1], b[1])
            and a[2:] == b[2:])


def same_identity(a, b):
    # JSON journals encode the checkpoint's design tuples as arrays.
    return json.dumps(a, sort_keys=True, allow_nan=False) == json.dumps(b, sort_keys=True, allow_nan=False)


def recovery_action(folder, manifest, maximum=2):
    if manifest.get('status') == 'complete':
        return 'REUSE_AFTER_STRICT_F04'
    require(manifest.get('error_type') in ('InterruptedError', 'interrupted'),
            'Unexplained native failure; explicit diagnosis required')
    archive = folder.parent / '_incomplete'
    attempts = len(list(archive.glob(folder.name + '_*'))) if archive.exists() else 0
    require(attempts < maximum, 'Controlled partial archive limit reached')
    return 'RESTART_ONLY_UNSEALED_EPISODE_AFTER_NEW_GRANT_AND_IDENTITY_MIGRATION'


def safe_artifact(folder, name):
    path = (folder / name).resolve()
    require(path.is_relative_to(folder.resolve()), 'Artifact path escapes episode')
    return path


def source_files(checkout, source):
    checks = []
    for group in ('gaml', 'orchestrator', 'gis', 'configuration_fixtures', 'launcher'):
        for name, expected in source[group].items():
            path = checkout / name
            actual = digest(path)
            require(actual == expected, 'Frozen source changed: ' + str(path))
            checks.append(dict(path=str(path), sha256=actual))
    for ref in source['native_kernel']['artifacts']:
        require(digest(ref['path']) == ref['sha256'], 'Frozen kernel artifact changed')
        checks.append(ref)
    return checks


def replay_checkpoint(state, root, metrics):
    from ranr.gama.training import generation_fitness

    require(len(state['slots']) == 1, 'Audit expects the registered single exploratory slot')
    slot = state['slots'][0]
    reg = state['registration']
    strategy = cma.CMAEvolutionStrategy(np.zeros(20), 1.,
        dict(seed=slot['seed'], popsize=4, verbose=-9, CMA_elitist=False))
    rounds = []
    base = root / 'execution/optimizer' / slot['method'] / str(slot['seed'])
    for generation in range(slot['generation']):
        records = load(base / 'generations' / f'{generation}.json')
        require([r['candidate'] for r in records] == list(range(4)), 'Candidate ordering changed')
        asked = strategy.ask()
        require(np.array_equal(asked, [r['parameters'] for r in records]), 'CMA ask mismatch')
        groups = [[metrics[str(base / 'candidates' / str(generation) / str(i) / case)]
                   for case, seed in reg['candidate_design']] for i in range(4)]
        vectors, ranks = generation_fitness(groups, reg['candidate_design'])
        require(vectors == [r['fitness_vector'] for r in records], 'Native fitness mismatch')
        require(ranks == [r['generation_rank'] for r in records], 'Generation ranking mismatch')
        strategy.tell(asked, ranks)  # In-memory replay only; never writes controller state.
        history = slot['history'][generation]
        winner = min(range(4), key=lambda i: tuple(vectors[i]))
        require(history['validation_parameters'] == records[winner]['parameters'], 'Wrong validation selection')
        val = [metrics[str(base / 'validation' / str((generation + 1) * 4) / case)]
               for case, seed in reg['validation_design']]
        from ranr.gama.contracts import aggregate_fitness
        require(aggregate_fitness(val, reg['validation_design']) == history['validation_fitness_vector'],
                'Fixed validation/checkpoint mismatch')
        rounds.append(dict(generation=generation + 1, native_vectors=vectors, ranks=ranks,
                           winner=winner, fixed_validation=history['validation_fitness_vector']))
    require(slot['pending_validation'] is None, 'Handle pending validation before next population')
    pending = strategy.ask() if slot['pending'] is not None else None
    require(pending is not None and np.array_equal(pending, slot['pending']), 'Pending population changed')
    require(same_rng(np.random.get_state(), slot['rng']), 'Saved RNG does not match full replay')
    actual = slot['optimizer']
    for field in ('mean', 'C', 'pc', 'B', 'D'):
        require(np.array_equal(getattr(strategy, field), getattr(actual, field)), 'CMA state mismatch: ' + field)
    for field in ('countiter', 'countevals', 'sigma'):
        require(getattr(strategy, field) == getattr(actual, field), 'CMA state mismatch: ' + field)
    require(actual.countiter == slot['generation'] and slot['evaluations'] == actual.countevals,
            'Committed update counters inconsistent')
    require(slot['best_vector'] == min((h['validation_fitness_vector'] for h in slot['history']), key=tuple),
            'Best candidate was not selected from fixed validations')
    return dict(status='PASS', completed_updates=int(actual.countiter), rounds=rounds,
                pending_population_equal=True, saved_RNG_equal=True,
                mean_covariance_paths_sampler_equal=True,
                note='Two in-memory tell replays; zero updates to the real optimizer')


def audit(root, output):
    from ranr.gama.headless import checked_result

    root, output = root.resolve(), output.resolve()
    require(not output.is_relative_to(root / 'execution'), 'Do not write inside native execution evidence')
    checkpoint = root / 'execution/optimizer/checkpoint.pkl'
    raw = checkpoint.read_bytes()
    state = pickle.loads(raw)  # Trusted local controller output, never an uploaded pickle.
    reg = state['registration']
    contract_path = root / 'EXPLORATORY_EXECUTION_CONTRACT_runtime_revision1.json'
    contract = load(contract_path)
    require(digest(contract_path) == reg['execution_contract_sha256'], 'Checkpoint contract changed')
    require(digest(reg['authorization']['path']) == reg['authorization']['sha256'], 'Authorization changed')
    protected = load(root / 'reports/overnight_20261121/PROTECTED_DEPENDENCIES.json')['checks']
    for ref in protected:
        require(digest(ref['path']) == ref['sha256'], 'Protected evidence changed: ' + ref['path'])
    sources = source_files(Path(contract['optimizer_checkout']), reg['source'])
    sources += source_files(Path(contract['native_checkout']), reg['native_execution_source'])
    journal_paths = [root / 'execution/budget/training_time.json', root / 'execution/optimizer/training_time.json']
    journals = [load(p) for p in journal_paths]
    require(all(j['active'] is False for j in journals), 'Audit requires stopped training clocks')
    require(same_identity(journals[1]['identity'], reg), 'Slot journal registration mismatch')
    require(journals[0]['identity'] == contract['budget_account']['identity'], 'Global time account changed')
    require(journals[1]['consumed_seconds'] >= state['active_seconds'], 'Active time decreased')
    metrics, episodes, partials, references = {}, [], [], []
    for base in (root / 'execution/preflight', root / 'execution/optimizer'):
        for path in sorted(base.rglob('manifest.json')):
            if '_incomplete' in path.parts:
                continue
            manifest = load(path)
            if 'config' not in manifest:
                continue
            folder = path.parent
            if manifest['status'] != 'complete':
                action = recovery_action(folder, manifest)
                partials.append(dict(path=str(folder), manifest_sha256=digest(path), action=action,
                    error_type=manifest.get('error_type'), error=manifest.get('error'),
                    started_at=manifest.get('started_at'), finished_at=manifest.get('finished_at')))
                continue
            for name in manifest['artifact_hashes']:
                safe_artifact(folder, name)
            require(manifest['source'] == reg['native_execution_source'], 'Native source mismatch')
            expected = {k: manifest[k] for k in ('source', 'config', 'parameters')}
            row = checked_result(folder, expected, validate_raw=True)
            metrics[str(folder)] = row
            episodes.append(dict(path=str(folder), manifest_sha256=digest(path),
                artifact_count=len(manifest['artifact_hashes']), fitness=row['fitness_vector'],
                wall_seconds=manifest['finished_at'] - manifest['started_at']))
            references.append(dict(path=str(path), sha256=digest(path)))
    slot = state['slots'][0]
    pending_root = root / 'execution/optimizer' / slot['method'] / str(slot['seed']) / 'candidates' / str(slot['generation'])
    pending = []
    for i, theta in enumerate(slot['pending']):
        folder = pending_root / str(i) / 'burst'
        manifest = load(folder / 'manifest.json')
        require(np.array_equal(manifest['parameters']['parameters'], theta), 'Pending manifest/vector mismatch')
        pending.append(dict(candidate=i, path=str(folder), action=recovery_action(folder, manifest)))
    replay = replay_checkpoint(state, root, metrics)
    best = load(root / 'reports/overnight_20261121/BEST_VALIDATED_CANDIDATE.json')
    require(best['fitness_vector'] == slot['best_vector'] and best['parameters'] == slot['best_parameters'],
            'Published best/checkpoint mismatch')
    for ref in best['native_evidence'].values():
        require(digest(ref['path']) == ref['sha256'], 'Published best artifact changed')
    require(checkpoint.read_bytes() == raw, 'Checkpoint changed during audit')
    output.mkdir(parents=True, exist_ok=True)
    backup = output / ('checkpoint_' + hashlib.sha256(raw).hexdigest() + '.pkl')
    if not backup.exists():
        with backup.open('xb') as stream:
            stream.write(raw)
    require(backup.read_bytes() == raw, 'Backup differs from original')
    for path, journal in zip(journal_paths, journals):
        backup_journal = output / (path.parent.name + '_training_time_' + digest(path) + '.json')
        if not backup_journal.exists():
            with backup_journal.open('xb') as stream:
                stream.write(path.read_bytes())
    candidate_walls = [e['wall_seconds'] for e in episodes if '/candidates/' in e['path']]
    return dict(status='PASS', scope='Offline resume evidence audit; no new native, gate or authorization',
        at=datetime.now(ZoneInfo('Asia/Bangkok')).isoformat(), native_runs_started=0,
        real_optimizer_updates_performed=0, checkpoint=dict(path=str(checkpoint), sha256=digest(checkpoint), backup=str(backup)),
        protected_checks=len(protected), frozen_source_checks=len(sources), source_files=sources,
        sealed_episodes=episodes, sealed_count=len(episodes), artifact_checks=sum(e['artifact_count'] for e in episodes),
        strict_raw_F04_revalidated=True, replay=replay, pending=pending, partials=partials,
        budget=dict(global_consumed=journals[0]['consumed_seconds'], slot_consumed=journals[1]['consumed_seconds'],
                    clocks_inactive=True, registration_preserved=True),
        performance=dict(candidate_wall_median_seconds=median(candidate_walls),
                         partial_last_attempt_seconds=[p['finished_at']-p['started_at'] for p in partials],
                         note='Observed duration is not a guaranteed future runtime; late admission diagnosis is separate'),
        best_fitness=slot['best_vector'], best_parameters=slot['best_parameters'],
        native_resume='AUTHORIZATION_REQUIRED: missing new allowance and absolute deadline; identity migration also required',
        official_training=False, MODEL=False, accuracy_target60='FAIL')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.root, args.output)
    (args.output / 'RESUME_AUDIT.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ('status', 'sealed_count', 'artifact_checks', 'protected_checks', 'best_fitness')}))


if __name__ == '__main__':
    main()
