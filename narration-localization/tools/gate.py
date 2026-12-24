#!/usr/bin/env python3
"""Delivery gate: one program that checks the WHOLE process was done, not just the file structure.

    python3 gate.py <EpisodeDir> [--json]

Reads <EP>/localization_output/delivery.json (dest, storyboard, locales, fps, ratio).
Re-runs the structural validators itself (never trusts an old report), then checks process evidence:
independent review of every line and cue, native-ear pass recorded and decided, cell map current,
snapshot current, no fabricated timing. Writes localization_output/gate_report.md (Chinese) and exits
0 only if every check is PASS (SKIP is allowed only where the config leaves a step out).
deliver.py refuses to copy anything unless this passes. Stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loc_common import OUTPUT_DIRNAME, load_dialogue, load_json, read_csv  # noqa: E402

TOOLS = Path(__file__).resolve().parent
FIXED_RE = re.compile(r"REV\d|NATIVE-PASS")


class Gate:
    def __init__(self, ep: Path):
        self.ep = ep
        self.out = ep / OUTPUT_DIRNAME
        self.results: list[tuple[str, str, str, str]] = []  # (id, name_zh, status, detail)
        self.cfg: dict = {}

    def add(self, gid: str, name: str, ok, detail: str = ""):
        status = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
        self.results.append((gid, name, status, detail))

    def run_tool(self, name: str, *args: str) -> tuple[int, str]:
        r = subprocess.run([sys.executable, str(TOOLS / name), str(self.ep), *args], capture_output=True, text=True)
        return r.returncode, (r.stdout + r.stderr)

    # ---- checks -------------------------------------------------------------------------
    def g1_config(self):
        p = self.out / "delivery.json"
        if not p.exists():
            self.add("G1", "交付設定 delivery.json", False, f"缺 {p}（照 templates/delivery.json 建立）")
            return False
        self.cfg = load_json(p)
        missing = [k for k in ("dest", "locales") if not self.cfg.get(k)]
        self.add("G1", "交付設定 delivery.json", not missing,
                 f"dest={self.cfg.get('dest')}, locales={self.cfg.get('locales')}" + (f"；缺 {missing}" if missing else ""))
        return not missing

    def g2_english_complete(self):
        try:
            rows, _ = load_dialogue(self.ep)
        except SystemExit as e:
            self.add("G2", "英文稿齊全", False, str(e))
            return
        want = sum(1 for r in rows if r.get("source_zh", "").strip())
        p = self.out / "narration_en.csv"
        if not p.exists():
            self.add("G2", "英文稿齊全", False, "缺 narration_en.csv")
            return
        en = [r for r in read_csv(p) if r.get("source_zh", "").strip()]
        empty = [r["line_id"] for r in en if not r.get("target_en_us", "").strip()]
        self.add("G2", "英文稿齊全", len(en) == want and not empty,
                 f"中文 {want} 行，英文 {len(en)} 行" + (f"；空白：{empty}" if empty else ""))

    def g3_english_validate(self):
        ratio = str(self.cfg.get("ratio", 0))
        code, log = self.run_tool("validate_localization.py", "--ratio", ratio)
        m = re.search(r"\*\*(PASS|FAIL)\*\* — (\d+) errors, (\d+) warnings", log) or re.search(r"(\d+) errors?, (\d+) warnings?", log)
        self.add("G3", "英文結構驗證（validate_localization.py）", code == 0,
                 (m.group(0) if m else log.strip()[-200:]))

    def g4_english_reviewed(self):
        work = self.out / "work"
        problems = []
        n = 0
        for f in sorted(work.glob("batch_*.result.json")):
            for ln in load_json(f).get("lines", []):
                n += 1
                rv = ln.get("review") or {}
                if rv.get("status") != "PASS":
                    problems.append(f"{ln['line_id']} status={rv.get('status')}")
                elif not rv.get("reviewer"):
                    problems.append(f"{ln['line_id']} 沒有記錄審查者")
                elif "edited:" in ln.get("change_reason", "") and int(rv.get("rounds", 0)) < 2:
                    problems.append(f"{ln['line_id']} 改過但只審了 {rv.get('rounds')} 輪")
        self.add("G4", "每句英文都經過獨立審查並 PASS", not problems,
                 f"{n} 行" + (f"；問題 {len(problems)}：{problems[:8]}" if problems else ""))

    def native(self, gid: str, target: str, label: str):
        fp = self.out / "native_pass" / target / "findings.json"
        if not fp.exists():
            self.add(gid, label, False, f"沒有 native_pass/{target}/findings.json（native_pass.py prepare/record/decide）")
            return
        d = load_json(fp)
        fs = d.get("findings", [])
        und = [f["id"] for f in fs if not f.get("decision")]
        pend = [f["id"] for f in fs if f.get("decision") == "accept" and not f.get("applied")]
        ok = d.get("status") == "done" and not und and not pend
        self.add(gid, label, ok, f"{len(fs)} 則建議，採用 {sum(f.get('decision')=='accept' for f in fs)}，"
                 f"不採用 {sum(f.get('decision')=='reject' for f in fs)}，決定者 {d.get('decided_by','?')}"
                 + (f"；未決定 {und}" if und else "") + (f"；未套用 {pend}" if pend else ""))

    def g6_subtitle_files(self):
        locs = self.cfg.get("locales", [])
        problems = []
        for loc in locs:
            if not (self.out / "subtitles/drafts" / f"{loc}_draft.csv").exists():
                problems.append(f"{loc}: 缺 drafts/{loc}_draft.csv")
            parts = sorted((self.out / "subtitles/work" / loc).glob("part_*.json"))
            if not parts:
                problems.append(f"{loc}: 沒有 work/{loc}/part_*.json")
            for p in parts:
                d = load_json(p)
                stale = [c["cue_id"] for c in d.get("cues", []) if c.get("stale")] + \
                        [l["line_id"] for l in d.get("lines", []) if l.get("stale")]
                if stale:
                    problems.append(f"{loc}/{p.name}: stale {stale[:5]}")
            if not (self.out / "subtitles/subtitle_rules" / f"{loc}.json").exists():
                problems.append(f"{loc}: 缺 subtitle_rules/{loc}.json")
        self.add("G6", "字幕語言齊全（設定的每個語言都有草稿、無 stale）", not problems,
                 f"{', '.join(locs)}" + (f"；{problems}" if problems else ""))

    def g7_subtitle_validate(self):
        locs = self.cfg.get("locales", [])
        args = ["--locales", *locs]
        master = self.out / "subtitles/subtitle_master.json"
        timed = False
        if master.exists():
            st = {m.get("timing_status") for m in load_json(master).get("lines", [])}
            timed = st <= {"VERIFIED", "ESTIMATED"} and bool(st)
        if timed and self.cfg.get("fps"):
            args += ["--fps", str(self.cfg["fps"])]
            if self.cfg.get("video_ms"):
                args += ["--video-ms", str(self.cfg["video_ms"])]
        code, log = self.run_tool("validate_subtitles.py", *args)
        m = re.search(r"\*\*(PASS|FAIL)\*\* — (\d+) errors, (\d+) warnings", log)
        self.add("G7", "字幕結構驗證（validate_subtitles.py）", code == 0,
                 (m.group(0) if m else log.strip()[-200:]) + ("（含時間軸檢查）" if timed else "（文字草稿，時間 PENDING）"))

    def g8_subtitle_reviewed(self):
        locs = self.cfg.get("locales", [])
        rv = self.out / "subtitles/subtitle_review.csv"
        if not rv.exists():
            self.add("G8", "每則字幕都審過", False, "缺 subtitle_review.csv（先跑 assemble_subtitles.py）")
            return
        cues = {}
        for loc in locs:
            for p in sorted((self.out / "subtitles/work" / loc).glob("part_*.json")):
                for c in load_json(p).get("cues", []):
                    cues[(loc, c["cue_id"])] = c
        problems, n, born = [], 0, 0
        for r in read_csv(rv):
            if r["locale"] not in locs:
                continue
            n += 1
            st = r.get("status") or r.get("review_status")
            if st == "PASS":
                continue
            c = cues.get((r["locale"], r["cue_id"]))
            if st in ("REVISE", "FAIL") and c and FIXED_RE.search(c.get("condensation", "")):
                continue  # reviewed, then fixed (marker REVn / NATIVE-PASS)
            if st == "NOT_REVIEWED" and c and re.search(r"REV\d", c.get("condensation", "")):
                born += 1  # cue created by adopting a reviewer's fix (e.g. a split); the reviewer asked for it
                continue
            problems.append(f"{r['locale']} {r['cue_id']} {st}")
        self.add("G8", "每則字幕都審過（PASS，或 REVISE 後已修正並標記）", not problems,
                 f"{n} 則" + (f"；審查者要求新增的 cue {born} 則" if born else "")
                 + (f"；問題 {len(problems)}：{problems[:8]}" if problems else ""))

    def g10_cells(self):
        sb = self.cfg.get("storyboard")
        if not sb:
            self.add("G10", "格子對照（每格一段英文）", "SKIP", "delivery.json 沒有 storyboard，略過")
            return
        if not Path(sb).exists():
            self.add("G10", "格子對照（每格一段英文）", False, f"storyboard 不存在：{sb}")
            return
        code, log = self.run_tool("cell_map.py", "--storyboard", sb, "--check")
        self.add("G10", "格子對照（每格一段英文）", code == 0, log.strip().splitlines()[-1][:200] if log.strip() else "")

    def g11_snapshot(self):
        rev = self.out / "revisions"
        snaps = sorted([p for p in rev.glob("*/snapshot.json")], key=lambda p: p.stat().st_mtime) if rev.exists() else []
        if not snaps:
            self.add("G11", "版本快照是最新的", False, "沒有快照（revision.py snapshot）")
            return
        snap = load_json(snaps[-1])
        cur_en = {r["line_id"]: r.get("target_en_us", "") for r in read_csv(self.out / "narration_en.csv")}
        diff_en = [l["line_id"] for l in snap["lines"] if (l.get("target_en_us") or "") != cur_en.get(l["line_id"], "")]
        diff_sub = []
        for loc in self.cfg.get("locales", []):
            cur = {}
            for p in sorted((self.out / "subtitles/work" / loc).glob("part_*.json")):
                for c in load_json(p).get("cues", []):
                    cur[c["cue_id"]] = c["text"]
            old = {c["cue_id"]: c["text"] for c in snap.get("subtitles", {}).get(loc, [])}
            if cur != old:
                diff_sub.append(f"{loc}({sum(1 for k in set(cur)|set(old) if cur.get(k)!=old.get(k))} cues)")
        ok = not diff_en and not diff_sub
        self.add("G11", "版本快照是最新的", ok,
                 f"最新快照 {snaps[-1].parent.name}（{snap.get('date')}）" +
                 (f"；英文不同 {diff_en[:6]}" if diff_en else "") + (f"；字幕不同 {diff_sub}" if diff_sub else "") +
                 ("" if ok else "；交付前重新 snapshot"))

    def g12_no_fake_timing(self):
        master = self.out / "subtitles/subtitle_master.json"
        if not master.exists():
            self.add("G12", "沒有假造的時間軸", False, "缺 subtitle_master.json")
            return
        st = {m.get("timing_status") for m in load_json(master).get("lines", [])}
        subs = list((self.out / "subtitles").glob("*.srt")) + list((self.out / "subtitles").glob("*.vtt"))
        bad = [p.name for p in subs if "PENDING" in st] + \
              [p.name for p in subs if "ESTIMATED" in st and ".ESTIMATED." not in p.name]
        self.add("G12", "沒有假造的時間軸", not bad,
                 f"timing_status={sorted(x or 'None' for x in st)}；字幕檔 {len(subs)}" + (f"；不該存在：{bad}" if bad else ""))

    def g13_handoff(self):
        hd = self.out / "handoff"
        files = self.cfg.get("handoff_files", ["README.md"])
        missing = [f for f in files if not (hd / f).exists()]
        if missing:
            self.add("G13", "交接說明（handoff/）", False, f"缺 {missing}（來源檔放在 localization_output/handoff/）")
            return
        rev = self.out / "revisions"
        snaps = sorted([p for p in rev.glob("*/snapshot.json")], key=lambda p: p.stat().st_mtime) if rev.exists() else []
        label = snaps[-1].parent.name if snaps else ""
        txt = (hd / files[0]).read_text(encoding="utf-8")
        ok = bool(label) and label in txt
        self.add("G13", "交接說明（handoff/）", ok,
                 f"{files}；README 提到最新快照 {label!r}：{'是' if ok else '否（請在 README 寫明這次交付的版本）'}")

    # ---- run -------------------------------------------------------------------------------
    def run(self) -> bool:
        if self.g1_config():
            self.g2_english_complete()
            self.g3_english_validate()
            self.g4_english_reviewed()
            self.native("G5", "en-US-dub", "英文母語語感檢查（已記錄、已決定、已套用）")
            self.g6_subtitle_files()
            self.g7_subtitle_validate()
            self.g8_subtitle_reviewed()
            for i, loc in enumerate(self.cfg.get("locales", [])):
                self.native(f"G9.{i + 1}", loc, f"{loc} 母語語感檢查（已記錄、已決定、已套用）")
            self.g10_cells()
            self.g11_snapshot()
            self.g12_no_fake_timing()
            self.g13_handoff()
        ok = all(s in ("PASS", "SKIP") for _, _, s, _ in self.results)
        self.write_report(ok)
        return ok

    def write_report(self, ok: bool):
        lines = [f"# 交付關卡報告：{self.ep.name}", "", f"- 日期：{date.today().isoformat()}",
                 f"- 結果：**{'全部通過' if ok else '未通過'}**（{sum(s=='PASS' for *_, s, _ in self.results)} PASS / "
                 f"{sum(s=='FAIL' for *_, s, _ in self.results)} FAIL / {sum(s=='SKIP' for *_, s, _ in self.results)} SKIP）",
                 "", "| # | 檢查 | 結果 | 說明 |", "|---|---|---|---|"]
        for gid, name, st, detail in self.results:
            icon = {"PASS": "✅", "FAIL": "❌", "SKIP": "⏭"}[st]
            lines.append(f"| {gid} | {name} | {icon} {st} | {detail.replace('|', '／')} |")
        lines += ["", "> 這份報告由 gate.py 產生：驗證程式是重新執行的，不是讀舊報告。",
                  "> AI 審查與 AI 母語檢查不等於母語人士審查；母語人士的意見仍應另外徵求。"]
        (self.out / "gate_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode", type=Path)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    g = Gate(a.episode.resolve())
    ok = g.run()
    if a.json:
        print(json.dumps({"ok": ok, "results": g.results}, ensure_ascii=False, indent=1))
    else:
        for gid, name, st, detail in g.results:
            print(f"{st:4} {gid:5} {name} — {detail}")
        print(f"\nGATE {'PASS' if ok else 'FAIL'} — report: {g.out / 'gate_report.md'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
