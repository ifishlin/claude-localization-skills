# 去 AI 腔標準（中文版與所有外語版）

這份文件是**標準**，不是建議。任何 session、任何模型接手這個專案，都照這裡的規則判斷，不靠個人判斷。改規則只能改這份文件，而且要寫在 §9 的修訂紀錄裡。

使用者 2026-12-25 交辦：翻譯之外，也負責把中文旁白和每一種外語版的 AI 腔降下來，用跨集的歷史紀錄避免同一種說法一集一集重複；判斷標準必須寫成文件，不能依賴某個 session 的判斷。

## 1. 什麼叫 AI 腔（本專案的定義）

旁白是給人聽的。AI 腔 = 真人編劇念稿時不會那樣講、但模型一直重複的東西。只有四類算數，其他不算：

| 類 | 定義 | 例子 |
|---|---|---|
| A 口頭禪 | 可以整個刪掉而意思不變的轉場、預告、收尾、解釋標籤 | 就在這時候、其實啊、先說清楚、翻譯成人話、得出了一個結論、就這樣…了；日 そして／ちなみに／〜んだ。；德 Also／Übrigens／Das heißt；西 Bueno／Resulta que；英 Which means／That means、句首 And／So |
| B 招牌說法 | 有味道的形容、慣用語、比喻，一集用一次是亮點，用兩次是口頭禪 | 得不得了、一清二楚、像…一樣的比喻、plain as day、off the charts |
| C 節奏模板 | 同一種句子結構連續出現 | 「鋪陳＋（停）＋十字以內俏皮收尾」；三連對稱「同時…同時…同時」；比喻後再補一句解釋 |
| D 純機器字 | 真人口語幾乎不會出現的字 | 英 crucial／delve／showcase／vibrant／testament（humanizer §12 全表）；中「翻譯成人話，大概是」「某種程度上」；日「まさに」當強調詞 |
| E AI 句型 | 模型寫稿的反射句型，**不管用幾次都改**（少數有額度）。規則抄自 speak-human-tw、delete-ai、humanizer-chinese、blader/humanizer（皆 MIT），改成旁白版 | 否定對比「不是A而是B」（真實糾錯留一次，額度 2）；硬湊三項（三拍笑點不算）；解說導引「這意味著／這代表」；說教偽深度「說到底／本質上／關鍵在於」；金句公式與總結升華「這就是…的力量」「所以說…也很辛苦」；假坦白鉤子「說真的／不騙你」（額度 1）；替觀眾講情緒「你嚇壞了／倒吸一口氣」（額度 1；（停）後反應梗留）；假範圍「應有盡有」；路標預告「值得注意的是／讓我們一起來看看」；歐化翻譯腔「作為一個…／被…所…／進行了…」；裝腔驚嘆「堪稱／不可思議／有趣的是」（額度 1）；無立場「因人而異」。英日德西各有對應條目（tics.json `cat: E`，`tier: 1`） |

**旁白不算 E 類的**：短句連發（旁白本來就短句）、三拍笑點、比喻（比喻只管重複）、「你覺得呢」式收尾、（停）後的反應梗。能寫成 regex 的進 tics.json 讓程式數；硬湊三項、總結升華這種只能判斷的，靠編輯 pass 與通順審稿，報告分「量出來的」和「判斷的」。

**改動理由分四類**（報告用，使用者 2026-12-25 要求）：`用字`＝D、E、書面語，不管用幾次都改；`頻率`＝A、B 超額度、集內重複三次以上、最近兩集用過，說法本身沒錯只是太多；`節奏`＝C；`通順`＝純潤稿。另有 `回放`＝跟著原行改的重播行。

**不算 AI 腔**：專有名詞、系列固定梗（博士、回家按鈕、生存指南、T. rex）、功能詞（所以、可是、然後、und、y）、原文故意的重複（伏筆、重播、「他上次也是這麼說的」）、科學名詞。

## 2. 資料庫：兩個檔案，放 `manga_localization/phrasebook/`，git 管

### 2a. `tics.json`：黑名單（規則）

