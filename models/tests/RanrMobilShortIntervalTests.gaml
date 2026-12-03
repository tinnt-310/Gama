model mobil_short_intervals
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(500,100); float step <- 60.0; bool ranr_coupled_physics <- true;
 bool keyed_driving <- true; string fixture_output <- "";
 init {
  ranr_done <- true;
  create building number:1; create intersection with:[location::{0,0}]; create intersection with:[location::{100,0}];
  create road with:[shape::polyline([{0,0},{100,0}]),num_lanes::1];
  road_network <- as_driving_graph(list(road),intersection);
  create audit_car number:1 {
   location <- intersection[0].location; speed <- 4.0; max_acceleration <- 1e-12;
   do compute_path graph:road_network source:intersection[0] target:intersection[1];
   speed <- 4.0;
   write "SHORT_STAGE_BEGIN";
   float physical <- 0.0;
   loop interval_seconds over:[0.0,0.25,0.5,0.25,0.0] {
    float previous_x <- location.x;
    map<string,unknown> before <- ranr_kernel_clock_state(self);
    map<string,unknown> input <- []; input["vehicle"] <- self; input["seconds"] <- interval_seconds; input["physical_begin_seconds"] <- physical;
    bool completed <- ranr_kernel_drive_for(input);physical <- physical+interval_seconds;
    if interval_seconds=0.0 {
     map<string,unknown> after <- ranr_kernel_clock_state(self);
     assert location.x=previous_x; assert after["rng_usage"]=before["rng_usage"];
    }
    write "SHORT_STAGE_INTERVAL "+interval_seconds+" "+physical+" "+time_since_lane_change;
    assert abs(time_since_lane_change-physical)<1e-7;
    assert abs(ranr_lane_clock_observed_seconds-physical)<1e-7;
   }
   // Native IDM can brake for the route endpoint even with tiny a_max.
   // The clock contract requires funded positive motion and zero-call idempotence,
   // not an artificial constant-speed trajectory.
   assert location.x>0.0 and location.x<=4.0+1e-7;
   write "SHORT_STAGE_MOVED "+location.x;
   map<string,unknown> saved <- ranr_kernel_clock_state(self);
   save saved to:fixture_output+".clock.json" format:"json";
   map<string,unknown> loaded <- json_file(fixture_output+".clock.json").contents;
   ranr_last_lane_change_physical_seconds <- float(loaded["last_change"]);
   ranr_lane_clock_observed_seconds <- float(loaded["last_clock"]);
   ranr_physical_lane_changes <- int(loaded["lane_changes"]);
   map<string,unknown> zero <- [];zero["vehicle"] <- self;zero["seconds"] <- 0.0;zero["physical_begin_seconds"] <- 1.0;
   bool completed <- ranr_kernel_drive_for(zero);assert time_since_lane_change=1.0;
   write "SHORT_STAGE_RESTORED";
   bool caught <- false;
   try { zero["physical_begin_seconds"] <- 0.5; completed <- ranr_kernel_drive_for(zero); } catch {caught <- true;}
   write "SHORT_STAGE_REJECTED "+caught;
   assert caught;assert time_since_lane_change=1.0;
   save ["physical_seconds"::physical,"metres"::location.x,"since_lc"::time_since_lane_change,
    "last_clock"::ranr_lane_clock_observed_seconds,"reverse_rejected"::caught,"restored"::true]
    to:fixture_output format:"json";
  }
  write "RANR_MOBIL_SHORT_INTERVAL_PASS";
 }
}
species audit_car parent:car { reflex move {} }
experiment "mobil_short_intervals" type:gui { parameter "step" var:step; parameter "fixture_output" var:fixture_output; }
