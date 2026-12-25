#!/usr/bin/env python3
"""stickman polish_v2 交換格式 ⇄ deai_check 的 lines.csv。

stickman 格式：ep,id,格子,原句,改句,理由,放行（UTF-8 有 BOM；id = cid#idx；一列一句）。
  to-lines   <EPx_旁白.csv> --ep EP1 -o lines.csv        原句 → lines.csv（cid 用整個 id，idx 0，lid 依序）
  from-lines <EPx_旁白.csv> --changes changes.csv [...] -o 收回/EPx_旁白.csv
             前四欄照抄；有改的列填「改句」「理由」；沒改的空著；「放行」永遠空著。列數、順序不變。
"""
import argparse, csv, sys, pathlib

COLS = ['ep', 'id', '格子', '原句', '改句', '理由', '放行']

def read_sm(p):
    with open(p, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    missing = [c for c in COLS if c not in rows[0]]
    if missing:
        sys.exit(f'缺欄位 {missing}')
    return rows

def cmd_to_lines(a):
    rows = read_sm(a.src)
    with open(a.out, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f); w.writerow(['ep', 'cid', 'idx', 'lid', 'text'])
        for i, r in enumerate(rows, 1):
            w.writerow([a.ep or r['ep'], r['id'], 0, i, r['原句']])
    print(f'to-lines: {len(rows)} 句 → {a.out}')

import re
def humanize(r):
    """把程式標的理由改成人話：[A/tier2] 「這時候，?你」本集第 2 行（quota 1） → 口頭禪「這時候，你」這集第 2 次（一集只用 1 次）"""
    r = re.sub(r'\[A/tier\d\] ', '口頭禪', r)
    r = re.sub(r'\[B/tier\d\] ', '招牌說法', r)
    r = re.sub(r'\[E/tier\d\] ', 'AI 句型', r)
    r = re.sub(r'\[D/tier\d\] ', '機器字', r)
    r = re.sub(r'\[tier3/跨集\] ', '跨集：', r)
    r = re.sub(r'\[B/集內重複\] ', '集內重複：', r)
    r = r.replace('本集第', '這集第').replace(' 行（quota ', ' 次（一集只用 ').replace('（quota ', '（一集只用 ')
    def pat(m):
        x = m.group(1)
        x = re.sub(r'\[\^[^\]]*\]\{[^}]*\}', '…', x)
        x = re.sub(r'\(([^()]*)\)', lambda mm: '／'.join(mm.group(1).split('|')), x)
        return '「' + x.replace('?', '').replace('|', '／') + '」'
    r = re.sub(r'「([^」]*)」', pat, r)
    r = r.replace('（停）短收尾改成不是俏皮話的接法', '（停）後面改接動作或事實，不要每次都是俏皮話')
    r = r.replace('潤稿（使通順）', '潤稿')
    seen = []
    for seg in r.split('；'):
        if seg and seg not in seen: seen.append(seg)
    return '；'.join(seen)

def cmd_from_lines(a):
    rows = read_sm(a.src)
    ch = {}
    for p in a.changes:
        with open(p, encoding='utf-8', newline='') as f:
            for r in csv.DictReader(f):
                key = r['cid']
                if key in ch:
                    ch[key]['new'] = r['new']
                    if r['reason'] not in ch[key]['reason']:
                        ch[key]['reason'] += '；' + r['reason']
                else:
                    ch[key] = dict(r)
    n = 0; bad = []
    out = []
    for r in rows:
        o = {c: r.get(c, '') for c in COLS}
        o['改句'] = ''; o['理由'] = ''; o['放行'] = ''
        c = ch.get(r['id'])
        if c and c['new'] != c['old']:
            if c['old'] != r['原句']:
                bad.append(r['id'])
            else:
                o['改句'] = c['new']; o['理由'] = humanize(c['reason']); n += 1
        out.append(o)
    pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(out)
    print(f'from-lines: {len(out)} 列，填了 {n} 句改句 → {a.out}')
    if bad:
        print(f'  原句對不上、沒填：{bad}')
        return 1

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('to-lines'); p.add_argument('src'); p.add_argument('--ep'); p.add_argument('-o', '--out', required=True); p.set_defaults(f=cmd_to_lines)
    p = sp.add_parser('from-lines'); p.add_argument('src'); p.add_argument('--changes', nargs='+', required=True); p.add_argument('-o', '--out', required=True); p.set_defaults(f=cmd_from_lines)
    a = ap.parse_args(); sys.exit(a.f(a) or 0)

if __name__ == '__main__':
    main()
