model diagnostic_dto_regression
import "../ranr/Runtime.gaml"
global {
 geometry shape <- rectangle(100,100);
 string fixture_output <- "";
 init {
  ranr_done <- true; ranr_enabled <- false;
  create intersection with:[location::{0,0}];
  create private_ev number:1 { mobility_id <- 1020218; }
  map<string,unknown> demand <- ["ev"::private_ev[0],"key"::1,"at"::0.0];
  // Project the native reference-bearing state into scalar ledger fields.
  map<string,unknown> dto <- ["vehicle_id"::elecar(demand["ev"]).mobility_id,
   "request_key"::int(demand["key"]),"at"::float(demand["at"]),"dto_only"::true];
  save dto to:fixture_output format:"json";
  map<string,unknown> restored <- json_file(fixture_output).contents;
  assert int(restored["vehicle_id"])=1020218 and bool(restored["dto_only"]);
  write "RANR_DIAGNOSTIC_DTO_PASS";
 }
}
experiment "diagnostic_dto" type:gui { parameter "fixture_output" var:fixture_output; }
