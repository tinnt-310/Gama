from pathlib import Path
import live_report


def process(proc,pid,parent,start,command):
    p=proc/str(pid);p.mkdir();fields=['S',str(parent)]+['0']*17+[str(start)]+['0']*5
    (p/'stat').write_text(f'{pid} (worker) '+' '.join(fields));(p/'cmdline').write_bytes(command.encode().replace(b' ',b'\0'))


def tree(tmp_path):
    proc=tmp_path/'proc';(proc/'sys/kernel/random').mkdir(parents=True);(proc/'sys/kernel/random/boot_id').write_text('boot')
    process(proc,11,1,123,'python worker.py');process(proc,22,11,456,'/opt/gama-platform/jdk/bin/java msi.gama.headless.product plan.xml')
    process(proc,33,1,789,'/opt/gama-platform/jdk/bin/java msi.gama.headless.product unrelated.xml')
    return proc,dict(active_owned_processes=[dict(pid=11,start_ticks='123',boot_id='boot')])


def test_counts_only_verified_owned_gama_descendants(tmp_path):
    proc,state=tree(tmp_path);assert [x['pid'] for x in live_report.owned_native_java(state,proc)]==[22]


def test_reused_owner_pid_is_unknown_not_zero(tmp_path):
    proc,state=tree(tmp_path);state['active_owned_processes'][0]['start_ticks']='999'
    assert live_report.owned_native_java(state,proc) is None


def test_invisible_owner_is_unknown_not_zero(tmp_path):
    proc,state=tree(tmp_path);state['active_owned_processes'][0]['pid']=99
    assert live_report.owned_native_java(state,proc) is None


def test_unrelated_java_does_not_imply_active_research(tmp_path):
    proc,state=tree(tmp_path);assert live_report.owned_native_java({},proc)==[]


def test_collect_scope_precedes_history_and_reports_progress():
    master={'tasks':{'COLLECT':{'state':'RUNNING','owner':{'pid':11}}},'worker_observations':[{'task':'COLLECT','progress':{'value':{'simulated_minutes':35}}}]}
    text=live_report.current_scope_header(master,{'tasks':[{'id':'COLLECT','source':{'commit':'abcdef123456789'}}]}, {'scope':'Shortest Path train only'},'2026-12-02',[])
    assert 'Shortest Path train only' in text and '35 phút' in text and 'abcdef123456' in text
    assert 'held-out không thuộc' in text and 'Mission chưa hoàn tất' in text


def test_header_never_converts_unknown_visibility_to_zero():
    text=live_report.current_scope_header({}, {}, {}, 'now',None)
    assert 'không suy ra số JVM bằng0' in text and '**0**' not in text
