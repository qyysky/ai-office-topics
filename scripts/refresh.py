# -*- coding: utf-8 -*-
"""Free-only daily snapshot. Deterministic suggestions; no paid model calls."""
import json, os, re, subprocess, tempfile, time, math
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(ZoneInfo('Asia/Shanghai'))
RUNS = []
SCHEMAS = {}
TRACKS = json.loads((ROOT / "scripts/tracks.json").read_text())
class PolicyError(RuntimeError): pass
# Human-reviewed editorial angles, selected only when matching current evidence exists.
ANGLES = [
 ('excel', ['excel', 'spreadsheet'], ['AI 写的 Excel 公式，为什么看着对却算错？', '同事发来一张乱表：用 AI 整理并核对'], '演示输入表、操作步骤、行数及合计校验。'),
 ('ppt', ['powerpoint', 'presentation', 'slides', 'ppt', 'diapositiv'], ['从一页材料到汇报 PPT，哪些地方还得改？', '你的 PPT 没有 AI 入口？先核对版本和权限'], '展示入口、材料、大纲、编辑和导出，核实版本。'),
 ('writing', ['email', 'writing', 'report', 'document', 'word'], ['AI 写的邮件太像套话？把结论放到第一句', '周报每周重写？做成可复用的输入模板'], '同一材料对比修改前后，检查事实和语气。'),
 ('workflow', ['workflow', 'productivity', 'work ', 'office', 'automate', 'automation', 'skills'], ['别只收藏 AI 工具：完整跑通一个办公任务', '同一个任务再做一遍，AI 流程还能稳定复用吗？'], '记录操作步骤、失败点和实际输出，不承诺未测过的效率倍数。'),
 ('meeting', ['meeting', 'notes', 'summary', 'minutes'], ['会后别只交纪要：整理成负责人和截止日期', 'AI 总结漏了关键决定？用原文逐项核对'], '用模拟会议材料核查决定、任务与缺失信息。'),
]

def cli(args):
    p = subprocess.run(['monid', *args], capture_output=True, text=True, timeout=150)
    if p.returncode:
        # Never surface raw stderr: it could contain private identifiers or credentials.
        raise RuntimeError('Monid command failed: ' + args[0] + '; review credentials/quota/provider health.')
    return json.loads(p.stdout)

def free_schema(endpoint):
    if endpoint not in SCHEMAS:
        d = cli(['inspect', '-p', 'sft', '-e', endpoint, '-j'])
        price = d.get('price', {})
        if price.get('type') != 'PER_CALL' or price.get('amount', {}).get('value') != 0:
            raise PolicyError('Refusing a nonzero or unknown endpoint price: ' + endpoint)
        SCHEMAS[endpoint] = d
    return SCHEMAS[endpoint]['input']['body']

def run(endpoint, body):
    if len(RUNS) >= 32:
        raise PolicyError('Daily call cap reached')
    schema = free_schema(endpoint)
    if set(body) - set(schema['properties']) or set(schema.get('required', [])) - set(body):
        raise RuntimeError('Endpoint schema changed')
    RUNS.append({'p': 'Simple Free Tools', 'e': endpoint, 's': None, 'c': 0, 't': NOW.isoformat()})
    d = cli(['run', '-p', 'sft', '-e', endpoint, '-i', json.dumps(body), '-j'])
    rid = d.get('runId')
    for _ in range(24):
        if d.get('status') in ('COMPLETED', 'FAILED', 'BLOCKED', 'STOPPED', 'TIMED_OUT'):
            break
        if not rid:
            raise RuntimeError('Missing run identifier')
        time.sleep(5)
        d = cli(['runs', 'get', '-r', rid, '-j'])
    http = (d.get('providerResponse') or {}).get('httpStatus')
    RUNS[-1]['s'] = http
    cost = d.get('cost', d.get('billing', {}).get('reportedCost', {}))
    value = cost.get('value', 0) if isinstance(cost, dict) else 0
    if value != 0:
        raise PolicyError('Unexpected nonzero billing; stopping')
    if d.get('status') != 'COMPLETED' or http != 200:
        raise RuntimeError('Data run did not complete successfully: ' + endpoint)
    output = d.get('output')
    if not isinstance(output, dict):
        raise RuntimeError('Missing structured data')
    # Ephemeral only, never committed or uploaded as an artifact.
    (TMP / f'run-{len(RUNS)}.json').write_text(json.dumps(output))
    return output