一條一個物件，欄位固定：

```json
{"id": "zh-A-012", "lang": "zh", "tier": 2, "cat": "A",
 "pattern": "就在這時候", "regex": false,
 "quota": 1,
 "evidence": "EP1~EP5 共 5 次，4 集都有（量測 2026-12-25）",
 "source": "measure", "added": "2026-12-25", "added_by": "claude/manga session",
 "status": "active"}
```

- `tier`：0 = 永遠不用（quota 0）；2 = 一集限量（quota 預設 1，下一集可以再用）；3 = **最近做完的兩集**用過就避開，再早的可以再用（比喻、招牌句，quota 1）。
- **用過不等於禁用**（使用者 2026-12-25 再次確認）：只有 tier 0 是永遠不用；tier 2、3 都只是降頻率。報告列出的 tier 3 命中也只是建議，編輯要留可以留，寫一句理由。
- **誰讓誰：不管集數，後做的避開先做的。** 做完的那一集不動；正在做的那一集避開「最近做完的兩集」（以做完的先後算，不是集數）登記的 tier-3 說法。做稿順序不限，history 以集數為鍵，任何一集隨時可 ingest；還沒定稿的集數也 ingest，標 `draft: true`，草稿改了就重新 ingest。
- `cat`：A／B／C／D／E，照 §1。E 類 `tier: 1`：quota 0 = 每次命中都改，quota N = 一集最多 N 行。
- `pattern`：字串或正則（`regex: true`）。C 類節奏用特殊 pattern：`PAUSE_SHORT_TAIL`（（停）後 ≤10 字）、`SENT_OPENER:And|So|But|Then`（句首連接詞）、`TRIPLE:同時`。
- `quota`：數字 = 每集最多次數；`"≤60%"`／`"≤10%"` = 比例門檻（C 類）。
- `source`：measure（量測）／reviewer（母語審稿子代理）／codex／user／writer（stickman 寫稿端）。
- `status`：active／retired（撤銷的不刪，改 status，§6）。

另有 `allow`（白名單）區塊：`{"lang":"zh","phrase":"回家按鈕","why":"系列固定梗"}`。

### 2b. `history.jsonl`：流水帳（事實紀錄，程式寫）

每集每語言定稿後跑 `deai_check.py --ingest`，一行一筆：

```json
{"ep":"EP3","lang":"zh","cat":"B","phrase":"像地球的棉被","lines":["S05-2"],"n":1,"ingested":"2026-12-25"}
```

存三種東西，全部由程式抓，不經人判斷：
1. tics.json 命中的（A／B／D）。
2. 集內出現 ≥2 次、長度 5～10 字（中日）或 3～4 詞（歐語）的片段，排除白名單與數字。
3. 比喻本體：中「像／就像／跟…一樣／差不多／等於」、日「〜みたい／〜のよう」、德「wie ein／als ob」、西「como un／parece」、英「like a／as … as」抓出的片語。

## 3. 一條說法怎麼進黑名單（客觀條件，缺一不可）

**自動進候選**（程式做，不用人）：
- 量測：在最近 5 集中 ≥3 集出現，或單集 ≥3 次；且不在白名單。
- 母語審稿子代理在審稿欄位 `ai_tell` 標出的句型（§5）。
- Codex 定稿審查回報 UNNATURAL 且理由含「機器」「翻譯腔」「AI」「重複」。

**候選 → 正式**（用 `prompts/09_deai_candidate_review.md` 審，一次一批）：
- A／B 類：審稿結果「可以整個刪掉或換掉而意思不變」＝ YES，且不是專有名詞或功能詞 → tier 2。比喻和慣用語 → tier 3。
- D 類：要兩個獨立來源都標（例如 measure＋reviewer，或 reviewer＋codex）→ tier 0。單一來源只能進 tier 2。
- C 類：只用比例門檻，不逐句判斷：（停）短收尾 ≤60%、句首連接詞 ≤10%、三連對稱每集 ≤1。

