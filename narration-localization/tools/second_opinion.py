#!/usr/bin/env python3
"""Optional second opinions from NON-Claude models on a small set of lines/cues.

Engines: agy  = Google Gemini through the Antigravity CLI (Google AI Pro quota)
         codex = OpenAI GPT through the Codex CLI (ChatGPT plan quota; model from ~/.codex/config.toml
                 unless --model is given)
Targets: --locale ja-JP / de-DE / …  -> subtitle cues
         --locale en-US-dub          -> English voice-over lines (narration_en.csv)

Usage:
    python3 second_opinion.py prepare <EP> --locale ja-JP [--max 30] [--cues 079-01.1 ...]
    python3 second_opinion.py send    <EP> --request <request_NN.md> --engine agy|codex --yes [--model M] [--effort E]
    python3 second_opinion.py compare <EP> --locale ja-JP

prepare  picks the cues where a second opinion is worth most (first review said REVISE, cues changed
         after review, not reviewed yet, localization substitutions, （停） reveals, callbacks) and
         writes subtitles/second_opinion/<locale>/request_NN.md. NOTHING IS SENT. Show it to the user.
send     ONLY after the user explicitly says 送/開始 for that request. Runs the Antigravity CLI (agy)
         in print mode, plan mode, sandboxed, from an empty folder, with API-key variables removed,
         so it uses the user's Google AI Pro login quota. The model must be a Gemini model (a
         different vendor from Claude): pick one from `agy models`. One request per call. Every call
         is logged to second_opinion/log.jsonl. (Gemini CLI itself no longer works for personal
         accounts: IneligibleTierError, "migrate to Antigravity", 2026-12-06. Never use the API key.)
compare  lines up Gemini's verdicts with the Claude reviewer's; disagreements are what a native
         speaker should look at. Writes second_opinion/<locale>/compare.md. Never edits subtitles.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loc_common import OUTPUT_DIRNAME, PAUSE_ZH, dump_json, load_json, read_csv  # noqa: E402
from subtitle_common import load_rules  # noqa: E402
import assemble_subtitles as asm  # noqa: E402

AGY = os.environ.get("AGY_CLI", str(Path.home() / ".local/bin/agy"))
CODEX = os.environ.get("CODEX_CLI", "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex")
DUB = "en-US-dub"
STRIP_ENV = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_CLOUD_PROJECT")
LANG = {"ja-JP": "Japanese", "de-DE": "German", "ko-KR": "Korean", "fr-FR": "French", "es-419": "Latin American Spanish",
        "pt-BR": "Brazilian Portuguese", "hi-IN": "Hindi", "id-ID": "Indonesian"}


def sub_dir(ep: Path) -> Path:
    return ep.resolve() / OUTPUT_DIRNAME / "subtitles"


def pick(ep: Path, loc: str, maxn: int, only: list[str] | None) -> list[tuple[dict, str]]:
    sub = sub_dir(ep)
    master = {m["line_id"]: m for m in load_json(sub / "subtitle_master.json")["lines"]}
    data = asm.load_locale(sub, loc)
    scored = []
    for c in data["cues"]:
        if only:
            if c["cue_id"] in only:
                scored.append((99, c, "requested"))
            continue
        rv = data["reviews"].get(c["cue_id"], {})
        lid = c["source_line_ids"][0]
        notes = data["lines"].get(lid, {}).get("notes", "")
        why, s = [], 0
        if rv.get("status") in ("REVISE", "REVIEW_REQUIRED"):
            s, why = s + 5, why + ["first reviewer asked for a change"]
        if not rv:
            s, why = s + 4, why + ["not reviewed"]
        if "REV" in c.get("condensation", ""):
            s, why = s + 3, why + ["changed after review"]
        if notes.strip():
            s, why = s + 2, why + ["localization note"]
        if PAUSE_ZH in master[lid]["source_zh"].strip().strip(PAUSE_ZH):
            s, why = s + 2, why + ["reveal after a pause"]
        if s:
            scored.append((s, c, ", ".join(why)))
    scored.sort(key=lambda t: -t[0])
    chosen = scored[:maxn]
    order = {c["cue_id"]: k for k, c in enumerate(data["cues"])}
    chosen.sort(key=lambda t: order[t[1]["cue_id"]])
    return [(c, why) for _, c, why in chosen]


def prepare_dub(ep: Path, maxn: int, only) -> int:
    out = ep.resolve() / OUTPUT_DIRNAME
    rows = read_csv(out / "localization_review.csv")
    scored = []
    for r in rows:
        if not r["source_zh"].strip():
            continue
        if only:
            if r["line_id"] in only:
                scored.append((99, r, "requested"))
            continue
        why, sc = [], 0
        if r.get("status") != "PASS":
            sc, why = sc + 5, why + [f"review status {r.get('status')}"]
        if PAUSE_ZH in r["source_zh"]:
            sc, why = sc + 2, why + ["pause / reveal"]
        if r.get("alternatives"):
            sc, why = sc + 2, why + ["translator considered alternatives"]
        if re.search(r"locali|D5|unit|imperial|replac", r.get("change_reason", "") + r.get("notes", ""), re.I):
            sc, why = sc + 3, why + ["localization"]
        if sc:
            scored.append((sc, r, ", ".join(why)))
    scored.sort(key=lambda t: -t[0])
    sel = sorted(scored[:maxn], key=lambda t: int(t[1]["seq"]))
    if not sel:
        print("nothing to send")
        return 0
    d = sub_dir(ep) / "second_opinion" / DUB
    d.mkdir(parents=True, exist_ok=True)
    n = len(list(d.glob("request_*.md"))) + 1
    L = ["You are a native American English voice-over script editor, fluent in Traditional Chinese. You are",
         "giving a second opinion on lines written by someone else. Do not use any tools or files: everything",
         "you need is below.", "",
         "Context: a finished comic-style science-comedy video in Chinese is being released in English. The",
         "pictures stay; the Chinese narration is replaced by this English script, read by TTS (ElevenLabs).",
         "Faithful localization, not adaptation: same facts, numbers, plot, jokes and joke position; one English",
         "line per Chinese line. (pause) marks a timed pause. Units: imperial, key science numbers may add metric.",
         "", "For EACH line answer: OK, or ISSUE plus the problem and a better English line.",
         "Judge: meaning vs the Chinese, natural spoken American English, easy for TTS to read, humor and timing kept.",
         "Do not rewrite lines that are fine. Answer ONLY with a JSON array, no prose:",
         '[{"cue_id": "<line id>", "verdict": "OK|ISSUE", "problem": "", "suggestion": ""}]', "", "## Lines", ""]
    meta = []
    for _, r, why in sel:
        L += [f"### {r['line_id']}", f"- Chinese: {r['source_zh']}", f"- English: {r['target_en_us']}"] + \
             ([f"- Translator note: {r['notes']}"] if r.get("notes") else []) + [""]
        meta.append({"cue_id": r["line_id"], "why": why})
    req = d / f"request_{n:02d}.md"
    req.write_text("\n".join(L) + "\n", encoding="utf-8")
    dump_json(d / f"request_{n:02d}.json", {"locale": DUB, "cues": meta, "sent": {}})
    print(f"wrote {req} ({len(sel)} lines, {len(req.read_text(encoding='utf-8'))} characters). Nothing sent.")
    return 0


def cmd_prepare(ep: Path, loc: str, maxn: int, only) -> int:
    if loc == DUB:
        return prepare_dub(ep, maxn, only)
    sub = sub_dir(ep)
    rules = load_rules(loc)
    master = {m["line_id"]: m for m in load_json(sub / "subtitle_master.json")["lines"]}
    data = asm.load_locale(sub, loc)
    sel = pick(ep, loc, maxn, only)
    if not sel:
        print("nothing to send")
        return 0
    d = sub / "second_opinion" / loc
    d.mkdir(parents=True, exist_ok=True)
    n = len(list(d.glob("request_*.md"))) + 1
    lang = LANG.get(loc, loc)
    L = [f"You are a native {lang} ({loc}) subtitle editor and fluent in Traditional Chinese. You are giving a",
         "second opinion on subtitles written by someone else. Do not use any tools or files: everything you",
         "need is below.", "",
         "Context: a comic-style science-comedy video. The original narration is Chinese; the video is dubbed",
         "in English; these subtitles are shown on the English-dubbed video. Subtitles may condense and",
         "localize, but facts, numbers, plot and the timing of jokes must match the Chinese, and they must not",
         "contradict the English audio.", "",
         f"Limits for {loc}: max {rules['max_chars_per_line']} characters per line ({rules['char_count_method']}),",
         f"max {rules['max_lines']} lines, reading speed {rules.get('cps_adult')} characters/second.",
         "Rules: " + "; ".join(rules.get("rules", [])[:8]), "",
         "For EACH cue answer with: OK, or ISSUE plus the problem and a better subtitle text.",
         "Judge: meaning vs the Chinese, natural native wording, humor kept, readability, line breaks.",
         "Do not rewrite cues that are fine. Answer ONLY with a JSON array, no prose:",
         '[{"cue_id": "...", "verdict": "OK|ISSUE", "problem": "", "suggestion": ""}]', "", "## Cues", ""]
    meta = []
    for c, why in sel:
        ids = c["source_line_ids"]
        zh = " / ".join(master[i]["source_zh"] for i in ids)
        en = " / ".join(master[i]["final_audio_text"] for i in ids)
        note = " ".join(data["lines"].get(i, {}).get("notes", "") for i in ids).strip()
        L += [f"### {c['cue_id']}", f"- Chinese: {zh}", f"- English audio: {en}",
              f"- Subtitle: {c['text']!r}"] + ([f"- Translator note: {note}"] if note else []) + [""]
        meta.append({"cue_id": c["cue_id"], "why": why})
    req = d / f"request_{n:02d}.md"
    req.write_text("\n".join(L) + "\n", encoding="utf-8")
    dump_json(d / f"request_{n:02d}.json", {"locale": loc, "cues": meta, "sent": {}})
    print(f"wrote {req} ({len(sel)} cues, {len(req.read_text(encoding='utf-8'))} characters). Nothing sent.")
    return 0


def cmd_send(ep: Path, req: Path, engine: str, yes: bool, model: str | None, timeout: int, effort: str | None) -> int:
    if engine == "agy" and (not model or "gemini" not in model.lower()):
        print("Refusing: agy needs --model with a Gemini model from `agy models` (must not be Claude).", file=sys.stderr)
        return 1
    if engine == "codex" and model and "claude" in model.lower():
        print("Refusing: codex second opinion must use a GPT model.", file=sys.stderr)
        return 1
    if not yes:
        print("Refusing: pass --yes only after the user explicitly said 送/開始 for this request.", file=sys.stderr)
        return 1
    meta_p = req.with_suffix(".json")
    meta = load_json(meta_p)
    sent = meta.get("sent") if isinstance(meta.get("sent"), dict) else {}
    if engine in sent:
        print(f"Refusing: {req.name} was already sent to {engine} ({sent[engine]}).", file=sys.stderr)
        return 1
    prompt = req.read_text(encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in STRIP_ENV}
    started = datetime.now().isoformat(timespec="seconds")
    with tempfile.TemporaryDirectory() as empty:
        if engine == "agy":
            cmd = [AGY, "-p", prompt, "--model", model, "--effort", effort or "high", "--mode", "plan", "--sandbox",
                   "--disable-slash-commands", "--output-format", "text", "--print-timeout", f"{timeout}s"]
            r = subprocess.run(cmd, capture_output=True, text=True, cwd=empty, env=env, timeout=timeout + 60)
            text = r.stdout
        else:
            outf = Path(empty) / "answer.txt"
            cmd = [CODEX, "exec", "-s", "read-only", "--skip-git-repo-check", "--ephemeral", "-o", str(outf)] + \
                  (["-m", model] if model else []) + \
                  (["-c", f"model_reasoning_effort={effort}"] if effort else []) + ["-"]
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=empty, env=env,
                               timeout=timeout + 60)
            text = outf.read_text(encoding="utf-8") if outf.exists() else r.stdout
    resp = req.with_name(req.stem.replace("request", "response") + f".{engine}.json")
    m = re.search(r"\[\s*\{.*\}\s*\]", text, re.S)
    verdicts = None
    if m:
        try:
            verdicts = json.loads(m.group(0))
        except json.JSONDecodeError:
            verdicts = None
    dump_json(resp, {"engine": engine, "model": model or "config default", "effort": effort or "default",
                     "exit": r.returncode, "verdicts": verdicts, "raw": text if verdicts is None else "",
                     "stderr": r.stderr[-2000:]})
    if r.returncode == 0:
        sent[engine] = started
    meta["sent"] = sent
    dump_json(meta_p, meta)
    log = req.parent.parent / "log.jsonl"
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": started, "engine": engine, "model": model or "config default",
                            "effort": effort or "default", "request": str(req), "response": str(resp),
                            "chars_sent": len(prompt), "exit": r.returncode, "parsed": verdicts is not None},
                           ensure_ascii=False) + "\n")
    if r.returncode != 0:
        print(f"{engine} failed (exit {r.returncode}). If it is not logged in, the user must log in to it once in a "
              f"terminal. stderr tail:\n{r.stderr[-800:]}", file=sys.stderr)
        return 1
    print(f"response: {resp} ({'parsed ' + str(len(verdicts)) + ' verdicts' if verdicts else 'NOT parsed: read raw'})")
    return 0


def cmd_compare(ep: Path, loc: str) -> int:
    d = sub_dir(ep) / "second_opinion" / loc
    if loc == DUB:
        rows = read_csv(ep.resolve() / OUTPUT_DIRNAME / "localization_review.csv")
        current = {r["line_id"]: r["target_en_us"] for r in rows}
        claude = {r["line_id"]: r.get("status", "") for r in rows}
    else:
        data = asm.load_locale(sub_dir(ep), loc)
        current = {c["cue_id"]: c["text"] for c in data["cues"]}
        claude = {k: v.get("status", "NOT_REVIEWED") for k, v in data["reviews"].items()}
    votes: dict[str, dict] = {}
    for rp in sorted(d.glob("response_*.*.json")):
        eng = rp.stem.rsplit(".", 1)[1]
        for v in load_json(rp).get("verdicts") or []:
            votes.setdefault(v.get("cue_id", ""), {})[eng] = v
    cell = lambda s: str(s).replace("|", "/").replace("\n", " ⏎ ")  # noqa: E731
    flagged = {k: v for k, v in votes.items() if any(x.get("verdict") != "OK" for x in v.values())}
    both = [k for k, v in flagged.items() if len(v) > 1 and all(x.get("verdict") != "OK" for x in v.values())]
    L = [f"# Second opinions vs Claude review: {loc}", "",
         f"- Items checked: {len(votes)}; flagged by at least one engine: {len(flagged)}; "
         f"flagged by every engine that checked it: {len(both)}",
         "- Nothing is applied automatically. Claude (main agent) decides each row and logs the reason:",
         "  flagged by both GPT and Gemini → fix unless it changes the Chinese meaning;",
         "  flagged by one only → Claude judges; still unsure → list for a native speaker.", "",
         "| id | current text | Claude review | Gemini (agy) | GPT (codex) |", "|---|---|---|---|---|"]
    for k in sorted(flagged):
        v = flagged[k]
        fmt = lambda e: (f"{v[e]['verdict']}: {cell(v[e].get('problem', ''))} → {cell(v[e].get('suggestion', ''))}"  # noqa
                         if e in v else "–")
        L.append(f"| {k} | {cell(current.get(k, '(gone)'))} | {claude.get(k, '')} | {fmt('agy')} | {fmt('codex')} |")
    (d / "compare.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:4]) + f"\nReport: {d / 'compare.md'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["prepare", "send", "compare"])
    ap.add_argument("episode", type=Path)
    ap.add_argument("--locale")
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--cues", nargs="*")
    ap.add_argument("--request", type=Path)
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--model")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max", "ultra"])
    ap.add_argument("--engine", choices=["agy", "codex"])
    a = ap.parse_args()
    if a.cmd == "send":
        if not (a.request and a.engine):
            ap.error("send needs --request and --engine")
        return cmd_send(a.episode, a.request.resolve(), a.engine, a.yes, a.model, a.timeout, a.effort)
    if not a.locale:
        ap.error(f"{a.cmd} needs --locale")
    return cmd_prepare(a.episode, a.locale, a.max, a.cues) if a.cmd == "prepare" else cmd_compare(a.episode, a.locale)


if __name__ == "__main__":
    sys.exit(main())
