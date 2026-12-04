"""Pre-freeze MC research prerequisites; never grants canonical/training gates."""
from dataclasses import fields
from pathlib import Path
import json

from .headless import RunConfig, validate_calibration_binding
from .evidence import reference, verify_reference, validate_collection
from ..paths import digest

TRAIN_SEEDS = frozenset({800001, 800002, 800003})
# Calibration intentionally uses randomized offers and collects traces, rather
# than fitted parameters or MC predictions. Everything else remains matched.
COLLECTION_ONLY_FIELDS = frozenset({
    'seed', 'case', 'method', 'samples', 'trace', 'render', 'development',
    'calibrating', 'calibration', 'calibration_import_certificate', 'timeout_seconds',
})


def verify_matched_train_calibration(config):
    """Recheck three sealed train collections and selected physical identity.

    This permits studying a candidate calibration before predictive acceptance;
    it does not certify that candidate's predictive adequacy or global validity.
    Historical uncoupled v5 data cannot cover the coupled candidate merely by
    retaining a source-import certificate.
    """
    if not isinstance(config, RunConfig) or not config.calibration:
        raise ValueError('Matched train calibration required for research accuracy')
    validate_calibration_binding(config)
    calibration = Path(config.calibration).resolve()
    data = json.loads(calibration.read_text())
    if data.get('backend') != 'GAMA' or data.get('split') != 'train':
        raise ValueError('Research accuracy requires native train-only calibration')
    runs = data.get('runs', {})
    if len(runs) != 3 or set(data.get('input_sources', {})) != set(runs):
        raise ValueError('Research calibration requires three linked train collections')
    compatibility = config.calibration_import_certificate or None
    if compatibility is None and data.get('compatibility') is not None:
        compatibility = verify_reference(data['compatibility'])
    matched = tuple(field.name for field in fields(RunConfig)
                    if field.name not in COLLECTION_ONLY_FIELDS)
    seeds = set()
    dependencies = [reference(calibration)]
    if compatibility is not None:
        dependencies.append(reference(compatibility))
    for name, sha in runs.items():
        folder = Path(name).resolve()
        manifest_path = folder / 'manifest.json'
        if digest(manifest_path) != sha:
            raise ValueError('Research calibration collection manifest changed')
        manifest = json.loads(manifest_path.read_text())
        collected = manifest.get('config', {})
        if (manifest.get('source') != data['input_sources'][name]
                or collected.get('case') != 'normal'
                or collected.get('seed') not in TRAIN_SEEDS
                or collected.get('calibrating') is not True):
            raise ValueError('Research calibration train provenance/domain changed')
        bound = dict(collected)
        if 'prediction_physical_clock' not in bound:
            # W03's frozen collector sets P01 in GAML before the Python field
            # existed. Require sealed actual identity; never invent a default.
            actual_path = folder / 'configuration.json'
            if manifest.get('artifact_hashes', {}).get('configuration.json') != digest(actual_path):
                raise ValueError('Research calibration lacks sealed actual P01 identity')
            actual = json.loads(actual_path.read_text())
            if type(actual.get('prediction_physical_clock')) is not bool:
                raise ValueError('Research calibration lacks actual P01 identity')
            bound['prediction_physical_clock'] = actual['prediction_physical_clock']
        if any(bound.get(key) != getattr(config, key) for key in matched):
            raise ValueError('Research calibration physical/temporal configuration mismatch')
        seeds.add(collected['seed'])
        # This reopens sealed native output, F04, charging/physical ledgers and
        # long-collection day coverage; a readiness file cannot satisfy it.
        validate_collection(folder, compatibility=compatibility)
        dependencies.append(reference(manifest_path))
    if seeds != TRAIN_SEEDS:
        raise ValueError('Research calibration train seeds changed or duplicated')
    return dict(kind='matched_train_calibration_research_scope',
                calibration=reference(calibration), collection_seeds=sorted(seeds),
                dependencies=dependencies, calibration_acceptance=False,
                MODEL=False, official_training=False)
