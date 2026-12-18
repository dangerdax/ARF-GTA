"""Losslessly split the verified matched trial trace into repository-sized chunks."""
import json
from pathlib import Path
root=Path(__file__).parent
source=root/'measured-twin.json';d=json.loads(source.read_text())
cases=d.pop('cases');parts=root/'trace-data';parts.mkdir(exist_ok=True)
d['case_files']=[]
for c in cases:
    name=c['case']+'.json';d['case_files'].append(name)
    (parts/name).write_text(json.dumps(c,indent=2)+'\n')
(parts/'metadata.json').write_text(json.dumps(d,indent=2)+'\n')
m=json.loads((parts/'metadata.json').read_text());m['cases']=[json.loads((parts/k).read_text()) for k in m.pop('case_files')]
assert m==json.loads(source.read_text())
print('PASS split retains all original trace values')
