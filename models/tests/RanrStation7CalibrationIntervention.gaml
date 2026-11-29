// One frozen recommendation-time information set; calibration intervention only.
model station7_calibration_intervention
import "../ranr/Policy.gaml"
global {
    geometry shape <- rectangle(100,100);
    float step <- 60.0;
    bool ranr_prediction_physical_clock <- true;
    string frozen_input <- "";
    string diagnostic_output <- "";
    init {
        map<string,unknown> calibration <- json_file(ranr_calibration_file).contents;
        assert calibration["backend"]="GAMA" and calibration["split"]="train";
        // Preserve the original W03 frozen diagnostic's loading semantics.
        // Do not silently replace it with a production calibration acceptance.
        ranr_release_fractions <- calibration["release_fractions"];
        ranr_energy_fractions <- calibration["energy_fractions"];
        ranr_arrival_probability <- float(calibration["arrival_probability"]);
        ranr_eta_factors <- calibration["eta_factors"];
        ranr_response_prior <- calibration["response_prior"];
        ranr_prior_snapshots <- calibration["prior_snapshots"];
        ranr_arrival_prior <- calibration["arrival_prior"];
        ranr_prior_rate <- float(calibration["request_rate"]);
        ranr_prior_background_rate <- float(calibration["background_rate"]);
        do ranr_index_calibration;
        ranr_warmup <- 10.0; ranr_measure <- 180.0; ranr_deadline <- 360.0;
        ranr_method <- "RANR-AW"; ranr_master_seed <- 21003.0; ranr_samples <- 8192;
        map<string,unknown> witness <- json_file(frozen_input).contents;
        assert witness["request_id"]="ranr_177" and float(witness["at"])=17.0;
        map<string,unknown> observation <- ranr_record(witness["observation"]);
        map<string,unknown> request <- witness["request"];
        list<map<string,unknown>> snapshots <- observation["snapshots"];
        map<string,unknown> estimate <- ranr_estimate(snapshots[8],observation,request);
        map<string,unknown> result <- ["kind"::"frozen_station7_calibration_intervention",
            "request_id"::"ranr_177","snapshot_at"::17.0,"sid"::8,"seed"::21003,"samples"::8192,
            "calibration_file"::ranr_calibration_file,"step_seconds"::step,
            "prediction_physical_clock"::ranr_prediction_physical_clock,
            "warmup_minutes"::ranr_warmup,"measure_minutes"::ranr_measure,"deadline_minutes"::ranr_deadline,
            "estimate"::estimate,"production_change"::false,"predictive_acceptance"::false];
        save to_json(result) to:diagnostic_output format:"text";
        write "RANR_STATION7_CALIBRATION_INTERVENTION_EXECUTED";
    }
}
experiment "station7_calibration_intervention" type:gui {
    float seed <- 21003.0;
    parameter "Calibration" var:ranr_calibration_file;
    parameter "Frozen input" var:frozen_input;
    parameter "Diagnostic output" var:diagnostic_output;
}
