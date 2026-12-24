"""Shared helpers for the subtitle tools (stdlib only)."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
RULES_DIR = SKILL_DIR / "subtitle_rules"
CJK_RE = re.compile(r"[㐀-鿿豈-﫿]")
HANGUL_RE = re.compile(r"[가-힯ᄀ-ᇿ㄰-㆏]")
KANA_RE = re.compile(r"[぀-ヿ]")


OVERRIDE_NAME = "rules_override.json"


def load_rules(locale: str, rules_dir: Path | None = None, override: Path | None = None) -> dict:
    """Locale rules from the skill; an episode may override single keys (e.g. cps_adult) in
    localization_output/subtitles/rules_override.json: {"<locale>": {"cps_adult": 6}, "_reason": "..."}.
    The user decides overrides; the applied keys are recorded under "episode_override"."""
    p = (rules_dir or RULES_DIR) / f"{locale}.json"
    if not p.exists():
        raise SystemExit(f"No subtitle rules for {locale}: create {p} from the Netflix guide for that language first.")
    rules = json.loads(p.read_text(encoding="utf-8"))
    if override and override.exists():
        o = json.loads(override.read_text(encoding="utf-8"))
        if o.get(locale):
            rules = {**rules, **o[locale], "episode_override": {"keys": o[locale], "reason": o.get("_reason", ""),
                                                                 "file": str(override)}}
    return rules


def char_len(text: str, rules: dict) -> float:
    """Length of one subtitle line using the locale's counting method."""
    m = rules.get("char_count_method", "")
    if m.startswith("full-width"):           # Japanese: full/wide/ambiguous (―, …) = 1, half-width = 0.5
        return sum(1 if unicodedata.east_asian_width(c) in ("F", "W", "A") else 0.5 for c in text)
    if m.startswith("Hangul"):               # Korean: Hangul/CJK = 1, Latin/space/punct = 0.5
        return sum(1 if (HANGUL_RE.match(c) or CJK_RE.match(c)) else 0.5 for c in text)
    return float(len(text))


def cue_chars(text: str, rules: dict) -> float:
    return sum(char_len(ln, rules) for ln in text.split("\n"))


def ms_to_srt(ms: int) -> str:
    h, r = divmod(ms, 3600000)
    m, r = divmod(r, 60000)
    s, r = divmod(r, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{r:03d}"


def ms_to_vtt(ms: int) -> str:
    return ms_to_srt(ms).replace(",", ".")


SRT_TIME = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})")


def parse_srt(text: str) -> list[dict]:
    cues = []
    for block in re.split(r"\n\s*\n", text.strip().replace("\r\n", "\n")):
        lines = block.split("\n")
        if lines and lines[0].strip() == "WEBVTT":
            continue
        idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if idx is None:
            raise ValueError(f"block without timecode: {block[:40]!r}")
        m = SRT_TIME.search(lines[idx])
        if not m:
            raise ValueError(f"bad timecode: {lines[idx]!r}")
        g = list(map(int, m.groups()))
        start = ((g[0] * 60 + g[1]) * 60 + g[2]) * 1000 + g[3]
        end = ((g[4] * 60 + g[5]) * 60 + g[6]) * 1000 + g[7]
        cues.append({"num": lines[0].strip() if idx > 0 else "", "start": start, "end": end,
                     "text": "\n".join(lines[idx + 1:])})
    return cues
