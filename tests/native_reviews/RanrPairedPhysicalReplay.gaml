model ranr_paired_physical_replay
import "../../models/ChargingService.gaml"
global {
    list<map<string,unknown>> forecast_audits <- [];
    geometry shape <- rectangle(100,100);
    float step <- 60.0;
    bool ranr_coupled_physics <- true;
    string replay_input <- "";
    string replay_output <- "";
    map<string,unknown> specification <- [];
    list<map<string,unknown>> operations <- [];
    int operation_cursor <- 0;
    bool replay_done <- false;
    map<string,unknown> waits <- [];
    map<string,unknown> statuses <- [];
    map<string,unknown> terminals <- [];
    int replay_identity <- 0;
    map<int,charging_station> replay_stations <- [];
    bool capture_trace <- false;
    list<map<string,unknown>> trace_rows <- [];
    map<string,unknown> starts <- [];
    action trace_snapshot(string phase,float at) {
        if capture_trace {
            loop station over:list<charging_station>(charging_station) {
                trace_rows << ["phase"::phase,"at"::at,"station"::station.ranr_sid,
                    "clock"::station.ranr_service_clock,"powers"::station.ranr_physical_powers(),
                    "active"::(station.charging_vehicles collect ["key"::paired_replay_ev(each).replay_key,
                        "port"::each.ranr_port_id,"requested"::each.requested_energy,"delivered"::each.delivered_energy,
                        "pending"::each.completion_pending,"finish"::each.service_finish]),
                    "queued"::(station.waiting_queue collect paired_replay_ev(each).replay_key)];
            }
        }
    }
    action record_event(elecar ev,string event_type) {
        paired_replay_ev actor <- paired_replay_ev(ev);
        if event_type="service_started" {
            starts[actor.replay_key] <- ["at"::ev.service_start,"port"::ev.ranr_port_id,"rate"::ev.charge_port_rate];
            waits[actor.replay_key] <- ev.waiting_time;
            statuses[actor.replay_key] <- "started";
        }
        if event_type="service_completed" {
            assert abs(ev.delivered_energy-ev.requested_energy)<1e-6;
            statuses[actor.replay_key] <- "completed";
            terminals[actor.replay_key] <- ["at"::ev.service_finish,"energy"::ev.delivered_energy,"soc"::ev.battery_level];
        }
        if event_type="abandoned" {
            if !(actor.replay_key in waits.keys) { waits[actor.replay_key] <- ev.waiting_time; }
            statuses[actor.replay_key] <- "cancelled";
            terminals[actor.replay_key] <- ["at"::ranr_event_minutes,"energy"::ev.delivered_energy,"soc"::ev.battery_level];
        }
    }
    init {
        assert file_exists(replay_input);
        // Positive duration must conserve charge even far below the old time cutoff.
        map<string,unknown> tiny <- ranr_service_schedule_clock([60.0],[["port"::0,"at"::0.0,"energy"::1.0,"max_kw"::60.0,"soc"::20.0]],60.0,1e-12,true);
        assert float(list<float>(tiny["delivered"])[0])>0.0;
        assert float(list<float>(tiny["finishes"])[0])<0.0;
        // A strictly positive residual must retain its port before computed completion.
        map<string,unknown> residual <- ranr_kernel_schedule(["step"::60.0,"efficiency"::1.0,"capacity"::64.0,
            "powers"::[60.0],"jobs"::[["port"::0,"at"::0.0,"energy"::1.0,"max_kw"::60.0,"soc"::20.0]],
            "aggregate"::60.0,"until"::(1.0-1e-12),"taper_soc"::[0.0,100.0],"taper_factors"::[1.0,1.0],"physical_clearance"::true]);
        assert float(list<float>(residual["remaining"])[0])>0.0;
        assert float(list<float>(residual["finishes"])[0])<0.0;
        // A positive local finish below absolute-time resolution must still dispatch.
        map<string,unknown> boundary_probe <- ranr_kernel_schedule(["step"::60.0,"efficiency"::1.0,"capacity"::64.0,
            "powers"::[60.0],"jobs"::[["port"::0,"at"::0.0,"energy"::1e-18,"max_kw"::60.0,"soc"::20.0,"absolute_from"::1.0]],
            "aggregate"::60.0,"until"::0.01,"taper_soc"::[0.0,100.0],"taper_factors"::[1.0,1.0],"physical_clearance"::true]);
        float local_finish <- float(list<float>(boundary_probe["finishes"])[0]);
        float dispatch_at <- float(list<float>(boundary_probe["dispatch_at"])[0]);
        assert local_finish>0.0 and 1.0+local_finish=1.0;
        assert dispatch_at>1.0 and dispatch_at-1.0>=local_finish;
        write "REPRESENTABLE_DISPATCH_ASSERTIONS_PASS";
        // Public totals can be equal while the authoritative kernel remainder is positive.
        ranr_physical_event_at <- 0.0;
        create charging_station with:[location::{0,0},port_60::1,ranr_sid::0] { world.replay_stations[0] <- self; }
        create paired_replay_ev with:[location::{0,0},battery_level::20.0,requested_energy::1.0,replay_key::"residual_probe"] {
            ranr_demand_key <- 0; do begin_request;
            current_station <- world.replay_stations[0]; do start_charging;
            delivered_energy <- requested_energy;
            ranr_service_remaining <- 3.0357660829594124e-18;
        }
        charging_station probe_station <- replay_stations[0];
        ask probe_station {
            do process_queue;
            assert length(charging_vehicles)=1;
            assert charging_vehicles[0].ranr_remaining_demand()>0.0;
            assert float(ranr_active_jobs()[0]["energy"])>0.0;
            do ranr_capture(0.0);
            assert float(list<map<string,unknown>>(ranr_local_snapshot["busy"])[0]["energy"])>0.0;
        }
        ranr_physical_event_at <- 0.001;
        ask probe_station { do ranr_advance_service(0.001); assert empty(charging_vehicles); }
        assert statuses["residual_probe"]="completed";
        ask paired_replay_ev { do die; }
        ask charging_station { do die; }
        write "PERSISTENT_RESIDUAL_STATE_ASSERTIONS_PASS";
        map<string,unknown> batch <- json_file(replay_input).contents;
        loop trial over:list<map<string,unknown>>(batch["trials"]) {
        specification <- trial;
        replay_output <- string(trial["output"]);
        capture_trace <- bool(trial["capture_trace"]);
        replay_stations <- [];
        trace_rows <- []; starts <- []; waits <- []; statuses <- []; terminals <- [];
        forecast_audits <- [];
        operation_cursor <- 0; replay_done <- false; replay_identity <- 0;
        ranr_physical_event_at <- -1.0;
        operations <- specification["operations"];
        charge_efficiency <- float(specification["charge_efficiency"]);
        battery_capacity_kwh <- float(specification["battery_capacity_kwh"]);
        ranr_taper_soc <- list<float>(specification["taper_soc"]);
        ranr_taper_factors <- list<float>(specification["taper_factors"]);
        loop item over:list<map<string,unknown>>(specification["stations"]) {
            map<string,unknown> counts <- item["port_counts"];
            create charging_station with:[location::{0,0},ranr_sid::int(item["index"]),
                port_250::int(counts["250"]),port_180::int(counts["180"]),port_150::int(counts["150"]),
                port_60::int(counts["60"]),port_30::int(counts["30"]),port_11::int(counts["11"]),
                ranr_station_limit_kw::float(item["aggregate_kw"])] {
                world.replay_stations[ranr_sid] <- self;
            }
        }
        float at <- 0.0;
        loop while:!replay_done {
            do replay_boundary(at);
            if !replay_done {
                float next_at <- (floor((at*60.0+1e-8))+1.0)/60.0;
                if operation_cursor<length(operations) { next_at <- min(next_at,float(operations[operation_cursor]["at"])); }
                loop station over:list<charging_station>(charging_station) where (!empty(each.charging_vehicles)) {
                    map<string,unknown> forecast <- ranr_exact_owned_schedule(station.ranr_physical_powers(),station.ranr_active_jobs(),station.ranr_aggregate_limit(),station.ranr_service_clock,next_at);
                    forecast_audits <- forecast_audits+list<map<string,unknown>>(forecast["state_audit"]);
                    loop boundary over:list<float>(forecast["dispatch_at"]) where (each>at) { next_at <- min(next_at,boundary); }
                }
                assert next_at>at and next_at<=10080.0;
                at <- next_at;
            }
        }
        ask charging_station { do die; }
        assert empty(charging_station) and empty(paired_replay_ev);
        }
        ranr_physical_event_at <- -1.0;
    }
    action replay_boundary(float at) {
        ranr_physical_event_at <- at;
        // Settle old power through t, then apply all capacity changes at t before
        // FIFO refill and stable arrival/cancellation operations, as Runtime does.
        do trace_snapshot("before_service",at);
        ask charging_station { do ranr_advance_service(at); }
        if (specification contains_key "probe_at") and at=float(specification["probe_at"]) {
            paired_replay_ev probe <- first(paired_replay_ev);
            assert probe!=nil and probe.delivered_energy>0.0 and probe.delivered_energy<probe.requested_energy;
        }
        do trace_snapshot("after_service",at);
        loop while:operation_cursor<length(operations) and float(operations[operation_cursor]["at"])<=at and operations[operation_cursor]["operation"]="capacity" {
            map<string,unknown> change <- operations[operation_cursor]; operation_cursor <- operation_cursor+1;
            ask replay_stations[int(change["station_index"])] {
                ranr_operational <- bool(change["operational"]);
                ranr_capacity_factor <- float(change["factor"]);
                ranr_failed_ports <- list<int>(change["failed_ports"]);
            }
        }
        ask charging_station { do process_queue; }
        loop while:operation_cursor<length(operations) and float(operations[operation_cursor]["at"])<=at {
            map<string,unknown> item <- operations[operation_cursor]; operation_cursor <- operation_cursor+1;
            string identity <- string(item["identity"]);
            if item["operation"]="arrival" {
                create paired_replay_ev with:[location::{0,0},battery_level::float(item["soc"]),
                    requested_energy::float(item["energy"]),replay_key::identity] {
                    ranr_demand_key <- world.replay_identity; world.replay_identity <- world.replay_identity+1;
                    ranr_max_kw <- float(item["max_kw"]); do begin_request;
                    current_station <- world.replay_stations[int(item["station_index"])]; do start_charging;
                }
            } else {
                assert item["operation"]="cancel";
                paired_replay_ev actor <- first(paired_replay_ev where (each.replay_key=identity));
                if actor!=nil and actor.needs_charging {
                    charging_station released_station <- actor.current_station;
                    ask actor { do cancel_request("abandoned"); }
                    // Cancellation is an exact service boundary: refill existing FIFO
                    // before the next stable operation at this same timestamp.
                    if released_station!=nil { ask released_station { do process_queue; } }
                }
            }
        }
        do trace_snapshot("after_operations",at);
        ask paired_replay_ev where (each.session_state in ["completed","abandoned"]) { do die; }
        if operation_cursor=length(operations) and empty(paired_replay_ev) {
            save ["forecast_audits"::forecast_audits,"integration_audits"::(list<charging_station>(charging_station) collect ["station"::each.ranr_sid,"rows"::each.ranr_integration_audits]),"starts"::starts,"trace"::trace_rows,"waits"::waits,"statuses"::statuses,"terminals"::terminals,"finished_min"::at,
                "input_identity"::specification["input_identity"]] to:replay_output format:"json";
            replay_done <- true;
            write "RANR_PAIRED_PHYSICAL_REPLAY_PASS jobs="+length(waits)+" finished_min="+at;
        }
    }
}
species paired_replay_ev parent:elecar { string replay_key; }
experiment "paired_physical_replay" type:gui {
    parameter "Physical replay input" var:replay_input;
    parameter "Physical replay output" var:replay_output;
}
