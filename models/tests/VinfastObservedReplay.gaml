model vinfast_observed_replay
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100);
 bool ranr_coupled_physics <- true;
 bool ranr_development <- true;
 string fixture_output <- "";
 init {
  ranr_done <- true;
  create building number:1;
  create intersection with:[location::{0,0}];
  create charging_station number:1 {
   name <- "cs_1"; location <- intersection[0].location; closest_intersection <- intersection[0];
   ranr_sid <- 0; port_60 <- 1; do ranr_index_ports;
   if charging_system_mode="mobile_robot" {
    do ranr_initialize_robots;
    // Registered adversarial fixture, separate from the installed station registry.
    robot_config["robots"] <- 1; robot_config["docks"] <- 1; robot_config["parking"] <- 2;
    robot_state <- ranr_kernel_robot(["action"::"initialize","config"::robot_config,"at"::0.0]);
   }
  }
  ranr_stations <- list(charging_station);
  create private_ev number:2 {
   mobility_id <- 10000+index; location <- intersection[0].location;
   current_station <- charging_station[0]; session_state <- "en_route";
   request_id <- "observed_"+index; ranr_demand_key <- index;
   needs_charging <- true; battery_level <- 50.0;
   battery_capacity_kwh <- index=0 ? 18.64 : 37.23;
   vehicle_model <- index=0 ? "VF 3" : "VF 5";
   requested_energy <- 1.0; delivered_energy <- 0.0; ranr_max_kw <- index=0 ? 24.0 : 50.0;
   soc_session_target <- 50.0+100.0*requested_energy/battery_capacity_kwh;
   station_arrival_due <- (index=0 ? 0.125 : 30.125)/60.0;
  }
  ranr_physical_event_at <- 0.125/60.0;
  ask charging_station[0] { do ranr_advance_service(0.125/60.0); do enqueue_arrival(private_ev[0]); do process_queue; }
  loop t over:[0.126,30.125,70.125,100.0,200.0,400.0,1000.0] {
   ranr_physical_event_at <- t/60.0;
   ask charging_station[0] {
    do ranr_advance_service(t/60.0);
    if t=30.125 { do enqueue_arrival(private_ev[1]); }
    do process_queue;
   }
  }
  assert charging_station[0].served_customer=2;
  loop ev over:ev_population {
   assert abs(ev.delivered_energy-1.0)<1e-9;
   assert abs(ev.battery_level-50.0-100.0/ev.battery_capacity_kwh)<1e-8;
   assert ev.service_start>=ev.arrival_time;
   assert abs(ev.ranr_charge_elapsed-(ev.service_finish-ev.service_start))<1e-8;
  }
  save ["kind"::"controlled_native_physical_trace","mode"::charging_system_mode,"served"::charging_station[0].served_customer,
   "events"::session_events,"robot_config"::charging_station[0].robot_config,"ports"::charging_station[0].ranr_port_catalog,
   "vehicles"::(ev_population collect ["id"::each.mobility_id,"vehicle_model"::each.vehicle_model,"battery_capacity_kwh"::each.battery_capacity_kwh,"max_kw"::each.ranr_max_kw,
     "delivered"::each.delivered_energy,"start"::each.service_start,"finish"::each.service_finish,"soc"::each.battery_level])]
   to:fixture_output format:"json";
  write "VINFAST_OBSERVED_REPLAY_PASS"; do pause;
 }
}
experiment "vinfast_observed_replay" type:gui {
 parameter "charging_system_mode" var:charging_system_mode;
 parameter "fixture_output" var:fixture_output;
}
