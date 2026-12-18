"""Secure immutable-release HTTPS client; bounded range and full streams."""
import fcntl
import hashlib
import http.client
import os
from pathlib import Path
import random
import sqlite3
import ssl
import stat
import time
from urllib.parse import urlsplit
from .cache import State
from .chunks import BLOCK,ZERO_BLOCK,MAX,MAX_ARTIFACT,MAX_METADATA,iterate,sha,file_sha
from .metadata import IntegrityError,verify,hex32,key_id
from .store import fsync_dir
from .trust import verify_policy
from .policy import choose,explain,validate_hints,STRATEGIES,guarded_selection,guard_segments,guard_windows,select,CPU_REBUILD,CPU_DECODE
from .profile import Measurements,Profiles,scope,inputs,describe,guarded_inputs,link_discontinuity

class RangeUnsupported(Exception):pass
class TransportError(OSError):pass

class HTTPS:
    def __init__(self,origin,token,ca=None,timeout=15,retries=2,measurements=None,tls_spki_pin=None,client_cert=None,client_key=None):
        u=urlsplit(origin)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.path not in ('','/') or u.query or u.fragment:
            raise ValueError('HTTPS origin required, without path or credentials')
        if not token or len(token)>512 or not token.isascii() or not token.isprintable():raise ValueError('invalid token')
        if tls_spki_pin is not None and not hex32(tls_spki_pin):raise ValueError('invalid TLS peer key pin')
        self.tls_spki_pin=tls_spki_pin
        self.host=u.hostname;self.port=u.port or 443
        self.token=token;self.timeout=timeout;self.retries=retries
        self.context=ssl.create_default_context(cafile=ca)
        self.context.minimum_version=ssl.TLSVersion.TLSv1_2
        if (client_cert is None)!=(client_key is None):raise ValueError('mutual TLS requires client certificate and private key')
        if client_cert is not None:
            if tls_spki_pin is None:raise ValueError('mutual TLS requires independently provisioned server key pin')
            st=Path(client_key).lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_mode&0o077:raise ValueError('client TLS key must be owner-only regular file')
            self.context.load_cert_chain(client_cert,client_key)
        self.conn=None;self.bytes=0;self.requests=0
        self.measurements=measurements;self._sample=None;self._response=None;self.retry_failures=0;self.manifest_header_ns=0
    def close(self):
        self._sample=None;self._response=None
        if self.conn:self.conn.close();self.conn=None
    def request(self,path,headers=None):
        if self.conn is None:self.conn=http.client.HTTPSConnection(self.host,self.port,context=self.context,timeout=self.timeout)
        manifest=path.endswith('/manifest')
        started=time.perf_counter_ns() if self.measurements is not None or manifest else 0
        # Explicit connection and peer-key check before *any* HTTP request.
        # A server may close a keepalive socket; recheck each new TLS socket.
        if self.tls_spki_pin is not None and self.conn.sock is None:
            from .tls_identity import verify_peer
            try:
                self.conn.connect()
                verify_peer(self.conn.sock,self.tls_spki_pin)
            except BaseException:
                self.close();raise
        h={'Authorization':'Bearer '+self.token,'Accept-Encoding':'identity',**(headers or {})}
        self.requests+=1
        self._sample=None;self._response=None
        self.conn.request('GET',path,headers=h)
        response=self.conn.getresponse()
        if manifest and response.status==200:self.manifest_header_ns=time.perf_counter_ns()-started
        if self.measurements is not None and response.status in (200,206):
            if manifest:self.measurements.manifest_header_ns=self.manifest_header_ns
            else:self._response=response;self._sample=[started,time.perf_counter_ns(),None,0]
        return response
    def call(self,fn):
        for attempt in range(self.retries+1):
            try:return fn()
            except (IntegrityError,RangeUnsupported,ssl.SSLError):
                self.close();raise
            except (OSError,http.client.HTTPException) as exc:
                self.retry_failures+=1
                self.close()
                if attempt==self.retries:raise TransportError('HTTPS transfer interrupted') from exc
                time.sleep(min(.5,.05*2**attempt)+random.random()*.02)
    def length(self,response,limit):
        if response.getheader('Transfer-Encoding') is not None or response.getheader('Content-Encoding','identity')!='identity':
            raise IntegrityError('unexpected transfer coding')
        value=response.getheader('Content-Length','')
        if not value.isascii() or not value.isdecimal() or len(value)>20:raise IntegrityError('invalid content length')
        n=int(value)
        if not 0<=n<=limit:raise IntegrityError('response exceeds signed bound')
        if response is self._response and self._sample is not None:self._sample[2]=n
        return n
    def read(self,response,n):
        try:data=response.read(n)
        except http.client.IncompleteRead as exc:
            self.bytes+=len(exc.partial);raise
        self.bytes+=len(data)
        if len(data)!=n:raise TransportError('truncated HTTP body')
        if response is self._response and self._sample is not None:
            sample=self._sample;sample[3]+=len(data)
            if sample[3]==sample[2]:
                self.measurements.observe(sample[3],time.perf_counter_ns()-sample[1],sample[1]-sample[0])
                self._sample=None;self._response=None
        return data
    def manifest(self,path):
        def get():
            r=self.request(path+'/manifest')
            if r.status!=200:raise IntegrityError(f'manifest HTTP {r.status}')
            return self.read(r,self.length(r,MAX_METADATA))
        return self.call(get)
    def range(self,path,offset,n,size,pin,endpoint="artifact"):
        def get():
            end=offset+n-1
            r=self.request(path+'/'+endpoint,{'Range':f'bytes={offset}-{end}','If-Match':'"'+pin+'"'})
            if r.status==200:
                self.close();raise RangeUnsupported()
            if r.status!=206:raise IntegrityError(f'range HTTP {r.status}')
            if r.getheader('ETag')!='"'+pin+'"' or r.getheader('Content-Range')!=f'bytes {offset}-{end}/{size}' or self.length(r,n)!=n:
                raise IntegrityError('range metadata mismatch')
            return self.read(r,n)
        return self.call(get)
    def whole(self,path,f,size,pin):
        # Only explicit direct mode or explicit range-unsupported response.
        # Never fallback on a signature, auth, TLS or chunk integrity failure.
        def get():
            r=self.request(path+'/artifact',{'If-Match':'"'+pin+'"'})
            if r.status!=200 or r.getheader('ETag')!='"'+pin+'"' or self.length(r,size)!=size:
                raise IntegrityError('direct response mismatch')
            f.seek(0);f.truncate(0)
            remain=size
            while remain:
                b=self.read(r,min(BLOCK,remain))
                if b==ZERO_BLOCK[:len(b)]:f.seek(len(b),os.SEEK_CUR)
                else:f.write(b)
                remain-=len(b)
            f.truncate(size);f.flush();os.fsync(f.fileno())
        return self.call(get)

    def reference(self,path,info):
        def get():
            pin=info['sha256'];n=info['size']
            r=self.request(path+'/pack-reference',{'If-Match':'"'+pin+'"'})
            if r.status!=200 or r.getheader('ETag')!='"'+pin+'"' or self.length(r,n)!=n:
                raise IntegrityError('reference response mismatch')
            return self.read(r,n)
        return self.call(get)
    def whole_zstd(self,path,f,size,encoded):
        from .codec import decode_whole
        def get():
            pin=encoded['sha256'];n=encoded['size']
            r=self.request(path+'/pack-whole',{'If-Match':'"'+pin+'"'})
            if r.status!=200 or r.getheader('ETag')!='"'+pin+'"' or self.length(r,n)!=n:
                raise IntegrityError('encoded whole response mismatch')
            decode_whole(lambda count:self.read(r,count),encoded,size,f)
        return self.call(get)

