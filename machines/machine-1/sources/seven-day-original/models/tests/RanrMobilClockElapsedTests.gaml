model mobil_clock_elapsed
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(3200,100);
 float step <- 10.0;
 bool keyed_driving <- true;
 bool ranr_coupled_physics <- true;
 float car_speed <- 28.8;
 string fixture_output <- "";
 car audit_lead; car audit_follow;
 list<map> observations <- [];
 init {
  ranr_done <- true;
  create building number:1;
  create intersection with:[location::{0,0}];
  create intersection with:[location::{3000,0}];
  create road with:[shape::polyline([{0,0},{3000,0}]),num_lanes::1];
  road_network <- as_driving_graph(list(road),intersection);
  intersection start_node <- intersection[0]; intersection finish_node <- intersection[1];
  create slow_car number:1 {
   world.audit_lead <- self; location <- start_node.location;
   is_work_car <- false; is_entertainment_car <- false;
   max_acceleration <- 1e-12; speed <- 4.0;
   do compute_path graph:road_network source:start_node target:finish_node;
   current_target <- finish_node; current_index <- 0; next_road <- nil;
   ask road[0] { do register agent:myself lane:0; }
   do force_move acceleration:0.0 time:50.0 lane:0;
   speed <- 4.0; allowed_lanes <- [0]; proba_use_linked_road <- 0.0;
  }
  create research_car number:1 {
   world.audit_follow <- self; location <- start_node.location;
   is_work_car <- false; is_entertainment_car <- false;
   max_acceleration <- 0.3; speed <- 8.0;
   do compute_path graph:road_network source:start_node target:finish_node;
   current_target <- finish_node; current_index <- 0; next_road <- nil;
   ask road[0] { do register agent:myself lane:0; }
   do force_move acceleration:0.0 time:20.0 lane:0;
   speed <- 8.0; allowed_lanes <- [0]; proba_use_linked_road <- 0.0;
  }
 }
 reflex observe {
  do ranr_advance_physics(time);
  float physical_gap <- audit_lead.location.x-audit_follow.location.x-(audit_lead.vehicle_length+audit_follow.vehicle_length)/2.0;
  assert physical_gap>=0.0;
  if cycle=0 { assert abs(audit_lead.location.x-200.0)<1e-8 and abs(audit_follow.location.x-160.0)<1e-8; }
  observations << ["seconds"::time,"lead_x"::audit_lead.location.x,"follow_x"::audit_follow.location.x,"gap"::(audit_lead.location.x-audit_follow.location.x-(audit_lead.vehicle_length+audit_follow.vehicle_length)/2.0),"follow_speed"::audit_follow.speed,"acceleration"::audit_follow.acceleration,"acceleration_text"::string(audit_follow.acceleration),"lane"::audit_follow.lowest_lane,"lead_lane"::audit_lead.lowest_lane,"leader_distance"::audit_follow.leading_distance,"lane_changes"::audit_follow.ranr_physical_lane_changes,
    "since_lc"::audit_follow.time_since_lane_change,"last_lc"::audit_follow.ranr_last_lane_change_physical_seconds,
    "last_clock"::audit_follow.ranr_lane_clock_observed_seconds];
  if time>=240.0 {
   assert audit_lead.location.x>200.0 and audit_follow.location.x>160.0;
   assert abs(audit_follow.time_since_lane_change+audit_follow.ranr_last_lane_change_physical_seconds-time)<1e-7;
   assert abs(audit_follow.ranr_lane_clock_observed_seconds-time)<1e-7;
   assert abs(audit_follow.time_since_lane_change-240.0)<1e-7;
   if fixture_output!="" { save observations to:fixture_output format:"json"; }
   write "RANR_MOBIL_CLOCK_ELAPSED_PASS";
   do pause;
  }
 }
}

species research_car parent:car { reflex move { ranr_motion_armed <- final_target!=nil; } }
species slow_car parent:research_car { float mobility_nominal_speed -> 14.4; }
experiment "mobil_clock_elapsed" type:gui { parameter "step" var:step; parameter "fixture_output" var:fixture_output; }
