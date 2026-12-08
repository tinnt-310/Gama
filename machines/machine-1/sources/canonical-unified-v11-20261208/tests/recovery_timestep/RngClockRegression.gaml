model rng_clock_audit
import "../../models/Mobility.gaml"
global {
 geometry shape <- rectangle(100,100);
 bool keyed_driving <- true;
 float mobility_master_seed <- 900101.0;
 string fixture_output <- "";
 bool recorded <- false;
 init { create building number:1; create car number:1 { is_work_car<-false; is_entertainment_car<-false; } }
 reflex observe when: time>=60.0 and !recorded {
  list<map> rows <- [];
  loop i from:0 to:19 {
   car[0].mobility_id <- 1000+i;
   rows << ["id"::1000+i,"time"::time,"cycle"::cycle,"lunch"::car[0].mobility_flip(0.5,1),"duration"::car[0].mobility_range(0.5,1.5,9)];
  }
  save rows to:fixture_output format:"json";
  recorded <- true;
  write "RNG_CLOCK_AUDIT_COMPLETE";
 }
}
experiment "rng_clock_audit" type:gui { parameter "step" var:step; parameter "fixture_output" var:fixture_output; }
