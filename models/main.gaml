model main

import "ranr/Runtime.gaml"

global {
    bool ranr_enabled <- true;
    // Interactive defaults: one minute per cycle, three days including warmup/settlement.
    float step <- 60.0 #s;
    float ranr_measure <- 3600.0;
    float charge_efficiency <- float(ranr_environment["charge_efficiency"]);
    string run_prefix <- "";
    string output_directory <- "";



    list<road> open_roads;
    float source_road_length <- 0.0;
    map<string,unknown> ranr_raw_orientation <- json_file("../configs/gama/road_orientation.json").contents;
    map<string,unknown> ranr_motorcar_network <- json_file("../configs/gama/motorcar_network.json").contents;
    point ranr_projection_offset <- {0,0};
    map<rgb, string> legends <- [color_car::"Cars", color_road::"Roads", color_lake::"Rivers & Lakes", color_private::"Private EVs"];
    rgb color_car <- #red;
    rgb color_private <- #yellow;
    rgb color_taxi <- #cyan;
    rgb color_road <- rgb(235,115,80);
    rgb color_lake <- rgb(165, 199, 238, 255);
    rgb color_inner_building <- rgb(100, 100, 100);
    rgb color_charging_station <- #orange;


    list <vehicle> entertain_car <- [];
    bool rush <- false;
    bool rush_end <- false;
    list <vehicle> rush_vehi <- [];
    list <vehicle> charge_rush_vehi <- [];
    bool otherhalf <- true;
    int rush_activity_departures <- 0;
    float next_population_export <- 0.0;

    // Initialization
    string csv_file_path <- "../outputs/daily_statistics.csv";
    list <charging_station> all_stations <- [];
    list <int> served_pep <- [];
    string resources_dir <- "../includes/";
    shape_file roads_shape_file <- shape_file(resources_dir + "roads_motorcar_20261205.shp");
    shape_file original_roads_envelope <- shape_file(resources_dir+"line.shp");
    shape_file buildings_shape_file <- shape_file(resources_dir + "Middle.shp");
    shape_file add_buildings_shape_file <- shape_file(resources_dir + "final.shp");
    shape_file top_buildings_shape_file <- shape_file(resources_dir + "Part1.shp");
    shape_file bottom_buildings_shape_file <- shape_file(resources_dir + "Part2.shp");

    // The road dataset covers all loaded buildings/stations and establishes one GIS projection.
    geometry shape <- envelope(original_roads_envelope);
    int working_car <- int(elecars * 0.3);
    // Caps apply separately to each base species, including surviving old extras.
    int rush_cars <- 0;
    int ev_rush <- 0;
    int working_rush <- 0;
    int rush_taxis <- 0;
    int rush_privates <- ev_rush - rush_taxis;
    int total_rush <- rush_taxis + rush_privates + rush_cars;

    int display_refresh_cycles -> max(1,int(10.0 / step));

    list<vehicle> mobility_population -> (agents of_generic_species vehicle);
    int moving_vehicle_count -> length(mobility_population where (each.final_target != nil and !each.ranr_energy_hold));
    int waiting_ev_count -> int(sum(list(charging_station) collect length(each.waiting_queue)));
    int charging_ev_count -> int(sum(list(charging_station) collect length(each.charging_vehicles)));
    int inbound_ev_count -> length(ev_population where (elecar(each).session_state="en_route"));
    int completed_session_count -> int(sum(list(charging_station) collect each.served_customer));
    float grid_energy_kwh -> sum(list(charging_station) collect each.power_consumed);
    float mean_ev_soc -> empty(ev_population) ? 0.0 : mean(ev_population collect each.battery_level);
    string activity_status -> charging_ev_count > 0 ? "Charging in progress" :
        (inbound_ev_count > 0 ? "EVs travelling to stations" :
        (waiting_ev_count > 0 ? "EVs waiting for a port" :
        (moving_vehicle_count > 0 ? "Vehicles travelling" :
        (simulation_hour - day_hour < 5.0 ? "Night: scheduled departures 05:00-07:00" : "No active trips or station sessions"))));

    init {
        float gis_started <- machine_time;
        if ranr_enabled {
            if ranr_recommendation_method in ["RANR-AW","No-P2P","No-Prediction","Fixed-Weights"] { ranr_method <- ranr_recommendation_method; }
            if ranr_calibrating and ranr_effective_method in ["Shortest Path","Original/Legacy"] { ranr_collection_policy <- ranr_effective_method="Shortest Path" ? "shortest_path" : "legacy_randomized"; }
            if ranr_managed_session {
                do ranr_prepare_session;
                if !("SESSION REGISTERED" in ranr_session_status) { do ranr_abort(ranr_session_status); return nil; }
            }
            // Same native RNG initialization for every frontend; rendering never reseeds it.
            mobility_master_seed <- float(seed); rng <- "mersenne"; seed <- mobility_master_seed;
            do ranr_load_candidate;
            if !ranr_candidate_loaded { do ranr_abort(ranr_error); return nil; }
            if ranr_run_id="gui" { ranr_run_id <- "gui_"+string(machine_time)+"_"+string(int(seed)); ranr_output <- ranr_output+"/"+ranr_run_id; }
            car_speed <- ranr_car_speed; ele_car_speed <- ranr_ev_speed;
            keyed_driving <- true; file ranr_directory <- new_folder(ranr_output); ranr_output <- ranr_directory.path; run_prefix <- ranr_output+"/population"; output_directory <- ranr_output; csv_file_path <- ranr_output+"/daily_statistics.csv";  }
        do refresh_population_targets;
        // Load roads
        write "Simulation Start";
        // Coherent OSM snapshot; directed open arcs were clipped/subdivided from
        // mapped ways. Original GIS and station points remain untouched.
        assert ranr_road_direction_policy="osm_oneway";
        create road from:roads_shape_file with:[osm_id::string(read("osm_id")),ranr_route_arc::int(read("arc_id"))];
        do ranr_restore_motorcar_arcs;
        source_road_length <- sum(list(road) collect each.shape.perimeter);
        loop r over: road {
            if (r.chargeroad){
                write r.name;
            }   }

        string headers <- "Day,Station_Name,Cumulative_Mean_Service_Min,Cumulative_Mean_Wait_Min,Cumulative_Travel_M,Cumulative_Grid_KWh\n";
        save headers to: csv_file_path format: "text";

        create building from: shape_file(buildings_shape_file);
        create building from: shape_file(add_buildings_shape_file);
        create building from: shape_file(top_buildings_shape_file);
        create building from: shape_file(bottom_buildings_shape_file);

        ask road {
            agent ag <- building closest_to self;
            float dist <- ag = nil ? 8.0 : max(min(ag distance_to self - 5.0, 8.0), 2.0);
            if (!chargeroad){
                num_lanes <- int(dist / lane_width);}

            capacity <- 1 + (num_lanes * shape.perimeter / 3);
        }

        loop b over: building {
            b.color_outer_building <- b.build_type = 1 ? rgb(90,145,225) : (b.build_type = 2 ? rgb(95,175,115) : rgb(175,110,205));
        }

        open_roads <- list(road);
        do create_all_station_list;
        do update_road(0);
        write "intersection " + length(intersection);

        loop b over: building{
            if (b.build_type = 1){
                buildings_type_1 << b;
            }
            else if (b.build_type = 2){
                buildings_type_2 << b;
            }
            else {
                buildings_type_3 << b;
            }
        }

        create car number:cars with:[location::one_of(buildings_type_1).closest_intersection.location];
        do refresh_population_targets;
        create taxi_ev number:taxis with:[all_stations::all_stations,location::one_of(buildings_type_1).closest_intersection.location];
        create private_ev number:privates with:[all_stations::all_stations,location::one_of(buildings_type_1).closest_intersection.location];
        ask agents of_generic_species vehicle { location <- (intersection closest_to self).location; }

        loop c over: car {
            c.is_entertainment_car <- flip(0.3) ? true : false;
            if c.is_entertainment_car = false {
                c.is_work_car <- true;
            }
        }

        ranr_gis_ms <- machine_time-gis_started;
        loop c over: private_ev {
            c.is_entertainment_car <- flip(0.3) ? true : false;
            if c.is_entertainment_car = false {
                c.is_work_car <- true;
            }
        }

    }

    action export_completed_days {
        loop while: simulation_hour >= (day_counter * 24) {
            loop station over: all_stations {
                float avg_waiting_time <- station.get_average_waiting_time();
                float vehicles_charging_time <- station.get_average_charging_time();
                float vehicles_distance_travel <- station.total_distance_travel;
                float station_power_consumed <- station.power_consumed;
                string station_name <- station.name;
                string line <- ""+day_counter+","+station_name+","+vehicles_charging_time+","+avg_waiting_time+","+vehicles_distance_travel+","+station_power_consumed+"\n";
                save line to: csv_file_path format: 'text' rewrite: false;
            }
            day_counter <- day_counter + 1;
            day_hour <- (day_counter - 1) * 24.0;
            half <- true;
            otherhalf <- true;
            rush <- false;
            rush_end <- false;
            // Active sessions persist across midnight.
        }
    }
    reflex export_daily_statistics when: !ranr_done and simulation_hour >= (day_counter * 24) {
        do export_completed_days;
    }
    action ranr_before_finish {
        do export_completed_days;
    }

    action refresh_population_targets {
        assert elecars >= 0 and cars >= 0;
        assert taxis>=0 and privates>=0;
        working_car <- int(elecars * 0.3);
        assert rush_extra_percent >= 0.0 and rush_extra_percent <= 100.0;
        rush_cars <- int(floor(cars * rush_extra_percent / 100.0));
        rush_taxis <- int(floor(taxis * rush_extra_percent / 100.0));
        rush_privates <- int(floor(privates * rush_extra_percent / 100.0));
        ev_rush <- rush_taxis + rush_privates;
        working_rush <- 0;
        total_rush <- rush_cars + ev_rush;
    }


    action create_all_station_list {
        create charging_station from: shape_file(resources_dir + "temporary_cs.shp") with: [
        name::string(read("temp_name")),
        Address::string(read("Name")),
        port_250::int(read("Port_250KW")),
        port_180::int(read("Port_180KW")),
        port_150::int(read("Port_150KW")),
        port_60::int(read("Port_60KW")),
        port_30::int(read("Port_30KW")),
        port_11::int(read("Port_11KW"))
        ];
        loop cs over: list(charging_station) {
            if (cs.port_250>0 or cs.port_180>0 or cs.port_150>0 or cs.port_60 >0 or cs.port_30 >0 or cs.port_11 >0)
            {add cs to: all_stations;}
        }
    }

    reflex export_population when: !ranr_done and time >= next_population_export {
        string population_path <- run_prefix + "_population.csv";
        if !file_exists(population_path) {
            save "time_min,configured_cars,configured_evs,total_cars,total_evs,moving_vehicles,rush_enabled,rush_departures,extra_rush_vehicles,extra_cars,extra_taxis,extra_privates,rush_extra_percent,private_evs,electric_taxis\n"
                to: population_path format: "text";
        }
        string population_row <- string(time/60.0) + "," + cars + "," + elecars + "," +
            (length(car)) + "," + length(ev_population) + "," +
            moving_vehicle_count + "," + have_rush + "," + rush_activity_departures + "," +
            length(mobility_population where each.ranr_inbound) + "," +
            length(list(car) where each.ranr_inbound) + "," + length(list(taxi_ev) where each.ranr_inbound) + "," + length(list(private_ev) where each.ranr_inbound) + "," + rush_extra_percent + "," +
            (length(private_ev)) + "," + (length(taxi_ev)) + "\n";
        save population_row to: population_path format: "text" rewrite: false;
        next_population_export <- time + 60.0;
    }






    action node_shared_road_vertices {
        // Existing shared vertices are junctions even inside an OSM polyline.
        // Do not join geometric crossings without a shared source vertex.
        map<point,int> occurrences <- [];
        list<road> source_roads <- copy(list(road));
        loop r over: source_roads {
            loop pt over: remove_duplicates(r.shape.points) {
                occurrences[pt] <- (pt in occurrences.keys ? occurrences[pt] : 0) + 1;
            }
        }
        loop r over: source_roads {
            list<point> pts <- r.shape.points;
            bool closed_way <- length(pts)>2 and first(pts)=last(pts);
            bool needs_split <- closed_way;
            if length(pts) > 2 {
                loop vertex_index from: 1 to: length(pts) - 2 {
                    if occurrences[pts[vertex_index]] > 1 { needs_split <- true; }
                }
            }
            if !needs_split { continue; }
            list<point> segment <- [pts[0]];
            loop vertex_index from: 1 to: length(pts) - 1 {
                segment << pts[vertex_index];
                if vertex_index = length(pts) - 1 or occurrences[pts[vertex_index]] > 1 {
                    list<list<point>> chunks <- [segment];
                    if first(segment)=last(segment) {
                        // GAMA normalizes a closed polyline as a ring, including
                        // loops formed inside otherwise open source ways. Two
                        // open pieces preserve order with one extra degree-2 node.
                        list<point> tail <- [];
                        loop k from:1 to:length(segment)-1 { tail << segment[k]; }
                        chunks <- [[segment[0],segment[1]],tail];
                    }
                    loop chunk over:chunks {
                        create road with: [shape::polyline(chunk),type::r.type,chargeroad::r.chargeroad,osm_id::r.osm_id,other_tags::r.other_tags,ranr_road_direction::r.ranr_road_direction];
                    }
                    segment <- [pts[vertex_index]];
                }
            }
            ask r { do die; }
        }
        assert abs(sum(list(road) collect each.shape.perimeter) - source_road_length) < 1e-5;
    }

    action ranr_restore_source_orientations {
        assert int(ranr_raw_orientation["projected_epsg"])=32649 and int(ranr_raw_orientation["native_y_sign"])=-1;
        map<string,map<string,unknown>> ways <- ranr_raw_orientation["ways"];
        bool anchored <- false;
        // Open source ways retain a measurable endpoint vector after translation.
        // Establish the native map offset without assuming a world origin.
        loop r over:list(road) where (each.ranr_road_direction!=0) {
            list<list<float>> raw <- ways[r.osm_id]["points"];
            list<point> native <- r.shape.points;
            if first(raw)=last(raw) { continue; }
            point begin <- {raw[0][0],-raw[0][1]};
            point end <- {last(raw)[0],-last(raw)[1]};
            point delta <- last(native)-first(native);
            if (delta-(end-begin)) distance_to {0,0}<0.001 { ranr_projection_offset <- first(native)-begin; anchored <- true; }
            else if (delta-(begin-end)) distance_to {0,0}<0.001 { ranr_projection_offset <- first(native)-end; anchored <- true; }
            if anchored { break; }
        }
        assert anchored;
        loop r over:list(road) where (each.ranr_road_direction!=0) {
            list<list<float>> raw <- ways[r.osm_id]["points"];
            list<point> expected <- raw collect ({each[0],-each[1]}+ranr_projection_offset);
            if r.ranr_road_direction=-1 { expected <- reverse(expected); }
            list<point> actual <- r.shape.points;
            bool matched <- false;
            assert length(actual)<=length(expected) and first(actual)!=last(actual);
            loop start_index from:0 to:length(expected)-length(actual) {
                bool forward <- true; bool backward <- true;
                loop j from:0 to:length(actual)-1 {
                    if actual[j] distance_to expected[start_index+j]>=0.001 { forward <- false; }
                    if actual[length(actual)-1-j] distance_to expected[start_index+j]>=0.001 { backward <- false; }
                }
                if forward or backward {
                    if backward and !forward { ask r { shape <- polyline(reverse(actual)); } }
                    matched <- true; break;
                }
            }
            assert matched;
        }
        assert abs(sum(list(road) collect each.shape.perimeter)-source_road_length)<1e-5;
    }

    action ranr_restore_motorcar_arcs {
        list<map<string,unknown>> arcs <- ranr_motorcar_network["arcs"];
        bool anchored <- false;
        loop r over:list(road) {
            map<string,unknown> arc <- arcs[r.ranr_route_arc];
            list<list<float>> pts <- arc["points"];
            point start <- {first(pts)[0],-first(pts)[1]};
            point finish <- {last(pts)[0],-last(pts)[1]};
            point delta <- last(r.shape.points)-first(r.shape.points);
            if !anchored {
                assert (delta-(finish-start)) distance_to {0,0}<0.001 or (delta-(start-finish)) distance_to {0,0}<0.001;
                ranr_projection_offset <- (delta-(finish-start)) distance_to {0,0}<0.001 ? first(r.shape.points)-start : first(r.shape.points)-finish;
                anchored <- true;
            }
            point expected <- start+ranr_projection_offset;
            if first(r.shape.points) distance_to expected>=0.001 {
                assert last(r.shape.points) distance_to expected<0.001;
                ask r { shape <- polyline(reverse(shape.points)); }
            }
            assert first(r.shape.points) distance_to expected<0.001;
            assert last(r.shape.points) distance_to (finish+ranr_projection_offset)<0.001;
            ask r {
                ranr_road_direction <- 1;ranr_osm_from <- string(arc["source"]);ranr_osm_to <- string(arc["target"]);
                map<string,unknown> tags <- ranr_motorcar_network["ways"][osm_id]["tags"];
                other_tags <- to_json(tags);
                if "maxspeed:motorcar" in tags.keys or "maxspeed" in tags.keys {
                    float limit_kmh <- float("maxspeed:motorcar" in tags.keys ? tags["maxspeed:motorcar"] : tags["maxspeed"]);
                    assert limit_kmh>0.0;
                    // RoadSkill consumes m/s; retain vehicle/IDM parameters.
                    maxspeed <- limit_kmh #km / #h;
                }
            }
        }
        assert anchored;
    }

    action update_road (int scenario) {
        ask building {
            closest_intersection <- nil;
        }

        ask charging_station {
            closest_intersection <- nil;
        }

        ask intersection {
            do die;
        }

        graph g <- as_edge_graph(open_roads);
        loop pt over: g.vertices {
            create intersection with: (shape: pt);
        }

        ask road {
            vehicle_ordering <- nil;
        }

        ask road {
            if (chargeroad){
                capacity <- 10000.0;
                num_lanes <- 10000;

            }
        }
        //build the graph from the roads and intersections
        road_network <- as_driving_graph(open_roads, intersection) with_shortest_path_algorithm "Dijkstra";
        map<string,unknown> routing <- ranr_kernel_route(["op"::"configure","graph"::road_network,"policy"::ranr_motorcar_network]);
        assert bool(routing["configured"]);
        ranr_motorcar_routing <- true;
        // Attach sites to the directed, barrier-respecting, trap-free public motorcar core.
        // Their GIS shapes/locations are unchanged; this is the road access node.
        list<intersection> motorcar_core <- list<intersection>(routing["accessible_nodes"]);
        access_intersections <- (!empty(motorcar_core) ? motorcar_core : list(connected_components_of(road_network) with_max_of length(each))) sort_by intersection(each).index;
        assert !empty(access_intersections);
        ask building { closest_intersection <- access_intersections closest_to self; }
        list<map<string,unknown>> portals <- ranr_motorcar_network["portals"];
        ask charging_station {
            map<string,unknown> portal <- first(portals where (string(each["station"]["station"])=name));
            list<float> xy <- portal["selected"]["projection_utm"];
            point wanted <- {xy[0],-xy[1]}+ranr_projection_offset;
            closest_intersection <- list(intersection) closest_to wanted;
            assert closest_intersection.location distance_to wanted<0.001;
            assert location distance_to closest_intersection.location<=300.0;
            assert closest_intersection in access_intersections;
        }
    }
}

