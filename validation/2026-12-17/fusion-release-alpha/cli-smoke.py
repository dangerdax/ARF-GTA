import os,sys,subprocess,tempfile,json,secrets,time,random
from pathlib import Path
from fusion_release.test_support import tls_fixture
def cli(*args,**kw):
    return subprocess.run([sys.executable,'-m','fusion_release.cli',*map(str,args)],check=True,text=True,capture_output=True,**kw)
with tempfile.TemporaryDirectory() as td:
    d=Path(td);ca,cert,key=tls_fixture(d/'tls');secret=secrets.token_hex(32)
    env={**os.environ,'ARF_RELEASE_TOKEN':secret}
    cli('build-native')
    cli('keygen','--private',d/'sign.key','--public',d/'sign.pub')
    src=d/'authorized.bin';src.write_bytes(random.Random(43).randbytes(2**22))
    r=json.loads(cli('publish',src,'--root',d/'releases','--project','cli-smoke','--version',1,'--signing-key',d/'sign.key').stdout)
    s=subprocess.Popen([sys.executable,'-m','fusion_release.cli','serve','--root',str(d/'releases'),'--cert',cert,'--tls-key',key,'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
    try:
        ready=s.stdout.readline().strip()
        assert ready.startswith('HTTPS alpha listening on '),ready
        port=ready.rsplit(':',1)[1]
        get=cli('get',d/'out.bin','--origin',f'https://localhost:{port}','--ca',ca,'--public-key',d/'sign.pub',
          '--release-id',r['release_id'],'--sha256',r['sha256'],'--project','cli-smoke','--version',1,'--state',d/'state','--cache-mib',0,env=env)
        subprocess.run(['cmp','-s',str(src),str(d/'out.bin')],check=True)
        print('CLI build-native → keygen → publish → authenticated HTTPS serve → get → cmp: PASS')
        print(get.stdout.strip())
    finally:
        s.terminate()
        try:s.wait(timeout=5)
        except subprocess.TimeoutExpired:s.kill();s.wait()
