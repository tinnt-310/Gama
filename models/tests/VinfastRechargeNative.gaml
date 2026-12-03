model vinfast_native_recharge
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100);
 bool ranr_render <- false;
 string fixture_output <- "";
 init {
  ranr_done <- true; charging_system_mode <- "mobile_robot";
  create building number:1;
  create intersection with:[location::{0,0}];
  create charging_station number:1 {
   name <- "cs_1"; ranr_sid <- 0; closest_intersection <- intersection[0]; location <- intersection[0].location;
   do ranr_initialize_robots;
   robot_config["initial_soc"] <- 0.1;
   robot_state <- world.ranr_robot_engine(["action"::"initialize","config"::robot_config]);
  }
  create private_ev number:1 {
   mobility_id <- 10000; location <- intersection[0].location; current_station <- charging_station[0];
   session_state <- "en_route"; request_id <- "native_recharge"; needs_charging <- true;
   battery_level <- 50.0; requested_energy <- 1.0; ranr_max_kw <- 24.0; station_arrival_due <- 0.0;
   soc_session_target <- 50.0+100.0/18.64;
  }
  ranr_physical_event_at <- 0.0;
  ask charging_station[0] { do enqueue_arrival(private_ev[0]); }
  loop seconds over:[1.0,500.0,6500.0,7200.0] {
   ranr_physical_event_at <- seconds/60.0;
   ask charging_station[0] { do ranr_advance_service(seconds/60.0); do process_queue; }
  }
  assert charging_station[0].served_customer=1;
  assert private_ev[0].service_start>6000.0/60.0;
  assert abs(private_ev[0].delivered_energy-1.0)<1e-8;
  assert float(charging_station[0].robot_state["grid_kwh"])>0.0;
  save charging_station[0].robot_state to:fixture_output format:"json";
  write "VINFAST_NATIVE_RECHARGE_PASS"; do pause;
 }
}
experiment "vinfast_native_recharge" type:gui { parameter "fixture_output" var:fixture_output; parameter "charging_system_mode" var:charging_system_mode; }
