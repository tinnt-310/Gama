"""Route reservations versus observed energy; no tolerance relaxation."""
import copy
import random
import unittest
from ranr.gama.contracts import validate_attempt_energy_accounting


def fixture(initial=33., travelled=1000., forecast=1.2, delivered=0., consumed_before=.5):
    capacity=60.;consumption=.18;target=100.
    consumed=travelled*consumption/1000.
    observed=capacity-initial+consumed
    facts=dict(basis='route_forecast',arrived=False,target_soc=target,
        battery_capacity_kwh=capacity,consumption_kwh_km=consumption,
        initial_battery_kwh=initial,final_battery_kwh=initial-consumed+delivered,
        initial_metres=10000.,final_metres=10000.+travelled,
        initial_charged_kwh=2.,final_charged_kwh=2.+delivered,
        observed_required_kwh=observed,forecast_route_kwh=forecast,route_start_metres=10000.)
    child=dict(requested_kwh=capacity-initial+forecast,delivered_kwh=delivered,
               status='unresolved',energy_accounting=facts)
    intent=dict(requested_kwh=observed+consumed_before,battery_capacity_kwh=capacity,target_soc=target)
    return child,intent


class AttemptEnergy(unittest.TestCase):
    def test_reported_0993_kwh_is_exactly_untravelled_reservation(self):
        child,intent=fixture(initial=33.07572253903736,travelled=958.1401036267744,
            forecast=1.165588454449973,consumed_before=0.)
        self.assertAlmostEqual(child['requested_kwh']-intent['requested_kwh'],.9931232357971536)
        validate_attempt_energy_accounting(child,intent,1e-6)

    def test_native_facts_required_to_explain_excess(self):
        child,intent=fixture();del child['energy_accounting']
        with self.assertRaisesRegex(ValueError,'exceeds complete intent'):
            validate_attempt_energy_accounting(child,intent,1e-6)

    def test_inflated_request_still_rejected(self):
        child,intent=fixture();child['requested_kwh']+=.993
        with self.assertRaisesRegex(ValueError,'reservation differs'):
            validate_attempt_energy_accounting(child,intent,1e-6)

    def test_actual_overdelivery_rejected_even_with_forecast(self):
        child,intent=fixture(delivered=28.)
        with self.assertRaises(ValueError):validate_attempt_energy_accounting(child,intent,1e-6)

    def test_soc_mutation_rejected(self):
        child,intent=fixture();child['energy_accounting']['final_battery_kwh']+=.1
        with self.assertRaisesRegex(ValueError,'conservation'):
            validate_attempt_energy_accounting(child,intent,1e-6)

    def test_arrival_cannot_keep_unrealized_route_reservation(self):
        child,intent=fixture();child['energy_accounting']['arrived']=True
        with self.assertRaisesRegex(ValueError,'retains forecast'):
            validate_attempt_energy_accounting(child,intent,1e-6)

    def test_completed_attempt_cannot_keep_unrealized_route_reservation(self):
        child,intent=fixture();child['status']='completed'
        with self.assertRaisesRegex(ValueError,'retains forecast'):
            validate_attempt_energy_accounting(child,intent,1e-6)

    def test_observed_demand_uses_physical_consumption(self):
        child,intent=fixture(delivered=3.)
        facts=child['energy_accounting'];facts['basis']='observed';facts['arrived']=True
        child['requested_kwh']=facts['observed_required_kwh']
        validate_attempt_energy_accounting(child,intent,1e-6)
        child['requested_kwh']+=.01
        with self.assertRaises(ValueError):validate_attempt_energy_accounting(child,intent,1e-6)

    def test_retry_does_not_duplicate_previously_delivered_energy(self):
        child,intent=fixture(initial=43.,delivered=2.)
        child['energy_accounting']['initial_charged_kwh']=12.
        child['energy_accounting']['final_charged_kwh']=14.
        validate_attempt_energy_accounting(child,intent,1e-6)
        child['delivered_kwh']=14.
        with self.assertRaises(ValueError):validate_attempt_energy_accounting(child,intent,1e-6)

    def test_negative_or_future_route_origin_rejected(self):
        for value in (9999.,12000.):
            child,intent=fixture();child['energy_accounting']['route_start_metres']=value
            with self.assertRaisesRegex(ValueError,'route forecast origin'):
                validate_attempt_energy_accounting(child,intent,1e-6)

    def test_randomized_conservation_and_detected_soc_corruption(self):
        rng=random.Random(20261105)
        for _ in range(1000):
            initial=rng.uniform(20.,45.)
            travelled=rng.uniform(0.,5000.)
            forecast=travelled*.18/1000.+rng.uniform(0.,5.)
            delivered=rng.uniform(0.,10.)
            child,intent=fixture(initial,travelled,forecast,delivered)
            validate_attempt_energy_accounting(child,intent,1e-6)
            damaged=copy.deepcopy(child)
            damaged['energy_accounting']['final_battery_kwh']+=.001
            with self.assertRaises(ValueError):validate_attempt_energy_accounting(damaged,intent,1e-6)


if __name__=='__main__':unittest.main()
