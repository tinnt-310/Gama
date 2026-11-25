model temporal_configuration_binding
// Native configuration probe only; this does not validate prediction accuracy.
import "../main.gaml"
global {
 float step <- 60.0;
 bool ranr_coupled_physics <- true;
 float ranr_physical_substep <- 1.0;
 bool ranr_prediction_physical_clock <- true;
 int cars <- 10; int privates <- 10; int taxis <- 10;
 bool ranr_development <- true; bool ranr_gui_preview <- false; bool ranr_render <- false;
 float ranr_warmup <- 0.0; float ranr_measure <- 10.0; float ranr_deadline <- 1.0;
 int ranr_samples <- 32;
 action ranr_fleet_initialized {
  ask ev_population { battery_level <- 100.0; activity_schedule <- []; }
 }
 reflex check_temporal_binding when:cycle=1 {
  assert step=60.0 and ranr_coupled_physics and ranr_physical_substep=1.0;
  assert ranr_prediction_physical_clock;
  assert ranr_calibration_source="GAMA_train";
  assert length(ranr_energy_prior)=6475 and length(ranr_arrival_prior)=6475;
  assert length(ranr_prior_snapshots)=1408;
  assert length(ranr_stations)=11 and sum(ranr_stations collect each.installed_port_count)=125;
  assert length(ranr_city_vehicles)=30;
  write "RANR_TEMPORAL_BINDING_PASS";
  do pause;
 }
}
experiment "temporal_configuration_binding" type:gui parent:"Run me";