def groups(v, angles=ANGLES):
    txt = (' ' + (v.get('title') or '') + ' ' + (v.get('text') or '') + ' ').lower()
    ai = any(t in txt for t in [' ai ', 'chatgpt', 'claude', 'copilot', 'gemini', 'notebooklm', 'inteligencia artificial', ' ia ', 'midjourney', 'flux', 'dall-e', 'kling', 'sora', 'veo', 'seedance', 'heygen', 'cursor', 'codex', '人工智能'])
    return [g[0] for g in angles if ai and any(t in txt for t in g[1])]

def safe_url(url):
    u = urlparse(url or '')
    allowed = ('youtube.com', 'youtu.be', 'tiktok.com', 'reddit.com')
    return url if u.scheme == 'https' and any(u.hostname == a or (u.hostname or '').endswith('.'+a) for a in allowed) else ''

def metric(v, key):
    n = v.get(key)
    return n if isinstance(n, (int,float)) and math.isfinite(n) and n >= 0 else None

def norm(v, q, platform, angles=ANGLES):
    a = v.get('author') or {}; a = a if isinstance(a,dict) else {}
    return {'id':str(v.get('id','')), 'title':v.get('title') or (v.get('text') or '')[:160],
            'text':(v.get('text') or '')[:160], 'ch':a.get('displayName') or a.get('handle') or '',
            'author':a.get('handle') or '', 'views':metric(v,'views'), 'likes':metric(v,'likes'),
            'dur':metric(v,'durationSeconds'), 'date':(v.get('postedAt') or '')[:10],
            'url':safe_url(v.get('url')), 'q':q, 'groups':groups(v, angles), 'platform':platform}

