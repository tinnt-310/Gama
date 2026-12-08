model soc_cutoff_observer
import "../main.gaml"
global {
 string fixture_output <- "";
 string fixture_trace <- "";
 init { save "seconds,soc,threshold,metres\n" to:fixture_trace format:"text"; }
 list<map<string,unknown>> witness_trace <- [];
 action ranr_physical_boundary_observed {
  if ranr_physics_until>=179.0*60.0 and ranr_physics_until<=200.0*60.0 {
   loop ev over:ev_population where (each.mobility_id=1020218) {
    witness_trace << ["seconds"::ranr_physics_until,"soc"::ev.battery_level,
     "threshold"::ev.soc_request_threshold,"metres"::ev.ranr_lifetime_metres,
     "speed"::ev.speed,"intent"::ev.charging_intent_id,"state"::ev.session_state,
     "route_complete"::(ev.final_target=nil)];
    save string(ranr_physics_until)+","+ev.battery_level+","+ev.soc_request_threshold+","+ev.ranr_lifetime_metres+"\n"
     to:fixture_trace format:"text" rewrite:false;
   }
  }
 }
 reflex cutoff_observation_finish when:time>=200.0*60.0 {
  save ["step_seconds"::step,"physical_seconds"::ranr_physics_until,
   "trace"::witness_trace,"needs"::ranr_need_records,"intents"::list(ranr_intents.values),
   "attempts"::ranr_attempts,"events"::session_events,
   "scope"::"Observational prefix only; not an accuracy result or reference replacement"]
   to:fixture_output format:"json";
  write "RANR_SOC_CUTOFF_OBSERVER_OBSERVED"; do pause;
 }
}
experiment "soc_cutoff_observer" type:gui parent:"Run me" { parameter "fixture_output" var:fixture_output; parameter "fixture_trace" var:fixture_trace; }
