from dataclasses import asdict
import json
import subprocess
from unittest.mock import Mock,patch
import pytest
from ranr.gama.headless import RunConfig,bounded_wall_timeout
from ranr.gama import monitoring


def test_explicit_absent_timeout_roundtrips_without_changing_defaults():
    config=RunConfig(development=True,timeout_seconds=None)
    assert json.loads(json.dumps(asdict(config)))['timeout_seconds'] is None
    assert RunConfig(development=True).timeout_seconds==21600

@pytest.mark.parametrize('bad',[0,-1,float('nan'),float('inf'),True])
def test_invalid_wall_timeout_rejected(bad):
    with pytest.raises(ValueError,match='timeout_seconds'):RunConfig(timeout_seconds=bad)


def test_absent_internal_deadline_respects_supplied_campaign_budget():
    assert bounded_wall_timeout(None,13.)==13.
    assert bounded_wall_timeout(10.,13.)==10.
    assert bounded_wall_timeout(20.,13.)==13.
    assert bounded_wall_timeout(None,None) is None


def test_healthy_process_outlives_previous_default_deadline(tmp_path):
    process=Mock(pid=123,args=['fixture']);process.wait.side_effect=[subprocess.TimeoutExpired('fixture',1),0]
    with patch.object(monitoring.time,'monotonic',side_effect=[0.,21601.,21602.]),patch.object(monitoring,'check_training_cancelled'):
        assert monitoring.wait_for_gama(process,tmp_path/'xml.log',None,{})==0
    assert process.wait.call_count==2
    assert all(call.kwargs['timeout']==1. for call in process.wait.call_args_list)
    process.terminate.assert_not_called();process.kill.assert_not_called()


def test_finite_wall_timeout_still_expires(tmp_path):
    process=Mock(pid=123,args=['fixture'])
    with patch.object(monitoring.time,'monotonic',side_effect=[0.,11.]),patch.object(monitoring,'check_training_cancelled'):
        with pytest.raises(subprocess.TimeoutExpired):monitoring.wait_for_gama(process,tmp_path/'xml.log',10.,{})
    process.wait.assert_not_called()


def test_progress_watchdog_can_poll_without_wall_deadline(tmp_path):
    process=Mock(pid=123,args=['fixture']);process.wait.return_value=0
    with patch.object(monitoring.time,'monotonic',side_effect=[0.,1.]),patch.object(monitoring,'process_group',return_value=[]),patch.object(monitoring,'check_training_cancelled'):
        assert monitoring.wait_for_gama(process,tmp_path/'launch.log',None,{'RANR_STALL_SECONDS':'10'})==0
    process.wait.assert_called_once_with(timeout=30.)


@pytest.mark.parametrize('configured,budget',[(None,None),(None,60.),(10.,100.)])
def test_actual_run_passes_optional_timeout_through_both_launch_phases(tmp_path,configured,budget):
    from ranr.gama.headless import run
    import xml.etree.ElementTree as ET
    folder=tmp_path/'native';limits=[]
    class ReachedSimulation(Exception):pass
    def launcher(arguments,log,timeout,environment):
        limits.append(timeout)
        if arguments[0]=='-xml':
            root=ET.Element('Experiment_plan');sim=ET.SubElement(root,'Simulation');ET.SubElement(sim,'Parameters');ET.SubElement(sim,'Outputs');ET.ElementTree(root).write(arguments[-1])
        else:raise ReachedSimulation('Both compile and simulation launches reached')
    with patch('ranr.gama.headless._launch',side_effect=launcher):
        with pytest.raises(ReachedSimulation):run(RunConfig(development=True,timeout_seconds=configured),[0.]*20,folder,wall_limit=budget)
    assert len(limits)==2
    if configured is None and budget is None:assert limits==[None,None]
    else:
        maximum=min(v for v in [configured,budget] if v is not None)
        assert all(0<v<=maximum for v in limits)
