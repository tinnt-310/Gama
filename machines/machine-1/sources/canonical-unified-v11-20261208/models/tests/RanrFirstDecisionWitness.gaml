model first_decision_witness
import "../main.gaml"
global {
    bool ranr_coupled_physics <- true;
    bool ranr_recovery_trace <- true;
    list<int> ranr_recovery_witnesses <- [20534];
    string fixture_output <- "";
    // No new decision/RNG calls: serialize only selected existing inputs/results.
    action ranr_physical_boundary_observed {
        if ranr_recovery_trace and ranr_physics_until<=60.0 {
            loop v over:ranr_city_vehicles where (each.mobility_id in ranr_recovery_witnesses) {
                save to_json(["event"::"physical_boundary","seconds"::ranr_physics_until,"vehicle_id"::v.mobility_id,
                    "x"::v.location.x,"y"::v.location.y,"road"::(v.current_road=nil ? -1 : v.current_road.index),
                    "lane"::v.lowest_lane,"speed"::v.speed,"metres"::v.ranr_lifetime_metres,
                    "soc"::(v.is_ev ? elecar(v).battery_level : -1.0),"cooldown"::v.time_since_lane_change,
                    "last_change"::v.ranr_last_lane_change_physical_seconds,"armed"::v.ranr_motion_armed])+"\n"
                    to:ranr_recovery_trace_file format:"text" rewrite:false;
            }
        }
    }
    reflex finish_prefix when:ranr_initialized and cycle>=1 {
        do ranr_flush;
        // Same endpoint capture in observer-off/on controls; never score an
        // incomplete measurement cohort or manufacture a prefix fitness.
        save (ranr_city_vehicles collect ["id"::each.mobility_id,"x"::each.location.x,"y"::each.location.y,
            "speed"::each.speed,"metres"::each.ranr_lifetime_metres,"lane"::each.lowest_lane,
            "road"::(each.current_road=nil ? -1 : each.current_road.index),
            "soc"::(each.is_ev ? elecar(each).battery_level : -1.0),
            "cooldown"::each.time_since_lane_change,"armed"::each.ranr_motion_armed])
            to:ranr_output+"/prefix_vehicles.json" format:"json";
        vehicle observed_actor <- ranr_city_vehicles first_with (each.ranr_lifetime_metres>0.0);
        if observed_actor!=nil {
            save ranr_kernel_clock_state(observed_actor) to:ranr_output+"/prefix_rng_usage.json" format:"json";
        }
        save ["scope"::"Diagnostic first-tick prefix; never an accuracy result or fitness",
            "step"::step,"prediction_physical_clock"::ranr_prediction_physical_clock,"physical_seconds"::ranr_physics_until,
            "observer"::ranr_recovery_trace,"requests"::length(ranr_attempts),"intents"::length(ranr_intents),
            "completed_outcomes"::length(ranr_intent_outcomes),"fitness"::"NOT_AVAILABLE_IN_PREFIX"]
            to:fixture_output format:"json";
        write "RANR_FIRST_DECISION_WITNESS_OBSERVED";
        do pause;
    }
}
experiment "first_decision_witness" type:gui parent:"Run me" {
    parameter "fixture_output" var:fixture_output;
    parameter "ranr_recovery_trace_file" var:ranr_recovery_trace_file;
    parameter "ranr_recovery_trace" var:ranr_recovery_trace;
    parameter "ranr_prediction_physical_clock" var:ranr_prediction_physical_clock;
}