def collect_track(config, previous):
    name=config['name']; angles=config['angles']; start=len(RUNS); notes=[]
    yt,tt,rd={},{},{}
    raw_counts={'YouTube':0,'TikTok':0,'Reddit':0}
    def optional(endpoint,body):
        try:return run(endpoint,body)
        except PolicyError:raise
        except (RuntimeError,subprocess.TimeoutExpired):
            notes.append(endpoint+' 未完成，本次对应数据缺失。')
            return {}
    for q in config['yt']:
        result=run('/free/youtube/search',{'query':q,'limit':10})
        for v in result.get('videos',[]):
            raw_counts['YouTube']+=1;n=norm(v,q,'YouTube',angles)
            if n['groups'] and n['url'] and n['views'] is not None:yt[n['id']]=n
    if len(yt)<3:raise RuntimeError('Insufficient YouTube evidence')
    q=config['tt'][NOW.toordinal()%len(config['tt'])]
    result=optional('/free/tiktok/search',{'query':q,'limit':10,'postedWithin':'last-6-months','sortBy':'most-liked'})
    for v in result.get('videos',[]):
        raw_counts['TikTok']+=1;n=norm(v,q,'TikTok',angles)
        if n['groups'] and n['url'] and n['views'] is not None:tt[n['id']]=n
    result=optional('/free/reddit/search',{'query':config['rd'],'limit':10,'postedWithin':'this-year'})
    for v in result.get('posts',[]):
        raw_counts['Reddit']+=1
        if groups(v,angles) and safe_url(v.get('url')):
            rd[v['id']]={'title':v.get('title') or '', 'sub':v.get('subreddit'),'likes':v.get('likes'),'comments':v.get('comments'),'url':v['url']}
    top=max(yt.values(),key=lambda v:v['views']);comments={}
    result=optional('/free/youtube/comments',{'video':top['id'],'limit':20})
    if result:
        cs=sorted(result.get('comments',[]),key=lambda c:c.get('likes') or 0,reverse=True)[:3]
        comments[top['id']]=[{'t':' '.join((c.get('text') or '').split()[:8])+' …','l':c.get('likes') or 0} for c in cs]
    channel=[];handle=top['author']
    if handle:
        result=optional('/free/youtube/channel-videos',{'channel':'@'+handle.lstrip('@'),'limit':10})
        channel=[norm(v,'channel','YouTube',angles) for v in result.get('videos',[]) if safe_url(v.get('url')) and metric(v,'views') is not None]
    if not tt:notes.append('本次没有通过筛选的 TikTok 样本，不代表平台没有相关视频。')
    if not rd:notes.append('本次没有通过筛选的 Reddit 帖子，不推断用户需求。')
    prior={v['url']:v for k in ['yt','tt'] for v in previous.get(k,[])}
    deltas=[(v['views']-prior[v['url']]['views'],v) for v in list(yt.values())+list(tt.values()) if v['url'] in prior and isinstance(prior[v['url']].get('views'),(float,int))]
    findings=[{'h':f'{name}：{len(yt)} 条 YouTube、{len(tt)} 条 TikTok、{len(rd)} 条 Reddit。','p':f'原始结果：{raw_counts}。关键词规则筛选，可能误收；不是全网排行榜。'},
      {'h':'本赛道 YouTube 样本最高累计播放','p':f'{top["title"]}：{top["views"]:,} 播放，发布 {top["date"] or "未知"}。来源：{top["url"]}'},
      {'h':'选题是规则生成的创作建议。','p':'有对应题材样本，不等于建议标题或效果已经被验证；不同赛道和平台不混排。每日不采集字幕。'}]
    if deltas:
        delta,v=max(deltas,key=lambda d:d[0]);findings.append({'h':'相同视频的累计播放变化','p':f'{v["title"]}：较上次快照 {previous.get("generated","未知")} 变化 {delta:+,}，不是严格 24 小时增量。'})
    if notes:findings.append({'h':'本次采集限制','p':' '.join(notes)})
    topics=[]
    for tag,terms,titles,demo in angles:
        samples=sorted([v for v in yt.values() if tag in v['groups']],key=lambda v:v['views'],reverse=True)
        if not samples:samples=sorted([v for v in tt.values() if tag in v['groups']],key=lambda v:v['views'],reverse=True)
        if not samples:continue
        for i,title in enumerate(titles):
            v=samples[min(i,len(samples)-1)]
            topics.append({'title':title,'demo':demo,'evidence':f'题材参考：{v["title"]}（{v["platform"]}，累计 {v["views"]:,} 播放，发布 {v["date"] or "未知"}）。不直接验证该建议。','sources':[v['url']]})
    if not topics:raise RuntimeError('No evidence-supported suggestions')
    track_runs=RUNS[start:]
    insights={'track':name,'headline':NOW.strftime('%Y-%m-%d')+' · '+name,'findings':findings,
      'trackNotes':{'yt':'2 组关键词、不限发布时间、相关性排序；只比较本平台累计播放。','tt':'每天轮换 1 组关键词，近 180 天按点赞排序；需人工复核相关性。'},
      'channel':{'name':top['ch'],'handle':'@'+handle,'splitSeconds':600,'splitLabels':['不足10分钟','10分钟及以上'],'note':'自动选择本赛道最高播放 YouTube 样本的频道，展示最新最多 10 条；频道其他视频可能跨赛道。未采集字幕；10 分钟仅为展示分组。'},
      'voice':{'redditNote':'仅筛选后的帖子，未采集 Reddit 评论；数值为 score。视频评论为简短节选，不能推断群体共识。'},
      'paid':{'note':f'本赛道尝试 {len(track_runs)} 次免费数据调用。全站最多 32 次，不使用付费接口。','skipped':[{'name':'国内平台','note':'未采集小红书或抖音。'}]},
      'topics':[{'h':t['title'],'p':t['demo']+' '+t['evidence']+' 来源：'+t['sources'][0]} for t in topics]}
    return {'id':config['id'],'name':name,'generated':NOW.isoformat(timespec='seconds'),'fresh':True,'notes':notes,'insights':insights,'channel':{'name':top['ch'],'handle':'@'+handle,'videos':channel},'comments':comments,'yt':list(yt.values()),'tt':list(tt.values()),'rd':list(rd.values()),'x':[],'xhs':[],'runs':track_runs,'topicDetails':topics}

