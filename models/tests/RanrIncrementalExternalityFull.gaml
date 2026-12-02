// Experimental full workload, no prefix stop or simplified fitness.
model incremental_externality_full
import "../main.gaml"
global {
    bool ranr_prediction_physical_clock <- true;
    bool ranr_coupled_physics <- true;
}
experiment "incremental_externality_full" type:gui parent:"Run me" {
    parameter "Physical forecast" var:ranr_prediction_physical_clock;
    parameter "Incremental externality" var:ranr_incremental_externality;
}
