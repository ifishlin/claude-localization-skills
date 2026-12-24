---
name: localization-revisions
description: Handle changes AFTER a localization was delivered — the Chinese narration was edited (lines changed, added, deleted, pauses moved) after the English dub or subtitles were made, or the English dub script was edited after the multilingual subtitles were made. Finds exactly which English lines, TTS clips and subtitle cues are affected, keeps everything else, and re-does only the affected parts. Use when the user says 中文改了/旁白改了/英文改了/要重配嗎/要重翻嗎/修改台詞/改版, or before re-running any part of narration-localization on an episode that already has deliverables. Works on top of the narration-localization skill.
---

# 改版處理（交付後的修改）

**原則：只重做受影響的行，不整集重翻，也不整集重配。** 先比對差異，列出影響範圍給使用者看，使用者同意後才動手。

工具：`python3 {R}/tools/revision.py`（`{R}` = 本資料夾），用的是 narration-localization 的程式（`{NL}` = `~/.claude/skills/narration-localization`）。`{EP}` = 該集資料夾。

## 0. 每次交付後先拍快照

```
python3 {R}/tools/revision.py snapshot {EP} --label v1
```

快照存在 `{EP}/localization_output/revisions/v1/`，內容包括：每行的中文、英文、時間軸、各語言的字幕，以及當時的 work 檔案備份。之後所有比對都以快照為基準。**沒有快照就無法精準比對**，這時先為目前的狀態拍一張快照，再請使用者提供修改前的中文。

## 1. 情況一：中文改了（英文已配音、字幕已做）

1. 使用者改的是 `{EP}/dialogue_zh.csv`，這是他們的原稿，我們不改。改完後執行 `python3 {NL}/tools/prepare_episode.py {EP} --force`，重建 manifest 和 batches。
2. `python3 {R}/tools/revision.py diff {EP} --base v1`，會產生 `revisions/diff_v1.md`。差異分成以下幾類：

   | 類型 | 意思 | 英文配音稿 | TTS | 各語言字幕 |
   |---|---|---|---|---|
   | content | 內容改了 | 重翻該行 | 重配該行 | 重翻對應的 cue |
   | pause | （停）的數量改了 | 重翻，重新放停頓 | 重配該行 | 重翻 |
   | punct | 只改標點 | 保留，看一下語氣 | 不用重配 | 不用改 |
   | added | 新增一行 | 翻新行 | 配新行 | 新 cue |
   | removed | 刪掉一行 | 刪除 | 刪除該段音檔 | 刪除 cue |

   - 同一格內新增或刪除行，後面的編號會跟著位移（例如 009-02→009-03）。比對是依格號和中文內容配對，不是只看編號，所以位移的行會被正確辨認為「沒改」。
   - 「possible callbacks」欄列出跟改動行相似的其他行，可能是伏筆或重播段落。要人工判斷它們要不要一起改。
3. 把差異報告摘要給使用者看，等使用者同意。
4. `python3 {R}/tools/revision.py carry {EP} --base v1`：
   - 英文：沒改的行搬進 `work/batch_00.result.json`（保留原本的審查紀錄）；要重翻的行寫成 `batches/batch_R1.json`。舊的 work 檔備份在 `revisions/v1/work_before_carry/`。
   - 字幕：各語言 part 檔裡的編號會自動改到新編號。要重翻的 cue 標成 `stale`，舊文字留在 `old_text`；新增的行會放一個空白的 stale cue。驗證程式遇到 stale 就報錯，所以沒處理完不會被當成完成。
5. 英文：照 narration-localization 的 `prompts/01`、`03` 翻譯 `batch_R1`，結果寫到 `work/batch_R1.result.json`；照 `prompts/04` 送審，審查結果寫到 `work/review_R1.json`，再跑 `merge_reviews.py {EP} --batches R1`。接著跑 `assemble_outputs.py`、`validate_localization.py --ratio 0`。
6. 字幕：跑 `build_subtitle_master.py`，然後每個語言派一個子代理，**只重翻 stale 的 cue 和行**（寫回原 part 檔，刪掉 stale 旗標），再送審、跑 `validate_subtitles.py` 和 `assemble_subtitles.py`。
7. 再跑一次 `diff`，第 3 節「TTS clips to regenerate」裡標 READY 的就是要重配的行。
8. 重翻的行／cue 也要過母語語感檢查（`{NL}/tools/native_pass.py`，只針對改動的 ID 即可，但 findings.json 要更新成 done）。
9. 製作端一格一個音檔時，重跑 `{NL}/tools/cell_map.py {EP} --storyboard <storyboard.json>`（跨格的行要重新確認切點）。
10. 全部完成後：更新 `localization_output/handoff/README.md`（寫明新版本與改動）→ `snapshot --label v2` → `python3 {NL}/tools/deliver.py {EP}`。gate 會重新檢查全部關卡，沒過就不會複製。

## 2. 情況二：英文配音稿改了（字幕已做）

例如試聽 TTS 後想換個說法。

1. 用 `python3 {R}/tools/revision.py edit-en {EP} --line 020-01 --text "..." --reason "..."` 修改。這個指令改的是 work 檔，不是 narration_en.csv，否則下次組裝時修改會被覆蓋。審查狀態會變成 NOT_REVIEWED，所以要送審。
2. 跑 `assemble_outputs.py`，再跑 `revision.py diff`：
   - **TTS**：只重配列出的行。
   - **字幕：不用重翻**。字幕是從中文翻的，英文換個說法不會影響字幕。只有 `av_check` 列出的 cue 要對照新的英文，確認沒有矛盾。如果英文裡的數字變了，報告會用 ⚠ 標出，這種一定要看。
   - **時間軸**：重配的行長度會變，從那一行開始，之後的字幕時間都要重新對齊。字幕文字不用改，有了新音檔後，跑 `build_subtitle_master.py --timing` 和 `assemble_subtitles.py --fps` 就會自動重新計算。

## 3. TTS 重配的注意事項

- TTS 最好一行一個音檔，這樣才能只重配改動的那一行。stickman_pipeline（EP1R）目前是**一格一個音檔**：一行有改動時，要重配**那一行所在的整格**，再重新剪接，並更新那格之後的時間軸。如果是整集一次產生，就只能整段重做，或請使用者自己剪接。
- 重配時要用同一個聲音、同一組設定（ElevenLabs 的 voice、model、stability 等）。產生後，和前後兩行一起試聽，確認音色和語氣接得上。
- 產生 TTS 要花 ElevenLabs 點數，必須先取得使用者同意。

## 4. 回報給使用者

- 改了哪些行、要重翻幾行、要重配幾段、各語言要重翻幾則字幕。
- 有哪些可能的伏筆需要使用者決定要不要一起改。
- 沒受影響的部分保留原狀，原有的審查結果仍然有效。
