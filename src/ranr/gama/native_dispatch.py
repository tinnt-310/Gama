"""Bounded native episode dispatch, immutable receipts, and crash-safe sealed reuse.

This layer owns no optimizer and never calls ask/tell. A receipt only records a
completed headless.run result; strict F04 and live-JVM protection remain there.
"""
from dataclasses import asdict
from pathlib import Path
import hashlib
import json
import os
import tempfile
from . import headless
from .concurrency import ordered_map, output_lock
from ..paths import digest


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def immutable_json(path, value):
    """Publish complete durable bytes atomically, never overwrite a sealed receipt."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical(value) + b'\n'
    descriptor, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != raw:
                raise ValueError('Immutable receipt conflict: ' + str(path))
        if hasattr(os, 'O_DIRECTORY'):
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        os.unlink(temporary)
    return dict(path=str(path.resolve()), sha256=digest(path))


class NativeDispatcher:
    def __init__(self, *, source=None, native_runner=None, standing_authority=None,
                 before_launch=lambda: None):
        self.source = source if source is not None else headless.provenance()
        self.runner = native_runner or headless.run
        self.engineering = native_runner is not None
        self.authority = standing_authority
        self.before_launch = before_launch

    def identity(self, config, parameters):
        configuration = asdict(config)
        if config.calibration:
            configuration['calibration'] = str(Path(config.calibration).resolve())
        return dict(source=self.source, config=configuration,
            parameters=headless.parameter_record(config.method, list(parameters)),
            calibration_sha256=digest(Path(config.calibration)) if config.calibration else None,
            calibration_import_sha256=digest(Path(config.calibration_import_certificate)) if config.calibration_import_certificate else None,
            station_events_sha256=digest(Path(config.station_events)) if config.station_events else None)

    def evaluate(self, config, parameters, folder, *, wall_limit=None):
        from .monitoring import check_training_cancelled
        check_training_cancelled()
        folder = Path(folder).resolve()
        identity = self.identity(config, parameters)
        receipt_path = folder.parent / '.evaluation_receipts' / (folder.name + '.json')
        # Different from headless's output lock, which stays exclusively owned
        # inside run. It serializes receipt read/verify/publish, even across owners.
        with output_lock(folder.parent / ('.' + folder.name + '.dispatch')):
            if self.authority is not None:
                from .standing_authority import verify_authority
                verify_authority(self.authority)
            if not self.engineering and headless.provenance() != self.source:
                raise ValueError('Native dispatch source changed')
            if receipt_path.exists():
                receipt = json.loads(receipt_path.read_text())
                if (receipt.get('identity') != identity
                        or receipt.get('engineering_fixture') != self.engineering):
                    raise ValueError('Evaluation receipt identity changed')
                if digest(folder / 'manifest.json') != receipt['manifest_sha256']:
                    raise ValueError('Sealed evaluation manifest changed; registration changed or tampered')
                result = headless.checked_result(folder, identity, validate_raw=True)
                if hashlib.sha256(canonical(result)).hexdigest() != receipt['result_sha256']:
                    raise ValueError('Sealed evaluation result changed')
                return result
            # A death after run seals its manifest but before receipt publication
            # resumes through the existing strict native reuse path, without JVM.
            result = self.runner(config, list(parameters), folder,
                resume=folder.exists(), wall_limit=wall_limit)
            manifest = json.loads((folder / 'manifest.json').read_text())
            if (manifest.get('status') != 'complete'
                    or any(manifest.get(k) != v for k, v in identity.items())):
                raise ValueError('Native runner did not seal matching evaluation')
            if any(digest(folder / name) != sha for name, sha in manifest['artifact_hashes'].items()):
                raise ValueError('Native runner artifact changed before receipt')
            if result != json.loads((folder / 'metrics.json').read_text()):
                raise ValueError('Native runner returned unsealed metrics')
            immutable_json(receipt_path, dict(schema=1, kind='native_evaluation_receipt',
                engineering_fixture=self.engineering, identity=identity,
                manifest_sha256=digest(folder / 'manifest.json'),
                result_sha256=hashlib.sha256(canonical(result)).hexdigest()))
            return result

    def map(self, jobs, workers=1):
        """Jobs are (RunConfig, theta, output[, remaining_wall_seconds])."""
        work = list(jobs)
        targets = [str(Path(job[2]).resolve()) for job in work]
        if len(targets) != len(set(targets)):
            raise ValueError('Duplicate native output target in dispatch batch')
        def execute(job):
            config, parameters, folder, *limit = job
            result = self.evaluate(config, parameters, folder,
                wall_limit=limit[0]() if limit and callable(limit[0]) else (limit[0] if limit else None))
            return {**result, 'case': config.case, 'seed': config.seed}
        return ordered_map(execute, work, workers, self.before_launch,
            standing_authority=self.authority)
