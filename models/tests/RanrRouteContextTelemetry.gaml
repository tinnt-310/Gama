model context_projection_probe
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(10,10); string fixture_output <- "";
 map<string,unknown> ranr_request_context(elecar ev) {
  return ranr_record(["issuer"::0,"travel"::[-1.0],"distances"::[-1.0],"energy"::1.0,"energy_by_station"::[1.0],"max_kw"::50.0,"capacity"::37.23,"soc"::50.0,"vehicle_model"::"Herio Green","origin"::0,"connector_distance_m"::0.0,
   "route_turn_prefix"::[37990],"route_via_relations"::["15738574"],"origin_speed_mps"::2.5,"origin_path_active"::true]);
 }
 action ranr_register_attempt(elecar ev,map<string,unknown> request) {
  ranr_demands[ev.request_id] <- ["key"::1,"at"::0.0];
 }
 action ranr_finalize(elecar ev,string status,float at) {}
 init {
  ranr_enabled <- false;ranr_done <- true;ranr_calibrating <- true;ranr_warmup <- 0.0;ranr_measure <- 1.0;
  create charging_station with:[location::{0,0},ranr_sid::0];ranr_stations <- list(charging_station);
  create private_ev with:[location::{0,0}] {mobility_id <- 102001;request_id <- "fixture_request";ranr_participating <- false;ranr_demand_key <- 1;}
  do ranr_process_request(private_ev[0]);
  save "context\n"+ranr_context_buffer to:fixture_output format:"text";
  save "response\n"+ranr_driver_response_buffer to:fixture_output+".response.csv" format:"text";
  write "CONTEXT_PROJECTION_CALLER_EXECUTED";
 }
}
experiment "context_projection_probe" type:gui {parameter "fixture_output" var:fixture_output;}
