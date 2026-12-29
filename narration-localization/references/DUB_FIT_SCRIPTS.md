# 「中文長度」配音稿（英文 1.25 倍稿＝**國際英文稿**（使用者 2026-12-25 改的叫法，資料夾仍叫 fit125／fit_en_work/EPx）、日文配音稿、德文配音稿）

用途：中文版影片要加一條外語配音軌，畫面和格長不變，所以每一格的外語稿必須「塞得進」那格的時間。和正式英文配音稿（畫面跟著英文音長走）不同，這裡是**稿子遷就畫面**。製作端（stickman／voice_training）負責 TTS、量速度、剪片；我們只寫稿、改稿。EP1、EP2 英文（`fit125/`）與日文（`dub_ja/`）都用這套做法。

## 1. 輸入：製作端給的 `budget.csv`

| 欄 | 意思 |
|---|---|
| cid | 格號（studio 的 cell id，例如 S08-10、c4fa9da） |
| zh | 該格中文（含「（停）」） |
| zh_sec | 中文配音長度 |
| en_ref | 正式英文稿（只拿來看在地化點，不拿來翻） |
| room_sec | 這格可用的秒數 |
| budget_sec | room_sec × 1.25（允許加速 1.25 倍） |
| budget_chars | budget_sec × 每秒字數（日文 5.5；英文用字數） |
| clip | yes = 動作鏡頭，順序必須照中文 |

## 2. 輸出：`script.csv`，欄位 `cid,text,chars,budget_chars,note`

- 格數一一對應，不併格不拆格，順序照 budget.csv。
- **從中文翻**，不是從英文稿翻。en_ref 只用來確認在地化決定（人名、笑點處理）和前集的呼應。
- `(pause)` 放在中文「（停）」的位置，數量相同。送 TTS 前由製作端移除或換成停頓標記。
- clip=yes 的格：動作順序一字不換（看按鈕→看石頭→塞回去，就照這個順序）。
- note 欄寫每一個在地化與 TTS 決定（例：「至於錢嘛」→バイト代は？；TTS：三日→みっか），讓回譯檢查員知道那是刻意的。

### 字數算法（必須和製作端一致）

`len(text.replace('(pause) ', '').replace('(pause)', ''))`，**含標點，不含 (pause) 標記**。EP1 日文第一版用「只數假名漢字數字」的算法，結果 17 格實測超速；EP2 改用這個算法，只剩 1 格。

### 預算規則

- 寫稿時每格壓在 **budget_chars 的 90% 以內**（ElevenLabs 聲音 Four 念日文實測每秒 5～6.6 字，5.5 字／秒的預算偏樂觀）。
- 製作端實測 >1.3 倍的格，照他給的字數上限縮稿，不硬加速。縮的是細節和重複，不縮數字、笑點、呼應。
- 檢查腳本範例：`Episode02/localization_output/dub_ja/ep2_check.py`（格數對應、(pause) 數量、≤0.9×budget）。

## 3. 日文稿寫法

- 底稿 = 該集已審、已母語檢查的 ja-JP 字幕 `subtitles/work/ja-JP/part_*.json` 的 `full_translation`，逐格濃縮；不是重新翻。
- 口吻：對觀眾「君」＋常体；片尾致謝可改敬體。
- 數字：年份、重量、時速、公里用阿拉伯數字＋漢字單位（6600万年、5トン、時速1600キロ）；小數量用漢字或訓讀假名（三つ、二年、三回に二回、ひと袋）。
- 固定譯名：ティラノサウルス／追逐中的暴龍＝ヤツ、博士、カモノハシ竜、ロッキー（甲龍「石頭」）、ナノティラヌス、『地底旅行』、学科事務室の職員（系辦助理）、唐揚げ（雞排）、一時停止／再生（定格／解除定格）、前回参照（見上集）。
- 不提前破梗（14-15「逃げ出した」→「走り去った」）。
- 慣用語歧義要避開（「口だけで」→「そいつの口は、それだけで君の体より大きい」）。

## 4. 日文 TTS 讀音政策（**由我決定，不問使用者，不留給試聽**）

使用者不是日文母語者，無法判斷讀音或在地化用法（2026-12-23 連說三次）。所以每一個讀音疑慮都要在交稿前定案，附理由；只有製作端 Whisper 檢查**實際**念錯的字才再改。

### 4a. 交稿前就改掉（錯誤讀法在 TTS 上常見，改法字數幾乎不變）