**中文的特例**：使用者是中文母語。中文那一頁的任何一條，使用者說「這個可以」就 retire，說「這個我討厭」就直接進 tier 2，不用審。外語照上面的條件，不問使用者（使用者 2026-12-23 定：外語用法由我們定案）。

## 4. 什麼時候跑

| 稿子 | 跑的時機 | 超標怎麼辦 |
|---|---|---|
| 中文旁白（stickman 寫） | stickman 寫完送來、配音前 | **使用者 2026-12-25 定：中文稿由我去 AI 腔並潤稿（使通順）後還給 stickman。** 收到的格式照原樣還回去（同樣的 cid、同樣行數），另附改動清單 CSV（ep、cid、原句一字不差、改句、理由）和 deai 報告。我不寫 studio，套用由 stickman 做；要不要先給使用者看，由 stickman 問使用者 |
| 英文配音稿 | 審查之後、母語語感檢查之前 | **必跑**（不是超標才跑）：編輯 pass（§5，含潤稿使通順）→ 重跑檢查 → gate G14 |
| 字幕 ja／de／es | 審查之後、母語語感檢查之前 | 同上，必跑 |
| 國際英文稿、日德配音稿 | 母語審稿之後、Codex 定稿審查之前 | 同上，必跑 |

使用者 2026-12-25 定：**每一種語言翻完都要去 AI 腔並潤稿（使通順）**，所以外語版的編輯 pass 是每份必做的步驟，不是報告超標才做；報告只決定改多少。

已配音的集數：只出報告，不改。要改就要重配，由使用者決定。

## 5. 編輯 pass 的規則（prompt 在 `prompts/10_deai_editor_pass.md`）

- 輸入：整集稿＋檢查報告＋「前兩集用過的 B／tier-3 說法」清單。
- 只做六種改法：刪 A 類口頭禪；換掉超過 quota 的 B 類；比喻後的解釋句二選一；C 類節奏打散（一半的（停）短收尾改成不是俏皮話的接法，或把（停）移走，中文版要先問製作端格長）；書面語改口語；**潤稿（使通順）：拗口、贅字、主詞不清、一句塞兩件事的，改到念得順**（中文版必做，使用者 2026-12-25 定）。
- **刪口頭禪不是剪字**（使用者 2026-12-25 糾正：「你直接拿掉就不通順了啊」）：A 類轉場詞在句子裡有接續功能，拿掉要重寫整句讓內容本身接上上一行；想不到順的改法就留原句標「待改」，不硬刪。
- **通順審稿是獨立的一關**（prompt 11）：改過的行連上下行交給另一個沒看過黑名單的母語子代理，只判順不順；不順的採它的改法，它也改不順的退回原句列給使用者。
- 絕不改：事實、數字、笑點、行數、（停）數量、譯名、畫面上有的東西。長度 ±15%。
- **換上去的說法也要過黑名單和前兩集清單**；改完自動重跑 deai_check，殘留的再改一輪，最多兩輪。
- 母語審稿子代理的 brief（prompts/04、06、08）加一個欄位 `ai_tell`：這一行有沒有機器味的句型，有就寫出那個句型。這是候選的來源之一。

## 6. 撤銷一條

- 使用者說可以（中文）。
- 連續兩集的母語語感檢查或 Codex 都沒有再標這個句型，而且它在那兩集的次數都在 quota 內。
- 撤銷 = `status: retired` 加 `retired_why`，不刪。

## 7. 門檻（起始值，跑兩集後在 §9 記錄調整）

| 項目 | 門檻 |
|---|---|
| A／B／D 類命中（扣掉白名單） | 每集 ≤10 次 |
| 集內重複片段（≥3 次） | 0 |
| 跨集重複（tier 3，上一集用過） | 0 |
| （停）短收尾比例 | ≤60% |
| 句首連接詞比例（en／de／es） | ≤10% |
| 日文「〜んだ。／〜のだ。」 | 每集 ≤3 |
| 編輯 pass 改動行數 | 不限，但每行長度 ±15% |

## 8. 基準線（2026-12-25 量測，改規則前後都用這組比）

