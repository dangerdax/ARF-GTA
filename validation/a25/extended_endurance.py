"""Local Linux separate-process pilot endurance. No external network traffic."""
import argparse
from array import array
import concurrent.futures
import json
import math
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import threading
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from fusion_release.chunks import build
from fusion_release.pilot import probe
from fusion_release.security_state import SecurityState,read_export
from fusion_release.witness import check_lineage
from test_witness_origin import WitnessFixture

HISTOGRAM_LIMIT_MS=60000
WORKERS=8
MAX_RSS_GROWTH_KIB=32768

def os_metrics(pid):
    proc=Path('/proc')/str(pid)
    rows={}
    for line in (proc/'status').read_text().splitlines():
        if line.startswith(('VmRSS:','VmHWM:','Threads:')):
            name,value,*_=line.split();rows[name.rstrip(':')]=int(value)
    rows['fd_count']=len(list((proc/'fd').iterdir()))
    return rows

def percentile(histogram,count,quantile):
    target=math.ceil(count*quantile);cumulative=0
    for i,n in enumerate(histogram):
        cumulative+=n
        if cumulative>=target:return i
    raise AssertionError('empty histogram')

def main(output,duration):
    if not 180<=duration<=1800:raise ValueError('one witnessed epoch requires 180–1800 seconds')
    build()
    with tempfile.TemporaryDirectory() as d:
        f=WitnessFixture(d,capacity=2048);expected=f.src.read_bytes()
        s=SecurityState(f.state,2048)
        with s.db:
            for _ in range(2047):s._append('PEER_DENIED',1)
        s.close();f.approve()
        args=[sys.executable,'-m','fusion_release.cli','serve','--root',str(f.store),
            '--cert',f.cert,'--tls-key',f.key,'--acl',str(f.acl),'--client-ca',f.client_ca,
            '--security-state',str(f.state),'--witness-approval',str(f.approval),
            '--witness-public-key',str(f.witness_pub),'--witness-origin-id','witness-lab',
            '--pilot','--monitor-spki-sha256',f.pins['new'],'--resource-guard',
            '--max-connections','32','--pending-connections','16','--handshake-seconds','3',
            '--header-seconds','3','--response-seconds','20','--max-requests-per-connection','4','--port','0']
        p=subprocess.Popen(args,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            assert select.select([p.stdout],[],[],15)[0], 'origin did not start'
            ready=p.stdout.readline().strip();assert ready.startswith('HTTPS alpha listening on '),ready
            f.origin='https://localhost:'+ready.rsplit(':',1)[1]
            def sample():
                c,k=f.clients['new'];obj,code=probe(f.origin,f.ca,c,k,f.pin,min_witness_events=32)
                assert code==0 and obj['ready']
                return dict(os=os_metrics(p.pid),status=obj)
            assert f.request()==(200,expected)
            assert f.request('new')==(401,b'')
            time.sleep(.2)
            baseline=sample();time.sleep(.2);baseline['os']=os_metrics(p.pid)
            started=time.monotonic();deadline=started+duration
            stop=threading.Event();monitor=[];monitor_errors=[]
            def supervise():
                while not stop.wait(15):
                    try:monitor.append(dict(elapsed_seconds=time.monotonic()-started,**sample()))
                    except Exception as exc:monitor_errors.append(type(exc).__name__)
            observer=threading.Thread(target=supervise,daemon=True);observer.start()
            def worker(n):
                hist=array('Q',[0])*(HISTOGRAM_LIMIT_MS+1)
                count=valid_exact=denied=incorrect=overflow=0;i=0
                while time.monotonic()<deadline:
                    valid=(n+i)%2==0;t=time.monotonic()
                    try:
                        actual=f.request(token=f.token if valid else '0'*64)
                        success=actual==((200,expected) if valid else (401,b''))
                        status=actual[0]
                    except Exception as exc:success=False;status=type(exc).__name__
                    ms=math.ceil((time.monotonic()-t)*1000)
                    if ms>HISTOGRAM_LIMIT_MS:overflow+=1
                    hist[min(ms,HISTOGRAM_LIMIT_MS)]+=1
                    count+=1;valid_exact+=int(valid and success);denied+=int(not valid and success)
                    incorrect+=int(not success);i+=1
                return hist,count,valid_exact,denied,incorrect,overflow
            hist=array('Q',[0])*(HISTOGRAM_LIMIT_MS+1);n=exact=denied=incorrect=overflow=0
            with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
                for worker_hist,count,ok,no,bad,over in pool.map(worker,range(WORKERS)):
                    for i,value in enumerate(worker_hist):hist[i]+=value
                    n+=count;exact+=ok;denied+=no;incorrect+=bad;overflow+=over
            elapsed=time.monotonic()-started;stop.set();observer.join(10)
            time.sleep(.5)
            last=sample();time.sleep(.5);last['os']=os_metrics(p.pid)
            assert f.request()==(200,expected) and f.request('new')==(401,b'')
            remaining=check_lineage(read_export(f.state),f.body())
            a=last['status']['audit'];resources=last['status']['resources']
            result=dict(scope='separate origin process; client process on same host; Linux loopback, no WAN',
                seconds=elapsed,requested_seconds=duration,workers=WORKERS,artifact_bytes=len(expected),retained_events=2048,
                requests=n,valid_exact=exact,denied=denied,incorrect=incorrect,
                requests_per_second=n/elapsed,median_ms_upper_bucket=percentile(hist,n,.5),
                p95_ms_upper_bucket=percentile(hist,n,.95),p99_ms_upper_bucket=percentile(hist,n,.99),
                latency_histogram_overflow=overflow,
                monitor_errors=monitor_errors,monitor_samples=monitor,baseline=baseline,after_drain=last,
                final_witness_budget=remaining,
                gates=dict(fd_growth_at_most_2=last['os']['fd_count']<=baseline['os']['fd_count']+2,
                    thread_growth_at_most_1=last['os']['Threads']<=baseline['os']['Threads']+1,
                    rss_growth_at_most_32_mib=last['os']['VmRSS']-baseline['os']['VmRSS']<=MAX_RSS_GROWTH_KIB,
                    active_at_most_1=resources['active']<=1,
                    no_storage_failures=a['storage_failures']==0,
                    no_incorrect_outcomes=incorrect==0 and exact+denied==n,
                    no_probe_errors=not monitor_errors and len(monitor)>=max(1,duration//15-2),
                    latency_histogram_not_clipped=overflow==0,
                    witness_budget_at_least_32=remaining>=32))
            Path(output).write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
            print(json.dumps({k:v for k,v in result.items() if k!='monitor_samples'},indent=2),flush=True)
            assert all(result['gates'].values())
        finally:
            p.terminate()
            try:p.communicate(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.communicate()
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output');parser.add_argument('--seconds',type=int,default=300)
    args=parser.parse_args();main(args.output,args.seconds)
