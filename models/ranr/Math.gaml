model ranr_math
import "../Mobility.gaml"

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
    string ranr_output_root <- "../outputs/gama_ranr";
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
    bool ranr_baseline -> ranr_effective_method in ["Shortest Path","Original/Legacy","Random"];
    map<string,unknown> ranr_extra_settings {
        return ["robot_registry_file"::ranr_robot_registry_file,"recommendation_method"::ranr_effective_method,"robot_capacity_kwh"::ranr_robot_capacity_kwh,"robot_ev_power_kw"::ranr_robot_ev_power_kw,"robot_dock_power_kw"::ranr_robot_dock_power_kw,"robot_speed_mps"::ranr_robot_speed_mps,"robot_initial_soc"::ranr_robot_initial_soc,"robot_reserve_soc"::ranr_robot_reserve_soc,"robot_recharge_target_soc"::ranr_robot_recharge_target_soc,"charging_trigger_soc"::ranr_charging_trigger_soc,"charging_target_soc"::ranr_charging_target_soc,"snapshot_interval_minutes"::ranr_snapshot_interval_minutes,
            "v12_1_feature_mask"::ranr_feature_mask,"v12_1_behavior_aware"::ranr_behavior_aware,"v12_1_immediate_exposure"::ranr_immediate_exposure,"v12_1_age_penalty"::ranr_age_penalty,"v12_1_nonnegative_h"::ranr_nonnegative_h,"v12_1_no_background_demand"::ranr_no_background_demand,"v12_1_compliance_estimator"::ranr_compliance_estimator,"v12_1_compliance_ema_alpha"::ranr_compliance_ema_alpha,"v12_1_compliance_beta_prior"::ranr_compliance_beta_prior,
            "v12_2_eval_policy"::ranr_eval_policy,"v12_2_external_endpoint"::ranr_external_endpoint,"v12_2_centralized_oracle"::ranr_centralized_oracle,"v12_2_horizon"::ranr_horizon,"v12_2_ttl"::ranr_ttl,"v12_2_demand_rate_scale"::ranr_demand_rate_scale,"v12_2_assumed_compliance_override"::ranr_assumed_compliance_override,"v12_2_scale_multiplier"::ranr_scale_multiplier,"v12_2_failed_comm_sid"::ranr_failed_comm_sid];
    }
    bool ranr_enabled <- true;
    // Experimental only; requires an explicitly registered local GAMA plugin.
    bool ranr_compiled_scheduler <- true;
    bool ranr_compiled_future <- true;
    bool ranr_compiled_estimate <- true;
    // Opt-in research hypothesis only; default preserves registered forecasts.
    bool ranr_prediction_physical_clock <- false;
    // Experimental shared-prefix queue DES; default preserves the registered kernel.
    bool ranr_incremental_externality <- false;
    // V12 feature-flagged architectural research switches (defaults preserve Canonical V11).
    string ranr_p2p_protocol <- "full_mesh"; // full_mesh | full_mesh_ttl | delta_ttl
    int ranr_p2p_keyframe_every <- 6;
    string ranr_state_mode <- "canonical"; // canonical | repaired | unified
    string ranr_cost_mode <- "k0_linear"; // k0_linear | k2_lp2 | k3_signed_h
    string ranr_policy_mode <- "r0_softmax"; // r0_softmax | r1_argmin | r2_exposure_argmin | r3_margin_only | r3_margin_softmax
    bool ranr_use_nominal_prior <- true;
    float ranr_margin_delta <- 0.02;
    // V12.1 explicit ablation, baseline & decentralized online-compliance switches.
    string ranr_feature_mask <- "11111"; // 5-bit binary mask for [T_travel_charge, W_mean, W_P95, H, U]
    bool ranr_behavior_aware <- true;
    bool ranr_immediate_exposure <- true;
    bool ranr_age_penalty <- true;
    bool ranr_nonnegative_h <- false;
    bool ranr_no_background_demand <- false;
    string ranr_compliance_estimator <- "fixed"; // fixed | ema | beta
    float ranr_compliance_ema_alpha <- 0.15;
    float ranr_compliance_beta_prior <- 10.0;
    // V12.2 isolated Q1 scientific evaluation switches (defaults preserve V12.1 identically).
    string ranr_eval_policy <- ""; // "" | shortest_queue | least_loaded | decharge_adapted | moschella_adapted | rlcharge_adapted | external
    string ranr_external_endpoint <- ""; // opt-in localhost HTTP bridge for verified external benchmark adapters
    bool ranr_centralized_oracle <- false;
    float ranr_demand_rate_scale <- 1.0;
    float ranr_assumed_compliance_override <- -1.0;
    float ranr_scale_multiplier <- 1.0;
    int ranr_failed_comm_sid <- -1;
    action ranr_send_keyframe_nack(int requester_sid,int target_sid,float at) { }
    float charge_efficiency <- 0.9;
    list<float> zero_vector(int count) { list<float> result <- []; if count>0 { loop k from:0 to:count-1 { result << 0.0; } } return result; }
    string ranr_method <- "RANR-AW";
    string ranr_project_prefix <- file_exists("../configs/gama/environment.json") ? "../" : "../../";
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
    string ranr_output <- "../outputs/gama_ranr/gui";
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
        // Resolve a child resource: GAMA's GUI workspace lookup rejects a bare project root.
        file scripts_directory <- folder(ranr_project_prefix+"scripts");
        string project_directory <- scripts_directory.path+"/..";
        bool windows_python <- file_exists(project_directory+"/.venv/Scripts/python.exe");
        string python_command <- windows_python ? ".venv\\Scripts\\python.exe" : "./.venv/bin/python";
        // Pass paths through the process environment, not cmd.exe/bash quoting.
        return command(python_command+" scripts/gui_calibration.py --environment-request",project_directory,
            ["RANR_BRIDGE_OPERATION"::operation,"RANR_BRIDGE_ARGUMENT"::(operation="model" ? ranr_parameter_file : ranr_output),
             "PYTHONUTF8"::"1"]);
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
        int n_p <- length(ranr_parameters);
        bool valid_dim <- (ranr_method="Fixed-Weights" ? n_p=4 : (n_p=20 or n_p=24));
        if !valid_dim { ranr_error <- "Invalid dimensions: adaptive methods need 20 or 24, Fixed-Weights needs 4"; return nil; }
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
        if ("operational" in snapshot.keys and !bool(snapshot["operational"])) { return 5.0; }
        list<float> powers <- snapshot["powers"];
        float total_power <- sum(powers);
        float agg_kw <- ("aggregate_kw" in snapshot.keys) ? float(snapshot["aggregate_kw"]) : total_power;
        float eff_power <- min(total_power, agg_kw);
        if empty(powers) or eff_power<=1e-6 { return 5.0; }
        list<float> lo <- snapshot["release_lo"]; list<float> hi <- snapshot["release_hi"];
        list<map<string,unknown>> queue <- snapshot["queue"];
        float energy <- sum(queue collect ((float(each["low"])+float(each["high"]))/2.0));
        float raw <- (sum(lo)+sum(hi))/(2.0*max(1,length(powers))*60.0)+energy/(charge_efficiency*eff_power);
        if !(raw=raw) { return 5.0; }
        return min(5.0,max(0.0,raw));
    }
    float ranr_effective_cap_ratio(map<string,unknown> snapshot) {
        if charging_system_mode="mobile_robot" {
            if !("robot_state" in snapshot.keys) { return 0.5; }
            map<string,unknown> rs <- map<string,unknown>(snapshot["robot_state"]);
            list<map<string,unknown>> robots <- ("robots" in rs.keys) ? list<map<string,unknown>>(rs["robots"]) : [];
            if empty(robots) { return 0.0; }
            float cap_kwh <- ranr_robot_capacity_kwh;
            if "config" in rs.keys {
                map<string,unknown> rcfg <- map<string,unknown>(rs["config"]);
                if "capacity_kwh" in rcfg.keys { cap_kwh <- float(rcfg["capacity_kwh"]); }
            }
            float idle_ready <- 0.0;
            loop r over: robots {
                float soc <- ("energy" in r.keys ? float(r["energy"]) : 0.0) / max(1e-9, cap_kwh);
                string st <- "state" in r.keys ? string(r["state"]) : "IDLE";
                if st="IDLE" and soc>0.25 { idle_ready <- idle_ready + 1.0; }
                else if st!="OUT_OF_SERVICE" and st!="RECHARGING" and soc>0.25 { idle_ready <- idle_ready + 0.35; }
            }
            return min(1.0, max(0.0, idle_ready / max(1.0, float(length(robots)))));
        } else {
            list<float> powers <- list<float>(snapshot["powers"]);
            if empty(powers) { return 0.0; }
            float nom_p <- sum(powers);
            if nom_p<=1e-9 { return 0.0; }
            float agg_kw <- ("aggregate_kw" in snapshot.keys) ? float(snapshot["aggregate_kw"]) : nom_p;
            int n_busy <- ("busy" in snapshot.keys) ? length(list(snapshot["busy"])) : 0;
            float free_ports <- max(0.0, float(length(powers) - n_busy));
            return min(1.0, max(0.0, (agg_kw / max(1e-9, nom_p)) * (0.3 + 0.7 * (free_ports / max(1.0, float(length(powers)))))));
        }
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
    list<float> ranr_response_mass_with_comply(list<float> travel,int recommended,string context,float eff_comply) {
        if eff_comply>=0.0 {
            float outside <- ranr_assumed_defer;
            if !(context in ranr_response_prior.keys) and "default" in ranr_response_prior.keys { context <- "default"; }
            if context in ranr_response_prior.keys { outside <- float(ranr_response_prior[context]["outside"]); }
            float follow <- (1.0-outside)*min(0.98,max(0.05,eff_comply));
            float other <- (1.0-outside)*(1.0-min(0.98,max(0.05,eff_comply)));
            list<float> alternative <- ranr_base(travel); if recommended>=0 and recommended<length(alternative) { alternative[recommended] <- 0.0; }
            float available <- sum(alternative);
            list<float> mass <- available>0.0 ? alternative collect (other*each/available) : zero_vector(length(travel));
            if recommended>=0 and recommended<length(mass) { mass[recommended] <- mass[recommended]+follow+(available<=0.0 ? other : 0.0); }
            mass << outside;
            float total <- sum(mass); return total>0.0 ? mass collect (each/total) : mass;
        }
        return ranr_response_mass(travel,recommended,context);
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
        int n_params <- length(ranr_parameters);
        bool mode_biased <- (ranr_method!="Fixed-Weights" and n_params=24);
        int count <- ranr_method="Fixed-Weights" ? 4 : (mode_biased ? 24 : 20);
        assert n_params=count;
        float mode_flag <- (charging_system_mode="mobile_robot") ? 1.0 : 0.0;
        list<float> logits <- [];
        loop k from: 0 to: 3 {
            float value <- 0.0;
            if ranr_method="Fixed-Weights" { value <- ranr_parameters[k]; }
            else {
                loop j from: 0 to: 4 { value <- value+ranr_parameters[k*5+j]*state[j]; }
                if mode_biased { value <- value+ranr_parameters[20+k]*mode_flag; }
            }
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
        if ranr_compiled_scheduler {
            map<string,unknown> result <- ranr_kernel_schedule(["step"::step,"efficiency"::charge_efficiency,
                "capacity"::18.64,"powers"::powers,"jobs"::source_jobs,
                "aggregate"::aggregate_kw,"until"::until_min,"taper_soc"::ranr_taper_soc,"taper_factors"::ranr_taper_factors,"physical_clearance"::physical_clearance]);
            ranr_queue_calls <- ranr_queue_calls+1;
            return result;
        }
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
            map<string,unknown> result <- ranr_kernel_robot(["action"::"shadow","state"::snapshot["robot_state"],"jobs"::jobs]);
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
