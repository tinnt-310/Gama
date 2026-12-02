model collect_reachability_native
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(300,100);
 string fixture_output <- "";
 init {
  ranr_done <- true; ranr_calibrating <- true;
  create building number:1;
  create intersection with:[location::{0,0}];
  create intersection with:[location::{100,0}];
  create intersection with:[location::{200,0}];
  create road with:[shape::polyline([{0,0},{100,0}])];
  access_intersections <- list(intersection);
  road_network <- as_driving_graph(list(road),intersection) with_shortest_path_algorithm "Dijkstra";
  create charging_station with:[location::intersection[1].location,closest_intersection::intersection[1],ranr_sid::0];
  create charging_station with:[location::intersection[2].location,closest_intersection::intersection[2],ranr_sid::1];
  create charging_station with:[location::intersection[0].location,closest_intersection::intersection[0],ranr_sid::2];
  ranr_stations <- list(charging_station);
  create private_ev with:[location::intersection[0].location,battery_capacity_kwh::18.64,consumption_kwh_km::0.11,battery_level::100.0,ranr_max_kw::24.0,soc_session_target::85.0];
  elecar probe <- private_ev[0];
  map<string,unknown> from_a <- ranr_request_context(probe);
  path absent <- path_between(road_network,intersection[0],intersection[2]);
  probe.location <- intersection[1].location;
  map<string,unknown> from_b <- ranr_request_context(probe);
  probe.location <- intersection[0].location; probe.battery_level <- 1.0;
  map<string,unknown> low_energy <- ranr_request_context(probe);
  save ["from_a"::from_a,"from_b"::from_b,"low_energy"::low_energy,"absent_route_is_nil"::(absent=nil),"absent_route_edge_count"::(absent=nil ? -1 : length(absent.edges))]
      to:fixture_output format:"json";
  assert list<float>(from_a["distances"])=[100.0,-1.0,0.0];
  assert list<float>(from_b["distances"])=[0.0,-1.0,-1.0];
  assert list<float>(low_energy["travel"])[0]<0.0;
  write "COLLECT_REACHABILITY_NATIVE_PASS";
 }
}
experiment "collect_reachability_native" type:gui { parameter "fixture_output" var:fixture_output; }
