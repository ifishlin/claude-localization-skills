---
name: narration-localization
description: Translate and localize Traditional Chinese narration for an already-finished comic-style animation or manga (fixed shots/panels with images) into a natural spoken American English voice-over script for TTS (ElevenLabs), keeping every line ID, line order, joke placement and fact unchanged. Use when the user asks to translate an episode's 旁白/台詞/對白 into English, make an English (美式英文) version, localize a dinosaur-series or stickman episode, or continue with Episode02+. Covers material checks, image-aided batch translation (PBP-VIS-NUM method), parallel translator and independent reviewer subagents, Netflix-derived dubbing rules, AI-writing-tell checks, structural validation and deliverables. Also makes multilingual subtitles (ja-JP, ko-KR, de-DE, fr-FR, es-419, pt-BR, hi-IN, id-ID …) translated directly from the Chinese in parallel per language, condensed and checked against per-locale Netflix timed-text rules; text drafts while timing is PENDING, SRT/VTT only from real timing. Not for rewriting the story.
---

# Narration localization（繁中旁白 → 美式英文配音稿）

**這是忠實的在地化翻譯，不是改編。** 劇情、分鏡、`line_id`、行數、順序、笑點位置、科學事實一律不改；只改同一行之內的英文說法。

本 skill 的檔案（`{SKILL}` = 本資料夾）：

| 路徑 | 內容 |
|---|---|
| `references/TRANSLATION_RULES.md` | **規則正本**：優先順序、禁止事項、系列設定、語言規則、AI 腔、審查評分表、配音長度、字幕、使用者決定 |
| `references/INPUT_FORMAT.md` | 給使用者看的素材準備說明 |
| `references/SOURCES.md` | 研究（Lippmann et al. COLING 2025）、Netflix 指南、humanizer 的出處和採用方式 |
| `prompts/01_translate_batch.md` | 批次翻譯指示＋結果 JSON 格式 |
| `prompts/02_review_batch.md` | 審查指示＋評分欄位 |
| `prompts/03_translator_brief.md` | 派平行翻譯子代理的範本 |
| `prompts/04_reviewer_brief.md` | 派獨立審查子代理的範本 |
| `prompts/05_subtitle_translate.md` | 字幕翻譯子代理範本＋ part 檔格式 |
| `prompts/05b_subtitle_parts_brief.md` | **一個語言切 4 段平行翻譯**的共用 brief 範本（Episode01 起的標準做法） |
| `prompts/06_subtitle_review.md` | 字幕審查子代理範本（評分、狀態、JSON 格式） |
| `prompts/06b_subtitle_review_parts.md` | 兩個審查子代理（A: part_01+02、B: part_03+04）的共用 brief 範本 |
| `prompts/07_native_pass_dub.md`、`08_native_pass_subtitles.md` | **母語語感檢查**子代理範本（英文配音稿／各語言字幕） |
| `subtitle_rules/<locale>.json` | 各語言 Netflix 字幕規則（網址、查閱日期、字數、讀速、標點、假設） |
| `templates/episode_style_sheet.md` | 每集用語表範本 |
| `templates/delivery.json` | 每集交付設定範本（dest、storyboard、locales、fps） |
| `tools/*.py` | Python 3 標準函式庫，免安裝。**`gate.py` 是總關卡，`deliver.py` 是唯一的交付方式** |
| `hooks/guard_delivery.py` | Claude Code PreToolUse hook：擋下所有不經 deliver.py 寫進交付資料夾的動作（已裝在 `~/.claude/settings.json`） |

## 預設範圍（使用者 2026-12-18 決定）

**中文旁白進來 → 交出：英文配音稿 ＋ ja-JP、de-DE、es-419 三種字幕。** 其他語言（fr-FR、pt-BR、ko-KR、hi-IN、id-ID、en-US）規則已備，使用者另外要求才做。
我們只做翻譯與在地化；配音（ElevenLabs）、剪英文成片、給出時間軸是製作端（stickman_pipeline）的工作；拿到 `timing_en.csv` 後我們才產生 SRT/VTT。

