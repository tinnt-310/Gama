model recovery_driver_draws
import "../ranr/Runtime.gaml"
global {
    geometry shape <- rectangle(100,100);
    string fixture_output <- "";
    init {
        ranr_done <- true; ranr_enabled <- false;
        // GAMA JSON serialization rounds floating fields to8 decimal places.
        // Native text concatenation retains Double precision, as production CSV
        // traces do. Preserve the same1e-12 diagnostic comparison contract.
        string raw <- "{\"samples\":[";
        bool first_sample <- true;
        loop request_key over:[192,210,212] {
            float outside <- keyed_uniform(900101.0,211,request_key,0);
            float comply <- keyed_uniform(900101.0,212,request_key,0);
            if !first_sample { raw <- raw+","; }
            first_sample <- false;
            raw <- raw+"{\"request_key\":"+request_key+",\"domain211\":"+outside+
                ",\"domain212\":"+comply+",\"defer\":"+(outside<0.05)+
                ",\"compliant\":"+(comply<0.8)+"}";
        }
        raw <- raw+"],\"scope\":\"Native full-precision text export; frozen predicates only, not historical policy input reconstruction\"}";
        save raw to:fixture_output format:"text";
        write "RANR_RECOVERY_DRIVER_DRAWS_OBSERVED"; do pause;
    }
}
experiment "recovery_driver_draws" type:gui { parameter "fixture_output" var:fixture_output; }
