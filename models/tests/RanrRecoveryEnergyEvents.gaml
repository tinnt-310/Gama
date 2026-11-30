model recovery_energy_events
import "../ranr/Runtime.gaml"

global {
    geometry shape <- rectangle(1200,100);
    float step <- 60.0;
    bool keyed_driving <- true;
    bool ranr_coupled_physics <- true;
    float ele_car_speed <- 36.0;
    string fixture_output <- "";
    string fixture_trace <- "";
    float fixture_start_seconds <- 0.0;
    float fixture_end_seconds <- 120.0;
    float fixture_route_metres <- 120.0;
    float fixture_initial_soc <- 50.01;
    float fixture_threshold <- 50.0;
    int fixture_vehicle_id <- 9001;
    string fixture_vehicle_kind <- "private";
    float fixture_preferred_soc <- 80.0;
    bool fixture_gateway_exit <- true;
    bool fixture_initial_at_gateway <- false;
    elecar fixture_actor;
    float first_observed_cross_seconds <- -1.0;
    float first_observed_arrival_seconds <- -1.0;
    float final_observed_soc <- -1.0;
    float final_observed_metres <- 0.0;
    bool fixture_written <- false;
    string physical_trace_buffer <- "physical_seconds,vehicle_id,x,y,speed,soc,metres,intent_id,last_checked_soc,activity_in_progress,road_clear_pending\n";
    action ranr_physical_boundary_observed {
        loop ev over:ev_population {
            if ev.mobility_id!=fixture_vehicle_id { continue; }
            if first_observed_cross_seconds<0.0 and ev.battery_level<=ev.soc_request_threshold {
                first_observed_cross_seconds <- ranr_physics_until;
            }
            if first_observed_arrival_seconds<0.0 and ev.activity_cursor>0 {
                first_observed_arrival_seconds <- ranr_physics_until;
            }
            final_observed_soc <- ev.battery_level;
            final_observed_metres <- ev.ranr_lifetime_metres;
            if ranr_physics_until>=max(0.0,fixture_start_seconds-2.0) {
                physical_trace_buffer <- physical_trace_buffer+ranr_physics_until+","+ev.mobility_id+","+ev.location.x+","+ev.location.y+","+ev.speed+","+ev.battery_level+","+ev.ranr_lifetime_metres+","+ev.charging_intent_id+","+ev.charging_last_checked_soc+","+ev.activity_in_progress+","+ev.ranr_road_clear_pending+"\n";
            }
        }
    }
    init {
        // This diagnostic uses the real movement, energy, activity and fleet
        // actions, with no GIS initialization, policy evaluations or new RNG.
        ranr_done <- true; ranr_enabled <- false;
        ranr_warmup <- 10.0; ranr_measure <- 180.0; ranr_deadline <- 360.0;
        ranr_next_vehicle_log <- 1e9;
        create building number:1; buildings_type_2 <- list(building);
        create intersection with:[location::{0,0}];
        create intersection with:[location::{fixture_route_metres,0}];
        create road with:[shape::polyline([{0,0},{fixture_route_metres,0}]),num_lanes::1,maxspeed::100.0];
        create road with:[shape::polyline([{fixture_route_metres,0},{0,0}]),num_lanes::1,maxspeed::100.0];
        access_intersections <- list(intersection);
        road_network <- as_driving_graph(list(road),intersection);
        ranr_nodes_by_id[0] <- intersection[0]; ranr_nodes_by_id[1] <- intersection[1];
        ranr_gateways <- [intersection[1]];
        create charging_station number:1 {
            location <- intersection[1].location; closest_intersection <- intersection[1];
            ranr_sid <- 0; port_60 <- 1; do ranr_index_ports;
        }
        ranr_stations <- list(charging_station);
        if fixture_vehicle_kind="taxi" { create taxi_ev number:1 { fixture_actor <- self; } }
        else { create private_ev number:1 { fixture_actor <- self; } }
        ask fixture_actor {
            location <- intersection[fixture_initial_at_gateway ? 1 : 0].location; mobility_id <- fixture_vehicle_id;
            battery_level <- fixture_initial_soc; soc_request_threshold <- fixture_threshold;
            soc_preferred_target <- fixture_preferred_soc; soc_session_target <- fixture_preferred_soc;
            speed <- 10.0; allowed_lanes <- [0];
            ranr_inbound <- fixture_gateway_exit; ranr_vehicle_kind <- fixture_vehicle_kind;
            ranr_exit_id <- 0; ranr_depart_at <- fixture_start_seconds/60.0;
            activity_schedule <- [["at"::(fixture_start_seconds/60.0),"kind"::(fixture_gateway_exit ? "exit" : (fixture_vehicle_kind="taxi" ? "passenger" : "work")),
                "node"::1,"duration"::30.0,"sequence"::0,"shift_end"::(fixture_start_seconds/60.0+60.0)]];
            activity_cursor <- 0; activity_prepared <- false; activity_in_progress <- false;
        }
        ranr_activity_outcomes[string(fixture_vehicle_id)+":0"] <- ranr_record([
            "vehicle_id"::fixture_vehicle_id,"sequence"::0,"at"::(fixture_start_seconds/60.0),
            "status"::"pending","actual_start"::-1.0,"actual_completion"::-1.0]);
    }
    reflex diagnostic_tick {
        // Same relevant order as production ranr_tick: settle, then fleet tick.
        do ranr_advance_physics(time);
        do ranr_fleet_tick(time/60.0);
    }
    reflex diagnostic_finish when:time>=fixture_end_seconds and !fixture_written {
        fixture_written <- true;
        float observed_energy <- fixture_initial_soc*fixture_actor.battery_capacity_kwh/100.0
            - final_observed_metres*fixture_actor.consumption_kwh_km/1000.0;
        if final_observed_soc>=0.0 {
            assert abs(final_observed_soc*fixture_actor.battery_capacity_kwh/100.0-observed_energy)<=ranr_energy_tolerance;
        } else {
            assert fixture_initial_at_gateway and empty(ev_population);
        }
        save physical_trace_buffer to:fixture_trace format:"text";
        save ["step_seconds"::step,"vehicle_id"::fixture_vehicle_id,
            "initial_soc"::fixture_initial_soc,"threshold"::fixture_threshold,
            "vehicle_kind"::fixture_vehicle_kind,"initial_at_gateway"::fixture_initial_at_gateway,
            "start_seconds"::fixture_start_seconds,"gateway_exit"::fixture_gateway_exit,
            "first_observed_cross_seconds"::first_observed_cross_seconds,
            "first_observed_arrival_seconds"::first_observed_arrival_seconds,
            "final_observed_soc"::final_observed_soc,"metres"::final_observed_metres,
            "living_vehicles"::length(ev_population),"intents"::list(ranr_intents.values),
            "needs"::ranr_need_records,"attempts"::ranr_attempts,
            "traffic_events"::ranr_traffic_buffer,"activity_events"::ranr_activity_buffer,
            "intent_events"::ranr_intent_buffer,"physical_substeps"::ranr_physical_substeps,
            "scope"::"Diagnostic native actions, no policy/full-fleet/scientific acceptance"]
            to:fixture_output format:"json";
        write "RANR_RECOVERY_ENERGY_EVENTS_OBSERVED";
        do pause;
    }
}
experiment "recovery_energy_events" type:gui {
    parameter "step" var:step;
    parameter "fixture_output" var:fixture_output;
    parameter "fixture_trace" var:fixture_trace;
    parameter "fixture_start_seconds" var:fixture_start_seconds;
    parameter "fixture_end_seconds" var:fixture_end_seconds;
    parameter "fixture_route_metres" var:fixture_route_metres;
    parameter "fixture_initial_soc" var:fixture_initial_soc;
    parameter "fixture_threshold" var:fixture_threshold;
    parameter "fixture_vehicle_id" var:fixture_vehicle_id;
    parameter "fixture_vehicle_kind" var:fixture_vehicle_kind;
    parameter "fixture_preferred_soc" var:fixture_preferred_soc;
    parameter "fixture_gateway_exit" var:fixture_gateway_exit;
    parameter "fixture_initial_at_gateway" var:fixture_initial_at_gateway;
}
