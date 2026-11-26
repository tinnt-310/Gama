"""Within-step physical acceptance, separate from retired cross-step equivalence.

Research decision 2026-11-25: choosing a model's world/control timestep does not
require that its policy/input opportunities reproduce a different timestep.
Historical cross-step reports remain immutable and are never promoted to PASS.
This module consumes the existing native suite and energy evidence, not a new
scientific gate. Monte Carlo and predictive/calibration acceptance stay separate.
"""
import math
from pathlib import Path

from ranr.paths import digest
from .evidence import verify_reference
from .contracts import validate_charging_ledger

CROSS_TIMESTEP_EQUIVALENCE = 'OUT_OF_SCOPE_BY_RESEARCH_DECISION'
ENERGY_MODES = frozenset(('censored', 'normal', 'partial', 'retry', 'transfer'))


def temporal_profile(config):
    """Identity shared by GUI, native XML, calibration, and frozen training."""
    return dict(step_seconds=config.step_seconds, coupled_physics=config.coupled_physics,
                physical_substep_seconds=config.physical_substep_seconds,
                prediction_physical_clock=config.prediction_physical_clock,
                decision_clock='world_tick', p2p_clock='world_tick_epoch',
                event_clock='physical_boundary' if config.coupled_physics else 'world_tick')


def verify_canonical_temporal_profile(config):
    """Changed official clocks require the existing source-bound design freeze.

    A development configuration remains constructible for physical/calibration
    validation before that freeze. A native binding receipt alone is not a
    scientific freeze and cannot authorize official coupled/P01 execution.
    """
    from .headless import OUTPUT
    from .evidence import read_evidence
    path = OUTPUT / 'design_freeze.json'
    if not path.is_file():
        raise ValueError('Changed official temporal profile requires verified canonical design freeze')
    freeze = read_evidence(path)
    if (freeze.get('temporal_profile') != temporal_profile(config)
            or not all(freeze.get(k) is True for k in ('calibration_passed', 'information_passed',
                'exposure_passed', 'objective_sensitivity_passed', 'design_validation_passed'))):
        raise ValueError('Canonical design freeze does not accept this temporal profile')
    if not config.calibration or freeze.get('calibration_sha256') != digest(Path(config.calibration)):
        raise ValueError('Canonical temporal calibration identity changed')
    binding_ref = freeze.get('temporal_binding')
    if not binding_ref or binding_ref not in freeze.get('dependencies', []):
        raise ValueError('Canonical temporal freeze lacks linked native configuration binding')
    compatibility_ref = freeze.get('temporal_binding_compatibility')
    if compatibility_ref is not None:
        if compatibility_ref not in freeze.get('dependencies', []):
            raise ValueError('Canonical temporal compatibility is not hash linked')
        from .scoped_evidence import verify_compatibility
        compatible = verify_compatibility(verify_reference(compatibility_ref), config=config)
        if compatible['binding'] != binding_ref:
            raise ValueError('Canonical temporal compatibility covers a different native binding')
    else:
        binding = read_evidence(verify_reference(binding_ref))
        verify_temporal_binding(binding, temporal_profile(config))
    return freeze


def verify_temporal_binding(binding, profile):
    """Re-read actual native configurations; a declared flag is insufficient."""
    from .headless import METHODS
    from .monitoring import classify_console
    from .execution import verify_recorded_python
    if binding.get('kind') != 'native_temporal_configuration_binding' or binding.get('temporal_profile') != profile:
        raise ValueError('Wrong native temporal binding profile')
    rows = binding.get('rows', [])
    if len(rows) != len(METHODS) or {r['method'] for r in rows} != set(METHODS):
        raise ValueError('Native temporal binding must cover all four methods')
    for row in rows:
        actual = _load(row['configuration'])
        fixture = _load(row['native_fixture'])
        if (actual.get('method') != row['method']
                or any(type(actual.get(k)) is not bool or actual[k] != v for k, v in profile.items() if isinstance(v, bool))
                or any(actual.get(k) != v for k, v in profile.items() if not isinstance(v, bool))
                or fixture.get('source') != binding.get('source')
                or fixture.get('model') != 'models/tests/RanrTemporalBindingTests.gaml'
                or fixture.get('model_sha256') != binding.get('source', {}).get('gaml', {}).get('models/tests/RanrTemporalBindingTests.gaml')
                or fixture.get('marker') != 'RANR_TEMPORAL_BINDING_PASS'
                or 'RANR_TEMPORAL_BINDING_PASS' not in fixture.get('console', '')
                or classify_console(fixture.get('console', ''))[0]):
            raise ValueError('Native temporal configuration/source/marker mismatch')
        verify_recorded_python(fixture.get('python_execution', {}), binding['source'])
    return binding


