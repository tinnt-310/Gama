model vinfast_idle_parity
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100);
 bool ranr_render <- false;
 float ranr_warmup <- 0.0;
 float ranr_measure <- 1000.0;
 string fixture_output <- "";
 init {
  ranr_done <- true; charging_system_mode <- "mobile_robot";
  list<map<string,unknown>> checks <- [];
  loop initial over:[1.0,0.1] {
   create charging_station number:1 {
    name <- "cs_1"; ranr_sid <- 0; do ranr_initialize_robots;
    robot_config["initial_soc"] <- initial;
    robot_state <- world.ranr_robot_engine(["action"::"initialize","config"::robot_config]);
   }
   charging_station station <- last(charging_station);
   map<string,unknown> reference <- ranr_robot_engine(["action"::"initialize","config"::station.robot_config]);
   loop seconds over:[0.0,0.0,0.125,1.125,10.123456789,6000.0,7200.0,7200.125,7200.125000001] {
    // Both paths receive the identical represented seconds after the minute API conversion.
    float minute <- seconds/60.0;
    reference <- ranr_robot_engine(["state"::reference,"until"::(minute*60.0)]);
    ask station { do ranr_advance_service(minute); do process_queue; }
    reference["events"] <- [];
    assert to_json(reference)=to_json(station.robot_state);
    checks << ["initial_soc"::initial,"seconds"::seconds,"identical"::true];
   }
   station.ranr_operational <- false;
   reference <- ranr_robot_engine(["state"::reference,"until"::7300.125,"service_factor"::0.0,"grid_factor"::0.0]); reference["events"] <- [];
   ask station { do ranr_advance_service(7300.125/60.0); do process_queue; }
   assert to_json(reference)=to_json(station.robot_state);
   checks << ["initial_soc"::initial,"outage_idle"::true,"identical"::true];
  }
  save checks to:fixture_output format:"json";
  write "VINFAST_IDLE_NATIVE_PARITY_PASS"; do pause;
 }
}
experiment "vinfast_idle_parity" type:gui { parameter "fixture_output" var:fixture_output; }
