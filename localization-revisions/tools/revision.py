#!/usr/bin/env python3
"""Revisions after delivery: snapshot what was delivered, diff a changed Chinese script or English
dub against it, and carry every untouched translation forward so only the changed lines are redone.

Usage:
    python3 revision.py snapshot <EP> --label v1
    python3 revision.py diff     <EP> --base v1          (read-only: writes revisions/diff_<base>.md/.json)
    python3 revision.py carry    <EP> --base v1          (after prepare_episode.py --force; rewrites work files)
    python3 revision.py edit-en  <EP> --line 054-02 --text "..." --reason "..."   (change one English line)

<EP>/localization_output/revisions/<label>/ keeps: snapshot.json (per-line Chinese, English, timing,
subtitle cues), and copies of narration_en.csv, localization_review.csv, work/, subtitles/work/,
subtitle_master.json, so any version can be restored by hand.

Line ids are <shot>-<NN>, so inserting or deleting a Chinese line renumbers the rest of that shot.
diff/carry align old and new lines by shot and text (difflib), never by id alone.
Stdlib only.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

NL_TOOLS = Path.home() / ".claude/skills/narration-localization/tools"
sys.path.insert(0, str(NL_TOOLS))
from loc_common import OUTPUT_DIRNAME, PAUSE_ZH, dump_json, load_json, read_csv  # noqa: E402

PUNCT = re.compile(r"[\s，。、！？：；「」『』（）()…—\-,.!?:;\"'~～]")
NUM = re.compile(r"\d+(?:[.,]\d+)?")


def norm(s: str) -> str:
    return PUNCT.sub("", s.replace(PAUSE_ZH, ""))


def out_dir(ep: Path) -> Path:
    return ep.resolve() / OUTPUT_DIRNAME


def current_state(ep: Path) -> dict:
    out = out_dir(ep)
    man = read_csv(out / "input_manifest.csv")
    # English is matched by (shot, Chinese text, occurrence), not by line_id: ids shift when lines are
    # inserted, and a line whose Chinese changed has no English until it is retranslated and reassembled.
    narr, seen = {}, {}
    if (out / "narration_en.csv").exists():
        for r in read_csv(out / "narration_en.csv"):
            k = (r.get("shot_id", ""), r.get("source_zh", ""))
            seen[k] = seen.get(k, 0) + 1
            narr[k + (seen[k],)] = r.get("target_en_us", "")
    timing = {}
    sm = out / "subtitles" / "subtitle_master.json"
    if sm.exists():
        for m in load_json(sm)["lines"]:
            timing[m["line_id"]] = {k: m.get(k) for k in ("start_ms", "end_ms", "timing_status")}
    subs = {}
    sw = out / "subtitles" / "work"
    if sw.exists():
        for ld in sorted(p for p in sw.iterdir() if p.is_dir()):
            cues = []
            for p in sorted(ld.glob("part_*.json")):
                cues += [{"cue_id": c["cue_id"], "source_line_ids": c["source_line_ids"], "text": c["text"]}
                         for c in load_json(p).get("cues", [])]
            subs[ld.name] = cues
    lines, occ = [], {}
    for m in man:
        k = (m["shot_id"], m["source_zh"])
        occ[k] = occ.get(k, 0) + 1
        lines.append({"line_id": m["line_id"], "shot_id": m["shot_id"], "source_zh": m["source_zh"],
                      "target_en_us": narr.get(k + (occ[k],)), **timing.get(m["line_id"], {})})
    return {"lines": lines, "subtitles": subs}


def align(old: list[dict], new: list[dict]) -> list[tuple]:
    """Return (kind, old_line|None, new_line|None); kind in same/modified/added/removed."""
    a = [(o["shot_id"], o["source_zh"]) for o in old]
    b = [(n["shot_id"], n["source_zh"]) for n in new]
    res = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            res += [("same", old[i1 + k], new[j1 + k]) for k in range(i2 - i1)]
            continue
        olds, news = old[i1:i2], new[j1:j2]
        used = set()
        for o in olds:  # pair within the same shot, best text match first
            cands = [(difflib.SequenceMatcher(None, o["source_zh"], n["source_zh"]).ratio(), j)
                     for j, n in enumerate(news) if j not in used and n["shot_id"] == o["shot_id"]]
            if cands:
                r, j = max(cands)
                used.add(j)
                res.append(("modified", o, news[j]))
            else:
                res.append(("removed", o, None))
        res += [("added", None, n) for j, n in enumerate(news) if j not in used]
    return res


def classify(o: dict, n: dict) -> str:
    if o["source_zh"] == n["source_zh"]:
        return "same"
    if norm(o["source_zh"]) == norm(n["source_zh"]):
        return "pause" if o["source_zh"].count(PAUSE_ZH) != n["source_zh"].count(PAUSE_ZH) else "punct"
    return "content"


def partners(text: str, lines: list[dict], skip: str) -> list[str]:
    """Other lines that repeat or call back this text (possible callbacks to re-check)."""
    hits = []
    for ln in lines:
        if ln["line_id"] == skip or not ln["source_zh"].strip():
            continue
        sm = difflib.SequenceMatcher(None, norm(text), norm(ln["source_zh"]), autojunk=False)
        if sm.ratio() >= 0.5 or sm.find_longest_match().size >= 6:
            hits.append(ln["line_id"])
    return hits


def cmd_snapshot(ep: Path, label: str) -> int:
    out = out_dir(ep)
    dest = out / "revisions" / label
    if dest.exists():
        print(f"ERROR: {dest} exists; pick a new label", file=sys.stderr)
        return 1
    dest.mkdir(parents=True)
    st = current_state(ep)
    dump_json(dest / "snapshot.json", {"label": label, "date": date.today().isoformat(), **st})
    for f in ("narration_en.csv", "narration_en.txt", "localization_review.csv", "input_manifest.csv"):
        if (out / f).exists():
            shutil.copy(out / f, dest / f)
    if (out / "work").exists():
        shutil.copytree(out / "work", dest / "work")
    if (out / "subtitles" / "work").exists():
        shutil.copytree(out / "subtitles" / "work", dest / "subtitles_work")
    if (out / "subtitles" / "subtitle_master.json").exists():
        shutil.copy(out / "subtitles" / "subtitle_master.json", dest / "subtitle_master.json")
    print(f"snapshot {label}: {len(st['lines'])} lines, subtitles {list(st['subtitles'])} -> {dest}")
    return 0


def build_plan(ep: Path, base: str) -> dict:
    out = out_dir(ep)
    snap = load_json(out / "revisions" / base / "snapshot.json")
    cur = current_state(ep)
    pairs = align(snap["lines"], cur["lines"])
    old_by_id = {o["line_id"]: o for o in snap["lines"]}
    remap, zh, en_only = {}, [], []
    for kind, o, n in pairs:
        if kind in ("same", "modified"):
            remap[o["line_id"]] = n["line_id"]
        k = classify(o, n) if kind in ("same", "modified") else kind
        if k != "same":
            zh.append({"kind": k, "old_id": o and o["line_id"], "new_id": n and n["line_id"],
                       "old_zh": o and o["source_zh"], "new_zh": n and n["source_zh"],
                       "callbacks": [remap.get(x, x) for x in partners((o or n)["source_zh"], snap["lines"],
                                                                        o and o["line_id"])]})
        elif n["target_en_us"] is not None and o["target_en_us"] and o["target_en_us"] != n["target_en_us"]:
            nums_changed = NUM.findall(o["target_en_us"]) != NUM.findall(n["target_en_us"])
            en_only.append({"line_id": n["line_id"], "old_en": o["target_en_us"], "new_en": n["target_en_us"],
                            "numbers_changed": nums_changed})
    # TTS clips: English that differs from the snapshot (READY), or Chinese whose English is still pending
    tts = []
    for kind, o, n in pairs:
        if n is None:
            continue
        k = classify(o, n) if o else "added"
        en_new, en_old = n["target_en_us"], o and o["target_en_us"]
        if en_new and en_new != en_old:
            tts.append({"line_id": n["line_id"], "status": "READY", "text": en_new})
        elif k in ("content", "pause", "added"):
            tts.append({"line_id": n["line_id"], "status": "WAITING_FOR_TRANSLATION", "text": ""})
    zh_ids_old = {c["old_id"] for c in zh if c["old_id"] and c["kind"] in ("content", "pause")}
    en_ids = {c["line_id"] for c in en_only}
    inv = {v: k for k, v in remap.items()}
    subs = {}
    for loc, cues in snap["subtitles"].items():
        redo, check, drop = [], [], []
        for c in cues:
            ids = c["source_line_ids"]
            if all(i not in remap for i in ids):
                drop.append(c["cue_id"])
            elif any(i in zh_ids_old for i in ids):
                redo.append(c["cue_id"])
            elif any(remap.get(i) in en_ids for i in ids):
                check.append(c["cue_id"])
        added = [c["new_id"] for c in zh if c["kind"] == "added"]
        subs[loc] = {"retranslate": redo, "av_check": check, "remove": drop, "new_lines": added}
    first_change = min((i for i, (k, o, n) in enumerate(pairs) if n is not None and
                        (k != "same" or (n["target_en_us"] is not None and o["target_en_us"] != n["target_en_us"]))),
                       default=None)
    timed = any(o.get("timing_status") in ("VERIFIED", "ESTIMATED") for o in snap["lines"])
    retime_from = pairs[first_change][2]["line_id"] if first_change is not None else None
    return {"base": base, "date": date.today().isoformat(), "remap": {k: v for k, v in remap.items() if k != v},
            "zh_changes": zh, "en_only_changes": en_only, "tts": tts, "subtitles": subs,
            "timing_was_set": timed, "retime_from": retime_from,
            "en_retranslate": [c["new_id"] for c in zh if c["kind"] in ("content", "added", "pause")],
            "en_pause_only": [c["new_id"] for c in zh if c["kind"] == "pause"],
            "en_punct_only": [c["new_id"] for c in zh if c["kind"] == "punct"],
            "en_remove": [c["old_id"] for c in zh if c["kind"] == "removed"]}


def cmd_diff(ep: Path, base: str) -> int:
    p = build_plan(ep, base)
    out = out_dir(ep) / "revisions"
    dump_json(out / f"diff_{base}.json", p)
    L = [f"# Change impact vs {base} ({p['date']})", ""]
    L += ["## 1. Chinese changes", "", "| kind | old id | new id | old | new | possible callbacks |", "|---|---|---|---|---|---|"]
    L += [f"| {c['kind']} | {c['old_id'] or ''} | {c['new_id'] or ''} | {c['old_zh'] or ''} | {c['new_zh'] or ''} | "
          f"{' '.join(c['callbacks'])} |" for c in p["zh_changes"]] or ["| none | | | | | |"]
    L += ["", "kinds: content = meaning may change (retranslate); pause = （停） count changed (retranslate, re-place break); "
          "punct = punctuation only (no retranslation, check delivery); added/removed = line inserted/deleted.", ""]
    if p["remap"]:
        L += [f"- Renumbered ids (old → new): {', '.join(f'{k}→{v}' for k, v in p['remap'].items())}", ""]
    L += ["## 2. English dub", "",
          f"- Retranslate: {', '.join(p['en_retranslate']) or 'none'}",
          f"- Remove: {', '.join(p['en_remove']) or 'none'}",
          f"- Punctuation-only (keep English, check): {', '.join(p['en_punct_only']) or 'none'}",
          f"- English edited directly (Chinese unchanged): {', '.join(c['line_id'] for c in p['en_only_changes']) or 'none'}", ""]
    L += ["## 3. TTS clips to regenerate", ""]
    L += [f"- {t['line_id']} [{t['status']}] {t['text']}" for t in p["tts"]] or ["- none"]
    L += ["", "Regenerate only these clips with the same voice and settings; listen to each with its neighbours.", ""]
    L += ["## 4. Subtitles", ""]
    for loc, s in p["subtitles"].items():
        L += [f"- **{loc}**: retranslate {', '.join(s['retranslate']) or '–'}; new lines {', '.join(s['new_lines']) or '–'}; "
              f"remove {', '.join(s['remove']) or '–'}; check against changed English {', '.join(s['av_check']) or '–'}"]
    for c in p["en_only_changes"]:
        if c["numbers_changed"]:
            L.append(f"- ⚠ {c['line_id']}: numbers changed in the English ({c['old_en']} → {c['new_en']}); "
                     "subtitles may now contradict the audio")
    L += ["", "## 5. Timing", ""]
    L.append(f"- Every cue from {p['retime_from']} on needs new timing from the new audio (text unchanged); "
             "rebuild with build_subtitle_master.py --timing, then assemble_subtitles.py --fps."
             if p["retime_from"] and p["timing_was_set"] else
             "- No timing was set in the snapshot: nothing to re-time yet." if p["retime_from"] else "- No change.")
    (out / f"diff_{base}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:3]))
    print(f"Chinese changes {len(p['zh_changes'])}, English-only {len(p['en_only_changes'])}, TTS clips {len(p['tts'])}")
    print(f"Report: {out / f'diff_{base}.md'}")
    return 0


def cmd_carry(ep: Path, base: str) -> int:
    out = out_dir(ep)
    p = build_plan(ep, base)
    remap = dict(p["remap"])
    snap = load_json(out / "revisions" / base / "snapshot.json")
    for o in snap["lines"]:
        remap.setdefault(o["line_id"], o["line_id"])
    removed = set(p["en_remove"])
    stale_old = {c["old_id"] for c in p["zh_changes"] if c["kind"] in ("content", "pause")}
    man = {m["line_id"]: m for m in read_csv(out / "input_manifest.csv")}
    # English: archive work/, write one carried result file + a revision batch for the changed lines
    arch = out / "revisions" / base / "work_before_carry"
    if (out / "work").exists() and not arch.exists():
        shutil.move(str(out / "work"), str(arch))
    (out / "work").mkdir(exist_ok=True)
    carried = []
    for f in sorted(arch.glob("batch_*.result.json")):
        for ln in load_json(f).get("lines", []):
            oid = ln["line_id"]
            if oid in removed or oid in stale_old or oid not in remap:
                continue
            nid = remap[oid]
            ln = {**ln, "line_id": nid, "shot_id": man[nid]["shot_id"], "source_zh": man[nid]["source_zh"]}
            if oid != nid:
                ln["change_reason"] = (ln.get("change_reason", "") + f" | renumbered {oid}→{nid} ({base})").strip(" |")
            carried.append(ln)
    dump_json(out / "work" / "batch_00.result.json", {"batch_id": "batch_00", "translator": f"carried from {base}",
                                                      "lines": carried})
    ids = list(man)
    todo = sorted(p["en_retranslate"], key=ids.index)
    if todo:
        first, last = ids.index(todo[0]), ids.index(todo[-1])
        ref = lambda m: {"line_id": m["line_id"], "source_zh": m["source_zh"]}  # noqa: E731
        dump_json(out / "batches" / "batch_R1.json", {
            "batch_id": "batch_R1", "episode": ep.resolve().name, "scene": "revision",
            "instructions": "REVISION: translate focus_lines only (Chinese changed after delivery). Keep callbacks "
                            "consistent with the delivered script (see revisions/" + base + "). "
                            "See prompts/01_translate_batch.md in the narration-localization skill.",
            "images": sorted({man[i]["image_path"] for i in todo if man[i]["image_path"]}),
            "context_before": [ref(man[i]) for i in ids[max(0, first - 4):first]],
            "focus_lines": [{k: man[i][k] for k in ("shot_id", "line_id", "image_path", "speaker", "source_zh",
                                                     "pause_count")} for i in todo],
            "context_after": [ref(man[i]) for i in ids[last + 1:last + 5]]})
    # Subtitles: remap ids in place; stale cues/lines keep old text for reference and block validation
    sw = out / "subtitles" / "work"
    stale_new = {remap[o] for o in stale_old if o in remap}
    for loc, s in p["subtitles"].items():
        redo, drop = set(s["retranslate"]), set(s["remove"])
        parts = {pp: load_json(pp) for pp in sorted((sw / loc).glob("part_*.json"))}
        for pp, d in parts.items():
            newcues = []
            for c in d.get("cues", []):
                if c["cue_id"] in drop:
                    continue
                is_stale = c["cue_id"] in redo
                ids_ = [remap[i] for i in c["source_line_ids"] if i in remap and i not in removed]
                c = {**c, "source_line_ids": ids_, "cue_id": f"{ids_[0]}.{c['cue_id'].rsplit('.', 1)[1]}"}
                if is_stale:
                    c.update({"stale": True, "old_text": c.get("old_text", c["text"])})
                newcues.append(c)
            d["cues"] = newcues
            kept = []
            for ln in d.get("lines", []):
                if ln["line_id"] in removed:
                    continue
                ln["line_id"] = remap.get(ln["line_id"], ln["line_id"])
                if ln["line_id"] in stale_new:
                    ln.update({"stale": True, "old_full_translation": ln.get("full_translation", "")})
                kept.append(ln)
            d["lines"] = kept
        # placeholders for added lines, right after the cues of the previous line
        for nid in sorted(s["new_lines"], key=ids.index):
            prev = [i for i in ids[:ids.index(nid)]]
            placed = False
            for pp, d in parts.items():
                cs = d.get("cues", [])
                pos = [k for k, c in enumerate(cs) if prev and c["source_line_ids"][-1] == prev[-1]]
                if pos or (not prev and pp == next(iter(parts))):
                    at = (pos[-1] + 1) if pos else 0
                    cs.insert(at, {"cue_id": f"{nid}.1", "source_line_ids": [nid], "text": "", "stale": True,
                                   "condensation": f"NEW LINE after {base}: translate"})
                    d.setdefault("lines", []).append({"line_id": nid, "full_translation": "", "stale": True})
                    placed = True
                    break
            if not placed:  # previous line had no cue (silent): append to the last part
                d = parts[list(parts)[-1]]
                d["cues"].append({"cue_id": f"{nid}.1", "source_line_ids": [nid], "text": "", "stale": True})
                d.setdefault("lines", []).append({"line_id": nid, "full_translation": "", "stale": True})
        for pp, d in parts.items():
            dump_json(pp, d)
        for rv in sorted((sw / loc).glob("review_part_*.json")):
            d = load_json(rv)
            keep = []
            for c in d.get("cues", []):
                if c["cue_id"] in drop or c["cue_id"] in redo:
                    continue
                lid, n = c["cue_id"].rsplit(".", 1)
                c["cue_id"] = f"{remap.get(lid, lid)}.{n}"
                keep.append(c)
            d["cues"] = keep
            dump_json(rv, d)
    print(f"carried {len(carried)} English lines into work/batch_00.result.json; "
          f"{'batches/batch_R1.json has ' + str(len(todo)) + ' lines to translate' if todo else 'nothing to retranslate'}")
    for loc, s in p["subtitles"].items():
        print(f"{loc}: {len(s['retranslate'])} stale cues, {len(s['new_lines'])} new lines, {len(s['remove'])} removed")
    return 0


def cmd_edit_en(ep: Path, line_id: str, text: str, reason: str) -> int:
    """Change one English line at its source (the work result file), so assemble_outputs keeps it."""
    out = out_dir(ep)
    for f in sorted((out / "work").glob("batch_*.result.json")):
        d = load_json(f)
        for ln in d.get("lines", []):
            if ln["line_id"] == line_id:
                old = ln.get("target_en_us", "")
                ln["target_en_us"] = text
                ln["change_reason"] = (ln.get("change_reason", "") + f" | {date.today().isoformat()} edited: "
                                       f"{reason} (was: {old})").strip(" |")
                rv = ln.setdefault("review", {})
                rv["status"] = "NOT_REVIEWED"
                dump_json(f, d)
                print(f"{line_id}: {old!r} -> {text!r} in {f.name} (review status NOT_REVIEWED: send to review)")
                return 0
    print(f"ERROR: {line_id} not found in work/batch_*.result.json", file=sys.stderr)
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["snapshot", "diff", "carry", "edit-en"])
    ap.add_argument("episode", type=Path)
    ap.add_argument("--label")
    ap.add_argument("--base")
    ap.add_argument("--line")
    ap.add_argument("--text")
    ap.add_argument("--reason", default="")
    a = ap.parse_args()
    if a.cmd == "edit-en":
        if not (a.line and a.text is not None):
            ap.error("edit-en needs --line and --text")
        return cmd_edit_en(a.episode, a.line, a.text, a.reason)
    if a.cmd == "snapshot":
        if not a.label:
            ap.error("snapshot needs --label")
        return cmd_snapshot(a.episode, a.label)
    if not a.base:
        ap.error(f"{a.cmd} needs --base")
    return cmd_diff(a.episode, a.base) if a.cmd == "diff" else cmd_carry(a.episode, a.base)


if __name__ == "__main__":
    sys.exit(main())