experiment "Run me" type: gui{
    parameter "Managed session metadata (restart required)" category:"Data Collection" var:ranr_managed_session <- true read_only:true;
    parameter "Simulation seed (restart required)" category:"Simulation" var:seed <- 42.0 min:0.0;
    parameter "World timestep seconds (restart required)" category:"Simulation" var:step among:[1.0,5.0,10.0,30.0,60.0];
    parameter "Coupled physical clock (restart required)" category:"Simulation" var:ranr_coupled_physics <- true;
    parameter "Physical substep seconds (restart required)" category:"Simulation" var:ranr_physical_substep min:0.01 max:1.0 slider:false;
    parameter "Prediction physical clock (restart required)" category:"Simulation" var:ranr_prediction_physical_clock <- true;
    parameter "Warm-up minutes (restart required)" category:"Simulation" var:ranr_warmup min:0.0;
    parameter "Measurement minutes (restart required)" category:"Simulation" var:ranr_measure min:0.01;
    parameter "Drain minutes (restart required)" category:"Simulation" var:ranr_deadline min:0.01;
    parameter "Start hour (restart required)" category:"Simulation" var:initial_hour min:0.0 max:23.99 slider:false;
    parameter "Conventional vehicles (restart required)" category:"Population" var:cars min:0 max:10000 slider:false;
    parameter "Private electric vehicles (restart required)" category:"Population" var:privates min:0 max:10000 slider:false;
    parameter "Electric taxis (restart required)" category:"Population" var:taxis min:0 max:10000 slider:false;
    parameter "Rush activity (restart required)" category:"Population" var:have_rush;
    parameter "Rush extra percent (restart required)" category:"Population" var:rush_extra_percent min:0.0 max:30.0 slider:false;
    parameter "Charging System (restart required)" category:"Energy" var:charging_system_mode among:["fixed_station","mobile_robot"];
    parameter "Charging trigger SOC % (-1 uses driver distribution; restart required)" category:"Energy" var:ranr_charging_trigger_soc min:-1.0 max:99.0 slider:false;
    parameter "Target SOC % (-1 uses driver distribution; restart required)" category:"Energy" var:ranr_charging_target_soc min:-1.0 max:100.0 slider:false;
    parameter "Station type registry JSON absolute path (empty = selected design; restart required)" category:"Robot" var:ranr_robot_registry_file read_only:(charging_system_mode!="mobile_robot");
    parameter "Robot battery kWh (restart required)" category:"Robot" var:ranr_robot_capacity_kwh min:1.0 read_only:(charging_system_mode!="mobile_robot");
    parameter "Robot EV output kW (restart required)" category:"Robot" var:ranr_robot_ev_power_kw min:0.1 read_only:(charging_system_mode!="mobile_robot");
    parameter "Dock input kW (restart required)" category:"Robot" var:ranr_robot_dock_power_kw min:0.1 read_only:(charging_system_mode!="mobile_robot");
    parameter "Robot speed m/s (restart required)" category:"Robot" var:ranr_robot_speed_mps min:0.01 read_only:(charging_system_mode!="mobile_robot");
    parameter "Initial robot SOC fraction (restart required)" category:"Robot" var:ranr_robot_initial_soc min:0.01 max:1.0 read_only:(charging_system_mode!="mobile_robot") slider:false;
    parameter "Reserve robot SOC fraction (restart required)" category:"Robot" var:ranr_robot_reserve_soc min:0.0 max:0.99 read_only:(charging_system_mode!="mobile_robot") slider:false;
    parameter "Recharge target SOC fraction (restart required)" category:"Robot" var:ranr_robot_recharge_target_soc min:0.01 max:1.0 read_only:(charging_system_mode!="mobile_robot") slider:false;
    parameter "Recommendation Method (restart required)" category:"Recommendation" var:ranr_recommendation_method <- "Shortest Path" among:["Original/Legacy","Shortest Path","Random","RANR-AW","No-P2P","No-Prediction","Fixed-Weights"];
    parameter "Research method binding (restart required)" category:"Recommendation" var:ranr_method among:["RANR-AW","No-P2P","No-Prediction","Fixed-Weights"] read_only:true;
    parameter "Development weights explicitly allowed (restart required)" category:"Recommendation" var:ranr_development;
    parameter "Trained parameters file (restart required)" category:"Recommendation" var:ranr_parameter_file;
    parameter "Train calibration file (restart required)" category:"Recommendation" var:ranr_calibration_file;
    parameter "Scenario (restart required)" category:"Recommendation" var:ranr_case among:["normal","high","burst","low_compliance","delayed","combined"];
    parameter "Monte Carlo samples (restart required)" category:"Recommendation" var:ranr_samples min:1;
    parameter "Incremental externality DES (restart required)" category:"Recommendation" var:ranr_incremental_externality;
    parameter "V12 P2P protocol (restart required)" category:"Communication" var:ranr_p2p_protocol among:["full_mesh","full_mesh_ttl","delta_ttl"];
    parameter "V12 P2P keyframe interval (restart required)" category:"Communication" var:ranr_p2p_keyframe_every min:1;
    parameter "V12 state representation (restart required)" category:"Recommendation" var:ranr_state_mode among:["canonical","repaired","unified"];
    parameter "V12 cost function (restart required)" category:"Recommendation" var:ranr_cost_mode among:["k0_linear","k2_lp2","k3_signed_h"];
    parameter "V12 recommendation policy (restart required)" category:"Recommendation" var:ranr_policy_mode among:["r0_softmax","r1_argmin","r2_exposure_argmin","r3_margin_only","r3_margin_softmax"];
    parameter "V12 nominal capacity prior (restart required)" category:"Recommendation" var:ranr_use_nominal_prior;
    parameter "V12 margin delta (restart required)" category:"Recommendation" var:ranr_margin_delta min:0.0;
    parameter "V12.1 feature mask (restart required)" category:"Recommendation" var:ranr_feature_mask;
    parameter "V12.1 behavior-aware recommendation (restart required)" category:"Recommendation" var:ranr_behavior_aware;
    parameter "V12.1 immediate exposure update (restart required)" category:"Recommendation" var:ranr_immediate_exposure;
    parameter "V12.1 information-age uncertainty penalty (restart required)" category:"Recommendation" var:ranr_age_penalty;
    parameter "V12.1 nonnegative externality clamp (restart required)" category:"Recommendation" var:ranr_nonnegative_h;
    parameter "V12.1 disable background Poisson demand (restart required)" category:"Recommendation" var:ranr_no_background_demand;
    parameter "V12.1 online compliance estimator (restart required)" category:"Recommendation" var:ranr_compliance_estimator among:["fixed","ema","beta"];
    parameter "V12.1 compliance EMA alpha (restart required)" category:"Recommendation" var:ranr_compliance_ema_alpha min:0.01 max:1.0;
    parameter "V12.1 compliance Beta prior strength (restart required)" category:"Recommendation" var:ranr_compliance_beta_prior min:0.1;
    parameter "V12.2 eval policy (restart required)" category:"Recommendation" var:ranr_eval_policy;
    parameter "External benchmark bridge URL (restart required)" category:"Recommendation" var:ranr_external_endpoint;
    parameter "V12.2 centralized oracle observation (restart required)" category:"Recommendation" var:ranr_centralized_oracle;
    parameter "V12.2 forecast horizon minutes (restart required)" category:"Recommendation" var:ranr_horizon min:10.0;
    parameter "V12.2 P2P TTL minutes (restart required)" category:"Communication" var:ranr_ttl min:1.0;
    parameter "V12.2 demand rate scale (restart required)" category:"Research" var:ranr_demand_rate_scale min:0.05;
    parameter "V12.2 assumed compliance override (restart required)" category:"Research" var:ranr_assumed_compliance_override;
    parameter "V12.2 feature scale multiplier (restart required)" category:"Research" var:ranr_scale_multiplier min:0.05;
    parameter "V12.2 failed communication station sid (restart required)" category:"Communication" var:ranr_failed_comm_sid;
    parameter "Driver compliance (restart required)" category:"Recommendation" var:ranr_true_compliance min:0.0 max:1.0 slider:false;
    parameter "Driver deferral probability (restart required)" category:"Recommendation" var:ranr_true_defer min:0.0 max:1.0 slider:false;
    parameter "Driver refusal probability (restart required)" category:"Recommendation" var:ranr_true_decline min:0.0 max:1.0 slider:false;
    parameter "Driver behaviour (restart required)" category:"Recommendation" var:ranr_behavior_case among:["high","moderate","low","contextual","misspecified"];
    parameter "Queue abandonment minutes (-1 disabled; restart required)" category:"Recommendation" var:ranr_abandon_after;
    parameter "Recommendation temperature (restart required)" category:"Recommendation" var:ranr_temperature;
    parameter "P2P heartbeat minutes (restart required)" category:"Communication" var:ranr_broadcast_period;
    parameter "Minimum P2P send interval minutes (restart required)" category:"Communication" var:ranr_min_send;
    parameter "Mean P2P delay minutes (restart required)" category:"Communication" var:ranr_delay;
    parameter "Packet loss probability (restart required)" category:"Communication" var:ranr_loss;
    parameter "Duplicate packet probability (restart required)" category:"Communication" var:ranr_duplicate_probability;
    parameter "Partition begin minutes (-1 disabled; restart required)" category:"Communication" var:ranr_partition_begin;
    parameter "Partition end minutes (-1 disabled; restart required)" category:"Communication" var:ranr_partition_end;
    parameter "Road direction policy (restart required)" category:"Research" var:ranr_road_direction_policy among:["osm_oneway"] read_only:true;
    parameter "Population query cache (experimental; restart required)" category:"Research" var:ranr_agent_query_cache;
    parameter "Station outage JSON file (restart required)" category:"Research" var:ranr_station_events_file;
    parameter "Forecast stabilization (restart required)" category:"Research" var:ranr_stabilization among:["off","smoothing","smoothing_hysteresis"];
    parameter "EV speed km/h (restart required)" category:"Research" var:ranr_ev_speed;
    parameter "Conventional vehicle speed km/h (restart required)" category:"Research" var:ranr_car_speed;
    parameter "Record full event trace (restart required)" category:"Data Collection" var:ranr_trace;
    parameter "Record calibration data (restart required)" category:"Data Collection" var:ranr_calibrating;
    parameter "Legacy collection policy binding (restart required)" category:"Data Collection" var:ranr_collection_policy among:["legacy_randomized","shortest_path"] read_only:true;
    parameter "Snapshot interval minutes (restart required)" category:"Data Collection" var:ranr_snapshot_interval_minutes min:(step/60.0) step:(step/60.0);
    parameter "Output root (restart required)" category:"Data Collection" var:ranr_output_root;
    parameter "Data split (restart required)" category:"Data Collection" var:ranr_data_split among:["development","train"];
    // These bindings remain for the common headless API, whose output is already registered.
    parameter "Headless run ID (restart required)" category:"Advanced bindings" var:ranr_run_id read_only:true;
    parameter "Headless output directory (restart required)" category:"Advanced bindings" var:ranr_output read_only:true;
    parameter "Objective specification hash (restart required)" category:"Advanced bindings" var:ranr_objective_config_hash;
    parameter "Render displays" category:"Visualization" var:ranr_render;
    parameter "Display roads" category:"Visualization" var:ranr_show_roads;
    parameter "Display conventional vehicles" category:"Visualization" var:ranr_show_vehicles;
    parameter "Display private EVs" category:"Visualization" var:ranr_show_evs;
    parameter "Display taxis" category:"Visualization" var:ranr_show_taxis;
    parameter "Display charging stations" category:"Visualization" var:ranr_show_stations;
    parameter "Display robots" category:"Visualization" var:ranr_show_robots;
    parameter "Display parking" category:"Visualization" var:ranr_show_parking;
    parameter "Display docks" category:"Visualization" var:ranr_show_docks;
    parameter "Display labels" category:"Visualization" var:ranr_show_labels;
    parameter "Vehicle icon size px" category:"Visualization" var:vehicle_icon_size_px min:16.0 max:80.0 slider:false;
    float seed <- 42.0;
    float maximum_cycle_duration <- 0.0;

    output synchronized: ranr_render   {
        layout 1 consoles: false controls: true navigator: false editors: false toolbars: false;
        monitor "Charging infrastructure" value:charging_system_mode;
        monitor "Session status" value:ranr_session_status;
        monitor "Simulation cycles" value:cycle;
        monitor "Total configured duration minutes" value:ranr_warmup+ranr_measure+ranr_deadline;
        monitor "EV charging efficiency" value:charge_efficiency;
        monitor "Robot registry" value:ranr_robot_registry["identity"];
        monitor "Available robots" value:ranr_dashboard_idle;
        monitor "Busy robots" value:ranr_dashboard_busy;
        monitor "Recharging robots" value:ranr_dashboard_recharging;
        monitor "Dock occupancy" value:ranr_dashboard_docks;
        monitor "Robot state colours" value:"idle gray; to EV blue; charging green; to dock purple; dock wait red; recharge orange";
        monitor "Driver followed offers" value:ranr_driver_followed;
        monitor "Driver alternative choices" value:ranr_driver_alternative;
        monitor "Driver refused requests" value:ranr_driver_refused;
        monitor "Driver deferred requests" value:ranr_driver_deferred;
        monitor "Mean waiting minutes (completed sessions)" value:ranr_dashboard_wait;
        monitor "Mean charging minutes (completed sessions)" value:ranr_dashboard_service;
        monitor "Delivered energy kWh" value:ranr_dashboard_delivered;

        monitor "Mobile robots" value:ranr_dashboard_robots;
        monitor "EV parking occupied" value:ranr_dashboard_parking;
        display "Mobile station layouts (synthetic)" virtual:false type:2d refresh:(ranr_render and charging_system_mode="mobile_robot") {
            species robot_parking_visual aspect:overview visible:ranr_show_parking;
            species robot_dock_visual aspect:overview visible:ranr_show_docks;
            species mobile_robot_visual aspect:overview visible:ranr_show_robots;
            graphics "station names" visible:ranr_show_labels {
                loop station over:ranr_stations {
                    draw station.name at:station.robot_diagram_point(0.0,110.0) color:#black;
                }
            }
        }
        monitor "Base fleet total" value:cars+privates+taxis;
        monitor "Inbound vehicles" value:length(mobility_population where each.ranr_inbound);
        monitor "Activity" value: activity_status refresh: ranr_render;
        monitor "RANR error" value: ranr_error refresh: ranr_render;
        monitor "Recommendation method" value: ranr_effective_method refresh: ranr_render;
        monitor "RANR completed outcomes" value: length(ranr_outcomes) refresh: ranr_render;
        monitor "RANR P2P messages" value: ranr_message_count refresh: ranr_render;
        monitor "RANR parameter status" value: ranr_gui_preview_active ? "GUI PREVIEW / UNTRAINED" : (ranr_development ? "DEVELOPMENT / untrained" : ranr_parameter_file) refresh: ranr_render;
        monitor "Station logical messages" value: ranr_message_count refresh: ranr_render;
        monitor "Results directory" value: output_directory refresh: ranr_render;
        monitor "Elapsed simulation (min)" value: time / 60.0 refresh: ranr_render;
        monitor "Elapsed simulation (hours)" value: time / 3600.0 refresh: ranr_render;
        monitor "Elapsed simulation (hours:minutes)" value: elapsed_clock_hm refresh: ranr_render;
        monitor "Seconds per cycle" value: step refresh: ranr_render;
        monitor "Day / hour" value: "Day " + day_counter + " / " + (simulation_hour - day_hour) refresh: ranr_render;
        monitor "Moving vehicles" value: moving_vehicle_count refresh: ranr_render;
        monitor "Private cars" value:length(car) refresh:ranr_render;
        monitor "Total conventional vehicles" value: length(mobility_population)-length(ev_population) refresh: ranr_render;
        monitor "Total EVs" value: length(ev_population) refresh: ranr_render;
        monitor "Private EVs" value:length(private_ev) refresh:ranr_render;
        monitor "Electric taxis" value:length(taxi_ev) refresh:ranr_render;
        monitor "Rush departures (existing vehicles)" value: rush_activity_departures refresh: ranr_render;
        monitor "EV mean SOC (%)" value: mean_ev_soc refresh: ranr_render;
        monitor "Charging intents" value:length(ranr_intents) refresh:ranr_render;
        monitor "Charging retries" value:length(ranr_attempts where (int(each["attempt"])>1)) refresh:ranr_render;
        monitor "Stranded EVs" value:length(ev_population where each.ranr_stranded) refresh:ranr_render;
        monitor "Charging requests (cumulative)" value: ranr_total_recommendations refresh: ranr_render;
        monitor "Inbound EVs" value: inbound_ev_count refresh: ranr_render;
        monitor "Waiting EVs" value: waiting_ev_count refresh: ranr_render;
        monitor "Charging EVs" value: charging_ev_count refresh: ranr_render;
        monitor "Completed sessions" value: completed_session_count refresh: ranr_render;
        monitor "Grid energy (kWh)" value: grid_energy_kwh refresh: ranr_render;
        display Computer virtual: false type: 2d toolbar: true background: #white refresh: ranr_render {
            species road visible:ranr_show_roads {
                draw self.shape color: color_road width: 1;
            }

            species building {
                draw self.shape color: color_outer_building border: color_outer_building;
            }

            species charging_station visible:ranr_show_stations {
                draw circle(5 #px) color: color_charging_station border: #black;
                if ranr_show_labels { draw name color: #black at: location + {70,0} size: 11; }
            }

            // Vehicles are drawn last so buildings cannot cover their images.
            species car aspect: icon visible:ranr_show_vehicles;
            species private_ev aspect: icon visible:ranr_show_evs;
            species taxi_ev aspect: icon visible:ranr_show_taxis;

        }

        display "Chart" type: 2d refresh: ranr_render and cycle mod display_refresh_cycles = 0 {
            chart "Completed charging sessions" type: histogram size: {0.5, 0.5} position: {0, 0} y_range: [0,max(1,completed_session_count)] y_tick_unit: 1 {
                datalist charging_station collect (each.name)  value: charging_station collect (each.served_customer);
            }

            chart "Currently charging EVs" type: histogram size: {0.5, 0.5} position: {0.5, 0} y_range: [0,max(1,charging_ev_count)] y_tick_unit: 1 {
                datalist charging_station collect (each.name) value: charging_station collect length(each.charging_vehicles);
            }

            chart "Current waiting queue" type: histogram size: {0.5, 0.5} position: {0, 0.5} y_range: [0,max(1,waiting_ev_count)] y_tick_unit: 1 {
                datalist charging_station collect (each.name) value: charging_station collect length(each.waiting_queue);
            }

            chart "Grid energy (kWh)" type: series size: {0.5, 0.5} position: {0.5, 0.5} x_label: "Cycle (see seconds per cycle)" {
                datalist charging_station collect (each.name)  value: charging_station collect (each.power_consumed);
            }

        }

        display "Inconvenience Parameters" type: 2d refresh: ranr_render and cycle mod display_refresh_cycles = 0 {
            chart "Mean waiting (min)" type: histogram size: {0.5, 0.5} position: {0, 0.5}{
                datalist charging_station collect (each.name)  value: charging_station collect (each.get_average_waiting_time());
            }
            chart "Mean service (min)" type: histogram size: {1.0, 0.5}{
                datalist charging_station collect (each.name)  value: charging_station collect (each.get_average_charging_time());
            }
            chart "Mean travel (m)" type: histogram size: {0.5, 0.5} position: {0.5, 0.5}{
                datalist charging_station collect (each.name)  value: charging_station collect (each.get_total_distance());
            }
        }



    }

}
experiment "Collect training data" type:gui parent:"Run me" {
    float seed <- 800001.0;
    parameter "Simulation seed (restart required)" var:seed <- 800001.0 min:0.0;
    parameter "Collection session (restart required)" category:"Data Collection" var:ranr_collect_gui <- true read_only:true;
    parameter "Record calibration data (restart required)" var:ranr_calibrating <- true read_only:true;
    parameter "Record full event trace (restart required)" var:ranr_trace <- true;
    parameter "Data split (restart required)" var:ranr_data_split <- "train" among:["train"];
    parameter "Warm-up minutes (restart required)" var:ranr_warmup <- 360.0;
    parameter "Measurement minutes (restart required)" var:ranr_measure <- 10080.0;
    parameter "Drain minutes (restart required)" var:ranr_deadline <- 360.0;
    user_command "Validate and build calibration" {
        ask world { do ranr_build_gui_calibration; }
    }
}

experiment "Quick Preview" type:gui parent:"Run me" {
    parameter "Session kind" category:"Data Collection" var:ranr_experiment_kind <- "preview" among:["preview"];
    parameter "Warm-up minutes (restart required)" var:ranr_warmup <- 0.0;
    parameter "Measurement minutes (restart required)" var:ranr_measure <- 10.0;
    parameter "Drain minutes (restart required)" var:ranr_deadline <- 10.0;
}

experiment "Scientific Evaluation" type:gui parent:"Run me" {
    parameter "Session kind" category:"Data Collection" var:ranr_experiment_kind <- "scientific_evaluation" among:["scientific_evaluation"];
    parameter "Recommendation Method (restart required)" var:ranr_recommendation_method <- "RANR-AW" among:["RANR-AW","No-P2P","No-Prediction","Fixed-Weights"];
    parameter "Development weights explicitly allowed (restart required)" var:ranr_development <- false read_only:true;
}
