model collect_benchmark
import "../main.gaml"
global {
    float benchmark_end_minutes <- 180.0;
    float benchmark_started <- machine_time;
    float benchmark_physics_ms <- 0.0;
    int benchmark_next_capture <- 0;
    list<float> benchmark_checkpoints <- [10.0,30.0,60.0,180.0,420.0,720.0];
    action benchmark_capture {
        float observed <- ranr_physics_until/60.0;
        assert abs(observed-time/60.0)<1e-8;
        list<vehicle> raw_vehicles <- agents of_generic_species vehicle;
        list<elecar> raw_evs <- agents of_generic_species elecar;
        assert (raw_vehicles collect each.index)=(ranr_city_vehicles collect each.index);
        assert (raw_evs collect each.index)=(ev_population collect each.index);
        list<map<string,unknown>> vehicles <- [];
        loop v over:ranr_city_vehicles {
            vehicles << ["id"::v.mobility_id,"x"::v.location.x,"y"::v.location.y,"speed"::v.speed,"lane"::v.lowest_lane,
                "road"::(v.current_road=nil ? -1 : v.current_road.index),"remaining_distance"::(v.current_road=nil ? 0.0 : v.distance_to_current_target),
                "distance_m"::v.ranr_lifetime_metres,"soc"::(v.is_ev ? elecar(v).battery_level : -1.0),"delivered_kwh"::(v.is_ev ? elecar(v).ranr_lifetime_charged_kwh : 0.0),
                "state"::(v.is_ev ? elecar(v).session_state : "conventional"),"inbound"::v.ranr_inbound];
        }
        do ranr_flush;
        map<string,unknown> clock_state <- ranr_kernel_clock_state(ranr_city_vehicles[0]);
        save ["physical_minutes"::observed,"vehicles"::vehicles,"rng_usage"::clock_state["rng_usage"],
            "stations"::(ranr_stations collect ["sid"::each.ranr_sid,"snapshot"::each.ranr_local_snapshot,"robot_state"::each.robot_state])]
            to:ranr_output+"/checkpoint_"+int(observed)+".json" format:"json";
        save ["physical_minutes"::observed,"elapsed_model_ms"::(machine_time-benchmark_started),"init_ms"::ranr_init_ms,"gis_ms"::ranr_gis_ms,
            "route_ms"::ranr_route_ms,"movement_ms"::ranr_movement_ms,"information_ms"::ranr_information_ms,
            "queue_calls"::ranr_queue_calls,"scenario_generations"::ranr_scenario_generations,"route_cache_hits"::ranr_route_hits,
            "agent_cache_rebuilds"::ranr_agent_cache_rebuilds,"agent_query_cache"::ranr_agent_query_cache]
            to:ranr_output+"/timing_"+int(observed)+".json" format:"json";
    }
    reflex benchmark_checkpoint when: ranr_initialized and !ranr_done {
        if benchmark_next_capture<length(benchmark_checkpoints) and time/60.0>=benchmark_checkpoints[benchmark_next_capture] {
            do benchmark_capture; benchmark_next_capture <- benchmark_next_capture+1;
        }
        if time/60.0>=benchmark_end_minutes {
            ranr_done <- true;
            save ["status"::"COLLECT_BENCHMARK_PREFIX_COMPLETE","physical_minutes"::(ranr_physics_until/60.0),
                "full_collection_complete"::false,"fitness_acceptance"::false] to:ranr_output+"/benchmark_completion.json" format:"json";
            write "COLLECT_BENCHMARK_PREFIX_PASS";
            do pause;
        }
    }
}
experiment "collect_benchmark" type:gui parent:"Run me" { parameter "benchmark_end_minutes" var:benchmark_end_minutes; }
