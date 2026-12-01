model ranr_exact_lifecycle_parent_negative
import "../../../../rational_taper_v3/source/models/ChargingService.gaml"
global {
    geometry shape <- rectangle(100,100);
    float step <- 60.0;
    bool ranr_coupled_physics <- true;
    action record_event(elecar ev,string event_type) { }
    init {
        charge_efficiency <- 1.0; battery_capacity_kwh <- 64.0;
        ranr_taper_soc <- [0.0,100.0]; ranr_taper_factors <- [1.0,1.0];
        ranr_physical_event_at <- 0.0;
        create charging_station with:[location::{0,0},port_60::1,ranr_sid::0];
        charging_station station <- first(charging_station);
        create elecar with:[location::{0,0},battery_level::20.0,requested_energy::1.0,ranr_max_kw::60.0] {
            ranr_demand_key <- 1; do begin_request; current_station <- station; do start_charging;
        }
        elecar actor <- first(elecar);
        ranr_physical_event_at <- 0.25;
        ask station { do ranr_advance_service(0.25); }
        assert actor.ranr_exact_remaining!="" and actor.ranr_exact_soc!="";
        string kept_energy <- actor.ranr_exact_remaining; string kept_soc <- actor.ranr_exact_soc;
        float kept_delivered <- actor.delivered_energy;
        ask actor { do begin_request; }
        assert actor.ranr_exact_remaining=kept_energy and actor.ranr_exact_soc=kept_soc;
        assert actor.delivered_energy=kept_delivered and actor.session_state="charging";
        ranr_physical_event_at <- 1.0;
        ask station { do ranr_advance_service(1.0); }
        assert actor.session_state="completed" and !actor.needs_charging;
        assert abs(actor.battery_level-21.5625)<1e-12 and abs(actor.delivered_energy-1.0)<1e-12;
        ask actor {
            battery_level <- 40.0; requested_energy <- 2.0; ranr_demand_key <- 2;
            do begin_request;
            assert ranr_exact_soc="" and ranr_exact_remaining="" and delivered_energy=0.0;
            current_station <- station; do start_charging;
        }
        ranr_physical_event_at <- 3.0;
        ask station { do ranr_advance_service(3.0); }
        assert actor.session_state="completed" and empty(station.charging_vehicles);
        assert abs(actor.delivered_energy-2.0)<1e-12 and abs(actor.battery_level-43.125)<1e-12;
        assert abs(station.power_consumed-3.0)<1e-12;
        write "RANR_EXACT_LIFECYCLE_PASS";
    }
}
experiment "exact_lifecycle" type:gui { }
