model mobility

global {
    bool ranr_phase_trace <- false;
    action ranr_phase_record(vehicle observed,string phase) {}
    float step <- 1.0 #s;
    bool keyed_driving <- false;
    bool ranr_coupled_physics <- false;
    float ranr_physical_substep <- 1.0;
    // Explicit event context; never assign to GAMA time/step/cycle.
    float ranr_physical_event_at <- -1.0;
    float ranr_event_minutes -> ranr_physical_event_at>=0.0 ? ranr_physical_event_at : time/60.0;
    float ranr_physics_until <- 0.0;
    int ranr_physical_substeps <- 0;
    int ranr_physical_drive_calls <- 0;
    float mobility_master_seed <- -1.0;
    float mobility_seed -> mobility_master_seed>=0.0 ? mobility_master_seed : float(seed);
    bool mobility_cache_distances <- true;
    graph road_network;
    list<intersection> access_intersections <- [];
    float lane_width <- 1.0;
    float vehicle_icon_size_px <- 40.0;
    int batter_insufficient <- 0;
    list<point> lost_car_location <- [];
    int day_counter <- 1;
    float initial_hour <- 0.0;
    float schedule_start_hour <- 0.0;
    // Daily schedules use clock time; sessions and physics retain elapsed seconds.
    float simulation_hour -> schedule_start_hour + time / 3600.0;
    // Elapsed hours are cumulative; only the minute field rolls over at 60.
    string elapsed_clock_hm -> format_elapsed_hm(time);
    string format_elapsed_hm(float elapsed_seconds) {
        int elapsed_minutes <- int(floor(max(0.0,elapsed_seconds)/60.0));
        int elapsed_hours <- int(elapsed_minutes/60);
        int minute_part <- elapsed_minutes mod 60;
        return (elapsed_hours < 10 ? "0" : "") + string(elapsed_hours) + ":" +
            (minute_part < 10 ? "0" : "") + string(minute_part);
    }
    float car_speed <- rnd(50.0,60.0);
    float ele_car_speed <- rnd(40.0,50.0);
    float day_hour <- (day_counter - 1) * 24.0 update: (day_counter - 1) * 24.0;
    bool half <- true;
    list<int> CHARGING_RATES <- [250, 180, 150, 60, 30, 11];

    float keyed_uniform(float master, int domain, int entity, int draw) {
        float modulus <- 2147483647.0;
        float value <- 1.0 + abs(master)-floor(abs(master)/(modulus-1.0))*(modulus-1.0);
        loop part over: [domain,entity,draw] {
            value <- value*48271.0+float(part)+1.0; value <- value-floor(value/modulus)*modulus;
            value <- value*16807.0+1.0; value <- value-floor(value/modulus)*modulus;
        }
        loop mixing from: 1 to: 3 {
            float high <- float(floor(value/32768.0)); float low <- value-high*32768.0;
            float square <- high*high*32768.0; square <- square-floor(square/modulus)*modulus;
            square <- square*32768.0+2.0*high*low*32768.0+low*low;
            value <- square-floor(square/modulus)*modulus;
            value <- value*16807.0+1.0; value <- value-floor(value/modulus)*modulus;
        }
        return max(1e-12,min(1.0-1e-12,value/modulus));
    }
    list<building> buildings_type_1;
    list<building> buildings_type_2;
    list<building> buildings_type_3;

    float road_speed_factor(road link) {
        return link = nil ? 1.0 : (keyed_driving ? max(0.1,min(1.0,1.0-length(link.all_agents)/max(1.0,link.capacity))) : max(0.1,min(1.0,link.speed_coeff)));
    }
    map<string,unknown> ranr_clock_state(vehicle v) {
        return ["rng_usage"::0,"rng_usage_available"::false,
            "last_change"::v.ranr_last_lane_change_physical_seconds,
            "last_clock"::v.ranr_lane_clock_observed_seconds,
            "lane_changes"::v.ranr_physical_lane_changes,
            "elapsed"::v.time_since_lane_change];
    }

    init {
        assert initial_hour >= 0.0 and initial_hour < 24.0;
        schedule_start_hour <- initial_hour;
    }
}

species intersection schedules: [] skills: [intersection_skill] {

    aspect base {
        draw circle(10) color: #green;
    }
}

species road schedules: (keyed_driving ? [] : list(road)) skills: [road_skill] {
    string osm_id <- "";
    string other_tags <- "";
    int ranr_road_direction <- 0;
    string type;
    bool chargeroad;
    int num_lanes <- 4;
    float capacity;
    int nb_vehicles -> length(all_agents);
    float speed_coeff <- 1.0 min: 0.1 update: 1.0 - (nb_vehicles / capacity);

    init {
        if (!chargeroad){
            capacity <- 1 + (num_lanes * shape.perimeter / 3);
        }
    }

}

