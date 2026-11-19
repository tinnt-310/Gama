model recovery_driver_draws
import "../ranr/Runtime.gaml"
global {
    geometry shape <- rectangle(100,100);
    string fixture_output <- "";
    init {
        ranr_done <- true; ranr_enabled <- false;
        list<map<string,unknown>> samples <- [];
        loop request_key over:[192,210,212] {
            float outside <- keyed_uniform(900101,211,request_key,0);
            float comply <- keyed_uniform(900101,212,request_key,0);
            samples << ["request_key"::request_key,"domain211"::outside,"domain212"::comply,
                "defer"::(outside<0.05),"compliant"::(comply<0.8)];
        }
        save ["samples"::samples,"scope"::"Native keyed arithmetic and frozen driver predicates only; not historical policy input reconstruction"]
            to:fixture_output format:"json";
        write "RANR_RECOVERY_DRIVER_DRAWS_OBSERVED"; do pause;
    }
}
experiment "recovery_driver_draws" type:gui { parameter "fixture_output" var:fixture_output; }