## 檢查機制（為什麼不能只靠這份說明書）

skill 只是說明書，主代理可能漏步驟。所以每一步都要留下**程式讀得到的證據**，交付前由 `gate.py` 一次檢查，`deliver.py` 只有 gate 全過才複製，hook 擋掉其他寫入交付資料夾的路。

| 關卡 | 檢查什麼 | 證據在哪 |
|---|---|---|
| G1 | 交付設定 | `localization_output/delivery.json` |
| G2–G3 | 英文稿齊全；`validate_localization.py` 重跑 0 錯誤 | `narration_en.csv`、work/ |
| G4 | 每句英文 review.status PASS、有記錄審查者、改過的行審了 ≥2 輪 | `work/batch_*.result.json` 的 `review` |
| G5 | 英文母語語感檢查：已記錄、每則都決定、採用的都套用 | `native_pass/en-US-dub/findings.json` |
| G6–G7 | 設定的每個語言都有草稿、無 stale；`validate_subtitles.py` 重跑 0 錯誤 | `subtitles/` |
| G8 | 每則字幕 PASS，或 REVISE 後已修正（condensation 含 `REV<n>`／`NATIVE-PASS`） | `subtitle_review.csv` + part 檔 |
| G9.n | 各語言母語語感檢查 | `native_pass/<locale>/findings.json` |
| G10 | 每格英文對照表與製作端目前的格子一致 | `cell_map.py --check` |
| G11 | 最新快照 = 目前的英文與字幕 | `revisions/*/snapshot.json` |
| G12 | timing PENDING 時沒有 .srt/.vtt；ESTIMATED 時檔名帶 .ESTIMATED | `subtitles/` |
| G13 | 交接說明在 `handoff/`，且寫明這次的版本 | `handoff/README.md` |

報告：`localization_output/gate_report.md`（中文，使用者可以自己掃一遍）。

## 流程

`{EP}` = 該集資料夾（含 `images/`、`dialogue_zh.csv` 或 `.txt`，可選 `image_map.csv`、`glossary.csv`、`notes.md`）。所有產出寫在 `{EP}/localization_output/`，**原始素材絕不修改**。

0. **交付設定**：照 `templates/delivery.json` 寫 `{EP}/localization_output/delivery.json`（製作端的交付資料夾 dest、storyboard.json 路徑、字幕語言、fps）。沒有這個檔，gate 不會過。
1. **檢查素材**：`python3 {SKILL}/tools/prepare_episode.py {EP}`。報告中有 Problems 就停下來告訴使用者。素材格式不對時，把 `references/INPUT_FORMAT.md` 給使用者看。
   製作端已有 storyboard 時，同時跑 `python3 {SKILL}/tools/cell_map.py {EP} --storyboard <storyboard.json>`：確認中文與製作端的格子一致（不一致 = 中文改過，改走 localization-revisions）。
