model physical_clock_activity
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100);
 float step <- 60.0;
 bool keyed_driving <- true;
 bool ranr_coupled_physics <- true;
 float ele_car_speed <- 36.0;
 string fixture_output <- "";
 init {
  ranr_done <- true;
  create building number:1;
  buildings_type_2 <- list(building);
  create intersection with:[location::{0,0}];
  create intersection with:[location::{30,0}];
  create road with:[shape::polyline([{0,0},{30,0}]),num_lanes::1,maxspeed::100.0];
  road_network <- as_driving_graph(list(road),intersection);
  ranr_nodes_by_id[0] <- intersection[0]; ranr_nodes_by_id[1] <- intersection[1];
  create private_ev number:1 {
   location <- intersection[0].location;
   mobility_id <- 10000;
   battery_level <- 100.0; soc_request_threshold <- 1.0;
   speed <- 10.0; allowed_lanes <- [0];
   activity_schedule <- [["at"::0.0,"kind"::"work","node"::1,"duration"::30.0,"sequence"::0,"shift_end"::-1.0]];
   activity_cursor <- 0; activity_prepared <- true; activity_in_progress <- true;
   current_activity <- "work";
   do compute_path graph:road_network source:intersection[0] target:intersection[1];
  }
  ranr_activity_outcomes["10000:0"] <- ranr_record(["vehicle_id"::10000,"sequence"::0,"at"::0.0,"status"::"pending","actual_start"::0.0,"actual_completion"::-1.0]);
 }
 reflex settle { do ranr_advance_physics(time); }
 reflex observe when:time>=120.0 {
  map row <- ["step_seconds"::step,"world_seconds"::time,"metres"::private_ev[0].ranr_lifetime_metres,
   "maximum_nominal_m_s"::10.0,"minimum_physical_trip_seconds"::3.0,
   "activity_outcome"::ranr_activity_outcomes["10000:0"],
   "hold_until_min"::private_ev[0].activity_hold_until,
   "events"::ranr_activity_buffer,"substeps"::ranr_physical_substeps,"drive_calls"::ranr_physical_drive_calls];
  assert private_ev[0].ranr_lifetime_metres>=30.0-1e-7;
  assert float(ranr_activity_outcomes["10000:0"]["actual_completion"])*60.0>=3.0;
  assert private_ev[0].activity_hold_until>=30.05;
  save row to:fixture_output format:"json";
  write "RANR_PHYSICAL_CLOCK_ACTIVITY_PASS";
 }
}
experiment "physical_clock_activity" type:gui { parameter "step" var:step; parameter "fixture_output" var:fixture_output; }
