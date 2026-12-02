model road_entry_audit
import "../Mobility.gaml"
global {
 geometry shape <- rectangle(1600,100);
 float step <- 60.0;
 bool keyed_driving <- true;
 float car_speed <- 36.0;
 string fixture_output <- "";
 init {
  create building number:1;
  create intersection with:[location::{0,0}];
  create intersection with:[location::{200,0}];
  create intersection with:[location::{1400,0}];
  create road with:[shape::polyline([{0,0},{200,0}]),num_lanes::1,maxspeed::100.0];
  create road with:[shape::polyline([{200,0},{1400,0}]),num_lanes::1,maxspeed::8.0];
  road_network <- as_driving_graph(list(road),intersection);
  intersection audit_start <- intersection[0]; intersection audit_finish <- intersection[2];
  create car number:1 {
   location <- audit_start.location; is_work_car <- false; is_entertainment_car <- false;
   speed <- 10.0; allowed_lanes <- [0]; proba_use_linked_road <- 0.0;
   do compute_path graph:road_network source:audit_start target:audit_finish;
  }
 }
 reflex observe when:time>=60.0 {
  map row <- ["seconds"::time,"step"::step,"x"::car[0].location.x,"speed"::car[0].speed,"metres"::car[0].ranr_lifetime_metres,"road"::string(car[0].current_road),"next_road"::string(car[0].next_road),"index"::car[0].current_index,"acceleration"::string(car[0].acceleration)];
  assert car[0].current_index=1;
  assert abs(car[0].location.x-527.85423875)<3.0;
  assert car[0].speed>7.0 and car[0].speed<9.0;
  if fixture_output!="" { save row to:fixture_output format:"json"; }
  write "RANR_ROAD_ENTRY_TIME_PASS "+row;
 }
}
experiment "road_entry_audit" type:gui { parameter "step" var:step; parameter "fixture_output" var:fixture_output; }
