"""Validate archived fixture signatures, journal lineage and recorded consistency.

Not independent execution and not a claim of production witness trust.
"""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from fusion_release.metadata import public_from_pem
from fusion_release.witness import validate_export,verify_approval,check_lineage

def verify(report):
    denials=controls=restarts=verified=unavailable=writes=baseline=suppressed=0
    for case in report['cases']:
        assert len(case['arms'])==2 and {r['arm'] for r in case['arms']}=={'local-only','witnessed'}
        assert case['arms'][0]['artifact_sha256']==case['arms'][1]['artifact_sha256']
        for a in case['arms']:
            b=verify_approval(a['approval'].encode(),public_from_pem(a['witness_public_pem'].encode()),a['origin_id'])
            e=validate_export(a['export']);assert e['journal']['head']==a['head'];assert len(e['journal']['events'])==a['retained']
            assert e['policy']==b['approved_policy']
            try:remaining=check_lineage(e,b);ok=True
            except ValueError:remaining=None;ok=False
            assert ok==a['witness_floor_verifiable'] and remaining==a['remaining_events']
            ds=[r for r in a['requests'] if r['kind']=='denied'];cs=[r for r in a['requests'] if r['kind']=='control']
            assert len(ds)==a['denials']==200 and len(cs)==a['concurrent_controls']==10
            assert all(r['status']==401 and r['bytes']==0 for r in ds)
            assert all(r['status']==200 and r['bytes']==a['artifact_bytes'] for r in cs)
            assert a['stats']['observed']==200 and a['stats']['persisted']+a['stats']['suppressed']==200 and a['stats']['storage_failures']==0
            assert a['restarted'] is True
            if a['arm']=='witnessed':
                assert ok;verified+=1;writes+=a['stats']['persisted'];suppressed+=a['stats']['suppressed']
            else:
                assert not ok;unavailable+=1;baseline+=a['stats']['persisted']
            denials+=len(ds);controls+=len(cs)+a['serial_controls'];restarts+=1
    s=report['summary']
    assert (denials,controls,restarts,verified,unavailable)==(800,52,4,2,2)
    assert (s['denials'],s['exact_controls'],s['completed_restarts'],s['witnessed_writes'],s['local_only_writes'],s['witnessed_suppressed'])==(denials,controls,restarts,writes,baseline,suppressed)
    return dict(denials=denials,exact_controls=controls,restarts=restarts,verified_witness_floors=verified,unavailable_unwitnessed_floors=unavailable,witnessed_writes=writes,baseline_writes=baseline,suppressed=suppressed)

if __name__=='__main__':print(json.dumps(verify(json.loads(Path(sys.argv[1]).read_text())),sort_keys=True))
