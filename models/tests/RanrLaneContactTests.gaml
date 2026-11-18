model lane_contact_audit
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(1500,100); float step <- 60.0;
 bool keyed_driving <- true; bool ranr_coupled_physics <- true;
 string fixture_output <- ""; bool fixture_expect_safe <- false;
 car lead; car follower; car obstacle;
 init {
  ranr_done <- true;
  create building number:1;
  create intersection with:[location::{0,0}]; create intersection with:[location::{1200,0}];
  create road with:[shape::polyline([{0,0},{1200,0}]),num_lanes::3];
  road_network <- as_driving_graph(list(road),intersection);
  create audit_car number:1 {
   world.lead <- self; vehicle_length <- 4.169501015862637;
   do position_car(305.2902071013655,0);
   speed <- 2.589579243166569;
  }
  create audit_car number:1 {
   world.obstacle <- self; vehicle_length <- 4.0;
   do position_car(304.6116504255023,2); speed <- 0.0;
  }
  create audit_car number:1 {
   world.follower <- self; vehicle_length <- 4.623300851004666;
   do position_car(300.0,2); speed <- 1.0384564271791858;
   allowed_lanes <- [0]; time_since_lane_change <- 8.0;
   // The leader has already moved in sequential fleet scheduling. This is
   // exactly the frozen leader geometry seen by native MOBIL/IDM at the
   // first full-fleet failure, shifted onto a straight road.
   max_speed <- 13.88888888888889; speed_coeff <- 1.0;
   float begin_x <- location.x;
   float initial_gap <- world.lead.location.x-location.x-(world.lead.vehicle_length+vehicle_length)/2.0;
   map<string,unknown> input <- ["vehicle"::self,"seconds"::1.0,"physical_begin_seconds"::13.0];
   bool moved <- ranr_kernel_drive_for(input);
   float gap <- world.lead.location.x-location.x-(world.lead.vehicle_length+vehicle_length)/2.0;
   save ["initial_gap"::initial_gap,"gap"::gap,"metres"::(location.x-begin_x),"speed"::speed,
    "acceleration"::acceleration,"lane"::lowest_lane,"last_change"::ranr_last_lane_change_physical_seconds,
    "last_clock"::ranr_lane_clock_observed_seconds,"lane_changes"::ranr_physical_lane_changes,
    "world_step"::step,"physical_begin"::13.0,"physical_end"::14.0]
    to:fixture_output format:"json";
   assert lowest_lane=0;
   if fixture_expect_safe { assert gap>=-1e-7; }
   write "RANR_LANE_CONTACT_AUDIT_PASS";
  }
 }
}
species audit_car parent:car {
 reflex move {}
 action position_car(float at_x,int lane) {
  location <- intersection[0].location; is_work_car <- false; is_entertainment_car <- false;
  proba_use_linked_road <- 0.0; max_acceleration <- 0.3; max_deceleration <- 3.0;
  min_safety_distance <- 0.5; time_headway <- 1.5;
  do compute_path graph:road_network source:intersection[0] target:intersection[1];
  current_target <- intersection[1]; current_index <- 0; next_road <- nil;
  ask road[0] { do register agent:myself lane:lane; }
  speed <- at_x; do force_move acceleration:0.0 time:1.0 lane:lane; speed <- 0.0;
 }
}
experiment "lane_contact_audit" type:gui {
 parameter "step" var:step; parameter "fixture_output" var:fixture_output;
 parameter "fixture_expect_safe" var:fixture_expect_safe;
}
