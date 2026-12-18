"""Bounded loopback operational probe for independently witnessed pilot origins."""
import json
from urllib.parse import urlsplit
from .client import HTTPS
from .metadata import IntegrityError, _unique

MAX_STATUS=4096
AUDIT_FIELDS={'observed','persisted','suppressed','storage_failures'}
RESOURCE_FIELDS={'accepted','finished','rejected_total','rejected_pending',
    'handshake_deadlines','header_deadlines','response_deadlines',
    'malformed_heads','oversize_heads','requests','max_active','max_pending','active','pending'}

def local_origin(origin):
    u=urlsplit(origin)
    if u.scheme!='https' or u.hostname not in ('localhost','127.0.0.1','::1') or u.username or u.password or u.query or u.fragment or u.path not in ('','/'):
        raise ValueError('probe requires loopback HTTPS origin')
    return origin

def validate_status(obj,http_status):
    def counters(x,fields):
        return type(x) is dict and set(x)==fields and all(type(v) is int and 0<=v<=2**63-1 for v in x.values())
    if (type(obj) is not dict or set(obj)!={'schema','ready','remaining_witness_events','uptime_seconds','audit','resources'}
        or obj['schema']!='arf-pilot-status/1' or type(obj['ready']) is not bool
        or http_status!=(200 if obj['ready'] else 503)
        or type(obj['uptime_seconds']) is not int or not 0<=obj['uptime_seconds']<=2**63-1
        or not counters(obj['audit'],AUDIT_FIELDS) or not counters(obj['resources'],RESOURCE_FIELDS)):
        raise IntegrityError('invalid pilot status')
    remaining=obj['remaining_witness_events']
    if obj['ready']:
        if type(remaining) is not int or not 0<=remaining<=65536:raise IntegrityError('invalid witness budget')
    elif remaining is not None:raise IntegrityError('unready status cannot attest budget')
    r=obj['resources'];a=obj['audit']
    if (r['pending']>r['active'] or r['active']>r['max_active'] or r['max_active']>128
        or r['pending']>r['max_pending'] or r['max_pending']>128
        or r['accepted']!=r['finished']+r['active']
        or a['observed']!=a['persisted']+a['suppressed']+a['storage_failures']):
        raise IntegrityError('inconsistent pilot counters')
    return obj

def probe(origin,ca,certificate,key,server_pin,*,min_witness_events=32):
    if type(min_witness_events) is not int or not 0<=min_witness_events<=65536:
        raise ValueError('invalid witness budget threshold')
    if not all((ca,certificate,key,server_pin)):raise ValueError('explicit pilot trust inputs required')
    client=HTTPS(local_origin(origin),'pilot-status-unused',ca,timeout=5,retries=0,
        tls_spki_pin=server_pin,client_cert=certificate,client_key=key)
    try:
        response=client.request('/statusz',{'Authorization':''})
        if response.status not in (200,503):raise OSError('pilot status denied')
        if response.getheader('Content-Type')!='application/json':raise IntegrityError('invalid pilot content type')
        raw=client.read(response,client.length(response,MAX_STATUS))
        try:obj=json.loads(raw,object_pairs_hook=_unique)
        except (ValueError,RecursionError) as exc:raise IntegrityError('invalid pilot status JSON') from exc
        obj=validate_status(obj,response.status)
    finally:client.close()
    warning=obj['ready'] and obj['remaining_witness_events']<min_witness_events
    return dict(obj,witness_budget_warning=warning),4 if not obj['ready'] else 5 if warning else 0
