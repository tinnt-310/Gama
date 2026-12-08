model pressure_calibration_binding
import "../../tests/native_reviews/RanrCalibrationBinding.gaml"
global {
 string fixture_output <- "";
 bool ranr_coupled_physics <- true;
 reflex record_pressure_binding when:cycle=3 {
  save ["method"::ranr_method,"calibration_source"::ranr_calibration_source,
   "calibration_file"::ranr_calibration_file,"snapshots"::length(ranr_prior_snapshots),
   "arrivals"::length(ranr_arrival_prior),"energy_prior"::length(ranr_energy_prior),
   "stations"::length(ranr_stations),"ports"::sum(ranr_stations collect each.installed_port_count)]
   to:fixture_output format:"json";
  write "RANR_PRESSURE_CALIBRATION_BINDING_PASS";
 }
}
experiment "pressure_calibration_binding" type:gui parent:"calibration_binding" { parameter "fixture_output" var:fixture_output; }
