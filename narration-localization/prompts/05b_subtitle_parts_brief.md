# 字幕整集：一個語言切 4 段平行翻譯的共用 brief（範本）

Episode01 的經驗：一個翻譯子代理做整集 204 行會撐不完，改成 **每個語言 4 個翻譯子代理**（依劇情切段），
共用這一份 brief，主代理事後統一用語。把 `{...}` 換成實際值後存成
`{EP}/localization_output/subtitles/work/BRIEF_{LOCALE}.md`，每個子代理的 prompt 只有一句：
「Read {EP}/localization_output/subtitles/work/BRIEF_{LOCALE}.md and follow it. Your part: part_0N (lines A – B).
Write {EP}/localization_output/subtitles/work/{LOCALE}/part_0N.json. Do not touch any other file.」

---

```text
# Full-episode subtitle run: {LOCALE} (shared brief for the 4 parallel translators)

Base instructions = the prompt template {SKILL}/prompts/05_subtitle_translate.md
(read the text inside its ```text block and follow it), with:
- EP = {EP} ; SKILL = {SKILL}
- LOCALE = {LOCALE}, LANGUAGE = {LANGUAGE} (audience: {AUDIENCE})
- Rules file: {SKILL}/subtitle_rules/{LOCALE}.json ({RULE_SUMMARY})
- You write ONLY your own part file (range below). Format = exactly like an existing finished locale's
  work/<locale>/part_01.json (keys: locale, translator, terms, lines[{line_id, full_translation, notes}],
  cues[{cue_id, source_line_ids, text, condensation}], omitted_line_ids).

| part | lines |
|---|---|
| part_01 | {P1} |
| part_02 | {P2} |
| part_03 | {P3} |
| part_04 | {P4} (last line) |

Read the WHOLE subtitle_master.csv first (setups and callbacks cross parts). Finished locales
(work/<locale>/) show how cues were split and condensed, but translate from the Chinese, not from them.

## Fixed terms (binding for all four parts — use exactly)
| zh | {LOCALE} |
|---|---|
| 你 (narrator → viewer) | {SECOND_PERSON} |
| 博士 | {DOC} |
| 暴龍 | {TREX} |
| 回家按鈕 | {HOME_BUTTON} |
| 第一課／第二課／第三課 | {LESSON} |
| 不大不小、剛剛好 | {JUST_RIGHT} |
| 延畢兩年 (callbacks) | {YEAR_SIX} — same wording at every callback |
| 系辦的助理 | {DEPT_ADMIN} |
| 生存指南 | {GUIDE} |
| 遇到暴龍的三個求生秘訣 / 秘訣一二三 | {THREE_TIPS} |
| 第一招／第二招 | {MOVES} |
| dinosaur names | standard names in {LANGUAGE}: {DINO_NAMES} |
{MORE_TERMS}

Other new terms: put in your `terms` list; the coordinator reconciles afterwards.

## Decisions that bind every part (coordinator)
- Protagonist ("you") has NO stated gender: keep every adjective/participle about "you" gender-neutral.
- One quote style for the whole episode: {QUOTES}.
- Metric units (the English dub's imperial numbers are NOT copied).
- Lines 145–149 replay the cold open (001–005): part_04 translates them as usual; the coordinator
  copies part_01's cues over afterwards where the Chinese is identical.

## Lessons from earlier reviews (avoid)
- Don't drop the subject if the sentence then attaches to the wrong person.
- The Doc is excited, not complaining. Keep the narrator's deadpan teasing.
- No repeated word inside one cue. Keep "you" when the joke is about you.
- （停） reveals: text after a mid-line （停） is its own cue.
- Line breaks: never split article/adjective from noun or a number from its unit; don't end line 1 on a bare number.
- Taiwan-specific items: localize to the same function for the target audience; say so in notes.

## Finish
Validate: python3 {SKILL}/tools/validate_subtitles.py {EP} --locales {LOCALE}
Errors for lines OUTSIDE your range are expected (other parts in progress) — ignore them; fix every error inside your range.
Final answer: one short paragraph: file written, cue count, remaining warnings in your range, any doubts
(regionalisms you were unsure about, callbacks that must match another part).
```

## 主代理事後要做的統一（寫成程式跑，不要用手改）
1. 重播段落（145–148 ↔ 001–004）直接複製 part_01 的 cue 文字。
2. 全集掃一次：引號樣式、恐龍名大小寫、同一中文詞多種譯法（驗證程式會報 term 衝突）、
   指涉「你」的有性別形容詞（es/pt/fr/de 都要）。
3. 備份原始 part 檔到 `subtitles/backup_<locale>_before_reconcile/`（不要放在 work/ 下，會被當成語言）。
4. 審查：兩個審查子代理（A：part_01+02，B：part_03+04），用 `prompts/06b_subtitle_review_parts.md`。
