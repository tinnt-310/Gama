model vinfast_fleet_native
import "../main.gaml"
global {
 bool ranr_development <- true; bool ranr_render <- false; bool have_rush <- false;
 int cars <- 3000; int privates <- 1000; int taxis <- 700;
 float ranr_warmup <- 0.0; float ranr_measure <- 1.0; float ranr_deadline <- 1.0;
 int ranr_samples <- 1;
 string fixture_output <- "";
 action ranr_fleet_initialized {
  assert length(ranr_city_vehicles)=4700 and length(private_ev)=1000 and length(taxi_ev)=700;
  assert length(ev_population where (each.vehicle_model="VF 3"))=619;
  assert length(ev_population where (each.vehicle_model="VF 5"))=180;
  assert length(ev_population where (each.vehicle_model="Herio Green"))=229;
  assert length(ev_population where (each.vehicle_model="Limo Green"))=404;
  assert length(ev_population where (each.vehicle_model="VF 6"))=121;
  assert length(ev_population where (each.vehicle_model="VF 8"))=80;
  assert length(ev_population where (each.vehicle_model="Minio Green"))=67;
  loop ev over:ev_population { assert ev.battery_capacity_kwh>0.0 and ev.ranr_max_kw in [24.0,50.0,80.0,100.0]; }
  save ["mode"::charging_system_mode,"fleet_count"::length(ranr_city_vehicles),"traits"::(ev_population collect world.ranr_ev_traits(each.mobility_id,each.ranr_vehicle_kind)),
   "stations"::(ranr_stations collect ["sid"::each.ranr_sid,"name"::each.name,"x"::each.location.x,"y"::each.location.y,"robot_config"::each.robot_config])]
   to:fixture_output format:"json";
  write "VINFAST_NATIVE_FLEET_PASS";
 }
 reflex ranr_tick {
  if !ranr_initialized { do ranr_initialize; ranr_done <- true; ranr_enabled <- false; do pause; }
 }
}
experiment "vinfast_fleet_native" type:gui parent:"Run me" { parameter "fixture_output" var:fixture_output; }
