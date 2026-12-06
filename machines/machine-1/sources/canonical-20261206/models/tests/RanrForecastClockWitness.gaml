model forecast_clock_witness
import "../ranr/Prediction.gaml"

global {
    geometry shape <- rectangle(100,100);
    float step <- 60.0;
    string fixture_output <- "";
    int ranr_samples <- 2;
    // Frozen synthetic diagnostic input. No calibration, GIS, fleet or fitness.
    float ranr_prior_rate <- 0.0;
    float ranr_prior_background_rate <- 0.0;
    float ranr_arrival_probability <- 0.0;
    list<float> ranr_release_fractions <- [0.5];
    list<float> ranr_energy_fractions <- [0.5];
    list<float> ranr_eta_factors <- [1.0];
    init {
        assert fixture_output!="";
        float expected <- ranr_prediction_physical_clock ? 0.4 :
            (step/60.0)*ceil(0.4/(step/60.0)-1e-10);
        list<map<string,unknown>> jobs <- [
            ["port"::0,"at"::0.0,"energy"::0.36,"max_kw"::60.0],
            ["at"::0.0,"energy"::0.9,"max_kw"::60.0,"probe"::true]];
        map<string,unknown> schedule <- ranr_service_schedule_clock(
            [60.0],jobs,60.0,10.0,ranr_prediction_physical_clock);
        assert abs(list<float>(schedule["starts"])[1]-expected)<=1e-7;
        list<map<string,unknown>> estimates <- [];
        loop method over:["RANR-AW","No-P2P","No-Prediction","Fixed-Weights"] {
            ranr_method <- method;
            map<string,unknown> snapshot <- ["sid"::0,"source"::"peer","issued"::0.0,
                "powers"::[60.0],"release_lo"::[0.4],"release_hi"::[0.4],
                "queue"::[],"aggregate_kw"::60.0];
            map<string,unknown> observation <- ["at"::0.0,"exposure"::[],
                "watermarks"::[0.0],"rates"::[0.0]];
            map<string,unknown> request <- ["key"::141,"energy"::0.9,
                "max_kw"::60.0,"travel"::[0.0]];
            map<string,unknown> estimate <- ranr_estimate(snapshot,observation,request);
            assert abs(float(estimate["mean"])-expected)<=1e-7;
            estimates << ["method"::method,"result"::estimate];
        }
        save ["scope"::"Frozen diagnostic; never scientific accuracy or candidate fitness",
            "step_seconds"::step,"physical_forecast"::ranr_prediction_physical_clock,
            "compiled_scheduler"::ranr_compiled_scheduler,"compiled_estimate"::ranr_compiled_estimate,
            "expected_wait"::expected,"schedule"::schedule,"estimates"::estimates]
            to:fixture_output format:"json";
        write "RANR_FORECAST_CLOCK_WITNESS_PASS";
    }
}

experiment "forecast_clock_witness" type:gui {
    parameter "step" var:step;
    parameter "fixture_output" var:fixture_output;
    parameter "ranr_prediction_physical_clock" var:ranr_prediction_physical_clock;
    parameter "ranr_compiled_scheduler" var:ranr_compiled_scheduler;
    parameter "ranr_compiled_estimate" var:ranr_compiled_estimate;
}
