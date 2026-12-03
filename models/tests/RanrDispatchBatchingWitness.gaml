model dispatch_batching_witness
// Controlled native Runtime/Fleet energy/dispatch actions; no policy call,
// P2P traffic or change of keyed RNG. Three noninteracting short native routes.
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(1200,350);
 float step <- 60.0;
 bool keyed_driving <- true;
 bool ranr_coupled_physics <- true;
 float ele_car_speed <- 36.0;
 string fixture_output <- "";
 init {
  ranr_done <- true; ranr_enabled <- false;
  ranr_warmup <- 10.0; ranr_measure <- 180.0; ranr_deadline <- 360.0;
  ranr_next_vehicle_log <- 1e9; ranr_attempt_sequence <- 209;
  create building number:1; buildings_type_2 <- list(building);
  list<int> identities <- [10380,10000,10001];
  list<float> lengths <- [8.0,16.0,24.0];
  loop i from:0 to:2 {
   float y <- 50.0*i; float length_m <- lengths[i];
   create intersection with:[location::{0,y}];
   create intersection with:[location::{length_m,y}];
   create road with:[shape::polyline([{0,y},{length_m,y}]),num_lanes::1,maxspeed::100.0];
   create road with:[shape::polyline([{length_m,y},{0,y}]),num_lanes::1,maxspeed::100.0];
  }
  access_intersections <- list(intersection);
  road_network <- as_driving_graph(list(road),intersection);
  loop i from:0 to:5 { ranr_nodes_by_id[i] <- intersection[i]; }
  // Each disconnected route needs its own reachable station. Otherwise the
  // production onward-energy guard correctly rejects two of the planned trips.
  loop i from:0 to:2 {
   intersection station_node <- intersection[2*i]; int station_id <- i;
   create charging_station number:1 {
    location <- station_node.location; closest_intersection <- station_node;
    ranr_sid <- station_id; port_60 <- 1; do ranr_index_ports;
   }
  }
  ranr_stations <- list(charging_station);
  loop i from:0 to:2 {
   assert abs(ranr_nearest_station_metres(intersection[2*i+1])-lengths[i])<1e-9;
  }
  loop i from:0 to:2 {
   int ev_id <- identities[i]; int destination_id <- 2*i+1;
   intersection origin_node <- intersection[2*i];
   create private_ev number:1 {
    location <- origin_node.location; mobility_id <- ev_id; ranr_vehicle_kind <- "private";
    battery_level <- 50.001; soc_request_threshold <- 50.0;
    soc_preferred_target <- 80.0; soc_session_target <- 80.0;
    speed <- 10.0; allowed_lanes <- [0]; ranr_inbound <- false;
    activity_schedule <- [["at"::0.0,"kind"::"work","node"::destination_id,
        "duration"::30.0,"sequence"::0,"shift_end"::60.0]];
    activity_cursor <- 0; activity_prepared <- false; activity_in_progress <- false;
   }
   ranr_activity_outcomes[string(ev_id)+":0"] <- ranr_record([
    "vehicle_id"::ev_id,"sequence"::0,"at"::0.0,"status"::"pending",
    "actual_start"::-1.0,"actual_completion"::-1.0]);
  }
 }
 reflex diagnostic_tick {
  do ranr_advance_physics(time);
  do ranr_fleet_tick(time/60.0);
 }
 reflex observe when:time>=60.0 {
  assert length(ranr_attempts)=3;
  assert length(ranr_intents)=3;
  assert length(ranr_need_records)=3;
  assert (ranr_attempts collect int(each["vehicle_id"]))=[10000,10001,10380];
  assert max(ranr_attempts collect abs(float(each["at"])-1.0))<1e-12;
  assert max(ranr_need_records collect float(each["at"]))<1.0;
  list<map<string,unknown>> samples <- [];
  loop attempt over:ranr_attempts {
   int request_key <- int(attempt["key"]);
   float outside <- keyed_uniform(900101.0,211,request_key,0);
   float comply <- keyed_uniform(900101.0,212,request_key,0);
   samples << ["vehicle_id"::attempt["vehicle_id"],"request_key"::request_key,
      "at"::attempt["at"],"domain211"::(""+outside),"domain212"::(""+comply),
      "passes_defer_draw"::(outside>=0.05),"passes_compliance_draw"::(comply<0.8)];
  }
  list<map<string,unknown>> final_rows <- [];
  loop ev over:ev_population sort_by each.mobility_id {
   final_rows << ["vehicle_id"::ev.mobility_id,"x"::ev.location.x,"y"::ev.location.y,
      "soc"::ev.battery_level,"metres"::ev.ranr_lifetime_metres,
      "intent_id"::ev.charging_intent_id,"session_state"::ev.session_state];
  }
  save ["step_seconds"::step,"attempts"::ranr_attempts,"intents"::list(ranr_intents.values),
   "needs"::ranr_need_records,"activity_outcomes"::list(ranr_activity_outcomes.values),
   "driver_samples"::samples,"final_vehicles"::final_rows,
   "activity_events"::ranr_activity_buffer,"native_events"::session_events,
   "scope"::"Controlled native routes and real world dispatch; draws are native fixed-input observations, no policy/recommendation execution"]
   to:fixture_output format:"json";
  write "RANR_DISPATCH_BATCHING_WITNESS_OBSERVED"; do pause;
 }
}
experiment "dispatch_batching_witness" type:gui {
 parameter "step" var:step;
 parameter "fixture_output" var:fixture_output;
}
