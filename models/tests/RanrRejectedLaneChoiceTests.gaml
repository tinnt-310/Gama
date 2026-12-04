model rejected_lane_choice
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(500,100); float step <- 60.0;
 bool keyed_driving <- true; bool ranr_coupled_physics <- true;
 string fixture_output <- ""; bool fixture_expect_safe <- true;
 init {
  ranr_done <- true; create building number:1;
  create intersection with:[location::{0,0}]; create intersection with:[location::{100,0}];
  create road with:[shape::polyline([{0,0},{100,0}]),num_lanes::2];
  road_network <- as_driving_graph(list(road),intersection);
  loop lane_id from:0 to:1 {
   create fixed_entry_car number:1 {
    vehicle_length <- 4.0; location <- intersection[0].location;
    do compute_path graph:road_network source:intersection[0] target:intersection[1];
    current_target <- intersection[1]; current_index <- 0; next_road <- nil;
    ask road[0] { do register agent:myself lane:lane_id; }
    speed <- 4.05+0.05*lane_id; do force_move acceleration:0.0 time:1.0 lane:lane_id; speed <- 0.0;
   }
  }
  create fixed_entry_car number:1 {
   vehicle_length <- 4.0; location <- intersection[0].location; speed <- 0.0;
   allowed_lanes <- [0,1]; time_since_lane_change <- 10.0;
   do compute_path graph:road_network source:intersection[0] target:intersection[1];
   map<string,unknown> input <- ["vehicle"::self,"seconds"::1.0,"physical_begin_seconds"::13.0];
   bool moved <- ranr_kernel_drive_for(input);
   save ["x"::location.x,"lane"::lowest_lane,"registered"::(current_road!=nil),
    "last_change"::ranr_last_lane_change_physical_seconds,"last_clock"::ranr_lane_clock_observed_seconds,
    "elapsed"::time_since_lane_change,"changes"::ranr_physical_lane_changes,"world_step"::step]
    to:fixture_output format:"json";
   assert current_road=nil and location.x=0.0;
   if fixture_expect_safe { assert ranr_physical_lane_changes=0; assert abs(time_since_lane_change-11.0)<1e-7; }
   write "RANR_REJECTED_LANE_CHOICE_PASS";
  }
 }
}
species fixed_entry_car parent:car {
 reflex move {}
 int choose_lane(road new_road) { return 0; }
}
experiment "rejected_lane_choice" type:gui {
 parameter "step" var:step; parameter "fixture_output" var:fixture_output;
 parameter "fixture_expect_safe" var:fixture_expect_safe;
}
