"""Deterministic supervisor entry points; never bypass scientific prerequisites."""
import argparse
import json
from pathlib import Path
from .execution import assert_checkout_modules
from .headless import RunConfig, validate_calibration_binding, provenance
from .standing_authority import bind_authority
from .training import train, verify_official_prerequisites
from .evaluation import evaluate_models


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'train', 'evaluate'))
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--budget', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--models', type=Path)
    parser.add_argument('--standing-authority', type=Path)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args(argv)
    assert_checkout_modules()
    config = RunConfig.load(args.config)
    validate_calibration_binding(config)
    authority = bind_authority(args.standing_authority) if args.standing_authority else None
    if args.workers < 1 or (authority is None and args.workers > 2):
        parser.error('workers must be positive and within explicitly bound authority')
    if args.action in ('train', 'preflight'):
        if args.budget is None:
            parser.error('--budget required for preflight/train')
        # Preflight is read-only. The trainer rechecks these prerequisites after
        # supervisor dispatch and still takes the sole optimizer lock itself.
        specification=verify_official_prerequisites(config, args.budget, standing_authority=authority)
        if authority is None and args.workers > specification['workers']:
            parser.error('workers exceed legacy registered benchmark')
    if args.action == 'preflight':
        result = dict(kind='official_training_preflight', passed=True, source=provenance(),
            native_started=False, official_training_started=False)
    elif args.action == 'train':
        if args.output is None:
            parser.error('--output required for train')
        result = train(config, args.output, args.budget, resume=args.resume,
            workers_override=args.workers, standing_authority=args.standing_authority)
    else:
        if args.models is None or args.output is None:
            parser.error('--models and --output required for evaluate')
        rows = evaluate_models(config, args.models, args.output, args.workers,
            standing_authority=args.standing_authority)
        result = dict(status='complete', episodes=len(rows))
    print(json.dumps(result, allow_nan=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