2. **通讀**：讀 `TRANSLATION_RULES.md`、整集中文、`notes.md`、`glossary.csv`，記下伏筆、笑點和揭曉點。
3. **向使用者確認決定**：先看 `TRANSLATION_RULES.md` 第 9 節和第 3 節，已經決定的事不要再問。新系列或新情況才問，例如：停頓記號在 TTS 稿裡怎麼呈現、單位、角色稱呼、地區特有事物怎麼替換、畫面是否配合英文配音長度（情況 A／B）。把決定寫回第 9 節。
4. **用語表**：依 `templates/episode_style_sheet.md` 寫 `{EP}/localization_output/episode_style_sheet.md`。每個詞只能有一個譯法，不要寫「二擇一」；所有數字先換算好；跨段落伏筆的英文要寫死。
5. **試譯**（新系列或使用者要求時）：選前 10–20 格，自己看圖翻，送一個審查子代理審，再用 `assemble_outputs.py {EP} --partial` 和 `validate_localization.py {EP} --partial` 產出試譯版，請使用者確認。
6. **翻譯**：整集約 200 行、近 200 張圖，一個代理看不完。依劇情切成 3–4 段，照 `prompts/03_translator_brief.md` 平行派出翻譯子代理（背景執行）。每個代理必須實際打開圖片。
7. **核對**：全部交件後，先跑一次 `assemble_outputs.py`，用程式比對伏筆（重播段落是否逐字相同、鎖定用語是否一致），統計開場詞有沒有重複，不一致的地方直接修。
8. **審查**：照 `prompts/04_reviewer_brief.md` 派**全新的**審查子代理，每段一個（試譯的那幾段也要，gate 會查每一行有沒有記錄審查者）。審查者只寫 `work/review_NN.json`，不改譯文。完成後跑 `python3 {SKILL}/tools/merge_reviews.py {EP}`，逐條決定是否採納建議。修改要寫在 `change_reason`；不是審查者提出的改動要再送審，最多 3 輪。
   跨好幾段的零星行（例如母語檢查改過的 12 行）用一份 review 檔：`merge_reviews.py {EP} --review-file work/review_<name>.json`，程式會依 line_id 找到所在批次。
8b. **母語語感檢查**（必做，gate G5）：審查全部 PASS 之後，`python3 {SKILL}/tools/native_pass.py prepare {EP} --target en-US-dub --parts 2`，照印出的 prompt 派子代理（範本 `prompts/07`），它們只找「美國人不會這樣說」的句子，不改事實與笑點。
   回來的 JSON 存檔後 `native_pass.py record {EP} --target en-US-dub --file <json>`。**把每一則用中文列給使用者決定**（中文原文、現在的英文、建議、理由），使用者說「全部採用」或指定哪幾則後，
   `native_pass.py decide {EP} --target en-US-dub --accept-all|--accept ID,ID --reject ID=理由 --decided-by user`。
   採用的會經 `revision.py edit-en` 改進 work 檔並變成 NOT_REVIEWED → 再派一個審查子代理審這幾行 → `merge_reviews.py --review-file`。審查者對母語建議提出的反對（例如 039 "Next stop" 失去「回到」的時間感）優先於母語建議。
9. **產出與驗證**：
   - `python3 {SKILL}/tools/assemble_outputs.py {EP}`（`--pause-style break|keep|strip`，預設 ElevenLabs 的 `<break time="0.8s" />`）
   - `python3 {SKILL}/tools/validate_localization.py {EP}`（畫面配合英文配音長度時加 `--ratio 0`）
   - 有 ERROR 就修正再驗證，直到 PASS。
9b. **每格對照表**（製作端一格一個音檔時必做，gate G10）：`python3 {SKILL}/tools/cell_map.py {EP} --storyboard <storyboard.json>`。一行跨好幾格時程式會在 `cell_splits.json` 提議英文的切點並停下來；**人工確認每一段都在完整子句結尾**，把 `confirmed` 改成 true 再跑一次，產出 `narration_en_by_cell.csv`。
10. **交付**（只有這一條路）：
   1. 交接說明寫在 `{EP}/localization_output/handoff/README.md`（＋ `VIDEO_HANDOFF.md`），最上面寫這次的版本（快照標籤）和改了什麼。
   2. `python3 ~/.claude/skills/localization-revisions/tools/revision.py snapshot {EP} --label vN`。
   3. `python3 {SKILL}/tools/deliver.py {EP}`：先跑 gate，全過才複製到 delivery.json 的 dest，並寫 `DELIVERY.md`（檔案清單與 sha256）。gate 沒過就修到過，**不要繞過**（hook 也會擋）。
   4. 告訴使用者 gate 結果、人工待審的行、原文疑點（照原文翻譯的部分）、保留的取捨。要複製到別的專案時，先讀那個專案的 `CLAUDE.md`，遵守它的流程鎖和不准手改的區域。之後中文或英文有改動時，用 `localization-revisions` skill 只重做受影響的行，再走同一個交付流程。

