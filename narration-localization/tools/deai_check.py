#!/usr/bin/env python3
"""去 AI 腔檢查工具。規則在 references/DEAI_STANDARD.md，這裡只是把規則變成程式。

子命令：
  extract-storyboard <storyboard.json> --ep EP1 -o lines.csv      studio 分鏡 → lines.csv（ep,cid,idx,lid,text；只取 active 格）
  from-csv <in.csv> --ep EP1 --id-col cid --text-col text -o lines.csv   任何 id,text 的 CSV → lines.csv
  check <lines.csv> --lang zh --ep EP1 --pb <phrasebook_dir> -o report.md [--json report.json]
  ingest <lines.csv> --lang zh --ep EP1 --pb <dir> [--draft]      寫 history.jsonl（同 ep+lang 的舊紀錄先刪）
  prompt <lines.csv> --lang zh --ep EP1 --pb <dir> --report report.json --template <prompts/10_deai_editor_pass.md> -o prompt.txt
  parse <agent_reply.txt> --lines lines.csv -o edited.csv          把子代理回覆（lid｜改後全文｜理由）合回 CSV
  verify <orig.csv> <edited.csv> --lang zh -o merged.csv [--changes changes.csv]   核對行、（停）、長度、數字；不合的退回原句
lines.csv 欄位：ep,cid,idx,lid,text。lid 是給子代理看的流水號。
"""
import argparse, csv, json, os, re, sys, collections, statistics, datetime, pathlib

FIELDS = ['ep', 'cid', 'idx', 'lid', 'text']
PAUSE = {'zh': '（停）', 'ja': '（停）', 'en': '(pause)', 'de': '(pause)', 'es': '(pause)'}
CJK = {'zh', 'ja'}

# ---------- 讀寫 ----------
def read_lines(p):
    with open(p, encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r['lid'] = int(r['lid'])
    return rows

def write_lines(p, rows):
    with open(p, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, '') for k in FIELDS})

def load_pb(pb):
    pb = pathlib.Path(pb)
    tics = json.load(open(pb / 'tics.json', encoding='utf-8'))
    hist = []
    hp = pb / 'history.jsonl'
    if hp.exists():
        for ln in open(hp, encoding='utf-8'):
            ln = ln.strip()
            if ln:
                hist.append(json.loads(ln))
    return tics, hist

# ---------- 文字處理 ----------
def strip_pause(t, lang):
    # 中日稿可能寫（停），配音稿寫 (pause)：兩種都去掉
    return t.replace('（停）', '').replace('(pause)', '')

def sentences(t, lang):
    t = strip_pause(t, lang)
    if lang in CJK:
        parts = re.split(r'[。！？!?]', t)
    else:
        parts = re.split(r'(?<=[.!?])\s+', t)
    return [s.strip() for s in parts if s.strip()]

# 數字：阿拉伯數字；兩字以上的中文數字（六千六百萬、一九七〇、十五）；單字中文數字＋量詞（四倍、一本）。
# 「一下」「一模一樣」「一清二楚」這種不是數字，不算。
CN = '〇零一二三四五六七八九十百千萬万億兆兩'
NUM_RE = re.compile(r'[0-9０-９][0-9０-９.,．]*|[' + CN + r']{2,}|[' + CN + r'](?<!同一)(?<!每一)(?<!不只一)(?=(?:年|個|隻|倍|次|層|秒|分鐘|分|小時|天|月|週|公尺|公里|公斤|公分|噸|度|張|本|顆|條|種|樣|塊|集|歲|排|口|位|隻|頭|片|段|步|公升|毫米|米|呎|磅|英里|成|倍|圈|輪|名|艘|台|座|棵|根|支|杯|碗|瓶|袋|箱|包|萬|千|百|億))')
def numbers(t):
    # 單獨的「一」接量詞（一個、一台、一隻、一本、一顆、一條…）是冠詞用法，不算數字；一年／一倍／一百 這種才算
    t = re.sub(r'(?<![〇零一二三四五六七八九十百千萬兩])一(?=[個台隻本顆條把片張根間塊群位座道棵瓶罐碗杯袋箱包聲口頭名位支排層次下秒步眼句件種陣腳拳刻瞬])', '', t)
    return sorted(x.rstrip('.,．') for x in NUM_RE.findall(t))   # 數字後面緊接的逗號句號不算數字的一部分

SIMILE = {
    # 「好像」多半是「似乎」，不算比喻，不抓
    'zh': re.compile(r'(?<!好)(?:就像|像是|像|跟|和)([^，。、！？；：]{2,14}?)(?:一樣|差不多|似的)[^，。、！？；：]{0,4}'
                     r'|(?<!好)(?:就像|像是|像)(?:一[台個座隻顆條把片張根間塊群位顆道隻棵瓶罐]|是)?([^，。、！？；：]{2,14})'),
    'ja': re.compile(r'([^、。]{2,12}?)(?:みたい|のよう|のような|のように)'),
    'en': re.compile(r'\b(?:like a|like an|as [a-z]+ as a)\s+([a-z\' -]{3,30}?)(?=[,.;!?]|\s(?:and|but|that|which)\b)', re.I),
    'de': re.compile(r'\b(?:wie ein|wie eine|als ob)\s+([A-Za-zÄÖÜäöüß\' -]{3,30}?)(?=[,.;!?]|$)'),
    'es': re.compile(r'\b(?:como un|como una|parece un|parece una)\s+([a-záéíóúñ\' -]{3,30}?)(?=[,.;!?]|$)', re.I),
}

STOP = set('''the a an and or but so then of to in on at for with from by as is are was were be been it its it's this that these those you your you're he she they them his her their we our i me my not no yes do does did have has had can could will would should may might just very really still also too even only up down out over into than there here now what which who how why when where if all any some one ones thing things get got go goes went come comes came
der die das den dem des ein eine einen einem einer und oder aber so dann von zu in im am an auf für mit aus bei nach ist sind war waren sein wird werden es du dein deine dich dir er sie ihr ihm ihn wir uns ich mich mir nicht kein keine ja auch nur noch schon sehr ganz mal hier da dort jetzt wenn als wie was wer wo
el la los las un una unos unas y o pero así de del a en por para con sin sobre es son era eran está están ser estar lo le les se te tu tus su sus mi mis nos que qué quien cuando donde como no sí ya muy más también solo aquí ahí ahora'''.split())

