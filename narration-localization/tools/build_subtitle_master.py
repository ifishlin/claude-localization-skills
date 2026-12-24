#!/usr/bin/env python3
"""Subtitle step 2: build the shared subtitle template (subtitle_master.json/.csv).

Usage:
    python3 build_subtitle_master.py <EpisodeDir> [--audio-language en-US] [--timing timing.csv]

Reads: localization_output/input_manifest.csv, narration_en.csv (final dub script),
       localization_review.csv (notes / visual context), the original dialogue file.
Writes: localization_output/subtitles/subtitle_master.json and subtitle_master.csv

Timing: without --timing every line gets start_ms/end_ms = null and timing_status = PENDING.
--timing takes a CSV with line_id,start_ms,end_ms[,status][,cuts_ms] measured from the FINAL audio/video
(status VERIFIED or ESTIMATED; default VERIFIED). Never invent timing.
cuts_ms (optional, ";"-separated) = picture cuts that fall INSIDE the line (a line spanning several cells).
Then every cue of that line must carry "cell_piece" (1 = text before the first cut, 2 = after it, ...):
assemble times each piece inside its own cell, validate rejects cues that cross a cut.
final_audio_text is the English dub script; its status stays UNCONFIRMED until the user confirms
the recorded audio matches the script (pass --audio-confirmed).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loc_common import OUTPUT_DIRNAME, dump_json, est_en_seconds, load_dialogue, read_csv, write_csv  # noqa: E402

FIELDS = ["seq", "shot_id", "line_id", "scene", "cell", "source_zh", "final_audio_text", "audio_text_status",
          "audio_language", "start_ms", "end_ms", "timing_status", "est_audio_seconds",
          "context_notes", "visual_context", "reveal_not_before_ms"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode", type=Path)
    ap.add_argument("--audio-language", default="en-US")
    ap.add_argument("--timing", type=Path, help="CSV line_id,start_ms,end_ms[,status] from the final audio")
    ap.add_argument("--audio-confirmed", action="store_true", help="recorded audio matches narration_en.csv")
    a = ap.parse_args()

    ep = a.episode.resolve()
    out = ep / OUTPUT_DIRNAME
    manifest = read_csv(out / "input_manifest.csv")
    orig, _ = load_dialogue(ep)
    narr = {r["line_id"]: r for r in read_csv(out / "narration_en.csv")}
    review = {r["line_id"]: r for r in read_csv(out / "localization_review.csv")} \
        if (out / "localization_review.csv").exists() else {}
    timing = {}
    if a.timing:
        for r in read_csv(a.timing):
            timing[r["line_id"]] = r

    missing = [m["line_id"] for m in manifest if m["line_id"] not in narr]
    if missing:
        print(f"ERROR: narration_en.csv lacks {len(missing)} lines (first {missing[:5]}); finish the dub script first.",
              file=sys.stderr)
        return 1

    rows = []
    for m, o in zip(manifest, orig):
        lid = m["line_id"]
        rv = review.get(lid, {})
        t = timing.get(lid)
        notes = [x for x in (rv.get("notes", ""), rv.get("delivery_notes", "")) if x]
        rows.append({
            "seq": int(m["seq"]), "shot_id": m["shot_id"], "line_id": lid,
            "scene": m.get("scene", ""), "cell": m.get("cell", ""),
            "source_zh": o.get("source_zh", ""),
            "final_audio_text": narr[lid]["target_en_us"],
            "audio_text_status": "CONFIRMED" if a.audio_confirmed else "UNCONFIRMED",
            "audio_language": a.audio_language,
            "start_ms": int(t["start_ms"]) if t else None,
            "end_ms": int(t["end_ms"]) if t else None,
            "timing_status": (t.get("status") or "VERIFIED").upper() if t else "PENDING",
            "est_audio_seconds": est_en_seconds(narr[lid]["target_en_us"]),
            "context_notes": " | ".join(notes),
            "visual_context": rv.get("image_reasoning", ""),
            "reveal_not_before_ms": None,
            # picture cuts INSIDE this line (the line spans several cells): ms, ascending; [] = none
            "cuts_ms": [int(x) for x in (t.get("cuts_ms") or "").split(";") if x.strip()] if t else [],
        })
    sub = out / "subtitles"
    dump_json(sub / "subtitle_master.json", {
        "episode": ep.name, "audio_language": a.audio_language,
        "timing_note": "PENDING = no final audio yet; never publish SRT/VTT from PENDING timing.",
        "lines": rows})
    write_csv(sub / "subtitle_master.csv", [{k: ("" if v is None else v) for k, v in r.items()} for r in rows], FIELDS)
    st = {}
    for r in rows:
        st[r["timing_status"]] = st.get(r["timing_status"], 0) + 1
    print(f"subtitle_master: {len(rows)} lines, timing {st}, audio text {rows[0]['audio_text_status'] if rows else '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