## 多語言字幕（規格：`multilingual_subtitle_localization_codex.md`）

前提：英文配音稿已完成（上面 1–9 步）。**每個語言都直接從中文翻譯**，英文配音只用來核對觀眾聽到的內容。

1. **規則**：要做的語言在 `subtitle_rules/` 裡沒有設定檔，就先讀該語言的 Netflix Timed Text Style Guide，照現有檔案格式新增（記網址、查閱日期、假設）。
2. **模板**：`python3 {SKILL}/tools/build_subtitle_master.py {EP}` → `subtitles/subtitle_master.json/.csv`。沒有音檔時間時全部是 PENDING；有了以後加 `--timing timing.csv`（line_id,start_ms,end_ms[,status]），錄音確認和稿子一致時加 `--audio-confirmed`。**絕不假造時間。**
3. **試譯**（新語言或新系列）：選 10–20 格、1–2 種語言，照 `prompts/05` 派翻譯子代理，再照 `prompts/06` 派審查子代理，最後 `assemble_subtitles.py {EP} --trial`、`validate_subtitles.py {EP} --trial`，請使用者確認。
4. **整集**（Episode01 起的標準做法）：**每個語言切 4 段、4 個翻譯子代理平行**，共用一份 brief（範本 `prompts/05b`：固定用語表、主角「你」不分性別、引號樣式、恐龍名大小寫都先定好）→ 主代理用程式統一（重播段落複製 part_01、掃引號／大小寫／term 衝突／有性別形容詞；原檔備份到 `subtitles/backup_<locale>_before_reconcile/`，不要放在 work/ 下）→ **兩個全新的審查子代理**（A: part_01+02、B: part_03+04，範本 `prompts/06b`）→ 主代理逐條決定採納，採用的改 cue text 並在 condensation 加 `REV1` → 重新驗證，最多 3 輪。
4c. **母語語感檢查**（每個語言必做，gate G9）：`native_pass.py prepare {EP} --target <locale> --parts 1`（範本 `prompts/08`）→ `record` → 用中文列給使用者決定 → `decide --decided-by user`（採用的直接改 part 檔，標 `NATIVE-PASS`）→ 重跑 assemble/validate。
4b. **（選用）第二意見：GPT 與 Gemini**。三家的分工：Claude 負責翻譯、審查和最後決定；GPT（Codex）和 Gemini（agy）只做抽查，不直接改稿。
   - 先執行 `python3 {SKILL}/tools/second_opinion.py prepare {EP} --locale <loc>` 挑出要抽查的項目。字幕用語言代碼（例如 ja-JP），英文配音稿用 `en-US-dub`。程式會挑最值得複查的約 30 則（第一輪被要求修改、改過但還沒再審、在地化替換、（停）後揭曉），寫成 `request_NN.md`，**這一步不會送出**。
   - 把份量和內容告訴使用者。使用者對那一份說「送」或「開始」之後，才執行 `send {EP} --request <檔案> --engine codex|agy --yes`。agy 必須加 `--model <Gemini 模型>`；codex 預設用 `~/.codex/config.toml` 裡的模型（目前是 gpt-6.2-sol，effort medium）。
   - 預設分配：英文配音稿先送 GPT；字幕先送 Gemini；兩邊意見不同或最難的幾則，兩家都送。一次只送一份，每次都記錄在 `log.jsonl`。
   - 額度：codex 用 ChatGPT 方案，agy 用 Google AI Pro。不准使用 Gemini API 金鑰，也不准讀取金鑰檔；Gemini CLI 不能用。
   - 回來後執行 `compare`，判斷規則：兩家都指出的問題要改，除非改了會偏離中文原意；只有一家指出的，由 Claude 判斷；還是不確定的，列給母語者看。每一則都要記下理由，改完重新驗證。