def ngrams_repeated(rows, lang, min_count=2):
    """集內重複片段：中日 5～10 字、歐語 3～4 詞；回傳 {phrase: [lids]}"""
    g = collections.defaultdict(list)
    for r in rows:
        t = strip_pause(r['text'], lang)
        if lang in CJK:
            t = re.sub(r'[0-9０-９〇一二三四五六七八九十百千萬万億]', '#', t)
            segs = re.split(r'[，。、！？：；「」『』（）()…\s#]+', t)
            for seg in segs:
                seen = set()
                for n in range(5, 25):
                    for i in range(len(seg) - n + 1):
                        p = seg[i:i + n]
                        if p not in seen:
                            seen.add(p); g[p].append(r['lid'])
        else:
            w = re.findall(r"[A-Za-zÄÖÜäöüßÁÉÍÓÚÑáéíóúñ']+", t.lower())
            seen = set()
            for n in (3, 4):
                for i in range(len(w) - n + 1):
                    ws = w[i:i + n]
                    # 功能詞佔一半以上的片段（in the lab、look at the）不算招牌說法
                    if sum(1 for x in ws if x in STOP) * 2 >= n:
                        continue
                    p = ' '.join(ws)
                    if p not in seen:
                        seen.add(p); g[p].append(r['lid'])
    rep = {p: l for p, l in g.items() if len(l) >= min_count}
    # 去掉被更長片段完全包含且出現行相同的
    keep = {}
    for p in sorted(rep, key=len, reverse=True):
        if any(p in q and rep[q] == rep[p] for q in keep):
            continue
        keep[p] = rep[p]
    return keep

def drop_callbacks(rows, lang):
    """回放行：和前面某行一字不差的，是劇情重播。回傳 (去掉回放的 rows, {lid: 原行 lid})"""
    seen, cb, body = {}, {}, []
    for r in rows:
        key = strip_pause(r['text'], lang)
        if key in seen:
            cb[r['lid']] = seen[key]
        else:
            seen[key] = r['lid']; body.append(r)
    return body, cb

PRON = ('你', '我', '他', '她', '牠', '它', '這', '那', '自己', 'you', 'your', 'the one', 'du', 'dein', 'tu', 'tus')
def similes(text, lang):
    """回傳 [(整句比喻片語, 本體)]，本體是代名詞開頭的略過"""
    out = []
    for m in SIMILE[lang].finditer(strip_pause(text, lang)):
        body = (m.group(1) or (m.group(2) if m.re.groups > 1 else '') or '').strip()
        if lang == 'zh':
            body = re.sub(r'(一樣|差不多|似的).*$', '', body)
        if not body:
            continue
        if any(body.lower().startswith(p) for p in PRON) or len(body) < (2 if lang in CJK else 4):
            continue
        out.append((m.group(0).strip(), body))
    return out

def allowed(phrase, tics, lang):
    for a in tics.get('allow', []):
        if a['lang'] in (lang, '*') and a['phrase'] and a['phrase'] in phrase:
            return True
    return False

def tic_matches(text, tic):
    pat = tic['pattern']
    if tic.get('regex'):
        return len(re.findall(pat, text))
    return text.count(pat)

OPENERS = {
    'en': {'and', 'so', 'but', 'then', 'which'},
    'de': {'und', 'also', 'aber', 'dann', 'doch', 'denn'},
    'es': {'y', 'pero', 'entonces', 'así', 'luego', 'bueno'},
    'ja': {'そして', 'でも', 'しかし', 'だから', 'そこで', 'すると'},
    'zh': set(),
}

