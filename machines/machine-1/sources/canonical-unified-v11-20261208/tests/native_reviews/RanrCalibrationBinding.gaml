model calibration_binding
import "../../models/tests/RanrFleetTests.gaml"
global {
    reflex check_calibration_binding when:cycle=3 {
        assert ranr_calibration_source="GAMA_train";
        assert length(ranr_energy_prior)=6475 and length(ranr_arrival_prior)=6475;
        assert length(ranr_prior_snapshots)=1408;
        assert length(ranr_stations)=11;
        assert sum(ranr_stations collect each.installed_port_count)=125;
        write "RANR_ORIGINAL_CALIBRATION_BINDING_PASS "+ranr_method;
    }
}
experiment "calibration_binding" type:gui parent:"unified_fleet_test";
