model phase_trace_probe
// DRAFT: must compile and pass observer off/on parity before scientific use.
import "RanrFirstDecisionWitness.gaml"
global {
    bool ranr_phase_trace <- true;
    string ranr_phase_trace_file <- "";
    int ranr_phase_sequence <- 0;
    list<int> ranr_phase_ids <- [3304,3435,1040052,1020075,1000];
    action ranr_phase_record(vehicle observed,string phase) {
        if !ranr_phase_trace or !(observed.mobility_id in ranr_phase_ids) { return nil; }
        assert ranr_phase_trace_file!="";
        ranr_phase_sequence <- ranr_phase_sequence+1;
        save to_json(["sequence"::ranr_phase_sequence,"phase"::phase,"vehicle_id"::observed.mobility_id,
            "cycle"::cycle,"world_seconds"::time,"physical_until_seconds"::ranr_physics_until,
            "event_seconds"::(ranr_event_minutes*60.0),"day_start"::observed.day_start,
            "day_start_time"::observed.day_start_time,"day_end_time"::observed.day_end_time,
            "work_car"::observed.is_work_car,"has_route"::(observed.final_target!=nil),
            "armed"::observed.ranr_motion_armed,"inbound"::observed.ranr_inbound,
            "x"::observed.location.x,"y"::observed.location.y,"speed"::observed.speed,
            "metres"::observed.ranr_lifetime_metres,"soc"::(observed.is_ev ? elecar(observed).battery_level : -1.0),
            "road"::(observed.current_road=nil ? -1 : observed.current_road.index),"lane"::observed.lowest_lane])+"\n"
            to:ranr_phase_trace_file format:"text" rewrite:false;
    }
    action ranr_physical_boundary_observed {
        if ranr_phase_trace and ranr_physics_until<=60.0 {
            loop v over:ranr_city_vehicles where (each.mobility_id in ranr_phase_ids) {
                do ranr_phase_record(v,"physical_boundary");
            }
        }
    }
}
experiment "phase_trace_probe" type:gui parent:"first_decision_witness" {
    parameter "Phase trace" var:ranr_phase_trace;
    parameter "Phase trace file" var:ranr_phase_trace_file;
}
