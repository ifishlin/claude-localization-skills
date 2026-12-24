# claude-localization-skills

Claude Code 的 skill，放在 `~/.claude/skills/`。這個 repo 只收自己寫的兩個在地化 skill；資料夾裡其他 skill（第三方、claude.ai 同步的）被 `.gitignore` 排除。

| skill | 用途 |
|---|---|
| `narration-localization/` | 中文旁白 → 英文配音稿、多語字幕、「中文長度」日文／德文配音稿；gate、deliver、hook、工具、prompt、字幕規則 |
| `localization-revisions/` | 交付後的改版：只重做受影響的行 |

安裝：clone 到任何地方，把兩個資料夾放（或 symlink）到 `~/.claude/skills/`。