中文 EP1～EP5（1,151 行）：A 類 44、B 類 22、保留語氣 12；（停）短收尾 EP1 34/55、EP2 17/37、EP3 28/29、EP4 32/32、EP5 25/25。
英文 EP1／EP2：句首 And／So／But／Then 22%／19%。
日文字幕 EP1／EP2：そして 22／11、〜んだ。〜のだ。 19／8；日文配音稿 EP1／EP2：13／3。
德文字幕 EP1／EP2：句首連接詞 21%／18%，Also 8／7；配音稿 11%／10%。
西文字幕 EP1／EP2：句首連接詞 23%／19%，Bueno 5。
測試（EP3 第 30～69 行，無資料庫）：命中 23 → 9，殘留裡 2 個是換成別的口頭禪（老實說、對了）。

## 9. 修訂紀錄

- 2026-12-25 建立。來源：使用者口頭交辦（「用歷史紀錄去改善」「其他語言也要去 AI」「必須寫成標準的 prompt」）、量測原型 `manga_localization/phrasebook/prototype/`。
- 2026-12-25 EP1～EP3 中文＋EP1 英日德測試後的調整：(g) §7「A／B／D 命中每集 ≤10 次」改成只列報告，**硬門檻＝超 quota 的行 0**（EP3 改完 13 種口頭禪各 1 次、全在額度內卻過不了，門檻和 quota 互相矛盾）；(h) history 加 `kind` 欄：`main`＝中文稿／英文配音稿／字幕，`fit`＝國際版配音稿，跨集只在同 kind 內比；(i) 集內重複片段：功能詞佔一半以上的歐語片段（in the lab、look at the）不算；數字核對不把「一＋量詞」（一個、一台、一隻）當數字；(j) 白名單除固定角色、道具、場景、單位外，也收**劇情回收句**（EP1「不大不小／the right size／ちょうどいいサイズ」）：程式抓到的重複是故意的就加白名單並寫 why，不改稿；(k) 配音稿（kind fit）的 verify 加 `--no-longer`：改後不得比原句長；(l) 英文長度用字數（words）算，±15%；(m) 比喻擷取：中文另抓「像一台…」「像是…」型（沒有「一樣」結尾的），「好像」當「似乎」不抓；跨集比對比喻本體時，中文字尾兩字相同（烤箱／烤箱）也算命中。
- 2026-12-25 晚，使用者看了 EP1 中文超額度的 5 行改法後糾正：「你直接拿掉就不通順了啊，你的任務不是只有去 AI，必須要通順」。原因：prompt 10 第 1 條寫「刪了就直接接下一句」、第 19 行寫「想不到就刪掉不要換」，編輯照做，結果「這時候，你聽到了水聲」變「然後你聽到了水聲」這種斷頭句。調整 (n)：prompt 10 改成「重寫整句讓內容承擔接續功能」、想不到就留原句；新增 prompt 11 通順審稿（獨立子代理、只看順不順）；`deai_check.py` 加 `fluency-prompt` 和 `fluency-parse`；§10 步驟加 5b。EP1～EP3 中文測試結果要用新流程重跑。
- 2026-12-25 晚，使用者問「你做的是同樣的字詞不要用太多，這樣算是去 AI 嗎」→ 承認只是去重複，缺句型層。使用者要我去 GitHub 找現成專案，結論「工具是我們的，眼睛借他們的」：調整 (o) 新增 §1 E 類 AI 句型（來源與授權見 §1 表、tics.json `sources.E`），五種語言共 44 條 regex；編輯 prompt 10 加第 7 條改法與旁白例外；通順審稿 prompt 11 加「像不像真人寫的」；改動理由分 `用字／頻率／節奏／通順／回放` 四類＋回放（編輯輸出格式加第三欄類別），`deai_check.py report` 產每集報告。使用者指示：做完從 EP1 跑到 EP5，每集一份報告，要分清「因 AI 用字改」和「因頻率太高改」。
- 2026-12-25 EP4 跑完發現（停）短收尾 100%：EP4 的（停）全在行尾（一格一句），程式拿下一行的第一個分句當收尾，中文句子第一分句幾乎都 ≤10 字，所以每個都算短收尾。調整 (p)：行尾（停）的收尾改看**整個下一行**；行內（停）照舊看（停）後的字。
- 2026-12-25 使用者問能不能用 AI 偵測軟體量改前改後。試了兩個開源中文偵測器（hanyu-skill、sloplint，本機跑）：五集原稿都判乾淨、改後分數不動，因為它們量文章腔，不量口頭禪頻率和通順。**使用者決定：這部分不要了。** 以後不用偵測器當成績單；成效只看 deai_check 的數字和使用者的耳朵。
- 2026-12-26 使用者定稿 EP1～EP5（透過 stickman 回覆）：交付 98 句改句採用 95 句，退回 3 句留原句。三句的教訓，寫成調整 (q)，補進 prompt 10「絕對不改」：
  1. EP1 EP1R-12-18d「那科學家又是怎麼算出暴龍有多快的呢」→改成「那除了看體重，還有什麼算法呢」：**新句漏掉了原句在講的對象**（在算暴龍的速度），觀眾聽不出在算什麼。改句必須保留原句點名的對象和動作。
  2. EP2 S10-5「太大隻的，跑得越慢」→「越大隻的，跑得越慢」：**和 EP1 教過的知識矛盾**（EP1 教「跑最快的不是最大隻的，而是剛剛好的」，不是越小越快）。改句不能和前集已教的知識或口號打架；遇到回放前集教學的句子，一律留原句。
  3. EP5 EP5-07-01d「你鬆了一口氣，問他」→「你屁股挪回來一點，問他」：**加了前文沒鋪、畫面也沒畫的動作**。換口頭禪時不能用動作描寫替代，除非分鏡描述裡有那個動作。
  其餘決定照我的版本：EP2 譯名統一「阿拉摩龍」、EP3 第 1 行「忘了關火的蒸籠」。五集中文已以定稿登記 finished（EP1 28／EP2 28／EP3 48／EP4 21／EP5 36 筆）。
