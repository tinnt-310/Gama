model physical_clock_service
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100);
 float step <- 60.0;
 bool ranr_coupled_physics <- true;
 string fixture_output <- "";
 init {
  ranr_done <- true;
  create building number:1;
  create intersection with:[location::{0,0}];
  create charging_station number:1 {
   location <- intersection[0].location; closest_intersection <- intersection[0];
   ranr_sid <- 0; port_60 <- 1; do ranr_index_ports;
  }
  ranr_stations <- list(charging_station);
  create private_ev number:2 {
   mobility_id <- 10000+index; location <- intersection[0].location;
   current_station <- charging_station[0]; session_state <- "en_route";
   request_id <- "audit_"+index; ranr_demand_key <- index;
   needs_charging <- true; battery_level <- 50.0;
   requested_energy <- 0.020; delivered_energy <- 0.0; ranr_max_kw <- 60.0;
   station_arrival_due <- 4.0/60.0;
  }
  // Boundary at 5.25s: capacity off, restored at 6.5s. File order retained.
  ranr_outage_schedule <- [["sid"::0,"at"::(5.25/60.0),"operational"::false,"factor"::1.0,"applied"::false],
   ["sid"::0,"at"::(6.5/60.0),"operational"::true,"factor"::1.0,"applied"::false]];
 }
 reflex settle { do ranr_advance_physics(time); }
 reflex observe when:time>=60.0 {
  assert charging_station[0].served_customer=2;
  assert private_ev[0].service_start>=4.0/60.0;
  assert private_ev[1].service_start>=private_ev[0].service_finish-1e-8;
  assert abs(private_ev[0].delivered_energy-0.02)<1e-8;
  assert abs(private_ev[1].delivered_energy-0.02)<1e-8;
  assert abs(charging_station[0].power_consumed*charge_efficiency-0.04)<1e-8;
  assert abs(private_ev[0].battery_level-50.0-0.02*100.0/private_ev[0].battery_capacity_kwh)<1e-7;
  assert ranr_physical_event_at<0.0;
  assert abs(time-60.0)<1e-7;
  save ["step_seconds"::step,"world_seconds"::time,"served"::charging_station[0].served_customer,
   "grid_kwh"::charging_station[0].power_consumed,"events"::session_events,
   "first_start"::private_ev[0].service_start,"first_finish"::private_ev[0].service_finish,
   "second_start"::private_ev[1].service_start,"second_finish"::private_ev[1].service_finish,
   "substeps"::ranr_physical_substeps] to:fixture_output format:"json";
  write "RANR_PHYSICAL_CLOCK_SERVICE_PASS"; do pause;
 }
}
experiment "physical_clock_service" type:gui { parameter "step" var:step; parameter "fixture_output" var:fixture_output; }