| 原寫法 | 改成 | 原因 |
|---|---|---|
| 三日前／三日後／三日ぶり | みっか前／みっか後／みっかぶり | さんにち |
| 一粒一粒 | ひと粒ひと粒 | いちりゅう |
| 一袋／二袋目／一晩 | ひと袋／ふた袋目／ひと晩 | いちたい／にたい |
| 二人 | ふたり | ににん |
| 一役買った | ひと役買った | いちやく |
| 出所後 | 刑務所を出たあと | でどころ |
| 博士（角色） | はかせ | はくし（Whisper 轉寫成漢字看不出念哪個，所以 EP1「通過」不算證據） |
| 火口 | かこう | ひぐち／ほくち |
| 獄中で | 服役中に | 聽感生硬（Codex 意見） |
| 何億粒もが | 何億もの粒が | 一聽難懂（Codex 意見） |
| 後（單獨，あと） | あと | ご／のち |
| 金（かね） | 一円も／お金 | きん |
| 金づち | かなづち | きんづち |
| 空（單獨，そら） | 頭上／上空／夜空／空振り | から／くう |
| 臭い | におい | くさい |
| お札 | 現金 | おふだ |
| 秘訣 | コツ | Whisper 聽成 みけつ（EP1 實測） |
| 嗅球 | きゅうきゅう | 冷僻漢字 |
| 角（つの） | ツノ | かく |
| 縁（ふち） | ふち | えん |
| 30キロ台 | 30キロ以上 | 台 讀法不穩 |
| 頓號夾數字「二、三歩」 | 二三歩／一歩二歩 | 頓號被念成停頓 |

### 4b. 保留原寫法（已實測通過，或只有一種常用讀法）

博士（はかせ，EP1 全集 Whisper 通過）、君（きみ）、ヤシ、6600万年、西元年（1980年）、キロ 前的數字、その1～その5、1割／8割、4分の3、4階建て、火口（かこう）、大波（おおなみ）、全形冒號「講義その1：」（不會被念出）、外來語全名與常見簡稱並用（トリケラ／トリケラトプス）。

### 4c. 新字的判斷規則

1. 查這個漢字有沒有第二種常見讀法；有，而且錯的那種是「音讀 vs 訓讀」或「數字＋量詞」類型 → 改成 4a 型的假名或白話。
2. 只有一種常用讀法 → 保留。
3. 拿不準 → 送 Codex 一則小請求（一次一份、記 `manga_localization/codex_requests.log`，使用者已於 2026-12-23 同意這類請求），拿到意見後自己定案，寫進 note 欄和本檔 4a／4b。做法見 §7。
4. 絕不在回報裡寫「先試聽再決定」或「請使用者決定」。

## 4d. 德文稿寫法與 TTS 政策（ElevenLabs v4，聲音 Zhao＝英文母語聲音念德文）

- budget_chars = room_sec × 1.25 × 14 字元／秒（含空格標點，不含 (pause)）。德文比中文長很多：EP1 字幕底稿 153/190 格超過九成、EP2 142/151 格，**一定要濃縮**，不是改寫字幕。平均壓到預算 80% 左右。
- 底稿 = 該集 de-DE 字幕 `full_translation`（用 `narration_en_by_cell.csv` 的 cell↔line_id 對上），譯名照字幕 terms：der Doc、T. rex、Ankylosaurus、Edmontosaurus（首次 Entenschnabelsaurier, Edmontosaurus）、Nanotyrannus、Rocky（EP2 甲龍）、der Stein（EP1 甲龍）、Powerwalking、einen Haken schlagen、der Knopf／Nach-Hause-Knopf、Überlebenshandbuch／Handbuch、Prüfungsamt、Schnitzel、Druckwelle、Überschallknall、Duell-Dinosaurier、Morosow、Galilei。
- 口吻：du，兩集一致；旁白講故事，不是字幕。濃縮手法：去掉 「und」「dann」「also」 之類的連接詞、用名詞片語（「Kamera, Probenbeutel und ein Knopf voller Klebeband.」）、把從句切成短句。
- TTS 寫法：km→Kilometer、km/h→Stundenkilometer、km/s→Kilometer pro Sekunde、%→Prozent、°C→Grad；年份用文字（neunzehnhundertzwei、zweitausendsiebzehn）；小整數和重量速度用數字（90 Kilo、2700 Kilo、24 bis 32 Stundenkilometer、66 Millionen Jahre）；序數標號不用冒號（「Lektion eins.」「Tipp eins.」「Erstens, Rechnungen.」）；避免連字號複合詞（T.-rex-Skelett → Knochen eines T. rex）；T. rex 全集統一寫「T. rex」（Zhao 實測念得連貫，句點不會變停頓，不必改 T-Rex）；數字一律拼字（zweihundert bis hundertfünfundvierzig Millionen、Tempo vierundzwanzig），預算不夠就用「Tempo ＋ 數字」省掉 Stundenkilometer；不用省略號、不用 „“ 引號（直接不加引號）。
- 檢查腳本：`de_check.py <base.json> <draft.py> [--write script.csv]`（scratchpad；格數、(pause)、≤0.9×budget、縮寫與敬稱掃描）。
- 審稿：一個德語母語審稿子代理（WRONG／LOSS／UNNATURAL／TTS／DU），只採用讀音、歧義、文法、歸屬類的建議。

## 5. 流程

