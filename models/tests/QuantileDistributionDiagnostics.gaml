model quantile_distribution_diagnostics
import "../ranr/Runtime.gaml"
global {
 string fixture_output <- "";
 init {
  ranr_done <- true;
  map<string,unknown> empty_snapshot <- ["sid"::0,"issued"::0.0,"source"::"prior","powers"::[24.0],"release_lo"::[0.0],"release_hi"::[0.0],"busy"::[],"queue"::[],"aggregate_kw"::24.0];
  map<string,unknown> occupied_snapshot <- ["sid"::0,"issued"::0.0,"source"::"prior","powers"::[24.0],"release_lo"::[0.0],"release_hi"::[0.0],"busy"::[],"queue"::[["low"::43.2,"high"::43.2,"max_kw"::100.0,"capacity"::60.13,"soc"::0.0]],"aggregate_kw"::24.0];
  list<map<string,unknown>> pool <- [];
  loop i from:1 to:19 { pool << empty_snapshot; }
  pool << occupied_snapshot;
  map<string,unknown> observation <- ["at"::0.0,"snapshots"::[empty_snapshot],"rates"::[0.0],"watermarks"::[0.0],"exposure"::[],"resolutions"::[]];
  map<string,unknown> request <- ["key"::123,"at"::0.0,"issuer"::0,"origin"::0,"energy"::1.0,"max_kw"::24.0,"capacity"::18.64,"soc"::50.0,"context"::"private","travel"::[0.0]];
  list<map<string,unknown>> records <- [];
  loop master over:[900001.0,900002.0,900003.0] {
   loop size over:[256,1024,8192] {
    map<int,unknown> cache <- []; map<int,unknown> diagnostic_cache <- [];
    map<string,unknown> responses <- []; map<int,unknown> contexts <- [];
    map<string,unknown> payload <- ranr_record(["snapshot"::empty_snapshot,"observation"::observation,"request"::request,"samples"::size,"method"::"No-P2P","priors"::[0::pool],"scenario_cache"::[],"reuse"::true,"release_fractions"::[0.0],"energy_fractions"::[0.0],"seed"::master,"step"::60.0,"physical_forecast_clearance"::true,"incremental_externality"::false,"efficiency"::0.9,"capacity"::18.64,"taper_soc"::[0.0,100.0],"taper_factors"::[1.0,1.0],"horizon"::120.0,"ttl"::180.0,"probability"::1.0,"etas"::[1.0],"response_prior"::[],"contexts"::[],"has_arrival_prior"::false,"defer"::0.0,"comply"::1.0,"prior_rate"::0.0,"lookback"::5.0,"warmup"::0.0,"measure"::120.0]);
    payload["scenario_cache"] <- cache; payload["response_prior"] <- responses; payload["contexts"] <- contexts;
    map<string,unknown> control <- ranr_kernel_estimate(payload);
    payload["diagnostics"] <- true; payload["scenario_cache"] <- diagnostic_cache;
    map<string,unknown> diagnostic <- ranr_kernel_estimate(payload);
    assert to_json(control["result"])=to_json(diagnostic["result"]);
    assert int(control["queue_calls"])=int(diagnostic["queue_calls"]);
    assert length(list(diagnostic["waiting_samples"]))=size;
    assert !("waiting_samples" in control.keys);
    records << ["seed"::master,"samples"::size,"result"::diagnostic["result"],"waits"::diagnostic["waiting_samples"],"diagnostic_off_on_summary_identical"::true];
   }
  }
  save records to:fixture_output format:"json";
  write "QUANTILE_NATIVE_DIAGNOSTIC_PARITY_PASS"; do pause;
 }
}
experiment "quantile_distribution_diagnostics" type:gui { parameter "fixture_output" var:fixture_output; }