5. **組裝與驗證**：`python3 {SKILL}/tools/assemble_subtitles.py {EP}`、`python3 {SKILL}/tools/validate_subtitles.py {EP}`。有時間軸後再加 `--fps <幀率>`（驗證可再加 `--video-ms <影片長度>`）才會輸出並檢查 SRT/VTT；ESTIMATED 時間的檔名會帶 `.ESTIMATED`。
6. **交付**：走上面第 10 步（handoff/ → snapshot → `deliver.py`）。回報驗證結果、REVIEW_REQUIRED 清單、各語言的取捨與精簡紀錄；提醒使用者 AI 審查不等於母語人士審查。
7. **有時間軸之後**：製作端是 studio 一格一個音檔時，時間軸自己算：`python3 {SKILL}/tools/timing_from_render.py <render job .json> <同名 .en.srt> {EP}/localization_output/narration_en_by_cell.csv {EP}/localization_output/subtitles/timing_en_<job>.csv --video-ms <片長>`（格起訖＝render 格長累加；一格多句的切點＝英文 SRT 的字位置；片尾彩蛋格＝片尾名單後第一則英文字幕）。先逐格確認英文 SRT 的字和配音稿一致、看 WARN，再 `build_subtitle_master.py {EP} --timing timing_en.csv [--audio-confirmed]` → `assemble_subtitles.py {EP} --fps <fps>` → `validate_subtitles.py {EP} --fps <fps> --video-ms <長度>` → snapshot → `deliver.py`（gate G7 會自動改用時間軸模式檢查）。

產出在 `{EP}/localization_output/subtitles/`：`subtitle_master.*`、`drafts/<locale>_draft.csv`、`subtitle_review.csv`、`subtitle_manifest.json`、`glossary_subtitles.csv`、`subtitle_rules/`、`subtitle_validation_report.md`，有時間軸才有 `<locale>.srt/.vtt`。中間檔在 `subtitles/work/<locale>/`，試譯在 `subtitles/trial/`。

## 「中文長度」配音稿（中文版影片加外語配音軌；英文 fit125、日文 dub_ja、德文 dub_de）

做法、字數算法、預算規則、日文 TTS 讀音政策（哪些字交稿前就改成假名、哪些保留、新字怎麼判斷）全部在 `references/DUB_FIT_SCRIPTS.md`。原則：稿子遷就畫面（每格 ≤ budget_chars 的 90%），從中文翻，格數一一對應；**讀音與用法問題由我定案，不問使用者，不留給試聽**（使用者不是該語言母語者，2026-12-23 明說），拿不準就送 Codex 一則小請求再定案。**Codex 審查是必經步驟（使用者 2026-12-23 定）：有疑慮的地方要送 Codex，交稿前的最終版也一定要整份送 Codex 審一次**，審完才交製作端；做法在 `references/DUB_FIT_SCRIPTS.md` §5 與 §7。製作端只回「超速格號／回譯 LOSS 格號／Whisper 念錯的字」，我只改那幾格。**稿子已配過音之後才改的（含 Codex 定稿審查），每個改動格由我標「必配／可不配」，清單和新稿一起交，不問使用者、不丟給製作端判斷**（使用者 2026-12-29 定；標準在 `references/DUB_FIT_SCRIPTS.md` §7a）。

## 每集的三個步驟（使用者 2026-12-25 定，順序固定）

1. **中文潤稿**：stickman 送中文稿 → 去 AI 腔＋潤稿（`references/DEAI_STANDARD.md`、`prompts/10`）→ 整份照原格式還他＋改動清單＋報告。
2. **英文版影片**：從步驟 1 的產物翻英文配音稿＋西／日／德字幕（不受時間限制，本檔主流程）。
3. **國際版影片**：從步驟 1 的產物＋budget.csv 寫國際英文稿、日文、德文配音稿（中文長度，`references/DUB_FIT_SCRIPTS.md`）。

