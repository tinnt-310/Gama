model vinfast_paired_service_replay
import "../../models/ranr/Math.gaml"
global {
 string replay_input <- "";
 string replay_output <- "";
 init {
  map<string,unknown> specification <- json_file(replay_input).contents;
  list<map<string,unknown>> operations <- specification["operations"];
  map<string,unknown> waits <- []; map<string,unknown> statuses <- [];
  float finished <- 0.0;
  charge_efficiency <- float(specification["charge_efficiency"]);
  ranr_taper_soc <- list<float>(specification["taper_soc"]); ranr_taper_factors <- list<float>(specification["taper_factors"]);
  loop station over:list<map<string,unknown>>(specification["stations"]) {
   int sid <- int(station["index"]);
   list<map<string,unknown>> jobs <- [];
   loop item over:operations where (each["operation"]="arrival" and int(each["station_index"])=sid) {
    float cancel_at <- 1e100;
    loop cancellation over:operations where (each["operation"]="cancel" and each["identity"]=item["identity"]) { cancel_at <- min(cancel_at,float(cancellation["at"])); }
    jobs << ["id"::string(item["identity"]),"at"::float(item["at"]),"energy"::float(item["energy"]),"max_kw"::float(item["max_kw"]),"capacity"::float(item["capacity"]),"soc"::float(item["soc"]),"service_until"::cancel_at];
   }
   if string(specification["charging_system_mode"])="mobile_robot" {
    map<string,unknown> config <- station["robot_config"];
    map<string,unknown> state <- ranr_robot_engine(["action"::"initialize","config"::config]);
    list<map<string,unknown>> arrivals <- [];
    loop job over:jobs {
     map<string,unknown> copy_job <- ranr_record(job); copy_job["at"] <- float(job["at"])*60.0; copy_job["stop"] <- float(job["service_until"])*60.0;
     arrivals << copy_job;
    }
    state <- ranr_robot_engine(["state"::state,"jobs"::arrivals,"until"::60000000.0]);
    loop job over:list<map<string,unknown>>(state["jobs"]) {
     float end_at <- float(job["finish"])>=0.0 ? float(job["finish"]) : float(state["clock"]);
     float service_at <- float(job["start"])>=0.0 ? float(job["start"]) : end_at;
     waits[string(job["id"])] <- max(0.0,(service_at-float(job["at"]))/60.0);
     statuses[string(job["id"])] <- string(job["status"]);
     finished <- max(finished,end_at/60.0);
    }
   } else {
    map<string,unknown> result <- ranr_service_schedule_clock(list<float>(station["powers"]),jobs,float(station["aggregate_kw"]),1e6,true);
    assert bool(result["cleared"]);
    list<float> actual_waits <- result["waits"]; list<float> actual_finishes <- result["finishes"];
    loop j from:0 to:length(jobs)-1 {
     if empty(jobs) { break; }
     string id <- string(jobs[j]["id"]); waits[id] <- actual_waits[j]; statuses[id] <- "terminal";
     finished <- max(finished,actual_finishes[j]);
    }
   }
  }
  save ["waits"::waits,"statuses"::statuses,"finished_min"::finished,"input_identity"::specification["input_identity"]] to:replay_output format:"json";
  write "RANR_PAIRED_PHYSICAL_REPLAY_PASS jobs="+length(waits); do pause;
 }
}
experiment "paired_physical_replay" type:gui {
 parameter "Physical replay input" var:replay_input;
 parameter "Physical replay output" var:replay_output;
}
