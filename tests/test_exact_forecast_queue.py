import collections
from fractions import Fraction as Q
import heapq
import json
import random
import subprocess
from pathlib import Path
import pytest
from ranr.paths import ROOT

@pytest.fixture(scope='module')
def java(tmp_path_factory):
    folder=tmp_path_factory.mktemp('exact_fifo_java')
    cp=str(ROOT.parent/'kernel/ranrkernel.jar')+':/opt/gama-platform/plugins/*'
    subprocess.run(['/opt/gama-platform/jdk/bin/javac','-proc:none','-cp',cp,'-d',str(folder),str(ROOT/'scripts/java/ExactQueueHarness.java')],check=True,capture_output=True)
    def run(jobs,powers,until=1e6,eta=.9,factor='1.0',aggregate=None,reject=False):
        lines=[f'{eta},{sum(powers) if aggregate is None else aggregate},{until},{factor}',','.join(map(str,powers))]
        lines += [','.join(map(str,[j.get('at',0),j['energy'],j['max_kw'],j.get('port','-'),j.get('service_until',1e100)])) for j in jobs]
        r=subprocess.run(['/opt/gama-platform/jdk/bin/java','-cp',str(folder)+':'+cp,'evstation.ranrkernel.ExactQueueHarness'],input='\n'.join(lines)+'\n',text=True,capture_output=True)
        if reject:
            assert r.returncode and 'IllegalArgumentException' in r.stderr
            return
        assert not r.returncode,r.stderr
        return json.loads(r.stdout)
    return run


def oracle(jobs,powers,until=1e6,eta=.9,factor=1.):
    # Direct exact start/finish event reconstruction, independent of the native
    # integrator's residual subtraction and completion thresholds.
    powers=list(map(Q,powers)); horizon=Q(until); busy={};releases=[];starts={};finishes={};ready=collections.deque()
    arrivals=sorted((Q(max(0.,j.get('at',0))),i) for i,j in enumerate(jobs) if 'port' not in j)
    def start(i,p,t):
        rate=Q(eta)*min(powers[p],Q(jobs[i]['max_kw'])*Q(factor))/60
        starts[i]=t;finishes[i]=t+Q(jobs[i]['energy'])/rate;busy[p]=i
        heapq.heappush(releases,(finishes[i],p,i))
    for i,j in enumerate(jobs):
        if 'port' in j:start(i,j['port'],Q(0))
    k=0
    while k<len(arrivals) or releases:
        candidates=([arrivals[k][0]] if k<len(arrivals) else [])+([releases[0][0]] if releases else [])
        t=min(candidates)
        if t>horizon:break
        while releases and releases[0][0]<=t:
            _,p,i=heapq.heappop(releases);assert busy.pop(p)==i
        while k<len(arrivals) and arrivals[k][0]<=t:ready.append(arrivals[k][1]);k+=1
        while ready:
            free=[p for p in range(len(powers)) if p not in busy and powers[p]>0]
            if not free:break
            start(ready.popleft(),min(free,key=lambda p:(-powers[p],p)),t)
    return dict(starts=[float(starts[i]) if i in starts else -1. for i in range(len(jobs))],
                finishes=[float(finishes[i]) if i in finishes and finishes[i]<=horizon else -1. for i in range(len(jobs))],
                services=[float(min(finishes[i],horizon)-starts[i]) if i in starts else 0. for i in range(len(jobs))],
                waits=[float(starts[i]-Q(max(0.,jobs[i].get('at',0)))) if i in starts else max(0.,float(horizon-Q(jobs[i].get('at',0)))) for i in range(len(jobs))])

def check(java,jobs,powers,**kw):
    actual=java(jobs,powers,**kw);expected=oracle(jobs,powers,**kw)
    for field in expected:assert actual[field]==pytest.approx(expected[field],rel=1e-13,abs=1e-10)
    for i,j in enumerate(jobs):
        assert actual['received'][i]+actual['remaining'][i]==pytest.approx(j['energy'],rel=1e-13,abs=1e-12)
    return actual


def test_captured_native85_job_port_assignment(java):
    data=json.loads((ROOT/'tests/fixtures/exact_fifo_captured85.json').read_text())
    actual=check(java,data['jobs'],data['snapshot']['powers'])
    i=data['probe_index'];assert actual['services'][i]==pytest.approx(44.44444444444444,abs=1e-10)
    assert actual['waits'][i]==pytest.approx(217.22148925222913,abs=1e-10)

@pytest.mark.parametrize('seed',range(24))
def test_independent_fraction_event_matrix(java,seed):
    rng=random.Random(71211+seed);powers=[rng.choice([11.,24.,30.,60.,100.]) for _ in range(1+seed%7)]
    jobs=[dict(port=p,at=0.,energy=rng.choice([0.,.001,1.,20.]),max_kw=rng.choice([24.,80.,120.])) for p in range(seed%len(powers))]
    jobs += [dict(at=rng.choice([0.,.125,.12500000001,17.,rng.random()*50]),energy=rng.choice([0.,1e-12,.125,1.,20.]),max_kw=rng.choice([24.,80.,120.])) for _ in range(1+seed*3)]
    check(java,jobs,powers)

@pytest.mark.parametrize('cut',[1e-12,.125,.12500000001,1.,30.])
def test_fractional_horizon_and_zero_energy(java,cut):
    check(java,[dict(at=0.,energy=1.,max_kw=24.),dict(at=.125,energy=0.,max_kw=24.),dict(at=.12500000001,energy=1e-12,max_kw=24.)],[24.],until=cut)


def test_simultaneous_completion_before_highest_power_dispatch(java):
    # eta1 makes both observed ports finish exactly at t1; FIFO sees both free.
    actual=check(java,[dict(port=0,energy=1.,max_kw=60.),dict(port=1,energy=.5,max_kw=30.),dict(at=1.,energy=1.,max_kw=60.)],[60.,30.],eta=1.)
    assert actual['starts'][2]==1. and actual['services'][2]==1.


def test_constant_taper_respects_port_limit(java):
    check(java,[dict(at=0.,energy=20.,max_kw=120.)],[60.],factor=.5)

@pytest.mark.parametrize('kwargs', [dict(aggregate=10.),dict(factor='1.0:0.5')])
def test_unsupported_regimes_reject(java,kwargs):
    java([dict(at=0.,energy=1.,max_kw=24.)],[24.],reject=True,**kwargs)


def test_cancellation_rejects_instead_of_silent_approximation(java):
    java([dict(at=0.,energy=1.,max_kw=24.,service_until=.1)],[24.],reject=True)