species vehicle skills: [driving] parallel:false {
    // GAMA1.9.3 MovingSkill and DrivingSkill declare conflicting speed defaults
    // (1 and 0 m/s). Vehicles start parked; set this explicitly for every frontend.
    float speed <- 0.0;
    int mobility_id <- index;
    float ranr_last_lane_change_physical_seconds <- -1.0;
    float ranr_lane_clock_observed_seconds <- -1.0;
    int ranr_physical_lane_changes <- 0;
    float ranr_leading_distance <- 1000000.0;
    // Armed at the original movement reflex: activities prepared later cannot
    // depart retroactively in that interval. Re-armed once per world tick.
    bool ranr_motion_armed <- false;
    bool ranr_inbound <- false;
    bool ranr_stranded <- false;
    bool ranr_energy_hold <- false;
    bool ranr_exiting <- false;
    int ranr_exit_id <- -1;
    float ranr_depart_at <- -1.0;
    string ranr_vehicle_kind <- "car";
    float ranr_lifetime_metres <- 0.0;
    float ranr_lifetime_charged_kwh <- 0.0;
    float mobility_nominal_speed -> car_speed;
    path mobility_cached_path;
    list<float> mobility_path_suffix <- [];
    string type;
    building target;
    building work_place <- one_of(buildings_type_2);
    point shift_pt <- location;
    bool at_home <- true;
    building temp_target <- nil;
    bool is_ev <- false;
    float day_start <- rnd(5.0 + day_hour, 7.0 + day_hour);
    float day_end <- rnd(20.0 + day_hour, 24.0 + day_hour);
    float taxi_end <- rnd(20.0 + day_hour, 24.0 + day_hour);
    int schedule_day <- day_counter;
    building home <- nil;
    bool day_end_time <- true;
    bool day_start_time <- false;
    bool needs_charging <- false;
    bool is_charging <- false;
    bool is_work_car <- false;
    bool is_entertainment_car <- false;
    bool has_lunch <- false;
    float wait_until <- -1.0;
    bool wait <- false;
    float entertain_time1 <- rnd(8.0 + day_hour, 11.0 + day_hour);
    float entertain_time2 <- rnd(13.0 + day_hour, 17.0 + day_hour);
    float entertain_time3 <- rnd(18.0 + day_hour, 22.0 + day_hour);
    bool eating <- false;
    image_file my_icon;
    float size <- 10.0;

    init {
        mobility_id <- (is_ev ? 10000 : 0)+index;
        proba_respect_priorities <- 0.0;
        proba_respect_stops <- [1.0];
        proba_use_linked_road <- 0.0;
        lane_change_limit <- 2;
        linked_lane_limit <- 0;
        if (home = nil){
            home <- building closest_to self;
        }

    }
    aspect icon {
        // Screen size keeps the original car images visible at city-wide zoom.
        // Convert each axis separately: a wide display can stretch the world.
        float icon_width <- vehicle_icon_size_px * world.shape.width / max(1.0, #display_width);
        float icon_height <- vehicle_icon_size_px * 9.0 / 16.0 * world.shape.height / max(1.0, #display_height);
        draw my_icon size: {icon_width, icon_height};
    }

    bool mobility_flip(float probability,int draw) {
        return keyed_driving ? world.keyed_uniform(mobility_seed,701,mobility_id,int(round(time))*31+draw)<probability : flip(probability);
    }
    float mobility_range(float low,float high,int draw) {
        return keyed_driving ? low+(high-low)*world.keyed_uniform(mobility_seed,702,mobility_id,int(round(time))*31+draw) : rnd(low,high);
    }
    building mobility_building(list<building> candidates,int draw) {
        if empty(candidates) { return nil; }
        return keyed_driving ? candidates[min(length(candidates)-1,int(world.keyed_uniform(mobility_seed,703,mobility_id,int(round(time))*31+draw)*length(candidates)))] : one_of(candidates);
    }
    reflex work_vehicle_behavior when: is_work_car and !ranr_inbound and !ranr_stranded {
        if world.ranr_phase_trace { ask world { do ranr_phase_record(myself,"work_before"); } }


        // Morning commute (6h–9h)
        if (day_start_time and target = nil and final_target = nil and !needs_charging) {
            target <- work_place; // Workplaces
            do compute_path graph: road_network target: target.closest_intersection;
            wait <- true;
            at_home <- false;
        }

        // Lunch break at 12h
        if (simulation_hour >= day_hour + 12 and simulation_hour < day_hour + 13 and has_lunch = false and final_target = nil and !needs_charging) {
            if (mobility_flip(0.5,1)) {
                temp_target <- target;
                target <- keyed_driving ? (buildings_type_3 closest_to self) : one_of(buildings_type_3 closest_to self); // Food/entertainment
                has_lunch <- true;
                wait <- false;

                do compute_path graph: road_network target: target.closest_intersection;
            } else {
                has_lunch <- true;
            }
        }

        // Return from lunch
        if (has_lunch and final_target = nil and temp_target != nil and !needs_charging) {
            target <- temp_target;
            temp_target <- nil;
            do  compute_path graph: road_network target: target.closest_intersection;
        }

        // Native compute_path snaps to a source vertex. Finish the current trip
        // before an activity schedule can replace it, including a late return home.
        if (wait_until >= 0 and simulation_hour >= wait_until and final_target = nil and !needs_charging) {
            has_lunch <- false;
            target <- home;
            at_home <- true;
            wait_until <- -1.0;
            do compute_path graph: road_network target: target.closest_intersection;

        }

        // End of day
        if (day_end_time and final_target = nil and not at_home and !needs_charging) {
            if (mobility_flip(0.5,2)) {
                target <- mobility_building(buildings_type_3,3); // Go eat out
                wait_until <- simulation_hour + mobility_range(0.5,1.0,4);
            } else {
                target <- home; // Go home
                at_home <- true;
                has_lunch <- false;
            }
            do compute_path graph: road_network target: target.closest_intersection;
        }

        if (simulation_hour > day_hour + 23.5) {
            target <- nil;
        }

        if world.ranr_phase_trace { ask world { do ranr_phase_record(myself,"work_after"); } }
    }

    reflex entertainment_behavior when: is_entertainment_car and !ranr_inbound and !ranr_stranded {

        // Only act if not already going somewhere
        if (final_target = nil and wait_until < simulation_hour and !needs_charging) {
            // Time windows: morning, afternoon, evening
            if ((simulation_hour >= entertain_time1 and simulation_hour <= entertain_time1 + step/3600.0 ) or
            (simulation_hour >= entertain_time2 and simulation_hour < day_hour + 17.0 and not eating) or
            (simulation_hour >= entertain_time3 and simulation_hour <= entertain_time3 + step/3600.0)) {

                if (mobility_flip(0.5,5)) {
                    target <- mobility_building(buildings_type_3,6);
                    do compute_path graph: road_network target: target.closest_intersection;
                    wait_until <- simulation_hour + mobility_range(1.0,3.0,7); // wait 1–3 hours
                }

                // Lunchtime
            } else if (simulation_hour >= day_hour + 12 and simulation_hour < day_hour + 13) {
                if (mobility_flip(0.5,8)) {
                    target <- keyed_driving ? (buildings_type_3 closest_to self) : one_of(buildings_type_3 closest_to self); // go out to eat
                    do compute_path graph: road_network target: target.closest_intersection;
                    wait_until <- simulation_hour + mobility_range(0.5,1.5,9);
                    eating <- true;
                }
            }
        }
        if (simulation_hour > day_hour + 13) {
            eating <- false;
        }
        // Go home after waiting
        if (wait_until >= 0 and simulation_hour >= wait_until and final_target = nil and !needs_charging) {
            target <- home;
            do compute_path graph: road_network target: home.closest_intersection;
            wait_until <- -1.0;
        }
    }

    action reset_daily_schedule {
        float day_offset <- (day_counter - 1) * 24.0;
        day_start <- keyed_driving ? day_offset+5.0+2.0*world.keyed_uniform(mobility_seed,704,mobility_id,day_counter*8+0) : rnd(5.0 + day_offset, 7.0 + day_offset);
        day_end <- keyed_driving ? day_offset+20.0+4.0*world.keyed_uniform(mobility_seed,704,mobility_id,day_counter*8+1) : rnd(20.0 + day_offset, 24.0 + day_offset);
        taxi_end <- keyed_driving ? day_offset+20.0+4.0*world.keyed_uniform(mobility_seed,704,mobility_id,day_counter*8+2) : rnd(20.0 + day_offset, 24.0 + day_offset);
        entertain_time1 <- keyed_driving ? day_offset+8.0+3.0*world.keyed_uniform(mobility_seed,704,mobility_id,day_counter*8+3) : rnd(8.0 + day_offset, 11.0 + day_offset);
        entertain_time2 <- keyed_driving ? day_offset+13.0+4.0*world.keyed_uniform(mobility_seed,704,mobility_id,day_counter*8+4) : rnd(13.0 + day_offset, 17.0 + day_offset);
        entertain_time3 <- keyed_driving ? day_offset+18.0+4.0*world.keyed_uniform(mobility_seed,704,mobility_id,day_counter*8+5) : rnd(18.0 + day_offset, 22.0 + day_offset);
        day_start_time <- false;
        day_end_time <- true;
        has_lunch <- false;
        eating <- false;
        wait_until <- -1.0;
        schedule_day <- day_counter;
    }
    reflex update_schedule {
        if world.ranr_phase_trace { ask world { do ranr_phase_record(myself,"schedule_before"); } }

        if schedule_day != day_counter { do reset_daily_schedule; }
        if (simulation_hour > day_start and day_start_time = false){
            day_start_time <- true;
            day_end_time <- false;
        }
        if (simulation_hour > day_end and day_end_time = false) {
            day_end_time <- true;
            day_start_time <- false;
        }
        if world.ranr_phase_trace { ask world { do ranr_phase_record(myself,"schedule_after"); } }
    }

    reflex move {
        if world.ranr_phase_trace { ask world { do ranr_phase_record(myself,"move_before"); } }

        ranr_motion_armed <- final_target!=nil and !ranr_stranded;
        if !ranr_coupled_physics and ranr_motion_armed { do ranr_move_interval(step,time); }
        if world.ranr_phase_trace { ask world { do ranr_phase_record(myself,"move_after"); } }
    }
    action ranr_observe_clock(float physical_seconds) {
        if !(physical_seconds = physical_seconds and abs(physical_seconds) < 1e300 and physical_seconds >= 0.0) {
            error "Invalid physical timestamp";
        }
        if ranr_lane_clock_observed_seconds >= 0.0 and physical_seconds < ranr_lane_clock_observed_seconds - 1e-9 {
            error "Physical lane clock reversed";
        }
        float last_c <- (ranr_lane_clock_observed_seconds >= 0.0) ? ranr_last_lane_change_physical_seconds : (physical_seconds - time_since_lane_change);
        if !(last_c = last_c and abs(last_c) < 1e300 and last_c <= physical_seconds + 1e-9) {
            error "Invalid last lane-change timestamp";
        }
        ranr_last_lane_change_physical_seconds <- last_c;
        ranr_lane_clock_observed_seconds <- physical_seconds;
        time_since_lane_change <- max(0.0, physical_seconds - last_c);
    }
    action ranr_changed_lane(float physical_seconds) {
        ranr_last_lane_change_physical_seconds <- physical_seconds;
        ranr_physical_lane_changes <- ranr_physical_lane_changes + 1;
        time_since_lane_change <- 0.0;
    }
    float ranr_idm_accel(road r, float gap, float lead_speed) {
        float desired_speed <- min(max_speed, speed_coeff * r.maxspeed);
        float denom_acc <- 2.0 * sqrt(max_acceleration * max_deceleration);
        float desired_gap <- min_safety_distance + max(0.0,
            speed * time_headway + (denom_acc > 0.0 ? speed * (speed - lead_speed) / denom_acc : 0.0));
        if gap <= 0.0 {
            if desired_gap > 0.0 { return -1e308; }
            return desired_speed > 0.0 ? max_acceleration * (1.0 - (speed / desired_speed) ^ delta_idm) : (speed > 0.0 ? -1e308 : max_acceleration);
        }
        if desired_speed <= 0.0 {
            return speed > 0.0 ? -1e308 : max_acceleration * (1.0 - (desired_gap / gap) ^ 2.0);
        }
        return max_acceleration * (1.0 - (speed / desired_speed) ^ delta_idm - (desired_gap / gap) ^ 2.0);
    }
    map<string,unknown> ranr_find_neighbor_on_road(road r, int lane, bool is_leader) {
        int n_lanes <- r.num_lanes;
        float r_len <- r.shape.perimeter;
        list<agent> agents_on_r <- r.all_agents;
        map<string,unknown> none <- [];
        if empty(agents_on_r) { return none; }
        agent best_agent <- nil;
        float best_gap <- 1e300;
        bool best_same_dir <- false;
        loop offset from: 0 to: num_lanes_occupied - 1 {
            int check_lane <- lane + offset;
            bool is_linked <- check_lane >= n_lanes;
            bool opp <- violating_oneway ? !is_linked : is_linked;
            float my_pos <- !opp ? distance_to_current_target : (r_len - distance_to_current_target);
            vehicle cand <- nil;
            float cand_pos <- 0.0;
            bool cand_set <- false;
            loop a over: agents_on_r {
                if a = self or dead(a) { continue; }
                vehicle other <- vehicle(a);
                if check_lane < other.lowest_lane or check_lane >= other.lowest_lane + other.num_lanes_occupied { continue; }
                float other_pos <- !other.violating_oneway ? other.distance_to_current_target : (r_len - other.distance_to_current_target);
                if other_pos = my_pos {
                    return ["agent"::other, "dist"::-1.0, "same_dir"::false];
                }
                if is_leader {
                    if !opp {
                        if other_pos < my_pos and (!cand_set or other_pos > cand_pos) { cand <- other; cand_pos <- other_pos; cand_set <- true; }
                    } else {
                        if other_pos > my_pos and (!cand_set or other_pos < cand_pos) { cand <- other; cand_pos <- other_pos; cand_set <- true; }
                    }
                } else {
                    if !opp {
                        if other_pos > my_pos and (!cand_set or other_pos < cand_pos) { cand <- other; cand_pos <- other_pos; cand_set <- true; }
                    } else {
                        if other_pos < my_pos and (!cand_set or other_pos > cand_pos) { cand <- other; cand_pos <- other_pos; cand_set <- true; }
                    }
                }
            }
            if cand != nil {
                bool same_dir <- current_target = cand.current_target;
                float g <- abs(cand_pos - my_pos) - 0.5 * vehicle_length - 0.5 * cand.vehicle_length;
                if g < 0.0 { return ["agent"::cand, "dist"::g, "same_dir"::same_dir]; }
                if g < best_gap { best_gap <- g; best_agent <- cand; best_same_dir <- same_dir; }
            }
        }
        if best_agent != nil { return ["agent"::best_agent, "dist"::best_gap, "same_dir"::best_same_dir]; }
        return none;
    }
    map<string,unknown> ranr_find_leader(int lane) {
        if current_road != nil {
            road cr <- road(current_road);
            int total_lanes <- cr.num_lanes + (cr.linked_road != nil ? road(cr.linked_road).num_lanes : 0);
            if lane <= total_lanes - num_lanes_occupied {
                map<string,unknown> nb <- ranr_find_neighbor_on_road(cr, lane, true);
                if !empty(nb) { return nb; }
            }
        }
        road nr <- next_road != nil ? road(next_road) : nil;
        if nr = nil or !ready_to_cross(node: current_target, new_road: nr) {
            return ["agent"::current_target, "dist"::(distance_to_current_target + min_safety_distance), "same_dir"::false];
        }
        bool rev_nr <- current_target = nr.target_node;
        agent nr_target <- rev_nr ? nr.source_node : nr.target_node;
        int nr_lanes <- nr.num_lanes;
        int linked_lim <- (proba_use_linked_road = 0.0 or nr.linked_road = nil) ? 0 : (linked_lane_limit = -1 ? road(nr.linked_road).num_lanes : min(linked_lane_limit, road(nr.linked_road).num_lanes));
        int base_lane <- min(lane, nr_lanes + linked_lim - num_lanes_occupied);
        float nr_len <- nr.shape.perimeter;
        list<agent> agents_on_nr <- nr.all_agents;
        agent best_agent <- nil;
        float best_gap <- 1e300;
        bool best_same_dir <- false;
        if !empty(agents_on_nr) {
            loop offset from: 0 to: num_lanes_occupied - 1 {
                int check_lane <- base_lane + offset;
                vehicle cand <- nil;
                float best_entry <- 1e300;
                loop a over: agents_on_nr {
                    if a = self or dead(a) { continue; }
                    vehicle other <- vehicle(a);
                    if check_lane < other.lowest_lane or check_lane >= other.lowest_lane + other.num_lanes_occupied { continue; }
                    float other_pos <- !other.violating_oneway ? other.distance_to_current_target : (nr_len - other.distance_to_current_target);
                    float d_entry <- !rev_nr ? (nr_len - other_pos) : other_pos;
                    if d_entry < best_entry { best_entry <- d_entry; cand <- other; }
                }
                if cand != nil {
                    bool same_dir <- nr_target = cand.current_target;
                    float g <- distance_to_current_target + best_entry - 0.5 * vehicle_length - 0.5 * cand.vehicle_length;
                    if g < 0.0 { return ["agent"::cand, "dist"::g, "same_dir"::same_dir]; }
                    if g < best_gap { best_gap <- g; best_agent <- cand; best_same_dir <- same_dir; }
                }
            }
        }
        if best_agent != nil { return ["agent"::best_agent, "dist"::best_gap, "same_dir"::best_same_dir]; }
        return ["agent"::nil, "dist"::1000000.0, "same_dir"::false];
    }
    map<string,unknown> ranr_find_follower(int lane) {
        if current_road != nil {
            road cr <- road(current_road);
            int total_lanes <- cr.num_lanes + (cr.linked_road != nil ? road(cr.linked_road).num_lanes : 0);
            if lane <= total_lanes - num_lanes_occupied {
                map<string,unknown> nb <- ranr_find_neighbor_on_road(cr, lane, false);
                if !empty(nb) { return nb; }
            }
        }
        return ["agent"::nil, "dist"::1000000.0, "same_dir"::true];
    }
    map<string,unknown> ranr_choose_lane_mobil(road r, int cur_lowest_lane, float physical_seconds, float interval_seconds, bool use_explicit_clock) {
        if use_explicit_clock { do ranr_observe_clock(physical_seconds); }
        float proba_linked <- min(1.0, proba_use_linked_road * interval_seconds);
        int num_cur_lanes <- r.num_lanes;
        int linked_lim <- (proba_use_linked_road = 0.0 or r.linked_road = nil) ? 0 : (linked_lane_limit = -1 ? road(r.linked_road).num_lanes : min(linked_lane_limit, road(r.linked_road).num_lanes));
        int num_valid <- num_cur_lanes + linked_lim;
        if num_lanes_occupied > num_valid {
            error name + " occupies " + num_lanes_occupied + " lanes, unable to enter " + r.name;
        }
        int lower <- 0;
        int upper <- num_valid - num_lanes_occupied;
        if lane_change_limit != -1 {
            lower <- max(lower, cur_lowest_lane - lane_change_limit);
            upper <- min(upper, cur_lowest_lane + lane_change_limit);
        }
        map<string,unknown> leader_t <- ranr_find_leader(cur_lowest_lane);
        map<string,unknown> follower_t <- ranr_find_follower(cur_lowest_lane);
        agent cur_back <- !empty(follower_t) ? agent(follower_t["agent"]) : nil;
        float stay_accel <- -1e308;
        float lead_dist <- float(leader_t["dist"]);
        if lead_dist >= 0.0 {
            agent lead_v <- agent(leader_t["agent"]);
            bool lead_same <- bool(leader_t["same_dir"]);
            float lead_spd <- (lead_v != nil and (lead_v is vehicle)) ? vehicle(lead_v).speed : 0.0;
            lead_spd <- lead_same ? lead_spd : -lead_spd;
            leading_vehicle <- lead_v;
            leading_distance <- lead_dist;
            leading_speed <- lead_spd;
            follower <- cur_back;
            stay_accel <- ranr_idm_accel(r, lead_dist, lead_spd);
            if (lead_v != nil and (lead_v is intersection)) or time_since_lane_change < lane_change_cooldown {
                if use_explicit_clock { do ranr_observe_clock(physical_seconds); }
                else { time_since_lane_change <- time_since_lane_change + interval_seconds; }
                ranr_leading_distance <- lead_dist;
                return ["lane"::cur_lowest_lane, "accel"::stay_accel, "lead_dist"::lead_dist, "lead_spd"::lead_spd];
            }
        }
        int best_lane <- cur_lowest_lane;
        float best_accel <- stay_accel;
        float best_incentive <- 0.0;
        float best_ld <- lead_dist;
        float best_lspd <- leading_speed;
        loop tmp_lane from: lower to: upper {
            if tmp_lane = cur_lowest_lane or (!empty(allowed_lanes) and !(tmp_lane in allowed_lanes)) { continue; }
            if (cur_lowest_lane <= num_cur_lanes - num_lanes_occupied and tmp_lane > num_cur_lanes - num_lanes_occupied) and rnd(1.0) > proba_linked { continue; }
            map<string,unknown> new_lead_t <- ranr_find_leader(tmp_lane);
            map<string,unknown> new_fol_t <- ranr_find_follower(tmp_lane);
            float new_ld <- float(new_lead_t["dist"]);
            float new_fd <- float(new_fol_t["dist"]);
            if new_ld < 0.0 or new_fd < 0.0 { continue; }
            agent new_lv <- agent(new_lead_t["agent"]);
            bool new_lsame <- bool(new_lead_t["same_dir"]);
            float new_lspd <- (new_lv != nil and (new_lv is vehicle)) ? vehicle(new_lv).speed : 0.0;
            new_lspd <- new_lsame ? new_lspd : -new_lspd;
            float change_accel_m <- ranr_idm_accel(r, new_ld, new_lspd);
            float stay_accel_b <- 0.0;
            float change_accel_b <- 0.0;
            agent new_fv <- agent(new_fol_t["agent"]);
            if new_fv != nil and new_fv != cur_back and (new_fv is vehicle) {
                vehicle back_v <- vehicle(new_fv);
                if !(back_v.ranr_leading_distance < new_fd) {
                    stay_accel_b <- back_v.ranr_idm_accel(r, new_fd + vehicle_length + new_ld, new_lspd);
                    change_accel_b <- back_v.ranr_idm_accel(r, new_fd, speed);
                }
            }
            if change_accel_b <= -max_safe_deceleration { continue; }
            bool bias_cond <- right_side_driving ? (tmp_lane < cur_lowest_lane) : (tmp_lane > cur_lowest_lane);
            int bias_sign <- bias_cond ? 1 : -1;
            float incentive <- change_accel_m - stay_accel + politeness_factor * (change_accel_b - stay_accel_b) + acc_bias * bias_sign;
            if incentive > acc_gain_threshold and incentive > best_incentive {
                best_incentive <- incentive;
                best_lane <- tmp_lane;
                best_accel <- change_accel_m;
                best_ld <- new_ld;
                best_lspd <- new_lspd;
                leading_vehicle <- new_lv;
                leading_distance <- new_ld;
                leading_speed <- new_lspd;
                follower <- new_fv;
            }
        }
        if use_explicit_clock { do ranr_observe_clock(physical_seconds); }
        else { time_since_lane_change <- best_lane = cur_lowest_lane ? time_since_lane_change + interval_seconds : 0.0; }
        ranr_leading_distance <- best_ld;
        return ["lane"::best_lane, "accel"::best_accel, "lead_dist"::best_ld, "lead_spd"::best_lspd];
    }
    bool ranr_can_advance(float spd, float acc, float secs) {
        if acc <= -1e307 { return false; }
        float interval <- min(1.0, secs);
        if interval <= 0.0 { return false; }
        float stopping_t <- acc < 0.0 ? spd / (-acc) : interval;
        float elapsed <- min(interval, stopping_t);
        return spd * elapsed + 0.5 * acc * elapsed * elapsed > 0.0;
    }
    map<string,unknown> ranr_move_across_segments(float accel_in, float seconds_in, int lane, float budget_in, float initial_gap_in, float lead_spd_in) {
        float remaining <- seconds_in;
        float budget <- budget_in;
        float acc <- accel_in;
        float initial_rem <- distance_to_current_target;
        float initial_gap <- initial_gap_in;
        float lead_spd <- lead_spd_in;
        bool first_iter <- true;
        if acc <= -1e307 {
            float dummy <- force_move(lane: lane, acceleration: acc, time: seconds_in);
            speed <- 0.0;
            return ["remaining"::0.0, "budget"::budget];
        }
        loop while: remaining > 1e-12 {
            if !first_iter {
                float gap <- initial_gap - (initial_rem - distance_to_current_target);
                acc <- ranr_idm_accel(road(current_road), gap, lead_spd);
                ranr_leading_distance <- gap;
                leading_distance <- gap;
            }
            first_iter <- false;
            if budget <= 1e-10 { speed <- 0.0; return ["remaining"::0.0, "budget"::budget]; }
            float interval <- min(1.0, remaining);
            float gap <- initial_gap - (initial_rem - distance_to_current_target);
            if gap = gap and abs(gap) < 1e300 and gap > 0.0 {
                float pos_acc <- max(0.0, acc);
                float denom <- speed + sqrt(speed * speed + pos_acc * gap);
                if denom > 0.0 { interval <- min(interval, gap / denom); }
            }
            float v <- speed;
            float used <- acc < 0.0 ? min(interval, v / (-acc)) : interval;
            float proposed <- max(0.0, v * used + 0.5 * acc * used * used);
            if proposed > budget {
                float denom <- v + sqrt(max(0.0, v * v + 2.0 * acc * budget));
                interval <- denom > 0.0 ? min(interval, 2.0 * budget / denom) : 0.0;
            }
            if interval <= 0.0 { speed <- 0.0; return ["remaining"::0.0, "budget"::budget]; }
            float before_d <- distance_to_current_target;
            float init_spd <- speed;
            float fm_rem <- force_move(lane: lane, acceleration: acc, time: interval);
            float after_d <- distance_to_current_target;
            float dist_moved <- max(0.0, before_d - after_d);
            if budget < 1e200 { budget <- max(0.0, budget - dist_moved); }
            bool reached <- after_d <= 0.0;
            float elapsed <- interval;
            if reached {
                float disc <- max(0.0, init_spd * init_spd + 2.0 * acc * dist_moved);
                float denom <- init_spd + sqrt(disc);
                elapsed <- dist_moved = 0.0 ? 0.0 : (denom > 0.0 ? 2.0 * dist_moved / denom : interval);
                elapsed <- min(interval, max(0.0, elapsed));
            }
            speed <- max(0.0, init_spd + acc * elapsed);
            remaining <- max(0.0, remaining - elapsed);
            if budget <= 1e-10 { speed <- 0.0; return ["remaining"::0.0, "budget"::budget]; }
            if reached { return ["remaining"::remaining, "budget"::budget]; }
        }
        return ["remaining"::0.0, "budget"::budget];
    }
    bool ranr_drive_internal(float explicit_interval, float dist_budget, float physical_begin, bool use_explicit) {
        if use_explicit {
            if !(explicit_interval = explicit_interval and abs(explicit_interval) < 1e300 and explicit_interval >= 0.0 and physical_begin = physical_begin and abs(physical_begin) < 1e300 and physical_begin >= 0.0) {
                error "Finite positive driving interval required";
            }
            if !(dist_budget = dist_budget and dist_budget >= 0.0) {
                error "Invalid native distance budget";
            }
            do ranr_observe_clock(physical_begin);
            if explicit_interval = 0.0 {
                do ranr_observe_clock(physical_begin);
                return true;
            }
        }
        if current_path = nil { return false; }
        if current_index = -1 { next_road <- road(current_path.edges[0]); }
        float remaining <- step;
        if use_explicit {
            if explicit_interval > remaining + 1e-12 {
                error "Physical interval exceeds the registered world tick";
            }
            remaining <- explicit_interval;
        }
        float budget <- dist_budget;
        int transitions <- 0;
        bool ok <- true;
        loop while: remaining > 0.0 {
            transitions <- transitions + 1;
            if current_index = length(current_path.edges) - 1 and location = final_target.location {
                current_index <- -1; current_target <- nil; final_target <- nil; current_path <- nil;
                break;
            }
            map<string,unknown> choice <- [];
            if location = current_target.location {
                road nr <- next_road != nil ? road(next_road) : nil;
                if nr = nil {
                    if transitions > 1 { break; }
                    ok <- false; break;
                }
                bool rev <- location != nr.source_node.location;
                if !ready_to_cross(node: current_target, new_road: nr) { speed <- 0.0; break; }
                int req_lane <- choose_lane(new_road: nr);
                float phys_at <- use_explicit ? (physical_begin + explicit_interval - remaining) : time;
                choice <- ranr_choose_lane_mobil(nr, req_lane, phys_at, remaining, use_explicit);
                if empty(choice) { ok <- false; break; }
                float acc <- float(choice["accel"]);
                if !ranr_can_advance(speed, acc, remaining) {
                    speed <- 0.0;
                    if proba_block_node > 0.0 and current_road != nil and flip(proba_block_node) {
                        intersection node <- intersection(current_target);
                        if length(node.roads_in) > 1 {
                            list<agent> blocked <- node.roads_in where (each.location != nr.location);
                            if !empty(blocked) { node.block[self] <- blocked; }
                        }
                    }
                    break;
                }
                do on_entering_new_road;
                remaining <- external_factor_impact(new_road: nr, remaining_time: remaining);
                if remaining <= 0.0 { ok <- false; break; }
                int next_idx <- current_index + 1;
                agent next_tgt <- rev ? nr.source_node : nr.target_node;
                agent following_r <- next_idx < length(current_path.edges) - 1 ? agent(current_path.edges[next_idx + 1]) : nil;
                current_index <- next_idx;
                next_road <- following_r;
                current_target <- next_tgt;
                violating_oneway <- rev;
                do unregister;
                int chosen_lane <- int(choice["lane"]);
                ask nr { do register agent: myself lane: chosen_lane; }
            } else {
                float phys_at <- use_explicit ? (physical_begin + explicit_interval - remaining) : time;
                choice <- ranr_choose_lane_mobil(road(current_road), lowest_lane, phys_at, remaining, use_explicit);
                if empty(choice) { ok <- false; break; }
            }
            agent occ_road <- current_road;
            int occ_lane <- lowest_lane;
            float phys_at <- use_explicit ? (physical_begin + explicit_interval - remaining) : time;
            map<string,unknown> seg_res <- ranr_move_across_segments(float(choice["accel"]), remaining, int(choice["lane"]), budget, float(choice["lead_dist"]), float(choice["lead_spd"]));
            remaining <- float(seg_res["remaining"]);
            budget <- float(seg_res["budget"]);
            if use_explicit and current_road = occ_road and lowest_lane != occ_lane {
                do ranr_changed_lane(phys_at);
            }
        }
        if use_explicit { do ranr_observe_clock(physical_begin + explicit_interval); }
        return ok;
    }
    bool ranr_drive {
        return ranr_drive_internal(0.0, 1e300, 0.0, false);
    }
    bool ranr_drive_for(map<string,unknown> payload) {
        if "vehicle" in payload.keys and payload["vehicle"] != self {
            error "Vehicle scope required";
        }
        float secs <- float(payload["seconds"]);
        float metres <- ("distance_budget_metres" in payload.keys and payload["distance_budget_metres"] != nil) ? float(payload["distance_budget_metres"]) : 1e300;
        float begin_s <- float(payload["physical_begin_seconds"]);
        return ranr_drive_internal(secs, metres, begin_s, true);
    }
    action ranr_move_interval(float seconds,float physical_begin) {
        if final_target=nil or ranr_stranded { return nil; }
        float prior_metres <- remaining_trip_metres();
        max_speed <- (mobility_nominal_speed #km / #h) * world.road_speed_factor(road(current_road));
        bool ranr_drive_completed <- false;
        if ranr_coupled_physics {
            map<string,unknown> input <- []; input["vehicle"] <- self; input["seconds"] <- seconds; input["physical_begin_seconds"] <- physical_begin;
            ranr_drive_completed <- ranr_drive_for(input);
            ranr_physical_drive_calls <- ranr_physical_drive_calls+1;
        } else { ranr_drive_completed <- ranr_drive(); }
        ranr_lifetime_metres <- ranr_lifetime_metres+max(0.0,prior_metres-remaining_trip_metres());
        if (final_target = nil) {
            do unregister;
        } else {
            shift_pt <- compute_position();
        }

    }

    point compute_position {
        if (current_road != nil) {
            float dist <- (road(current_road).num_lanes - lowest_lane - mean(range(num_lanes_occupied - 1)) - 0.5) * lane_width;
            if violating_oneway {
                dist <- -dist;
            }

            return location + {cos(heading + 90) * dist / 10, sin(heading + 90) * dist / 10};
        } else {
            return {0, 0};
        }

    }

    float remaining_trip_metres {
        if current_path = nil or final_target = nil { return 0.0; }
        // Native driving can cross several curved road segments in a coarse step.
        // Its remaining road length plus the later edges measures the full route.
        float metres <- current_index >= 0 ? max(0.0, distance_to_current_target) : 0.0;
        int first_edge <- max(0,current_index + 1);
        if keyed_driving and mobility_cache_distances {
            int count <- length(current_path.edges);
            if mobility_cached_path!=current_path or length(mobility_path_suffix)!=count+1 {
                mobility_path_suffix <- [];
                loop k from: 0 to: count { mobility_path_suffix << 0.0; }
                if count>0 {
                    loop reverse_index from: 0 to: count-1 {
                        int k <- count-1-reverse_index;
                        mobility_path_suffix[k] <- mobility_path_suffix[k+1]+current_path.edges[k].perimeter;
                    }
                }
                mobility_cached_path <- current_path;
            }
            return metres+(first_edge<=count ? mobility_path_suffix[first_edge] : 0.0);
        }
        if first_edge < length(current_path.edges) {
            loop edge_index from: first_edge to: length(current_path.edges) - 1 {
                metres <- metres + current_path.edges[edge_index].perimeter;
            }
        }
        return metres;
    }

}

species car parent: vehicle {
    float vehicle_length <- rnd(4.0, 5.0) #m;
    int num_lanes_occupied <- 1;
    float max_speed <- car_speed #km / #h;

    image_file my_icon <- image_file((file_exists("../includes/car.png") ? "../includes/" : "../../includes/") + "car.png");

}

species building schedules: [] {
    intersection closest_intersection <- intersection closest_to self.location;
    string type;
    rgb color_outer_building;
    int build_type;
}
