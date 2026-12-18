"""Inspect an engineering wheel for content scope and RECORD hashes."""
import base64
import csv
import hashlib
import io
from pathlib import Path
import sys
import zipfile

def check(path):
    with zipfile.ZipFile(path) as z:
        names=set(z.namelist())
        records=[n for n in names if n.endswith('.dist-info/RECORD')]
        assert len(records)==1 and len(z.namelist())==len(names)
        assert any(n.startswith('fusion_release/_gear.') and n.endswith('.so') for n in names), 'native chunk library missing'
        assert not any('test_support' in n or 'bench.py' in n or 'capacity.py' in n or 'load.py' in n or n.startswith(('evaluation/','relayfabric/','tests/')) or n.endswith(('.key','.pem','.sqlite')) for n in names)
        covered=set()
        for name,hash_field,size in csv.reader(io.StringIO(z.read(records[0]).decode())):
            assert name in names
            covered.add(name)
            if name==records[0]:assert not hash_field and not size;continue
            data=z.read(name)
            expected='sha256='+base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')
            assert size==str(len(data)) and hash_field==expected
        assert covered==names
    print(f'PASS wheel scope, native binary and RECORD hashes: {Path(path).name}')
if __name__=='__main__':
    check(sys.argv[1])
