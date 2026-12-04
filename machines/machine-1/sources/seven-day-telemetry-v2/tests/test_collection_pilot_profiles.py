import importlib.util
import pytest
from ranr.gama.infrastructure import FLEET
from ranr.paths import ROOT

spec = importlib.util.spec_from_file_location('pilot_schema', ROOT/'scripts/audit_vinfast_collection_pilot.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


@pytest.mark.parametrize('bad', [
    {'vehicle_model': 'VF 3', 'capacity': 60., 'max_kw': 24.},
    {'vehicle_model': 'VF 8', 'capacity': 60.13, 'max_kw': 250.},
    {'vehicle_model': 'unknown', 'capacity': 18.64, 'max_kw': 24.},
])
def test_wrong_profile_context_is_rejected(bad):
    with pytest.raises(ValueError, match='VinFast profile'):
        audit.validate_context_profile(bad, FLEET['profiles'])


def test_shared_technical_profile_keeps_two_category_names():
    for name in ['VF 5', 'Herio Green']:
        audit.validate_context_profile({'vehicle_model': name, 'capacity': 37.23, 'max_kw': 50.}, FLEET['profiles'])
