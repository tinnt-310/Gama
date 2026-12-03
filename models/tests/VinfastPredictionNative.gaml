model vinfast_prediction_native
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(200,100);
 bool ranr_development <- true;
 string fixture_output <- "";
 init {
  ranr_done <- true; ranr_samples <- 4; ranr_master_seed <- 779.0;
  ranr_prior_rate <- 0.0; ranr_prior_background_rate <- 0.0;
  create charging_station number:1 {
   name <- "cs_1"; ranr_sid <- 0; port_60 <- 1; do ranr_index_ports;
   if charging_system_mode="mobile_robot" {
    do ranr_initialize_robots;
    robot_config["robots"] <- 1; robot_config["parking"] <- 2;
    robot_state <- world.ranr_robot_engine(["action"::"initialize","config"::robot_config]);
    robot_state <- world.ranr_robot_engine(["state"::robot_state,"jobs"::[["id"::"existing","at"::0.0,"energy"::1.0,"max_kw"::24.0,"capacity"::18.64]],"until"::0.0]);
   }
   do ranr_capture(0.0);
  }
  map<string,unknown> snapshot <- charging_station[0].ranr_local_snapshot;
  map<string,unknown> observation <- ["at"::0.0,"snapshots"::[snapshot],"watermarks"::[0.0],"rates"::[0.0],"exposure"::[],"resolutions"::[]];
  map<string,unknown> request <- ["key"::123,"at"::0.0,"issuer"::0,"origin"::0,"energy"::1.0,"capacity"::18.64,"soc"::50.0,"max_kw"::24.0,"travel"::[0.0],"context"::"private"];
  list<map<string,unknown>> results <- [];
  loop method over:["RANR-AW","No-P2P","No-Prediction","Fixed-Weights"] {
   ranr_method <- method;
   map<string,unknown> prediction <- ranr_estimate(snapshot,observation,request);
   float expected <- charging_system_mode="mobile_robot" ? (70.0+3600.0/(0.9*24.0)+30.0+6.0+30.0)/60.0 : 0.0;
   assert abs(float(prediction["mean"])-expected)<1e-7;
   assert abs(float(prediction["p95"])-expected)<1e-7;
   assert abs(float(prediction["externality"]))<1e-7;
   results << ["method"::method,"prediction"::prediction];
  }
  if charging_system_mode="mobile_robot" {
   assert float(charging_station[0].robot_state["clock"])=0.0;
   assert length(list<map<string,unknown>>(charging_station[0].robot_state["jobs"]))=1;
  }
  save ["mode"::charging_system_mode,"results"::results] to:fixture_output format:"json";
  write "VINFAST_NATIVE_PREDICTION_PASS"; do pause;
 }
}
experiment "vinfast_prediction_native" type:gui {
 parameter "charging_system_mode" var:charging_system_mode;
 parameter "fixture_output" var:fixture_output;
}
