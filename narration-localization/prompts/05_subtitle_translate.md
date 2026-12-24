# 提示詞 5：字幕翻譯（每個語言一個翻譯子代理）

依據 `multilingual_subtitle_localization_codex.md` 步驟 ①④⑤⑥⑦。每個語言派一個翻譯子代理（背景執行，語言之間平行）。先把 `{...}` 換成實際值，再當成 Agent 的 prompt 送出。

- **語意來源是中文**，英文配音稿只用來核對「觀眾聽到的內容」，不能當中介語言轉譯。
- 試譯時把 `{LINE_RANGE}` 設成一小段（例如 `001-01`–`020-01`），正式時設成整集。
- 輸出格式見 `tools/assemble_subtitles.py` 開頭說明；本檔下方有完整範例。

---

```text
You are a professional audiovisual subtitle localizer, native-level in
{LANGUAGE} ({LOCALE}). Create {LOCALE} subtitles for {EPISODE}, lines
{LINE_RANGE}. You are the only translator for this language; other
languages are done by other people in parallel, NOT from your work.

Use the Traditional Chinese source narration as the main reference for
meaning and creative intent. The final English dub script (final_audio_text)
tells you what the viewer HEARS: your subtitle must not contradict it, but do
not translate from the English. Do not translate only from an intermediate
English file.

Read first, fully, in this order:
1. {SKILL}/references/TRANSLATION_RULES.md sections on series rules, humor,
   user decisions (§9) — they bind the subtitles too, except units: subtitles
   use METRIC (Netflix rule for all these languages), the English dub's
   imperial numbers are NOT to be copied.
2. {EP}/localization_output/episode_style_sheet.md (callbacks, reveal lines,
   locked facts) and {EP}/glossary.csv (canonical names; give each its
   standard {LANGUAGE} name — e.g. the dinosaur's scientific/popular name
   used in {LANGUAGE} — and keep ONE rendering for the whole episode).
3. {SKILL}/subtitle_rules/{LOCALE}.json — binding limits: max
   {MAX_CHARS} chars/line (counting: {COUNT_METHOD}), max 2 lines/cue, reading
   speed {CPS} chars/sec, forbidden punctuation, number/punctuation rules.
4. The whole subtitle master {EP}/localization_output/subtitles/subtitle_master.csv
   (columns: line_id, shot_id, source_zh, final_audio_text,
   est_audio_seconds, context_notes, visual_context). Read the WHOLE episode
   before translating: setups, callbacks and reveals matter.
5. Images only when context_notes/visual_context are not enough to resolve
   a reference or a visual joke: {EP}/images/<shot>.png. If image and
   narration disagree, follow the narration. Never add what the narration
   does not say.

For every narrated line in {LINE_RANGE}:
A. full_translation: a faithful, natural, UNCONDENSED {LANGUAGE} rendering
   of source_zh (plot, facts, numbers, person, register, humor intact).
   Localize idiom and word order freely; do not imitate Chinese or English
   sentence structure. "（停）" is a timing pause: never write it.
B. cues: subtitle events derived from A. Condense only filler, redundancy
   and non-essential repetition; keep events, cause/effect, facts, numbers,
   emotion and punchlines. Split long lines into several cues; you may join
   two short ADJACENT lines of the same shot into one cue. Every cue lists
   its source_line_ids (consecutive, in order).
   - Reveal timing: when source_zh has a mid-line （停） before a punchline,
     put the punchline in its own cue (e.g. 005-02.1 setup, 005-02.2 reveal).
     Never move later information into an earlier cue; never join a line
     with the next one if that leaks a reveal or crosses a shot change.
   - Reading speed budget: a cue for one line may hold about
     {CPS} × est_audio_seconds characters in total (estimate only; the dub
     is English, timing is PENDING). If a line cannot fit without losing
     meaning, keep the meaning and say so in "condensation".
   - Line breaks: break at natural phrase boundaries, keep phrases intact,
     bottom-heavy pyramid preferred; no trailing spaces.
   - No translator notes, brackets, source text or speaker labels in text.
   - cue_id = "<first line_id>.<n>", n = 1, 2, … within that line.
C. Record every localization choice (units, culture-specific items, puns,
   anything ambiguous) in the line's "notes" and every condensation of real
   content in the cue's "condensation". Do not add jokes that are not there.
D. Lines with empty source_zh have no subtitles; do not list them.

Write {PART_COUNT} JSON files, in story order, split at scene boundaries:
{EP}/localization_output/subtitles/work/{LOCALE}/part_01.json … (format
below; write with the Write tool; then check each parses with python3 -c
"import json,sys; json.load(open(sys.argv[1]))" <file>).
{SECTION_NOTES}

Then run, and fix every ERROR it reports for {LOCALE} (warnings: fix when
cheap, otherwise explain in condensation):
python3 {SKILL}/tools/validate_subtitles.py {EP} --locales {LOCALE} {TRIAL_FLAG}

Report back concisely: files written; the validator summary; the term list
you chose for glossary names; lines where you were genuinely unsure (with
the alternative); jokes/puns that could not be kept and what you did.
```

## part 檔格式

```json
{
  "locale": "de-DE",
  "translator": "claude-subagent-de-DE",
  "terms": [{"zh": "暴龍", "en": "T. rex", "target": "T. rex"}],
  "lines": [
    {"line_id": "005-02", "full_translation": "…（未精簡的完整譯文）", "notes": ""}
  ],
  "cues": [
    {"cue_id": "005-02.1", "source_line_ids": ["005-02"], "text": "Zeile eins\nZeile zwei", "condensation": ""},
    {"cue_id": "005-02.2", "source_line_ids": ["005-02"], "text": "Pointe", "condensation": ""}
  ],
  "omitted_line_ids": [{"line_id": "...", "reason": "pure sound effect, no meaning"}]
}
```

`{SECTION_NOTES}` 可填：該語言的特別提醒（例如 ja-JP 讀速只有每秒 4 字，要大幅精簡；ko-KR 行尾不加句號；fr-FR 標點前加空格）、試譯範圍的特殊行。

## 交件後由主代理處理

1. 用 `validate_subtitles.py` 再驗一次（不要只相信子代理的回報）。
2. 檢查 `terms` 是否跟 glossary、跟其他語言的同一事物對得上（例如每個語言都把同一種恐龍譯成該語言的標準名）。
3. 派審查子代理（`06_subtitle_review.md`）。
