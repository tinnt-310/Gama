model ranr_prediction_benchmark
import "../ranr/Policy.gaml"
global {
    geometry shape <- rectangle(100,100);
    string probe_output <- "../../outputs/gama_ranr/probes.csv";
    string probe_identity_output <- "";
    int probe_station_begin <- 0;
    int probe_station_end <- 10;
    int probe_begin <- 0;
    int probe_end <- 4;
    init {
        assert probe_station_begin>=0 and probe_station_end<=10 and probe_station_begin<=probe_station_end;
        assert probe_begin>=0 and probe_end<=4 and probe_begin<=probe_end;
        assert file_exists(ranr_calibration_file);
        map<string,unknown> calibration <- json_file(ranr_calibration_file).contents;
        assert calibration["backend"]="GAMA" and calibration["split"]="train";
        ranr_release_fractions <- calibration["release_fractions"];
        ranr_energy_fractions <- list<float>(calibration["energy_fractions"]);
        // Match Runtime.gaml's train-prior initialization. The old fixture left
        // the energy prior and calibration source at development defaults.
        ranr_energy_prior <- list<float>(calibration["energy_samples"]);
        ranr_calibration_source <- "GAMA_train";
        ranr_arrival_probability <- float(calibration["arrival_probability"]);
        ranr_eta_factors <- calibration["eta_factors"];
        ranr_response_prior <- calibration["response_prior"];
        ranr_prior_snapshots <- calibration["prior_snapshots"];
        ranr_arrival_prior <- calibration["arrival_prior"];
        ranr_prior_rate <- float(calibration["request_rate"]);
        ranr_prior_background_rate <- float(calibration["background_rate"]);
        do ranr_index_calibration;
        list<int> station_design <- [];
        loop sid from:probe_station_begin to:probe_station_end { station_design << sid; }
        list<int> probe_design <- [];
        loop probe_index from:probe_begin to:probe_end { probe_design << probe_index; }
        string rows <- "method,station,probe,mean,p95,externality,queue_calls\n";
        loop method over: ["RANR-AW","No-P2P","No-Prediction"] {
            ranr_method <- method;
            loop sid over: station_design {
                list<map<string,unknown>> pool <- ranr_prior_snapshots where (int(each["sid"])=sid);
                assert !empty(pool);
                loop probe over: probe_design {
                    map<string,unknown> snapshot <- ranr_clone_snapshot(pool[int(probe*(length(pool)-1)/4)]);
                    snapshot["source"] <- method="No-P2P" ? "prior" : "peer";
                    snapshot["issued"] <- 100.0;
                    if probe=2 or probe=4 {
                        list<map<string,unknown>> queue <- copy(list(snapshot["queue"]));
                        loop k from: 1 to: 30 { queue << ["low"::15.0,"high"::25.0,"max_kw"::60.0,"deadline"::360.0]; }
                        snapshot["queue"] <- queue;
                    }
                    map<string,unknown> request <- ["key"::(sid*100+probe),"energy"::20.0,"max_kw"::120.0,"travel"::zero_vector(11)];
                    request["travel"] <- zero_vector(11) collect 20.0;
                    map<string,unknown> observation <- ["at"::(100.0+probe*30.0),"exposure"::[],"watermarks"::zero_vector(11) collect 100.0,"rates"::zero_vector(11) collect ranr_prior_rate];
                    if probe>=3 and method!="No-Prediction" {
                        list<map<string,unknown>> cohorts <- [];
                        loop k from:1 to:(probe=3 ? 100 : 200) { cohorts << ["key"::k,"token"::("probe_"+k),"recommended"::sid,"sender"::sid,"context"::"default","count"::1,"version"::1,"issued"::100.0,"expires"::460.0,"travel"::copy(request["travel"]),"energy"::20.0,"max_kw"::120.0]; }
                        observation["exposure"] <- cohorts;
                    }
                    map<string,unknown> estimate <- ranr_estimate(snapshot,observation,request);
                    rows <- rows+method+","+sid+","+probe+","+estimate["mean"]+","+estimate["p95"]+","+estimate["externality"]+","+ranr_queue_calls+"\n";
                }
            }
        }
        save rows to: probe_output format:"text";
        if probe_identity_output!="" {
            map<string,unknown> temporal <- ["step_seconds"::step,"coupled_physics"::ranr_coupled_physics,
                "physical_substep_seconds"::ranr_physical_substep,"prediction_physical_clock"::ranr_prediction_physical_clock,
                "decision_clock"::"world_tick","p2p_clock"::"world_tick_epoch",
                "event_clock"::(ranr_coupled_physics ? "physical_boundary" : "world_tick"),
                "incremental_externality"::ranr_incremental_externality,
                "predictor_scheduler"::(ranr_incremental_externality ? "incremental" : "legacy")];
            map<string,unknown> actual <- ["schema"::1,"temporal_profile"::temporal,"samples"::ranr_samples,
                "seed"::int(seed),"calibration_file"::ranr_calibration_file,"calibration_source"::ranr_calibration_source,
                "energy_samples_count"::length(ranr_energy_prior),"arrival_prior_count"::length(ranr_arrival_prior),
                "charge_efficiency"::charge_efficiency,"stations"::station_design,"probes"::probe_design,
                "methods"::["RANR-AW","No-P2P","No-Prediction"]];
            save actual to:probe_identity_output format:"json";
        }
        write "RANR_PREDICTION_BENCHMARK_PASS";
    }
}
experiment "ranr_prediction_benchmark" type:gui {
    float seed <- 900001.0;
    parameter "Output" var:probe_output;
    parameter "Calibration" var:ranr_calibration_file;
    parameter "Samples" var:ranr_samples;
    parameter "Actual identity output" var:probe_identity_output;
    parameter "World timestep" var:step;
    parameter "Coupled physics" var:ranr_coupled_physics;
    parameter "Physical substep" var:ranr_physical_substep;
    parameter "Physical forecast clock P01" var:ranr_prediction_physical_clock;
    parameter "Incremental externality" var:ranr_incremental_externality;
    parameter "Charge efficiency" var:charge_efficiency;
    parameter "First station" var:probe_station_begin;
    parameter "Last station" var:probe_station_end;
    parameter "First probe" var:probe_begin;
    parameter "Last probe" var:probe_end;
}
