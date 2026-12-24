#!/usr/bin/env python3
"""Map our translated lines onto the production system's current cells (one TTS clip per cell).

    python3 cell_map.py <EpisodeDir> --storyboard <storyboard.json> [--check]

The production system (stickman_pipeline studio) may split or merge cells after we translated, while the
Chinese text stays identical. This tool:
  1. reads the storyboard's active cells (status == "active") and their narration,
  2. checks the concatenated Chinese equals our dialogue (ignoring punctuation/whitespace) — if not,
     it lists new / removed / changed cells and exits 1 (the Chinese changed: use localization-revisions),
  3. maps every line to the cells it covers by character position,
  4. for a line that spans several cells, splits the English at the points recorded in
     localization_output/cell_splits.json ({line_id: {"pieces": [...], "confirmed": true}});
     if no confirmed split exists it PROPOSES one (sentence boundaries, proportional to the Chinese),
     writes it with "confirmed": false and exits 1 — a person checks the split, sets confirmed, re-runs,
  5. writes localization_output/narration_en_by_cell.csv and cell_map_report.md.

--check: recompute and compare with the csv on disk; exit 1 if the csv is missing or stale. Writes nothing.
Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loc_common import OUTPUT_DIRNAME, read_csv, write_csv  # noqa: E402

NORM_RE = re.compile(r"[\s，。、！？「」『』…—\-,.!?（）()：:；;\"'《》〈〉]")
SENT_RE = re.compile(r"(?<=[.!?…])\s+|(?<=\(pause\))\s+|(?<=/>)\s+")
FIELDS = ["scene", "cell", "image", "line_id", "source_zh", "target_en_us"]


def norm(s: str) -> str:
    return NORM_RE.sub("", s or "")


def take_raw(raw: str, skip_norm: int, want_norm: int) -> str:
    """Return the raw substring whose normalised content starts after skip_norm normalised chars
    and has want_norm normalised chars (punctuation glued to the end is kept)."""
    out, seen, started = [], 0, skip_norm == 0
    for ch in raw:
        is_norm = not NORM_RE.match(ch)
        if not started:
            if is_norm:
                seen += 1
                if seen == skip_norm:
                    started = True
            continue
        if is_norm and seen - skip_norm >= want_norm:
            break
        out.append(ch)
        if is_norm:
            seen += 1
    return "".join(out).strip()


def propose_split(en: str, ratios: list[float]) -> list[str]:
    """Split English into len(ratios) pieces at sentence boundaries, cumulative length closest to ratios."""
    sents = [s for s in SENT_RE.split(en.strip()) if s]
    if len(sents) < len(ratios):
        return []
    total = sum(len(s) for s in sents)
    pieces, idx = [], 0
    for r in ratios[:-1]:
        target = sum(len(s) for s in sents[: idx + 1])
        best, best_d = idx + 1, abs(target / total - r)
        for j in range(idx + 1, len(sents) - (len(ratios) - len(pieces) - 1) + 1):
            cum = sum(len(s) for s in sents[:j]) / total
            if abs(cum - r) < best_d:
                best, best_d = j, abs(cum - r)
        pieces.append(" ".join(sents[idx:best]))
        idx = best
    pieces.append(" ".join(sents[idx:]))
    return pieces


def load_cells(storyboard: Path) -> list[dict]:
    sb = json.loads(storyboard.read_text(encoding="utf-8"))
    cells = sb["cells"] if isinstance(sb, dict) else sb
    return [c for c in cells if c.get("status", "active") == "active"]


def build(ep: Path, storyboard: Path) -> tuple[list[dict], list[str], dict]:
    """Return (rows, problems, info). problems non-empty => cannot map."""
    out = ep / OUTPUT_DIRNAME
    lines = [r for r in read_csv(out / "narration_en.csv") if r.get("source_zh", "").strip()]
    cells = load_cells(storyboard)
    cell_zh = [(c["cid"], "".join(c.get("narration") or [])) for c in cells]
    problems: list[str] = []
    if "".join(norm(z) for _, z in cell_zh) != "".join(norm(r["source_zh"]) for r in lines):
        # locate the differences by cell
        ours = {}
        by_cell_old = out / "narration_en_by_cell.csv"
        if by_cell_old.exists():
            for r in read_csv(by_cell_old):
                ours.setdefault(r["cell"], []).append(r["source_zh"])
        ours = {k: "".join(v) for k, v in ours.items()}
        for cid, z in cell_zh:
            if cid not in ours:
                problems.append(f"NEW cell {cid}: {z[:40]}")
            elif norm(ours[cid]) != norm(z):
                problems.append(f"CHANGED cell {cid}: was {ours[cid][:30]}… now {z[:30]}…")
        for cid in ours:
            if cid not in dict(cell_zh):
                problems.append(f"REMOVED cell {cid}")
        problems.insert(0, "Chinese text in the storyboard differs from our dialogue — a Chinese revision, "
                           "not just a cell split. Use the localization-revisions skill first.")
        return [], problems, {}
    bounds, p = [], 0
    for c, (cid, z) in zip(cells, cell_zh):
        n = len(norm(z))
        bounds.append((p, p + n, c, z))
        p += n
    splits_path = out / "cell_splits.json"
    splits = json.loads(splits_path.read_text(encoding="utf-8")) if splits_path.exists() else {}
    rows, p, need_confirm = [], 0, {}
    for r in lines:
        n = len(norm(r["source_zh"]))
        a, b = p, p + n
        p = b
        hit = [(x, y, c, z) for (x, y, c, z) in bounds if x < b and y > a]
        if len(hit) == 1:
            x, y, c, z = hit[0]
            rows.append({"scene": c.get("seg", ""), "cell": c["cid"], "image": r.get("image", ""),
                         "line_id": r["line_id"], "source_zh": r["source_zh"], "target_en_us": r["target_en_us"]})
            continue
        en = r["target_en_us"].strip()
        ratios = []
        for x, y, c, z in hit:
            ratios.append((min(y, b) - a) / n)
        rec = splits.get(r["line_id"]) or {}
        pieces = rec.get("pieces") or []
        ok = (rec.get("confirmed") is True and len(pieces) == len(hit)
              and re.sub(r"\s+", " ", " ".join(pieces)).strip() == re.sub(r"\s+", " ", en))
        if not ok:
            prop = propose_split(en, ratios)
            need_confirm[r["line_id"]] = {"pieces": prop or [en] + [""] * (len(hit) - 1), "confirmed": False,
                                          "cells": [c["cid"] for _, _, c, _ in hit],
                                          "note": "proposed automatically: check each piece ends at a complete clause, then set confirmed=true"}
            pieces = need_confirm[r["line_id"]]["pieces"]
        for i, ((x, y, c, z), piece) in enumerate(zip(hit, pieces)):
            zh_piece = take_raw(z, max(a - x, 0), min(y, b) - max(x, a))
            rows.append({"scene": c.get("seg", ""), "cell": c["cid"], "image": r.get("image", ""),
                         "line_id": f"{r['line_id']} ({i + 1}/{len(hit)})", "source_zh": zh_piece,
                         "target_en_us": piece})
    info = {"cells": len(cells), "lines": len(lines), "rows": len(rows),
            "spanning": sorted({r["line_id"].split(" ")[0] for r in rows if "(" in r["line_id"]})}
    if need_confirm:
        merged = {**splits, **need_confirm}
        splits_path.write_text(json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
        problems.append(f"{len(need_confirm)} line(s) span several cells without a confirmed English split: "
                        f"{', '.join(need_confirm)}. Proposals written to {splits_path.name}; "
                        f"check them, set \"confirmed\": true, re-run.")
    return rows, problems, info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode", type=Path)
    ap.add_argument("--storyboard", type=Path, required=True)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    ep = a.episode.resolve()
    out = ep / OUTPUT_DIRNAME
    if not a.storyboard.exists():
        print(f"ERROR storyboard not found: {a.storyboard}", file=sys.stderr)
        return 1
    rows, problems, info = build(ep, a.storyboard)
    for p in problems:
        print("ERROR", p, file=sys.stderr)
    if problems:
        return 1
    target = out / "narration_en_by_cell.csv"
    if a.check:
        if not target.exists():
            print("ERROR narration_en_by_cell.csv missing", file=sys.stderr)
            return 1
        disk = [{k: r.get(k, "") for k in FIELDS} for r in read_csv(target)]
        if disk != rows:
            print("ERROR narration_en_by_cell.csv is stale (cells or English changed): re-run cell_map.py", file=sys.stderr)
            return 1
        print(f"OK by-cell table current: {info['rows']} rows, {info['cells']} cells, {info['lines']} lines")
        return 0
    write_csv(target, rows, FIELDS)
    rep = ["# Cell map", "", f"- storyboard: {a.storyboard}", f"- active cells: {info['cells']}",
           f"- lines: {info['lines']}  rows: {info['rows']}",
           f"- lines spanning several cells (English split at clause boundaries): {', '.join(info['spanning']) or 'none'}", ""]
    (out / "cell_map_report.md").write_text("\n".join(rep), encoding="utf-8")
    print(f"wrote {target.relative_to(ep)}: {info['rows']} rows / {info['cells']} cells; spanning: {info['spanning']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
