model ranr_mc_complete_coverage
import "../ranr/Policy.gaml"

global {
    geometry shape <- rectangle(100,100);
    string variance_output <- "";
    string variance_identity_output <- "";
    bool variance_compare_cache <- true;
    init {
        ranr_exact_forecast_candidate <- true;
        assert variance_output!="" and variance_identity_output!="";
        assert file_exists(ranr_calibration_file);
        map<string,unknown> calibration <- json_file(ranr_calibration_file).contents;
        assert calibration["backend"]="GAMA" and calibration["split"]="train";
        ranr_release_fractions <- calibration["release_fractions"];
        ranr_energy_fractions <- list<float>(calibration["energy_fractions"]);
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
        string rows <- "method,station,probe,cache,samples,seed,mean,p95,externality,uncertainty,charge,workload_kwh,congestion_probability,future_calls,scenario_generations,retained_scenarios,prior_count,min_prior_draws,max_prior_draws,total_prior_draws\n";
        list<string> modes <- ["iid"];
        loop method over: ["RANR-AW","No-P2P","No-Prediction"] {
            if method!="RANR-AW" { continue; }
            ranr_method <- method;
            loop sid from:0 to:10 {
                list<map<string,unknown>> pool <- ranr_prior_snapshots where (int(each["sid"])=sid);
                assert !empty(pool);
                loop probe from:0 to:4 {
                    if !((sid=2 or sid=4 or sid=5 or sid=9) and probe=3) and !(sid=9 and probe=4) { continue; }
                    // Reuse sealed identical cases after source/input projection checks.
                    // At8192/65536 all18targeted cases exist; at131072 only one does.
                    if ranr_samples<=65536 and (sid=7 or (sid=0 and probe=2)) { continue; }
                    if ranr_samples=131072 and method="RANR-AW" and sid=7 and probe=4 { continue; }
                    map<string,unknown> snapshot <- ranr_clone_snapshot(pool[int(probe*(length(pool)-1)/4)]);
                    snapshot["source"] <- method="No-P2P" ? "prior" : "peer";
                    snapshot["issued"] <- 100.0;
                    if probe=2 or probe=4 {
                        list<map<string,unknown>> queue <- copy(list(snapshot["queue"]));
                        loop k from:1 to:30 { queue << ["low"::15.0,"high"::25.0,"max_kw"::60.0,"deadline"::360.0]; }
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
                    loop mode over:modes {
                        // Compare iid and balanced prior draws with identical future/queue draw keys.
                        // Scenario retention stays disabled in both modes.
                        ranr_scenario_cache <- [];
                        ranr_scenario_cache_key <- "";
                        ranr_reuse_scenarios <- false;
                        ranr_stratified_priors <- mode="stratified";
                        ranr_prior_sampling_diagnostics <- true;
                        int future_before <- ranr_future_calls;
                        int generations_before <- ranr_scenario_generations;
                        map<string,unknown> estimate <- ranr_estimate(snapshot,observation,request);
                        list<int> prior_counts <- estimate["prior_draw_counts"];
                        rows <- rows+method+","+sid+","+probe+","+mode+","+ranr_samples+","+int(seed)+","+
                            estimate["mean"]+","+estimate["p95"]+","+estimate["externality"]+","+estimate["uncertainty"]+","+
                            estimate["charge"]+","+estimate["workload_kwh"]+","+estimate["congestion_probability"]+","+
                            (ranr_future_calls-future_before)+","+(ranr_scenario_generations-generations_before)+","+length(ranr_scenario_cache.keys)+","+length(prior_counts)+","+(empty(prior_counts) ? 0 : min(prior_counts))+","+(empty(prior_counts) ? 0 : max(prior_counts))+","+sum(prior_counts)+"\n";
                    }
                }
            }
        }
        save rows to:variance_output format:"text";
        map<string,unknown> temporal <- ["step_seconds"::step,"coupled_physics"::ranr_coupled_physics,
            "physical_substep_seconds"::ranr_physical_substep,"prediction_physical_clock"::ranr_prediction_physical_clock,
            "decision_clock"::"world_tick","p2p_clock"::"world_tick_epoch","event_clock"::"physical_boundary",
            "incremental_externality"::ranr_incremental_externality,"predictor_scheduler"::"exact_constant_rate_fifo_candidate_v2"];
        map<string,unknown> actual <- ["schema"::1,"kind"::"exact_forecast_candidate_fixture_identity","seed"::int(seed),
            "effective_rng_seed"::(ranr_master_seed>=0.0 ? ranr_master_seed : float(seed)),"samples"::ranr_samples,
            "calibration_file"::ranr_calibration_file,"calibration_source"::ranr_calibration_source,
            "energy_samples_count"::length(ranr_energy_prior),"arrival_prior_count"::length(ranr_arrival_prior),
            "charge_efficiency"::charge_efficiency,"temporal_profile"::temporal,
            "methods"::["RANR-AW"],"case_identities"::[[2,3],[4,3],[5,3],[9,3],[9,4]],"exact_backend_enabled"::ranr_exact_forecast_candidate,
            "cache_modes"::modes,"sampling_diagnostics"::true,"scenario_retention"::false];
        save actual to:variance_identity_output format:"json";
        write "RANR_MC_COMPLETE_COVERAGE_EXECUTED";
    }
}

experiment "ranr_mc_complete_coverage" type:gui {
    float seed <- 900001.0;
    parameter "Output" var:variance_output;
    parameter "Actual identity output" var:variance_identity_output;
    parameter "Compare iid/balanced prior sampling" var:variance_compare_cache;
    parameter "Calibration" var:ranr_calibration_file;
    parameter "Samples" var:ranr_samples;
    parameter "World timestep" var:step;
    parameter "Coupled physics" var:ranr_coupled_physics;
    parameter "Physical substep" var:ranr_physical_substep;
    parameter "Physical forecast clock P01" var:ranr_prediction_physical_clock;
    parameter "Incremental externality" var:ranr_incremental_externality;
    parameter "Charge efficiency" var:charge_efficiency;
}
