"""Release/4: bounded independent reference windows, signed mixed frame pack."""
import hashlib
import os
import zstandard as zstd
from .chunks import MAX, MAX_ARTIFACT, sha
from .codec import decode_frame, encode_frame
from .reference import dictionary, decode_reference, _verify_dictionary, _decode_verified_reference, LEVEL
from .metadata import IntegrityError, hex32

WINDOW=MAX
GROUP_BYTES=2*WINDOW
GROUP_ROWS=16

def rows_for(size):return (size+WINDOW-1)//WINDOW

def validate_segments(info,size,version,pin,enc):
    """Strict canonical schema: implicit contiguous target and packed offsets."""
    if (type(info) is not dict or set(info)!={'base_release','base_version','base_size','base_sha256','size','sha256','rows'}
        or not hex32(info['base_release']) or not hex32(info['base_sha256']) or info['base_sha256']==pin
        or type(info['base_version']) is not int or not 1<=info['base_version']<version
        or type(info['base_size']) is not int or not 0<info['base_size']<=MAX_ARTIFACT
        or type(info['size']) is not int or not 0<info['size']<min(size,enc.get('whole',{}).get('size',size))
        or not hex32(info['sha256']) or type(info['rows']) is not list or len(info['rows'])!=rows_for(size)):
        raise IntegrityError('invalid segmented representation')
    total=0;patches=0
    for i,row in enumerate(info['rows']):
        if type(row) is not list or len(row)!=5:raise IntegrityError('invalid segment row')
        kind,digest,base_hash,length,body_hash=row
        n=min(WINDOW,size-i*WINDOW)
        bn=max(0,min(WINDOW,info['base_size']-i*WINDOW))
        if not hex32(digest) or type(length) is not int:raise IntegrityError('invalid segment fields')
        if kind=='copy':
            if bn!=n or base_hash!=digest or length!=0 or body_hash is not None:raise IntegrityError('invalid copy segment')
        elif kind=='patch':
            if not bn or not hex32(base_hash) or not 0<length<n or not hex32(body_hash):raise IntegrityError('invalid patch segment')
            patches+=1
        elif kind=='independent':
            if base_hash is not None or not 0<length<=n or not hex32(body_hash):raise IntegrityError('invalid independent segment')
        else:raise IntegrityError('invalid segment kind')
        total+=length
        if total>info['size']:raise IntegrityError('segment pack overflow')
    if total!=info['size'] or not patches:raise IntegrityError('incomplete or nonreference pack')

