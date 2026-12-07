model ranr_robot_engine

global {
    float ranr_robot_num(map<string,unknown> m, string k, float fallback) {
        if !(k in m.keys) or m[k] = nil { return fallback; }
        return float(m[k]);
    }
    string ranr_robot_text(map<string,unknown> m, string k, string fallback) {
        if !(k in m.keys) or m[k] = nil { return fallback; }
        return string(m[k]);
    }
    map<string,unknown> ranr_robot_copy_flat(map<string,unknown> src) {
        map<string,unknown> res <- [];
        loop k over: src.keys { res[k] <- src[k]; }
        return res;
    }
    map<string,unknown> ranr_robot_clone_state(map<string,unknown> src) {
        map<string,unknown> res <- ranr_robot_copy_flat(src);
        if "config" in src.keys and src["config"] != nil {
            map<string,unknown> cfg <- src["config"];
            res["config"] <- ranr_robot_copy_flat(cfg);
        }
        list<map<string,unknown>> robots_copy <- [];
        if "robots" in src.keys and src["robots"] != nil {
            list<map<string,unknown>> src_robots <- src["robots"];
            loop r over: src_robots { robots_copy << ranr_robot_copy_flat(r); }
        }
        res["robots"] <- robots_copy;
        list<map<string,unknown>> jobs_copy <- [];
        if "jobs" in src.keys and src["jobs"] != nil {
            list<map<string,unknown>> src_jobs <- src["jobs"];
            loop j over: src_jobs { jobs_copy << ranr_robot_copy_flat(j); }
        }
        res["jobs"] <- jobs_copy;
        list<map<string,unknown>> events_copy <- [];
        if "events" in src.keys and src["events"] != nil {
            list<map<string,unknown>> src_events <- src["events"];
            loop e over: src_events { events_copy << ranr_robot_copy_flat(e); }
        }
        res["events"] <- events_copy;
        return res;
    }
    float ranr_robot_next_up(float x) {
        float step_ulp <- max(1e-15, abs(x) * 2.220446049250313e-16);
        float y <- x + step_ulp;
        loop while: y <= x {
            step_ulp <- step_ulp * 2.0;
            y <- x + step_ulp;
        }
        return y;
    }
    float ranr_robot_boundary(float now, float dur) {
        float at <- now + dur;
        if at - now < dur { return ranr_robot_next_up(at); }
        return at;
    }
    float ranr_robot_dist(float x, float y, float tx, float ty) {
        return abs(x - tx) + abs(y - ty);
    }
    list<float> ranr_robot_bay(map<string,unknown> c, int idx) {
        int cols <- int(c["layout_columns"]);
        return [float(c["bay_origin_x_m"]) + (idx mod cols) * float(c["bay_spacing_m"]),
                float(c["bay_origin_y_m"]) + floor(idx / cols) * float(c["bay_spacing_m"])];
    }
    list<float> ranr_robot_dock_pos(map<string,unknown> c, int idx) {
        return [idx * float(c["dock_spacing_m"]), 0.0];
    }
    int ranr_robot_nearest_dock(map<string,unknown> c, float x, float y) {
        int best <- 0;
        float best_d <- 1e100;
        int n_docks <- int(c["docks"]);
        loop i from: 0 to: n_docks - 1 {
            list<float> p <- ranr_robot_dock_pos(c, i);
            float d <- ranr_robot_dist(x, y, p[0], p[1]);
            if d < best_d { best_d <- d; best <- i; }
        }
        return best;
    }
    float ranr_robot_return_energy(map<string,unknown> c, float x, float y) {
        list<float> p <- ranr_robot_dock_pos(c, ranr_robot_nearest_dock(c, x, y));
        return (ranr_robot_dist(x, y, p[0], p[1]) + (float(c["docks"]) - 1.0) * float(c["dock_spacing_m"])) * float(c["movement_kwh_per_m"]);
    }
    bool ranr_robot_job_active(map<string,unknown> j) {
        string st <- ranr_robot_text(j, "status", "pending");
        return !(st in ["completed", "cancelled", "infeasible"]);
    }
    map<string,unknown> ranr_robot_find_job(list<map<string,unknown>> jobs, string jid) {
        map<string,unknown> none <- [];
        if jid = "" { return none; }
        loop j over: jobs {
            if ranr_robot_text(j, "id", "") = jid { return j; }
        }
        return none;
    }
    map<string,unknown> ranr_robot_make_event(string etype, float clock, map<string,unknown> c, map<string,unknown> j, map<string,unknown> r) {
        bool has_j <- j != nil and !empty(j);
        bool has_r <- r != nil and !empty(r);
        map<string,unknown> ev <- [];
        ev["type"] <- etype;
        ev["at"] <- clock;
        ev["at_seconds_hex"] <- string(clock);
        ev["id"] <- !has_j ? "" : j["id"];
        ev["robot"] <- !has_r ? -1 : r["id"];
        ev["robot_state"] <- !has_r ? "" : ranr_robot_text(r, "state", "IDLE");
        ev["job_status"] <- !has_j ? "" : ranr_robot_text(j, "status", "pending");
        ev["robot_energy_kwh"] <- !has_r ? -1.0 : ranr_robot_num(r, "energy", 0.0);
        ev["robot_soc_percent"] <- !has_r ? -1.0 : 100.0 * ranr_robot_num(r, "energy", 0.0) / float(c["capacity_kwh"]);
        ev["x_m"] <- !has_r ? -1.0 : ranr_robot_num(r, "x", 0.0);
        ev["y_m"] <- !has_r ? -1.0 : ranr_robot_num(r, "y", 0.0);
        ev["dock"] <- !has_r ? -1 : int(ranr_robot_num(r, "dock", -1.0));
        ev["parking"] <- !has_j ? -1 : int(ranr_robot_num(j, "parking", -1.0));
        ev["remaining_distance_m"] <- !has_r ? 0.0 : ranr_robot_num(r, "remaining_distance", 0.0);
        ev["due_seconds"] <- !has_r ? -1.0 : ranr_robot_num(r, "due", -1.0);
        ev["target_x_m"] <- !has_r ? -1.0 : ranr_robot_num(r, "tx", ranr_robot_num(r, "x", 0.0));
        ev["target_y_m"] <- !has_r ? -1.0 : ranr_robot_num(r, "ty", ranr_robot_num(r, "y", 0.0));
        ev["delivered_kwh"] <- !has_j ? 0.0 : ranr_robot_num(j, "delivered", 0.0);
        return ev;
    }
    action ranr_robot_start_move(map<string,unknown> s, map<string,unknown> c, list<map<string,unknown>> jobs, list<map<string,unknown>> events, float clock, map<string,unknown> r, float tx, float ty, string phase) {
        float d <- ranr_robot_dist(ranr_robot_num(r, "x", 0.0), ranr_robot_num(r, "y", 0.0), tx, ty);
        r["tx"] <- tx;
        r["ty"] <- ty;
        r["remaining_distance"] <- d;
        r["state"] <- phase;
        r["due"] <- ranr_robot_boundary(clock, d / float(c["speed_mps"]));
        events << ranr_robot_make_event("movement_started", clock, c, ranr_robot_find_job(jobs, ranr_robot_text(r, "job", "")), r);
    }
    action ranr_robot_replenish(map<string,unknown> s, map<string,unknown> c, list<map<string,unknown>> jobs, list<map<string,unknown>> events, float clock, map<string,unknown> r) {
        float rx <- ranr_robot_num(r, "x", 0.0);
        float ry <- ranr_robot_num(r, "y", 0.0);
        int d <- ranr_robot_nearest_dock(c, rx, ry);
        list<float> p <- ranr_robot_dock_pos(c, d);
        if ranr_robot_num(r, "energy", 0.0) + 1e-10 < ranr_robot_return_energy(c, rx, ry) {
            r["state"] <- "OUT_OF_SERVICE";
            events << ranr_robot_make_event("robot_out_of_service", clock, c, nil, r);
            return nil;
        }
        r["dock"] <- -1;
        do ranr_robot_start_move(s, c, jobs, events, clock, r, p[0], p[1], "MOVING_TO_DOCK");
    }
    action ranr_robot_release(map<string,unknown> c, list<map<string,unknown>> events, float clock, map<string,unknown> j, map<string,unknown> r, string status) {
        j["status"] <- status;
        j["finish"] <- clock;
        j["parking"] <- -1;
        events << ranr_robot_make_event(status = "completed" ? "completed" : "failed", clock, c, j, r);
        if r != nil and !empty(r) {
            r["job"] <- "";
            r["state"] <- "IDLE";
            r["due"] <- -1.0;
        }
    }
    action ranr_robot_add_job(list<map<string,unknown>> jobs, float clock, map<string,unknown> inp) {
        string jid <- ranr_robot_text(inp, "id", "");
        assert jid != "";
        loop old over: jobs { assert ranr_robot_text(old, "id", "") != jid; }
        float at <- ranr_robot_num(inp, "at", clock);
        float e <- ranr_robot_num(inp, "energy", 0.0);
        float power <- ranr_robot_num(inp, "max_kw", 0.0);
        assert at = at and abs(at) < 1e300 and at >= clock;
        assert e = e and abs(e) < 1e300 and e >= 0.0;
        assert power = power and abs(power) < 1e300 and power > 0.0;
        float cap <- ranr_robot_num(inp, "capacity", 18.64);
        float soc <- ranr_robot_num(inp, "soc", 0.0);
        assert cap = cap and cap > 0.0 and e <= cap + 1e-8 and soc = soc and soc >= 0.0 and soc <= 100.0;
        map<string,unknown> row <- [];
        row["id"] <- jid;
        row["token"] <- ranr_robot_text(inp, "token", "");
        row["at"] <- at;
        row["energy"] <- e;
        row["remaining"] <- e;
        row["delivered"] <- 0.0;
        row["max_kw"] <- power;
        row["soc"] <- soc;
        row["capacity"] <- cap;
        row["stop"] <- ranr_robot_num(inp, "stop", 1e100);
        row["status"] <- "pending";
        row["parking"] <- -1;
        row["robot"] <- -1;
        row["start"] <- -1.0;
        row["finish"] <- -1.0;
        row["charge_finish"] <- -1.0;
        jobs << row;
    }
    bool ranr_robot_settle(map<string,unknown> s, map<string,unknown> c, list<map<string,unknown>> robots, list<map<string,unknown>> jobs, list<map<string,unknown>> events, float clock) {
        bool changed <- false;
        float cap_kwh <- float(c["capacity_kwh"]);
        float target_soc <- float(c["recharge_target_soc"]);
        float reserve_soc <- float(c["reserve_soc"]);
        float transfer_eff <- float(c["transfer_efficiency"]);
        float move_kwh_m <- float(c["movement_kwh_per_m"]);
        float conn_s <- float(c["connect_seconds"]);
        float disc_s <- float(c["disconnect_seconds"]);
        int n_docks <- int(c["docks"]);
        int n_parking <- int(c["parking"]);

        // Cancellations precede assignments at the same timestamp; transitions are stable by robot ID.
        loop j over: jobs {
            if ranr_robot_job_active(j) and ranr_robot_num(j, "stop", 1e100) <= clock {
                map<string,unknown> owner <- [];
                string jid <- string(j["id"]);
                loop r over: robots { if ranr_robot_text(r, "job", "") = jid { owner <- r; } }
                if empty(owner) {
                    do ranr_robot_release(c, events, clock, j, owner, "cancelled");
                    changed <- true;
                } else if ranr_robot_text(owner, "state", "IDLE") != "DISCONNECTING" {
                    j["terminal"] <- "cancelled";
                    owner["state"] <- "DISCONNECTING";
                    owner["due"] <- clock + disc_s;
                    events << ranr_robot_make_event("cancel_pending_release", clock, c, j, owner);
                    changed <- true;
                }
            }
        }
        loop r over: robots {
            string st <- ranr_robot_text(r, "state", "IDLE");
            float due <- ranr_robot_num(r, "due", -1.0);
            if due < 0.0 or due > clock { continue; }
            map<string,unknown> j <- ranr_robot_find_job(jobs, ranr_robot_text(r, "job", ""));
            if st = "MOVING_TO_EV" {
                r["state"] <- "CONNECTING"; r["due"] <- clock + conn_s;
                events << ranr_robot_make_event("arrived_at_ev", clock, c, j, r);
                changed <- true;
            } else if st = "CONNECTING" {
                r["state"] <- "CHARGING_EV"; r["due"] <- -1.0;
                j["status"] <- "charging"; j["start"] <- clock;
                events << ranr_robot_make_event("started", clock, c, j, r);
                changed <- true;
            } else if st = "CHARGING_EV" {
                if ranr_robot_num(j, "remaining", 0.0) = 0.0 {
                    j["charge_finish"] <- clock;
                    r["state"] <- "DISCONNECTING"; r["due"] <- clock + disc_s;
                    changed <- true;
                }
            } else if st = "DISCONNECTING" {
                do ranr_robot_release(c, events, clock, j, r, ranr_robot_text(j, "terminal", "completed"));
                changed <- true;
            } else if st = "MOVING_TO_DOCK" {
                r["state"] <- int(ranr_robot_num(r, "dock", -1.0)) >= 0 ? "RECHARGING" : "WAITING_FOR_DOCK";
                r["wait_since"] <- clock; r["due"] <- -1.0;
                events << ranr_robot_make_event("arrived_at_dock", clock, c, nil, r);
                changed <- true;
            } else if st = "RECHARGING" {
                if ranr_robot_num(r, "energy", 0.0) >= cap_kwh * target_soc - 1e-10 {
                    r["state"] <- "IDLE"; r["dock"] <- -1; r["due"] <- -1.0;
                    events << ranr_robot_make_event("recharged", clock, c, nil, r);
                    changed <- true;
                }
            }
        }
        loop r over: robots {
            if ranr_robot_text(r, "state", "IDLE") = "CHARGING_EV" {
                map<string,unknown> j <- ranr_robot_find_job(jobs, ranr_robot_text(r, "job", ""));
                if !empty(j) and ranr_robot_num(j, "remaining", 0.0) = 0.0 {
                    j["charge_finish"] <- clock;
                    r["state"] <- "DISCONNECTING"; r["due"] <- clock + disc_s;
                    events << ranr_robot_make_event("transfer_completed", clock, c, j, r);
                    changed <- true;
                }
            }
        }
        loop r over: robots {
            if ranr_robot_text(r, "state", "IDLE") = "RECHARGING" and ranr_robot_num(r, "energy", 0.0) >= cap_kwh * target_soc {
                r["state"] <- "IDLE"; r["dock"] <- -1; r["due"] <- -1.0;
                events << ranr_robot_make_event("recharged", clock, c, nil, r);
                changed <- true;
            }
        }
        list<int> occupied <- [];
        loop j over: jobs {
            int pk <- int(ranr_robot_num(j, "parking", -1.0));
            if pk >= 0 and !(pk in occupied) { occupied << pk; }
        }
        list<map<string,unknown>> arrivals <- copy(jobs) sort_by ranr_robot_num(each, "at", 0.0);
        loop j over: arrivals {
            if ranr_robot_text(j, "status", "") = "pending" and ranr_robot_num(j, "at", 0.0) <= clock {
                if length(occupied) >= n_parking { break; }
                int slot <- 0;
                loop while: slot in occupied { slot <- slot + 1; }
                occupied << slot;
                j["parking"] <- slot;
                j["status"] <- "waiting";
                events << ranr_robot_make_event("parked", clock, c, j, nil);
                changed <- true;
            }
        }
        loop j over: arrivals {
            if ranr_robot_text(j, "status", "") = "waiting" {
                list<float> p <- ranr_robot_bay(c, int(ranr_robot_num(j, "parking", 0.0)));
                float output <- ranr_robot_num(j, "remaining", 0.0) / transfer_eff;
                float reserve <- cap_kwh * reserve_soc;
                float best_from_dock <- 1e100;
                loop d from: 0 to: n_docks - 1 {
                    list<float> q <- ranr_robot_dock_pos(c, d);
                    best_from_dock <- min(best_from_dock, ranr_robot_dist(q[0], q[1], p[0], p[1]) * move_kwh_m);
                }
                float attainable <- cap_kwh * target_soc;
                if float(c["grid_limit_kw"]) = 0.0 {
                    attainable <- 0.0;
                    loop r over: robots { attainable <- max(attainable, ranr_robot_num(r, "energy", 0.0)); }
                }
                if output + ranr_robot_return_energy(c, p[0], p[1]) + best_from_dock + reserve > attainable + 1e-10 {
                    do ranr_robot_release(c, events, clock, j, nil, "infeasible");
                    changed <- true;
                    continue;
                }
                map<string,unknown> chosen <- [];
                loop r over: robots {
                    if ranr_robot_text(r, "state", "IDLE") = "IDLE" {
                        float need <- output + ranr_robot_return_energy(c, p[0], p[1]) + reserve + ranr_robot_dist(ranr_robot_num(r, "x", 0.0), ranr_robot_num(r, "y", 0.0), p[0], p[1]) * move_kwh_m;
                        if ranr_robot_num(r, "energy", 0.0) + 1e-10 >= need { chosen <- r; break; }
                        if ranr_robot_num(r, "energy", 0.0) < cap_kwh * target_soc - 1e-10 {
                            do ranr_robot_replenish(s, c, jobs, events, clock, r);
                            changed <- true;
                        }
                    }
                }
                if empty(chosen) { break; }
                chosen["state"] <- "ASSIGNED";
                chosen["job"] <- j["id"];
                j["robot"] <- chosen["id"];
                j["status"] <- "assigned";
                events << ranr_robot_make_event("assigned", clock, c, j, chosen);
                do ranr_robot_start_move(s, c, jobs, events, clock, chosen, p[0], p[1], "MOVING_TO_EV");
                changed <- true;
            }
        }
        loop r over: robots {
            if ranr_robot_text(r, "state", "IDLE") = "IDLE" and ranr_robot_num(r, "energy", 0.0) < cap_kwh * reserve_soc + ranr_robot_return_energy(c, ranr_robot_num(r, "x", 0.0), ranr_robot_num(r, "y", 0.0)) + 1e-10 {
                do ranr_robot_replenish(s, c, jobs, events, clock, r);
                changed <- true;
            }
        }
        list<map<string,unknown>> waiting_robots <- (robots where (ranr_robot_text(each, "state", "IDLE") = "WAITING_FOR_DOCK")) sort_by ranr_robot_num(each, "wait_since", 0.0);
        list<int> busy_docks <- [];
        loop r over: robots {
            int dk <- int(ranr_robot_num(r, "dock", -1.0));
            if dk >= 0 and !(dk in busy_docks) { busy_docks << dk; }
        }
        loop r over: waiting_robots {
            int chosen_dock <- -1;
            float best_d <- 1e100;
            float rx <- ranr_robot_num(r, "x", 0.0);
            float ry <- ranr_robot_num(r, "y", 0.0);
            loop d from: 0 to: n_docks - 1 {
                if !(d in busy_docks) {
                    list<float> q <- ranr_robot_dock_pos(c, d);
                    float dist_d <- ranr_robot_dist(rx, ry, q[0], q[1]);
                    if dist_d < best_d { best_d <- dist_d; chosen_dock <- d; }
                }
            }
            if chosen_dock < 0 { break; }
            list<float> q <- ranr_robot_dock_pos(c, chosen_dock);
            if best_d > 0.0 {
                r["dock"] <- chosen_dock;
                busy_docks << chosen_dock;
                do ranr_robot_start_move(s, c, jobs, events, clock, r, q[0], q[1], "MOVING_TO_DOCK");
                r["wait_since"] <- clock;
                changed <- true;
                continue;
            }
            r["dock"] <- chosen_dock;
            r["state"] <- "RECHARGING";
            r["due"] <- -1.0;
            busy_docks << chosen_dock;
            events << ranr_robot_make_event("recharge_started", clock, c, nil, r);
            changed <- true;
        }
        return changed;
    }
    action ranr_robot_advance(map<string,unknown> s, float until) {
        map<string,unknown> c <- s["config"];
        list<map<string,unknown>> robots <- s["robots"];
        list<map<string,unknown>> jobs <- s["jobs"];
        list<map<string,unknown>> events <- [];
        s["events"] <- events;
        float clock <- ranr_robot_num(s, "clock", 0.0);
        assert until = until and abs(until) < 1e300 and until >= clock;
        float cap_kwh <- float(c["capacity_kwh"]);
        float target_soc <- float(c["recharge_target_soc"]);
        float transfer_eff <- float(c["transfer_efficiency"]);
        float dock_eff <- float(c["dock_efficiency"]);
        float ev_power_kw <- float(c["ev_power_kw"]);
        float dock_power_kw <- float(c["dock_power_kw"]);
        float grid_limit_kw <- float(c["grid_limit_kw"]);
        float service_factor <- ranr_robot_num(c, "service_factor", 1.0);
        float grid_factor <- ranr_robot_num(c, "grid_factor", 1.0);
        float speed_mps <- float(c["speed_mps"]);
        float move_kwh_m <- float(c["movement_kwh_per_m"]);
        float metric_from <- ranr_robot_num(c, "metric_from_seconds", 0.0);
        float metric_until <- ranr_robot_num(c, "metric_until_seconds", 1e100);

        int iteration <- 0;
        loop while: true {
            assert iteration < 1000000;
            iteration <- iteration + 1;
            bool changed <- ranr_robot_settle(s, c, robots, jobs, events, clock);
            if changed { continue; }
            if clock >= until { break; }
            float next_t <- until;
            int recharging <- 0;
            loop r over: robots { if ranr_robot_text(r, "state", "IDLE") = "RECHARGING" { recharging <- recharging + 1; } }
            loop j over: jobs {
                if ranr_robot_job_active(j) {
                    float jat <- ranr_robot_num(j, "at", 0.0);
                    float jstop <- ranr_robot_num(j, "stop", 1e100);
                    if jat > clock { next_t <- min(next_t, jat); }
                    if jstop > clock { next_t <- min(next_t, jstop); }
                }
            }
            float gr <- recharging = 0 ? 0.0 : min(dock_power_kw, grid_limit_kw * grid_factor / recharging);
            loop r over: robots {
                string st <- ranr_robot_text(r, "state", "IDLE");
                float due <- ranr_robot_num(r, "due", -1.0);
                if due > clock { next_t <- min(next_t, due); }
                if st = "CHARGING_EV" {
                    map<string,unknown> j <- ranr_robot_find_job(jobs, ranr_robot_text(r, "job", ""));
                    float ep <- service_factor * min(ev_power_kw, ranr_robot_num(j, "max_kw", 0.0));
                    if ep > 0.0 {
                        next_t <- min(next_t, ranr_robot_boundary(clock, ranr_robot_num(j, "remaining", 0.0) * 3600.0 / (transfer_eff * ep)));
                    }
                }
                if st = "RECHARGING" and gr > 0.0 {
                    next_t <- min(next_t, ranr_robot_boundary(clock, (cap_kwh * target_soc - ranr_robot_num(r, "energy", 0.0)) * 3600.0 / (dock_eff * gr)));
                }
            }
            if next_t <= clock { next_t <- ranr_robot_next_up(clock); }
            assert next_t <= until;
            float dt <- next_t - clock;
            float observed <- max(0.0, min(next_t, metric_until) - max(clock, metric_from));
            loop r over: robots {
                string st <- ranr_robot_text(r, "state", "IDLE");
                string metric <- st = "CHARGING_EV" ? "service_seconds" : (st = "RECHARGING" ? "recharge_seconds" : (st = "WAITING_FOR_DOCK" ? "dock_wait_seconds" : ((st = "MOVING_TO_EV" or st = "MOVING_TO_DOCK") ? "travel_seconds" : "other_seconds")));
                s[metric] <- ranr_robot_num(s, metric, 0.0) + observed;
                r[metric] <- ranr_robot_num(r, metric, 0.0) + observed;
                r["lifetime_" + metric] <- ranr_robot_num(r, "lifetime_" + metric, 0.0) + dt;
                if st = "MOVING_TO_EV" or st = "MOVING_TO_DOCK" {
                    float rem <- ranr_robot_num(r, "remaining_distance", 0.0);
                    float d <- min(rem, speed_mps * dt);
                    float left <- d;
                    float rx <- ranr_robot_num(r, "x", 0.0);
                    float ry <- ranr_robot_num(r, "y", 0.0);
                    float tx <- ranr_robot_num(r, "tx", 0.0);
                    float ty <- ranr_robot_num(r, "ty", 0.0);
                    float dx <- min(abs(tx - rx), left);
                    if tx > rx { rx <- rx + dx; } else if tx < rx { rx <- rx - dx; }
                    left <- left - dx;
                    if ty > ry { ry <- ry + left; } else if ty < ry { ry <- ry - left; }
                    r["x"] <- rx; r["y"] <- ry;
                    r["remaining_distance"] <- max(0.0, rem - d);
                    float mkwh <- d * move_kwh_m;
                    r["energy"] <- ranr_robot_num(r, "energy", 0.0) - mkwh;
                    s["movement_kwh"] <- ranr_robot_num(s, "movement_kwh", 0.0) + mkwh;
                    s["movement_m"] <- ranr_robot_num(s, "movement_m", 0.0) + d;
                    r["movement_m"] <- ranr_robot_num(r, "movement_m", 0.0) + d;
                    r["movement_kwh"] <- ranr_robot_num(r, "movement_kwh", 0.0) + mkwh;
                } else if st = "CHARGING_EV" {
                    map<string,unknown> j <- ranr_robot_find_job(jobs, ranr_robot_text(r, "job", ""));
                    float ep <- service_factor * min(ev_power_kw, ranr_robot_num(j, "max_kw", 0.0));
                    float e <- min(ranr_robot_num(j, "remaining", 0.0), transfer_eff * ep * dt / 3600.0);
                    float out_kwh <- e / transfer_eff;
                    j["remaining"] <- max(0.0, ranr_robot_num(j, "remaining", 0.0) - e);
                    j["delivered"] <- ranr_robot_num(j, "delivered", 0.0) + e;
                    r["energy"] <- ranr_robot_num(r, "energy", 0.0) - out_kwh;
                    s["ev_kwh"] <- ranr_robot_num(s, "ev_kwh", 0.0) + e;
                    s["transfer_loss_kwh"] <- ranr_robot_num(s, "transfer_loss_kwh", 0.0) + out_kwh - e;
                    r["ev_kwh"] <- ranr_robot_num(r, "ev_kwh", 0.0) + e;
                    r["transfer_loss_kwh"] <- ranr_robot_num(r, "transfer_loss_kwh", 0.0) + out_kwh - e;
                } else if st = "RECHARGING" {
                    float grid <- min(gr * dt / 3600.0, (cap_kwh * target_soc - ranr_robot_num(r, "energy", 0.0)) / dock_eff);
                    float stored <- dock_eff * grid;
                    r["energy"] <- min(cap_kwh * target_soc, ranr_robot_num(r, "energy", 0.0) + stored);
                    s["grid_kwh"] <- ranr_robot_num(s, "grid_kwh", 0.0) + grid;
                    s["dock_loss_kwh"] <- ranr_robot_num(s, "dock_loss_kwh", 0.0) + grid - stored;
                    r["grid_kwh"] <- ranr_robot_num(r, "grid_kwh", 0.0) + grid;
                    r["dock_loss_kwh"] <- ranr_robot_num(r, "dock_loss_kwh", 0.0) + grid - stored;
                }
                float re <- ranr_robot_num(r, "energy", 0.0);
                assert re >= -1e-8 and re <= cap_kwh + 1e-8;
            }
            clock <- next_t;
            s["clock"] <- clock;
        }
    }
    map<string,unknown> ranr_robot_initialize(map<string,unknown> inp) {
        map<string,unknown> in_cfg <- inp["config"];
        map<string,unknown> c <- ranr_robot_copy_flat(in_cfg);
        loop k over: ["robots", "parking", "docks", "capacity_kwh", "ev_power_kw", "dock_power_kw", "speed_mps", "layout_columns", "bay_spacing_m", "dock_spacing_m"] {
            float v <- ranr_robot_num(c, k, -1.0);
            assert v = v and abs(v) < 1e300 and v > 0.0;
        }
        loop k over: ["robots", "parking", "docks", "layout_columns"] {
            float v <- ranr_robot_num(c, k, 0.0);
            assert abs(v - round(v)) < 1e-12;
        }
        loop k over: ["movement_kwh_per_m", "connect_seconds", "disconnect_seconds", "grid_limit_kw"] {
            float v <- ranr_robot_num(c, k, -1.0);
            assert v = v and abs(v) < 1e300 and v >= 0.0;
        }
        loop k over: ["initial_soc", "recharge_target_soc", "transfer_efficiency", "dock_efficiency"] {
            float v <- ranr_robot_num(c, k, 0.0);
            assert v > 0.0 and v <= 1.0;
        }
        assert ranr_robot_num(c, "reserve_soc", -1.0) >= 0.0 and ranr_robot_num(c, "reserve_soc", 1.0) < ranr_robot_num(c, "recharge_target_soc", 0.0);
        c["service_factor"] <- 1.0;
        c["grid_factor"] <- 1.0;
        list<map<string,unknown>> robots <- [];
        int n_robots <- int(ranr_robot_num(c, "robots", 0.0));
        int n_docks <- int(ranr_robot_num(c, "docks", 1.0));
        float cap_kwh <- ranr_robot_num(c, "capacity_kwh", 0.0);
        float init_soc <- ranr_robot_num(c, "initial_soc", 1.0);
        float dock_sp <- ranr_robot_num(c, "dock_spacing_m", 0.0);
        loop i from: 0 to: n_robots - 1 {
            map<string,unknown> r <- [];
            r["id"] <- i;
            r["energy"] <- cap_kwh * init_soc;
            r["state"] <- "IDLE";
            r["x"] <- (i mod n_docks) * dock_sp;
            r["y"] <- 0.0;
            r["due"] <- -1.0;
            r["job"] <- "";
            r["dock"] <- -1;
            r["remaining_distance"] <- 0.0;
            robots << r;
        }
        map<string,unknown> state <- [];
        state["schema"] <- "mobile-robot-service-v1";
        state["telemetry_schema"] <- "robot-telemetry-v1";
        state["config"] <- c;
        state["clock"] <- ranr_robot_num(inp, "at", 0.0);
        state["robots"] <- robots;
        state["jobs"] <- [];
        state["events"] <- [];
        state["initial_kwh"] <- n_robots * cap_kwh * init_soc;
        state["grid_kwh"] <- 0.0;
        state["ev_kwh"] <- 0.0;
        state["movement_kwh"] <- 0.0;
        state["movement_m"] <- 0.0;
        state["transfer_loss_kwh"] <- 0.0;
        state["dock_loss_kwh"] <- 0.0;
        return state;
    }
    map<string,unknown> ranr_robot_engine(map<string,unknown> inp) {
        string act <- ranr_robot_text(inp, "action", "advance");
        if act = "initialize" { return ranr_robot_initialize(inp); }
        if act = "shadow" {
            map<string,unknown> in_st <- inp["state"];
            map<string,unknown> state <- ranr_robot_clone_state(in_st);
            float base_clock <- ranr_robot_num(state, "clock", 0.0);
            list<map<string,unknown>> jobs <- state["jobs"];
            if "resolutions" in inp.keys and inp["resolutions"] != nil {
                list<map<string,unknown>> in_res <- inp["resolutions"];
                loop res over: in_res {
                    if ranr_robot_text(res, "status", "") = "cancelled" {
                        string rtok <- ranr_robot_text(res, "token", "");
                        if rtok != "" {
                            loop j over: jobs {
                                if ranr_robot_text(j, "token", "") = rtok {
                                    j["stop"] <- min(ranr_robot_num(j, "stop", 1e100), max(base_clock, 60.0 * ranr_robot_num(res, "at", 0.0)));
                                }
                            }
                        }
                    }
                }
            }
            list<string> ids <- [];
            int idx <- 0;
            if "jobs" in inp.keys and inp["jobs"] != nil {
                list<map<string,unknown>> in_jobs <- inp["jobs"];
                loop src over: in_jobs {
                    map<string,unknown> j <- ranr_robot_copy_flat(src);
                    string jid <- "forecast:" + string(idx);
                    idx <- idx + 1;
                    ids << jid;
                    j["id"] <- jid;
                    j["at"] <- base_clock + 60.0 * ranr_robot_num(j, "at", 0.0);
                    j["stop"] <- base_clock + 60.0 * ranr_robot_num(j, "service_until", 1e100);
                    do ranr_robot_add_job(jobs, base_clock, j);
                }
            }
            state["jobs"] <- jobs;
            float end_s <- base_clock + 60.0 * ranr_robot_num(inp, "until_minutes", 1e6);
            do ranr_robot_advance(state, end_s);
            map<string,unknown> c <- state["config"];
            list<float> waits <- [];
            list<float> services <- [];
            float total <- 0.0;
            loop j over: jobs {
                float st <- ranr_robot_num(j, "start", -1.0);
                float fin <- ranr_robot_num(j, "finish", -1.0);
                float w <- st >= 0.0 ? max(0.0, st - ranr_robot_num(j, "at", 0.0)) / 60.0 : max(0.0, min(end_s, fin >= 0.0 ? fin : end_s) - ranr_robot_num(j, "at", 0.0)) / 60.0;
                total <- total + w;
            }
            loop jid over: ids {
                map<string,unknown> j <- ranr_robot_find_job(jobs, jid);
                if !empty(j) {
                    float st <- ranr_robot_num(j, "start", -1.0);
                    float fin <- ranr_robot_num(j, "finish", -1.0);
                    waits << (st >= 0.0 ? max(0.0, st - ranr_robot_num(j, "at", 0.0)) / 60.0 : max(0.0, min(end_s, fin >= 0.0 ? fin : end_s) - ranr_robot_num(j, "at", 0.0)) / 60.0);
                    services << (st >= 0.0 and fin >= 0.0 ? (fin - st) / 60.0 : 60.0 * ranr_robot_num(j, "energy", 0.0) / (ranr_robot_num(c, "transfer_efficiency", 0.9) * min(ranr_robot_num(c, "ev_power_kw", 0.0), ranr_robot_num(j, "max_kw", 0.0))));
                }
            }
            map<string,unknown> out <- [];
            out["waits"] <- waits;
            out["services"] <- services;
            out["total"] <- total;
            out["state"] <- state;
            return out;
        }
        map<string,unknown> in_st <- inp["state"];
        map<string,unknown> state <- ranr_robot_clone_state(in_st);
        float base_clock <- ranr_robot_num(state, "clock", 0.0);
        list<map<string,unknown>> jobs <- state["jobs"];
        map<string,unknown> c <- state["config"];
        if "jobs" in inp.keys and inp["jobs"] != nil {
            list<map<string,unknown>> in_jobs <- inp["jobs"];
            loop j over: in_jobs {
                do ranr_robot_add_job(jobs, base_clock, j);
            }
        }
        state["jobs"] <- jobs;
        if act = "cancel" {
            string jid <- ranr_robot_text(inp, "id", "");
            loop j over: jobs {
                if ranr_robot_text(j, "id", "") = jid and ranr_robot_job_active(j) {
                    j["stop"] <- base_clock;
                }
            }
        }
        if "service_factor" in inp.keys { c["service_factor"] <- ranr_robot_num(inp, "service_factor", 1.0); }
        if "grid_factor" in inp.keys { c["grid_factor"] <- ranr_robot_num(inp, "grid_factor", 1.0); }
        do ranr_robot_advance(state, ranr_robot_num(inp, "until", base_clock));
        return state;
    }
}
