model ranr_attempt_energy_tests
import "../ranr/Runtime.gaml"

global {
    geometry shape <- rectangle(100,100);
    float step <- 60.0;
    string fixture_mode <- "censored";
    string fixture_output <- "";
    bool fixture_changed <- false;
    bool fixture_done <- false;
    energy_contract_ev probe;
    string fixture_intent <- "";
    init {
        ranr_done <- true; ranr_warmup <- 0.0; ranr_measure <- 60.0;
        assert fixture_output!="";
        file destination <- new_folder(fixture_output); ranr_output <- destination.path;
        save "request_id,issued_min,origin,energy_kwh,max_kw,initial_soc,participating,intent_id,target_soc\n" to:ranr_output+"/demand.csv" format:"text";
        save "request_id,at,reason,required_kwh,target_soc,soc\n" to:ranr_output+"/demand_energy_updates.csv" format:"text";
        create charging_station number:2 with:[location::{0,0},port_60::1,ranr_station_limit_kw::60.0];
        ranr_stations <- list(charging_station);
        create energy_contract_ev with:[location::{0,0},battery_level::(fixture_mode="censored" ? 55.126204231728934 : 30.0),
            soc_request_threshold::60.0,soc_preferred_target::(fixture_mode="censored" ? 100.0 : 80.0)] {
            mobility_id <- 10000; activity_schedule <- []; ranr_max_kw <- 60.0;
        }
        probe <- energy_contract_ev[0];
        do ranr_open_intent(probe,"low_soc"); fixture_intent <- probe.charging_intent_id;
        do ranr_start_attempt(probe);
        do ranr_register_attempt(probe,["origin"::0]);
        ask probe {
            if fixture_mode="censored" {
                commit_time <- 0.0; session_state <- "en_route";
                do reserve_route_energy(1.165588454449973);
                ask world { do record_event(myself,"choice"); }
            } else { current_station <- charging_station[0]; do start_charging; }
        }
    }
    reflex check when:!fixture_done {
        float at <- time/60.0;
        if fixture_mode="censored" { probe.ranr_travel_min <- at; }
        ask charging_station { do ranr_advance_service(at); do process_queue; }
        do ranr_collect_terminal_events;
        if at>=1.0 and !fixture_changed {
            fixture_changed <- true;
            if fixture_mode="censored" {
                // Controlled physical transport: 958.1401036267744 metres at0.18kWh/km.
                float distance <- 958.1401036267744;
                probe.ranr_lifetime_metres <- probe.ranr_lifetime_metres+distance;
                probe.battery_level <- probe.battery_level-100.0*(distance*probe.consumption_kwh_km/1000.0)/probe.battery_capacity_kwh;
            }
            if fixture_mode="partial" { charging_station[0].ranr_station_limit_kw <- 0.0; }
            if fixture_mode="retry" {
                ask probe { do cancel_request("abandoned"); }
                do ranr_collect_terminal_events;
            }
            if fixture_mode="transfer" {
                assert abs(probe.delivered_energy-0.9*at)<1e-7;
                ask charging_station[0] { do cancel_session(probe); }
                ask probe {
                    session_state <- "requested"; current_station <- nil; arrival_time <- -1.0;
                    commit_time <- at; do reserve_route_energy(0.0);
                    assert abs(requested_energy-30.0)<1e-7;
                }
                do record_event(probe,"choice");
                ask probe { current_station <- charging_station[1]; do start_charging; }
            }
        }
        if fixture_mode="retry" and at>=2.0 and probe.charging_attempt_count=1 {
            do ranr_start_attempt(probe);
            do ranr_register_attempt(probe,["origin"::0]);
            ask probe { current_station <- charging_station[0]; do start_charging; }
        }
        float stop_at <- fixture_mode in ["censored","partial"] ? 4.0 : 40.0;
        if at>=stop_at {
            if probe.charging_intent_id!="" { do ranr_finish_intents(at); }
            do ranr_collect_terminal_events;
            map<string,unknown> outcome <- ranr_intent_outcomes[fixture_intent];
            float battery <- probe.battery_level*probe.battery_capacity_kwh/100.0;
            float consumed <- probe.ranr_lifetime_metres*probe.consumption_kwh_km/1000.0;
            float initial <- fixture_mode="censored" ? 55.126204231728934*probe.battery_capacity_kwh/100.0 : 18.0;
            assert abs(battery-(initial-consumed+probe.ranr_lifetime_charged_kwh))<1e-7;
            assert abs(sum(charging_station collect each.power_consumed)*charge_efficiency-probe.ranr_lifetime_charged_kwh)<1e-7;
            if fixture_mode="censored" {
                map<string,unknown> attempt <- ranr_outcomes["ranr_1"];
                assert abs(float(attempt["requested_kwh"])-float(outcome["requested_kwh"])-0.9931232357971536)<1e-7;
                assert float(outcome["delivered_kwh"])=0.0 and outcome["status"]="unresolved";
            } else if fixture_mode="partial" {
                assert abs(float(outcome["delivered_kwh"])-0.9)<1e-7;
                assert outcome["status"]="unresolved";
            } else {
                assert outcome["status"]="completed";
                assert abs(probe.battery_level-80.0)<1e-7;
                assert abs(float(outcome["delivered_kwh"])-30.0)<1e-7;
            }
            if fixture_mode="retry" { assert length(ranr_attempts)=2; }
            save list(ranr_intents.values) to:ranr_output+"/charging_intents.json" format:"json";
            save ranr_attempts to:ranr_output+"/request_attempts.json" format:"json";
            save list(ranr_outcomes.values) to:ranr_output+"/outcomes.json" format:"json";
            save list(ranr_intent_outcomes.values) to:ranr_output+"/intent_outcomes.json" format:"json";
            fixture_done <- true;
            write "RANR_ATTEMPT_ENERGY_PASS "+fixture_mode;
        }
    }
}
// Controlled 60 kWh synthetic battery; production uses heterogeneous VinFast.
species energy_contract_ev parent:elecar {
    float battery_capacity_kwh <- 60.0;
    float consumption_kwh_km <- 0.18;
}
experiment "ranr_attempt_energy" type:gui {
    parameter "Mode" var:fixture_mode;
    parameter "Output" var:fixture_output;
    parameter "Step" var:step;
}