def physical_fixture_requirements():
    """Existing within-step fixtures; no output is compared with another step."""
    requirements = {
        ('RanrDrivingTimeTests.gaml', 'RANR_DRIVING_TIME_CONSERVATION_PASS'),
        ('RanrFollowingTimeTests.gaml', 'RANR_FOLLOWING_TIME_CONSERVATION_PASS'),
        ('RanrRoadEntryTests.gaml', 'RANR_ROAD_ENTRY_TIME_PASS'),
        ('RanrActivityChronologyTests.gaml', 'RANR_ACTIVITY_CHRONOLOGY_PASS'),
    }
    for case in ('Following', 'Activity', 'Service', 'Intersection', 'Stranding', 'Stationary', 'Multilane'):
        requirements.add((f'RanrPhysicalClock{case}Tests.gaml', f'RANR_PHYSICAL_CLOCK_{case.upper()}_PASS'))
    for case in ('Elapsed', 'Reset'):
        requirements.add((f'RanrMobilClock{case}Tests.gaml', f'RANR_MOBIL_CLOCK_{case.upper()}_PASS'))
    requirements.update({
        ('RanrMobilShortIntervalTests.gaml', 'RANR_MOBIL_SHORT_INTERVAL_PASS'),
        ('RanrLaneContactTests.gaml', 'RANR_LANE_CONTACT_AUDIT_PASS'),
        ('RanrRejectedLaneChoiceTests.gaml', 'RANR_REJECTED_LANE_CHOICE_PASS'),
        ('RanrPhysicalClockNewActivityTests.gaml', 'RANR_PHYSICAL_CLOCK_NEW_ACTIVITY_PASS'),
    })
    return requirements


def _load(reference):
    import json
    return json.loads(verify_reference(reference).read_text())


def verify_fixed_step_physics(config, native=None, energy=None, *, compatibility=None):
    """Check the selected timestep in already verified current-source evidence.

    Callers must first use verify_native/read_evidence. A registered step or a
    PASS boolean alone cannot replace actual native fixture/energy-ledger proof.
    Extra historical steps are accepted but never required or compared.
    """
    if compatibility is not None:
        from .scoped_evidence import verify_compatibility
        return verify_compatibility(compatibility, config=config)['finite_physics']
    step = config.step_seconds
    if not math.isfinite(step) or step <= 0 or energy.get('passed') is not True:
        raise ValueError('Invalid canonical timestep/native energy evidence')
    if step not in energy.get('registered_timesteps', []):
        raise ValueError('Native energy evidence does not cover the selected timestep')
    fixtures = []
    for ref in native.get('dependencies', []):
        row = _load(ref)
        parameter = (row.get('parameters') or {}).get('step', [None, None])
        if parameter[1] == step:
            fixtures.append((ref, row))
    coverage = {(row.get('model', '').rsplit('/', 1)[-1], row.get('marker')) for _, row in fixtures}
    missing = physical_fixture_requirements() - coverage
    if missing:
        raise ValueError('Selected-step native physical fixtures missing: ' + repr(sorted(missing)))
    splits = {(row.get('parameters') or {}).get('split_road', [None, None])[1]
              for _, row in fixtures if row.get('model', '').endswith('/RanrDrivingTimeTests.gaml')}
    if not ({False, True} <= splits or {'false', 'true'} <= splits):
        raise ValueError('Selected-step road traversal needs split and unsplit native fixtures')
    energy_refs = {(ref['path'], ref['sha256']) for ref in energy.get('dependencies', [])}
    modes = set()
    for ref, row in fixtures:
        if not row.get('model', '').endswith('/RanrAttemptEnergyTests.gaml'):
            continue
        if row.get('marker') != 'RANR_ATTEMPT_ENERGY_PASS' or (ref['path'], ref['sha256']) not in energy_refs:
            raise ValueError('Selected-step energy fixture absent from native energy evidence')
        if 'RANR_ATTEMPT_ENERGY_PASS' not in row.get('console', ''):
            raise ValueError('Selected-step native energy fixture did not emit PASS')
        ledgers = row.get('raw_energy_ledgers', [])
        names = [ref['path'].rsplit('/', 1)[-1] for ref in ledgers]
        if names != ['charging_intents.json', 'request_attempts.json', 'outcomes.json', 'intent_outcomes.json']:
            raise ValueError('Selected-step energy fixture lacks its four raw ledgers')
        validate_charging_ledger(*[_load(ref) for ref in ledgers])
        modes.add((row.get('parameters') or {}).get('fixture_mode', [None, None])[1])
    if not ENERGY_MODES <= modes:
        raise ValueError('Selected-step native energy modes missing: ' + repr(sorted(ENERGY_MODES - modes)))
    return dict(step_seconds=step, cross_timestep_equivalence=CROSS_TIMESTEP_EQUIVALENCE,
                scope='Existing native within-step physical fixtures and independent raw energy ledger checks',
                checked_energy_modes=sorted(modes), checked_physical_fixture_types=len(coverage))
