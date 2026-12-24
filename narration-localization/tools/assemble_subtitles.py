#!/usr/bin/env python3
"""Subtitle step 10: merge per-locale translator parts (and reviews) into deliverables.

Usage:
    python3 assemble_subtitles.py <EpisodeDir> [--locales ja-JP de-DE ...] [--trial] [--fps 30]

Reads  localization_output/subtitles/subtitle_master.json
       localization_output/subtitles/work/<locale>/part_*.json         (translator output)
       localization_output/subtitles/work/<locale>/review_part_*.json  (optional reviewer output)
Writes localization_output/subtitles/  (or subtitles/trial/ with --trial)
       drafts/<locale>_draft.csv     cue text + source line ids + Chinese + English dub, for reading
       subtitle_review.csv           every cue of every locale with its review verdict
       subtitle_manifest.json        cues, source line ids, timing, status, rules used, per locale
       subtitle_rules/<locale>.json  copy of the rules used
       glossary_subtitles.csv        per-locale term choices (from the parts' "terms")
       <locale>.srt / <locale>.vtt   ONLY when every line has VERIFIED (or, with a .ESTIMATED suffix,
                                     ESTIMATED) timing in subtitle_master.json; needs --fps

Part file format (one per translator chunk, in story order):
{"locale": "ja-JP", "translator": "...", "terms": [{"zh", "en", "target"}], "lines": [{"line_id": "001-01", "full_translation": "...", "notes": ""}],
 "cues": [{"cue_id": "001-01.1", "source_line_ids": ["001-01"], "text": "line one\\nline two", "condensation": ""}],
 "omitted_line_ids": [{"line_id": "...", "reason": "..."}]}
"""
from __future__ import annotations

import argparse
import csv
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loc_common import OUTPUT_DIRNAME, dump_json, load_json  # noqa: E402
from subtitle_common import OVERRIDE_NAME, RULES_DIR, load_rules, ms_to_srt, ms_to_vtt  # noqa: E402

REVIEW_KEYS = ["fidelity", "naturalness", "humor", "completeness", "av_consistency", "readability",
               "language_rules", "status", "comments"]


def load_locale(sub: Path, locale: str):
    wdir = sub / "work" / locale
    parts = sorted(wdir.glob("part_*.json"))
    if not parts:
        return None
    lines, cues, omitted, translators, terms = {}, [], [], set(), []
    for p in parts:
        d = load_json(p)
        translators.add(d.get("translator", "?"))
        for ln in d.get("lines", []):
            lines[ln["line_id"]] = ln
        cues += d.get("cues", [])
        omitted += d.get("omitted_line_ids", [])
        terms += d.get("terms", [])
    reviews = {}
    for p in sorted(wdir.glob("review_part_*.json")):
        for rv in load_json(p).get("cues", []):
            reviews[rv["cue_id"]] = rv
    return {"lines": lines, "cues": cues, "omitted": omitted, "reviews": reviews,
            "terms": terms, "translators": sorted(translators), "parts": [p.name for p in parts]}


