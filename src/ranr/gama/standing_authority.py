"""Explicit, hash-bound user authority; scientific acceptance remains separate."""
from pathlib import Path
import json
from ..paths import digest

MISSION = 'gama-ranr-exploratory-20261121'


def bind_authority(path):
    path = Path(path).resolve()
    reference = dict(path=str(path), sha256=digest(path))
    verify_authority(reference)
    return reference


def verify_authority(reference):
    path = Path(reference['path'])
    if digest(path) != reference['sha256']:
        raise ValueError('Standing authority changed; reconcile registration')
    record = json.loads(path.read_text())
    if (record.get('mission') != MISSION or record.get('approved') is not True
            or record.get('scientific_acceptance_required') is not True
            or record.get('revoked') is True):
        raise ValueError('Active user standing authority required')
    decision = record['user_decision']
    if digest(Path(decision['path'])) != decision['sha256']:
        raise ValueError('Standing user decision changed')
    return record
