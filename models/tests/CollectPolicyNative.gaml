model collect_policy_native
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(10,10);
 string fixture_output <- "";
 init {
  ranr_done <- true;
  list<float> empty_candidates <- [];
  assert ranr_shortest_feasible(empty_candidates,empty_candidates)=-1;
  assert ranr_shortest_feasible([100.0,200.0],[10.0,1.0])=0;
  assert ranr_shortest_feasible([100.0,200.0],[-1.0,1.0])=1;
  assert ranr_shortest_feasible([100.0,100.0],[1.0,1.0])=0;
  assert ranr_shortest_feasible([100.0,200.0],[-1.0,-1.0])=-1;
  assert ranr_shortest_feasible([-1.0,200.0],[1.0,1.0])=1;
  assert ranr_direction_from_tags('"oneway"=>"yes"')=1;
  assert ranr_direction_from_tags('"oneway"=>"-1"')=-1;
  assert ranr_direction_from_tags('"junction"=>"roundabout"')=1;
  assert ranr_direction_from_tags('"oneway"=>"no","junction"=>"roundabout"')=0;
  assert ranr_direction_from_tags('"surface"=>"asphalt"')=0;
  save ["status"::"COLLECT_POLICY_NATIVE_PASS","cases"::11,"shortest_uses"::"network metres over feasible candidates; SID tie-break",
   "driver_behavior"::"preserved","missing_direction"::"bidirectional declared assumption"] to:fixture_output format:"json";
  write "COLLECT_POLICY_NATIVE_PASS";
 }
}
experiment "collect_policy_native" type:gui { parameter "fixture_output" var:fixture_output; }
