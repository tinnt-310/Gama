from pathlib import Path
import json
from ranr.gama.validation import check_models, run_model
from ranr.gama.infrastructure import validate_robot_state
from ranr.gama.native_kernel import registration

BASE = Path(__file__).resolve().parent
check_models()
fixtures = [
 ('models/tests/RanrPhysicalTests.gaml','ranr_physical',16,'RANR_PHYSICAL_PASS',{}),
 ('models/tests/RanrProtocolTests.gaml','ranr_protocol',1,'RANR_PROTOCOL_PASS',{}),
 ('models/tests/RanrPortOutageTests.gaml','ranr_port_outage',8,'RANR_PORT_OUTAGE_PASS',{}),
 ('models/tests/RanrBehaviorTests.gaml','ranr_behavior',1,'RANR_BEHAVIOR_PASS',{}),
 ('models/tests/RanrCommunicationCounterTests.gaml','communication_counter',1,'RANR_COMMUNICATION_COUNTER_PASS',{}),
 ('models/tests/VinfastServiceNative.gaml','vinfast_service_native',1,'VINFAST_NATIVE_SERVICE_PASS',{'charging_system_mode':('STRING','mobile_robot')}),
 ('models/tests/VinfastRechargeNative.gaml','vinfast_native_recharge',1,'VINFAST_NATIVE_RECHARGE_PASS',{'charging_system_mode':('STRING','mobile_robot')}),
 (str(BASE/'ExactTelemetry.gaml'),'exact_telemetry',1,'EXACT_ROBOT_TELEMETRY_PASS',{}),
]
results = []
for model,experiment,steps,marker,parameters in fixtures:
    raw = BASE / ('fixture_' + experiment + '.json')
    if experiment.startswith('vinfast') or experiment == 'exact_telemetry':
        parameters = dict(parameters, fixture_output=('STRING',str(raw)))
    console = run_model(model,experiment,steps,marker,parameters=parameters,
                        resource_output=BASE/('resources_'+experiment+'.json'))
    expected = 'RANR_KERNEL_ABI=utf8-counter-v1 file:' + registration()['jar']
    if expected not in console:
        raise ValueError('Actual private kernel identity missing')
    (BASE/('console_'+experiment+'.log')).write_text(console)
    if experiment in ('vinfast_native_recharge','exact_telemetry'):
        validate_robot_state(json.loads(raw.read_text()))
    if experiment == 'exact_telemetry':
        if json.loads(raw.read_text())['telemetry_encoding'] != 'binary64-hex-v1':
            raise ValueError('Actual Native export lacks exact producer values')
    results.append(dict(model=model,experiment=experiment,status='NATIVE_FIXTURE_PASS',
                        private_kernel=registration()['jar']))
    print('BUNDLE_AND_FIXTURE_VERIFIED ' + experiment,flush=True)
(BASE/'NATIVE_PREFLIGHT.json').write_text(json.dumps(dict(status='PASS',fixtures=results),indent=2)+'\n')
