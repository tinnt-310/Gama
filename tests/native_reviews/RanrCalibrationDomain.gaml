model calibration_domain_comparison
import "../../models/ranr/Math.gaml"
global {
    geometry shape <- rectangle(100,100);
    float step <- 60.0;
    string fixture_calibration <- "";
    string fixture_output <- "";
    init {
        map<string,unknown> calibration <- json_file(fixture_calibration).contents;
        list<map<string,unknown>> snapshots <- calibration["prior_snapshots"];
        list<map<string,unknown>> arrivals <- calibration["arrival_prior"];
        list<map<string,unknown>> observations <- [];
        loop case_index from:0 to:length(snapshots)+length(arrivals)-1 {
            int sid_index <- case_index<length(snapshots) ? case_index : (case_index-length(snapshots)) mod length(snapshots);
            map<string,unknown> snapshot <- snapshots[sid_index];
            list<map<string,unknown>> jobs <- [];
            loop busy over:list<map<string,unknown>>(snapshot["busy"]) {
                assert float(busy["energy"])>0.0;
                jobs << ranr_record(busy);
            }
            loop queued over:list<map<string,unknown>>(snapshot["queue"]) {
                assert float(queued["low"])>0.0 and float(queued["low"])=float(queued["high"]);
                map<string,unknown> job <- ranr_record(queued);
                job["energy"] <- float(queued["low"]); job["at"] <- 0.0;
                jobs << job;
            }
            if case_index>=length(snapshots) {
                int a <- case_index-length(snapshots);
                map<string,unknown> arrival <- arrivals[a];
                int sid <- int(snapshot["sid"]);
                float energy <- list<float>(arrival["energy_by_station"])[sid];
                assert energy>0.0;
                jobs << ["at"::list<float>(arrival["travel"])[sid],"energy"::energy,"max_kw"::float(arrival["max_kw"])];
            }
            map<string,unknown> result <- ranr_service_schedule(list<float>(snapshot["powers"]),jobs,float(snapshot["aggregate_kw"]),1e6);
            assert bool(result["cleared"]);
            observations << ["index"::case_index,"snapshot_index"::sid_index,"job_count"::length(jobs),"result"::result];
        }
        save observations to:fixture_output format:"json";
        write "RANR_CALIBRATION_DOMAIN_COMPARISON_PASS";
    }
}
experiment "calibration_domain_comparison" type:gui {
    parameter "Calibration" var:fixture_calibration;
    parameter "Output" var:fixture_output;
    parameter "Step" var:step;
}
