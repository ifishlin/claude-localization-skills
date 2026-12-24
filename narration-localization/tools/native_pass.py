#!/usr/bin/env python3
"""Native-ear pass: a recorded, decided and applied check that the delivered text sounds native.

    python3 native_pass.py prepare <EP> --target en-US-dub|<locale> [--parts 2]
    python3 native_pass.py record  <EP> --target T --file findings.json [--file ...] [--reviewer NAME]
    python3 native_pass.py decide  <EP> --target T (--accept-all | --accept ID,ID | --reject ID=reason ...) --decided-by user
    python3 native_pass.py status  <EP>

Files: <EP>/localization_output/native_pass/<target>/BRIEF.md, findings.json
  findings.json = {"target", "created", "reviewers": [...], "status": "open|done",
                   "findings": [{"id", "severity", "problem", "current", "suggested", "full_line"?,
                                 "decision": "accept|reject"|null, "reason", "applied": bool}]}
gate.py requires status == "done" for en-US-dub and every configured locale: every finding decided,
every accepted finding applied. Zero findings => done.

prepare writes the brief from prompts/07 (dub) or prompts/08 (subtitles) and prints the Agent prompts.
decide applies accepted findings:
  en-US-dub : revision.py edit-en (sets review status NOT_REVIEWED -> re-review with merge_reviews.py --review-file)
  <locale>  : replaces the cue text in subtitles/work/<locale>/part_*.json (marker NATIVE-PASS in condensation)
Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loc_common import OUTPUT_DIRNAME, dump_json, load_json, read_csv  # noqa: E402

SKILL = Path(__file__).resolve().parent.parent
REVISION = Path.home() / ".claude/skills/localization-revisions/tools/revision.py"
MARK = "NATIVE-PASS"


def np_dir(ep: Path, target: str) -> Path:
    return ep / OUTPUT_DIRNAME / "native_pass" / target


def ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\\n", "\n")).strip()


def cmd_prepare(ep: Path, target: str, parts: int) -> int:
    out = ep / OUTPUT_DIRNAME
    d = np_dir(ep, target)
    d.mkdir(parents=True, exist_ok=True)
    if target == "en-US-dub":
        tpl = (SKILL / "prompts/07_native_pass_dub.md").read_text(encoding="utf-8")
        ids = [r["line_id"] for r in read_csv(out / "narration_en.csv") if r.get("source_zh", "").strip()]
    else:
        tpl = (SKILL / "prompts/08_native_pass_subtitles.md").read_text(encoding="utf-8")
        draft = out / "subtitles/drafts" / f"{target}_draft.csv"
        if not draft.exists():
            print(f"ERROR no draft for {target}: {draft}", file=sys.stderr)
            return 1
        ids = [r["cue_id"] for r in read_csv(draft)]
    brief = tpl.replace("{EP}", str(ep)).replace("{LOCALE}", target).replace("{SKILL}", str(SKILL))
    (d / "BRIEF.md").write_text(brief, encoding="utf-8")
    n = max(1, parts)
    step = (len(ids) + n - 1) // n
    print(f"wrote {d / 'BRIEF.md'} ({len(ids)} items). Send {n} Agent(s) with this prompt:")
    for i in range(n):
        chunk = ids[i * step:(i + 1) * step]
        if not chunk:
            continue
        print(f"\n--- part {i + 1}: {chunk[0]} .. {chunk[-1]} ---")
        print(f"Read {d / 'BRIEF.md'} and follow it exactly. YOUR RANGE: {chunk[0]} through {chunk[-1]} "
              f"(inclusive). Do not edit any file. Final answer = the JSON array only.")
    print(f"\nThen: native_pass.py record {ep} --target {target} --file <each agent's JSON saved to a file>")
    return 0


def cmd_record(ep: Path, target: str, files: list[Path], reviewer: str) -> int:
    d = np_dir(ep, target)
    d.mkdir(parents=True, exist_ok=True)
    fp = d / "findings.json"
    data = load_json(fp) if fp.exists() else {"target": target, "created": date.today().isoformat(),
                                               "reviewers": [], "status": "open", "findings": []}
    have = {f["id"] for f in data["findings"]}
    added = 0
    for f in files:
        arr = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(arr, dict):
            arr = arr.get("findings") or arr.get("items") or []
        for x in arr:
            fid = x.get("line_id") or x.get("cue_id") or x.get("id")
            if not fid:
                continue
            if fid in have:
                fid = f"{fid}#{sum(1 for g in data['findings'] if g['id'].split('#')[0] == fid) + 1}"
            data["findings"].append({"id": fid, "severity": x.get("severity", "should"),
                                     "problem": x.get("problem", ""), "current": x.get("current", ""),
                                     "suggested": x.get("suggested", ""), "full_line": x.get("full_line", ""),
                                     "decision": None, "reason": "", "applied": False, "source": f.name})
            have.add(fid)
            added += 1
    if reviewer and reviewer not in data["reviewers"]:
        data["reviewers"].append(reviewer)
    undecided = [f["id"] for f in data["findings"] if not f.get("decision")]
    pending = [f["id"] for f in data["findings"] if f.get("decision") == "accept" and not f.get("applied")]
    data["status"] = "done" if not undecided and not pending else "open"  # a second pass with 0 findings stays done
    dump_json(fp, data)
    print(f"recorded {added} finding(s) -> {fp} (total {len(data['findings'])}, "
          f"{len(undecided)} undecided, status {data['status']})")
    return 0


def apply_dub(ep: Path, f: dict, decided_by: str) -> bool:
    out = ep / OUTPUT_DIRNAME
    lid = f["id"].split("#")[0]
    cur = next((r["target_en_us"] for r in read_csv(out / "narration_en.csv") if r["line_id"] == lid), None)
    if cur is None:
        print(f"  ERROR {lid}: not in narration_en.csv", file=sys.stderr)
        return False
    new = f.get("full_line") or ""
    if not new:
        if f.get("current") and f["current"] in cur:
            new = cur.replace(f["current"], f["suggested"])
        else:
            print(f"  ERROR {lid}: no full_line and 'current' not found in the line", file=sys.stderr)
            return False
    r = subprocess.run([sys.executable, str(REVISION), "edit-en", str(ep), "--line", lid, "--text", new,
                        "--reason", f"native-ear pass, {f.get('problem','')[:80]} (decided by {decided_by})"],
                       capture_output=True, text=True)
    if r.returncode:
        print(f"  ERROR {lid}: {r.stderr.strip()[-200:]}", file=sys.stderr)
        return False
    return True


def apply_sub(ep: Path, locale: str, f: dict) -> bool:
    out = ep / OUTPUT_DIRNAME
    cid = f["id"].split("#")[0]
    for part in sorted((out / "subtitles/work" / locale).glob("part_*.json")):
        d = load_json(part)
        for c in d.get("cues", []):
            if c["cue_id"] != cid:
                continue
            if ws(c["text"]) != ws(f.get("current", "")):
                print(f"  ERROR {cid}: cue text changed since the finding; current={c['text']!r}", file=sys.stderr)
                return False
            c["text"] = f["suggested"].replace("\\n", "\n")
            c["condensation"] = (c.get("condensation", "") + f" {MARK} {date.today().isoformat()}").strip()
            dump_json(part, d)
            return True
    print(f"  ERROR {cid}: cue not found in {locale} part files", file=sys.stderr)
    return False


def cmd_decide(ep: Path, target: str, accept_all: bool, accept: list[str], reject: list[str], decided_by: str) -> int:
    fp = np_dir(ep, target) / "findings.json"
    if not fp.exists():
        print(f"ERROR no findings.json for {target}; run record first", file=sys.stderr)
        return 1
    data = load_json(fp)
    rej = {}
    for r in reject:
        k, _, why = r.partition("=")
        rej[k] = why or "rejected"
    acc = set(accept)
    for f in data["findings"]:
        if f["id"] in rej:
            f["decision"], f["reason"] = "reject", rej[f["id"]]
        elif accept_all or f["id"] in acc:
            f["decision"], f["reason"] = "accept", f.get("reason") or "accepted"
    data["decided_by"] = decided_by
    bad = 0
    for f in data["findings"]:
        if f["decision"] == "accept" and not f["applied"]:
            ok = apply_dub(ep, f, decided_by) if target == "en-US-dub" else apply_sub(ep, target, f)
            f["applied"] = ok
            bad += 0 if ok else 1
    undecided = [f["id"] for f in data["findings"] if not f["decision"]]
    pending = [f["id"] for f in data["findings"] if f["decision"] == "accept" and not f["applied"]]
    data["status"] = "done" if not undecided and not pending else "open"
    dump_json(fp, data)
    print(f"{target}: {sum(1 for f in data['findings'] if f['decision']=='accept')} accepted, "
          f"{sum(1 for f in data['findings'] if f['decision']=='reject')} rejected, "
          f"{len(undecided)} undecided, {len(pending)} not applied -> status {data['status']}")
    if target == "en-US-dub" and any(f["applied"] for f in data["findings"]):
        print("edited lines are now NOT_REVIEWED: send them to an independent reviewer, then\n"
              f"  python3 {SKILL}/tools/merge_reviews.py {ep} --review-file work/review_native.json\n"
              f"  python3 {SKILL}/tools/assemble_outputs.py {ep} && validate_localization.py {ep} --ratio 0")
    elif target != "en-US-dub":
        print(f"re-run: assemble_subtitles.py {ep} --locales {target} && validate_subtitles.py {ep} --locales {target}")
    return 1 if bad else 0


def cmd_status(ep: Path) -> int:
    base = ep / OUTPUT_DIRNAME / "native_pass"
    if not base.exists():
        print("no native pass yet")
        return 0
    for d in sorted(base.iterdir()):
        fp = d / "findings.json"
        if not fp.exists():
            print(f"{d.name}: brief only, nothing recorded")
            continue
        data = load_json(fp)
        fs = data["findings"]
        print(f"{d.name}: {data['status']} — {len(fs)} findings, "
              f"{sum(f['decision']=='accept' for f in fs)} accepted/{sum(f['applied'] for f in fs)} applied, "
              f"{sum(f['decision']=='reject' for f in fs)} rejected, {sum(not f['decision'] for f in fs)} undecided")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["prepare", "record", "decide", "status"])
    ap.add_argument("episode", type=Path)
    ap.add_argument("--target")
    ap.add_argument("--parts", type=int, default=2)
    ap.add_argument("--file", type=Path, action="append", default=[])
    ap.add_argument("--reviewer", default="")
    ap.add_argument("--accept-all", action="store_true")
    ap.add_argument("--accept", default="")
    ap.add_argument("--reject", action="append", default=[])
    ap.add_argument("--decided-by", default="")
    a = ap.parse_args()
    ep = a.episode.resolve()
    if a.cmd == "status":
        return cmd_status(ep)
    if not a.target:
        ap.error("--target required")
    if a.cmd == "prepare":
        return cmd_prepare(ep, a.target, a.parts)
    if a.cmd == "record":
        if not a.file:
            ap.error("--file required")
        return cmd_record(ep, a.target, a.file, a.reviewer)
    if not a.decided_by:
        ap.error("--decided-by required (who approved: usually 'user')")
    return cmd_decide(ep, a.target, a.accept_all, [x for x in a.accept.split(",") if x], a.reject, a.decided_by)


if __name__ == "__main__":
    sys.exit(main())
