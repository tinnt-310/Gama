model ranr_math
import "../Mobility.gaml"
import "RobotEngine.gaml"

global {
    float ranr_route_metres(path route,intersection origin,intersection target) {
        if origin=nil or target=nil { return -1.0; }
        if origin=target { return 0.0; }
        // GAMA1.9.3 can return a non-nil path with zero edges for an
        // unreachable directed destination. It is not a zero-length trip.
        if route=nil or empty(route.edges) { return -1.0; }
        return sum(route.edges collect road(each).shape.perimeter);
    }
    bool ranr_show_roads <- true;
    bool ranr_show_vehicles <- true;
    bool ranr_show_evs <- true;
    bool ranr_show_taxis <- true;
    bool ranr_show_stations <- true;
    bool ranr_show_robots <- true;
    bool ranr_show_parking <- true;
    bool ranr_show_docks <- true;
    bool ranr_show_labels <- true;
    int ranr_dashboard_robots <- 0;
    int ranr_dashboard_idle <- 0;
    int ranr_dashboard_busy <- 0;
    int ranr_dashboard_recharging <- 0;
    int ranr_dashboard_docks <- 0;
    int ranr_dashboard_parking <- 0;
    int ranr_driver_followed <- 0;
    int ranr_driver_alternative <- 0;
    int ranr_driver_refused <- 0;
    int ranr_driver_deferred <- 0;
    float ranr_dashboard_wait <- 0.0;
    float ranr_dashboard_service <- 0.0;
    float ranr_dashboard_delivered <- 0.0;
    float ranr_dashboard_wait_sum <- 0.0;
    float ranr_dashboard_service_sum <- 0.0;
    int ranr_dashboard_completed <- 0;
    bool ranr_managed_session <- false;
    string ranr_experiment_kind <- "manual";
    string ranr_data_split <- "development";
    string ranr_project_prefix <- file_exists("../configs/gama/environment.json") ? "../" : "../../";
    string ranr_output_root <- ranr_project_prefix + "outputs/gama_ranr";
    string ranr_session_status <- "Not started";
    string ranr_recommendation_method <- "";
    float ranr_robot_capacity_kwh <- 200.0;
    float ranr_robot_ev_power_kw <- 66.67;
    float ranr_robot_dock_power_kw <- 120.0;
    float ranr_robot_speed_mps <- 0.5;
    float ranr_robot_initial_soc <- 1.0;
    float ranr_robot_reserve_soc <- 0.1;
    float ranr_robot_recharge_target_soc <- 1.0;
    float ranr_charging_trigger_soc <- -1.0;
    float ranr_charging_target_soc <- -1.0;
    float ranr_snapshot_interval_minutes <- 5.0;

    string ranr_effective_method -> ranr_recommendation_method!="" ? ranr_recommendation_method : (ranr_calibrating ? (ranr_collection_policy="shortest_path" ? "Shortest Path" : "Original/Legacy") : ranr_method);
    bool ranr_baseline -> ranr_effective_method in ["Shortest Path","Original/Legacy"];
    map<string,unknown> ranr_extra_settings {
        return ["robot_registry_file"::ranr_robot_registry_file,"recommendation_method"::ranr_effective_method,"robot_capacity_kwh"::ranr_robot_capacity_kwh,"robot_ev_power_kw"::ranr_robot_ev_power_kw,"robot_dock_power_kw"::ranr_robot_dock_power_kw,"robot_speed_mps"::ranr_robot_speed_mps,"robot_initial_soc"::ranr_robot_initial_soc,"robot_reserve_soc"::ranr_robot_reserve_soc,"robot_recharge_target_soc"::ranr_robot_recharge_target_soc,"charging_trigger_soc"::ranr_charging_trigger_soc,"charging_target_soc"::ranr_charging_target_soc,"snapshot_interval_minutes"::ranr_snapshot_interval_minutes];
    }
    bool ranr_enabled <- true;
    // Pure standalone GAML execution; native Java plugin is not required.
    bool ranr_compiled_scheduler <- false;
    bool ranr_compiled_future <- false;
    bool ranr_compiled_estimate <- false;
    // Opt-in research hypothesis only; default preserves registered forecasts.
    bool ranr_prediction_physical_clock <- false;
    // Experimental shared-prefix queue DES; default preserves the registered kernel.
    bool ranr_incremental_externality <- false;
    float charge_efficiency <- 0.9;
    list<float> zero_vector(int count) { list<float> result <- []; if count>0 { loop k from:0 to:count-1 { result << 0.0; } } return result; }
    string ranr_method <- "RANR-AW";
    map<string,unknown> ranr_environment <- json_file(ranr_project_prefix+"configs/gama/environment.json").contents;
    map<string,unknown> ranr_fleet_config <- json_file(ranr_project_prefix+"configs/gama/vinfast_fleet.json").contents;
    string ranr_robot_registry_file <- "";
    map<string,unknown> ranr_robot_registry <- json_file(ranr_robot_registry_file!="" ? ranr_robot_registry_file : ranr_project_prefix+"configs/gama/mobile_robots.json").contents;
    string charging_system_mode <- "fixed_station";
    string ranr_episode_mode <- "";
    string ranr_environment_version <- string(ranr_environment["environment_version"]);
    bool have_rush <- true;
    float rush_extra_percent <- float(ranr_environment["rush_extra_percent"]);
    int cars <- int(ranr_environment["cars"]);
    int elecars -> privates+taxis;
    int taxis <- int(ranr_environment["electric_taxis"]);
    int privates <- int(ranr_environment["private_evs"]);
    string ranr_case <- "normal";
    string ranr_run_id <- "gui";
    string ranr_output <- ranr_project_prefix + "outputs/gama_ranr/gui";
    string ranr_parameter_file <- "";
    string ranr_calibration_file <- "";
    bool ranr_development <- false;
    bool ranr_calibrating <- false;
    bool ranr_trace <- true;
    bool ranr_render <- true;
    bool ranr_gui_preview <- false;
    bool ranr_gui_preview_active <- false;
    string ranr_error <- "";
    int ranr_samples <- 32;
    float ranr_warmup <- 360.0;
    float ranr_measure <- 360.0;
    float ranr_deadline <- 360.0;
    float ranr_horizon <- 120.0;
    float ranr_ttl <- 180.0;
    string ranr_observation_version <- "station-observation-5";
    string ranr_objective_version <- "intent-service-5";
    float ranr_temperature <- float(ranr_environment["temperature"]);
    float ranr_safety_soc <- float(ranr_environment["safety_soc_reserve"]);
    float ranr_min_send <- float(ranr_environment["min_send_seconds"])/60.0;
    float ranr_event_workload <- float(ranr_environment["event_workload_minutes"]);
    int ranr_event_exposure <- int(ranr_environment["event_exposure_count"]);
    string ranr_objective_config_hash <- string(ranr_environment["objective_config_hash"]);
    float ranr_energy_tolerance <- 1e-6;
    list<float> ranr_taper_soc <- list<float>(ranr_environment["taper_soc"]);
    list<float> ranr_taper_factors <- list<float>(ranr_environment["taper_factors"]);
    string ranr_station_events_file <- "";
    float ranr_duplicate_probability <- 0.0;
    float ranr_partition_begin <- -1.0;
    float ranr_partition_end <- -1.0;
    string ranr_behavior_case <- "moderate";
    string ranr_stabilization <- "off";
    float ranr_smoothing_alpha <- 0.5;
    float ranr_hysteresis_minutes <- 1.0;
    map<string,map<string,unknown>> ranr_response_prior <- [];
    list<float> ranr_policy_latencies <- [];
    map<string,float> ranr_prediction_diagnostics <- [];

    float ranr_ev_speed <- 30.0;
    float ranr_car_speed <- 50.0;
    float ranr_assumed_compliance <- 0.6;
    float ranr_assumed_defer <- 0.05;
    float ranr_arrival_probability <- 1.0;
    float ranr_arrival_lookback <- 0.0; // Empirical arrival support, independent of service deadline.
    float ranr_prior_background_rate <- 0.015;
    float ranr_prior_rate <- 0.06; // Per station/minute; official runs replace with GAMA train calibration.
    bool ranr_collect_gui <- false;
    string ranr_collection_policy <- "legacy_randomized";
    string ranr_road_direction_policy <- "osm_oneway";
    int ranr_shortest_feasible(list<float> distances,list<float> feasible_travel) {
        assert length(distances)=length(feasible_travel);
        if empty(distances) { return -1; }
        int selected <- -1; float best <- 1e100;
        loop sid from:0 to:length(distances)-1 {
            if feasible_travel[sid]>=0.0 and distances[sid]>=0.0 and distances[sid]<best {
                selected <- sid; best <- distances[sid];
            }
        }
        return selected;
    }
    int ranr_direction_from_tags(string tags) {
        if '"oneway"=>"-1"' in tags { return -1; }
        if '"oneway"=>"no"' in tags or '"oneway"=>"0"' in tags or '"oneway"=>"false"' in tags { return 0; }
        if '"oneway"=>"yes"' in tags or '"oneway"=>"1"' in tags or '"oneway"=>"true"' in tags or '"junction"=>"roundabout"' in tags { return 1; }
        // Missing/truncated direction tags are explicitly treated as bidirectional.
        return 0;
    }
    int ranr_collection_seed <- 800001;
    string ranr_collection_status <- "Not collected";
    float ranr_true_compliance <- 0.8;
    float ranr_true_defer <- 0.05;
    float ranr_true_decline <- 0.0;
    float ranr_abandon_after <- -1.0;
    float ranr_delay <- 0.5;
    float ranr_loss <- 0.0;
    float ranr_snapshot_width <- 5.0;
    float ranr_energy_width <- 5.0;
    float ranr_broadcast_period <- float(ranr_environment["broadcast_minutes"]);
    list<float> ranr_parameters <- [];
    map<string,unknown> ranr_loaded_model <- [];
    bool ranr_candidate_loaded <- false;
    list<float> ranr_scales <- list<float>(ranr_environment["cost_scales"]);
    list<float> ranr_release_fractions <- [0.5];
    list<float> ranr_energy_fractions <- [0.5];
    list<float> ranr_energy_prior <- [20.0];
    list<float> ranr_eta_factors <- [1.0];
    list<float> ranr_sorted_eta <- [1.0];
    list<map<string,unknown>> ranr_prior_snapshots <- [];
    bool ranr_reuse_scenarios <- true;
    string ranr_scenario_cache_key <- "";
    map<int,list<map<string,unknown>>> ranr_scenario_cache <- [];
    map<int,float> ranr_prior_load_by_sid <- [];
    int ranr_scenario_generations <- 0;
    map<int,list<map<string,unknown>>> ranr_contexts_by_issuer <- [];
    map<int,list<map<string,unknown>>> ranr_priors_by_sid <- [];
    list<map<string,unknown>> ranr_arrival_prior <- []; // Train-only public origin-conditioned routing contexts.
    string ranr_calibration_source <- "development";
    list<map<string,unknown>> ranr_terminal_events <- [];
    float ranr_master_seed <- -1.0;
    int ranr_queue_calls <- 0;
    int ranr_future_calls <- 0;
    float ranr_prediction_ms <- 0.0;
    float ranr_externality_ms <- 0.0;
    float ranr_paired_schedule_ms <- 0.0;
    float ranr_route_ms <- 0.0;
    float ranr_movement_ms <- 0.0;
    float ranr_busy_port_minutes <- 0.0;
    float ranr_policy_ms <- 0.0;
    float ranr_information_ms <- 0.0;
    int ranr_route_hits <- 0;
    string ranr_gui_bridge(string operation) {
        // Standalone GAMA 1.9.3 session, manifest, and artifact validation (no Python/.venv required).
        if operation = "session_prepare" or operation = "prepare" {
            string req_path <- ranr_output + "/session_request.json";
            string manifest_path <- ranr_output + "/manifest.json";
            if file_exists(manifest_path) {
                string msg <- "SESSION REJECTED: Output identity already exists; choose a new run";
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            if !(ranr_experiment_kind in ["manual","preview","collection","scientific_evaluation"]) {
                string msg <- "SESSION REJECTED: Unknown session kind: " + ranr_experiment_kind;
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            if ranr_experiment_kind = "collection" and !ranr_calibrating {
                string msg <- "SESSION REJECTED: Collection requires calibrating=true";
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            if ranr_experiment_kind = "collection" and ranr_data_split != "train" {
                string msg <- "SESSION REJECTED: Collection must be train-only";
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            if !(ranr_data_split in ["train","development"]) {
                string msg <- "SESSION REJECTED: Held-out execution is not enabled in standalone GUI";
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            if ranr_experiment_kind = "scientific_evaluation" and (ranr_development or ranr_baseline) {
                string msg <- "SESSION REJECTED: Scientific evaluation requires trained research artifacts; use Run me for development or baselines";
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            if !ranr_baseline and !ranr_development {
                string param_path <- ranr_parameter_file;
                if param_path = "" {
                    string published <- "../outputs/gama_ranr/models/" + charging_system_mode + "/" + ranr_method + "/parameters.json";
                    if file_exists(published) { param_path <- published; }
                }
                if param_path = "" or !file_exists(param_path) {
                    string msg <- "SESSION REJECTED: Trained parameters required for " + ranr_effective_method + "; select Shortest Path/Original/Legacy or supply a valid parameters file";
                    save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                    return msg;
                }
            }
            if ranr_calibration_file != "" {
                if !file_exists(ranr_calibration_file) {
                    string msg <- "SESSION REJECTED: Calibration file not found: " + ranr_calibration_file;
                    save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                    return msg;
                }
                map<string,unknown> cal <- json_file(ranr_calibration_file).contents;
                if string(cal["charging_system_mode"]) != charging_system_mode or string(cal["fleet_identity"]) != string(ranr_fleet_config["identity"]) {
                    string msg <- "SESSION REJECTED: Calibration infrastructure/fleet identity mismatch";
                    save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                    return msg;
                }
                if string(cal["environment_version"]) != ranr_environment_version or string(cal["objective_version"]) != ranr_objective_version or string(cal["objective_config_hash"]) != ranr_objective_config_hash {
                    string msg <- "SESSION REJECTED: Calibration environment/objective mismatch";
                    save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                    return msg;
                }
            }
            if ranr_robot_registry_file != "" and !file_exists(ranr_robot_registry_file) {
                string msg <- "SESSION REJECTED: Robot registry file not found: " + ranr_robot_registry_file;
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            map<string,unknown> req_cfg <- [];
            if file_exists(req_path) {
                map<string,unknown> req_doc <- json_file(req_path).contents;
                if "configuration" in req_doc.keys and req_doc["configuration"] != nil {
                    req_cfg <- req_doc["configuration"];
                }
            }
            map<string,unknown> manifest <- [
                "schema"::"standalone-session-manifest-v1",
                "status"::"running",
                "backend"::"GAMA",
                "origin"::"GAMA_GUI_STANDALONE",
                "execution_mode"::"standalone_gaml_1.9.3",
                "run_id"::ranr_run_id,
                "experiment_kind"::ranr_experiment_kind,
                "data_split"::ranr_data_split,
                "effective_recommendation_method"::ranr_effective_method,
                "charging_system_mode"::charging_system_mode,
                "seed"::int(seed),
                "started_at_ms"::machine_time,
                "config"::req_cfg,
                "simulation_completed"::false,
                "internal_checks_passed"::false,
                "dataset_verified"::false,
                "verification_scope"::"PARTIAL_STANDALONE_NO_CRYPTO_HASH",
                "calibration_acceptance"::false,
                "scientific_acceptance"::false
            ];
            save manifest to: manifest_path format: "json";
            string ok_msg <- operation = "prepare" ? "COLLECTION REGISTERED: Play to collect the full episode." : "SESSION REGISTERED";
            save ["status"::"ok","message"::ok_msg] to: ranr_output + "/bridge_status.json" format: "json";
            return ok_msg;
        }
        if operation = "session_configure" {
            string manifest_path <- ranr_output + "/manifest.json";
            string cfg_path <- ranr_output + "/configuration.json";
            if !file_exists(manifest_path) or !file_exists(cfg_path) {
                string msg <- "SESSION REJECTED: Missing manifest or configuration.json";
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            map<string,unknown> manifest <- json_file(manifest_path).contents;
            map<string,unknown> actual <- json_file(cfg_path).contents;
            if string(actual["run_id"]) != string(manifest["run_id"]) or string(actual["charging_system_mode"]) != charging_system_mode {
                string msg <- "SESSION REJECTED: Configuration identity mismatch";
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            manifest["configuration_verified"] <- true;
            save manifest to: manifest_path format: "json";
            string ok_msg <- "SESSION CONFIGURATION VERIFIED";
            save ["status"::"ok","message"::ok_msg] to: ranr_output + "/bridge_status.json" format: "json";
            return ok_msg;
        }
        if operation = "session_complete" or operation = "complete" {
            string manifest_path <- ranr_output + "/manifest.json";
            string comp_path <- ranr_output + "/completion.json";
            string met_path <- ranr_output + "/metrics.json";
            if !file_exists(comp_path) or !file_exists(met_path) {
                string msg <- "SESSION REJECTED: Missing completion.json or metrics.json";
                save ["status"::"error","message"::msg] to: ranr_output + "/bridge_status.json" format: "json";
                return msg;
            }
            map<string,unknown> comp <- json_file(comp_path).contents;
            map<string,unknown> met <- json_file(met_path).contents;
            bool internal_ok <- string(comp["status"]) = "complete" and string(comp["run_id"]) = ranr_run_id and string(met["run_id"]) = ranr_run_id and float(comp["finished_min"]) + 1e-8 >= ranr_warmup + ranr_measure + ranr_deadline;
            map<string,unknown> manifest <- file_exists(manifest_path) ? ranr_record(json_file(manifest_path).contents) : ranr_record(["run_id"::ranr_run_id]);
            manifest["status"] <- internal_ok ? "complete" : "verification_failed";
            manifest["finished_at_ms"] <- machine_time;
            manifest["simulation_completed"] <- true;
            manifest["internal_checks_passed"] <- internal_ok;
            manifest["dataset_verified"] <- false;
            manifest["verification_scope"] <- "PARTIAL_STANDALONE_NO_CRYPTO_HASH";
            manifest["verification_note"] <- "Standalone GAMA 1.9.3 completed internal ledger and horizon checks; full cryptographic SHA-256 dataset verification requires the offline research verifier.";
            manifest["calibration_acceptance"] <- false;
            manifest["scientific_acceptance"] <- false;
            save manifest to: manifest_path format: "json";
            string ok_msg <- internal_ok ? (operation = "complete" ? "COLLECTION COMPLETE (standalone internal checks passed; offline cryptographic verification pending)" : "SESSION COMPLETE") : "SESSION REJECTED: Internal completion check failed";
            save ["status"::(internal_ok ? "ok" : "error"),"message"::ok_msg] to: ranr_output + "/bridge_status.json" format: "json";
            return ok_msg;
        }
        if operation = "model" {
            if !file_exists(ranr_parameter_file) { return "MODEL INVALID: file not found"; }
            map<string,unknown> mdl <- json_file(ranr_parameter_file).contents;
            if !bool(mdl["training_completed"]) or string(mdl["profile"]) != "research" {
                return "MODEL INVALID: Official runs require completed GAMA research training";
            }
            if !("config" in mdl.keys) or !(mdl["config"] is map) {
                return "MODEL INVALID: Missing locked model config";
            }
            map<string,unknown> mcfg <- mdl["config"];
            if bool(mcfg["development"]) or bool(mcfg["calibrating"]) {
                return "MODEL INVALID: Published models require completed research training";
            }
            return "MODEL VALID (standalone metadata checked; cryptographic source hash unverified)";
        }
        if operation = "candidate" {
            string manifest_path <- ranr_output + "/manifest.json";
            string cand_path <- ranr_output + "/candidate.json";
            if !file_exists(manifest_path) or !file_exists(cand_path) {
                return "CANDIDATE INVALID: Missing manifest.json or candidate.json";
            }
            map<string,unknown> cand <- json_file(cand_path).contents;
            if string(cand["schema"]) != "gama-ranr-v4" or string(cand["environment_version"]) != ranr_environment_version or string(cand["method"]) != ranr_method {
                return "CANDIDATE INVALID: Schema/environment/method mismatch";
            }
            return "CANDIDATE VALID";
        }
        if operation = "session_build" or operation = "build" {
            return "CALIBRATION NOT READY: Building verified multi-seed calibration.json with SHA-256 provenance requires the offline research verifier after collecting seeds 800001, 800002, and 800003.";
        }
        return "UNKNOWN BRIDGE OPERATION: " + operation;
    }
    action ranr_load_candidate {
        if ranr_candidate_loaded { return nil; }
        if ranr_baseline { ranr_parameters <- zero_vector(ranr_method="Fixed-Weights" ? 4 : 20); ranr_candidate_loaded <- true; return nil; }
        if ranr_parameter_file="" and !ranr_development {
            string published <- "../outputs/gama_ranr/models/"+charging_system_mode+"/"+ranr_method+"/parameters.json";
            if file_exists(published) { ranr_parameter_file <- published; }
        }
        if ranr_parameter_file="" {
            if !ranr_development { ranr_error <- "Trained GAMA parameters required; enable Development mode explicitly for fixtures"; return nil; }
            ranr_parameters <- zero_vector(ranr_method="Fixed-Weights" ? 4 : 20);
        } else {
            if !file_exists(ranr_parameter_file) { ranr_error <- "Parameter file does not exist: "+ranr_parameter_file; return nil; }
            ranr_loaded_model <- json_file(ranr_parameter_file).contents;
            if !(ranr_loaded_model["schema"]="gama-ranr-v4" and ranr_loaded_model["backend"]="GAMA" and ranr_loaded_model["method"]=ranr_method) {
                ranr_error <- "Parameter schema/backend/method mismatch"; return nil;
            }
            if string(ranr_loaded_model["objective_config_hash"])!=ranr_objective_config_hash or string(ranr_loaded_model["objective_version"])!=ranr_objective_version { ranr_error <- "Objective specification mismatch"; return nil; }
            if string(ranr_loaded_model["environment_version"])!=ranr_environment_version { ranr_error <- "Model environment version mismatch; recalibrate and retrain"; return nil; }
            list<string> features <- ranr_loaded_model["features"];
            if features!=["T_travel_charge","W_mean","W_P95","H","U"] { ranr_error <- "Parameter feature order mismatch"; return nil; }
            if list<string>(ranr_loaded_model["state_features"])!=["bias","load","burst","exposure_uncertainty","age"] { ranr_error <- "Parameter state feature order mismatch"; return nil; }
            if !ranr_development and !bool(ranr_loaded_model["training_completed"]) {
                string validation <- ranr_gui_bridge("candidate");
                if !("CANDIDATE VALID" in validation) { ranr_error <- "Untrained vector requires a registered GAMA evaluation: "+validation; return nil; }
            }
            ranr_parameters <- ranr_loaded_model["parameters"];
            if bool(ranr_loaded_model["training_completed"]) {
                string validation <- ranr_gui_bridge("model");
                if !("MODEL VALID" in validation) { ranr_error <- validation; return nil; }
            }
            // Trained models must match the selected physical environment, never overwrite it.
            if bool(ranr_loaded_model["training_completed"]) {
                map<string,unknown> config <- ranr_loaded_model["config"];
                if string(config["charging_system_mode"])!=charging_system_mode or string(config["fleet_identity"])!=string(ranr_fleet_config["identity"]) { ranr_error <- "Model infrastructure/fleet mismatch"; return nil; }
                if int(config["background_cars"])!=cars or int(config["private_evs"])!=privates or int(config["electric_taxis"])!=taxis or
                   float(config["initial_hour"])!=initial_hour or float(config["step_seconds"])!=step or
                   float(config["rush_extra_percent"])!=rush_extra_percent or bool(config["rush_enabled"])!=have_rush or
                   float(config["ev_speed_kmh"])!=ranr_ev_speed or float(config["car_speed_kmh"])!=ranr_car_speed or
                   float(config["temperature"])!=ranr_temperature or float(config["p2p_interval"])!=ranr_broadcast_period or float(config["min_send_seconds"])/60.0!=ranr_min_send or
                   string(config["stabilization"])!=ranr_stabilization or string(config["behavior_case"])!=ranr_behavior_case or
                   int(config["samples"])!=ranr_samples or float(config["deadline_minutes"])!=ranr_deadline {
                    ranr_error <- "Selected configuration differs from trained model"; return nil;
                }
                if ranr_calibration_file!="" and ranr_calibration_file!=string(config["calibration"]) { ranr_error <- "Use the calibration file locked in the model"; return nil; }
                ranr_calibration_file <- string(config["calibration"]);
            }
        }
        if length(ranr_parameters)!=(ranr_method="Fixed-Weights" ? 4 : 20) { ranr_error <- "Invalid dimensions: adaptive methods need 20, Fixed-Weights needs 4"; return nil; }
        loop value over: ranr_parameters { if !(value=value and abs(value)<1e100) { ranr_error <- "Nonfinite parameters"; return nil; } }
        ranr_candidate_loaded <- true;
    }
    // Stable keyed draws. Park-Miller hashing uses products <2^53 (exact doubles).
    // Domains and all keys are explicit; no built-in shared RNG is consumed.
    float ranr_uniform(int domain, int entity, int draw) {
        return keyed_uniform(ranr_master_seed>=0.0 ? ranr_master_seed : float(seed),domain,entity,draw);
    }
    // GAMA 1.9.3 map literals infer a content type; fresh dictionaries prevent
    // later string/count updates from being coerced into character/number lists.
    map<string,unknown> ranr_record(map<string,unknown> input) {
        map<string,unknown> result <- [];
        loop key over: input.keys { result[key] <- input[key]; }
        return result;
    }
    map<string,unknown> ranr_clone_snapshot(map<string,unknown> input) {
        map<string,unknown> result <- ranr_record(input);
        result["powers"] <- copy(input["powers"]);
        result["release_lo"] <- copy(input["release_lo"]);
        result["release_hi"] <- copy(input["release_hi"]);
        if "connectors" in input.keys { result["connectors"] <- copy(input["connectors"]); }
        list<map<string,unknown>> queue <- [];
        list<map<string,unknown>> source <- input["queue"];
        loop job over: source { queue << ranr_record(job); }
        result["queue"] <- queue;
        if "busy" in input.keys {
            list<map<string,unknown>> busy <- [];
            loop job over:list<map<string,unknown>>(input["busy"]) { busy << ranr_record(job); }
            result["busy"] <- busy;
        }
        return result;
    }
    map<string,unknown> ranr_clone_packet(map<string,unknown> input) {
        map<string,unknown> result <- ranr_record(input);
        map<string,unknown> snapshot <- input["snapshot"];
        result["snapshot"] <- ranr_clone_snapshot(snapshot);
        list<map<string,unknown>> cohorts <- [];
        list<map<string,unknown>> source <- input["exposure"];
        loop value over: source {
            map<string,unknown> cohort <- ranr_record(value); cohort["travel"] <- copy(value["travel"]); if "energy_by_station" in value.keys { cohort["energy_by_station"] <- copy(value["energy_by_station"]); } cohorts << cohort;
        }
        result["exposure"] <- cohorts;
        if "resolutions" in input.keys {
            list<map<string,unknown>> resolutions <- [];
            loop resolution over:list<map<string,unknown>>(input["resolutions"]) { resolutions << ranr_record(resolution); }
            result["resolutions"] <- resolutions;
        }
        return result;
    }
    action ranr_index_calibration {
        ranr_sorted_eta <- ranr_eta_factors sort_by each;
        float longest <- 0.0;
        loop context over:ranr_arrival_prior { longest <- max(longest,max(list<float>(context["travel"]))); }
        ranr_arrival_lookback <- max(step/60.0,longest*max(ranr_eta_factors));
        ranr_contexts_by_issuer <- []; ranr_priors_by_sid <- []; ranr_prior_load_by_sid <- []; ranr_scenario_cache <- []; ranr_scenario_cache_key <- "";
        loop context over: ranr_arrival_prior {
            int issuer <- int(context["issuer"]);
            if !(issuer in ranr_contexts_by_issuer.keys) { ranr_contexts_by_issuer[issuer] <- []; }
            list<map<string,unknown>> values <- ranr_contexts_by_issuer[issuer]; values << context; ranr_contexts_by_issuer[issuer] <- values;
        }
        loop snapshot over: ranr_prior_snapshots {
            int sid <- int(snapshot["sid"]);
            if !(sid in ranr_priors_by_sid.keys) { ranr_priors_by_sid[sid] <- []; }
            list<map<string,unknown>> values <- ranr_priors_by_sid[sid]; values << snapshot; ranr_priors_by_sid[sid] <- values;
        }
        loop sid over: ranr_priors_by_sid.keys { list<map<string,unknown>> pool <- ranr_priors_by_sid[sid]; ranr_prior_load_by_sid[sid] <- mean(pool collect ranr_snapshot_load(each)); }
    }
    float ranr_snapshot_load(map<string,unknown> snapshot) {
        list<float> powers <- snapshot["powers"];
        list<float> lo <- snapshot["release_lo"]; list<float> hi <- snapshot["release_hi"];
        list<map<string,unknown>> queue <- snapshot["queue"];
        float energy <- sum(queue collect ((float(each["low"])+float(each["high"]))/2.0));
        return (sum(lo)+sum(hi))/(2.0*max(1,length(powers))*60.0)+energy/(charge_efficiency*max(1e-9,sum(powers)));
    }
    float ranr_normal(int domain,int entity,int draw) {
        return sqrt(-2.0*ln(ranr_uniform(domain,entity,2*draw)))*cos(360.0*ranr_uniform(domain,entity,2*draw+1));
    }
    float ranr_eta_factor(int entity,int draw) {
        assert !empty(ranr_eta_factors);
        return ranr_eta_factors[min(length(ranr_eta_factors)-1,int(ranr_uniform(324,entity,draw)*length(ranr_eta_factors)))];
    }
    list<float> ranr_feasible_travel(map<string,unknown> request,map<string,unknown> observation) {
        list<float> travel <- copy(list<float>(request["travel"]));
        list<map<string,unknown>> snapshots <- observation["snapshots"];
        loop sid from:0 to:length(travel)-1 {
            map<string,unknown> snapshot <- snapshots[sid];
            if ("operational" in snapshot.keys and !bool(snapshot["operational"])) or
               ("connectors" in snapshot.keys and "connector" in request.keys and !(string(request["connector"]) in list<string>(snapshot["connectors"]))) or
               sum(list<float>(snapshot["powers"]))<=0.0 or ("aggregate_kw" in snapshot.keys and float(snapshot["aggregate_kw"])<=0.0) { travel[sid] <- -1.0; }
        }
        return travel;
    }
    list<float> ranr_response_mass(list<float> travel,int recommended,string context) {
        list<float> mass <- ranr_base(travel) collect ((1.0-ranr_assumed_defer)*(1.0-ranr_assumed_compliance)*each);
        if recommended>=0 and recommended<length(mass) { mass[recommended] <- mass[recommended]+(1.0-ranr_assumed_defer)*ranr_assumed_compliance; }
        mass << ranr_assumed_defer;
        if !(context in ranr_response_prior.keys) and "default" in ranr_response_prior.keys { context <- "default"; }
        if context in ranr_response_prior.keys {
            map<string,unknown> prior <- ranr_response_prior[context];
            float other <- float(prior["other"]); float follow <- float(prior["match"]); float outside <- float(prior["outside"]);
            list<float> alternative <- ranr_base(travel); if recommended>=0 { alternative[recommended] <- 0.0; }
            float available <- sum(alternative);
            mass <- available>0.0 ? alternative collect (other*each/available) : zero_vector(length(travel));
            if recommended>=0 { mass[recommended] <- mass[recommended]+follow+(available<=0.0 ? other : 0.0); }
            mass << outside;
        }
        float total <- sum(mass); return total>0.0 ? mass collect (each/total) : mass;
    }
    // Bayes: B~Bernoulli(p), other anonymous arrivals~Poisson(lambda), A=B+other.
    // The Poisson model for other cohorts is a declared mean-field approximation.
    float ranr_seen_posterior(float probability,int observed,float other_mean) {
        if observed<=0 or probability<=0.0 { return 0.0; }
        if probability>=1.0 { return 1.0; }
        float a <- probability*observed; float b <- (1.0-probability)*max(0.0,other_mean);
        return a/max(1e-12,a+b);
    }
    list<float> ranr_outstanding_mass(map<string,unknown> cohort,float at) {
        list<float> travel <- list<float>(cohort["travel"]);
        int recommended <- int(cohort["recommended"]);
        list<float> mass <- ranr_response_mass(travel,recommended,"context" in cohort.keys ? string(cohort["context"]) : "default");
        remove index:length(mass)-1 from:mass;
        if "resolved" in cohort.keys and bool(cohort["resolved"]) { return zero_vector(length(travel)); }
        loop sid from: 0 to: length(travel)-1 {
            if travel[sid]<=0.0 { mass[sid] <- 0.0; continue; }
            float ratio <- max(0.0,at-float(cohort["issued"]))/travel[sid];
            int low <- 0; int high <- length(ranr_sorted_eta);
            loop while: low<high {
                int middle <- int(floor((low+high)/2.0));
                if ranr_sorted_eta[middle]<=ratio { low <- middle+1; } else { high <- middle; }
            }
            mass[sid] <- mass[sid]*(1.0-float(low)/length(ranr_sorted_eta));
        }
        return mass collect (each*ranr_arrival_probability);
    }
    int ranr_categorical(list<float> probabilities,float uniform) {
        float cumulative <- 0.0;
        loop k from: 0 to: length(probabilities)-1 {
            cumulative <- cumulative+probabilities[k];
            if uniform < cumulative { return k; }
        }
        return length(probabilities)-1;
    }
    list<float> ranr_softmax(list<float> logits) {
        assert !empty(logits);
        float top <- max(logits);
        list<float> values <- logits collect exp(each-top);
        float total <- sum(values); assert total > 0.0;
        return values collect (each/total);
    }
    list<float> ranr_base(list<float> travel) {
        list<float> values <- travel collect (each < 0.0 ? 0.0 : exp(-each/15.0));
        float total <- sum(values);
        return total > 0.0 ? (values collect (each/total)) : values;
    }
    list<float> ranr_weights(list<float> state) {
        assert length(state)=5;
        int count <- ranr_method="Fixed-Weights" ? 4 : 20;
        assert length(ranr_parameters)=count;
        list<float> logits <- [];
        loop k from: 0 to: 3 {
            float value <- 0.0;
            if ranr_method="Fixed-Weights" { value <- ranr_parameters[k]; }
            else { loop j from: 0 to: 4 { value <- value+ranr_parameters[k*5+j]*state[j]; } }
            logits << value;
        }
        logits << 0.0;
        return ranr_softmax(logits);
    }
    float ranr_quantile(list<float> values,float probability) {
        assert !empty(values);
        list<float> ordered <- values sort_by each;
        float position <- probability*(length(ordered)-1);
        int lo <- int(floor(position)); int hi <- int(ceil(position));
        return ordered[lo]+(position-lo)*(ordered[hi]-ordered[lo]);
    }
    float ranr_acceptance(float max_kw,float soc) {
        float factor <- ranr_taper_factors[0];
        loop j from:0 to:length(ranr_taper_soc)-1 { if soc>=ranr_taper_soc[j]-1e-9 { factor <- ranr_taper_factors[j]; } }
        return max(0.0,max_kw*factor);
    }
    list<float> ranr_allocate_power(list<float> ports,list<float> limits,float aggregate_kw) {
        assert length(ports)=length(limits) and aggregate_kw>=0.0;
        list<float> power <- [];
        loop j from:0 to:length(ports)-1 { power << max(0.0,min(ports[j],limits[j])); }
        float demand <- sum(power);
        return demand>aggregate_kw and demand>0.0 ? power collect (each*aggregate_kw/demand) : power;
    }
    // Shared event integration: the physical station supplies only its current
    // port owners; prediction and workload pressure add FIFO waiting jobs.
    map<string,unknown> ranr_service_schedule(list<float> powers,list<map<string,unknown>> source_jobs,float aggregate_kw,float until_min) {
        return ranr_service_schedule_clock(powers,source_jobs,aggregate_kw,until_min,false);
    }
    map<string,unknown> ranr_service_schedule_clock(list<float> powers,list<map<string,unknown>> source_jobs,float aggregate_kw,float until_min,bool physical_clearance) {
        float tick <- step/60.0; float eta <- charge_efficiency;
        float capacity <- 18.64; // Legacy fixture fallback only; production jobs carry individual capacity.
        list<map<string,unknown>> jobs <- []; list<int> owner <- powers collect -1;
        list<bool> observed_busy_ports <- powers collect false;
        list<float> free_after <- powers collect 0.0;
        list<float> starts <- []; list<float> finishes <- []; list<float> received <- []; list<float> remaining <- [];
        loop source_job over:source_jobs {
            map<string,unknown> job <- ranr_record(source_job);
            job["soc"] <- "soc" in job.keys ? float(job["soc"]) : 0.0;
            job["at"] <- physical_clearance ? max(0.0,float(job["at"])) : max(0.0,tick*ceil(float(job["at"])/tick-1e-10));
            assert float(job["energy"])>=0.0;
            jobs << job; starts << -1.0; finishes << -1.0; received << 0.0; remaining << float(job["energy"]);
        }
        // Experiment only: keep numeric fields in typed arrays rather than
        // repeatedly casting and indexing generic dictionaries at every event.
        list<float> perf_at <- jobs collect float(each["at"]);
        list<float> perf_until <- jobs collect ("service_until" in each.keys ? float(each["service_until"]) : 1e100);
        list<float> perf_max_kw <- jobs collect float(each["max_kw"]);
        list<float> perf_soc <- jobs collect float(each["soc"]);
        list<float> perf_energy <- jobs collect float(each["energy"]);
        int count <- length(jobs); float clock <- 0.0; int iterations <- 0;
        list<int> perf_cancellable <- []; list<int> perf_arrival_order <- [];
        if count>0 { loop j from:0 to:count-1 {
            if perf_until[j]<=until_min+1e-9 { perf_cancellable << j; }
            perf_arrival_order << j;
        } }
        perf_arrival_order <- perf_arrival_order sort_by perf_at[each];
        int perf_next_arrival <- 0;
        loop j from:0 to:count-1 {
            if count=0 { break; }
            if "port" in jobs[j].keys {
                int port_id <- int(jobs[j]["port"]); assert !observed_busy_ports[port_id];
                observed_busy_ports[port_id] <- true;
                starts[j] <- 0.0;
                if remaining[j]=0.0 { finishes[j] <- 0.0; }
                else { owner[port_id] <- j; }
            }
        }
        loop while: count>0 and clock<until_min-1e-10 and iterations<100000 {
            iterations <- iterations+1;
            // Only jobs with a cancellation reachable within this horizon.
            loop j over:perf_cancellable {
                float service_until <- perf_until[j];
                if finishes[j]<0.0 and clock>=service_until-1e-9 {
                    finishes[j] <- clock;
                    loop port_id from:0 to:length(powers)-1 { if owner[port_id]=j { owner[port_id] <- -1; free_after[port_id] <- clock; } }
                }
            }
            // Strict FIFO, fastest available compatible port, identical to process_queue.
            loop j from:0 to:count-1 {
                if starts[j]>=0.0 or finishes[j]>=0.0 or perf_at[j]>clock+1e-9 { continue; }
                int selected <- -1;
                loop port_id from:0 to:length(powers)-1 {
                    if owner[port_id]<0 and free_after[port_id]<=clock+1e-9 and powers[port_id]>0.0 and (selected<0 or powers[port_id]>powers[max(0,selected)]) { selected <- port_id; }
                }
                if selected<0 { break; }
                starts[j] <- clock;
                // A zero-energy FIFO head completes at dispatch without holding
                // the available port or delaying the next customer by a tick.
                if remaining[j]=0.0 { finishes[j] <- clock; }
                else { owner[selected] <- j; }
            }
            list<float> limits <- [];
            loop port_id from:0 to:length(powers)-1 { int j <- owner[port_id]; limits << (j<0 ? 0.0 : ranr_acceptance(perf_max_kw[j],perf_soc[j])); }
            list<float> rates <- ranr_allocate_power(powers,limits,aggregate_kw);
            float service_interval_min <- until_min-clock;
            bool future <- false;
            loop j over:perf_cancellable {
                float service_until <- perf_until[j];
                if finishes[j]<0.0 and service_until>clock+1e-9 and service_until<until_min { service_interval_min <- min(service_interval_min,service_until-clock); future <- true; }
            }
            // Sorted indices are used only to find the next future arrival.
            // Dispatch above retains original input order, including unsorted inputs.
            loop while:perf_next_arrival<length(perf_arrival_order) {
                int j <- perf_arrival_order[perf_next_arrival];
                if starts[j]>=0.0 or finishes[j]>=0.0 or perf_at[j]<=clock+1e-9 { perf_next_arrival <- perf_next_arrival+1; }
                else { break; }
            }
            if perf_next_arrival<length(perf_arrival_order) {
                int j <- perf_arrival_order[perf_next_arrival];
                service_interval_min <- min(service_interval_min,perf_at[j]-clock); future <- true;
            }
            loop port_id from:0 to:length(powers)-1 {
                if free_after[port_id]>clock+1e-9 { service_interval_min <- min(service_interval_min,free_after[port_id]-clock); future <- true; }
                int j <- owner[port_id]; float rate <- rates[port_id];
                if j>=0 and rate>0.0 {
                    future <- true; service_interval_min <- min(service_interval_min,60.0*remaining[j]/(eta*rate));
                    loop boundary over:ranr_taper_soc where (each>perf_soc[j]+1e-7) { service_interval_min <- min(service_interval_min,60.0*(boundary-perf_soc[j])*("capacity" in jobs[j].keys ? float(jobs[j]["capacity"]) : capacity)/(100.0*eta*rate)); }
                }
            }
            if !future or service_interval_min<=0.0 { break; }
            loop port_id from:0 to:length(powers)-1 {
                int j <- owner[port_id];
                if j<0 { continue; }
                float energy <- min(remaining[j],eta*rates[port_id]*service_interval_min/60.0);
                remaining[j] <- remaining[j]-energy; received[j] <- received[j]+energy;
                perf_soc[j] <- perf_soc[j]+100.0*energy/("capacity" in jobs[j].keys ? float(jobs[j]["capacity"]) : capacity);
                // Preserve the existing absolute tolerance for ordinary jobs.
                // A demand below that tolerance must actually receive all of
                // its energy; zero/partial power cannot complete it for free.
                if remaining[j]=0.0 or (perf_energy[j]>1e-9 and remaining[j]<=1e-9) {
                    finishes[j] <- clock+service_interval_min; owner[port_id] <- -1;
                    free_after[port_id] <- physical_clearance ? clock+service_interval_min : tick*ceil((clock+service_interval_min)/tick-1e-10);
                    // Any positive service occupies its port through the next
                    // physical dispatch tick, even below the time epsilon.
                    if !physical_clearance and free_after[port_id]<=clock {
                        free_after[port_id] <- tick*(floor(clock/tick)+1.0);
                    }
                }
            }
            clock <- clock+service_interval_min;
            if empty(remaining where (each>1e-9)) and empty(finishes where (each<0.0)) { break; }
        }
        list<float> waits <- []; list<float> services <- []; bool cleared <- true;
        loop j from:0 to:count-1 {
            if count=0 { break; }
            if finishes[j]<0.0 or remaining[j]>1e-9 or (perf_energy[j]<=1e-9 and remaining[j]>0.0) { cleared <- false; }
            waits << (starts[j]>=0.0 ? max(0.0,starts[j]-perf_at[j]) : max(0.0,(finishes[j]>=0.0 ? finishes[j] : min(until_min,clock))-perf_at[j]));
            services << (finishes[j]>=0.0 ? max(0.0,finishes[j]-starts[j]) : (starts[j]>=0.0 ? max(0.0,clock-starts[j]) : 0.0));
        }
        ranr_queue_calls <- ranr_queue_calls+1;
        return ranr_record(["starts"::starts,"finishes"::finishes,"delivered"::received,"remaining"::remaining,"services"::services,"waits"::waits,"nominal_services"::services,
            "total"::sum(waits),"cleared"::cleared,"duration"::clock,"iterations"::iterations]);
    }
    map<string,unknown> ranr_shadow_observed(map<string,unknown> snapshot,list<float> releases,list<map<string,unknown>> jobs,float aggregate_kw) {
        if "robot_state" in snapshot.keys {
            map<string,unknown> result <- ranr_robot_engine(["action"::"shadow","state"::snapshot["robot_state"],"jobs"::jobs]);
            return ["waits"::result["waits"],"nominal_services"::result["services"],"total"::result["total"]];
        }
        // Legacy release-only fixtures retain their explicit approximation. Native
        // observation v5 captures busy battery energy, EV cap, SOC and port index.
        if !("busy" in snapshot.keys) { return ranr_shadow_limited(list<float>(snapshot["powers"]),releases,jobs,aggregate_kw); }
        list<map<string,unknown>> backlog <- [];
        loop job over:list<map<string,unknown>>(snapshot["busy"]) { backlog << ranr_record(job); }
        int offset <- length(backlog); backlog <- backlog+jobs;
        map<string,unknown> result <- ranr_service_schedule_clock(list<float>(snapshot["powers"]),backlog,aggregate_kw,1e6,ranr_prediction_physical_clock);
        loop field_name over:["starts","finishes","delivered","remaining","services","waits","nominal_services"] {
            list<float> values <- result[field_name]; list<float> retained <- [];
            if offset<length(values) { loop j from:offset to:length(values)-1 { retained << values[j]; } }
            result[field_name] <- retained;
        }
        result["total"] <- sum(list<float>(result["waits"]));
        return result;
    }
    map<string,unknown> ranr_shadow_limited(list<float> powers,list<float> releases,list<map<string,unknown>> jobs,float aggregate_kw) {
        list<map<string,unknown>> backlog <- [];
        loop port_id from:0 to:length(powers)-1 {
            if releases[port_id]>1e-9 { backlog << ["port"::port_id,"at"::0.0,"energy"::(charge_efficiency*powers[port_id]*releases[port_id]/60.0),"max_kw"::powers[port_id]]; }
        }
        int offset <- length(backlog); backlog <- backlog+jobs;
        map<string,unknown> result <- ranr_service_schedule_clock(powers,backlog,aggregate_kw,1e6,ranr_prediction_physical_clock);
        loop field_name over:["starts","finishes","delivered","remaining","services","waits","nominal_services"] {
            list<float> values <- result[field_name]; list<float> retained <- [];
            if offset<length(values) { loop j from:offset to:length(values)-1 { retained << values[j]; } } result[field_name] <- retained;
        }
        result["total"] <- sum(list<float>(result["waits"]));
        return result;
    }
    map<string,unknown> ranr_shadow(list<float> powers,list<float> releases,list<map<string,unknown>> jobs) {
        return ranr_shadow_limited(powers,releases,jobs,sum(powers));
    }

}
