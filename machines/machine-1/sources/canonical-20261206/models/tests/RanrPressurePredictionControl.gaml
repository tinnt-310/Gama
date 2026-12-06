model pressure_prediction_control
import "RanrPredictionBenchmark.gaml"
global {
 string fixture_output <- "";
 reflex record_prediction_control when:cycle=0 {
  save ["samples"::ranr_samples,"probe_file"::probe_output,"calibration_file"::ranr_calibration_file]
   to:fixture_output format:"json";
  write "RANR_PRESSURE_PREDICTION_CONTROL_PASS";
 }
}
experiment "pressure_prediction_control" type:gui parent:"ranr_prediction_benchmark" { parameter "fixture_output" var:fixture_output; }
