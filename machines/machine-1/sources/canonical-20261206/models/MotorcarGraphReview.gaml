model motorcar_graph_review
import "main.gaml"
global {
 bool ranr_enabled <- false; bool ranr_done <- true;
 int cars <- 0; int privates <- 0; int taxis <- 0;
 string fixture_output <- "";
 string csv_file_path <- "../outputs/graph_review.csv";
 reflex review when:cycle=0 {
  map<string,unknown> cases_document <- json_file("../tests/fixtures/raw_osm_turn_cases.json").contents;
  list<map<string,unknown>> cases <- cases_document["cases"];
  list<map<string,unknown>> traces <- [];
  loop item over:cases {
   map<string,unknown> checked <- ranr_kernel_route(["op"::"trace","arcs"::item["arcs"]]);
   assert bool(checked["valid"])=bool(item["valid"]);
   assert int(checked["first_rejected_index"])=int(item["first_rejected_index"]);
   traces << ["label"::item["label"],"arcs"::item["arcs"],"actual"::checked];
  }
  list<map<string,unknown>> rows <- [];
  loop origin over:all_stations {
   loop destination over:all_stations {
    map<string,unknown> routed <- ranr_kernel_route(["op"::"query","source"::origin.closest_intersection,"target"::destination.closest_intersection]);
    path route <- routed["path"];
    map<string,unknown> early <- ranr_kernel_route(["op"::"query_one","source"::origin.closest_intersection,"target"::destination.closest_intersection]);
    path early_route <- early["path"];
    assert float(early["distance"])=float(routed["distance"]);
    assert (early_route=nil ? [] : list<road>(early_route.edges))=(route=nil ? [] : list<road>(route.edges));
    list<int> arc_ids <- route=nil ? [] : (list<road>(route.edges) collect each.ranr_route_arc);
    rows << ["from"::origin.name,"to"::destination.name,"distance"::float(routed["distance"]),"arcs"::arc_ids];
   }
  }
  list<map<string,unknown>> edges <- [];
  loop r over:list(road) { edges << ["id"::r.ranr_route_arc,"osm_id"::r.osm_id,"maxspeed_mps"::r.maxspeed,"points"::r.shape.points,"metres"::r.shape.perimeter]; }
  save ["raw_turn_traces"::traces,"station_paths"::rows,"arcs"::edges,"offset"::ranr_projection_offset,"stations"::(all_stations collect ["name"::each.name,"location"::each.location,"portal"::each.closest_intersection.location])]
    to:fixture_output format:"json";
  assert length(rows)=121;
  write "MOTORCAR_GRAPH_REVIEW_EXECUTED";
 }
}
experiment "motorcar_graph_review" type:gui { parameter "fixture_output" var:fixture_output; parameter "csv_file_path" var:csv_file_path; }
