model polyline_time_audit
import "../Mobility.gaml"
global {
 geometry shape <- rectangle(500,500);
 float step <- 25.0;
 bool keyed_driving <- true;
 float car_speed <- 360.0;
 bool split_road <- false;
 string fixture_output <- "";
 init {
  create building number:1;
  create intersection with:[location::{0,0}];
  create intersection with:[location::{100,100}];
  create intersection with:[location::{200,100}];
  if split_road {
   create intersection with:[location::{100,0}];
   create road with:[shape::polyline([{0,0},{100,0}])];
   create road with:[shape::polyline([{100,0},{100,100}])];
  } else { create road with:[shape::polyline([{0,0},{100,0},{100,100}])]; }
  create road with:[shape::polyline([{100,100},{200,100}])];
  road_network <- as_driving_graph(list(road),intersection);
  intersection audit_start <- intersection[0]; intersection audit_finish <- intersection[2];
  create car number:1 {
   location <- audit_start.location;
   is_work_car <- false; is_entertainment_car <- false;
   max_acceleration <- 1e-12;
   speed <- 10.0;
   do compute_path graph:road_network source:audit_start target:audit_finish;
  }
 }
 reflex observe when:cycle=1 {
  map row <- ["split"::split_road,"elapsed"::time,"metres"::car[0].ranr_lifetime_metres,"x"::car[0].location.x,"y"::car[0].location.y,"speed"::car[0].speed];
  assert abs(car[0].ranr_lifetime_metres-min(300.0,10.0*step))<1e-4;
  if fixture_output!="" { save row to:fixture_output format:"json"; }
  write "RANR_DRIVING_TIME_CONSERVATION_PASS "+row;
 }
}
experiment "polyline_time_audit" type:gui { parameter "step" var:step; parameter "split_road" var:split_road; parameter "fixture_output" var:fixture_output; }
