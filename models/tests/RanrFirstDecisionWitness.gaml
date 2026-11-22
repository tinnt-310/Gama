model first_decision_witness
import "../main.gaml"
global {
    bool ranr_coupled_physics <- true;
    bool ranr_recovery_trace <- true;
    list<int> ranr_recovery_witnesses <- [20534];
    string fixture_output <- "";
    // No new decision/RNG calls: serialize only selected existing inputs/results.
    action ranr_physical_boundary_observed {
        if ranr_physics_until<=60.0 {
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
        save ["scope"::"Diagnostic first-tick prefix; never an accuracy result or fitness",
            "step"::step,"prediction_physical_clock"::ranr_prediction_physical_clock,"physical_seconds"::ranr_physics_until]
            to:fixture_output format:"json";
        write "RANR_FIRST_DECISION_WITNESS_OBSERVED";
        do pause;
    }
}
experiment "first_decision_witness" type:gui parent:"Run me" {
    parameter "fixture_output" var:fixture_output;
    parameter "ranr_recovery_trace_file" var:ranr_recovery_trace_file;
    parameter "ranr_prediction_physical_clock" var:ranr_prediction_physical_clock;
}
