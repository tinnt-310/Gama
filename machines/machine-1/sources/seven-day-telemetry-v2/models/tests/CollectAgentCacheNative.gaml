model collect_agent_cache_native
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(10,10);
 string fixture_output <- "";
 init {
  ranr_done <- true; ranr_agent_query_cache <- true;
  create intersection with:[location::{0,0}];
  create building with:[location::{0,0},closest_intersection::intersection[0]];
  create car number:2 with:[location::{0,0}];
  create private_ev number:1 with:[location::{0,0}];
  ranr_fleet_ready <- true;
  list<vehicle> raw <- agents of_generic_species vehicle;
  assert (ranr_city_vehicles collect each.index)=(raw collect each.index);
  assert length(ev_population)=1;
  vehicle visitor <- nil;
  create taxi_ev with:[location::{0,0}] { visitor <- self; }
  do ranr_configure_vehicle(visitor,20000,"taxi",true);
  raw <- agents of_generic_species vehicle;
  assert (ranr_city_vehicles collect each.index)=(raw collect each.index);
  assert length(ev_population)=2;
  ask visitor { do die; }
  ranr_fleet_generation <- ranr_fleet_generation+1;
  raw <- agents of_generic_species vehicle;
  assert (ranr_city_vehicles collect each.index)=(raw collect each.index);
  assert length(ev_population)=1 and ranr_agent_cache_rebuilds=3;
  save ["status"::"COLLECT_AGENT_CACHE_PASS","rebuilds"::ranr_agent_cache_rebuilds,"ordering"::"native generic-species ordering unchanged"] to:fixture_output format:"json";
  write "COLLECT_AGENT_CACHE_PASS";
 }
}
experiment "collect_agent_cache_native" type:gui { parameter "fixture_output" var:fixture_output; }
