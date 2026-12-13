# -*- coding: utf-8 -*-
import json,re,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
html=(root/'index.html').read_text()
m=re.search(r'window.DATA=(.*?);</script>',html,re.S)
assert m, 'Missing embedded data'
d=json.loads(m.group(1))
assert len(d['yt'])>=10 and len(d['tt'])>=3 and len(d['rd'])>=3
assert len(d['runs'])<=16 and all(r['c']==0 and r['s']==200 for r in d['runs'])
assert 6<=len(d['insights']['topics'])<=10
for f in ['index.html','REPORT.md','topics.json','status.json']:
    s=(root/f).read_text()
    assert not re.search(r'monid_live_|API_KEY#|/Users/|gh[pousr]_[A-Za-z0-9]{20,}',s),f
for f in ['topics.json','status.json']:json.loads((root/f).read_text())
with tempfile.TemporaryDirectory() as t:
    p=Path(t)/'check.js';p.write_text('\n'.join(re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',html,re.S)))
    subprocess.run(['node','--check',str(p)],check=True)
print('Snapshot, free-call cap, JSON and JavaScript validation passed.')