def _read_at(f,off,n):
    f.seek(off);return f.read(n)
def _matches(f,off,n,h):
    if f is None:return None
    data=_read_at(f,off,n)
    return data if len(data)==n and sha(data)==h else None

def _safe_open_partial(path,size):
    fd=os.open(path,os.O_RDWR|os.O_CREAT|getattr(os,'O_NOFOLLOW',0),0o600)
    f=os.fdopen(fd,'r+b')
    try:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size>size:
            raise IntegrityError('invalid partial file')
        return f
    except BaseException:f.close();raise

def _plan(m,partial,resuming,previous,state):
    candidates=[]
    # Fixed-first conservative early exit: when >=99% of bytes can be reused,
    # spending another complete local scan on CDC is rarely worthwhile.
    for method in ('fixed','cdc'):
        rows=m['layouts'][method]
        needed={r[2] for r in rows};local={}
        if previous is not None:
            for off,data in iterate(previous,method):
                h=sha(data)
                if h in needed:local[h]=off
        staged={}
        if resuming:
            for off,n,h in rows:
                if _matches(partial,off,n,h) is not None:staged[h]=off
        missing={h:n for off,n,h in rows if h not in local and h not in staged and not (state.quota and n<=state.quota and state.has(h,n))}
        candidates.append((sum(missing.values()),len(rows),method,local,staged))
        if method=='fixed' and not resuming and sum(missing.values())*100<=m['size']:
            break
    return min(candidates,key=lambda a:(a[0],a[1],a[2]))

