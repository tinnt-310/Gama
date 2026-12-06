"""Build/verify a bounded adapter after source commit; never launches native jobs."""
import argparse
import json
from pathlib import Path
from ranr.gama.scoped_evidence import build_compatibility, verify_compatibility


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('build','verify'))
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--temporal-binding',type=Path)
    parser.add_argument('--finite-validation',type=Path)
    parser.add_argument('--energy-regression',type=Path)
    parser.add_argument('--ab-registration',type=Path)
    args=parser.parse_args()
    if args.action=='build':
        names=('temporal_binding','finite_validation','energy_regression','ab_registration')
        if any(getattr(args,n) is None for n in names):
            parser.error('Build requires all four immutable historical evidence inputs')
        proof=build_compatibility(output=args.output,**{n:getattr(args,n) for n in names})
    else:
        proof=verify_compatibility(args.output)
    print(json.dumps(dict(status='SCOPED_COMPATIBILITY_VERIFIED',target_commit=proof['target_commit'],
        scopes=proof['scopes'],finite_native_fixtures=len(proof['finite_native_fixtures']),
        native_binding_methods=4,full_native_F04_episodes=len(proof['full_native']),
        global_scientific_PASS=False,MODEL=False)))


if __name__=='__main__':
    main()
