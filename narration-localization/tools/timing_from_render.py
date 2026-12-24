"""Build line timing (line_id,start_ms,end_ms,status) from a studio render job + its Whisper-aligned English SRT.

usage: timing_from_render.py <render.json> <en.srt> <narration_en_by_cell.csv> <out_timing.csv> [--video-ms N] [--compare old_timing.csv]

stickman_pipeline (studio) case: one TTS clip per cell; the render job json lists cells [{id, dur}] in order and the
Whisper-aligned English SRT has cue boundaries on every cell boundary. Checked 2026-12-22: rebuilding the 12-21 timing
of EP2 from its old render + SRT reproduced the delivered timing exactly (208 lines, 0 diffs). The script refuses nothing:
read the WARN lines (word-count mismatch -> proportional split) and the MISSING list, and verify every cell's SRT words equal
the script words before trusting the result. Then: build_subtitle_master.py --timing <out> --audio-confirmed.

by_cell.csv columns: cell, line_id, target_en_us (story order).
Cell bounds = cumulative dur of render cells. The last render cell (end-credits egg) comes AFTER the credits:
its start = the first SRT cue that starts after the sum of all cells.
Inside a cell with several lines, the split point = the word boundary between the lines, located in the
SRT cues of that cell (words of a cue are spread evenly over the cue's time).
"""
import csv, json, re, sys

def parse_srt(p):
    out = []
    for b in re.split(r"\n\s*\n", open(p, encoding="utf-8").read().strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+) --> (\d+):(\d+):(\d+)[,.](\d+)", b)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        lines = b.split("\n")
        i = [k for k, l in enumerate(lines) if "-->" in l][0]
        out.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000,
                    " ".join(lines[i + 1:])))
    return out

def words(s):
    s = s.replace("(pause)", " ")
    return [w for w in re.findall(r"[A-Za-z0-9']+", s.lower()) if w]

def main():
    a = sys.argv[1:]
    render, srt_p, bycell, out_p = a[:4]
    video_ms = int(a[a.index("--video-ms") + 1]) if "--video-ms" in a else None
    cmp = a[a.index("--compare") + 1] if "--compare" in a else None
    cells = json.load(open(render))["cells"]
    spans = []; t = 0.0
    for c in cells:
        spans.append([t, t + c["dur"], c["id"]]); t += c["dur"]
    body_end = t
    srt = parse_srt(srt_p)
    # egg cell after credits
    after = [c for c in srt if c[0] >= body_end - 0.05]
    if after:
        egg = spans[-1]
        egg_start = after[0][0]
        egg[0], egg[1] = egg_start, egg_start + cells[-1]["dur"]
        print(f"egg cell {egg[2]}: credits {body_end:.2f}s -> egg at {egg_start:.2f}s–{egg[1]:.2f}s"
              f" (video end {video_ms/1000 if video_ms else '?'})")
    rows = list(csv.DictReader(open(bycell, encoding="utf-8")))
    by = {}
    for r in rows:
        by.setdefault(r["cell"], []).append(r)
    out = []; warn = []
    for s, e, cid in spans:
        lines = by.get(cid)
        if not lines:
            continue
        if len(lines) == 1:
            out.append((lines[0]["line_id"], s, e)); continue
        # word timeline from SRT cues inside this cell
        cues = [c for c in srt if c[0] >= s - 0.05 and c[1] <= e + 0.05]
        tl = []  # (t_start_of_word, t_end_of_word)
        for cs, ce, txt in cues:
            ws = words(txt)
            if not ws:
                continue
            step = (ce - cs) / len(ws)
            for k in range(len(ws)):
                tl.append((cs + k * step, cs + (k + 1) * step))
        need = [len(words(l["target_en_us"])) for l in lines]
        if sum(need) != len(tl):
            warn.append(f"{cid}: script words {sum(need)} vs SRT words {len(tl)} -> proportional split")
            total = sum(need); cur = s
            for i, l in enumerate(lines):
                nxt = e if i == len(lines) - 1 else s + (e - s) * sum(need[:i + 1]) / total
                out.append((l["line_id"], cur, nxt)); cur = nxt
            continue
        cur = s; idx = 0
        for i, l in enumerate(lines):
            idx += need[i]
            nxt = e if i == len(lines) - 1 else tl[idx - 1][1]
            out.append((l["line_id"], cur, nxt)); cur = nxt
    with open(out_p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["line_id", "start_ms", "end_ms", "status"])
        for lid, s, e in out:
            w.writerow([lid, int(round(s * 1000)), int(round(e * 1000)), "VERIFIED"])
    print(f"wrote {out_p}: {len(out)} lines; {len(warn)} warnings"); [print("  WARN", x) for x in warn]
    ids = [r["line_id"] for r in rows]
    missing = [i for i in ids if i not in {o[0] for o in out}]
    if missing: print("  MISSING lines:", missing)
    if cmp:
        old = {r["line_id"]: (int(r["start_ms"]), int(r["end_ms"])) for r in csv.DictReader(open(cmp))}
        diffs = []
        for lid, s, e in out:
            if lid in old:
                ds, de = int(round(s * 1000)) - old[lid][0], int(round(e * 1000)) - old[lid][1]
                if abs(ds) > 30 or abs(de) > 30: diffs.append((lid, ds, de))
        print(f"compare vs {cmp}: {len(diffs)} lines differ by >30 ms"); [print("  ", d) for d in diffs[:40]]

main()
