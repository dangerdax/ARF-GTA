"""Check archived counts and phase timing evidence; not an independent lab rerun."""
import json
import statistics
import sys
from pathlib import Path

def verify(report):
    phases={'guarded':{'handshake':[],'header':[]},'unguarded':{'handshake':[],'header':[]}}
    controls=denied=stalls=rounds=guarded_recovered=unguarded_occupied=0
    for c in report['cases']:
        assert len(c['arms'])==2 and {a['arm'] for a in c['arms']}=={'guarded','unguarded'}
        assert c['arms'][0]['sha256']==c['arms'][1]['sha256']
        for arm in c['arms']:
            label=arm['arm'];stats=arm['stats']
            if label=='guarded':
                assert stats['handshake_deadlines']==stats['header_deadlines']==4
                assert stats['active']==stats['pending']==0 and stats['accepted']==stats['finished']
                assert stats['max_active']<=4 and stats['max_pending']<=2
            else:assert stats is None
            assert len(arm['rows'])==2
            for r in arm['rows']:
                assert r['exact_control_bytes']==[arm['artifact_bytes']]*3
                assert (r['denied_status'],r['denied_bytes'])==(401,0)
                assert r['stalled_handshake_sockets']==r['stalled_header_sockets']==2
                if label=='guarded':
                    assert r['occupied_after_drip']==0;guarded_recovered+=1
                else:
                    assert r['occupied_after_drip']==2;unguarded_occupied+=1
                for phase in ('handshake','header'):
                    v=r[phase+'_recovery_seconds'];assert 0<v<6;phases[label][phase].append(v)
                controls+=3;denied+=1;stalls+=4;rounds+=1
    assert (rounds,controls,denied,stalls,guarded_recovered,unguarded_occupied)==(8,24,8,32,4,4)
    assert report['summary']==dict(rounds=rounds,exact_controls=controls,denied_controls=denied,stalled_sockets=stalls,
        guarded_complete_recovery=guarded_recovered,unguarded_still_occupied=unguarded_occupied)
    return dict(summary=report['summary'],median_seconds={a:{p:statistics.median(v) for p,v in row.items()} for a,row in phases.items()})
if __name__=='__main__':print(json.dumps(verify(json.loads(Path(sys.argv[1]).read_text())),sort_keys=True))
