model frontend_parity_probe
import "../main.gaml"
global {
    action ranr_fleet_initialized {
        loop v over:ranr_city_vehicles { assert v.speed=0.0; }
        save (ranr_city_vehicles collect ["id"::each.mobility_id,"length"::each.vehicle_length,"speed"::each.speed,
            "max_speed"::each.max_speed,"speed_coeff"::each.speed_coeff,"max_acceleration"::each.max_acceleration,
            "max_deceleration"::each.max_deceleration,"headway"::each.time_headway,"lane"::each.lowest_lane,
            "x"::each.location.x,"y"::each.location.y,"clock"::ranr_kernel_clock_state(each)])
            to:ranr_output+"/initial_driving.json" format:"json";
    }
    action ranr_physical_boundary_observed {
        if ranr_physics_until>180.0 { return nil; }
        list<map<string,unknown>> states <- [];
        loop v over:ranr_city_vehicles where (each.mobility_id in [1000,10000,20007]) {
            states << ranr_record(["id"::v.mobility_id,"x"::v.location.x,"y"::v.location.y,"speed"::v.speed,
                "armed"::v.ranr_motion_armed,"road"::(v.current_road=nil ? -1 : v.current_road.index),
                "target"::(v.current_target=nil ? -1 : v.current_target.index),"distance"::v.distance_to_current_target,
                "lane"::v.lowest_lane,"length"::v.vehicle_length,"clock"::ranr_kernel_clock_state(v)]);
        }
        save to_json(["at_seconds"::ranr_physics_until,"cycle"::cycle,"states"::states])+"\n"
            to:ranr_output+"/frontend_physics_trace.jsonl" format:"text" rewrite:false;
    }
}
experiment "Frontend probe" type:gui parent:"Quick Preview" {
    parameter "Simulation seed (restart required)" var:seed <- 810041.0;
    parameter "Start hour (restart required)" var:initial_hour <- 5.5;
    parameter "Conventional vehicles (restart required)" var:cars <- 31;
    parameter "Private electric vehicles (restart required)" var:privates <- 17;
    parameter "Electric taxis (restart required)" var:taxis <- 11;
    parameter "Charging System (restart required)" var:charging_system_mode <- "mobile_robot" among:["fixed_station","mobile_robot"];
    parameter "Monte Carlo samples (restart required)" var:ranr_samples <- 32;
}
