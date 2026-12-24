#!/usr/bin/env python3
"""Deliver: run the gate, and only if it passes copy the deliverables to the production project.

    python3 deliver.py <EpisodeDir> [--dry-run] [--label v2]

Reads <EP>/localization_output/delivery.json (dest, locales, handoff_files).
Never deletes anything at dest; only copies/overwrites the files it owns. Writes DELIVERY.md at dest
(date, snapshot label, gate summary, sha256 of every file) and a copy under localization_output/deliveries/.
The Claude Code hook guard_delivery.py blocks every other way of writing into the delivery folder.
Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate import Gate  # noqa: E402
from loc_common import OUTPUT_DIRNAME, load_json  # noqa: E402

TOP = ["narration_en.csv", "narration_en.txt", "narration_en_by_cell.csv", "localization_review.csv",
       "glossary.csv", "validation_report.md", "episode_style_sheet.md", "gate_report.md", "cell_map_report.md"]
SUB = ["subtitle_master.json", "subtitle_master.csv", "subtitle_review.csv", "subtitle_manifest.json",
       "glossary_subtitles.csv", "subtitle_validation_report.md"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ep = a.episode.resolve()
    out = ep / OUTPUT_DIRNAME
    g = Gate(ep)
    if not g.run():
        for gid, name, st, detail in g.results:
            if st == "FAIL":
                print(f"FAIL {gid} {name} — {detail}")
        print(f"\n交付拒絕：關卡未通過。報告：{out / 'gate_report.md'}")
        return 1
    cfg = load_json(out / "delivery.json")
    dest = Path(cfg["dest"])
    locs = cfg["locales"]
    plan: list[tuple[Path, Path]] = []
    for n in TOP:
        if (out / n).exists():
            plan.append((out / n, dest / n))
    sd = out / "subtitles"
    for n in SUB:
        if (sd / n).exists():
            plan.append((sd / n, dest / "subtitles" / n))
    for loc in locs:
        plan.append((sd / "drafts" / f"{loc}_draft.csv", dest / "subtitles/drafts" / f"{loc}_draft.csv"))
        plan.append((sd / "subtitle_rules" / f"{loc}.json", dest / "subtitles/subtitle_rules" / f"{loc}.json"))
        for p in sorted((sd / "work" / loc).glob("*.json")):
            plan.append((p, dest / "subtitles/work" / loc / p.name))
        for p in list(sd.glob(f"{loc}*.srt")) + list(sd.glob(f"{loc}*.vtt")):
            plan.append((p, dest / "subtitles" / p.name))
    for n in cfg.get("handoff_files", []):
        plan.append((out / "handoff" / n, dest / n))
    missing = [str(s) for s, _ in plan if not s.exists()]
    if missing:
        print("ERROR 來源檔不存在：", missing)
        return 1
    snaps = sorted((out / "revisions").glob("*/snapshot.json"), key=lambda p: p.stat().st_mtime)
    label = snaps[-1].parent.name if snaps else "?"
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    rep = [f"# DELIVERY — {ep.name} {label}", "", f"- 交付時間：{stamp}", f"- 來源：{out}", f"- 字幕語言：{', '.join(locs)}",
           f"- 關卡：全部通過（{len(g.results)} 項，見 gate_report.md）", "", "| 檔案 | sha256(前16) |", "|---|---|"]
    for s, d in plan:
        rep.append(f"| {d.relative_to(dest)} | {sha(s)} |")
    rep += ["", "> 這個資料夾只由 deliver.py 寫入。要改內容，請改來源專案再重新交付。"]
    text = "\n".join(rep) + "\n"
    if a.dry_run:
        print(text)
        print(f"(dry run) {len(plan)} 個檔案會複製到 {dest}")
        return 0
    for s, d in plan:
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(s, d)
    (dest / "DELIVERY.md").write_text(text, encoding="utf-8")
    keep = out / "deliveries" / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{label}.md"
    keep.parent.mkdir(parents=True, exist_ok=True)
    keep.write_text(text, encoding="utf-8")
    print(f"delivered {len(plan)} files -> {dest}  (DELIVERY.md written; copy at {keep.relative_to(ep)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
