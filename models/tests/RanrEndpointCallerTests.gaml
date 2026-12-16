model endpoint_caller_tests
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100); float step <- 60.0;
 bool ranr_coupled_physics <- true; bool keyed_driving <- true;
 string fixture_output <- ""; list<map<string,unknown>> observations <- [];
 init {
  ranr_done <- true; ele_car_speed <- 30.0;
  create building number:1;
  create intersection with:[location::{0,0}];
  create intersection with:[location::{8.67808517,0}];
  create road with:[shape::polyline([{0,0},{8.67808517,0}]),num_lanes::1];
  road_network <- as_driving_graph(list(road),intersection);
  create charging_station {
   location <- intersection[1].location; closest_intersection <- intersection[1];
   ranr_sid <- 0; port_60 <- 1; do ranr_index_ports;
  }
  ranr_stations <- list(charging_station);
  intersection source_node <- intersection[0]; intersection target_node <- intersection[1];
  create endpoint_ev {
   mobility_id <- 10000;location <- source_node.location;
   current_station <- charging_station[0];session_state <- "en_route";
   request_id <- "endpoint_actual_caller";ranr_demand_key <- 1;
   needs_charging <- true;battery_level <- 50.0;
   requested_energy <- 0.02;delivered_energy <- 0.0;ranr_max_kw <- 60.0;
   do compute_path graph:road_network source:source_node target:target_node;
   speed <- 0.0;ranr_motion_armed <- true;
  }
 }
 reflex drive_and_observe {
  do ranr_advance_physics(time);
  endpoint_ev ev <- endpoint_ev[0];
  if time>=60.0 {
   assert ev.arrival_time>=0.0 and abs(ev.arrival_time*60.0-13.0)<1e-7;
   assert ev.station_arrival_due>=0.0 and abs(ev.station_arrival_due*60.0-13.0)<1e-7;
   assert ev.session_state="completed";
   assert abs(ev.service_start*60.0-13.0)<1e-7;
   assert abs(ev.delivered_energy-0.02)<1e-8;
   assert abs(charging_station[0].power_consumed*charge_efficiency-0.02)<1e-8;
   assert abs(ev.ranr_lane_clock_observed_seconds-13.0)<1e-7;
   save ["arrival_min"::ev.arrival_time,"start_min"::ev.service_start,"finish_min"::ev.service_finish,
    "due_min"::ev.station_arrival_due,"metres"::ev.ranr_lifetime_metres,"delivered_kwh"::ev.delivered_energy,
    "grid_kwh"::charging_station[0].power_consumed,"final_soc"::ev.battery_level,
    "lane_clock_seconds"::ev.ranr_lane_clock_observed_seconds] to:fixture_output format:"json";
   write "ENDPOINT_ACTUAL_CALLER_PASS";do pause;
  }
 }
}
species endpoint_ev parent:private_ev { reflex move {} reflex personal_activity {} }
experiment "endpoint_actual_caller" type:gui { parameter "fixture_output" var:fixture_output; }
