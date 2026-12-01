model vinfast_service_native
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
   if charging_system_mode="mobile_robot" { do ranr_initialize_robots; }
  }
  ranr_stations <- list(charging_station);
  create private_ev number:2 {
   mobility_id <- 10000+index; location <- intersection[0].location;
   current_station <- charging_station[0]; session_state <- "en_route";
   request_id <- "vinfast_"+index; ranr_demand_key <- index;
   needs_charging <- true; battery_level <- 50.0; battery_capacity_kwh <- 18.64;
   requested_energy <- 0.020; delivered_energy <- 0.0; ranr_max_kw <- 24.0;
   soc_session_target <- 50.0+100.0*requested_energy/battery_capacity_kwh;
   station_arrival_due <- 4.125/60.0;
  }
  ranr_physical_event_at <- 4.125/60.0;
  ask charging_station[0] {
   do ranr_advance_service(4.125/60.0);
   do enqueue_arrival(private_ev[0]); do enqueue_arrival(private_ev[1]);
  }
  ranr_physical_event_at <- 4.125/60.0;
  // Explicit fixture timestamps exercise service without GIS/mobility confounding.
  loop t over:[4.126,20.125,70.125,100.0,200.0] {
   ranr_physical_event_at <- t/60.0;
   ask charging_station[0] { do ranr_advance_service(t/60.0); do process_queue; }
   if charging_system_mode="mobile_robot" and t=20.125 {
    loop ev over:ev_population { assert abs(ev.waiting_time-(t-4.125)/60.0)<1e-10; }
   }
  }
  assert charging_station[0].served_customer=2;
  loop ev over:ev_population {
   assert abs(ev.delivered_energy-0.02)<1e-9;
   assert abs(ev.battery_level-50.0-0.02*100.0/18.64)<1e-8;
   assert ev.service_start>=4.125/60.0;
   assert abs(ev.ranr_charge_elapsed-(ev.service_finish-ev.service_start))<1e-9;
   loop recorded over:session_events where (each["request_id"]=ev.request_id and each["event"]="service_started") {
    assert abs(float(recorded["time_min"])-ev.service_start)<1e-9;
   }
  }
  if charging_system_mode="mobile_robot" {
   assert float(charging_station[0].robot_state["movement_m"])>0.0;
   assert private_ev[0].service_start>=74.125/60.0;
   loop ev over:ev_population {
    assert abs(ev.charging_time-0.02*60.0/(0.9*24.0))<1e-9;
    assert abs(ev.ranr_charge_elapsed-ev.charging_time-0.5)<1e-9;
   }
  } else {
   assert abs(charging_station[0].power_consumed*charge_efficiency-0.04)<1e-9;
  }
  save ["mode"::charging_system_mode,"served"::charging_station[0].served_customer,"events"::session_events,"robot_state"::charging_station[0].robot_state,
   "vehicles"::(ev_population collect ["energy"::each.delivered_energy,"start"::each.service_start,"finish"::each.service_finish,"soc"::each.battery_level])]
   to:fixture_output format:"json";
  write "VINFAST_NATIVE_SERVICE_PASS"; do pause;
 }
}
experiment "vinfast_service_native" type:gui {
 parameter "charging_system_mode" var:charging_system_mode;
 parameter "fixture_output" var:fixture_output;
}