def time_cues(cues, master_by_id, fps):
    """Distribute each line's real timing over its cues (proportional to text length).
    A line with picture cuts inside (master cuts_ms) is timed per cell: cues carry cell_piece 1..n."""
    gap = int(round(2 * 1000 / fps))
    by_line: dict[str, list] = {}
    for c in cues:
        if len(c["source_line_ids"]) == 1:
            by_line.setdefault(c["source_line_ids"][0], []).append(c)
    timed = []
    for c in cues:
        ids = c["source_line_ids"]
        first, last = master_by_id[ids[0]], master_by_id[ids[-1]]
        if len(ids) > 1:
            s, e = first["start_ms"], last["end_ms"]
        else:
            group = by_line[ids[0]]
            seg_start, seg_end = first["start_ms"], first["end_ms"]
            cuts = first.get("cuts_ms") or []
            if cuts and all(x.get("cell_piece") for x in group):
                # the line spans several cells: time each cell's cues inside that cell only
                bounds = [first["start_ms"], *cuts, first["end_ms"]]
                k = int(c["cell_piece"])
                seg_start, seg_end = bounds[k - 1], bounds[k]
                group = [x for x in group if int(x["cell_piece"]) == k]
            total = sum(max(1, len(x["text"])) for x in group)
            off = sum(max(1, len(x["text"])) for x in group[:group.index(c)])
            span = seg_end - seg_start
            s = seg_start + span * off // total
            e = seg_start + span * (off + max(1, len(c["text"]))) // total
        timed.append({**c, "start": s, "end": e})
    for a, b in zip(timed, timed[1:]):
        if b["start"] - a["end"] < gap:
            a["end"] = max(a["start"] + 1, b["start"] - gap)
    return timed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode", type=Path)
    ap.add_argument("--locales", nargs="*")
    ap.add_argument("--trial", action="store_true")
    ap.add_argument("--fps", type=float, help="video frame rate (required to export SRT/VTT)")
    a = ap.parse_args()

    out = a.episode.resolve() / OUTPUT_DIRNAME
    sub = out / "subtitles"
    master = load_json(sub / "subtitle_master.json")
    mlines = master["lines"]
    by_id = {m["line_id"]: m for m in mlines}
    locales = a.locales or sorted(p.name for p in (sub / "work").iterdir() if p.is_dir())
    dest = sub / "trial" if a.trial else sub
    (dest / "drafts").mkdir(parents=True, exist_ok=True)
    (dest / "subtitle_rules").mkdir(exist_ok=True)

    statuses = {m["timing_status"] for m in mlines}
    can_time = statuses <= {"VERIFIED", "ESTIMATED"}
    timing_label = "VERIFIED" if statuses == {"VERIFIED"} else ("ESTIMATED" if can_time else "PENDING")

    manifest = {"episode": master["episode"], "audio_language": master["audio_language"],
                "timing_status": timing_label, "video_version": "not provided", "locales": {}}
    review_rows, term_rows = [], []
    for loc in locales:
        data = load_locale(sub, loc)
        if data is None:
            print(f"{loc}: no part files, skipped")
            continue
        rules = load_rules(loc, override=sub / OVERRIDE_NAME)
        dump_json(dest / "subtitle_rules" / f"{loc}.json", rules)  # rules actually used (incl. episode override)
        with open(dest / "drafts" / f"{loc}_draft.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["cue_id", "source_line_ids", "source_zh", "final_audio_text", "subtitle_text", "condensation",
                        "review_status"])
            for c in data["cues"]:
                ids = c["source_line_ids"]
                rv = data["reviews"].get(c["cue_id"], {})
                w.writerow([c["cue_id"], " ".join(ids), " / ".join(by_id[i]["source_zh"] for i in ids if i in by_id),
                            " / ".join(by_id[i]["final_audio_text"] for i in ids if i in by_id),
                            c["text"], c.get("condensation", ""), rv.get("status", "NOT_REVIEWED")])
        for c in data["cues"]:
            rv = data["reviews"].get(c["cue_id"], {})
            review_rows.append({"locale": loc, "cue_id": c["cue_id"], "source_line_ids": " ".join(c["source_line_ids"]),
                                "subtitle_text": c["text"], **{k: rv.get(k, "") for k in REVIEW_KEYS},
                                "status": rv.get("status", "NOT_REVIEWED")})
        seen = set()
        for t in data["terms"]:
            k = (t.get("zh", ""), t.get("target", ""))
            if k not in seen:
                seen.add(k)
                term_rows.append({"locale": loc, "zh": t.get("zh", ""), "en": t.get("en", ""),
                                  "target": t.get("target", "")})
        files = [f"drafts/{loc}_draft.csv"]
        cues_out = [{"cue_id": c["cue_id"], "source_line_ids": c["source_line_ids"], "text": c["text"],
                     "start_ms": None, "end_ms": None,
                     "review_status": data["reviews"].get(c["cue_id"], {}).get("status", "NOT_REVIEWED")}
                    for c in data["cues"]]
        if can_time and not a.trial:
            if not a.fps:
                print("ERROR: timing is available; pass --fps <video frame rate> to export SRT/VTT", file=sys.stderr)
                return 1
            timed = time_cues(data["cues"], by_id, a.fps)
            suffix = "" if timing_label == "VERIFIED" else ".ESTIMATED"
            srt = "\n".join(f"{i}\n{ms_to_srt(t['start'])} --> {ms_to_srt(t['end'])}\n{t['text']}\n"
                            for i, t in enumerate(timed, 1))
            vtt = "WEBVTT\n\n" + "\n".join(f"{ms_to_vtt(t['start'])} --> {ms_to_vtt(t['end'])}\n{t['text']}\n"
                                           for t in timed)
            (dest / f"{loc}{suffix}.srt").write_text(srt, encoding="utf-8")
            (dest / f"{loc}{suffix}.vtt").write_text(vtt, encoding="utf-8")
            files += [f"{loc}{suffix}.srt", f"{loc}{suffix}.vtt"]
            for co, t in zip(cues_out, timed):
                co["start_ms"], co["end_ms"] = t["start"], t["end"]
        manifest["locales"][loc] = {"rules": f"subtitle_rules/{loc}.json", "rules_sources": rules.get("sources"),
                                    "translators": data["translators"], "parts": data["parts"],
                                    "omitted_line_ids": data["omitted"], "files": files,
                                    "cue_count": len(cues_out), "cues": cues_out}
        print(f"{loc}: {len(cues_out)} cues from {len(data['lines'])} lines; files: {', '.join(files)}")
    dump_json(dest / "subtitle_manifest.json", manifest)
    if review_rows:
        with open(dest / "subtitle_review.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(review_rows[0].keys()))
            w.writeheader()
            w.writerows(review_rows)
    if term_rows:
        with open(dest / "glossary_subtitles.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["locale", "zh", "en", "target"])
            w.writeheader()
            w.writerows(term_rows)
    if not can_time:
        print(f"Timing is {timing_label}: wrote text drafts only (no SRT/VTT). "
              "Add real timing with build_subtitle_master.py --timing once the final audio exists.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
