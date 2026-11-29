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
 int binding_expected_energy <- -1;
 int binding_expected_arrivals <- -1;
 int binding_expected_snapshots <- -1;
 int binding_expected_eta <- -1;
 string binding_identity_output <- "";
 action ranr_fleet_initialized {
  ask ev_population { battery_level <- 100.0; activity_schedule <- []; }
 }
 reflex check_temporal_binding when:cycle=1 {
  assert step=60.0 and ranr_coupled_physics and ranr_physical_substep=1.0;
  assert ranr_prediction_physical_clock;
  assert !ranr_incremental_externality;
  assert ranr_calibration_source="GAMA_train";
  // Expected sizes come from the immutable Python registration, independently
  // of Runtime's loader. No v5 population size or tautological count check.
  assert binding_expected_energy>0 and binding_expected_arrivals>0;
  assert binding_expected_snapshots>=11 and binding_expected_eta>0;
  assert length(ranr_energy_prior)=binding_expected_energy;
  assert length(ranr_arrival_prior)=binding_expected_arrivals;
  assert length(ranr_prior_snapshots)=binding_expected_snapshots;
  assert length(ranr_eta_factors)=binding_expected_eta;
  assert min(ranr_energy_prior)>0.0 and min(ranr_eta_factors)>0.0;
  list<int> station_counts <- [];
  loop sid from:0 to:10 {
   int station_count <- length(ranr_prior_snapshots where (int(each["sid"])=sid));
   assert station_count>0;
   station_counts << station_count;
  }
  loop context over:ranr_arrival_prior {
   assert int(context["issuer"])>=0 and int(context["issuer"])<11;
   assert length(list<float>(context["travel"]))=11;
   assert length(list<float>(context["energy_by_station"]))=11;
   assert float(context["energy"])>0.0 and float(context["max_kw"])>0.0;
  }
  assert length(ranr_stations)=11 and sum(ranr_stations collect each.installed_port_count)=125;
  assert length(ranr_city_vehicles)=30;
  if binding_identity_output!="" {
   save ["method"::ranr_method,"calibration_file"::ranr_calibration_file,
    "calibration_source"::ranr_calibration_source,"energy_samples"::length(ranr_energy_prior),
    "arrival_prior"::length(ranr_arrival_prior),"prior_snapshots"::length(ranr_prior_snapshots),
    "eta_factors"::length(ranr_eta_factors),"station_snapshot_counts"::station_counts,
    "energy_sum"::sum(ranr_energy_prior),"eta_sum"::sum(ranr_eta_factors),
    "arrival_energy_sum"::sum(ranr_arrival_prior collect float(each["energy"])),
    "samples"::ranr_samples,"incremental_externality"::ranr_incremental_externality]
    to:binding_identity_output format:"json";
  }
  write "RANR_TEMPORAL_BINDING_PASS";
  do pause;
 }
}
experiment "temporal_configuration_binding" type:gui parent:"Run me" {
 parameter "Expected registered energy count" var:binding_expected_energy;
 parameter "Expected registered arrival count" var:binding_expected_arrivals;
 parameter "Expected registered snapshot count" var:binding_expected_snapshots;
 parameter "Expected registered ETA count" var:binding_expected_eta;
 parameter "Binding identity output" var:binding_identity_output;
 parameter "Registered scheduler (DES must be false)" var:ranr_incremental_externality;
}