def _unlikely_tiny_patch(base,target,encoded_size):
    # Only skip extremely compressible independent frames, when no long
    # sampled target substring exists anywhere in the same-offset dictionary.
    # Heuristic, not proof of impossibility; exhaustive publication is available.
    if len(target)<64 or encoded_size>max(64,len(target)//1024):return False
    last=len(target)-64
    return not any(target[pos:pos+64] in base for pos in (last*i//7 for i in range(8)))

def make_segments(directory,base_dir,base_manifest,base_id,size,pin,enc,min_savings_pct,*,prefilter=False,stats=None):
    """Base is an immutable, verified previous release, not an arbitrary file."""
    if base_manifest['sha256']==pin:return None,'identical-base'
    if type(min_savings_pct) is not int or not 1<=min_savings_pct<=90:raise ValueError('invalid savings threshold')
    pack=directory/'pack-segments';rows=[];body=hashlib.sha256();base_digest=hashlib.sha256()
    target_digest=hashlib.sha256();total=0;patches=0;base_size=0;target_size=0
    independent_limit=enc.get('whole',{}).get('size',size)
    budget=independent_limit*(100-min_savings_pct)//100
    skipped=attempted=budget_aborted=0
    compressor=zstd.ZstdCompressor(level=3,write_content_size=True)
    params=zstd.ZstdCompressionParameters.from_level(LEVEL,window_log=23,enable_ldm=False,hash_log=22)
    with open(base_dir/'artifact','rb') as prior,open(directory/'artifact','rb') as target,open(pack,'xb') as dest:
        while data:=target.read(WINDOW):
            b=prior.read(WINDOW);base_digest.update(b);base_size+=len(b)
            target_digest.update(data);target_size+=len(data)
            if base_size>base_manifest['size'] or target_size>size:raise IntegrityError('stored artifact size changed')
            if budget_aborted:
                skipped+=bool(b);continue
            h=sha(data);bh=sha(b) if b else None
            if b==data:
                rows.append(['copy',h,bh,0,None]);continue
            independent=encode_frame(data,compressor);encoded=independent;kind='independent';bh_out=None
            if b and prefilter and _unlikely_tiny_patch(b,data,len(independent)):
                skipped+=1
            elif b:
                attempted+=1
                patch=zstd.ZstdCompressor(compression_params=params,dict_data=dictionary(b)).compress(data)
                if len(patch)<len(data) and len(patch)*100<=len(independent)*(100-min_savings_pct):
                    encoded=patch;kind='patch';bh_out=bh;patches+=1
                    proof={'base_size':len(b),'base_sha256':bh,'size':len(patch),'sha256':sha(patch)}
                    if decode_reference(b,patch,proof,len(data),h)!=data:raise IntegrityError('segment roundtrip mismatch')
            if kind=='independent' and decode_frame(encoded,len(data))!=data:raise IntegrityError('independent roundtrip mismatch')
            rows.append([kind,h,bh_out,len(encoded),sha(encoded)]);dest.write(encoded);body.update(encoded);total+=len(encoded)
            if prefilter and total>budget:budget_aborted=1
        while b:=prior.read(WINDOW):
            base_digest.update(b);base_size+=len(b)
            if base_size>base_manifest['size']:raise IntegrityError('base size changed')
        dest.flush();os.fsync(dest.fileno())
    if base_size!=base_manifest['size'] or base_digest.hexdigest()!=base_manifest['sha256']:raise IntegrityError('stored base artifact mismatch')
    if target_size!=size or target_digest.hexdigest()!=pin:raise IntegrityError('stored target artifact mismatch')
    if stats is not None:stats.update({'prefilter':prefilter,'patch_attempts':attempted,'skipped_patch_windows':skipped,'budget_aborted':bool(budget_aborted)})
    independent=independent_limit
    if budget_aborted or not patches or not total or total*100>independent*(100-min_savings_pct):
        pack.unlink();return None,'insufficient-segment-savings'
    return {'base_release':base_id,'base_version':base_manifest['version'],'base_size':base_size,
            'base_sha256':base_manifest['sha256'],'size':total,'sha256':body.hexdigest(),'rows':rows},'retained'

def groups(info,size,staged):
    """At most 16 rows and 8 MiB compressed bytes; skip verified durable windows."""
    rows=info['rows'];at=0;group=[];amount=0;start=0
    for i,row in enumerate(rows):
        length=row[3]
        if i in staged or (group and (len(group)>=GROUP_ROWS or amount+length>GROUP_BYTES)):
            if group:yield start,amount,group
            group=[];amount=0
        if i not in staged:
            if not group:start=at
            group.append((i,row));amount+=length
        at+=length
    if group:yield start,amount,group

def staged_windows(info,size,partial,resuming):
    result=set()
    if resuming:
        for i,row in enumerate(info['rows']):
            n=min(WINDOW,size-i*WINDOW);partial.seek(i*WINDOW);b=partial.read(n)
            if len(b)==n and sha(b)==row[1]:result.add(i)
    return result

def base_matches(previous,info):
    if previous is None or os.fstat(previous.fileno()).st_size!=info['base_size']:return False
    h=hashlib.sha256();previous.seek(0);remaining=info['base_size']
    while remaining:
        b=previous.read(min(WINDOW,remaining))
        if not b:return False
        h.update(b);remaining-=len(b)
    return h.hexdigest()==info['base_sha256'] and not previous.read(1)

def reconstruct(net,path,info,size,prior,partial,staged,on_batch=None,stop_after=None):
    reused=sum(min(WINDOW,size-i*WINDOW) for i in staged);received=0;batches=0
    for start,amount,group in groups(info,size,staged):
        payload=net.range(path,start,amount,info['size'],info['sha256'],'pack-segments') if amount else b''
        cursor=0
        for i,(kind,h,bh,length,encoded_hash) in group:
            off=i*WINDOW;n=min(WINDOW,size-off);encoded=payload[cursor:cursor+length];cursor+=length
            if kind!='independent':
                bn=min(WINDOW,info['base_size']-off);prior.seek(off);b=prior.read(bn)
                if len(b)!=bn:raise IntegrityError('segment base changed')
            if kind=='copy':
                if sha(b)!=h:raise IntegrityError('copy segment digest mismatch')
                data=b;reused+=n
            elif kind=='patch':
                data=decode_reference(b,encoded,{'base_size':bn,'base_sha256':bh,'size':length,'sha256':encoded_hash},n,h);received+=n
            else:
                if sha(encoded)!=encoded_hash:raise IntegrityError('segment encoded digest mismatch')
                data=decode_frame(encoded,n);received+=n
                if len(data)!=n or sha(data)!=h:raise IntegrityError('segment target digest mismatch')
            # Copy checked against signed target digest; patch decoder checks base,
            # encoded bytes and target independently. Avoid redundant rehashing.
            partial.seek(off);partial.write(data)
        partial.flush();os.fsync(partial.fileno());batches+=1
        if on_batch is not None:on_batch(batches)
        if stop_after is not None and batches>=stop_after:raise InterruptedError('test interruption after durable segment group')
    return reused,received,batches

def reconstruct_windows(net,path,info,size,pin,prior,partial,staged,on_batch=None,stop_after=None,*,verified_once=True):
    """Release/5 window-local eligibility, no whole-base identity preflight.

    Signed publisher provenance is unchanged. A local window may come from an
    incomplete/different file: only its exact signed digest gives eligibility.
    Local mismatch is handled BEFORE requesting its corresponding patch.
    Network denial, range failure, corruption and decode errors propagate.
    """
    reused=sum(min(WINDOW,size-i*WINDOW) for i in staged)
    received=batches=misses=miss_bytes=base_read=verified_patch_bytes=0
    for pack_start,_,group in groups(info,size,staged):
        # A pending contiguous encoded or raw range and immutable eligible
        # dictionary bytes. Bound actual encoded body AND retained dictionaries.
        pending=[];start=amount=held=0;endpoint=None
        def flush():
            nonlocal pending,start,amount,held,endpoint,received
            if not pending:return
            is_pack=endpoint=='pack-segments'
            body=net.range(path,start,amount,info['size'] if is_pack else size,
                           info['sha256'] if is_pack else pin,endpoint)
            cursor=0
            for off,n,h,kind,b,bh,bn,length,encoded_hash,proof in pending:
                data=body[cursor:cursor+length];cursor+=length
                if kind=='patch':
                    binding={'base_size':bn,'base_sha256':bh,'size':length,'sha256':encoded_hash}
                    data=(_decode_verified_reference(proof,data,binding,n,h) if verified_once else decode_reference(b,data,binding,n,h))
                elif kind=='independent':
                    if sha(data)!=encoded_hash:raise IntegrityError('segment encoded digest mismatch')
                    data=decode_frame(data,n)
                    if len(data)!=n or sha(data)!=h:raise IntegrityError('segment target digest mismatch')
                else:
                    if len(data)!=n or sha(data)!=h:raise IntegrityError('raw fallback target digest mismatch')
                partial.seek(off);partial.write(data);received+=n
            pending=[];amount=held=0;endpoint=None
        at=pack_start
        for i,(kind,h,bh,length,encoded_hash) in group:
            off=i*WINDOW;n=min(WINDOW,size-off)
            pack_off=at;at+=length;b=None;proof=None;bn=0
            if kind!='independent':
                bn=min(WINDOW,info['base_size']-off)
                if prior is not None:
                    prior.seek(off);b=prior.read(bn);base_read+=len(b)
                    if kind=='patch' and verified_once:
                        proof=_verify_dictionary(b,bn,bh)
                        if proof is None:b=None
                        else:verified_patch_bytes+=bn
                    elif len(b)!=bn or sha(b)!=bh:b=None
                if b is None:
                    # Only unavailable local bytes cause an independent fetch.
                    # Never issue a patch request for this window.
                    kind='raw';misses+=1;miss_bytes+=n
            if kind=='copy':
                # The signed copy base digest equals the signed target digest.
                partial.seek(off);partial.write(b);reused+=n
                continue
            ep='artifact' if kind=='raw' else 'pack-segments'
            off_wire=off if kind=='raw' else pack_off
            count=n if kind=='raw' else length
            keep=len(b) if kind=='patch' else 0
            if pending and (endpoint!=ep or off_wire!=start+amount or
                amount+count>GROUP_BYTES or held+keep>GROUP_BYTES):flush()
            if not pending:endpoint=ep;start=off_wire
            pending.append((off,n,h,kind,b,bh,bn,count,encoded_hash,proof));amount+=count;held+=keep
        flush()
        partial.flush();os.fsync(partial.fileno());batches+=1
        if on_batch is not None:on_batch(batches)
        if stop_after is not None and batches>=stop_after:raise InterruptedError('test interruption after durable window group')
    return reused,received,batches,{'fallback_windows':misses,'fallback_bytes':miss_bytes,'base_window_read_bytes':base_read,'verified_once':verified_once,'duplicate_patch_hash_bytes_avoided':verified_patch_bytes}

def estimate_windows(info,size,staged,local_size):
    """Optimistic signed-size estimate, but account for known-short local input
    and actual request/dictionary caps. Local presence is not authority."""
    wire=requests=raw=compressed=0
    for pack_start,_,group in groups(info,size,staged):
        at=pack_start;amount=held=0;endpoint=None;start=0
        for i,(kind,h,bh,length,encoded_hash) in group:
            off=i*WINDOW;n=min(WINDOW,size-off);pack_off=at;at+=length
            bn=max(0,min(WINDOW,info['base_size']-off))
            if kind!='independent' and local_size<off+bn:kind='raw'
            if kind=='copy':continue
            ep='artifact' if kind=='raw' else 'pack-segments'
            off_wire=off if kind=='raw' else pack_off
            count=n if kind=='raw' else length;keep=bn if kind=='patch' else 0
            if not amount or endpoint!=ep or off_wire!=start+amount or amount+count>GROUP_BYTES or held+keep>GROUP_BYTES:
                requests+=1;start=off_wire;amount=held=0;endpoint=ep
            amount+=count;held+=keep;wire+=count;raw+=n
            if count<n:compressed+=n
    return wire,requests,raw,compressed
