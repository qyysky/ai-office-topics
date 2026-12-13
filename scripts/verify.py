# -*- coding: utf-8 -*-
import json,re,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
html=(root/'index.html').read_text();m=re.search(r'window.DATA=(.*?);</script>',html,re.S)
assert m,'Missing embedded data'
d=json.loads(m.group(1));tracks=d.get('tracks',{})
assert set(tracks)=={'office','video','design','coding'},'Four tracks required'
assert len(d['dailyRuns'])<=32 and all(r['c']==0 for r in d['dailyRuns'])
for key,t in tracks.items():
    assert len(t['yt'])>=3 and 2<=len(t['insights']['topics'])<=10,key
    assert t['generated'] and isinstance(t['fresh'],bool)
    for platform in ['yt','tt','rd']:
        urls=[v['url'] for v in t[platform]]
        assert len(urls)==len(set(urls)),key
    if not t['fresh']:assert t['notes'], 'Old snapshots must explain freshness'
for f in ['index.html','REPORT.md','topics.json','status.json']:
    s=(root/f).read_text();assert not re.search(r'monid_live_|API_KEY#|/Users/|gh[pousr]_[A-Za-z0-9]{20,}',s),f
for f in ['topics.json','status.json']:
    assert set(json.loads((root/f).read_text())['tracks'])==set(tracks)
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/'check.js';p.write_text('\n'.join(re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',html,re.S)))
    subprocess.run(['node','--check',str(p)],check=True)
print('Four-track snapshot, free-call cap, JSON and JavaScript checks passed.')
