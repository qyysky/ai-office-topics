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
            raise RuntimeError('Refusing a nonzero or unknown endpoint price: ' + endpoint)
        SCHEMAS[endpoint] = d
    return SCHEMAS[endpoint]['input']['body']

def run(endpoint, body):
    if len(RUNS) >= 16:
        raise RuntimeError('Daily call cap reached')
    schema = free_schema(endpoint)
    if set(body) - set(schema['properties']) or set(schema.get('required', [])) - set(body):
        raise RuntimeError('Endpoint schema changed')
    d = cli(['run', '-p', 'sft', '-e', endpoint, '-i', json.dumps(body), '-j'])
    rid = d.get('runId')
    RUNS.append({'p': 'Simple Free Tools', 'e': endpoint, 's': None, 'c': 0, 't': NOW.isoformat()})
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
        raise RuntimeError('Unexpected nonzero billing; stopping')
    if d.get('status') != 'COMPLETED' or http != 200:
        raise RuntimeError('Data run did not complete successfully: ' + endpoint)
    output = d.get('output')
    if not isinstance(output, dict):
        raise RuntimeError('Missing structured data')
    # Ephemeral only, never committed or uploaded as an artifact.
    (TMP / f'run-{len(RUNS)}.json').write_text(json.dumps(output))
    return output

def groups(v):
    txt = (' ' + (v.get('title') or '') + ' ' + (v.get('text') or '') + ' ').lower()
    ai = any(t in txt for t in [' ai ', 'chatgpt', 'claude', 'copilot', 'gemini', 'notebooklm', 'inteligencia artificial', ' ia '])
    return [g[0] for g in ANGLES if ai and any(t in txt for t in g[1])]

def safe_url(url):
    u = urlparse(url or '')
    allowed = ('youtube.com', 'youtu.be', 'tiktok.com', 'reddit.com')
    return url if u.scheme == 'https' and any(u.hostname == a or (u.hostname or '').endswith('.'+a) for a in allowed) else ''

def metric(v, key):
    n = v.get(key)
    return n if isinstance(n, (int,float)) and math.isfinite(n) and n >= 0 else None

def norm(v, q, platform):
    a = v.get('author') or {}; a = a if isinstance(a,dict) else {}
    return {'id':str(v.get('id','')), 'title':v.get('title') or (v.get('text') or '')[:160],
            'text':(v.get('text') or '')[:160], 'ch':a.get('displayName') or a.get('handle') or '',
            'author':a.get('handle') or '', 'views':metric(v,'views'), 'likes':metric(v,'likes'),
            'dur':metric(v,'durationSeconds'), 'date':(v.get('postedAt') or '')[:10],
            'url':safe_url(v.get('url')), 'q':q, 'groups':groups(v), 'platform':platform}

