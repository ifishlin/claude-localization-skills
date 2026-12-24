# 字幕整集審查：兩個審查子代理的共用 brief（範本）

存成 `{EP}/localization_output/subtitles/work/BRIEF_review_{LOCALE}.md`。審查者 A 負責 part_01+02，B 負責 part_03+04，
各寫 `work/{LOCALE}/review_part_A.json`、`review_part_B.json`（格式同 `prompts/06_subtitle_review.md`）。

```text
# Full-episode review: {LOCALE} (shared brief for 2 reviewers)

You are a native {LANGUAGE} subtitle reviewer ({AUDIENCE}).
Method: {SKILL}/prompts/06_subtitle_review.md (scores, statuses, JSON format) — read it first.
Example of the output format: any finished work/<locale>/review_part_*.json.
EP = {EP}. Source of meaning = Chinese (subtitles/subtitle_master.csv, source_zh).
Rules: {SKILL}/subtitle_rules/{LOCALE}.json.

| reviewer | parts | file to write |
|---|---|---|
| A | part_01 + part_02 | work/{LOCALE}/review_part_A.json |
| B | part_03 + part_04 | work/{LOCALE}/review_part_B.json |

Review EVERY cue in your parts (one entry per cue). Read all four part files for context.

Already decided by the coordinator (do not flag as problems, but DO flag if applied wrongly):
- The protagonist ("you") has NO gender: every adjective/participle about "you" must be gender-neutral.
- Quote style: {QUOTES}. Dinosaur-name capitalization: {DINO_CAPS}.
- 145-01–148-01 copy 001-01–004-01 verbatim (cold-open replay).
- Metric units.

Cross-part checks (report in global_comments with cue_ids): one rendering per term; callbacks verbatim
where the Chinese repeats ({CALLBACKS}); Taiwan-specific localizations natural for the audience with the
same function; regionalisms that are not neutral — flag only real problems.
Reading-speed warnings are estimates from the English dub; flag only cues genuinely too dense.

Never edit translator files. Write only your review file.
Final answer: counts of PASS/REVISE/FAIL and the list of REVISE/FAIL cue_ids with one-line reasons.
```

主代理收到後：把每則 REVISE 的建議逐條看過，採用的直接改 part 檔的 cue text，並在 `condensation` 加 `REV1`
（gate 用這個標記判斷「REVISE 後已修正」）；不採用的在 review 檔 comments 註明理由。改完重跑
`assemble_subtitles.py`、`validate_subtitles.py`。
