// DRAFT / NOT_COMPILED / NOT_AUTHORIZED. Source-bundle registration required.
model full_paired_p01
// Intended location in a separately registered source: models/tests/FullPairedP01.gaml
import "../main.gaml"
global {
    bool ranr_prediction_physical_clock <- true;
    bool ranr_coupled_physics <- true;
}
// No prefix pause, early finish, objective/seed/threshold modification.
// Use inherited original full Runtime finish/completion and strict F04 validation.
experiment "full_paired_p01" type:gui parent:"Run me" {
    parameter "Physical forecast" var:ranr_prediction_physical_clock;
}