def build():
    old_html=(ROOT/'index.html').read_text();match=re.search(r'window.DATA=(.*?);</script>',old_html,re.S)
    if not match:raise RuntimeError('Template data marker missing')
    old=json.loads(match.group(1));previous=old.get('tracks',{'office':old});tracks={};fresh=0
    for config in TRACKS:
        try:
            tracks[config['id']]=collect_track(config,previous.get(config['id'],{}));fresh+=1
            print(config['id']+' refreshed',flush=True)
        except PolicyError:raise
        except (RuntimeError,subprocess.TimeoutExpired):
            if config['id'] not in previous:raise RuntimeError('Initial collection failed for '+config['id']+'; keep previous publication')
            fallback=json.loads(json.dumps(previous[config['id']]))
            fallback.update(id=config['id'],name=config['name'],fresh=False,notes=['本次更新未成功，显示上次成功快照。'])
            tracks[config['id']]=fallback
            print(config['id']+' retained previous snapshot',flush=True)
    if not fresh:raise RuntimeError('No tracks refreshed; keep previous publication')
    data={**tracks['office'],'tracks':tracks,'dailyRuns':RUNS,'updated':NOW.isoformat(timespec='seconds')}
    html=old_html[:match.start(1)]+json.dumps(data,ensure_ascii=False).replace('</','<\\/')+old_html[match.end(1):]
    report=['# 每日 AI 多赛道选题观察','',f'本次执行：{NOW.isoformat(timespec="seconds")}（北京时间）',f'本次 {len(RUNS)} 次免费调用尝试，成功刷新 {fresh}/4 个赛道。','', '规则筛选与预设编辑角度生成建议，不是每日模型深度分析；累计播放不是当前热度。','']
    for key,t in tracks.items():
        report.extend(['# '+t['name'],'',f'数据时间：{t["generated"]}；'+('本次已更新' if t['fresh'] else '本次失败，保留旧快照'),''])
        for f in t['insights']['findings']:report.extend(['## '+f['h'],'',f['p'],''])
        for i,topic in enumerate(t['insights']['topics'],1):report.extend([f'## {i}. {topic["h"]}','',topic['p'],''])
    status={'last_attempt':NOW.isoformat(),'mode':'rule-based','tracks':{key:{'name':t['name'],'last_success':t['generated'],'fresh':t['fresh'],'notes':t.get('notes',[]),'counts':{p:len(t[p]) for p in ['yt','tt','rd']},'topics':len(t['insights']['topics'])} for key,t in tracks.items()},'calls':len(RUNS),'cost_usd':0}
    artifacts={'index.html':html,'REPORT.md':'\n'.join(report),'topics.json':json.dumps({'date':NOW.isoformat(),'mode':'rule-based','tracks':{key:{'name':t['name'],'generated':t['generated'],'fresh':t['fresh'],'topics':t['insights']['topics']} for key,t in tracks.items()},'calls':len(RUNS),'cost_usd':0},ensure_ascii=False,indent=2),'status.json':json.dumps(status,ensure_ascii=False,indent=2)}
    for name,content in artifacts.items():
        if re.search(r'monid_live_|API_KEY#|gh[pousr]_[A-Za-z0-9]{20,}',content):raise RuntimeError('Sensitive content detected')
    for name,content in artifacts.items():(ROOT/name).write_text(content)
    print(f'Refresh successful: {len(RUNS)} free call attempts; {fresh}/4 tracks updated.')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='topics-') as tmp:
        TMP=Path(tmp)
        secret=os.environ.pop('MONID_SECRET','')
        if secret:
            p=subprocess.run(['monid','keys','add','-k',secret,'-l','github-actions'],capture_output=True,text=True)
            if p.returncode:raise RuntimeError('Cannot configure Monid credential')
            del secret
        elif os.environ.get('GITHUB_ACTIONS'):raise RuntimeError('Missing MONID_API_KEY repository secret')
        build()
