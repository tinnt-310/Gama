model ranr_station_policy
import "Prediction.gaml"

global {
    list<ranr_station_agent> ranr_oracle_peers <- [];
}

species ranr_station_agent {
    int ranr_sid <- -1;
    map<string,unknown> ranr_local_snapshot <- [];
    map<int,map<string,unknown>> ranr_received <- [];
    map<int,int> ranr_received_sequence <- [];
    map<string,map<string,unknown>> ranr_local_exposure <- [];
    map<int,map<string,unknown>> ranr_request_cache <- [];
    map<string,map<string,unknown>> ranr_resolutions <- [];
    map<string,map<string,unknown>> ranr_forecast_history <- [];
    bool ranr_dirty <- false;
    bool ranr_critical <- false;
    float ranr_last_send <- -1e100;
    float ranr_last_workload <- 0.0;
    int ranr_last_exposure <- 0;
    int ranr_last_resolution <- 0;
    float ranr_last_capacity <- -1.0;
    int ranr_duplicate_packets <- 0;
    list<float> ranr_received_ages <- [];
    map<string,bool> ranr_delta_sent_exp <- [];
    map<string,bool> ranr_delta_sent_res <- [];
    int ranr_sequence <- 0;
    float ranr_next_broadcast <- 0.0;
    list<float> ranr_local_requests <- [];
    float ranr_local_rate <- 0.0;
    // V12.1 Delta-TTL recovery & decentralized observed compliance estimator state.
    bool ranr_keyframe_requested <- false;
    int ranr_p2p_gap_count <- 0;
    float ranr_obs_comp_ema <- 0.6;
    float ranr_obs_comp_matches <- 0.0;
    float ranr_obs_comp_total <- 0.0;
    map<string,int> ranr_known_recommended <- [];
    map<string,float> ranr_known_recommended_exp <- [];

    float ranr_effective_compliance {
        if ranr_compliance_estimator="ema" and ranr_obs_comp_total>0.0 {
            return min(0.98,max(0.05,ranr_obs_comp_ema));
        }
        if ranr_compliance_estimator="beta" and ranr_obs_comp_total>0.0 {
            float a0 <- ranr_assumed_compliance*max(1e-6,ranr_compliance_beta_prior);
            float b0 <- (1.0-ranr_assumed_compliance)*max(1e-6,ranr_compliance_beta_prior);
            return min(0.98,max(0.05,(a0+ranr_obs_comp_matches)/(a0+b0+ranr_obs_comp_total)));
        }
        return -1.0;
    }
    action ranr_observe_arrival_compliance(string token) {
        if token="" or !(token in ranr_known_recommended.keys) { return nil; }
        int rec_sid <- ranr_known_recommended[token];
        remove key:token from:ranr_known_recommended;
        if token in ranr_known_recommended_exp.keys { remove key:token from:ranr_known_recommended_exp; }
        if rec_sid<0 { return nil; }
        float matched <- (rec_sid=ranr_sid) ? 1.0 : 0.0;
        ranr_obs_comp_total <- ranr_obs_comp_total+1.0;
        ranr_obs_comp_matches <- ranr_obs_comp_matches+matched;
        ranr_obs_comp_ema <- (1.0-ranr_compliance_ema_alpha)*ranr_obs_comp_ema+ranr_compliance_ema_alpha*matched;
    }
    action ranr_prune_local(float at) {
        loop key over:copy(ranr_local_exposure.keys) {
            if float(ranr_local_exposure[key]["expires"])<at {
                remove key:key from:ranr_local_exposure;
                if key in ranr_delta_sent_exp.keys { remove key:key from:ranr_delta_sent_exp; }
            }
        }
        loop key over:copy(ranr_resolutions.keys) {
            if float(ranr_resolutions[key]["expires"])<at {
                string rkey <- key+":"+string(ranr_resolutions[key]["version"]);
                remove key:key from:ranr_resolutions;
                if rkey in ranr_delta_sent_res.keys { remove key:rkey from:ranr_delta_sent_res; }
            }
        }
        loop key over:copy(ranr_known_recommended_exp.keys) {
            if ranr_known_recommended_exp[key]<at {
                remove key:key from:ranr_known_recommended_exp;
                if key in ranr_known_recommended.keys { remove key:key from:ranr_known_recommended; }
            }
        }
    }

    action ranr_receive(map<string,unknown> packet,float at) {
        assert ranr_method!="No-P2P";
        if "nack" in packet.keys and bool(packet["nack"]) {
            ranr_keyframe_requested <- true;
            ranr_dirty <- true;
            return nil;
        }
        assert float(packet["issued"])<=at+1e-10;
        int source <- int(packet["sender"]); int version <- int(packet["sequence"]);
        if source in ranr_received_sequence.keys and version<=ranr_received_sequence[source] { ranr_duplicate_packets <- ranr_duplicate_packets+1; return nil; }
        if "expires" in packet.keys and float(packet["expires"])<at { return nil; }
        if source in ranr_received.keys and float(packet["issued"])<float(ranr_received[source]["issued"]) { ranr_duplicate_packets <- ranr_duplicate_packets+1; return nil; }
        map<string,unknown> incoming <- world.ranr_clone_packet(packet);
        bool seq_gap <- (ranr_p2p_protocol="delta_ttl") and ("delta" in incoming.keys) and bool(incoming["delta"]) and (source in ranr_received_sequence.keys) and (version>ranr_received_sequence[source]+1);
        if seq_gap {
            ranr_p2p_gap_count <- ranr_p2p_gap_count+1;
            ask world { do ranr_send_keyframe_nack(myself.ranr_sid,source,at); }
        }
        if ranr_p2p_protocol="delta_ttl" and ("delta" in incoming.keys) and bool(incoming["delta"]) and (source in ranr_received.keys) {
            map<string,unknown> prev <- ranr_received[source];
            map<string,map<string,unknown>> merged_res <- [];
            loop r over:list<map<string,unknown>>(prev["resolutions"]) {
                if float(r["expires"])>=at { merged_res[string(r["token"])] <- r; }
            }
            loop r over:list<map<string,unknown>>(incoming["resolutions"]) {
                if float(r["expires"])>=at {
                    string tk <- string(r["token"]);
                    if !(tk in merged_res.keys) or float(r["at"])>float(merged_res[tk]["at"]) or (float(r["at"])=float(merged_res[tk]["at"]) and int(r["version"])>int(merged_res[tk]["version"])) {
                        merged_res[tk] <- r;
                    }
                }
            }
            map<string,map<string,unknown>> merged_exp <- [];
            loop e over:list<map<string,unknown>>(prev["exposure"]) { string tk <- string(e["token"]); if float(e["expires"])>=at and !(tk in merged_res.keys) { merged_exp[tk] <- e; } }
            loop e over:list<map<string,unknown>>(incoming["exposure"]) { string tk <- string(e["token"]); if float(e["expires"])>=at and !(tk in merged_res.keys) { merged_exp[tk] <- e; } }
            incoming["exposure"] <- list(merged_exp.values);
            incoming["resolutions"] <- list(merged_res.values);
        }
        // Purge local exposures resolved by peer stations and record peer recommended sids for decentralized compliance feedback.
        if "resolutions" in incoming.keys {
            loop r over:list<map<string,unknown>>(incoming["resolutions"]) {
                string tk <- string(r["token"]);
                if tk in ranr_local_exposure.keys { remove key:tk from:ranr_local_exposure; }
            }
        }
        if "exposure" in incoming.keys {
            loop e over:list<map<string,unknown>>(incoming["exposure"]) {
                string tk <- "token" in e.keys ? string(e["token"]) : string(e["key"]);
                if "recommended" in e.keys and !(tk in ranr_known_recommended.keys) {
                    ranr_known_recommended[tk] <- int(e["recommended"]);
                    ranr_known_recommended_exp[tk] <- float(e["expires"]);
                }
            }
        }
        ranr_received[source] <- incoming; ranr_received_sequence[source] <- version;
        ranr_received_ages << at-float(packet["issued"]);
        if "critical" in packet.keys and bool(packet["critical"]) { ranr_forecast_history <- []; }
    }
    map<string,unknown> ranr_observe(float at,list<map<string,unknown>> public_prior) {
        ranr_local_requests <- ranr_local_requests where (each>at-5.0);
        ranr_local_rate <- 0.5*ranr_prior_rate+0.5*length(ranr_local_requests)/5.0;
        list<map<string,unknown>> snapshots <- []; list<float> watermarks <- []; list<float> rates <- [];
        list<map<string,unknown>> exposure <- []; map<string,map<string,unknown>> resolutions <- copy(ranr_resolutions);
        loop sid from: 0 to: length(public_prior)-1 {
            map<string,unknown> snapshot <- world.ranr_clone_snapshot(public_prior[sid]); float watermark <- max(0.0,at-ranr_arrival_lookback); float rate <- ranr_prior_rate;
            if ranr_centralized_oracle and sid<length(ranr_oracle_peers) {
                ranr_station_agent peer <- ranr_oracle_peers[sid];
                snapshot <- world.ranr_clone_snapshot(peer.ranr_local_snapshot);
                snapshot["source"] <- (sid=ranr_sid ? "local" : "centralized");
                watermark <- at; rate <- peer.ranr_local_rate;
                exposure <- exposure+list(peer.ranr_local_exposure.values);
                loop resolution over:list<map<string,unknown>>(peer.ranr_resolutions.values) {
                    string token <- string(resolution["token"]);
                    if !(token in resolutions.keys) or float(resolution["at"])>float(resolutions[token]["at"]) or (float(resolution["at"])=float(resolutions[token]["at"]) and int(resolution["version"])>int(resolutions[token]["version"])) {
                        resolutions[token] <- resolution;
                    }
                }
            } else if sid=ranr_sid {
                snapshot <- world.ranr_clone_snapshot(ranr_local_snapshot); watermark <- at; rate <- ranr_local_rate;
                exposure <- exposure+list(ranr_local_exposure.values);
            } else if ranr_method!="No-P2P" and ranr_sid!=ranr_failed_comm_sid and sid in ranr_received.keys {
                map<string,unknown> packet <- ranr_received[sid];
                watermark <- max(0.0,float(packet["issued"]));
                if at-float(packet["issued"])<=ranr_ttl {
                    snapshot <- world.ranr_clone_snapshot(packet["snapshot"]); snapshot["source"] <- "peer";
                    watermark <- float(packet["issued"]); rate <- float(packet["rate"]);
                    exposure <- exposure+list<map<string,unknown>>(packet["exposure"]);
                    if "resolutions" in packet.keys { loop resolution over:list<map<string,unknown>>(packet["resolutions"]) { string token <- string(resolution["token"]); if !(token in resolutions.keys) or float(resolution["at"])>float(resolutions[token]["at"]) or (float(resolution["at"])=float(resolutions[token]["at"]) and int(resolution["version"])>int(resolutions[token]["version"])) { resolutions[token] <- resolution; } } }
                }
            }
            snapshots << snapshot; watermarks << watermark; rates << rate;
        }
        exposure <- exposure where (float(each["expires"])>=at);
        map<string,map<string,unknown>> unique <- [];
        loop cohort over:exposure {
            string token <- "token" in cohort.keys ? string(cohort["token"]) : string(cohort["key"]);
            if token in resolutions.keys { continue; }
            if !(token in unique.keys) or int(cohort["version"])>int(unique[token]["version"]) {
                map<string,unknown> remembered <- world.ranr_record(cohort);
                remembered["travel"] <- copy(cohort["travel"]);
                if "energy_by_station" in cohort.keys { remembered["energy_by_station"] <- copy(cohort["energy_by_station"]); }
                unique[token] <- remembered;
            }
        }
        exposure <- list(unique.values);
        loop cohort over:exposure { cohort["remaining_probability"] <- sum(world.ranr_outstanding_mass(cohort,at)); }
        return ["at"::at,"snapshots"::snapshots,"watermarks"::watermarks,"rates"::rates,"exposure"::exposure,"resolutions"::list(resolutions.values),"schema"::ranr_observation_version];
    }
    map<string,unknown> ranr_recommend(map<string,unknown> request,map<string,unknown> observation) {
        int key <- int(request["key"]);
        if (ranr_request_cache contains_key key) { return copy(ranr_request_cache[key]); }
        if "issuer" in request.keys { assert int(request["issuer"])=ranr_sid; }
        float started <- machine_time;
        ranr_local_requests <- (ranr_local_requests where (each>float(observation["at"])-5.0))+[float(observation["at"])];
        list<float> travel <- copy(list<float>(request["travel"]));
        list<map<string,unknown>> snapshots <- list(observation["snapshots"]);
        travel <- world.ranr_feasible_travel(request,observation);
        request <- world.ranr_record(request); request["travel"] <- travel;
        list<float> loads <- []; list<float> ages <- []; float ports <- 0.0;
        loop snapshot over: snapshots {
            list<float> power <- list<float>(snapshot["powers"]); ports <- ports+length(power);
            float load <- world.ranr_snapshot_load(snapshot);
            int sid <- int(snapshot["sid"]);
            if string(snapshot["source"])="prior" and sid in ranr_priors_by_sid.keys {
                list<map<string,unknown>> pool <- ranr_priors_by_sid[sid];
                load <- ranr_prior_load_by_sid[sid];
            }
            loads << load;
            ages << (string(snapshot["source"])="prior" ? ranr_ttl : max(0.0,float(observation["at"])-float(snapshot["issued"])));
        }
        list<float> state <- [];
        if ranr_state_mode="unified" {
            float mean_load <- mean(loads);
            list<float> obs_rates <- list<float>(observation["rates"]);
            float sum_cap_def <- 0.0; int cap_cnt <- 0;
            loop sid from: 0 to: length(snapshots)-1 {
                if travel[sid]>=0.0 {
                    sum_cap_def <- sum_cap_def + (1.0 - world.ranr_effective_cap_ratio(snapshots[sid]));
                    cap_cnt <- cap_cnt + 1;
                }
            }
            if cap_cnt=0 {
                loop sid from: 0 to: length(snapshots)-1 {
                    sum_cap_def <- sum_cap_def + (1.0 - world.ranr_effective_cap_ratio(snapshots[sid]));
                    cap_cnt <- cap_cnt + 1;
                }
            }
            float mean_cap_def <- cap_cnt>0 ? (sum_cap_def / cap_cnt) : 0.0;
            state <- [1.0,min(1.0,mean_load/1.5),min(1.0,sum(obs_rates)/(max(1,length(snapshots))*0.15)),min(1.0,max(0.0,mean_cap_def)),min(1.0,mean(ages)/15.0)];
        } else if ranr_state_mode="repaired" {
            float mean_load <- mean(loads);
            float load_std <- sqrt(mean(loads collect ((each-mean_load)^2)));
            list<float> obs_rates <- list<float>(observation["rates"]);
            state <- [1.0,min(1.0,mean_load/1.5),min(1.0,sum(obs_rates)/(max(1,length(snapshots))*0.15)),min(1.0,load_std/0.8),min(1.0,mean(ages)/15.0)];
        } else {
            float variance <- 0.0;
            loop cohort over: list<map<string,unknown>>(observation["exposure"]) {
                list<float> mass <- world.ranr_outstanding_mass(cohort,float(observation["at"]));
                float workload <- 60.0*float(cohort["energy"])/(charge_efficiency*120.0);
                variance <- variance+int(cohort["count"])*workload^2*max(0.0,sum(mass)-sum(mass collect (each^2)));
            }
            state <- [1.0,min(1.0,mean(loads)),min(1.0,length(ranr_local_requests)/10.0),min(1.0,sqrt(variance)/(60.0*sqrt(max(1.0,ports)))),min(1.0,mean(ages)/15.0)];
        }
        list<float> raw_weights <- world.ranr_weights(state);
        list<float> weights <- copy(raw_weights);
        if ranr_feature_mask!="11111" and length(ranr_feature_mask)=5 {
            float active_sum <- 0.0;
            loop j from: 0 to: 4 {
                if (ranr_feature_mask at j)="0" { weights[j] <- 0.0; }
                active_sum <- active_sum+weights[j];
            }
            if active_sum>1e-12 { weights <- weights collect (each/active_sum); }
        }
        float eff_comply <- ranr_effective_compliance();
        if ranr_assumed_compliance_override>=0.0 { eff_comply <- ranr_assumed_compliance_override; }
        if eff_comply>=0.0 { observation <- world.ranr_record(observation); observation["eff_comply"] <- eff_comply; }
        if ranr_eval_policy!="" {
            list<float> base_ev <- world.ranr_base(travel);
            if sum(base_ev)<=0.0 {
                map<string,unknown> unavail_ev <- world.ranr_record(["selected"::-1,"probabilities"::base_ev,"weights"::[0.2,0.2,0.2,0.2,0.2],"estimates"::[],"state"::state,"feasible_travel"::travel]);
                ranr_request_cache[key] <- unavail_ev; return unavail_ev;
            }
            list<int> feas_ev <- []; list<float> scores_ev <- []; list<map<string,unknown>> ests_ev <- [];
            list<float> obs_rates_ev <- list<float>(observation["rates"]);
            list<map<string,unknown>> obs_exp_ev <- list<map<string,unknown>>(observation["exposure"]);
            float req_energy_ev <- float(request["energy"]);
            float req_max_kw_ev <- float(request["max_kw"]);
            float mean_load_ev <- mean(loads);
            loop sid from: 0 to: length(snapshots)-1 {
                if travel[sid]<0.0 { ests_ev << ["mean"::0.0,"p95"::0.0,"externality"::0.0,"uncertainty"::0.0,"source"::"infeasible"]; continue; }
                map<string,unknown> snap_ev <- snapshots[sid];
                list<float> pw_ev <- list<float>(snap_ev["powers"]);
                list<map<string,unknown>> q_ev <- list<map<string,unknown>>(snap_ev["queue"]);
                float q_len_ev <- float(length(q_ev));
                float n_res_ev <- float(max(1,length(pw_ev)));
                float max_p_ev <- empty(pw_ev) ? 1.0 : max(pw_ev);
                float chg_kw_ev <- min(req_max_kw_ev, max_p_ev);
                float chg_min_ev <- 60.0*req_energy_ev/(charge_efficiency*max(1.0,chg_kw_ev));
                float load_ev <- loads[sid];
                float snap_wait_ev <- load_ev*60.0;
                list<float> rlo_ev <- list<float>(snap_ev["release_lo"]);
                float busy_cnt_ev <- float(length(rlo_ev where (each>0.0)));
                float busy_ratio_ev <- busy_cnt_ev/n_res_ev;
                float sc_ev <- 0.0;
                if ranr_eval_policy="shortest_queue" {
                    sc_ev <- q_len_ev + 1e-4*travel[sid];
                } else if ranr_eval_policy="least_loaded" {
                    sc_ev <- load_ev + 1e-4*travel[sid];
                } else if ranr_eval_policy="decharge_adapted" {
                    // Qin et al. (DECharge): Pareto egoistic discomfort vs altruistic load imbalance
                    float a0_dc <- length(ranr_parameters)>=1 ? ranr_parameters[0] : 0.75;
                    float a1_dc <- length(ranr_parameters)>=2 ? ranr_parameters[1] : 0.45;
                    float alpha_dc <- min(0.9, max(0.1, a0_dc - a1_dc*mean_load_ev));
                    float discomf_dc <- (travel[sid] + chg_min_ev + snap_wait_ev)/60.0;
                    float added_load_dc <- (chg_min_ev/60.0)/n_res_ev;
                    list<float> new_loads_dc <- copy(loads); new_loads_dc[sid] <- new_loads_dc[sid] + added_load_dc;
                    float new_mean_dc <- mean(new_loads_dc);
                    float imb_dc <- sqrt(mean(new_loads_dc collect ((each-new_mean_dc)^2)));
                    sc_ev <- alpha_dc*discomf_dc + (1.0-alpha_dc)*imb_dc;
                } else if ranr_eval_policy="moschella_adapted" {
                    // Moschella et al. (IEEE IoT-J 2021): Personalized driver-class cost + stochastic selection
                    string ctx_m <- "context" in request.keys ? string(request["context"]) : "default";
                    if ctx_m="taxi" {
                        sc_ev <- 0.20*(travel[sid]/30.0) + 0.55*(snap_wait_ev/30.0) + 0.25*(chg_min_ev/30.0);
                    } else {
                        sc_ev <- 0.50*(travel[sid]/30.0) + 0.40*(snap_wait_ev/30.0) + 0.10*(chg_min_ev/30.0);
                    }
                } else if ranr_eval_policy="rlcharge_adapted" {
                    // Zhang et al. (MASTER / RLCharge, WWW'21 / IEEE TKDE): Spatiotemporal station-agent policy
                    int exp_cnt_ev <- 0;
                    loop coh_ev over: obs_exp_ev { if int(coh_ev["recommended"])=sid { exp_cnt_ev <- exp_cnt_ev + int(coh_ev["count"]); } }
                    float rate_ev <- sid<length(obs_rates_ev) ? obs_rates_ev[sid] : ranr_prior_rate;
                    list<float> x_rl <- [
                        min(5.0, travel[sid]/30.0),
                        min(5.0, snap_wait_ev/60.0),
                        min(5.0, chg_min_ev/60.0),
                        min(5.0, q_len_ev/10.0),
                        min(1.0, busy_ratio_ev),
                        min(5.0, load_ev/2.0),
                        min(5.0, rate_ev/0.15),
                        min(5.0, float(exp_cnt_ev)/5.0)
                    ];
                    sc_ev <- 0.0;
                    loop k_rl from: 0 to: 7 {
                        float w_rl <- k_rl<length(ranr_parameters) ? ranr_parameters[k_rl] : 0.2;
                        sc_ev <- sc_ev + w_rl*x_rl[k_rl];
                    }
                }
                ests_ev << ["mean"::snap_wait_ev,"p95"::snap_wait_ev,"externality"::0.0,"uncertainty"::0.0,"charge"::chg_min_ev,"source"::ranr_eval_policy];
                feas_ev << sid; scores_ev << sc_ev;
            }
            list<float> probs_ev <- world.zero_vector(length(base_ev));
            int sel_ev <- -1;
            if ranr_eval_policy="external" {
                list<map<string,unknown>> ext_stations <- [];
                loop sid from: 0 to: length(snapshots)-1 {
                    map<string,unknown> sn <- snapshots[sid];
                    list<float> pw <- list<float>(sn["powers"]);
                    list<map<string,unknown>> qq <- list<map<string,unknown>>(sn["queue"]);
                    int n_res <- max(1, length(pw));
                    float max_p <- empty(pw) ? 1.0 : max(pw);
                    float mean_p <- empty(pw) ? 1.0 : mean(pw);
                    float chg_kw <- min(req_max_kw_ev, max_p);
                    float chg_m <- 60.0*req_energy_ev/(charge_efficiency*max(1.0, chg_kw));
                    list<float> rlo <- list<float>(sn["release_lo"]);
                    float busy_r <- float(length(rlo where (each>0.0)))/float(n_res);
                    int exp_c <- 0;
                    loop coh_x over: obs_exp_ev { if int(coh_x["recommended"])=sid { exp_c <- exp_c + int(coh_x["count"]); } }
                    float r_obs <- sid<length(obs_rates_ev) ? obs_rates_ev[sid] : ranr_prior_rate;
                    ext_stations << [
                        "sid"::sid,
                        "name"::("cs_"+string(sid)),
                        "travel_time_min"::travel[sid],
                        "travel_distance_m"::(travel[sid]>=0.0 ? travel[sid]*500.0 : -1.0),
                        "queue_length"::length(qq),
                        "capacity_ports"::n_res,
                        "max_power_kw"::max_p,
                        "mean_power_kw"::mean_p,
                        "estimated_wait_min"::(loads[sid]*60.0),
                        "estimated_charge_min"::chg_m,
                        "utilization"::busy_r,
                        "load_index"::loads[sid],
                        "arrival_rate"::r_obs,
                        "pending_exposure"::exp_c
                    ];
                }
                map<string,unknown> ext_payload <- [
                    "request_id"::string(key),
                    "sim_time_min"::float(observation["at"]),
                    "scenario_mode"::charging_system_mode,
                    "ev_soc"::("soc" in request.keys ? float(request["soc"]) : 0.3),
                    "requested_energy_kwh"::req_energy_ev,
                    "ev_max_kw"::req_max_kw_ev,
                    "driver_context"::("context" in request.keys ? string(request["context"]) : "default"),
                    "seed"::int(seed),
                    "stations"::ext_stations
                ];
                map<string,unknown> ext_resp <- ranr_kernel_external_decide(["endpoint"::ranr_external_endpoint,"payload"::ext_payload]);
                int ext_sid <- int(ext_resp["selected_sid"]);
                sel_ev <- (ext_sid in feas_ev) ? ext_sid : feas_ev[0];
                probs_ev[sel_ev] <- 1.0;
            } else if ranr_eval_policy="moschella_adapted" {
                list<float> m_logits <- scores_ev collect (-each/max(0.05,ranr_temperature));
                list<float> m_mass <- world.ranr_softmax(m_logits);
                loop j from: 0 to: length(feas_ev)-1 { probs_ev[feas_ev[j]] <- m_mass[j]; }
                sel_ev <- feas_ev[world.ranr_categorical(m_mass,world.ranr_uniform(201,key,0))];
            } else {
                int best_i <- 0; float best_s <- scores_ev[0];
                if length(feas_ev)>1 {
                    loop j from: 1 to: length(feas_ev)-1 {
                        if scores_ev[j]<best_s-1e-12 { best_s <- scores_ev[j]; best_i <- j; }
                    }
                }
                sel_ev <- feas_ev[best_i];
                probs_ev[sel_ev] <- 1.0;
            }
            map<string,unknown> res_ev <- ["selected"::sel_ev,"probabilities"::probs_ev,"weights"::[0.2,0.2,0.2,0.2,0.2],"estimates"::ests_ev,"state"::state,"feasible_travel"::travel,"costs"::scores_ev,"raw_features"::[],"normalized_features"::[]];
            ranr_request_cache[key] <- res_ev;
            ranr_local_rate <- 0.5*ranr_prior_rate+0.5*length(ranr_local_requests)/5.0;
            string tk_ev <- "token" in request.keys ? string(request["token"]) : string(ranr_sid)+":"+string(key)+":0";
            float exp_ex_ev <- float(observation["at"])+ranr_ttl;
            map<string,unknown> coh_ev <- world.ranr_record(["key"::key,"token"::tk_ev,"anonymous"::false,"sender"::ranr_sid,"recommended"::sel_ev,"count"::1,"version"::1,
                "context"::("context" in request.keys ? request["context"] : "default"),"issued"::observation["at"],"expires"::exp_ex_ev,
                "eta_profile"::ranr_calibration_source,"bucket"::int(floor(float(observation["at"])/5.0)),"travel"::copy(travel),"energy"::request["energy"],"max_kw"::request["max_kw"],"capacity"::request["capacity"],"soc"::request["soc"],"vehicle_model"::request["vehicle_model"],"resolved"::false]);
            if "energy_by_station" in request.keys { coh_ev["energy_by_station"] <- copy(request["energy_by_station"]); }
            if sel_ev>=0 { ranr_known_recommended[tk_ev] <- sel_ev; ranr_known_recommended_exp[tk_ev] <- exp_ex_ev; }
            if ranr_immediate_exposure { ranr_local_exposure[tk_ev] <- coh_ev; ranr_dirty <- true; }
            ranr_policy_ms <- ranr_policy_ms+machine_time-started;
            ranr_policy_latencies << (machine_time-started);
            return res_ev;
        }
        list<map<string,unknown>> estimates <- []; list<float> costs <- []; list<list<float>> raw_features <- []; list<list<float>> normalized_features <- [];
        loop sid from: 0 to: length(snapshots)-1 {
            if travel[sid]<0.0 {
                estimates << ["mean"::0.0,"p95"::0.0,"externality"::0.0,"uncertainty"::0.0,"source"::"infeasible"]; costs << 0.0; raw_features << [0.0,0.0,0.0,0.0,0.0]; normalized_features << [0.0,0.0,0.0,0.0,0.0]; continue;
            }
            map<string,unknown> estimate <- world.ranr_estimate(snapshots[sid],observation,request); estimates << estimate;
            string history_key <- string(sid)+":"+string(int(floor(travel[sid]/5.0)))+":"+string(request["max_kw"])+":"+string(int(floor(float(request["energy"])/5.0)));
            if ranr_stabilization!="off" and ranr_method!="No-Prediction" and !ranr_critical {
                if history_key in ranr_forecast_history.keys {
                    map<string,unknown> previous <- ranr_forecast_history[history_key];
                    if float(observation["at"])-float(previous["at"])<=ranr_broadcast_period and float(estimate["mean"])<=float(previous["raw_mean"])+ranr_event_workload {
                        loop statistic over:["mean","p95"] {
                            float stable <- (1.0-ranr_smoothing_alpha)*float(previous[statistic])+ranr_smoothing_alpha*float(estimate[statistic]);
                            if ranr_stabilization="smoothing_hysteresis" and abs(stable-float(previous[statistic]))<ranr_hysteresis_minutes { stable <- float(previous[statistic]); }
                            estimate[statistic] <- stable;
                        }
                    }
                }
            }
            ranr_forecast_history[history_key] <- ["at"::observation["at"],"raw_mean"::estimate["raw_mean"],"mean"::estimate["mean"],"p95"::estimate["p95"]];
            float ext_val <- float(estimate["externality"]);
            if ranr_nonnegative_h { ext_val <- max(0.0,ext_val); }
            list<float> features <- [travel[sid]+float(estimate["charge"]),float(estimate["mean"]),float(estimate["p95"]),ext_val,float(estimate["uncertainty"])];
            loop j from: 0 to: 4 {
                float fv <- features[j];
                if !(fv=fv) { features[j] <- 0.0; }
                else if abs(fv)>1e100 { features[j] <- (fv<0.0 ? -5.0 : 5.0)*ranr_scales[j]; }
            }
            raw_features << copy(features); list<float> normalized <- [];
            float cost <- 0.0;
            if ranr_cost_mode="k2_lp2" {
                float cost_sq <- 0.0;
                loop j from: 0 to: 4 { float value <- min(5.0,max(j=3 ? -5.0 : 0.0,features[j]/ranr_scales[j])); normalized << value; float pos <- max(0.0,value); cost_sq <- cost_sq+weights[j]*pos*pos; }
                cost <- sqrt(max(0.0,cost_sq));
            } else if ranr_cost_mode="k3_signed_h" {
                loop j from: 0 to: 4 {
                    float value <- min(5.0,max(j=3 ? -5.0 : 0.0,features[j]/ranr_scales[j]));
                    normalized << value;
                    if j=3 { cost <- cost+weights[j]*value; } else { float pos <- max(0.0,value); cost <- cost+weights[j]*pos*pos; }
                }
            } else {
                loop j from: 0 to: 4 { float value <- min(5.0,max(j=3 ? -5.0 : 0.0,features[j]/ranr_scales[j])); normalized << value; cost <- cost+weights[j]*value; }
            }
            normalized_features << normalized; costs << cost;
        }
        list<float> base <- world.ranr_base(travel);
        if sum(base)<=0.0 {
            map<string,unknown> unavailable <- world.ranr_record(["selected"::-1,"probabilities"::base,"weights"::weights,"estimates"::estimates,"state"::state,"feasible_travel"::travel]);
            ranr_request_cache[key] <- unavailable; return unavailable;
        }
        list<float> logits <- []; list<int> feasible <- []; list<float> expected_costs <- [];
        float alternative <- 0.0;
        // Explicit indexed dot product avoids duplicate-probability index ambiguity.
        alternative <- 0.0; loop sid from: 0 to: length(base)-1 { alternative <- alternative+base[sid]*costs[sid]; }
        loop sid from: 0 to: length(base)-1 {
            if travel[sid]<0.0 { continue; }
            float expected <- costs[sid];
            if ranr_behavior_aware {
                list<float> response <- world.ranr_response_mass_with_comply(travel,sid,"context" in request.keys ? string(request["context"]) : "default",eff_comply);
                expected <- 0.0; loop j from:0 to:length(travel)-1 { expected <- expected+response[j]*costs[j]; }
                expected <- expected+response[length(travel)]*2.0*ranr_deadline/ranr_scales[1];
            }
            expected_costs << expected;
            float prior_term <- ranr_use_nominal_prior ? ln(sum(list<float>(snapshots[sid]["powers"]))/(1.0+travel[sid]/30.0)) : 0.0;
            logits << prior_term-expected/ranr_temperature; feasible << sid;
        }
        list<float> probabilities <- world.zero_vector(length(base));
        int selected <- -1;
        if ranr_policy_mode="r1_argmin" or ranr_policy_mode="r2_exposure_argmin" {
            int best_idx <- 0; float best_q <- expected_costs[0];
            if length(feasible)>1 {
                loop j from: 1 to: length(feasible)-1 {
                    if expected_costs[j]<best_q-1e-12 { best_q <- expected_costs[j]; best_idx <- j; }
                }
            }
            selected <- feasible[best_idx];
            probabilities[selected] <- 1.0;
        } else if ranr_policy_mode="r3_margin_only" or ranr_policy_mode="r3_margin_softmax" {
            float q_min <- min(expected_costs);
            bool adaptive_margin <- (ranr_policy_mode="r3_margin_softmax");
            float burst_scale <- adaptive_margin ? (1.0+state[2]+0.5*state[4]) : 1.0;
            float eff_delta <- ranr_margin_delta*burst_scale;
            float eff_tau <- max(0.005,ranr_temperature*burst_scale);
            list<int> active_idx <- []; list<float> active_logits <- [];
            loop j from: 0 to: length(feasible)-1 {
                if expected_costs[j]-q_min<=eff_delta {
                    active_idx << j;
                    active_logits << -(expected_costs[j]-q_min)/eff_tau;
                }
            }
            list<float> sub_mass <- world.ranr_softmax(active_logits);
            loop k from: 0 to: length(active_idx)-1 { probabilities[feasible[active_idx[k]]] <- sub_mass[k]; }
            selected <- feasible[active_idx[world.ranr_categorical(sub_mass,world.ranr_uniform(201,key,0))]];
        } else {
            list<float> mass <- world.ranr_softmax(logits);
            loop j from: 0 to: length(feasible)-1 { probabilities[feasible[j]] <- mass[j]; }
            selected <- feasible[world.ranr_categorical(mass,world.ranr_uniform(201,key,0))];
        }
        map<string,unknown> result <- ["selected"::selected,"probabilities"::probabilities,"weights"::weights,"estimates"::estimates,"state"::state,"feasible_travel"::travel];
        ranr_request_cache[key] <- result;
        ranr_local_rate <- 0.5*ranr_prior_rate+0.5*length(ranr_local_requests)/5.0;
        string token <- "token" in request.keys ? string(request["token"]) : string(ranr_sid)+":"+string(key)+":0";
        float exp_expires <- (ranr_p2p_protocol="full_mesh")
            ? (float(observation["at"])+("remaining_observation" in request.keys ? float(request["remaining_observation"]) : ranr_warmup+ranr_measure+ranr_deadline))
            : (float(observation["at"])+ranr_ttl);
        map<string,unknown> cohort <- world.ranr_record(["key"::key,"token"::token,"anonymous"::false,"sender"::ranr_sid,"recommended"::selected,"count"::1,"version"::1,
            "context"::("context" in request.keys ? request["context"] : "default"),"issued"::observation["at"],"expires"::exp_expires,
            "eta_profile"::ranr_calibration_source,"bucket"::int(floor(float(observation["at"])/5.0)),"travel"::copy(travel),"energy"::request["energy"],"max_kw"::request["max_kw"],"capacity"::request["capacity"],"soc"::request["soc"],"vehicle_model"::request["vehicle_model"],"resolved"::false]);
        if "energy_by_station" in request.keys { cohort["energy_by_station"] <- copy(request["energy_by_station"]); }
        if selected>=0 { ranr_known_recommended[token] <- selected; ranr_known_recommended_exp[token] <- exp_expires; }
        if ranr_immediate_exposure {
            ranr_local_exposure[token] <- cohort; ranr_dirty <- true;
            if length(ranr_local_exposure)-ranr_last_exposure>=ranr_event_exposure { ranr_forecast_history <- []; ranr_critical <- true; }
        }
        ranr_policy_ms <- ranr_policy_ms+machine_time-started;
        float latency <- machine_time-started; ranr_policy_latencies << latency;
        result["costs"] <- costs; result["raw_features"] <- raw_features; result["normalized_features"] <- normalized_features; result["state"] <- state;
        return result;
    }
    action ranr_resolve(string token,string status,float at) {
        if token="" { return nil; }
        if token in ranr_resolutions.keys and string(ranr_resolutions[token]["status"])=status { return nil; }
        float res_expires <- (ranr_p2p_protocol="full_mesh") ? max(at+ranr_ttl,ranr_warmup+ranr_measure+ranr_deadline) : (at+ranr_ttl);
        map<string,unknown> resolution <- world.ranr_record(["token"::token,"status"::status,"version"::(status="arrived" ? 1 : 2),"at"::at,"source"::ranr_sid,"expires"::res_expires]);
        if token in ranr_resolutions.keys {
            map<string,unknown> previous <- ranr_resolutions[token];
            if previous["status"]="arrived" or "arrival_at" in previous.keys {
                resolution["arrival_at"] <- "arrival_at" in previous.keys ? previous["arrival_at"] : previous["at"];
                loop field_name over:["energy","max_kw","capacity","soc","vehicle_model","service_until"] { if field_name in previous.keys { resolution[field_name] <- previous[field_name]; } }
            }
        }
        ranr_resolutions[token] <- resolution;
        if token in ranr_local_exposure.keys { remove key:token from:ranr_local_exposure; }
        ranr_dirty <- true; ranr_forecast_history <- [];
    }
}