# ---------- check ----------
def cmd_check(a):
    rows = read_lines(a.lines)
    tics, hist = load_pb(a.pb)
    lang, ep = a.lang, a.ep
    rules = [t for t in tics['tics'] if t['lang'] in (lang, '*') and t.get('status', 'active') == 'active']
    thr = tics.get('thresholds', {}).get(lang, tics.get('thresholds', {}).get('*', {}))
    flagged = collections.defaultdict(list)   # lid -> [reason]
    summary = {}

    # 0. 回放行（callback）：和前面某行一字不差的，是劇情重播，不改、不計次
    body, callbacks = drop_callbacks(rows, lang)
    summary['callbacks'] = len(callbacks)

    # 1. tics：每條規則數「命中的行數」（同一行用兩次算一次，那是排比），超過 quota 的從第 quota+1 行起標；tier 0 全標
    tic_counts = []
    for t in rules:
        if t['cat'] == 'C':
            continue
        hits = [r['lid'] for r in body if tic_matches(r['text'], t)]
        if not hits:
            continue
        quota = t.get('quota', 1)
        tic_counts.append({'id': t['id'], 'pattern': t['pattern'], 'tier': t['tier'], 'cat': t['cat'], 'total': len(hits), 'quota': quota, 'lids': hits})
        for i, lid in enumerate(hits, 1):
            if t['tier'] == 0 or i > quota:
                flagged[lid].append(f"[{t['cat']}/tier{t['tier']}] 「{t['pattern']}」本集第 {i} 行（quota {quota}）")
    summary['tic_hits'] = sum(c['total'] for c in tic_counts)
    summary['tic_over'] = sum(1 for lid in flagged)
    rows_all = rows
    rows = body

    # 2. 集內重複片段（≥3 次才算超標；2 次登記）
    rep = ngrams_repeated(rows, lang, 2)
    rep = {p: l for p, l in rep.items() if not allowed(p, tics, lang)}
    over = {p: l for p, l in rep.items() if len(l) >= 3}
    for p, lids in over.items():
        for lid in lids[1:]:
            flagged[lid].append(f"[B/集內重複] 「{p}」本集第 {lids.index(lid)+1} 次，共 {len(lids)} 次")
    summary['repeat_over'] = len(over)

    # 3. 跨集：最近做完的兩集（finished，非 draft，依 finished_at）＋所有 draft 另列
    others = [h for h in hist if h['lang'] == lang and h['ep'] != ep and h.get('kind', 'main') == a.kind]
    fin_eps = sorted({(h['finished_at'], h['ep']) for h in others if not h.get('draft')}, reverse=True)
    recent = [e for _, e in fin_eps[:2]]
    draft_eps = sorted({h['ep'] for h in others if h.get('draft')})
    recent_ph = collections.defaultdict(set)   # phrase -> {ep}
    draft_ph = collections.defaultdict(set)
    sig_phr = set()
    for h in others:
        if not (h['cat'] in ('SIM', 'REP') or (h['cat'] == 'B' and h.get('tier') == 3)):
            continue
        if h['cat'] != 'REP':
            sig_phr.add(h['phrase'])
        if h['ep'] in recent:
            recent_ph[h['phrase']].add(h['ep'])
        elif h.get('draft') and h['cat'] != 'REP':
            draft_ph[h['phrase']].add(h['ep'])
    # 本集的 B 類命中、比喻本體、重複片段
    mine = collections.defaultdict(set)
    mine_rep = collections.defaultdict(set)
    for r in rows:
        for full, body in similes(r['text'], lang):
            mine[body].add(r['lid'])
        for tc in tic_counts:
            if tc['cat'] == 'B' and tc['tier'] == 3 and r['lid'] in tc['lids']:
                mine[tc['pattern']].add(r['lid'])
    for p, lids in rep.items():
        for lid in lids:
            mine_rep[p].add(lid)
    recent_sig = {q: e for q, e in recent_ph.items() if q in sig_phr}      # 比喻、tier3 招牌句
    recent_rep = {q: e for q, e in recent_ph.items() if q not in sig_phr}  # 重複片段
    minlen = 5 if lang in CJK else 10
    GENERIC = {'東西', '地方', '時候', '樣子', '一樣', '那樣', '這樣', '一個', '感覺', '一下', '之後', '以前', '一起', '自己'}
    def match(p, pool):
        out = []
        for q in pool:
            if (p in q or q in p) and min(len(p), len(q)) >= (4 if lang in CJK else 8):
                out.append(q)
            elif lang == 'zh' and len(p) >= 2 and len(q) >= 2 and p[-2:] == q[-2:] and p[-2:] not in GENERIC and re.match(r'^[\u4e00-\u9fff]{2}$', p[-2:]):
                out.append(q)   # 比喻本體的中心詞相同（烤箱／烤箱）
        return out
    cross, cross_rep, cross_draft = [], [], []
    for p, lids in mine.items():
        if allowed(p, tics, lang):
            continue
        hit = match(p, recent_sig)
        if hit:
            eps = sorted(set().union(*[recent_sig[q] for q in hit]))
            cross.append((p, sorted(lids), eps))
            for lid in sorted(lids):
                flagged[lid].append(f"[tier3/跨集] 比喻或招牌句「{p}」{'、'.join(eps)} 用過（最近做完的兩集），換一個")
        hitd = match(p, draft_ph)
        if hitd:
            eps = sorted(set().union(*[draft_ph[q] for q in hitd]))
            cross_draft.append((p, sorted(lids), eps))
    for p, lids in mine_rep.items():
        if allowed(p, tics, lang) or len(p) < minlen:
            continue
        hit = [q for q in recent_rep if (p in q or q in p) and min(len(p), len(q)) >= minlen]
        if hit:
            eps = sorted(set().union(*[recent_rep[q] for q in hit]))
            cross_rep.append((p, sorted(lids), eps))
    summary['cross'] = len(cross); summary['cross_rep'] = len(cross_rep); summary['cross_draft'] = len(cross_draft)
    summary['recent_eps'] = recent; summary['draft_eps'] = draft_eps

    # 4. 節奏（C 類）
    pz = PAUSE[lang] if PAUSE[lang] in ''.join(r['text'] for r in rows) else ('(pause)' if lang in CJK else '（停）')
    with_p = [r for r in rows if pz in r['text']]
    short = []
    nxt = {rows[i]['lid']: rows[i + 1]['text'] for i in range(len(rows) - 1)}
    for r in with_p:
        tail = r['text'].split(pz)[-1].strip()
        if not re.sub(r'[，。！？、,.!? ]', '', tail):
            # （停）在行尾（一格一句的分鏡）：收尾是整個下一行；只看第一分句會把每個中文句子都算成短收尾（EP4 100%）
            tail = nxt.get(r['lid'], '')
        tail_len = len(re.sub(r'[，。！？、,.!? ]', '', tail)) if lang in CJK else len(tail.split())
        if 0 < tail_len <= (10 if lang in CJK else 6):
            short.append(r['lid'])
    ratio_short = len(short) / len(with_p) if with_p else 0.0
    sents = [(r['lid'], s) for r in rows for s in sentences(r['text'], lang)]
    op = OPENERS[lang]
    opener_lids = []
    for lid, s in sents:
        first = s.split()[0].strip('",¿¡«').lower() if lang not in CJK and s.split() else (s[:3] if lang == 'ja' else '')
        if lang in ('en', 'de', 'es') and first in op:
            opener_lids.append(lid)
        if lang == 'ja' and any(s.startswith(o) for o in op):
            opener_lids.append(lid)
    ratio_open = len(opener_lids) / len(sents) if sents else 0.0
    lens = [len(s) if lang in CJK else len(s.split()) for _, s in sents]
    sd = statistics.pstdev(lens) if len(lens) > 1 else 0.0
    triple = [r['lid'] for r in rows if re.search(r'(同時[^，。]{1,6}){3}|(一邊[^，。]{1,8}){2}', r['text'])] if lang == 'zh' else []
    summary.update({'lines': len(rows), 'sentences': len(sents), 'pause_lines': len(with_p), 'pause_short': len(short),
                    'pause_short_ratio': round(ratio_short, 2), 'opener_ratio': round(ratio_open, 2), 'sent_len_sd': round(sd, 1), 'triple': len(triple)})
    c_flags = []
    if ratio_short > thr.get('pause_short_ratio', 0.6):
        c_flags.append(f"（停）短收尾 {len(short)}/{len(with_p)} = {ratio_short:.0%} > {thr.get('pause_short_ratio', 0.6):.0%}：把一部分改成不是俏皮話的接法（行 {', '.join(map(str, short))}）")
    if lang in ('en', 'de', 'es', 'ja') and ratio_open > thr.get('opener_ratio', 0.1):
        c_flags.append(f"句首連接詞 {len(opener_lids)}/{len(sents)} = {ratio_open:.0%} > {thr.get('opener_ratio', 0.1):.0%}（行 {', '.join(map(str, sorted(set(opener_lids))))}）")
    if len(triple) > thr.get('triple', 1):
        c_flags.append(f"三連對稱 {len(triple)} 處 > {thr.get('triple', 1)}（行 {', '.join(map(str, triple))}）")

    # 門檻
    verdict = {
        'tic_hits ≤ %d' % thr.get('tic_over', 10): summary['tic_hits'] <= thr.get('tic_over', 10),
        'tic_over_quota = 0': summary['tic_over'] == 0,
        'repeat_over = 0': summary['repeat_over'] == 0,
        'cross = 0': summary['cross'] == 0,
        'pause_short_ratio ≤ %.0f%%' % (100 * thr.get('pause_short_ratio', 0.6)): ratio_short <= thr.get('pause_short_ratio', 0.6),
    }
    if lang in ('en', 'de', 'es', 'ja'):
        verdict['opener_ratio ≤ %.0f%%' % (100 * thr.get('opener_ratio', 0.1))] = ratio_open <= thr.get('opener_ratio', 0.1)
    summary['pass'] = all(verdict.values())

    # 報告
    byid = {r['lid']: r for r in rows_all}
    out = [f"# deai_check {ep} {lang}  ({datetime.datetime.now():%Y-%m-%d %H:%M})", '']
    out.append('## 總覽')
    for k, v in verdict.items():
        out.append(f"- {'PASS' if v else 'FAIL'}  {k}")
    out.append(f"- 行數 {summary['lines']}（回放行 {summary['callbacks']} 不計）、句數 {summary['sentences']}、tics 命中 {summary['tic_hits']}、超標行 {summary['tic_over']}、集內重複片段 {summary['repeat_over']}、跨集 {summary['cross']}＋片段 {summary['cross_rep']}（比對 {recent or '無'}）、草稿撞到 {summary['cross_draft']}（{draft_eps or '無'}）、（停）短收尾 {summary['pause_short']}/{summary['pause_lines']}、句首連接詞 {summary['opener_ratio']:.0%}、句長 sd {summary['sent_len_sd']}")
    if callbacks:
        out.append(f"- 回放行（與前面某行一字不差，是劇情重播，不改）：{', '.join(f'{k}←{v}' for k, v in callbacks.items())}")
    out.append(''); out.append('## tics 命中（全部，含未超標）')
    for c in sorted(tic_counts, key=lambda c: -c['total']):
        out.append(f"- {c['id']} [{c['cat']}/tier{c['tier']}] 「{c['pattern']}」×{c['total']}（quota {c['quota']}）行 {', '.join(map(str, c['lids']))}")
    if c_flags:
        out.append(''); out.append('## 節奏（C 類）')
        out += [f'- {x}' for x in c_flags]
    if cross:
        out.append(''); out.append('## 跨集（tier 3：比喻、招牌句，最近做完的兩集用過 → 要換）')
        out += [f"- 「{p}」行 {', '.join(map(str, l))} ← {', '.join(e)}" for p, l, e in cross]
    if cross_rep:
        out.append(''); out.append('## 跨集（重複片段，只提醒：前兩集也這樣講過）')
        out += [f"- 「{p}」行 {', '.join(map(str, l))} ← {', '.join(e)}" for p, l, e in cross_rep]
    if cross_draft:
        out.append(''); out.append('## 草稿撞到（只提醒，不算超標）')
        out += [f"- 「{p}」行 {', '.join(map(str, l))} ← {', '.join(e)}（草稿）" for p, l, e in cross_draft]
    out.append(''); out.append(f'## 要改的行（{len(flagged)}）')
    for lid in sorted(flagged):
        out.append(f"- {lid} ({byid[lid]['cid']}) {byid[lid]['text']}")
        out += [f'    - {x}' for x in flagged[lid]]
    pathlib.Path(a.out).write_text('\n'.join(out) + '\n', encoding='utf-8')
    if a.json:
        json.dump({'ep': ep, 'lang': lang, 'summary': summary, 'verdict': verdict, 'flagged': {str(k): v for k, v in flagged.items()},
                   'callbacks': callbacks, 'c_flags': c_flags, 'cross': cross, 'cross_rep': cross_rep, 'cross_draft': cross_draft, 'tic_counts': tic_counts, 'repeats': {p: l for p, l in rep.items()}},
                  open(a.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"{ep} {lang}: {'PASS' if summary['pass'] else 'FAIL'}  要改 {len(flagged)} 行；tics {summary['tic_hits']}，集內重複 {summary['repeat_over']}，跨集 {summary['cross']}，（停）短收尾 {summary['pause_short_ratio']:.0%}，句首連接詞 {summary['opener_ratio']:.0%}")
    return 0 if summary['pass'] else 1

# ---------- ingest ----------
def cmd_ingest(a):
    rows = read_lines(a.lines)
    tics, hist = load_pb(a.pb)
    lang, ep = a.lang, a.ep
    rows, _cb = drop_callbacks(rows, lang)
    rules = [t for t in tics['tics'] if t['lang'] in (lang, '*') and t.get('status', 'active') == 'active' and t['cat'] != 'C']
    now = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')
    new = []
    cid_of = {r['lid']: (r['cid'] if str(r.get('idx', '0')) in ('0', '') else f"{r['cid']}#{r['idx']}") for r in rows}
    L = lambda lids: [cid_of[l] for l in lids]
    for t in rules:
        lids = [r['lid'] for r in rows if tic_matches(r['text'], t)]
        if lids:
            new.append({'ep': ep, 'lang': lang, 'cat': t['cat'], 'tier': t['tier'], 'phrase': t['pattern'], 'tic': t['id'], 'lines': L(lids), 'n': len(lids)})
    for p, lids in ngrams_repeated(rows, lang, 2).items():
        if not allowed(p, tics, lang):
            new.append({'ep': ep, 'lang': lang, 'cat': 'REP', 'phrase': p, 'lines': L(lids), 'n': len(lids)})
    for r in rows:
        for full, body in similes(r['text'], lang):
            if not allowed(body, tics, lang):
                new.append({'ep': ep, 'lang': lang, 'cat': 'SIM', 'phrase': body, 'full': full, 'lines': L([r['lid']]), 'n': 1})
    for h in new:
        h['kind'] = a.kind; h['draft'] = bool(a.draft); h['finished_at'] = now; h['ingested'] = now
    kept = [h for h in hist if not (h['ep'] == ep and h['lang'] == lang and h.get('kind', 'main') == a.kind)]
    with open(pathlib.Path(a.pb) / 'history.jsonl', 'w', encoding='utf-8') as f:
        for h in kept + new:
            f.write(json.dumps(h, ensure_ascii=False) + '\n')
    print(f"ingest {ep} {lang} [{a.kind}]: {len(new)} 筆（tics {sum(1 for h in new if h['cat'] in 'ABD')}、重複片段 {sum(1 for h in new if h['cat']=='REP')}、比喻 {sum(1 for h in new if h['cat']=='SIM')}）{'[draft]' if a.draft else '[finished]'}；舊紀錄移除 {len(hist)-len(kept)}")

# ---------- prompt ----------
def cmd_prompt(a):
    rows = read_lines(a.lines)
    tics, hist = load_pb(a.pb)
    rep = json.load(open(a.report, encoding='utf-8'))
    lang, ep = a.lang, a.ep
    tmpl = pathlib.Path(a.template).read_text(encoding='utf-8')
    body = tmpl.split('---')[1] if '---' in tmpl else tmpl
    rules = [t for t in tics['tics'] if t['lang'] in (lang, '*') and t.get('status', 'active') == 'active']
    def show(t):
        if t.get('show'):
            return t['show']
        x = t['pattern']
        if t.get('regex'):
            x = re.sub(r'\\b', '', x)
            x = re.sub(r'\[\^[^\]]*\]\{[^}]*\}', '…', x)
            x = re.sub(r'\(([^()]*)\)', lambda m: '／'.join(m.group(1).split('|')), x)
            x = x.replace('?', '').replace('|', '／')
        return x
    def lim(t):
        q = t.get('quota', 1)
        if t['tier'] == 0: return '永遠不用'
        if t['tier'] == 1: return '句型，每次都改' if q == 0 else f'句型，一集最多 {q} 行'
        if t['tier'] == 2: return f'一集 {q} 次'
        return '最近兩集用過就避開'
    tic_txt = '\n'.join(f"- {show(t)}（{t['cat']}，{lim(t)}）" for t in rules if t['cat'] != 'C')
    rows, cbs = drop_callbacks(rows, lang)
    recent = rep['summary'].get('recent_eps', [])
    hx = [h for h in hist if h['lang'] == lang and h['ep'] in recent and h.get('kind', 'main') == a.kind and (h['cat'] in ('SIM', 'REP') or (h['cat'] == 'B' and h.get('tier') == 3))]
    sims = [f"- {h.get('full') or h['phrase']}（{h['ep']}）" for h in hx if h['cat'] == 'SIM']
    sigs = [f"- {h['phrase']}（{h['ep']}）" for h in hx if h['cat'] == 'B']
    reps = [f"- {h['phrase']}（{h['ep']}）" for h in hx if h['cat'] == 'REP' and len(h['phrase']) >= (5 if lang in CJK else 10)]
    hist_txt = ('比喻（換一個本體）：\n' + ('\n'.join(sims) or '- （無）') + '\n招牌句（換平常講法）：\n' + ('\n'.join(sigs) or '- （無）')
                + '\n前兩集講過不只一次的片段（參考，不必刻意避，但別再加）：\n' + ('\n'.join(reps) or '- （無）'))
    rep_txt = []
    for lid, reasons in sorted(rep['flagged'].items(), key=lambda kv: int(kv[0])):
        rep_txt.append(f"{lid}｜" + '；'.join(reasons))
    rep_txt += [f"（整集）{x}" for x in rep.get('c_flags', [])]
    script = '\n'.join(f"{r['lid']}｜{r['text']}" for r in rows)
    if cbs:
        script += f"\n（另有 {len(cbs)} 行是前面某行的一字不差重播，已略去，會跟著原行一起改。）"
    lname = {'zh': '台灣繁體中文', 'en': '美式英文', 'ja': '日本語', 'de': '德語', 'es': '拉美西班牙語'}[lang]
    if a.note:
        body = body.replace('檢查報告（這一集超標的行與原因）：', '**這一輪的重點：** ' + a.note + '\n\n檢查報告（這一集超標的行與原因）：')
    text = (body.replace('{語言}', lname).replace('{tics 摘要：pattern、quota}', tic_txt)
            .replace('{history 摘錄：phrase、哪一集}', hist_txt).replace('{deai_check 報告}', '\n'.join(rep_txt) or '（無）').replace('{稿}', script))
    pathlib.Path(a.out).write_text(text, encoding='utf-8')
    print(f"prompt → {a.out}（{len(text)} 字；黑名單 {len(rules)} 條、history {len(hx)} 條、要改 {len(rep['flagged'])} 行）")

# ---------- parse ----------
def cmd_parse(a):
    rows = read_lines(a.lines)
    byid = {r['lid']: r for r in rows}
    txt = pathlib.Path(a.reply).read_text(encoding='utf-8')
    edits = {}
    for ln in txt.splitlines():
        ln = ln.strip().lstrip('-* ').strip()
        m = re.match(r'^(\d+)\s*[｜|]\s*(.+)$', ln)
        if not m:
            continue
        lid = int(m.group(1)); rest = m.group(2)
        parts = re.split(r'\s*[｜|]\s*', rest)
        if lid not in byid:
            continue
        new = parts[0].strip(); reason = parts[1].strip() if len(parts) > 1 else ''
        # 「發現的痕跡」區的行也會長得像 lid｜詞｜類別：以長度判斷（改稿要接近原句長度）
        if len(new) < 0.4 * len(byid[lid]['text']) and len(parts) >= 2 and len(parts[-1]) <= 3:
            continue
        # 「98｜「一清二楚」兩次是笑點，保留｜B」這種寫在改稿區的備註也不是改稿
        if len(parts) >= 2 and (parts[-1].strip() in list('ABCDE') or (('保留' in new or '留原句' in new) and len(new) < 0.8 * len(byid[lid]['text']))):
            continue
        edits[lid] = (new, reason)
    out = []
    for r in rows:
        nr = dict(r)
        if r['lid'] in edits:
            nr['text'] = edits[r['lid']][0]; nr['reason'] = edits[r['lid']][1]
        else:
            nr['reason'] = ''
        out.append(nr)
    with open(a.out, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS + ['reason'])
        w.writeheader(); w.writerows(out)
    print(f"parse: 子代理改了 {len(edits)} 行 → {a.out}")

# ---------- verify ----------
def cmd_verify(a):
    orig = read_lines(a.orig)
    flagged = {}
    if a.report:
        rj = json.load(open(a.report, encoding='utf-8'))
        flagged = {int(k): '；'.join(v) for k, v in rj.get('flagged', {}).items()}
        for lid in re.findall(r'行 ([\d, ]+)', ' '.join(rj.get('c_flags', []))):
            for x in lid.split(','):
                x = x.strip()
                if x.isdigit():
                    flagged.setdefault(int(x), '（停）短收尾改成不是俏皮話的接法')
    with open(a.edited, encoding='utf-8', newline='') as f:
        ed = {int(r['lid']): r for r in csv.DictReader(f)}
    lang = a.lang
    pz = PAUSE[lang] if any(PAUSE[lang] in r['text'] for r in orig) else ('(pause)' if lang in CJK else '（停）')
    merged, changes, rejects = [], [], []
    key_text = {strip_pause(r['text'], lang): r['text'] for r in orig}
    for r in orig:
        e = ed.get(r['lid'])
        nr = dict(r)
        if e and e['text'] != r['text']:
            new = e['text']; why = []
            if new.count(pz) != r['text'].count(pz):
                why.append('（停）數量變了')
            else:
                # 位置：在句首／句尾／中間的分類要一樣
                def pos(t):
                    return [('head' if i == 0 else 'tail' if i == len(t.split(pz)) - 2 else 'mid') for i in range(t.count(pz))]
                if pos(new) != pos(r['text']):
                    why.append('（停）位置變了')
            L0 = len(strip_pause(r['text'], lang)); L1 = len(strip_pause(new, lang))
            if lang == 'en':
                L0 = len(strip_pause(r['text'], lang).split()); L1 = len(strip_pause(new, lang).split())
            if L0 and abs(L1 - L0) > max(a.tolerance * L0, 3 if lang in CJK else 2):   # 短句放寬：中日至少 3 字、歐語至少 2 詞
                why.append(f'長度 {L0}→{L1}（±{a.tolerance:.0%} 外）')
            if a.no_longer and L1 > L0:
                why.append(f'變長了 {L0}→{L1}（配音稿不能比原句長）')
            if numbers(new) != numbers(r['text']):
                why.append(f'數字變了 {numbers(r["text"])}→{numbers(new)}')
            if why:
                rejects.append((r['lid'], r['cid'], '；'.join(why), new))
            else:
                nr['text'] = new
                changes.append({'ep': r['ep'], 'cid': r['cid'], 'idx': r['idx'], 'lid': r['lid'], 'old': r['text'], 'new': new,
                                'reason': '；'.join(x for x in [flagged.get(r['lid']), e.get('reason')] if x) or '潤稿（使通順）'})
        merged.append(nr)
    # 回放行（和前面某行一字不差）跟著原行一起改，分鏡重畫時同一句會出現在兩格
    first = {}
    for r0, m in zip(orig, merged):
        key = strip_pause(r0['text'], lang)
        if key in first:
            src = first[key]
            if m['text'] == r0['text'] and src['text'] != key_text[key]:
                m['text'] = src['text']
                changes.append({'ep': r0['ep'], 'cid': r0['cid'], 'idx': r0['idx'], 'lid': r0['lid'], 'old': r0['text'], 'new': src['text'], 'reason': '同句回放行，跟著 ' + str(src['lid']) + ' 改'})
        else:
            first[key] = m
    write_lines(a.out, merged)
    if a.changes:
        with open(a.changes, 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=['ep', 'cid', 'idx', 'lid', 'old', 'new', 'reason'])
            w.writeheader(); w.writerows(changes)
    print(f"verify: 採用 {len(changes)} 行，退回 {len(rejects)} 行 → {a.out}")
    for lid, cid, why, new in rejects:
        print(f"  退回 {lid} ({cid}): {why}")
    if a.rejects:
        with open(a.rejects, 'a', encoding='utf-8', newline='') as f:
            w = csv.writer(f)
            for lid, cid, why, new in rejects:
                w.writerow([lid, cid, why, new])

# ---------- extract ----------
def cmd_extract(a):
    j = json.load(open(a.storyboard, encoding='utf-8'))
    rows = []; lid = 0
    for c in j['cells']:
        if c.get('status') != 'active':
            continue
        for i, t in enumerate(c.get('narration') or []):
            t = str(t).strip()
            if not t:
                continue
            lid += 1
            rows.append({'ep': a.ep, 'cid': c['cid'], 'idx': i, 'lid': lid, 'text': t})
    write_lines(a.out, rows)
    print(f"extract {a.ep}: {lid} 行 / {sum(1 for c in j['cells'] if c.get('status')=='active')} 格 → {a.out}")

def cmd_from_csv(a):
    with open(a.src, encoding='utf-8', newline='') as f:
        src = list(csv.DictReader(f))
    rows = []
    for i, r in enumerate(src, 1):
        t = r[a.text_col].strip()
        if t:
            rows.append({'ep': a.ep, 'cid': r[a.id_col], 'idx': 0, 'lid': i, 'text': t})
    write_lines(a.out, rows)
    print(f"from-csv {a.ep}: {len(rows)} 行 → {a.out}")

LNAME = {'zh': '台灣繁體中文', 'en': '美式英文', 'ja': '日本語', 'de': '德語', 'es': '拉美西班牙語'}

def cmd_fluency_prompt(a):
    """改過的行＋上一行＋下一行，組成通順審稿 prompt（不給黑名單、不給理由）。"""
    orig = read_lines(a.orig); edited = read_lines(a.edited)
    ob = {r['lid']: r['text'] for r in orig}
    groups = []
    for i, r in enumerate(edited):
        if r['text'] == ob.get(r['lid']):
            continue
        prev = edited[i - 1]['text'] if i > 0 else '（本集開頭）'
        nxt = edited[i + 1]['text'] if i + 1 < len(edited) else '（本集結尾）'
        groups.append(f"上一行｜{prev}\n{r['lid']}｜{r['text']}\n下一行｜{nxt}")
    body = pathlib.Path(a.template).read_text(encoding='utf-8').split('---', 1)[1].strip()
    text = body.replace('{語言}', LNAME[a.lang]).replace('{組}', '\n\n'.join(groups) if groups else '（沒有改過的行）')
    pathlib.Path(a.out).write_text(text, encoding='utf-8')
    print(f"fluency-prompt: {len(groups)} 組 → {a.out}")

def cmd_fluency_parse(a):
    """通順審稿回覆：不順的行換成它的改法；「改不順」退回原句（要給 --orig）並列出。"""
    rows = read_lines(a.lines)
    ob = {r['lid']: r['text'] for r in read_lines(a.orig)} if a.orig else {}
    if a.reasons:
        with open(a.reasons, encoding='utf-8', newline='') as fh:
            rs = {int(r['lid']): r.get('reason', '') for r in csv.DictReader(fh)}
        for r in rows:
            r['reason'] = rs.get(r['lid'], '')
    byid = {r['lid']: r for r in rows}
    fixed, reverted, ok = {}, [], 0
    for ln in pathlib.Path(a.reply).read_text(encoding='utf-8').splitlines():
        m = re.match(r'^\s*[-*]?\s*(\d+)\s*[｜|]\s*(.+)$', ln)
        if not m or int(m.group(1)) not in byid:
            continue
        lid = int(m.group(1)); parts = [p.strip() for p in re.split(r'\s*[｜|]\s*', m.group(2))]
        if parts[0] in ('OK', 'ok', '順'):
            ok += 1
        elif parts[0].startswith('改不順'):
            reverted.append((lid, parts[1] if len(parts) > 1 else ''))
        elif len(parts[0]) >= 0.4 * len(byid[lid]['text']):
            fixed[lid] = (parts[0], parts[1] if len(parts) > 1 else '')
    out = []
    for r in rows:
        nr = dict(r); nr['reason'] = r.get('reason', '')
        if r['lid'] in fixed:
            nr['text'] = fixed[r['lid']][0]; nr['reason'] = (nr['reason'] + '；' if nr['reason'] else '') + '通順審稿：' + fixed[r['lid']][1]
        elif ob and any(r['lid'] == x for x, _ in reverted):
            nr['text'] = ob[r['lid']]; nr['reason'] = ''
        out.append(nr)
    with open(a.out, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS + ['reason']); w.writeheader(); w.writerows(out)
    print(f"fluency-parse: 順 {ok}、改 {len(fixed)}、退回原句 {len(reverted)} → {a.out}")
    for lid, why in reverted:
        print(f"  - {lid} 改不順，退回原句：{why}（列給使用者）")

CATS = ['用字', '頻率', '節奏', '通順', '回放']

def classify(reason):
    """改動理由 → 用字／頻率／節奏／通順／回放。程式標的理由優先，其次是編輯自己標的類別。"""
    r = reason or ''
    if '回放行' in r: return '回放'
    if '[E/' in r or '[D/' in r or '書面語' in r: return '用字'
    if '[A/' in r or '[B/' in r or '集內重複' in r or '跨集' in r or '前兩集' in r: return '頻率'
    if '（停）短收尾' in r or '句首連接詞' in r: return '節奏'
    for c in ('用字', '頻率', '節奏', '通順'):
        if re.search(r'(?:^|[；;｜|：:\s])' + c + r'(?:$|[；;｜|\s])', r): return c
    return '通順'

def cmd_report(a):
    """一集的去 AI 腔報告：改前改後、改動分四類逐行列、資料庫作用、待使用者決定。"""
    b = json.load(open(a.before, encoding='utf-8')); f = json.load(open(a.after, encoding='utf-8'))
    changes = {}
    for p in a.changes:
        with open(p, encoding='utf-8', newline='') as fh:
            for r in csv.DictReader(fh):
                lid = int(r['lid'])
                if lid in changes:
                    changes[lid]['new'] = r['new']; changes[lid]['reason'] += ('' if r['reason'] in changes[lid]['reason'] else '；' + r['reason'])
                else:
                    changes[lid] = dict(r)
    # 回放行（old 和前面某個改動的 old 一字不差）歸「回放」，理由跟著原行
    seen = {}
    for lid in sorted(changes, key=int):
        c = changes[lid]; k = c['old']
        if k in seen:
            c['reason'] = f"同句回放行，跟著 {seen[k]} 改"
        else:
            seen[k] = lid
    for c in changes.values():
        c['cat'] = classify(c['reason'])
    # 改回原句的（第二輪退回）不算改動
    changes = {k: v for k, v in changes.items() if v['old'] != v['new']}
    reverted = []
    if a.fluency:
        for p in a.fluency:
            for ln in pathlib.Path(p).read_text(encoding='utf-8').splitlines():
                m = re.match(r'^\s*[-*]?\s*(\d+)\s*[｜|]\s*改不順\s*[｜|]?\s*(.*)$', ln)
                if m: reverted.append((int(m.group(1)), m.group(2)))
    S0, S1 = b['summary'], f['summary']
    def e_hits(j): return sum(c['total'] for c in j.get('tic_counts', []) if c['cat'] == 'E')
    def ab_hits(j): return sum(c['total'] for c in j.get('tic_counts', []) if c['cat'] in ('A', 'B'))
    L = [f"# {a.ep} {LNAME[a.lang]} 去 AI 腔報告（{datetime.date.today()}）", '',
         '## 1. 改前 → 改後', '',
         '| 項目 | 改前 | 改後 | 說明 |', '|---|---|---|---|',
         f"| 行數 | {S0['lines']} | {S1['lines']} | 回放行 {S0['callbacks']} 不計 |",
         f"| AI 句型（E）命中行 | {e_hits(b)} | {e_hits(f)} | 不管用幾次都要改（有額度的句型例外） |",
         f"| 口頭禪／招牌說法（A、B）命中行 | {ab_hits(b)} | {ab_hits(f)} | 本身可以用，只是不能用太多；參考值 |",
         f"| 超過額度、必須改的行 | {S0['tic_over']} | {S1['tic_over']} | 硬門檻 = 0 |",
         f"| 集內重複片段（≥3 次） | {S0['repeat_over']} | {S1['repeat_over']} | 硬門檻 = 0 |",
         f"| 跨集撞到（最近做完的兩集：{', '.join(S0.get('recent_eps') or []) or '無'}） | {S0['cross']} | {S1['cross']} | 硬門檻 = 0 |",
         f"| 草稿撞到（{', '.join(S0.get('draft_eps') or []) or '無'}） | {S0['cross_draft']} | {S1['cross_draft']} | 只提醒 |",
         f"| （停）短收尾比例 | {S0['pause_short_ratio']:.0%} | {S1['pause_short_ratio']:.0%} | 門檻 ≤60% |",
         f"| 句首連接詞比例 | {S0['opener_ratio']:.0%} | {S1['opener_ratio']:.0%} | 門檻 ≤10%（中文不算） |",
         f"| 結果 | {'PASS' if S0['pass'] else 'FAIL'} | {'PASS' if S1['pass'] else 'FAIL'} | |", '',
         '## 2. 改了幾行、為什麼', '',
         '| 類別 | 行數 | 意思 |', '|---|---|---|']
    desc = {'用字': 'AI 用字／句型：不管用幾次都要改（不是而是、這意味著、說到底、金句收尾、替觀眾講情緒、機器字、書面語）',
            '頻率': '頻率太高：這個說法本身沒錯，但這集用超過額度、同一片段用了三次以上、或最近兩集用過',
            '節奏': '節奏：（停）後面老是接俏皮話、句首老是連接詞',
            '通順': '通順：純潤稿，念起來拗口、贅字、主詞不清',
            '回放': '回放行：和前面某行一字不差的重播，跟著原行改'}
    for c in CATS:
        n = sum(1 for v in changes.values() if v['cat'] == c)
        L.append(f"| {c} | {n} | {desc[c]} |")
    L.append(f"| 合計 | {len(changes)} | |")
    sec = 3
    for c in CATS:
        items = [v for v in sorted(changes.values(), key=lambda v: int(v['lid'])) if v['cat'] == c]
        if not items: continue
        L += ['', f'## {sec}. {c}（{len(items)} 行）', '']
        for v in items:
            L += [f"- **{v['lid']}**（{v['cid']}）{v['reason']}", f"  - 原：{v['old']}", f"  - 改：{v['new']}"]
        sec += 1
    L += ['', f'## {sec}. 資料庫發揮了什麼作用', '']
    cross = b.get('cross', [])
    L.append(f"- 跨集比對對象（最近做完的兩集）：{', '.join(S0.get('recent_eps') or []) or '無'}；草稿：{', '.join(S0.get('draft_eps') or []) or '無'}")
    L.append(f"- 因為前兩集用過而要改的：{len(cross)} 行" + ('' if not cross else '：'))
    def fmt(x):
        if isinstance(x, (list, tuple)) and len(x) >= 3:
            return f"「{x[0]}」行 {', '.join(map(str, x[1]))} ← {', '.join(x[2])} 用過"
        return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    for x in cross:
        L.append(f"  - {fmt(x)}")
    cd = b.get('cross_draft', [])
    L.append(f"- 和草稿撞到（只提醒，不改）：{len(cd)} 行" + ('' if not cd else '：'))
    for x in cd:
        L.append(f"  - {fmt(x)}")
    over = {p: l for p, l in b.get('repeats', {}).items() if len(l) >= 3}
    L.append(f"- 集內重複三次以上、靠資料庫的計次抓到的片段：{len(over)} 個" + ('' if not over else '：'))
    for p, l in over.items():
        L.append(f"  - 「{p}」行 {', '.join(map(str, l))}")
    quota_over = [c for c in b.get('tic_counts', []) if c['cat'] in ('A', 'B') and c['total'] > c['quota']]
    L.append(f"- 口頭禪超過額度、靠計次抓到的：{len(quota_over)} 種" + ('' if not quota_over else '：'))
    for c in quota_over:
        L.append(f"  - 「{c['pattern']}」{c['total']} 行（額度 {c['quota']}）行 {', '.join(map(str, c['lids']))}")
    sec += 1
    L += ['', f'## {sec}. 退回、待使用者決定', '']
    n_items = 0
    for lid, why in reverted:
        L.append(f"- {lid}：通順審稿也改不順，退回原句（{why}）"); n_items += 1
    for p in (a.rejects or []):
        if os.path.exists(p):
            for row in csv.reader(open(p, encoding='utf-8', newline='')):
                if len(row) >= 4:
                    L.append(f"- {row[0]}（{row[1]}）編輯的改法不合規則，退回原句：{row[2]}。編輯想改成：{row[3]}"); n_items += 1
    if not n_items:
        L.append('- （無）')
    pathlib.Path(a.out).write_text('\n'.join(L) + '\n', encoding='utf-8')
    cnt = {c: sum(1 for v in changes.values() if v['cat'] == c) for c in CATS}
    print(f"report {a.ep} {a.lang}: 改 {len(changes)} 行 {cnt} → {a.out}")

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('extract-storyboard'); p.add_argument('storyboard'); p.add_argument('--ep', required=True); p.add_argument('-o', '--out', required=True); p.set_defaults(f=cmd_extract)
    p = sp.add_parser('from-csv'); p.add_argument('src'); p.add_argument('--ep', required=True); p.add_argument('--id-col', default='cid'); p.add_argument('--text-col', default='text'); p.add_argument('-o', '--out', required=True); p.set_defaults(f=cmd_from_csv)
    p = sp.add_parser('check'); p.add_argument('lines'); p.add_argument('--lang', required=True); p.add_argument('--ep', required=True); p.add_argument('--pb', required=True); p.add_argument('--kind', default='main', help='main＝中文稿／英文配音稿／字幕；fit＝國際版（中文長度）配音稿'); p.add_argument('-o', '--out', required=True); p.add_argument('--json'); p.set_defaults(f=cmd_check)
    p = sp.add_parser('ingest'); p.add_argument('lines'); p.add_argument('--lang', required=True); p.add_argument('--ep', required=True); p.add_argument('--pb', required=True); p.add_argument('--kind', default='main', help='main＝中文稿／英文配音稿／字幕；fit＝國際版（中文長度）配音稿'); p.add_argument('--draft', action='store_true'); p.set_defaults(f=cmd_ingest)
    p = sp.add_parser('prompt'); p.add_argument('lines'); p.add_argument('--lang', required=True); p.add_argument('--ep', required=True); p.add_argument('--pb', required=True); p.add_argument('--kind', default='main', help='main＝中文稿／英文配音稿／字幕；fit＝國際版（中文長度）配音稿'); p.add_argument('--report', required=True); p.add_argument('--template', required=True); p.add_argument('--note'); p.add_argument('-o', '--out', required=True); p.set_defaults(f=cmd_prompt)
    p = sp.add_parser('parse'); p.add_argument('reply'); p.add_argument('--lines', required=True); p.add_argument('-o', '--out', required=True); p.set_defaults(f=cmd_parse)
    p = sp.add_parser('verify'); p.add_argument('orig'); p.add_argument('edited'); p.add_argument('--lang', required=True); p.add_argument('-o', '--out', required=True); p.add_argument('--changes'); p.add_argument('--report'); p.add_argument('--tolerance', type=float, default=0.15); p.add_argument('--no-longer', action='store_true', help='配音稿：改後不得比原句長'); p.add_argument('--rejects', help='退回的行附加寫到這個 CSV（lid,cid,why,new）'); p.set_defaults(f=cmd_verify)
    p = sp.add_parser('fluency-prompt'); p.add_argument('orig'); p.add_argument('edited'); p.add_argument('--lang', required=True); p.add_argument('--template', required=True); p.add_argument('-o', '--out', required=True); p.set_defaults(f=cmd_fluency_prompt)
    p = sp.add_parser('fluency-parse'); p.add_argument('reply'); p.add_argument('--lines', required=True, help='verify 出來的稿（有改過的行）'); p.add_argument('--orig', help='原稿；「改不順」的行退回這裡的原句'); p.add_argument('--reasons', help='parse 出來的 edited CSV，把編輯標的類別帶回來'); p.add_argument('-o', '--out', required=True); p.set_defaults(f=cmd_fluency_parse)
    p = sp.add_parser('report'); p.add_argument('--ep', required=True); p.add_argument('--lang', required=True); p.add_argument('--before', required=True, help='改前 check JSON'); p.add_argument('--after', required=True, help='最後一次 check JSON'); p.add_argument('--changes', nargs='+', required=True, help='各輪 changes CSV，依序'); p.add_argument('--fluency', nargs='*', help='通順審稿回覆檔（抓「改不順」）'); p.add_argument('--rejects', nargs='*', help='verify --rejects 寫出的 CSV'); p.add_argument('-o', '--out', required=True); p.set_defaults(f=cmd_report)
    a = ap.parse_args()
    rc = a.f(a)
    sys.exit(rc or 0)

if __name__ == '__main__':
    main()
