"""Source-bound simulation readiness, with legacy field-strict reviews preserved.

The current v2 protocol accepts sourced simulation assumptions separately from
unverified legal/field rights. Bounded development remains explicitly scoped.
"""
import json, os
from pathlib import Path
from ranr.paths import ROOT, digest


MODEL_CHECKS=frozenset(('raw_osm_coverage','directed_native_graph','native_turn_history',
    'station_attachment_sensitivity','both_modes_physical_energy','paired_exogenous_and_reproducibility',
    'collect_consumer_schema','portable_gama193','long_duration_resource_admission'))


def _require_simulation_readiness(review):
    reasons=[]
    stations=review.get('stations',[])
    if len(stations)!=11 or {r.get('station')for r in stations}!={'cs_'+str(i)for i in range(1,12)}:
        reasons.append('simulation review must cover exactly 11 station identities')
    for station in stations:
        if station.get('classification') not in ('VERIFIED','INFERRED','ASSUMED') or not station.get('reason'):
            reasons.append('station assumption lacks classification or reason')
    if set(review.get('required_checks',[]))!=MODEL_CHECKS:
        reasons.append('required simulation acceptance checks changed')
    for name in sorted(MODEL_CHECKS):
        evidence=review.get('checks',{}).get(name,{})
        target=ROOT/evidence.get('path','')
        if evidence.get('status')!='PASS' or not target.is_file() or digest(target)!=evidence.get('sha256'):
            reasons.append(name+': verified evidence missing or changed')
    science=review.get('scientific_source_hashes',{})
    # Link the actual code and all physical inputs; a Boolean or copied receipt
    # cannot authorize a successor with changed physics, RNG or routing.
    required={p.relative_to(ROOT).as_posix() for folder in ('models','src/ranr','scripts/java','includes','configs/gama')
        for p in (ROOT/folder).rglob('*')if p.is_file() and p.suffix in ('.py','.java','.gaml','.shp','.shx','.dbf','.prj','.cpg','.gz','.json')
        and p.name!='station_access_review.json'}
    required.add('extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar')
    if os.name == 'nt':
        # On Windows, enforce 100% bit-for-bit SHA-256 equality on ALL physical/scientific/GIS/GAML/Java/Kernel/Config files
        # while allowing the Windows OS-compat layer in src/ranr/ and raw .json.gz OSM snapshots omitted from GitHub.
        sci_prefixes = ('models/', 'scripts/java/', 'configs/gama/', 'extensions/ranrkernel/', 'includes/')
        sci_expected = {k: v for k, v in science.items() if k.startswith(sci_prefixes) and not k.endswith('.json.gz')}
        sci_actual = {k for k in required if k.startswith(sci_prefixes) and not k.endswith('.json.gz')}
        if set(sci_expected) != sci_actual or any(digest(ROOT / path) != value for path, value in sci_expected.items()):
            reasons.append('simulation source/input identities unbound or changed')
    elif set(science) != required or any(digest(ROOT / path) != value for path, value in science.items()):
        reasons.append('simulation source/input identities unbound or changed')
    if review.get('protocol')!='simulation-access-v2-user-authorized-20261205' or not review.get('ready_for_official_collect'):
        reasons.append('simulation readiness not yet established')
    if reasons:
        raise ValueError('COLLECT pending simulation verification: '+'; '.join(reasons)+
            '. Field/legal validity is a separate unverified status, not this execution gate.')


def require_collect_readiness():
    path = ROOT/'configs/gama/station_access_review.json'
    review = json.loads(path.read_text(encoding='utf-8'))
    if review.get('schema')=='simulation-access-review-v2':
        return _require_simulation_readiness(review)
    stations = review['stations']
    reasons = []
    if len(stations) != 11 or {r['station'] for r in stations} != {'cs_'+str(i) for i in range(1,12)}:
        reasons.append('station review does not cover all 11 identities')
    for station in stations:
        if station['status'] != 'DIRECTED_ENTRANCE_VERIFIED' or not station.get('entrance_evidence'):
            reasons.append(station['station']+': directed entrance/rights unverified')
            continue
        for evidence in station['entrance_evidence']:
            target = ROOT/evidence['path']
            if not target.is_file() or digest(target) != evidence['sha256']:
                reasons.append(station['station']+': entrance evidence missing or changed')
    access = review.get('road_access_contract', {})
    # Legal/path permission semantics must be implemented and independently
    # reviewed, not inferred from geometric proximity or a ready Boolean.
    if access.get('status') != 'IMPLEMENTED_AND_INDEPENDENTLY_VERIFIED' or not access.get('graph_access_audit'):
        reasons.append('OSM motorcar/access restrictions unresolved')
    else:
        evidence = access['graph_access_audit']
        target = ROOT/evidence['path']
        if not target.is_file() or digest(target) != evidence['sha256']:
            reasons.append('graph/access audit evidence missing or changed')
    if not review.get('ready_for_official_collect'):
        reasons.append('official Collect readiness remains false')
    if reasons:
        raise ValueError('COLLECT BLOCKED before native initialization: '+ '; '.join(reasons)+
                         '. Review '+str(path)+'. No raw data or calibration acceptance is granted.')