1. 讀 budget.csv，確認格數、(停) 數、clip 格。
2. 依 §3 寫稿（草稿放 scratchpad 的 python dict，方便重算字數）。
3. 跑檢查腳本：格數對應、(pause) 數量、每格 ≤ 0.9×budget_chars。
4. 派一個獨立母語審稿子代理（prompt 要求：忠於中文、笑點、TTS 讀音風險、慣用語歧義），採用其中讀音與歧義類的建議，改意思的不採用。
5. **Codex 定稿審查（必做，使用者 2026-12-23 定）**：子代理意見採用完、檢查腳本 problems 0 之後，把整份最終版送 Codex 審一次（§7），採用的建議改完再跑一次檢查腳本。沒過 Codex 的稿不算最終版、不交製作端。
6. 寫 script.csv 到製作端指定的 `fit_en_work/<EP>_<lang>/`（不是交付資料夾，可直接寫），留一份到 `{EP}/localization_output/dub_<lang>/`，連同 Codex 的回覆檔一起留存。
7. 製作端回譯檢查（OK／LOSS／WRONG）→ 只改指定格；實測速度 >1.3 倍 → 只縮指定格；Whisper 實際念錯 → 只改那個字。每次改完回一句：改了哪幾格、字數、其他格未動。改動超過個別幾格（例如回譯後改了十幾格）時，把改過的格再送 Codex 一次。
8. 讀音疑慮照 §4 當場定案，連同格號一起回給製作端，說明可以直接配。

## 7. Codex 審查怎麼送

兩種情況都要送，都記 `manga_localization/codex_requests.log`（時間、一句主題、answer 路徑）：

- **疑慮**：拿不準的讀音、用法、在地化處理，整理成一則條列請求（十幾項以內），請 Codex 逐項答「保留／改成 X／理由」。
- **定稿**：整份 script.csv（cid、中文、外語稿、note）一次送，一集一則；請求只問「有沒有問題」，不要求重寫。要它分類回報：WRONG（意思錯）、LOSS（漏掉中文的資訊或笑點）、UNNATURAL（母語者不會這樣說）、TTS（ElevenLabs 可能念錯）、OK 的不列。附上該語言的 TTS 政策（§4／§4d）與固定譯名，免得它把刻意的寫法當錯。

指令：

```
codex exec -s read-only --skip-git-repo-check --ephemeral -o <dir>/answer.txt - < <dir>/prompt.txt
```

（binary 在 `/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/`，模型照 `~/.codex/config.toml`，目前 gpt-6.2-sol／medium。）prompt 不放任何金鑰、email、路徑以外的個人資料。

收到回覆後：WRONG／LOSS 一律改；UNNATURAL／TTS 由我判斷，和 §4 政策衝突的不採用並在 note 寫明理由；改完重跑檢查腳本。Codex 的回覆存到 `{EP}/localization_output/dub_<lang>/codex_review_<日期>.md`。

Codex 額度有限（一次整份多輪審查曾用光額度），所以一集一則、不來回追問；回覆被截斷就只補送沒審到的格。

### 7a. 稿子已經配過音才改（Codex 定稿審查或任何後補修訂）：必配清單由我標，和新稿一起交

交出去的不是「改了 N 格，請逐格重配」，而是每個改動格都標好的清單 `EPx_必配清單.csv`（欄：語言,id,必配（是／否）,理由（一句話）,舊,新），一集一檔，放在 `fit_en_work/langs/EPx/`。

- **必配（是）**：舊句意思錯、事實或數字不準、跟中文矛盾、人稱或設定錯（「你」是誰、博士／助理、大學部落等）、文法錯、母語者聽不懂、(pause) 位置錯。Codex 標 WRONG 的通常屬這類；LOSS 要看漏掉的是「事實／笑點／伏筆」（必配）還是「語氣細節」（可不配）。
- **可不配（否）**：舊句本身沒錯，只是新句更順、更短、換個說法。Codex 標 UNNATURAL 的多屬這類，除非舊句真的聽不懂。
- 拿不準的標「是」，理由寫明拿不準的地方。
- **這個判斷由我做，不問使用者（他不懂這些語言），也不丟給製作端**。製作端只拿清單去問使用者要不要花點數；使用者 2026-12-29 說「你認為要重配的就重配」。
- 2026-12-29 教訓：EP3、EP5 Codex 改了 561 格，我只交新稿叫製作端「逐格重配」，製作端得回頭要清單。以後清單和新稿同時交。

## 6. 紀錄

- EP1 日文：190 格，回譯 OK 189／LOSS 1；17 格縮稿；秘訣→コツ 4 格；08-05d 再縮。
- EP2 日文：151 格，全部 ≤ 90%；實測只有 S08-10 超速；回譯 OK 150／LOSS 1（S15-3 補「博士いわく」）；讀音預改 9 格。Codex 定稿審查 12/24 補送（12/23 撞額度）。
- EP1／EP2 德文：交稿時沒過 Codex（規則是之後才定的），12/23 補審：EP1 40 條採 37（拒 3 條恐龍名改拼法）、EP2 42 條全採；Codex 建議句多半超預算，要自己壓回 90%。改法在 `fit_en_work/EPx_de/codex_changes_20261223.csv`，配音中，等製作端說可以才寫進 script.csv。教訓：**Codex 審查要在子代理審稿之後、交稿之前做**，交了再審就得重配。
