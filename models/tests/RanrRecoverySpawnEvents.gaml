model recovery_spawn_events
import "../ranr/Runtime.gaml"
global {
    geometry shape <- rectangle(200,100);
    float step <- 60.0;
    bool keyed_driving <- true;
    bool ranr_coupled_physics <- true;
    string fixture_output <- "";
    init {
        ranr_done <- true; ranr_enabled <- false; ranr_next_vehicle_log <- 1e9;
        cars <- 0; privates <- 10; taxis <- 0; rush_extra_percent <- 30.0;
        ranr_environment["initial_soc_low"] <- 99.0; ranr_environment["initial_soc_high"] <- 100.0;
        create building number:1; buildings_type_2 <- list(building);
        create intersection with:[location::{0,0}]; create intersection with:[location::{100,0}];
        create road with:[shape::polyline([{0,0},{100,0}]),num_lanes::1,maxspeed::100.0];
        create road with:[shape::polyline([{100,0},{0,0}]),num_lanes::1,maxspeed::100.0];
        road_network <- as_driving_graph(list(road),intersection); access_intersections <- list(intersection);
        building[0].closest_intersection <- intersection[1];
        ranr_gateways <- [intersection[0]]; ranr_central_buildings <- [building[0]];
        create charging_station number:1 {
            location <- intersection[0].location; closest_intersection <- intersection[0];
            ranr_sid <- 0; port_60 <- 1; do ranr_index_ports;
        }
        ranr_stations <- list(charging_station);
        ranr_mobility_plans[9101] <- []; ranr_mobility_plans[9102] <- []; ranr_mobility_plans[9103] <- [];
        ranr_inbound_plan <- [
            ["id"::9101,"kind"::"private","at"::(4.01/60.0),"depart"::100.0,"gateway"::0,"destination"::0],
            ["id"::9102,"kind"::"private","at"::(59.99/60.0),"depart"::100.0,"gateway"::0,"destination"::0],
            ["id"::9103,"kind"::"private","at"::(60.01/60.0),"depart"::100.0,"gateway"::0,"destination"::0]];
    }
    reflex sample_world { do ranr_fleet_tick(time/60.0); }
    reflex diagnostic_finish when:time>=120.0 {
        assert ranr_inbound_created=3;
        save ["step_seconds"::step,"plans"::ranr_inbound_plan,"events"::ranr_traffic_buffer,
            "scope"::"Diagnostic high-SOC frozen plan, production world-tick spawn action unchanged"]
            to:fixture_output format:"json";
        write "RANR_RECOVERY_SPAWN_EVENTS_OBSERVED"; do pause;
    }
}
experiment "recovery_spawn_events" type:gui {
    parameter "step" var:step; parameter "fixture_output" var:fixture_output;
}