def build():
    yt, tt, rd = {}, {}, {}
    raw_counts = {'YouTube':0,'TikTok':0,'Reddit':0}
    for q in ['ChatGPT Excel tutorial', 'AI PowerPoint presentation tutorial', 'AI office productivity tutorial']:
        d=run('/free/youtube/search',{'query':q,'limit':10})
        for v in d.get('videos',[]):
            raw_counts['YouTube']+=1
            n=norm(v,q,'YouTube')
            if n['groups'] and n['url'] and n['views'] is not None: yt[n['id']]=n
    for q in ['ChatGPT Excel','AI presentation tutorial','AI productivity work']:
        d=run('/free/tiktok/search',{'query':q,'limit':10,'postedWithin':'last-6-months','sortBy':'most-liked'})
        for v in d.get('videos',[]):
            raw_counts['TikTok']+=1
            n=norm(v,q,'TikTok')
            if n['groups'] and n['url'] and n['views'] is not None: tt[n['id']]=n
    for q in ['AI Excel','ChatGPT work']:
        d=run('/free/reddit/search',{'query':q,'limit':10,'postedWithin':'this-year'})
        for v in d.get('posts',[]):
            raw_counts['Reddit']+=1
            if groups(v) and safe_url(v.get('url')):
                rd[v['id']]={'title':v['title'],'sub':v.get('subreddit'),'likes':v.get('likes'), 'comments':v.get('comments'),'url':v['url']}
    if len(yt)<10 or len(tt)<3 or len(rd)<3:
        raise RuntimeError('Insufficient relevant data; keeping previous publication')
    ch=run('/free/youtube/channel-videos',{'channel':'@KevinStratvert','limit':10})
    channel=[norm(v,'channel','YouTube') for v in ch.get('videos',[]) if safe_url(v.get('url')) and metric(v,'views') is not None]
    comments={}
    for v in sorted(yt.values(),key=lambda x:x['views'],reverse=True)[:3]:
        d=run('/free/youtube/comments',{'video':v['id'],'limit':20})
        cs=d.get('comments',[])
        # Compact excerpts: combined maximum 24 words per source video.
        excerpts=[]; remaining=24
        for c in sorted(cs,key=lambda c:c.get('likes') or 0,reverse=True)[:3]:
            words=(c.get('text') or '').split()[:min(8,remaining)];remaining-=len(words)
            excerpts.append({'t':' '.join(words)+' …','l':c.get('likes') or 0})
        comments[v['id']]=excerpts
    # Compare only identical video IDs/platforms from consecutive successful snapshots.
    old_html=(ROOT/'index.html').read_text()
    match=re.search(r'window.DATA=(.*?);</script>',old_html,re.S)
    if not match:raise RuntimeError('Template data marker missing')
    previous=json.loads(match.group(1)); prev={v['url']:v for k in ['yt','tt'] for v in previous.get(k,[])}
    all_v=list(yt.values())+list(tt.values())
    deltas=[(v['views']-prev[v['url']]['views'],v) for v in all_v if v['url'] in prev and isinstance(prev[v['url']].get('views'),(int,float))]
    top=sorted(yt.values(),key=lambda v:v['views'],reverse=True)[0]
    findings=[{'h':f'本次保留 {len(yt)} 条 YouTube、{len(tt)} 条 TikTok、{len(rd)} 条 Reddit 样本。','p':f'原始返回 {raw_counts}。按关键词规则去重筛选，可能存在误判；不是全网热榜。'},
              {'h':'YouTube 样本最高累计播放','p':f'{top["title"]}：{top["views"]:,} 次，发布于 {top["date"] or "未知日期"}。来源：{top["url"]}'},
              {'h':'每日规则更新，不冒充模型深度分析。','p':'选题由预设编辑角度匹配当天样本生成；相关样本不证明标题或演示方案已被验证。字幕不在每日流程采集范围内。'}]
    if deltas:
        growth,v=max(deltas,key=lambda x:x[0])
        findings.append({'h':'相同视频的累计播放变化','p':f'{v["title"]}：相较上次成功快照 {previous.get("generated","未知")} 变化 {growth:+,}；并非严格 24 小时增量。'})
    topics=[]
    # No cross-platform view ranking: use YouTube evidence first; TikTok only as fallback.
    for tag,terms,titles,demo in ANGLES:
        samples=sorted([v for v in yt.values() if tag in v['groups']],key=lambda v:v['views'],reverse=True)
        if not samples:samples=sorted([v for v in tt.values() if tag in v['groups']],key=lambda v:v['views'],reverse=True)
        if not samples:continue
        for i,title in enumerate(titles):
            v=samples[min(i,len(samples)-1)]
            topics.append({'title':title,'demo':demo,'evidence':f'主题匹配样本：{v["title"]}（{v["platform"]}，累计 {v["views"]:,} 播放，发布 {v["date"] or "未知"}）。这是题材参考，不直接验证该建议。','sources':[v['url']]})
    if len(topics)<6:raise RuntimeError('Not enough supported topic categories')
    insights={'track':'AI 办公提效｜每日更新','headline':NOW.strftime('%Y-%m-%d')+' · 办公提效选题观察',
      'findings':findings,'trackNotes':{'yt':'按相关性搜索，不限发布时间；规则筛选，累计播放不是实时热度。','tt':'近 180 天、按点赞排序；规则筛选可能误收，来源内容与产品功能需人工复核。'},
      'channel':{'name':'Kevin Stratvert','handle':'@KevinStratvert','splitSeconds':600,'splitLabels':['不足10分钟','10分钟及以上'],'note':'仅最近最多 10 条视频；10 分钟是展示分组，不代表最佳时长。每日未采集字幕，不生成开头分析。'},
      'voice':{'redditNote':'仅公开帖子和计数，未读取帖子下评论；Reddit 数值为 score。视频评论仅展示简短节选，不自动推断群体需求。'},
      'paid':{'note':f'{len(RUNS)} 次免费数据调用；未使用付费接口或付费模型。','skipped':[{'name':'国内平台','note':'本次没有采集小红书或抖音。'}]},
      'topics':[{'h':t['title'],'p':t['demo']+' '+t['evidence']+' 来源：'+t['sources'][0]} for t in topics]}
    data={'generated':NOW.isoformat(timespec='seconds'),'insights':insights,'channel':{'name':'Kevin Stratvert','handle':'@KevinStratvert','videos':channel},'comments':comments,'yt':list(yt.values()),'tt':list(tt.values()),'rd':list(rd.values()),'x':[],'xhs':[],'runs':RUNS}
    html=old_html[:match.start(1)]+json.dumps(data,ensure_ascii=False).replace('</','<\\/')+old_html[match.end(1):]
    html=html.replace('Agent 通过 Monid 免费读 YouTube、TikTok、Reddit，其他平台按次付费。下面每个数字都来自真实调用，点左侧模块看细节。','GitHub 后台每日采集免费数据，按规则生成选题建议；不调用付费模型。更新失败时保留上次成功内容。')
    html=html.replace('横向看整个赛道：YouTube 用免费搜索，TikTok 用免费搜索加字幕，拆前几句台词就是钩子。','免费搜索样本，按关键词规则筛选。每日未采集字幕；请通过来源验证内容相关性。')
    report=['# 每日 AI 办公提效选题观察','',f'成功采集时间：{NOW.isoformat(timespec="seconds")}（北京时间）','',f'{len(RUNS)} 次数据调用；全部通过免费价格检查，未调用付费模型。','', '每日内容由规则筛选与编辑角度模板生成，不等于模型深度解读。','', '[首次人工分析](archive/2026-12-13.md)','']
    for f in findings:report.extend(['## '+f['h'],'',f['p'],''])
    for i,t in enumerate(topics,1):report.extend([f'## {i}. {t["title"]}','',t['demo'],'',t['evidence'],'',f'[来源]({t["sources"][0]})',''])
    artifacts={'index.html':html,'REPORT.md':'\n'.join(report),'topics.json':json.dumps({'date':NOW.isoformat(),'mode':'rule-based','topics':topics,'calls':len(RUNS),'cost_usd':0},ensure_ascii=False,indent=2),'status.json':json.dumps({'last_success':NOW.isoformat(),'mode':'rule-based','counts':{'youtube':len(yt),'tiktok':len(tt),'reddit':len(rd)},'calls':len(RUNS),'cost_usd':0},ensure_ascii=False,indent=2)}
    for name,content in artifacts.items():
        if re.search(r'monid_live_|API_KEY#|gh[pousr]_[A-Za-z0-9]{20,}',content):raise RuntimeError('Sensitive content detected')
    for name,content in artifacts.items():(ROOT/name).write_text(content)
    print(f'Refresh successful: {len(RUNS)} free calls; {len(topics)} rule-based suggestions.')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='topics-') as tmp:
        TMP=Path(tmp)
        secret=os.environ.pop('MONID_SECRET','')
        if secret:
            p=subprocess.run(['monid','keys','add','-k',secret,'-l','github-actions'],capture_output=True,text=True)
            if p.returncode:raise RuntimeError('Cannot configure Monid credential')
            del secret
        elif os.environ.get('GITHUB_ACTIONS'):
            raise RuntimeError('Missing MONID_API_KEY repository secret')
        build()
