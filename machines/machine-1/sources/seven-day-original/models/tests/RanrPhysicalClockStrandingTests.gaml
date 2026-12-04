model physical_clock_stranding
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100); float step <- 60.0;
 bool keyed_driving <- true; bool ranr_coupled_physics <- true;
 string fixture_output <- "";
 float initial_percent <- 0.000003;
 init {
  ranr_done <- true;
  create building number:1; create intersection with:[location::{0,0}]; create intersection with:[location::{100,0}];
  create road with:[shape::polyline([{0,0},{100,0}]),num_lanes::1];
  road_network <- as_driving_graph(list(road),intersection);
  create private_ev number:1 {
   location <- intersection[0].location; battery_level <- initial_percent; speed <- 0.0;
   do compute_path graph:road_network source:intersection[0] target:intersection[1];
  }
 }
 reflex settle { do ranr_advance_physics(time); }
 reflex observe when:time>=60.0 {
  float initial_kwh <- initial_percent*private_ev[0].battery_capacity_kwh/100.0;
  float consumed <- private_ev[0].ranr_lifetime_metres*private_ev[0].consumption_kwh_km/1000.0;
  save ["step_seconds"::step,"initial_kwh"::initial_kwh,"metres"::private_ev[0].ranr_lifetime_metres,
   "consumed_kwh"::consumed,"soc"::private_ev[0].battery_level,"stranded"::private_ev[0].ranr_stranded]
   to:fixture_output format:"json";
  assert consumed<=initial_kwh+1e-10;
  assert abs(consumed+private_ev[0].battery_level*private_ev[0].battery_capacity_kwh/100.0-initial_kwh)<1e-10;
  assert private_ev[0].ranr_stranded;
  assert private_ev[0].final_target=nil;
  write "RANR_PHYSICAL_CLOCK_STRANDING_PASS"; do pause;
 }
}
experiment "physical_clock_stranding" type:gui { parameter "step" var:step; parameter "fixture_output" var:fixture_output; }
