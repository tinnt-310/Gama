model physical_clock_new_activity
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100); float step <- 60.0;
 bool keyed_driving <- true; bool ranr_coupled_physics <- true;
 float ele_car_speed <- 36.0; string fixture_output <- "";
 float first_motion_seconds <- -1.0;
 action ranr_physical_boundary_observed {
  if first_motion_seconds<0.0 and private_ev[0].ranr_lifetime_metres>1e-7 { first_motion_seconds <- ranr_physics_until; }
 }
 init {
  ranr_done <- true; ranr_enabled <- false;
  create building number:1; buildings_type_2 <- list(building);
  create intersection with:[location::{0,0}]; create intersection with:[location::{30,0}];
  create road with:[shape::polyline([{0,0},{30,0}]),num_lanes::1,maxspeed::100.0];
  create road with:[shape::polyline([{30,0},{0,0}]),num_lanes::1,maxspeed::100.0];
  access_intersections <- list(intersection);
  create charging_station number:1 {
   location <- intersection[0].location; closest_intersection <- intersection[0];
   ranr_sid <- 0; port_60 <- 1; do ranr_index_ports;
  }
  road_network <- as_driving_graph(list(road),intersection);
  ranr_nodes_by_id[0] <- intersection[0]; ranr_nodes_by_id[1] <- intersection[1];
  create private_ev number:1 {
   location <- intersection[0].location; mobility_id <- 10000;
   battery_level <- 100.0; soc_request_threshold <- 1.0; speed <- 0.0; allowed_lanes <- [0];
   activity_schedule <- [["at"::0.0,"kind"::"work","node"::1,"duration"::30.0,"sequence"::0,"shift_end"::-1.0]];
   activity_cursor <- 0; activity_prepared <- false; activity_in_progress <- false;
  }
  ranr_activity_outcomes["10000:0"] <- ranr_record(["vehicle_id"::10000,"sequence"::0,"at"::0.0,"status"::"pending","actual_start"::-1.0,"actual_completion"::-1.0]);
 }
 reflex settle { do ranr_advance_physics(time); }
 reflex observe when:time>=180.0 {
  assert abs(first_motion_seconds-1.0)<1e-7;
  assert float(ranr_activity_outcomes["10000:0"]["actual_start"])=0.0;
  assert ranr_activity_outcomes["10000:0"]["status"]="completed";
  save ["step_seconds"::step,"first_motion_seconds"::first_motion_seconds,
   "metres"::private_ev[0].ranr_lifetime_metres,"activity_outcome"::ranr_activity_outcomes["10000:0"],
   "events"::ranr_activity_buffer,"physical_substeps"::ranr_physical_substeps]
   to:fixture_output format:"json";
  write "RANR_PHYSICAL_CLOCK_NEW_ACTIVITY_PASS"; do pause;
 }
}
experiment "physical_clock_new_activity" type:gui { parameter "step" var:step; parameter "fixture_output" var:fixture_output; }
