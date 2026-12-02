model pressure_peak_witness
// Observational reproduction; same registered forecast, including tick-rounded release.
// The earlier constant54kW oracle is preserved separately and is not reused.
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100);
 float step <- 60.0;
 bool ranr_coupled_physics <- true;
 string fixture_output <- "";
 bool fixture_simultaneous <- true;
 float fixture_warmup_seconds <- 0.0;
 float observed_boundary_peak <- 0.0;
 float first_nonzero_pressure_seconds <- -1.0;
 float boundary_oracle_pressure <- 0.0;
 list<map<string,unknown>> boundary_samples <- [];
 action ranr_physical_boundary_observed {
  charging_station station <- charging_station[0];
  float queued <- sum(station.waiting_queue collect max(0.0,each.requested_energy-each.delivered_energy));
  float active <- sum(station.charging_vehicles collect max(0.0,each.requested_energy-each.delivered_energy));
  float p <- 0.0; float forecast_duration <- 0.0;
  if queued>1e-9 {
   list<map<string,unknown>> jobs <- station.ranr_active_jobs();
   loop ev over:station.waiting_queue { jobs << ["at"::0.0,"energy"::max(0.0,ev.requested_energy-ev.delivered_energy),"max_kw"::ev.ranr_max_kw,"soc"::ev.battery_level]; }
   // Direct native operator observes the original forecast without mutating
   // production pressure or queue-call/profiling counters.
   map<string,unknown> forecast <- ranr_kernel_schedule(["step"::step,"efficiency"::charge_efficiency,
    "capacity"::60.0,"powers"::station.ranr_physical_powers(),"jobs"::jobs,
    "aggregate"::station.ranr_aggregate_limit(),"until"::1e6,
    "taper_soc"::ranr_taper_soc,"taper_factors"::ranr_taper_factors]);
   forecast_duration <- float(forecast["duration"]);
   float effective <- (queued+active)*60.0/forecast_duration;
   p <- queued/(queued+6.0*effective);
   if first_nonzero_pressure_seconds<0.0 { first_nonzero_pressure_seconds <- ranr_physics_until; }
  }
  if ranr_physics_until>=fixture_warmup_seconds {
   observed_boundary_peak <- max(observed_boundary_peak,p);
   boundary_samples << ["seconds"::ranr_physics_until,"queued_kwh"::queued,
    "active_kwh"::active,"native_forecast_duration_min"::forecast_duration,"pressure"::p];
  }
 }
 init {
  ranr_done <- true; ranr_enabled <- false;
  ranr_warmup <- fixture_warmup_seconds/60.0; ranr_measure <- 2.0; ranr_deadline <- 360.0;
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
   request_id <- "pressure_witness_"+index; ranr_demand_key <- index;
   needs_charging <- true; battery_level <- 50.0;
   requested_energy <- 0.020; delivered_energy <- 0.0; ranr_max_kw <- 60.0;
   station_arrival_due <- 4.0/60.0;
  }
  if !fixture_simultaneous { private_ev[1].station_arrival_due <- 30.0/60.0; }
 }
 reflex settle_and_sample {
  do ranr_advance_physics(time);
  // Same pressure calls/order as production ranr_tick after settling interval.
  if time/60.0>=ranr_warmup {
   ask ranr_stations { do ranr_measure_pressure; }
   ranr_queue_pressure <- max(ranr_queue_pressure,max(ranr_stations collect each.ranr_peak_pressure));
  }
 }
 reflex observe when:time>=60.0 {
  assert charging_station[0].served_customer=2;
  assert abs(private_ev[0].arrival_time-4.0/60.0)<1e-7;
  assert abs(private_ev[1].arrival_time-(fixture_simultaneous ? 4.0 : 30.0)/60.0)<1e-7;
  assert abs(private_ev[0].delivered_energy-0.020)<1e-8;
  assert abs(private_ev[1].delivered_energy-0.020)<1e-8;
  assert abs(charging_station[0].power_consumed*charge_efficiency-0.040)<1e-8;
  float expected_peak <- fixture_simultaneous and fixture_warmup_seconds<=4.0 ? 0.020/(0.020+54.0*6.0) : 0.0;
  // Cross-run predicate evaluates formula and maxima independently in Python.
  if fixture_simultaneous { assert abs(first_nonzero_pressure_seconds-4.0)<1e-7; }
  else { assert first_nonzero_pressure_seconds<0.0; }
  save ["step_seconds"::step,"served"::charging_station[0].served_customer,
   "simultaneous"::fixture_simultaneous,"warmup_seconds"::fixture_warmup_seconds,
   "exported_pressure"::ranr_queue_pressure,"station_peak_pressure"::charging_station[0].ranr_peak_pressure,
   "independent_boundary_peak"::observed_boundary_peak,"first_nonzero_seconds"::first_nonzero_pressure_seconds,
   "boundary_samples"::boundary_samples,"history"::ranr_queue_history,"native_events"::session_events,"first_start"::private_ev[0].service_start,
   "first_finish"::private_ev[0].service_finish,"second_start"::private_ev[1].service_start,
   "second_finish"::private_ev[1].service_finish,
   "scope"::"Native service and original tick-rounded forecast; no objective/policy/RNG change"]
   to:fixture_output format:"json";
  write "RANR_PRESSURE_PEAK_WITNESS_OBSERVED"; do pause;
 }
}
experiment "pressure_peak_witness" type:gui {
 parameter "step" var:step;
 parameter "fixture_output" var:fixture_output;
 parameter "fixture_simultaneous" var:fixture_simultaneous;
 parameter "fixture_warmup_seconds" var:fixture_warmup_seconds;
}
