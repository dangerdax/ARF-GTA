"""Immutable, atomically published disk releases (operator-owned private root)."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import time
from .chunks import BLOCK,ZERO_BLOCK,MAX_ARTIFACT,MAX_METADATA,inventory
from .metadata import canonical,digest,hex32,PROJECT,key_id,sign,verify

def fsync_dir(path):
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_DIRECTORY',0))
    try:os.fsync(fd)
    finally:os.close(fd)

def publish(root,source,project,version,private,valid_days=30,*,compress=False,min_savings_pct=8,reference_base=None,segment_base_release=None,window_base_release=None,window_prefilter=True):
    if not PROJECT.fullmatch(project) or type(version) is not int or not 1<=version<=2**63-1 or not 1<=valid_days<=90:
        raise ValueError('invalid release identity or validity')
    if sum(v is not None for v in (reference_base,segment_base_release,window_base_release))>1:raise ValueError('choose one reference format')
    window_mode=window_base_release is not None
    if window_mode:segment_base_release=window_base_release
    root=Path(root);root.mkdir(mode=0o700,parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix='.publish-',dir=root))
    try:
        h=hashlib.sha256();count=0
        with open(source,'rb') as src,open(temp/'artifact','wb') as dst:
            while data:=src.read(BLOCK):
                count+=len(data)
                if count>MAX_ARTIFACT:raise ValueError('artifact above limit')
                h.update(data)
                # Preserve long zero-filled regions as sparse holes in the
                # newly created staging file; signed bytes remain unchanged.
                if data==ZERO_BLOCK[:len(data)]:dst.seek(len(data),os.SEEK_CUR)
                else:dst.write(data)
            if not count:raise ValueError('empty artifact')
            dst.truncate(count);dst.flush();os.fsync(dst.fileno())
        with open(temp/'artifact','rb') as f:layouts={method:inventory(f,method) for method in ('fixed','cdc')}
        now=int(time.time())
        m={'schema':'arf-release/1','project':project,'version':version,'created':now,'expires':now+valid_days*86400,'size':count,
           'sha256':h.hexdigest(),'key_id':key_id(private.public_key()),'layouts':layouts}
        if reference_base is not None or segment_base_release is not None:compress=True
        reference_status=None
        if compress:
            from .codec import make_packs
            m['schema']='arf-release/2';m['encodings']=make_packs(temp,layouts,count,min_savings_pct)
        if reference_base is not None:
            from .reference import make_reference
            reference,reference_status=make_reference(temp,reference_base,count,m['sha256'],m['encodings'],min_savings_pct)
            if reference is not None:m['schema']='arf-release/3';m['reference']=reference
        segment_status=None;segment_stats={}
        if segment_base_release is not None:
            from .segments import make_segments
            base_envelope=read_manifest(root,segment_base_release)
            base_doc=json.loads(base_envelope)['signed']
            base=verify(base_envelope,private.public_key(),segment_base_release,base_doc['sha256'],project,base_doc['version'])
            if base['version']>=version:raise ValueError('segment base must be an older release')
            info,segment_status=make_segments(temp,release_path(root,segment_base_release),base,segment_base_release,count,m['sha256'],m['encodings'],min_savings_pct,prefilter=window_mode and window_prefilter,stats=segment_stats)
            if info is not None:m['schema']='arf-release/5' if window_mode else 'arf-release/4';m['segments']=info
        release_id=digest(canonical(m));envelope=sign(m,private)
        if len(envelope)>MAX_METADATA:raise ValueError('metadata exceeds bound')
        verify(envelope,private.public_key(),release_id,m['sha256'],project,version)
        with open(temp/'manifest.json','wb') as f:f.write(envelope);f.flush();os.fsync(f.fileno())
        fsync_dir(temp)
        dest=root/release_id
        if dest.exists():raise FileExistsError('immutable release already exists')
        os.rename(temp,dest);fsync_dir(root)
        return {'release_id':release_id,'sha256':m['sha256'],'size':count,'project':project,'version':version,**({'encoded_sizes':{k:v['size'] for k,v in m['encodings'].items()},'min_pack_savings_pct':min_savings_pct} if compress else {}),**({'reference_status':reference_status,'reference_size':m.get('reference',{}).get('size',0),'schema':m['schema']} if reference_base is not None else {}),**({'segment_status':segment_status,'segment_size':m.get('segments',{}).get('size',0),'schema':m['schema'],'segment_publication':segment_stats} if segment_base_release is not None else {})}
    finally:
        if temp.exists():shutil.rmtree(temp)

def release_path(root,release_id):
    if not hex32(release_id):raise ValueError('invalid release id')
    p=Path(root)/release_id
    if not p.is_dir() or p.is_symlink():raise FileNotFoundError('unknown release')
    return p

def read_manifest(root,release_id):
    path=release_path(root,release_id)/'manifest.json'
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=MAX_METADATA:raise ValueError('metadata file bound/type')
        data=f.read(MAX_METADATA+1)
    if not data or len(data)>MAX_METADATA:raise ValueError('metadata bound')
    return data
