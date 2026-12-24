#!/usr/bin/env python3
"""Subtitle step 9: mechanical validation of subtitle drafts and (when present) SRT/VTT files.

Usage:
    python3 validate_subtitles.py <EpisodeDir> [--locales ja-JP ...] [--trial] [--fps 30] [--video-ms N]

Draft checks (always): every narrated source line is covered by a cue or listed as omitted with a
reason; cue order follows the source; cue_ids unique; max lines and characters per line (locale
counting method); locale-forbidden punctuation; no notes/brackets/Chinese left in the text;
full translations present; cues crossing a shot change; mid-line （停） reveals kept in one cue;
reading speed against the ESTIMATED English-audio length (labelled as an estimate).
Timed checks (when <locale>.srt exists): parsable, ordered, non-overlapping, min/max duration,
reading speed, 2-frame gaps (needs --fps), within video length (needs --video-ms).
Writes subtitle_validation_report.md. Exit 1 on errors.
Structure only: meaning, humor and native fluency come from the review pass.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loc_common import OUTPUT_DIRNAME, PAUSE_ZH, load_json  # noqa: E402
from subtitle_common import CJK_RE, KANA_RE, OVERRIDE_NAME, char_len, cue_chars, load_rules, parse_srt  # noqa: E402
import assemble_subtitles as asm  # noqa: E402

NOTE_RE = re.compile(r"[\[\]{}<>]|\((?:note|pause|TN|NB)\b", re.I)


def check_locale(loc, sub, master, a, E, W, stats):
    rules = load_rules(loc, override=sub / OVERRIDE_NAME)
    data = asm.load_locale(sub, loc)
    if data is None:
        E(f"{loc}: no part files in subtitles/work/{loc}/")
        return
    by_id = {m["line_id"]: (i, m) for i, m in enumerate(master)}
    narrated = [m["line_id"] for m in master if m["source_zh"].strip()]
    omitted = {o["line_id"]: o.get("reason", "") for o in data["omitted"]}
    for lid, why in omitted.items():
        if not why:
            E(f"{loc} {lid}: omitted without a reason")
    if a.trial:
        seen_ids = {i for c in data["cues"] for i in c["source_line_ids"]} | set(data["lines"]) | set(omitted)
        idxs = [by_id[i][0] for i in seen_ids if i in by_id]
        narrated = [lid for lid in narrated if idxs and min(idxs) <= by_id[lid][0] <= max(idxs)]

    for lid, (_, m) in by_id.items():
        cuts = m.get("cuts_ms") or []
        if not cuts:
            continue
        lc = [c for c in data["cues"] if c["source_line_ids"] == [lid]]
        multi = [c["cue_id"] for c in data["cues"] if lid in c["source_line_ids"] and len(c["source_line_ids"]) > 1]
        if multi:
            E(f"{loc} {lid}: line has picture cuts inside; it cannot share a cue with other lines {multi}")
        pieces = [c.get("cell_piece") for c in lc]
        if not lc or any(not isinstance(x, int) for x in pieces):
            E(f"{loc} {lid}: line has {len(cuts)} picture cut(s) inside; every cue needs \"cell_piece\" (1..{len(cuts) + 1})")
        elif pieces != sorted(pieces) or set(pieces) != set(range(1, len(cuts) + 2)):
            E(f"{loc} {lid}: cell_piece values {pieces} must run 1..{len(cuts) + 1} in order, each at least once")
    covered = Counter(i for c in data["cues"] for i in c["source_line_ids"])
    for lid in narrated:
        if not covered[lid] and lid not in omitted:
            E(f"{loc} {lid}: narrated line has no subtitle cue and is not listed as omitted")
        if lid not in data["lines"] or not str(data["lines"][lid].get("full_translation", "")).strip():
            E(f"{loc} {lid}: missing full (uncondensed) translation")
    for c in data["cues"]:
        if c.get("stale"):
            E(f"{loc} {c.get('cue_id')}: STALE after a source change (revision.py carry): retranslate, then drop the flag")
    for lid, ln in data["lines"].items():
        if ln.get("stale"):
            E(f"{loc} {lid}: full_translation STALE after a source change: retranslate, then drop the flag")
    ids = Counter(c.get("cue_id", "") for c in data["cues"])
    for cid, n in ids.items():
        if not cid or n > 1:
            E(f"{loc}: cue_id {cid!r} missing or used {n} times")

    max_cps = rules.get("cps_adult") if rules.get("program_type", "adult") == "adult" else rules.get("cps_children")
    est_share: dict[str, float] = {}
    for c in data["cues"]:
        for lid in c["source_line_ids"]:
            est_share[lid] = est_share.get(lid, 0) + max(1.0, cue_chars(c["text"], rules))
    prev = -1
    over_cps = 0
    for c in data["cues"]:
        cid, srcs, text = c.get("cue_id", "?"), c.get("source_line_ids", []), c.get("text", "")
        bad = [s for s in srcs if s not in by_id]
        if bad or not srcs:
            E(f"{loc} {cid}: unknown or empty source_line_ids {bad or srcs}")
            continue
        pos = [by_id[s][0] for s in srcs]
        if pos != sorted(pos) or pos != list(range(pos[0], pos[0] + len(pos))):
            E(f"{loc} {cid}: source_line_ids not consecutive in source order: {srcs}")
        if pos[0] < prev:
            E(f"{loc} {cid}: cue order goes backwards (starts at {srcs[0]})")
        prev = max(prev, pos[0])
        if len({by_id[s][1]['shot_id'] for s in srcs}) > 1:
            W(f"{loc} {cid}: one cue spans a shot change {srcs} (avoid unless the sentence runs across)")
        if not text.strip():
            E(f"{loc} {cid}: empty text")
            continue
        lines = text.split("\n")
        if len(lines) > rules["max_lines"]:
            E(f"{loc} {cid}: {len(lines)} lines (max {rules['max_lines']})")
        for ln in lines:
            n = char_len(ln, rules)
            if n > rules["max_chars_per_line"]:
                E(f"{loc} {cid}: line has {n:g} chars (max {rules['max_chars_per_line']}): {ln!r}")
            if ln != ln.strip() or "  " in ln.replace("　", " "):
                W(f"{loc} {cid}: leading/trailing or double spaces")
            for e in rules.get("forbidden_line_end", []):
                if ln.rstrip().endswith(e):
                    E(f"{loc} {cid}: line ends with forbidden {e!r}")
        for ch in rules.get("forbidden_chars", []):
            if ch in text:
                E(f"{loc} {cid}: forbidden character {ch!r}")
        for seq in rules.get("forbidden_sequences", []):
            if seq in text:
                E(f"{loc} {cid}: forbidden sequence {seq!r}")
        if NOTE_RE.search(text):
            E(f"{loc} {cid}: brackets/notes in subtitle text: {text!r}")
        if loc not in ("ja-JP", "zh-TW", "zh-CN") and (CJK_RE.search(text) or KANA_RE.search(text)):
            E(f"{loc} {cid}: Chinese/Japanese characters left in text")
        if loc == "ja-JP" and CJK_RE.search(text) is None and KANA_RE.search(text) is None:
            W(f"{loc} {cid}: no Japanese characters?")
        # estimated reading speed: the line's estimated English-audio seconds, shared by its cues
        secs = 0.0
        for s in srcs:
            m = by_id[s][1]
            share = max(1.0, cue_chars(text, rules)) / est_share[s]
            secs += (m.get("est_audio_seconds") or 0) * share
        if secs > 0 and max_cps and cue_chars(text, rules) / secs > max_cps * 1.0:
            over_cps += 1
            W(f"{loc} {cid}: est. {cue_chars(text, rules) / secs:.1f} cps > {max_cps} (ESTIMATED from dub length, "
              f"not measured)")
    # reveals after a mid-line （停） should not share a cue with the setup
    for lid in narrated:
        src = by_id[lid][1]["source_zh"]
        inner = src.strip().strip(PAUSE_ZH)
        if PAUSE_ZH in inner and covered[lid] == 1:
            cue = next(c for c in data["cues"] if lid in c["source_line_ids"])
            if len(cue["source_line_ids"]) == 1:
                W(f"{loc} {lid}: source has a mid-line （停） reveal but the line is one cue; "
                  "consider splitting so the punchline appears with its audio")
    tmap: dict[str, set] = {}
    for t in data.get("terms", []):
        tmap.setdefault(t.get("zh", ""), set()).add(t.get("target", ""))
    for zh, tg in tmap.items():
        if len(tg) > 1:
            E(f"{loc}: term {zh!r} has {len(tg)} renderings {sorted(tg)}; pick one")
    rv = data["reviews"]
    st = Counter(rv.get(c.get("cue_id"), {}).get("status", "NOT_REVIEWED") for c in data["cues"])
    stats[loc] = {"cues": len(data["cues"]), "lines": len(narrated), "review": dict(st), "est_cps_over": over_cps,
                  "translators": data["translators"]}

    srt = next((p for p in (sub / f"{loc}.srt", sub / f"{loc}.ESTIMATED.srt") if p.exists()), None)
    if srt and not a.trial:
        try:
            cues = parse_srt(srt.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            E(f"{srt.name}: cannot parse: {e}")
            return
        gap = (2 * 1000 / a.fps) if a.fps else None
        all_cuts = sorted(x for m in master for x in (m.get("cuts_ms") or []))
        for i, c in enumerate(cues):
            d = (c["end"] - c["start"]) / 1000
            if c["start"] < 0 or c["end"] <= c["start"]:
                E(f"{srt.name} #{i + 1}: start/end invalid")
            if d < rules["min_duration_s"] - 1e-3:
                E(f"{srt.name} #{i + 1}: {d:.2f}s shorter than {rules['min_duration_s']}s")
            if d > rules["max_duration_s"] + 1e-3:
                E(f"{srt.name} #{i + 1}: {d:.2f}s longer than {rules['max_duration_s']}s")
            if max_cps and d > 0 and cue_chars(c["text"], rules) / d > max_cps:
                E(f"{srt.name} #{i + 1}: {cue_chars(c['text'], rules) / d:.1f} cps > {max_cps}")
            for x in all_cuts:
                if c["start"] < x - 1 and c["end"] > x + 300:
                    E(f"{srt.name} #{i + 1}: crosses the picture cut at {x / 1000:.2f}s by {(c['end'] - x) / 1000:.2f}s")
            if a.video_ms and c["end"] > a.video_ms:
                E(f"{srt.name} #{i + 1}: ends after the video")
            if i:
                p = cues[i - 1]
                if c["start"] < p["end"]:
                    E(f"{srt.name} #{i + 1}: overlaps previous cue")
                elif gap and c["start"] - p["end"] < gap - 1:
                    E(f"{srt.name} #{i + 1}: gap {c['start'] - p['end']} ms < 2 frames")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode", type=Path)
    ap.add_argument("--locales", nargs="*")
    ap.add_argument("--trial", action="store_true")
    ap.add_argument("--fps", type=float)
    ap.add_argument("--video-ms", type=int)
    a = ap.parse_args()
    sub = a.episode.resolve() / OUTPUT_DIRNAME / "subtitles"
    master = load_json(sub / "subtitle_master.json")["lines"]
    locales = a.locales or sorted(p.name for p in (sub / "work").iterdir() if p.is_dir())
    errors, warns, stats = [], [], {}
    for loc in locales:
        check_locale(loc, sub, master, a, errors.append, warns.append, stats)
    timing = Counter(m["timing_status"] for m in master)
    dest = sub / "trial" if a.trial else sub
    dest.mkdir(parents=True, exist_ok=True)
    rep = [f"# Subtitle validation{' (TRIAL)' if a.trial else ''}", "",
           f"- Date: {date.today().isoformat()}",
           f"- Result: **{'PASS' if not errors else 'FAIL'}** — {len(errors)} errors, {len(warns)} warnings",
           f"- Timing: {dict(timing)} — PENDING means text drafts only; no SRT/VTT may be published.",
           "- Reading-speed warnings use the ESTIMATED English dub length, not measured audio.",
           "- Structure only: meaning, humor and native fluency come from the review pass "
           "(AI review is not native-speaker review).", "",
           "| locale | lines | cues | est. cps over | review | translator(s) |", "|---|---|---|---|---|---|"]
    for loc, s in stats.items():
        rep.append(f"| {loc} | {s['lines']} | {s['cues']} | {s['est_cps_over']} | "
                   f"{', '.join(f'{k} {v}' for k, v in sorted(s['review'].items()))} | {', '.join(s['translators'])} |")
    rep += ["", "## Errors", ""] + ([f"- {e}" for e in errors] or ["- none"])
    rep += ["", "## Warnings", ""] + ([f"- {w}" for w in warns] or ["- none"])
    (dest / "subtitle_validation_report.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep[:4]))
    for e in errors[:25]:
        print("  ERROR", e)
    print(f"Report: {dest / 'subtitle_validation_report.md'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
