#!/usr/bin/env python3
"""Claude Code PreToolUse hook: deliverables reach the production project only through deliver.py.

Blocks Write/Edit/MultiEdit/NotebookEdit whose file_path is inside a delivery folder
(a path segment matching localization_<2-letter language>[-region], e.g. .../localization_en/...),
and Bash command SEGMENTS (split on ; && || |) that write into such a folder:
  - a redirect (> or >>) in a segment that names the folder,
  - cp / mv / rsync / install / ln whose LAST argument is in the folder (reading FROM it is fine),
  - a segment whose program is tee, touch, mkdir, dd, truncate, sed -i, python, perl, ruby, node,
    sh/bash/zsh and that names the folder,
unless the whole command runs deliver.py.
Our own working folder is localization_output/ and is never blocked.

Exit 2 + stderr = block (Claude sees the message). Exit 0 = allow. Stdlib only, no side effects.
"""
import json
import re
import sys

PROTECTED = re.compile(r"/localization_[a-z]{2}(-[A-Za-z0-9]+)?(?=/|$|[\s'\"`;)])")
SPLIT = re.compile(r"\s*(?:;|&&|\|\||\|)\s*")
WRITE_PROGS = {"tee", "touch", "mkdir", "dd", "truncate", "python", "python3", "perl", "ruby", "node", "sh", "bash", "zsh"}
COPY_PROGS = {"cp", "mv", "rsync", "install", "ln"}
MSG = ("交付資料夾（localization_<lang>/）只能透過 deliver.py 寫入：\n"
       "  python3 ~/.claude/skills/narration-localization/tools/deliver.py <EP>\n"
       "deliver.py 會先跑 gate.py，全部通過才複製。要改 README/VIDEO_HANDOFF，"
       "改 <EP>/localization_output/handoff/ 裡的來源檔，再交付。")


def segment_writes(seg: str) -> bool:
    if not PROTECTED.search(seg):
        return False
    if re.search(r"(?<![0-9&])>{1,2}(?!&)", seg):
        return True
    toks = seg.split()
    while toks and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]) or toks[0] in ("sudo", "env", "nohup", "time")):
        toks.pop(0)
    if not toks:
        return False
    prog = toks[0].rsplit("/", 1)[-1]
    if prog in WRITE_PROGS:
        return True
    if prog == "sed" and "-i" in toks:
        return True
    if prog in COPY_PROGS:
        args = [t for t in toks[1:] if not t.startswith("-")]
        return bool(args) and bool(PROTECTED.search(args[-1]))
    return False


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    tool = data.get("tool_name", "")
    ti = data.get("tool_input") or {}
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = str(ti.get("file_path") or ti.get("notebook_path") or "")
        if PROTECTED.search(path):
            print(f"[guard_delivery] 擋下 {tool} → {path}\n{MSG}", file=sys.stderr)
            return 2
    elif tool == "Bash":
        cmd = str(ti.get("command") or "")
        if "deliver.py" in cmd or not PROTECTED.search(cmd):
            return 0
        for seg in SPLIT.split(cmd):
            if segment_writes(seg):
                print(f"[guard_delivery] 擋下會寫入交付資料夾的指令段：{seg.strip()[:120]}\n{MSG}", file=sys.stderr)
                return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
