model physical_clock_full_fleet
import "../main.gaml"
global {
 bool ranr_coupled_physics <- true;
 bool ranr_development <- true; bool ranr_gui_preview <- false; bool ranr_render <- false;
 int cars <- 3000; int privates <- 1000; int taxis <- 700;
 int ranr_samples <- 1;
 float ranr_warmup <- 0.0; float ranr_measure <- 180.0; float ranr_deadline <- 360.0;
 float initial_hour <- 6.0;
 string ranr_run_id <- "controlled_full_fleet_physics";
 string fixture_output <- "";
 string ranr_output <- "../../outputs/gama_ranr/full_fleet_clock_probe";
 list<map<string,unknown>> controlled_inputs <- [];
 action ranr_fleet_initialized {
  // Fixture only: actual GIS, vehicle traits, fleet and native paths. Freeze
  // subsequent choices to isolate coupling from world-scheduled opportunities.
  ask ranr_city_vehicles {
   is_work_car <- false; is_entertainment_car <- false;
   intersection origin <- world.ranr_vehicle_origin(self);
   do compute_path graph:road_network source:origin target:work_place.closest_intersection;
   ranr_motion_armed <- final_target!=nil;
   if is_ev { elecar(self).activity_schedule <- []; }
   world.controlled_inputs << ["id"::mobility_id,"x"::location.x,"y"::location.y,
    "destination"::work_place.closest_intersection.index,"kind"::ranr_vehicle_kind,
    "soc"::(is_ev ? elecar(self).battery_level : -1.0)];
  }
 }
 // Override only in this diagnostic model: no policy/P2P/activity decisions.
 // Main production model retains its registered world-tick decisions unchanged.
 reflex ranr_tick {
  if !ranr_initialized { do ranr_initialize; ranr_done <- true; ranr_enabled <- false; }
  do ranr_advance_physics(time);
 }
 reflex observe when:time>=120.0 {
  assert length(ranr_city_vehicles)=4700;
  list<map<string,unknown>> result <- [];
  loop v over:ranr_city_vehicles {
   if v.is_ev {
    float initial_soc <- float((controlled_inputs first_with (int(each["id"])=v.mobility_id))["soc"]);
    assert abs(initial_soc-elecar(v).battery_level-v.ranr_lifetime_metres*consumption_kwh_km*100.0/(1000.0*battery_capacity_kwh))<1e-7;
   }
   result << ["id"::v.mobility_id,"x"::v.location.x,"y"::v.location.y,"speed"::v.speed,
    "metres"::v.ranr_lifetime_metres,"lane"::v.lowest_lane,
    "soc"::(v.is_ev ? elecar(v).battery_level : -1.0),"route_complete"::(v.final_target=nil)];
  }
  save ["world_seconds"::time,"step_seconds"::step,"fleet_count"::length(ranr_city_vehicles),
   "inputs"::controlled_inputs,"vehicles"::result,"physical_substeps"::ranr_physical_substeps,
   "drive_calls"::ranr_physical_drive_calls,"scope"::"controlled paths, no policy/P2P/charging choices; not scientific accuracy"]
   to:fixture_output format:"json";
  write "RANR_PHYSICAL_CLOCK_FULL_FLEET_PASS"; do pause;
 }
}
experiment "physical_clock_full_fleet" type:gui parent:"Run me" { parameter "fixture_output" var:fixture_output; }