def download(origin,token,ca,public,release_id,pin,project,version,output,state_dir,*,quota=128*1024**2,previous_path=None,whole=False,stop_after_batches=None,on_durable_batch=None,trust_policy=None,root_public=None,policy_generation=None,strategy="auto",link_mbps=100.0,rtt_ms=20.0,learn=False,guard_profile=True,allow_reference=True,window_optimization=True,trace_components=False,receipt_challenge=None,receipt_key=None,receipt_verifier_public=None,tls_spki_pin=None,client_cert=None,client_key=None):
    if type(trace_components) is not bool:raise ValueError('invalid trace option')
    if not (all(x is None for x in (receipt_challenge,receipt_key,receipt_verifier_public)) or all(x is not None for x in (receipt_challenge,receipt_key,receipt_verifier_public))):raise ValueError('receipt challenge, receiver key and verifier pin must be supplied together')
    if tls_spki_pin is not None and not hex32(tls_spki_pin):raise ValueError('invalid TLS peer key pin')
    if (client_cert is None)!=(client_key is None):raise ValueError('mutual TLS requires client certificate and private key')
    if receipt_challenge is not None:trace_components=True
    trace_start=time.perf_counter_ns() if trace_components else 0
    trace_last=trace_start;trace_stages={}
    def mark(stage):
        nonlocal trace_last
        if trace_components:
            now=time.perf_counter_ns();trace_stages[stage]=now-trace_last;trace_last=now
    if strategy not in STRATEGIES or (whole and strategy not in ('auto','whole')) or (strategy in ('reference-zstd','segmented-reference','window-reference') and not allow_reference):
        raise ValueError('conflicting or invalid strategy')
    validate_hints(link_mbps,rtt_ms)
    if not hex32(release_id) or not hex32(pin) or not isinstance(project,str) or type(version) is not int:
        raise IntegrityError('explicit trusted release, artifact, project and version pins required')
    # The root-authorized mode requires the complete independent policy tuple.
    fields=(trust_policy,root_public,policy_generation)
    if any(x is not None for x in fields) and not all(x is not None for x in fields):
        raise IntegrityError('root, policy and exact policy generation required together')
    trust=verify_policy(trust_policy,root_public,project,policy_generation) if trust_policy is not None else None
    challenge=None;requested='whole' if whole else strategy
    if receipt_challenge is not None:
        from .receipts import prepare,complete
        challenge=prepare(receipt_challenge,receipt_key,receipt_verifier_public,origin,trust,public,release_id,pin,project,version,requested)
        if tls_spki_pin is not None and tls_spki_pin!=challenge['tls_spki_sha256']:raise IntegrityError('conflicting TLS peer key pins')
        tls_spki_pin=challenge['tls_spki_sha256']
    def attach_receipt(result):
        if challenge is not None:
            try:
                result['receipt']=complete(challenge,receipt_key,result,requested,net.retry_failures)
                result['receipt_status']='signed'
            except (ValueError,TypeError,RuntimeError):
                # Installation already committed. Do not pretend it failed or
                # emit a receipt when signing/expiry/schema checks fail.
                result['receipt_status']='unavailable-after-verification'
        return result
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    # Separate lock inode so the final rename cannot invalidate the lock.
    ident=sha(str(output.absolute()).encode())[:24]
    lockpath=output.parent/('.arf-lock-'+ident)
    lockfd=os.open(lockpath,os.O_CREAT|os.O_RDWR|getattr(os,'O_NOFOLLOW',0),0o600)
    state=None;net=None;previous=None;part=None
    measured=Measurements() if learn else None;profiles=None;values=[None]*5;profile_key=None;guard=None;reset_network=False;used=values[:4]
    try:
        st=os.fstat(lockfd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:raise IntegrityError('invalid output lock')
        fcntl.flock(lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        state=State(state_dir,quota)
        authority=key_id(public)+':'+project
        state.bind_trust_mode(project,trust)
        if trust is not None:
            # Record independently authenticated policy even when it denies a
            # signer; a subsequent attempt cannot roll back to an older policy.
            state.accept_trust(trust)
            trust.authorize(public)
            authority=trust.authority
        state.check_release(authority,version,pin)
        if challenge is not None:state.claim_receipt_challenge(challenge)
        net=HTTPS(origin,token,ca,measurements=measured,tls_spki_pin=tls_spki_pin,client_cert=client_cert,client_key=client_key)
        path='/v1/releases/'+release_id
        envelope=net.manifest(path);m=verify(envelope,public,release_id,pin,project,version)
        size=m['size']
        if challenge is not None and size!=challenge['artifact_bytes']:raise IntegrityError('receipt size pin mismatch')
        mark('init_manifest')
        if learn:
            try:
                profiles=Profiles(state.db);profile_key=scope(net.host,net.port,authority)
                values=profiles.load(profile_key,extended=True)
            except (sqlite3.Error,ValueError):profiles=None
        actual=inputs(values,link_mbps,rtt_ms);used=values[:4]
        if learn and guard_profile:reset_network=link_discontinuity(values,measured.manifest_header_ns)
        partpath=output.parent/('.arf-part-'+ident+'-'+release_id)
        resuming=partpath.exists()
        same_size=output.is_file() and output.stat().st_size==size
        existing_scan_skipped=bool(same_size and window_optimization and m['schema']=='arf-release/5' and
            previous_path is None and not resuming and state.older_base_hint(authority,output,size,m['segments']['base_sha256'],version))
        if same_size and not existing_scan_skipped and file_sha(output)==pin:
            if challenge is not None:verify(envelope,public,release_id,pin,project,version)
            if trust is not None:trust.authorize(public)
            state.accept_release(authority,version,pin,trust)
            try:state.save_inventory(authority,output,size,m['layouts'])
            except (OSError,sqlite3.Error):pass
            return attach_receipt({'layout':'existing','artifact_bytes':size,'http_body_bytes':net.bytes,'requests':net.requests,'reused_bytes':size,'downloaded_bytes':0})
        part=_safe_open_partial(partpath,size)
        prior=Path(previous_path) if previous_path else output
        if prior.is_file() and 0<prior.stat().st_size<=MAX_ARTIFACT:previous=open(prior,'rb')
        reused=0;received=0;batches=0;method='whole'
        # With caching disabled and no reusable source, range planning only
        # adds CPU/requests. The signed full-file digest still gates visibility.
        cold_direct=quota==0 and previous is None and not resuming
        decision=None;encoded=None;candidate=None
        base=None;reference_check_ns=0;ref=m.get('reference')
        if ref is not None and allow_reference and not whole and strategy in ('auto','reference-zstd'):
            from .reference import verify_local_base
            t=time.perf_counter_ns();base=verify_local_base(previous,ref);reference_check_ns=time.perf_counter_ns()-t
        if strategy=='reference-zstd' and base is None:
            raise ValueError('no exact signed reference base available')
        segment=m.get('segments');segment_candidate=None;segment_staged=set();segment_check_ns=0;segment_exact=None
        window_mode=m['schema']=='arf-release/5' and strategy in ('auto','window-reference')
        if (segment is not None and allow_reference and not whole and strategy in ('auto','segmented-reference','window-reference')
            and ((window_mode and (previous is not None or strategy=='window-reference' or resuming))
                or (strategy!='window-reference' and previous is not None and os.fstat(previous.fileno()).st_size==segment['base_size']))):
            from .segments import staged_windows,groups,WINDOW,estimate_windows
            from .policy import Candidate
            segment_staged=staged_windows(segment,size,part,resuming)
            if window_mode:
                wire,requests,raw,compressed=estimate_windows(segment,size,segment_staged,os.fstat(previous.fileno()).st_size if previous is not None else 0)
            else:
                wire=requests=raw=compressed=0
                for _,amount,group in groups(segment,size,segment_staged):
                    wire+=amount;requests+=bool(amount)
                    for i,row in group:
                        n=min(WINDOW,size-i*WINDOW)
                        if row[0]!='copy':raw+=n
                        if 0<row[3]<n:compressed+=n
            segment_candidate=Candidate('window-reference' if window_mode else 'segmented-reference',wire,requests,raw,0,{}, {},compressed,0 if window_mode else segment['base_size'])
        if m['schema'] in ('arf-release/2','arf-release/3','arf-release/4','arf-release/5') or strategy!='auto':
            prior_inventory=state.prior_inventory(authority,output,os.fstat(previous.fileno()).st_size) if previous is not None and previous_path is None else None
            if learn and guard_profile and strategy=='auto' and not whole:
                indexed=prior_inventory is not None and not resuming
                actual,used,reset_network=guarded_inputs(values,link_mbps,rtt_ms,measured.manifest_header_ns,indexed=indexed)
                guard={'manifest_change':reset_network,'indexed':indexed,
                       'reason':'manifest-change-fallback' if reset_network else 'indexed-multiscenario' if indexed else 'unindexed-static',
                       'prior_manifest_ms':values[4],'current_manifest_ms':measured.manifest_header_ns/1e6}
            candidate,options,elapsed=choose(m,part,resuming,previous,state,'whole' if whole else strategy,actual[0],actual[1],prior_inventory,rebuild_bps=actual[2],decode_bps=actual[3],reference_ready=base is not None,segment_candidate=segment_candidate)
            if guard is not None and guard['indexed'] and not reset_network:
                chosen,detail=guarded_selection(options,size,actual,(link_mbps,rtt_ms,CPU_REBUILD,CPU_DECODE))
                candidate=chosen;guard.update(detail)
            segment_guard=None
            if strategy=='auto' and segment_candidate is not None:
                candidate,segment_guard=(guard_windows if window_mode else guard_segments)(candidate,options,size,actual,net.manifest_header_ns)
            if candidate.name=='segmented-reference':
                from .segments import base_matches
                t=time.perf_counter_ns();segment_exact=base_matches(previous,segment);segment_check_ns=time.perf_counter_ns()-t
                if not segment_exact:
                    if strategy=='segmented-reference':raise ValueError('no exact signed segmented base available')
                    # Only pre-transfer base mismatch may select a conventional route.
                    options=[c for c in options if c.name!='segmented-reference']
                    candidate=select(options,lambda c:c.score)
                    if guard is not None:guard['reason']='segment-base-mismatch'
            decision=explain(candidate,options,elapsed,actual[0],actual[1],prior_inventory)
            # Optional advisory snapshot: no payload, digest, key, token or path.
            # It is returned only with the successfully verified result.
            if trace_components:
                decision['route_features']={
                    'schema':'arf-route-features/1','params':list(actual),
                    'artifact_bytes':size,'authorized':candidate.name,
                    'candidates':[{'name':c.name,'wire':c.wire,'requests':c.requests,
                        'raw_network':c.raw_network,'compressed':c.compressed,'base_scan':c.base_scan}
                        for c in options]}
            if m['schema']=='arf-release/5':decision['existing_target_scan_skipped']=existing_scan_skipped
            if segment is not None:decision['segments']={'size_eligible':segment_candidate is not None,'window_mode':window_mode,'manifest_header_ns':net.manifest_header_ns,'base_exact':segment_exact,'base_check_ns':segment_check_ns,'base_bytes':segment['base_size'],'pack_bytes':segment['size'],'durable_windows':len(segment_staged)}
            if guard is not None:decision['profile_guard']=guard
            if segment_guard is not None:decision['segment_guard']=segment_guard
            if ref is not None:decision['reference']={'eligible':base is not None,'base_check_ns':reference_check_ns,
                'base_bytes':ref['base_size'],'patch_bytes':ref['size'],'enabled':allow_reference}
        mark('planning')
        if candidate is not None and candidate.name=='window-reference':
            from .segments import reconstruct_windows
            try:
                reused,received,batches,detail=reconstruct_windows(net,path,segment,size,pin,previous,part,segment_staged,on_durable_batch,stop_after_batches,verified_once=window_optimization)
            except RangeUnsupported as exc:raise IntegrityError('window range unsupported; no automatic downgrade') from exc
            decision['segments'].update(detail);method='window-reference'
        elif candidate is not None and candidate.name=='segmented-reference':
            from .segments import reconstruct
            try:
                reused,received,batches=reconstruct(net,path,segment,size,previous,part,segment_staged,on_durable_batch,stop_after_batches)
            except RangeUnsupported as exc:raise IntegrityError('segmented range unsupported; no automatic downgrade') from exc
            method='segmented-reference'
        elif candidate is not None and candidate.name=='reference-zstd':
            from .reference import decode_reference
            patch=net.reference(path,ref)
            start=time.process_time_ns() if learn else 0
            data=decode_reference(base,patch,ref,size,pin)
            if learn:measured.decode_bytes+=size;measured.decode_ns+=time.process_time_ns()-start
            part.seek(0);part.truncate(0);part.write(data)
            # Reconstructed raw output (not a count of bytes actually sent).
            # Reference may reuse sub-chunk bytes: do not invent a reuse count.
            method='reference-zstd';received=size
        elif candidate is not None and candidate.name=='whole-zstd':
            start=time.process_time_ns() if learn else 0
            net.whole_zstd(path,part,size,m['encodings']['whole']);received=size;method='whole-zstd'
            if learn:measured.decode_bytes+=size;measured.decode_ns+=time.process_time_ns()-start
        elif (candidate is not None and candidate.name=='whole') or (candidate is None and (whole or cold_direct)):
            net.whole(path,part,size,pin);received=size
            if candidate is None and cold_direct and not whole:method='whole-cold'
        else:
            if candidate is None:
                _,_,method,local,staged=_plan(m,part,resuming,previous,state)
                layout=method
            else:
                method=candidate.name;layout=method.split('-')[0];local=candidate.local;staged=candidate.staged
                if method.endswith('-zstd'):encoded=m['encodings'][layout]
            rows=m['layouts'][layout]
            if encoded:
                lengths=encoded['lengths'];offsets=[];at=0
                for length in lengths:offsets.append(at);at+=length
            # Do not preallocate disk; sparse writes can still be verified after a crash.
            written={}
            def known(h,n):
                for source,off in ((part,written.get(h)),(part,staged.get(h)),(previous,local.get(h))):
                    if off is not None:
                        b=_matches(source,off,n,h)
                        if b is not None:return b
                return state.get(h,n) if n<=state.quota else None
            def save(off,data,h):
                part.seek(off);part.write(data);written[h]=off
                try:
                    if len(data)<=state.quota:state.put(h,data)
                except (OSError,sqlite3.OperationalError):
                    # Cache failure is not authority. The durable partial is.
                    pass
            try:
                i=0
                while i<len(rows):
                    start=time.perf_counter_ns() if learn else 0
                    off,n,h=rows[i];data=known(h,n)
                    if data is not None:
                        part.seek(off);part.write(data);written[h]=off
                        reused+=n;i+=1
                        if learn:measured.rebuild_bytes+=n;measured.rebuild_ns+=time.perf_counter_ns()-start
                        continue
                    # Coalesce adjacent misses into at most 8 MiB range reads.
                    end=i+1;extent=n;digests={h}
                    while end<len(rows):
                        _,n2,h2=rows[end]
                        if extent+n2>8*BLOCK or h2 in digests or h2 in written or h2 in staged or h2 in local or (n2<=state.quota and state.has(h2,n2)):break
                        extent+=n2;digests.add(h2);end+=1
                    if learn:measured.rebuild_ns+=time.perf_counter_ns()-start
                    if encoded:
                        from .codec import decode_frame
                        amount=sum(lengths[i:end])
                        buf=net.range(path,offsets[i],amount,encoded['size'],encoded['sha256'],'pack-'+layout)
                    else:buf=net.range(path,off,extent,size,pin)
                    start=time.perf_counter_ns() if learn else 0
                    cursor=0;decode_wall=0
                    for j,(o,k,d) in enumerate(rows[i:end],i):
                        length=lengths[j] if encoded else k
                        data=buf[cursor:cursor+length];cursor+=length
                        if encoded and length<k:
                            decode_start=time.process_time_ns() if learn else 0
                            decode_wall_start=time.perf_counter_ns() if learn else 0
                            data=decode_frame(data,k)
                            if learn:
                                measured.decode_bytes+=k;measured.decode_ns+=time.process_time_ns()-decode_start
                                decode_wall+=time.perf_counter_ns()-decode_wall_start
                        elif encoded:data=decode_frame(data,k)
                        if len(data)!=k or sha(data)!=d:raise IntegrityError('download chunk digest mismatch')
                        save(o,data,d);received+=k
                    part.flush();os.fsync(part.fileno());i=end;batches+=1
                    if learn:measured.rebuild_bytes+=extent;measured.rebuild_ns+=max(0,time.perf_counter_ns()-start-decode_wall)
                    if on_durable_batch is not None:on_durable_batch(batches)
                    if stop_after_batches is not None and batches>=stop_after_batches:
                        raise InterruptedError('test interruption after durable range')
            except RangeUnsupported:
                # Only the explicit unsupported-range signal may fall back.
                # A corrupted representation or authorization error never does.
                net.whole(path,part,size,pin);method='whole-fallback';received=size;reused=0
        mark('execution')
        part.truncate(size);part.flush();os.fsync(part.fileno())
        if file_sha(partpath)!=pin:raise IntegrityError('final artifact digest mismatch')
        verify(envelope,public,release_id,pin,project,version) # expiry at commit
        # Commit monotonic acceptance before visibility: same release can be
        # retried after a crash; an older version cannot overwrite it.
        if trust is not None:trust.authorize(public)
        mark('verification')
        state.accept_release(authority,version,pin,trust)
        part.close();part=None
        os.replace(partpath,output);fsync_dir(output.parent)
        mark('installation')
        # Advisory only. Failure to persist a speed hint never changes the
        # result of an already verified committed artifact.
        saved=False
        if learn and profiles is not None and method!='whole-fallback' and not net.retry_failures and any(v is not None for v in measured.values()):
            try:
                # Atomic advisory bundle: one durable SQLite commit after
                # authoritative verification/installation is already complete.
                with state.db:
                    state.save_inventory(authority,output,size,m['layouts'],commit=False)
                    profiles.save(profile_key,measured,reset_network=reset_network,commit=False)
                saved=True
            except (OSError,sqlite3.Error,ValueError):pass
        if not saved:
            try:state.save_inventory(authority,output,size,m['layouts'])
            except (OSError,sqlite3.Error):pass
        if learn:
            if decision is None:decision={'selected':method}
            decision['learning_profile']=describe(used,actual,measured)
            decision['learning_profile']['persisted']=saved
        if trace_components and decision is not None:
            mark('advisory')
            decision['route_timing']={'schema':'arf-route-timing/1','stages_ns':trace_stages,
                'total_ns':trace_last-trace_start,'observed':method,
                'learning_eligible':candidate is not None and candidate.name==method and not net.retry_failures}
        return attach_receipt({'layout':method,'artifact_bytes':size,'http_body_bytes':net.bytes,'requests':net.requests,'reused_bytes':reused,'downloaded_bytes':received,**({'decision':decision} if decision is not None else {})})
    finally:
        if previous:previous.close()
        if part:part.close()
        if net:net.close()
        if state:state.close()
        os.close(lockfd)