**2 和 3 的輸入永遠是 1 的產物。使用者每次改動文稿，都必須重走步驟 1**，再用 `localization-revisions` 只重做 2、3 受影響的行。中文沒潤完不翻。

**每一種語言翻完都必須去 AI 腔＋潤稿（使通順）**（使用者 2026-12-25 定）：英文配音稿、西／日／德字幕、國際英文稿、日德配音稿，每一份在審查之後、母語語感檢查之前，都跑 `deai_check.py` ＋ `prompts/10` 的編輯 pass（六種改法，含潤稿），改完重跑檢查，再進母語檢查與 Codex 定稿審查。沒跑過的不算定稿。

## 去 AI 腔（中文版與所有外語版，使用者 2026-12-25 交辦）

標準在 `references/DEAI_STANDARD.md`：AI 腔的四類定義、資料庫兩個檔（`manga_localization/phrasebook/tics.json` 黑名單、`history.jsonl` 流水帳）、一條說法進出黑名單的客觀條件、什麼時候跑、門檻、基準線。**判斷一律照那份文件，不靠 session 的個人判斷**；要改規則只能改那份文件並記修訂。prompt：`prompts/09_deai_candidate_review.md`（候選審查）、`prompts/10_deai_editor_pass.md`（整集編輯）。工具：`tools/deai_check.py`（待建；原型在 `manga_localization/phrasebook/prototype/`）。**中文稿：stickman 送來 → 我去 AI 腔＋潤稿（使通順）→ 整份照原格式還給他，附改動清單與報告**（使用者 2026-12-25 定）；不碰 studio。中文黑名單使用者的意見優先，外語不問使用者。

## 產出（`{EP}/localization_output/`）

`narration_en.csv`（主交付）、`narration_en.txt`（TTS 用）、`localization_review.csv`、`glossary.csv`、`validation_report.md`，以及中間檔 `input_manifest.csv`、`batches/`、`work/`、`episode_style_sheet.md`。試譯版放在 `trial/`，不會覆蓋正式版。

## 經驗（Episode01，2026-12-06）

- 用語表寫「二擇一」，結果平行翻譯的代理各選一邊（鴨嘴龍的譯法）；以使用者的 glossary 為準。
- 分開翻譯的段落容易重複同一個開場詞（"Turns out" 出現 4 次、"Actually" 3 次），核對時要統計。
- 同一個中文詞出現在笑點和科普段落時，英文要用同一個說法，否則笑點接不上（「快走」→ power walk）。
- 審查者會挑出原文本身的問題（數字前後不一致、圖文不符）：照原文翻譯，只回報給使用者。
- 審查者的「suggested_fix」大多可以直接採用；但若是改了中文原意或加了內容，就不採用。
- 給 TTS 的稿子不用全大寫（可能被逐字母念出），不用破折號（會多出原文沒有的停頓）。

## 經驗（Episode01 第二輪，2026-12-15 ～ 12-18）

- 製作端會在我們翻完後拆格（184 → 190 格），中文一字不改。先比對格子再動手，跨格的英文要在完整子句切開（`cell_map.py`）。
- 母語語感檢查抓到的是「審查 PASS 但不像母語」的句子（英文 12／204、日 5、德 5、西 待補）。它和審查是兩回事，不能互相取代；母語建議再送審時，審查者可以否決（039）。
- 一個語言 4 段平行翻譯時，各段會自己決定引號、大小寫、性別用法，一定要事先在 brief 裡定死，事後再用程式掃一次。西班牙文「你」的性別是最容易漏的（9 處）。
- 試譯那幾行（001–015）沒有記錄審查者，到 gate 才被抓出來補審。每一行都要有 `review.reviewer`。
- 我曾在沒有任何程式檢查的情況下用 rsync/Edit 直接寫進交付資料夾。現在 hook 會擋；要交付就跑 `deliver.py`。
- 回覆使用者一律繁體中文；我曾連續幾則寫成英文還把問題推給使用者的畫面。