- 2026-12-26 EP1／EP2 外語稿（正式英文、三種國際版音軌、日德西字幕）第一次整套跑去 AI 腔，調整 (r)：(1) 外語的集內重複把專有名詞和劇情道具（Triceratops／ヘルクリーク／Rucksack／cuentas de vidrio…）抓成重複 → `allow` 補 60 條，規則：專有名詞、恐龍名、地名、系列固定道具永遠不算重複；(2) 劇情回收句（EP1「剛剛好的體型」genau der richtigen Größe／just the right size／ちょうどいいサイズ／tamaño justo）加 allow，回放前集教學的句子不算重複；(3) `numbers()` 數字後面緊接的逗號不再算進數字（西文「en 1978, un grupo」被判成數字變了）；(4) 字幕欄一行＝同一句中文的幾條 cue 用空格接起來（日文也用空格），編輯與審稿都要求保持分段；舊字幕有「兩行合一條 cue」和「一行跨兩格」的，拆法記在 `deai_test/deliveries/langs_20261226/work/fix.py`；(5) 音軌稿舊的一格一列，照中文句子拆開，拆開接回去必須一字不差（換行當空格），切不開的手動指定；(6) 流程：中文有改的句子先重譯→七欄各自 check→編輯子代理→通順子代理→（重譯句另派母語審稿）→ingest finished；EP1 登記完才檢查 EP2 跨集（抓到 EP2 德文字幕 Schneekönig 與 EP1 重複）。Codex 定稿審查這次被自動模式擋下，待使用者批准後補送，報告已註明。
- 2026-12-25 工具實作後的調整：(a) 黑名單命中以「行」計，同一行用兩次算一次（排比不算超 quota）；(b) 和前面某行一字不差的「回放行」不計次、不改、跟原行一起改（EP1 片頭重播、EP3 重畫分鏡每句兩格）；(c) 跨集比對只看 tier 3 的 B、集內重複片段（REP）、比喻（SIM），tier 2 下一集本來就能再用；(d) 跨集字串比對最短 5 字（中日）／10 字元（歐語）；(e) （停）在行尾時，短收尾看下一行第一個分句；(f) zh-A-001「就在這時候」被「就在這時」涵蓋，退役。

## 10. 工具操作（`narration-localization/tools/deai_check.py`，`{PB}` = `manga_localization/phrasebook`）

交換格式 `lines.csv`：`ep,cid,idx,lid,text`。`idx` 是同一格第幾條 narration（studio 一格可多條），`lid` 是給子代理看的流水號。還稿時同 cid、同 idx、同行數。

```
# 0. 收稿
python3 deai_check.py extract-storyboard <storyboard.json> --ep EP4 -o EP4_zh_lines.csv      # studio 分鏡，只取 active 格
python3 deai_check.py from-csv <任意 id,text 的 CSV> --ep EP4 --id-col cid --text-col text -o EP4_zh_lines.csv
# 1. 檢查 → 2. 組 prompt → 3. 編輯子代理（整集一次，只給 prompt 檔，不給資料庫） → 4. 合回 → 5. 核對
python3 deai_check.py check  EP4_zh_lines.csv --lang zh --ep EP4 --pb {PB} -o check1.md --json check1.json
python3 deai_check.py prompt EP4_zh_lines.csv --lang zh --ep EP4 --pb {PB} --report check1.json --template prompts/10_deai_editor_pass.md -o prompt1.txt
#   子代理：Read prompt1.txt → Write reply1.txt
python3 deai_check.py parse  reply1.txt --lines EP4_zh_lines.csv -o edited1.csv
python3 deai_check.py verify EP4_zh_lines.csv edited1.csv --lang zh -o EP4_zh_v1.csv --changes changes1.csv   # 不合的退回原句
# 5b. 通順審稿（另一個子代理，只給改過的行＋上下行，不給黑名單）
python3 deai_check.py fluency-prompt EP4_zh_lines.csv EP4_zh_v1.csv --lang zh --template prompts/11_deai_fluency_review.md -o fprompt1.txt
#   子代理：Read fprompt1.txt → Write freply1.txt
python3 deai_check.py fluency-parse freply1.txt --lines EP4_zh_v1.csv --orig EP4_zh_lines.csv --reasons edited1.csv -o edited1f.csv   # 不順的行換成它的改法；「改不順」的行退回原句並列出；--reasons 把編輯標的類別帶回來
python3 deai_check.py verify EP4_zh_lines.csv edited1f.csv --lang zh -o EP4_zh_v1.csv --changes changes1.csv --report check1.json
# 6. 再檢查；殘留就用 EP4_zh_v1.csv 再走 1～5 一輪（最多兩輪）
python3 deai_check.py check  EP4_zh_v1.csv --lang zh --ep EP4 --pb {PB} -o check2.md --json check2.json
# 7. 登記：定稿 finished；還沒定稿（stickman 還會改）加 --draft；改了就重跑 ingest（同 ep+lang 舊紀錄會換掉）
python3 deai_check.py ingest EP4_zh_v1.csv --lang zh --ep EP4 --pb {PB} [--draft]
# 8. 每集報告（改前改後、改動分 用字／頻率／節奏／通順／回放 逐行列、資料庫作用、退回待決）
python3 deai_check.py report --ep EP4 --lang zh --before check1.json --after check2.json --changes changes1.csv changes2.csv --fluency freply1.txt -o {PB}/report/EP4_zh_<日期>.md
```

產出歸檔：`{PB}/changes/<EP>_<lang>_<日期>.csv`（ep、cid、idx、lid、old、new、reason）、`{PB}/report/<EP>_<lang>_<日期>.md`（最後一次 check 報告＋改動摘要）。中文：整份稿（lines.csv 同格式）＋ changes CSV ＋報告一起還 stickman。外語：verify 出來的稿寫回原 work 檔，再走原本的審查／母語／Codex。

「最近做完的兩集」= history 裡 `draft: false` 的集數依 `finished_at` 排最近兩個；draft 的集數只列「草稿撞到」提醒。
