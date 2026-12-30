# Decisions

本專案（fork）的重要決策紀錄（新到舊）。每筆記：日期、決定、理由。與 [`DEVELOPMENT.md`](DEVELOPMENT.md) 的「怎麼做」互補，這裡記「為什麼」。

> **關於歷史 commit hash**：v3.1.0 發版時 fork 開發歷史已 squash 成單一 commit（`84d1b28`）。本檔引用的更早 hash 屬 squash 前的開發過程紀錄，已不存在於 git 歷史，僅作文件內識別碼保留。

## 2026-12-25 — 潤飾失敗要讓使用者知道，日誌不留口述內容

- **問題**：各潤飾引擎失敗時直接回傳原文，介面照樣顯示「完成」；Claude、OpenAI、Ollama 與轉錄端把完整文字寫進輸出或 `debug.log`，而診斷包會匯出它。沒有證據顯示內容曾外洩。
- **決定**：失敗時回傳 `UnrefinedText`（仍是字串，附失敗原因），`refine()` 簽章不變。沒有改用引擎屬性記錄失敗，因為 Demo 模式會同時用同一個引擎跑多個請求。錯誤摘要只含類型與 HTTP 狀態碼。
- **驗證**：`tests/test_unrefined_fallback.py` 用假回應涵蓋六個引擎與介面流程；指示器實際繪製確認文字沒有被切掉。
- **未做**：本機沒有安裝任何 Ollama 模型，冷、暖啟動耗時未量測；也沒有真實 API key 可打 Claude API。

## 2026-12-25 — 合併九個相依更新，anthropic 升到 2.x

- **決定**：採用 Dependabot PR 7、9–16 的版本下限，一次提交。`anthropic` 由 `<1` 改成 `>=2.23.0,<3`。
- **依據**：`llm/claude.py` 只用 `Anthropic(api_key, timeout)` 與 `messages.create(model, max_tokens, system, messages)`，在 2.25.0 實際安裝後確認這些參數都還在，文字區塊型別也沒變。九個 PR 各自的 CI 都通過。
- **未做**：沒有真實 API key，未實際呼叫 API。

## 2026-11-22 — Claude 引擎預設模型換成 claude-haiku-5-5，不再送 temperature；2026-08-29「保留低溫」作廢

- **問題**：Claude 引擎的預設路徑不能用。預設模型 `claude-3-haiku-20240307` 已在 2026-04-20 退役，Claude API 對它回 404（Anthropic 模型遷移指南 `shared/model-migration.md` §「Retired Model Replacements」，替代是 `claude-haiku-5-5`）。換成 `claude-haiku-5-5` 之後，`temperature=0.1` 又會回 400：同指南 §「Migrating to Claude Haiku 5.5」→「Breaking change 2: non-default sampling parameters return a 400」寫明 API 版本 `2023-06-01` 下 `temperature` 只能是 `1`，其他值一律 400，要求省略並改由 prompt 引導。
- **決定**：預設模型（`config.py`、`llm/claude.py`）改 `claude-haiku-5-5`；`llm/claude.py` 不再送 `temperature`。原本靠低溫換來的保守度，改成每次請求的 user turn 都帶一句 `STABILITY_INSTRUCTION`（保持原意與用字、不增補、不自由發揮、同一段草稿每次結果相同），放 user turn 而不是 system，因為 system 可能是使用者自訂的 soul。同一輪也照指南同段「Thinking is on by default」處理兩件事：回應改依 `type` 取文字塊（開頭可能是 thinking 塊），`max_tokens` 由 1024 提高到 4096（思考也算進上限）。
- **作廢**：2026-08-29「anthropic 維持 `<1`」的理由「低溫度才能讓模型改寫而不自由發揮」不再成立——現行 Claude 模型不接受非預設溫度，保留它等於讓引擎永遠 400。該條的另一個前提「預設模型是否仍受支援」也已有答案：已退役。其他引擎（OpenAI、Gemini、DeepSeek、Qwen、Ollama、OpenRouter）的 `temperature=0.1` 不受影響、不改。
- **未做**：沒有真實 API key，**未實呼叫 API**；驗證只有單元測試（`tests/test_provider_timeouts.py` 釘住請求不帶 sampling 參數、回應依型別取文字塊、預設模型）。`anthropic` 上限仍是 `<1`、`.github/dependency-deferrals.json` 的暫緩理由仍是舊的溫度說法；升級的程式面阻礙已除，剩真 key 驗證，留在 `ROADMAP.md`。使用者已存的 `config_local.json` 若寫著舊模型，仍會 404，要使用者在設定裡改選。

## 2026-08-29（補）— 依賴新鮮度加上「已核准暫緩」機制

- **問題**：anthropic 已判斷過、明確決定維持 `<1`（見上一條），但檢查器只認「有沒有超出上限」，不認「有沒有判斷過」。結果 issue #1 會每月穩定復發一次，內容永遠是同一筆已經有結論的東西。**每月一次的假警報比沒有警報更糟**——它會訓練人略過這份報告。
- **決定**：比照 voxavatar／agentdeck／gpt-ai-assistant，加上 `.github/dependency-deferrals.json`。暫緩必須寫理由，而且**綁定當初判斷的那個版本**（`deferredLatest`）：上游一發更新的版本，暫緩自動失效、該列重新浮出來要求再看一次。
- **考慮過的替代方案**：把 anthropic 的上限直接開到 `<2`（等於假裝已經升級）、或在 workflow 加 ignore list（理由不會留在版控裡）。兩者都是用「看不見」換「沒問題」。
- **驗證**：新增 5 條測試——暫緩對判斷過的版本生效且 `blocked_by_upper` 仍如實為 `True`（報告要看得出它超出上限，只是判斷過）、上游發新版時暫緩失效、沒寫理由的暫緩不生效、檔案缺失或壞掉時一律視為沒有暫緩、以及 repo 內實際的暫緩檔每筆都有版本與理由。486 passed。

## 2026-10-25 — 依賴新鮮度 issue #1：anthropic 續延暫緩到 2.3.0、Pillow 上限開到 <14

- **問題**：10-24 的 freshness 排程再度開 issue #1，兩筆在範圍外：`anthropic` 最新 2.3.0（暫緩只記到 1.11.0，已失效）、`Pillow` 最新 13.0.0（上限 `<13`）。
- **決定（anthropic：續延暫緩）**：實際下載 2.3.0 wheel 檢視 `message_create_params`，參數表仍無 `temperature`（只有 `output_config`、`thinking`、`service_tier`、`speed` 等），`llm/claude.py` 的 `temperature=0.1` 照升會 TypeError，判斷與 2026-08-29 相同。`.github/dependency-deferrals.json` 的 `deferredLatest` 改 `2.3.0`，requirements 上限不動。重新評估條件同 2026-08-29：決定溫度替代做法並能以真實 API key 驗證 `refine()`。
- **決定（Pillow：採用）**：上限開到 `<14`。全 repo 原始碼沒有任何 `import PIL`（僅 `build_win.py` 的 PyInstaller excludes 提到 `PIL._imagingtk`／`PIL.ImageQt`），升版不影響執行期介面；Python 3.10 等不支援 13 的環境由 pip 依 wheel 解析退回 12.x。

## 2026-08-29 — openai 上限開到 <4；anthropic 維持 <1

- **問題**：依賴新鮮度檢查列出兩筆「有新版主線，需評估相容性」——`openai>=1.30.0,<3` 對 PyPI 3.6.0、`anthropic>=0.25.0,<1` 對 1.2.0。
- **決定（openai：採用）**：上限開到 `<4`。本 repo 對 openai 的介面面很小，只有 `llm/openai_llm.py` 一個 adapter：`OpenAI(api_key=)` 與 `chat.completions.create(model, messages, max_tokens, temperature, timeout)`，外加 `response.choices[0].message.content`。對實際安裝的 3.6.0 做內省，五個參數全數仍在。pip 解析後實裝 3.6.0，481 條測試全過。
- **決定（anthropic：不採用，維持 `<1`）**：1.x 把 `messages.create` 的 `temperature` 拿掉了（1.2.0 的參數表是 `max_tokens, messages, model, cache_control, container, inference_geo, metadata, output_config, service_tier, stop_sequences, stream, system, thinking, tool_choice, tools, user_profile_id, ...`；新的 `output_config` 只有 `effort` 與 `format`，沒有 temperature）。`llm/claude.py` 現在傳 `temperature=0.1`，照升會直接 `TypeError`。
- **理由**：那個 `0.1` 不是隨手寫的預設值——這支是**潤飾**功能，低溫度才能讓模型改寫而不自由發揮。升到 1.x 等於要決定「拿掉溫度控制之後，潤飾的保守度靠什麼保證」，那是產品決定不是依賴維護。另外預設模型 `claude-3-haiku-20240307` 在 1.x 是否仍受支援，沒有 API key 無法驗證。兩件事都該在同一輪一起處理，不該混進一次上限調整裡。
- **重新評估的條件**：決定好 temperature 的替代做法（或確認預設溫度可接受）並能以真實 API key 驗一次 `refine()` 時。

## 2026-07-29 — Freshness issue 只追蹤真正超出依賴範圍的更新

- **問題**：初版 checker 只要 PyPI 最新版高於 requirements 的最低支援版，就標為「可更新版本基線」並讓 `needs_attention=true`。本 repo 採 `>=最低支援版,<主版上限` 的相容範圍，範圍內最新版本來就會由 pip 解析；因此首次執行把 17 個仍在允許範圍內的套件全部列為待維護，issue #1 即使沒有 Dependabot PR 也永遠不會自動關閉。
- **決定**：保留 `baseline_behind` 作報告資訊，但只有 PyPI 最新版超出宣告上限、PyPI 查詢失敗或有 open Dependabot PR 才需要維護 issue。範圍內新版顯示「最新版未超出版本範圍」，實際安裝仍交由 pip 依 Python 版本與 wheel 可用性解析，不強迫把最低支援版抬到可能破壞 Python 3.10–3.14 相容性的最新版本。
- **驗證**：新增範圍內新版不需注意、上限外新版需注意與 GitHub output 三條回歸測試；workflow 關閉訊息同步改為「最新版均在 repo 允許範圍內」，避免把 range 誤寫成 exact pin。

## 2026-07-28 — 依賴與安全排程比照其他專案，但不照搬自動合併

- **現況覆核**：先 fetch 並直接比較 `voxprose`、`yt_fetch`、`gpt-ai-assistant` 的最新 `origin/main` 與 GitHub Actions。後兩者已有 Dependabot、freshness tracker、CodeQL 與風險分類／guarded merge；VoxProse 只有每月 freshness 與每週上游檢查。更重要的是 GitHub Issues 當時關閉，導致 2026-07-27 上游排程 run `30240895198` 在找到新 commit 後無法建立提醒而失敗。
- **修正既有 freshness 不可重現**：舊工具優先採用「執行檢查的電腦目前安裝版本」，缺套件才退回 requirements 下限，同一個 commit 會因 runner 環境不同得到不同結論。新版只解析兩份 requirements 並查 PyPI JSON API，明列宣告範圍、最新版、基線可更新或上限外主線；查詢失敗也視為需要注意。
- **新增維護面**：Dependabot 每週檢查 pip 與 GitHub Actions；freshness workflow 加入 main 依賴檔 push 觸發、open PR 彙整、concurrency、stale SHA guard，以及 issue 建立／重開／整頁更新／自動關閉；CodeQL 在 push、PR、手動與每週排程跑 Python `security-extended`。GitHub repo 同步啟用 Issues、vulnerability alerts、Dependabot security updates，並建立 `dependencies`／`python`／`github-actions` labels。
- **不採用自動合併**：`yt_fetch`／`gpt-ai-assistant` 的低風險工具更新可經 guarded merge；VoxProse 的直接依賴幾乎全是 Windows 執行期、GUI、音訊、STT、ONNX/CUDA 或雲端 SDK，GitHub Actions 又含不會在一般 PR 真正執行的 Release／上游提醒路徑。故本 repo 所有 Dependabot PR 一律人工審查；完整 CI 只是最低 gate，涉及相關行為時仍須真機／Release 驗證。

## 2026-07-28 — 上游 main 4269178 Apple Local prompt leak 修復不採用

上游 `main` 的 `4269178`（v2.9.19 hotfix）修正 Apple Foundation Models 偶發回吐 prompt：調整 Swift `LanguageModelSession` 提示、在 `llm/apple_local.py` 抽取校正文字並對殘留標籤／code fence fail back，另更新 DMG 與版本資料。逐檔確認本 fork 沒有 Apple Local 引擎、Swift helper、DMG 打包鏈或 `llm/apple_local.py`；VoxProse 的雲端／Ollama LLM provider 走獨立實作，沒有這次觀察到的 Foundation Models 特定漏出路徑。因此不移植程式碼，只把 `docs/UPSTREAM.md` 的 `main.last_reviewed` 推進至 `4269178` 並寫入 Skipped 表。

## 2026-07-24 — QA checkpoint：非阻塞前景偵測與 Node 24 workflow

- GitHub workflow action 全面升至 Node 24 世代，避免 runner 強制相容模式掩蓋未來失效風險；版本來源逐一以各 action 官方 release／`action.yml` 驗證。
- 「偵測目前前景程式」原本在 GUI thread 連續 `sleep(1)` 三次，實際凍結 Qt，也讓使用者難以可靠切窗。改用一秒週期 `QTimer`，倒數期間 event loop 保持可用；完成時先讀前景 process，再關閉 modal progress，避免父 Settings 視窗搶回前景。
- 上述第一階段修正仍不完整：真 Windows callback 連續兩次顯示，倒數期間切到 LINE 且即時讀值為 `LINE.exe`，三秒完成時卻變成 `python.exe`。原因是 `QProgressDialog` 雖未阻塞 event loop，更新 value/label 時仍可能讓 modal 設定視窗重新取得前景。最終決定完全不建立倒數 dialog，直接停用「偵測目前前景程式」按鈕並以按鈕文字顯示 3→2→1；timer 完成先讀前景，再復原按鈕、顯示結果。修後以 `tests/manual/manual_foreground_countdown_check.py` 配合 Computer Use 同流程實測 callback 得到 `LINE.exe`。
- 同輪 QA 發現 tray QAction 的迴圈晚綁定與不存在的 `QSystemTrayIcon.stop()`、基底靈魂寫入失敗仍顯示成功，以及麥克風測試同樣用 `time.sleep()` 凍結 GUI。全部以最小行為修補並新增回歸測試；另以 AST guard 清掉並禁止新 bare-except。修復狀態回註 `REVIEW.md` 27-2、28-9、29-1～29-4。
- 真人 VAD 驗證不能要求維護者反覆切換引擎、憑感覺抄結果。新增手動驗證器，把說話／咳嗽／呼吸／環境音各錄一次，同一 PCM 同時餵 RMS 與真 Silero；預設只留下指標報告，原始 WAV 必須顯式要求。驗證器沿用正式包 fail-closed 原則，會確認兩個 VAD module 實際來自 `VOXPROSE_SOURCE_ROOT`。此工具降低真人操作量，但不取代全時模式狀態機、STT 與貼字端到端測試，因此 `REVIEW.md` 27-1 在真人尚未執行前維持 🔍。

## 2026-07-23 — Windows 系統匣必須在 Qt event loop 前明確啟動

- **問題**：v3.4.2 實機啟動後，主行程、STT worker、設定頁與熱鍵都正常，但工作列找不到新增的系統匣圖示，`debug.log` 也完全沒有 `voicetype.tray` 的啟動紀錄。
- **根因**：2026-03-14 的 `9f95aa1` 為統一 Qt event loop，把原本最後呼叫的 `self.tray.run()` 改成 `app_inst.exec()`；前者會隱含呼叫 `self.start()`，後者不會。改動漏補 `self.tray.start()`，因此 `TrayManager` 自 3 月起只有建構、從未啟動。先前覆核只驗建構無例外而稱「機制層通過」，屬錯誤判斷，本輪已撤回。
- **修法與順序**：`VoiceTypeApp.run()` 在模型 warmup 與 `_apply_auto_trigger()` 完成後，先呼叫 `self.tray.start()`，再啟動 `hotkey_listener`；如此熱鍵 callback 不會早於 tray 建立，同時不更動 Windows 的 subprocess Whisper／PyQt6-CUDA 隔離。
- **防回歸與實證**：新增 `tests/test_app_startup.py`，以 AST 鎖定 `tray.start < hotkey_listener.start < app_inst.exec`，不引入麥克風硬體依賴。完整測試 423 passed、10 skipped；Windows 內嵌 runtime 跑修正版 source 時，log 明列 `QSystemTrayIcon shown successfully`，Qt live object 回讀 `visible=True`、`tooltip=聲成文`、icon 非空。
- **UI 喚回與 About 後續實機修正**：tray 第一列品牌名稱原本 callback 為 `None`，現與「偏好設定」都接到 `_open_settings()`；設定與 About 顯示後用 `QTimer.singleShot(0, ...)` 等 menu 關閉再 `raise_()/activateWindow()`。About 不再使用阻塞其他 app 視窗的 modal `exec()`，改保留單一 modeless instance；版面由固定 320×430 改為可縮放 680×720、內容可捲動，署名鏈保留但移除重複文案。`tests/manual/manual_ui_windows_check.py` 以真 callback 驗證 Settings `(1200×840)` 與 About `(680×720)` 同時 visible、非 minimized，並由 widget 自身 `grab()` 輸出無裁切截圖。
- **品牌圖示決定**：舊龍圖帶不可讀字樣，且與本機優先語音輸入定位無直接關聯；改為透明背景的「語音泡泡＋麥克風＋波形／文字線」標誌，靛紫主色搭配青色。同步更新主 PNG、tray PNG 與包含 16/24/32/48/64/128/256px 的 Windows ICO；浮動按鈕底色改深墨色，避免紫色圖示外框被舊紫底吃掉。
- **發佈處置**：v3.4.2 正式資產不含此修復，保留 tag／資產作事故證據；修正版推進為 v3.4.3，不覆寫既有 release。

## 2026-07-23 — v3.4.2 正式發佈與驗證流程 fail-closed

- **發佈決定**：STT readiness 修補不能只停在 `main`、讓 v3.4.1 資產仍帶舊行為，因此以 commit `119836a` 發佈 v3.4.2。Python 3.10–3.14 五版本 CI 與 Windows Release workflow 均成功。
- **正式資產證據**：重新下載 GitHub Release 資產後，Lite 為 240,351,527 bytes、SHA-256 `ceba412580239375c5f984b9dbd5759b5fb71b4ecc8cf01f7f0f97dec45267e4`；NoModel 為 1,610,744,017 bytes、SHA-256 `c00337d60b6ad82f3cdade47944fe98544092a1696e8e8f7dacfe6fe09c22bc5`。兩者均與 sidecar／GitHub digest 一致，並通過全檔 CRC、UTF-8 中文檔名與必要資源 gate。正式 Lite 另通過 Windows `Expand-Archive`、runtime imports；麥克風串流可開但取樣峰值 `0.000`，因此真人語音仍不得列為通過。
- **正式包 readiness 證據**：以正式 Lite 內嵌 Python 執行 repo 的手動檢查，並強制 `VOXPROSE_SOURCE_ROOT` 指向正式解壓目錄；輸出確認載入該目錄的 `stt/subprocess_whisper.py`，2.14 秒後才回報 ready／warmup complete。
- **驗證器本身也要 fail-closed**：覆核發現錯誤的 `VOXPROSE_SOURCE_ROOT` 可能退回 cwd 匯入，已改為先驗必要 module、匯入後再驗 `__file__` 位於指定 root；不存在路徑實測 exit 1。暫存清理 guard 也從單純 `StartsWith($TempBase)` 改成拒絕空白、拒絕 temp root 本身，且只接受 canonical temp 子目錄；一般刪除與 .NET fallback 共用同一個已驗證目標。

## 2026-07-23 — STT worker readiness 必須以 `warmup_done` 為準

- **問題**：`ui/app.py:_sync_preload_models()` 把 `SubprocessWhisperSTT.warmup()` 當成同步契約，呼叫返回後立即設 `_models_ready=True`；但舊實作只送出 `{"type": "warmup"}` 就返回。實機 log 曾相差 43 秒才真正完成模型載入與 warmup。
- **根因**：主程式與 worker 對 `warmup()` 的契約不一致，而且 worker 不論推論 warmup 成功或失敗都送同樣的 `warmup_done`，父程序無法判斷結果。
- **修法**：worker 的 `warmup_done` 加入 `success`／`error`；父程序以 `threading.Event` 等待完成，worker error、pipe 關閉或程序提前退出均立即拋出明確例外。預設不設絕對 timeout，因為 Lite／NoModel 首次啟動可能需下載約 1.5GB 模型；測試與診斷仍可明確傳入 timeout。只有 `ready=True` 且 warmup 成功才返回，讓 UI 之後才設定 `_models_ready=True`。
- **驗證**：新增 `tests/test_subprocess_warmup.py` 八項（含成功後 pipe 才關閉仍須撤銷 ready）；另以 `tests/manual/manual_stt_warmup_check.py` 在 Windows 真實子程序、tiny Whisper CPU int8 上執行，首次 11.12 秒、快取後 1.55 秒，均依序收到 worker ready／warmup complete 才回報 PASS。

## 2026-07-23 — v3.4.0 Release ZIP 中文檔名損毀與發佈 gate

- **事故**：GitHub v3.4.0 的 Lite／NoModel workflow 顯示成功，但 Lite 資產實際無法由 Windows `Expand-Archive` 解壓。中央目錄有 7 個中文檔名被寫成 literal `?`：3 個根目錄說明／啟動檔與 4 個 `soul/scenario` 情境模板。
- **根因**：`release_win.ps1` 用 Windows `tar.exe -a` 建 ZIP。bsdtar 的 Windows ZIP 路徑經系統 ANSI code page，且未設定 ZIP UTF-8 filename flag；繁中 CP950 主機會留下未標示編碼的 raw bytes，英文 GitHub runner 則在壓縮當下把無法表示的中文字逐字替換成 ASCII `0x3F`。workflow 的 `PYTHONUTF8`／`PYTHONIOENCODING` 只影響 Python，對 native `tar.exe` 無效。
- **修法**：改用 .NET `ZipArchive` 並指定 `Encoding.UTF8`；保留頂層 release 目錄，ZIP64 由 .NET 自動處理。以 65,536 entries 實包確認 ZIP64 EOCD／locator 存在，Windows PowerShell 5.1 路徑亦實建成功。
- **防回歸**：新增 `tools/verify_release_zip.py`，在 hash／artifact upload／Release 發佈前檢查 CRC、重複 entry、literal `?`／replacement character、非 ASCII UTF-8 flag，以及 7 個必要中文資源。完整操作方式與 `PASS`／`FAIL`／`BLOCKED` 判定見 `docs/DEVELOPMENT.md`「Windows Release 實機驗證」章節。
- **實證**：原 GitHub Lite 資產（236,740,232 bytes，SHA-256 `84b7adf693d2234a7be7fa3482404d4567eca13a7ddc951a35d617544d6101b5`）validator 必然失敗；修正版 Lite（240,477,115 bytes）共 16,279 entries、全檔 CRC 通過、7 個中文資源皆有 UTF-8 flag，Windows `Expand-Archive` 完整成功且 7 檔 hash 與 staging 相同。
- **發佈判定與收尾**：workflow 綠燈不再等同 release 可用。v3.4.1 為修此 bug 的中間版，後續即被 v3.4.2（STT readiness）取代並依慣例移除 GitHub release／tag，僅保留於版本沿革；目前可下載的最新版本為 v3.4.3（其資產雜湊見 `REVIEW.md`，可實際核對）。

## 2026-07-23 — 前景視窗感知的情境模板自動切換（`docs/REFERENCES.md` 調研項目落地）

維護者核准實作 `docs/REFERENCES.md` 調研的第二個大型功能（概念來自 Wispr Flow）：依「當下正在打字的應用程式」自動套用對應的三層靈魂系統情境模板，取代目前完全手動的系統匣切換。本功能發佈時標記「🔍 待實機驗證」（見 `REVIEW.md` 27-2），由維護者之後統一驗證真實使用情境（在不同應用程式間切換錄音）。

- **偵測方式（純 ctypes，不加依賴）**：新增 `utils/foreground.py`，`GetForegroundWindow()` → `GetWindowThreadProcessId()` → `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)` → `QueryFullProcessImageNameW()` 取得前景視窗所屬程序的執行檔名稱（如 `OUTLOOK.EXE`）。刻意不用 `psutil`——現有 `hotkey/listener.py`、`utils/permissions.py` 等 Windows 專屬模組都是純 `ctypes.windll`，沒有理由為這個功能破例加新依賴。DLL 函式指標存在模組層級變數 `_user32`/`_kernel32`（而非函式內區域變數），讓測試可以整個換掉 mock 物件而不必碰 ctypes 底層，見 `tests/test_foreground.py`。任何失敗（非 Windows、抓不到前景視窗、Win32 呼叫失敗）一律回傳 `None`，絕不拋例外。
- **偵測時機：只在錄音開始那一刻，不輪詢**：`ui/app.py._detect_auto_scenario()` 在 `_on_start()`（PTT/toggle）與 `_on_auto_segment_start()`（VAD 全時模式，且未被 PTT/VAD 互斥擋下時）各呼叫一次，取代原本「常駐監看前景視窗」的方案——本 app 設計為不搶焦點，前景視窗天然就是使用者正在打字的目標視窗，錄音中途切換視窗不應該讓已經在錄的這一段語音情境「漂移」，故只在起始點採樣一次、整段沿用。
- **套用語義：只影響「這一次」，不覆寫手動設定**：命中規則時，`_session_scenario_override`（app 實例上的暫存值，非 config）覆蓋 `_get_effective_scenario()` 的回傳值，供 `_process_audio()`／`_apply_basic_soul_rules()`／`_build_llm_prompt()` 三處讀取；**完全不寫回 `config["active_scenario"]`**——這是「最不意外」的語義：使用者手動在系統匣選定的情境是持久狀態，不該被一次自動偵測悄悄覆蓋。未啟用功能、偵測失敗、或無規則命中，`_get_effective_scenario()` fallback 回 `config.get("active_scenario", "default")`，與功能存在之前行為位元級一致（既有 363 個測試全綠即為證據——這個改動沒有動到任何既有測試斷言）。若 LLM 未啟用，情境模板本來就只在 LLM 潤飾階段被讀取，故此功能自然無效果，README/UI 文案均已提及。
- **規則比對語義（決定並測死，見 `tests/test_foreground.py::test_resolve_*`）**：`resolve_scenario_for_process()`——不分大小寫；規則鍵可省略 `.exe` 副檔名（`"outlook"` 與 `"outlook.exe"` 都能比對到 `proc_name="OUTLOOK.EXE"`），降低使用者手動輸入規則時的挫折感；規則字典為空或 `proc_name` 為空一律回傳 `None`；多筆規則同時命中時取字典插入順序中第一筆（對應設定頁列表由上到下的順序）。
- **`LOCAL_KEYS` 決定：兩個新設定都不列入（隨全域/雲端同步）**：`auto_scenario_enabled` 性質上與既有的 `active_scenario`／`llm_enabled`（皆非 `LOCAL_KEYS`）同類——是使用者的工作流程偏好，不是機器特定設定（不像熱鍵、麥克風增益那樣「換一台機器就該重設」）；`auto_scenario_rules` 是使用者精心維護的「應用程式→情境」規則表，換到另一台裝置時延續使用才是預期行為，比照 `active_scenario` 的同步邏輯。
- **UI（`ui/settings/soul_page.py`）**：靈魂設定頁在既有分頁下方新增「🪟 前景視窗自動情境切換」區塊——啟用勾選框＋`QTableWidget` 規則清單（程式檔名／情境模板下拉，選項來源與 `ui/menu_bar.py` 手動情境選單一致：`"default"` + `SOUL_SCENARIO_DIR` 底下所有 `*.md` 檔名）、新增/刪除列按鈕、「偵測目前前景程式」按鈕。偵測按鈕的已知限制——按下當下前景視窗就是設定視窗本身——採 3 秒倒數（`QProgressDialog`，比照既有麥克風測試按鈕的 UX 慣例）：提示使用者切到目標視窗，倒數結束才真正呼叫 `get_foreground_process_name()`，避免每次都測到「聲成文設定」自己。已用 PyQt6 offscreen 模式（本機系統 Python 3.14.6 + 新裝 `PyQt6==6.11.0`）驗證：獨立 mixin 建構（不牽動其他分頁的檔案系統存取）、勾選狀態、規則新增/刪除、既有規則回填、未知情境值不被靜默丟棄、完整 `SettingsWindow()` 端到端建構＋`_save_action`/`refresh_config` 資料流手動腳本驗證皆通過，見 `tests/test_soul_page_auto_scenario.py`。
- **本機真實偵測驗證（非 mock，真 Windows）**：`python -c "from utils.foreground import get_foreground_process_name; print(get_foreground_process_name())"` 實際回傳 `'LINE.exe'`（當時前景應用程式），證明 ctypes 呼叫鏈在這台機器上確實能取得真實前景程式執行檔名稱。
- **未驗證邊界**：真人在不同應用程式間切換並實際錄音，驗證情境確實依規則切換且輸出內容套用正確的 LLM 情境 prompt；PyInstaller 打包後 ctypes.windll 呼叫鏈是否受影響（理論上不會，`hotkey/listener.py` 已是同類用法且打包後正常運作，但本次未重新驗證打包鏈）。

## 2026-07-23 — Silero VAD 全時模式引擎（`docs/REFERENCES.md` 調研項目落地）

維護者核准實作 `docs/REFERENCES.md` 調研的大型功能：Silero VAD 作為全時模式（`audio/auto_trigger.py`）的選用語音偵測引擎，取代/輔助現行 RMS 能量+遲滯門檻判斷。本功能發佈時標記「🔍 待實機驗證」（見 `REVIEW.md` 27-1），由維護者之後統一驗證真人麥克風場景。

- **架構（介面抽象，RMS 行為位元級不變）**：新增 `audio/vad/` 套件——`base.py`（`BaseVAD` 抽象介面，只定義 `compute_level(indata) -> float` 一個方法＋`reset()`）、`rms_vad.py`（把 `auto_trigger.py` 原本內嵌的 RMS 公式逐行搬移包裝，無任何數值調整）、`silero_vad.py`（onnxruntime 版）、`__init__.py`（`get_vad_engine(engine)` 工廠函式＋`describe_silero_availability()`）。`auto_trigger.py` 的 hysteresis/`min_speech_sec`/`max_segment_sec` 狀態機完全不動，只把原本內嵌的 RMS 算式換成呼叫 `self._vad.compute_level(indata)`——因為 RMS 與 Silero 的輸出天然都落在 0~1 尺度，`auto_trigger_sensitivity`/`auto_trigger_silence_sec` 的門檻語義不必因引擎切換而改變，使用者既有設定不需重學。
- **決定（後端用 onnxruntime，不用 torch）**：torch 完整安裝約 2GB，塞不進可攜打包版；onnxruntime CPU 版只有數十 MB，模型本身（ONNX 版）約 2.3MB。
- **依賴決策校正（同日實包覆核）**：原判斷只看「能否在 `requirements-win.txt` 直列同一個 onnxruntime 版本區間」，漏看 `faster-whisper` 本身已宣告 `onnxruntime>=1.14,<2`。pip 會依 Python 3.10-3.14 各自解析有相容 wheel 的版本，不需要五個 Python 共用同一 wheel。實際 Python 3.14 開發環境取得 onnxruntime 1.26.0，修正版 Python 3.12 Lite runtime 取得 1.27.0。不過 `audio/vad/silero_vad.py` 會直接 import 此套件，依「直接 import 就直接宣告」原則，現已在 `requirements-win.txt` 明列 `onnxruntime>=1.14,<2`；這是相容範圍而非單一版本 pin。缺席時 fallback RMS 的防禦行為維持不變。
- **決定（模型來源：首次使用時下載，釘住穩定 tag 而非 vendor 進 repo）**：模型來源查證用 `gh api repos/snakers4/silero-vad/...`，確認 `src/silero_vad/data/silero_vad.onnx`（2,327,524 bytes，MIT）在 `v6.2.1`（最新 release tag，2026-02-24）存在且可下載；下載 URL 釘住這個 tag（而非 `master` 分支），避免上游更新造成不可預期的行為變化。下載到 `%APPDATA%\VoxProse\models\silero_vad.onnx`，比照 `tools/download_models.py` 的 Whisper 模型下載模式（首次使用觸發，不進版控）。權衡：vendor 進 repo 可省一次網路請求，但要多一份 2.3MB 二進位檔案入 git 歷史；選擇下載模式與既有 Whisper 模型的使用者心智模型一致（設定頁已經有「模型未下載」的三態文案先例），故不 vendor。
- **真模型實測（scratchpad `venv_real`，Python 3.11.15 + onnxruntime 1.27.0，非 mock）**：
  - 下載驗證：`ensure_model_downloaded()` 對真實 `%APPDATA%\VoxProse\models\` 執行，實際下載 2,327,524 bytes（與 GitHub API 回報的 blob size 一致），首次下載 1.135s。
  - 推論介面查證（**第一版實作的 bug，經真模型測出**）：`InferenceSession.get_inputs()/get_outputs()` 顯示 `input(float32[N,N])`/`state(float32[2,N,128])`/`sr(int64[])` → `output(float32[N,1])`/`stateN`；第一版只餵純 512 樣本窗口，跑起來不報錯，但真實語音音檔（scratchpad SAPI 合成 WAV）機率始終貼近 0（`max=0.0029`），跟純靜音/雜音幾乎無法區分——比對官方 `utils_vad.py:OnnxWrapper.__call__`（`gh api` 抓 `v6.2.1` 版本）發現 v5/v6 系列模型每步驟實際吃「上一步驟最後 64 樣本(context) + 這一步驟新的 512 樣本」共 576 樣本，不是單純 512。補上 context 前綴（`CONTEXT_SAMPLES=64`，`audio/vad/silero_vad.py`）後才恢復正常判別力。
  - 修正後數字（2 秒靜音／2 秒白雜音／4 段 SAPI 合成語音，全部經 `AutoTriggerController` 同款 50ms/800 樣本 block 餵入）：靜音 `max=0.0089 mean=0.0041`；雜音 `max=0.0418 mean=0.0092`；語音（`tts_normal.wav`）`max=1.0000 mean=0.7823`（77% 的 block 機率 >0.5）、`tts_um_sentence.wav` `mean=0.7391`、`tts_um_triple.wav` `mean=0.5104`、`tts_um_long.wav` `mean=0.3140`——語音與靜音/雜音有數量級差距，判別力明確。
  - 端到端：把 `tts_normal.wav`（+1 秒尾端靜音）以 `AutoTriggerController._callback()` 逐 block 餵入（`vad_engine="silero"`），`on_segment_start` 觸發 1 次、`on_segment_stop` 觸發 1 次、輸出 116,844 bytes 非空 WAV（`min_speech_sec` 門檻正常判定為有效語音，可送 STT）。
- **驗證產物清理**：真模型測試過程中一度誤觸發 `SettingsWindow._save_action()` 把 `vad_engine="silero"` 寫進真實 `%APPDATA%\VoxProse\config_local.json`（測試腳本副作用，非產品邏輯問題）；已手動移除該 key，確認 `load_config()` 還原回預設 `rms`。真的模型快取檔（`silero_vad.onnx`，2.3MB）留在 `%APPDATA%\VoxProse\models\`——與 Whisper 模型快取同一分類，視為合法產物不清除。
- **UI（`ui/settings/engine_page.py`）**：麥克風增益區塊下方新增「🎯 全時模式語音偵測引擎 (VAD)」區段，下拉選單列出 RMS／Silero 兩個選項；Silero 不可用（未裝 onnxruntime）時選項仍然列出但文字註明原因，下方另有一行狀態文案即時反映目前選取的引擎是否可用（比照 `stt/cuda_check.py` 的 CUDA 三態誠實文案原則，`audio/vad/__init__.py:describe_silero_availability()` 是共用真相源）。已用 PyQt6 offscreen 模式（venv_real）煙霧測試：下拉 2 個選項、資料值正確、切換後狀態文案正確更新。
- **測試**：`tests/test_vad_rms.py`（11 項，含逐項比對重構前公式）、`tests/test_vad_factory.py`（8 項，涵蓋 fallback 三情境：缺 onnxruntime／初始化失敗／`engine="rms"`成功路徑）、`tests/test_vad_silero.py`（11 項，mock onnxruntime session 驗證 512+64 窗口緩衝、state/context 跨呼叫延續、下載函式三情境）。`python -m pytest tests/ -q`：**363 passed, 11 skipped**（基準 326 passed + 37 淨增，含 7 個新檔案的 `test_smoke.py::test_py_compile` 自動 parametrize）。

## 2026-07-23 — 正式支援 Python 3.13/3.14

- **背景**：26-5（`docs/DECISIONS.md` 前一輪）修 CI matrix 時明確留下伏筆：「本輪任務範圍只要求修 CI matrix，未動 `requires-python` 上限或這台機器的直譯器版本，留給日後若要正式支援/驗證 3.13+ 時再處理」。本機系統 Python 已是 3.14.6，且 `python -m pytest tests/ -q` 全綠（326 passed, 11 skipped），是時候把上限放寬。
- **查證**（PyPI JSON API 實查，非憑印象）：`ctranslate2` 4.8.1 有 `cp313`/`cp314` win_amd64 專屬 wheel；`PyQt6` 6.11.0 用 `cp310-abi3` 穩定 ABI wheel（涵蓋 3.10 以上所有版本）；`faster-whisper` 1.2.1／`sounddevice` 0.5.5 是 `py3-none-any` 通用 wheel；`opencc-python-reimplemented` 0.1.7 只有 sdist（本來就一直如此，純 Python 重寫無 C 擴充，任何版本都能建置，非本次新增風險）；`numpy`／`pywin32`／`Pillow` 等其餘 `requirements-win.txt` 依賴逐一確認皆有 cp313/cp314 win_amd64 wheel。`actions/setup-python@v5` 依據的 `actions/python-versions` manifest 也已收錄 3.13.x／3.14.x。
- **決定**：`pyproject.toml` 的 `requires-python` 由 `>=3.10,<3.13` 放寬為 `>=3.10,<3.15`；`.github/workflows/ci.yml` 矩陣同步擴充為 `3.10/3.11/3.12/3.13/3.14`（`tests/test_ci_workflow.py` 動態解析兩邊比對，繼續通過不需改斷言本身）；`setup_win.bat` 的 py-launcher 偵測鏈擴充為 `3.14→3.13→3.12→3.11→3.10`（新到舊優先）。
- **維持不動**：可攜包內嵌式 Python（`tools/get_portable_python.ps1`）維持 `3.12.2` 不變——這是打包產物已實測驗證過的版本，換版本要重新驗證整條打包鏈（下載/解壓/`ensurepip`/依賴安裝/EXE 編譯/啟動），本次任務範圍只到「正式支援」（讓使用者自己的系統 Python 3.13/3.14 能跑），不含重新驗證可攜包鏈，故不動。
- **驗證**：本機系統 Python 3.14.6 實跑 `python -m pytest tests/ -q` 全綠（326 passed, 11 skipped），作為 3.14 相容性的直接證據。

## 2026-07-23 — keystrike 死碼清除（推翻 REVIEW 26-4「決定不做」）

- **背景**：同日稍早的隱私與加固審查（見下一節）已查明 `keystrike.log` 從未被實際寫入、`separate_keystrike_log` 開關無程式碼讀取，並判定「無隱私疑慮、死碼留給未來需要時再處理」（REVIEW.md 26-4 🚫 決定不做）。
- **決定**：維護者本次明示改為指示清除，推翻原判定。已移除：`paths.py` 的 `KEYSTRIKE_LOG_PATH` 常數與 `initialize_paths()` 的 `touch()` 佔位、`config.py` 的 `separate_keystrike_log` 死開關、`main.py` 啟動時的 keystrike 路徑記錄、`ui/settings/general_page.py` 的勾選框與「檢視熱鍵紀錄」按鈕（連帶移除 `ui/settings_window.py` 兩處讀寫該勾選框的殘留代碼）、`utils/diagnostics.py` 的 `keystrike.log` 收集項。全 repo grep `keystrike`（不分大小寫）確認程式碼零殘留；`CHANGELOG.md`／`docs/DECISIONS.md`／`REVIEW.md` 的既有歷史紀錄段落原文保留，僅 REVIEW.md 26-4 狀態回註為 ✅ 已修。
- **理由**：既然功能本來就沒人用、也沒有計劃要接線，留著死碼只會誤導後續接手者（同類判斷見 `paths.py` 頂部關於 `VOCAB_DIR` 等常數的死碼清理記錄）；維護者的清除指示優先於先前「留給未來」的保守判斷。

## 2026-07-23 — 隱私與加固審查（實機驗證前的靜態修 bug 輪）

v3.3.0 已發佈、實機驗證前，維護者指示做能做的修 bug／加固。五項依序處理，每項 atomic commit。

### 一、keystrike.log 隱私審查——無需修改

- **查證**：`hotkey/listener.py` 目前的 Windows 實作（`GetAsyncKeyState` 輪詢）只監控 `ui/app.py` 傳入的 `hotkey_configs`（使用者自訂的 ptt/toggle/llm 三個熱鍵 VK 碼），不是全域按鍵 hook，不可能記到一般按鍵。
- **關鍵發現**：`paths.KEYSTRIKE_LOG_PATH` 只在 `initialize_paths()` 被 `touch()` 建立成空檔案，全 repo 沒有任何 `logging.Handler`／`open(..., "a")` 實際寫入這個檔案——`git log -p` 顯示舊版（macOS/pynput 時代）曾經真的有「log ALL raw key interactions」的實作（`_keystrike_queue`／`_keystrike_writer_loop`），但 Windows 化改寫成目前的 polling 版本時已經整段拿掉，只是常數／`touch()`／UI 檢視按鈕沒有跟著清乾淨。
- **連帶發現（死碼）**：`config.py` 的 `separate_keystrike_log` 開關（UI 有勾選框、預設關）現在完全不影響任何行為——沒有任何程式碼讀取這個 key 去決定要不要寫 log。`utils/diagnostics.py` 打包 `keystrike.log` 尾段 500 行時，因為檔案永遠是空的，`_tail_file()` 回傳 `b""`、依現有邏輯根本不會被塞進 zip（`tests/test_diagnostics.py::test_skips_missing_logs_without_creating_empty_entries` 已覆蓋這個行為）。
- **決定**：如實回報「無需修改」——目前無隱私疑慮。死碼（無作用的 `separate_keystrike_log` 開關與空占位檔）留給未來若真的要做「熱鍵事件獨立記錄」功能時一併處理，本次不擴大範圍去刪除或重新接線一個沒人要求的功能。

### 二、log 無限增長加固

- **問題**：`debug.log`（`main.py`）與 `worker_debug.log`（`stt/subprocess_whisper.py`）過去分別用 `logging.FileHandler`／`basicConfig(filename=...)` 附加寫入，沒有大小上限；長期執行（尤其常駐背景程式、每次 STT 子行程重啟都 append）會無限增長。
- **決定**：新增共用的 `utils/log_rotation.py:make_rotating_file_handler()`，統一用 `RotatingFileHandler`，單檔 5MB、備份 2 個（共最多 15MB/log）——數字是工程判斷（足夠涵蓋單次除錯需求，不無限占用磁碟），非上游規格。`keystrike.log` 因為目前沒有任何 handler 實際寫入（見上一項），不適用輪替，等未來真的接線寫入功能時再一併套用同一個 helper。

### 三、broad except 靜默吞噬清查

- **背景**：本專案歷史上三個「引擎自始壞掉」bug（`stt/gemini_stt.py`／`stt/openrouter_stt.py` 的 soundfile 重編碼、`stt/subprocess_whisper.py` 的 vocab prompt IPC 欄位未讀取）都是被 `except Exception` 吞掉才長期未被發現。
- **掃描結果**：全 repo（不含 tests/）165 處 `except`，扣掉 4 處在 tests 目錄，161 處production code。逐一讀 context 分類：**43 處**判定「該補 log 或該收窄型別」並修正；其餘 **118 處** 已有 log/print/使用者可見的錯誤訊息，或是刻意設計成靜默且有正當理由（如 `utils/diagnostics.py` 的診斷收集器本身就該「單一收集項失敗不影響整包匯出」、`__del__`／行程即將 `os._exit()` 前的清理、bare `except: pass` 純屬 cosmetic beep 失敗）。
- **修正原則**：只加 log／收窄例外型別，不改變任何 fallback 行為語義（讀不到設定檔一樣退回 default，串流關閉一樣跳出迴圈）——這是維護者明確要求的邊界，避免修 log 順便動到行為造成新回歸。
- **高風險項目**（原本完全靜默、且屬於使用者會實際感知到「東西無聲壞掉」的路徑）：`config.py` load_config() 5 處設定檔損毀靜默重置、`memory/manager.py`／`stats/tracker.py` 資料檔損毀靜默清空、`ui/app.py` 的靈魂情境／私人詞庫／長期記憶三處 LLM prompt 注入失敗靜默跳過、`audio/recorder.py` 錄音輪詢迴圈例外靜默中斷、`stt/subprocess_whisper.py`／`stt/local_whisper.py` 的 `build_vocab_prompt()` 失敗靜默退回預設 prompt（與歷史 bug 同一條路徑）、多個 UI 設定頁（`vocab_mem_page.py`／`stats_page.py`／`sync_page.py`）清單刷新失敗畫面「無聲空白」。
- **順手修正**：`main.py`／`stt/subprocess_whisper.py`／`hotkey/listener.py`／`ui/mic_indicator.py`／`ui/floating_button.py` 等處的 bare `except:` 收窄為 `except Exception:`，避免誤吞 `KeyboardInterrupt`/`SystemExit`；`ui/settings/soul_page.py:129` 從 bare except 收窄為 `(json.JSONDecodeError, TypeError, ValueError)`（那裡只可能是 JSON 解析錯誤）。

### 四、`utils/permissions.py` Windows 化——確認早已完成，補強實質功能

- **查證**：`git log` 顯示本檔在 `b4094b7`（v2.9.6 Windows Stable — Mac cleanup）就已經移除全部 macOS 專屬邏輯（AXIsProcessTrusted 等 TCC 檢查），`AGENTS.md` 模組表寫「內容仍偏 macOS 導向」是舊描述沒跟著更新，已一併修正。
- **實際問題**：4 個函式裡只有 `ensure_all_permissions()` 被 `ui/app.py` import，但從未被呼叫——整個模組是死碼；`check_microphone()` 永遠回傳 `True`，即使使用者在 Windows 隱私設定裡真的關掉了麥克風權限也偵測不到。
- **決定**：`check_microphone()` 改讀 `CapabilityAccessManager\ConsentStore\microphone` 登錄機碼判斷同意狀態（讀不到機碼/例外一律視為已授權，避免誤報——這只是「額外提示」不是麥克風能否運作的唯一依據，實際能不能用仍以 `general_page.py` 的錄音測試「完全靜音」偵測為準）；`ensure_all_permissions()` 於 `ui/app.py.__init__()` 實際呼叫，被拒時只記一筆 warning log、**不**自動彈出系統設定視窗（啟動流程不該有意外跳窗副作用）；`request_microphone_permission()` 保留供未來 UI 按鈕接線，本次不新增按鈕（避免範圍蔓延）。

### 五、CI Python 版本矩陣

- **問題**：`pyproject.toml` 宣告 `requires-python = ">=3.10,<3.13"`，但 `.github/workflows/ci.yml` 只測 3.12——3.10/3.11 從未被 CI 實際驗證過。
- **決定**：改成 `strategy.matrix.python-version: ["3.10", "3.11", "3.12"]`、`fail-fast: false`（比照 yt_fetch）。`requirements-win.txt` 的重依賴（`faster-whisper`/`ctranslate2`/`PyQt6`）在這三個版本都有預編譯 wheel，不需要退回「只跑 py_compile＋輕量測試子集」的降級方案。順手把 `pyyaml` 明確列進 `pyproject.toml` 的 `dev` extras與 CI 的測試依賴安裝步驟（`tests/test_ci_workflow.py` 直接 import，不該靠 `requirements-win.txt` 透過 `ctranslate2`/`huggingface_hub` 轉手依賴僥倖存在）。

### 意外發現

- 執行 `python -m pytest` 時系統預設 Python 是 **3.14.6**（`C:\Python314\python.exe`），已超出 `pyproject.toml` 宣告的 `<3.13` 上限——本輪任務範圍只要求修 CI matrix，未動 `requires-python` 上限或這台機器的直譯器版本，留給日後若要正式支援/驗證 3.13+ 時再處理。

## 2026-07-22 — CUDA 加速與可攜包實測驗證

在裝有 `requirements-cuda-win.txt` 的機器上驗證 `stt/cuda_check.py:probe_cuda()` 回報 `accel_available=True`，STT worker 實際載入模型於 CUDA（`Model loaded successfully on cuda.`），同段音訊 medium 模型 GPU 0.55s vs CPU 8.57s（約 15.6 倍）——此前只驗證過「有 GPU 缺函式庫時的正確降級」，未驗證過真加速。同時實測 `release_win.ps1 -Lite` 端到端建置（616MB，launcher 現場編譯）與打包產物實際啟動，確認 `opencc` 等依賴進 `.runtime`、無崩潰。兩項填補 `REVIEW.md` 先前列出的未驗證邊界，健康分數 8.3→8.7。

## 2026-07-22 — 上游 main 分支 805b007 審視：吸收 3 項平台無關修正，推進 3.3.0

上游 `jfamily4tw/voicetype4tw-mac` `main` 分支新 commit `805b007`（v2.9.18，2026-07-21）審視完畢。此 commit 主體是 macOS 26 裝置端 LLM（Apple Foundation Models）校正功能，但夾帶三項平台無關修正。

### 採用

1. **`vocab/manager.py` 模糊比對短 ASCII 縮寫守衛**：`apply_vocab_correction()` 對 4 字以下純 ASCII 縮寫（STT/PTT/API）做 edit-distance-1 模糊修正太激進，會誤植詞庫另一個縮寫——本 fork 自己樹上也有同型既有 bug，直接移植上游守衛條件。
2. **OpenCC 簡體→繁體後處理**：獨立抽成通用模組 `utils/zh_convert.py`（不直接搬移 macOS 專屬的 `llm/apple_local.py`），接在幻覺過濾之後、詞彙修正之前。選 `s2t`（純簡轉繁）而非 `s2twp`，避免與使用者自訂詞彙衝突；新增設定開關 `zh_convert_enabled`（預設 `True`，不列入 `LOCAL_KEYS`，理由與 `memory_enabled` 同類）；`opencc-python-reimplemented` 為選用依賴，未安裝優雅降級。
3. **`load_all_learned_words()` 排序穩定化**：排序 key 改為 `(-count, word.casefold(), word)`，行為與上游修法前一致，直接移植同一 key。

### 不採用（Mac 專屬／個人化）

Apple Foundation Models 整套、Mac 打包鏈、Mac 專屬 UI 改動、`COMMON_ALIAS_CORRECTIONS`（原作者個人常用詞別名）、句尾標點保護（Apple Local helper 內部行為）——詳見 `docs/UPSTREAM.md` Skipped 表 805b007 條目；`last_reviewed` 已推進至 `805b007`。

### 版本推進 3.3.0

推進 `paths.py`/`pyproject.toml`/`voicetype_installer.iss` 版本號至 3.3.0，本次不 tag、不發佈。

## 2026-07-22 — 設定視窗署名鏈補正＋Dashboard CUDA 文案誠實化＋截圖重拍

主 session 檢視截圖時發現兩個問題：署名區塊框架錯誤且不完整、Dashboard 的 CUDA 狀態文案與 STT worker 實際行為矛盾。

### 一、`ui/settings_window.py:274` 署名區塊框架修正

- **問題**：舊文字把原創作者（吉米丘、CC58TW）誤植為本 fork 的「主要開發者」，且漏列上游 Windows 專用版維護者 go-mask 與本 fork 維護者 SanHsien——是稍早「品牌殘留清掃」任務遺留的缺口（當時 `credit_box` 文字被標註「原封不動」保留，未連帶檢查框架）。
- **決定**：改寫為完整四層署名鏈（原創／上游 Win 版／本 fork／協助），比照 `NOTICE.md`／`README.md`／`about_window.py` 既有措辭；`about_window.py` 核實本來就四層俱全，未改動。

### 二、Dashboard CUDA 狀態文案誠實化

- **查證**：`ctranslate2.get_cuda_device_count()` 只反映驅動層級「有沒有裝置」，本機確有 RTX 3060、回報 1，但驗證環境未裝 `requirements-cuda-win.txt`，worker 的 `cublas64_12.dll` 硬驗證確實失敗——Dashboard 卻仍顯示「加速可用」，與 worker 實際用 CPU 跑矛盾。
- **決定**：新增 `stt/cuda_check.py:probe_cuda()`，抽出與 worker 完全相同的判定邏輯，Dashboard 與 worker 共用同一真相源；文案改為三態（可用／偵測到 GPU 但缺函式庫／未偵測到 GPU）。新增 `tests/test_cuda_check.py`（6 種情境全 mock）。

### 三、意外發現並已修（`tests/test_diagnostics.py` 不穩定斷言）

`test_opens_explorer_to_highlight_zip_on_windows` 的 mock 攔截範圍是行程全域共用的 `subprocess` module，在特定 Python 建置（uv 安裝的 embeddable 3.11.15）上會一併攔截 `platform.win32_ver()` 內部呼叫，導致呼叫次數斷言必然失敗。已用 `git stash` 在未改動的 HEAD 上重現，確認是既有缺陷。改為篩選 `call_args_list` 裡開頭是 `"explorer"` 的呼叫，不再對總呼叫次數斷言。

## 2026-07-22 — 品牌殘留全面清掃＋原作者個人網址移除

維護者在實機驗證過程中發現：品牌雖已改名，但程式 UI 仍多處顯示舊名「嘴炮輸入法」，`REVIEW.md` 混入簡體字。要求「類似錯誤全都要檢查、改過」，並追加移除程式 UI 裡所有指向原作者個人社群/贊助頁的連結。

- **UI 品牌殘留（6 處）**：`ui/menu_bar.py`、`ui/settings/dashboard_page.py`、三處 `QMessageBox` 標題全數改為新品牌。
- **`ui/app.py:98` 歷史版本註解**：含舊名雙關語，為讓守門測試可對 `ui/**` 做無例外全面掃描，直接拿掉字面量而非開特例。
- **`vocab/manager.py:206` docstring 範例**：改用新品牌同音例子「聲成文」/「生成文」。
- **決定（歷史/上游敘述維持不變）**：`NOTICE.md`／`README.md`／`LICENSE`／`CHANGELOG.md`（原併存的 `VERSIONS.md` 已於 2026-07-24 併入本檔）等描述 fork 出處/歷史沿革的文字保留原名。
- **決定（檔名更名）**：`啟動嘴炮輸入法.bat` → `啟動聲成文.bat`，並更新所有引用；當時 `VERSIONS.md` 提及舊檔名的歷史稽核記錄維持不動（該檔 2026-07-24 已併入 `CHANGELOG.md`「上游繼承版本史」，記錄原樣保留）。
- **決定（`run_voicetype.bat`／`voicetype_installer.iss` 不更名）**：兩者皆非使用者可見品牌文案，橫跨打包鏈與已編譯工具，本次任務無法在 Windows 實機重新編譯驗證，貿然改名風險大於收益，維持現狀。

### 原作者個人網址移除

原則：署名文字保留（MIT 授權與基本禮貌要求），只移除可點擊的個人網址／導流連結；上游 GitHub repo 連結不受影響。

- `ui/settings_window.py`：移除側欄底部整個 SNS 按鈕區塊，保留 `credit_box` 文字署名。
- `ui/settings/common.py`：`SNSButton` 類別一併刪除。
- `voicetype_installer.iss:7`：`MyAppURL` 改為指向本 fork。
- `llm/openrouter.py:53`：`HTTP-Referer`/`X-Title` 改為本 fork 品牌。
- 孤兒資產（6 個 SNS 圖示＋`donate-linepay.jpg`）確認零引用後 `git rm`。

### 簡體字全面清掃

用 Python 腳本逐字元比對「簡體專用字→繁體」對照表（非 grep byte-wise，避免假陽性），對照表刻意排除多音義候選字（后／裡⇔里／台等）避免誤殺合法正體用法。實際掃出 7 處單純打字疏漏，逐字修正，重跑掃描全 repo 零命中。

### 守門測試（新增 `tests/test_brand_and_charset_guard.py`）

三個 pytest 測試：簡體字全 repo 掃描、`ui/**` 舊品牌名稱、`ui/**` 原作者個人網域字串（不鎖上游 GitHub repo 連結）。

- **驗證**：`python -m pytest tests/ -v` 270 passed（266 基準 + 4 新增），10 skipped，與起始基準一致。

## 2026-07-21 — 品牌改名第二階段：資料路徑正名，不寫遷移邏輯

維護者推翻第一階段「怕有真實使用者資料」的保留理由：本機從未實際使用過本程式，不存在任何真實資料。

- **決定（不寫任何 old→new 遷移邏輯）**：直接把 `paths.py:APP_DATA_DIR`／`get_sync_base_dir()` 預設值改成新路徑字面量——第一階段規劃的六條遷移原則前提不成立時永遠不會被執行到，寫出來只是死碼。
- **決定（`voicetype_installer.iss` 補做第一階段排除的兩項）**：`MyAppName` 改 `VoxProse`，`AppId` 換發新 GUID——換 GUID 代表舊版（若有）不會被偵測為可升級對象，本專案無既有安裝基礎，可接受。
- **決定（打包鏈與工具全面跟進）**：會被程式/測試實際讀取比對的字面量一律跟著改；描述「上游是誰、以前叫什麼名字」的歷史沿革敘述保留原名。
- **驗證**：`python -m pytest tests/ -v` 266 passed / 10 skipped；新路徑目錄樹在乾淨環境成功建立，驗證後已清理。

## 2026-07-21 — GitHub repo 更名為 `SanHsien/voxprose`

- **事實記錄**：repo 由 `SanHsien/voicetype` 更名為 `SanHsien/voxprose`（2026-07-21），全 repo `.md` 內約 11 處引用已同步更新。
- **決定（`pyproject.toml` 的 `name` 一併改為 `voxprose`）**：純 packaging metadata，grep 確認無程式碼讀取此欄位值，零風險。`version` 同時推進至 3.2.0。
- **維持不動**：本機工作目錄仍是 `voicetype`，維護者尚未指示更名。

## 2026-07-21 — 品牌改名「聲成文 VoxProse」＋署名補正（go-mask）

維護者拍板品牌規格：中文「聲成文」、英文「VoxProse」、標語「自然開口，清楚成文。」，並補齊過去遺漏的署名——上游 Windows 專用版維護者 go-mask 過去只被當成分支名使用，從未以「維護者」身分列名。

- **決定（系統匣落點依實際程式碼結構）**：規格寫 `ui/tray_manager.py`，但實際字串來源是 `ui/app.py:112`，已在正確落點修改。
- **決定（release ZIP 命名版本號來源改用 `pyproject.toml`）**：不再取自 `paths.py` 的 `BUILD_ID`（純數字格式），改用動態解析的 `X.Y`，格式與規格範例一致。
- **決定（`voicetype_installer.iss` 只改規格明列的兩個欄位）**：`MyAppName`／`AppId` 本次不在授權範圍內，維持原樣（代表安裝檔名與 Start Menu 顯示名稱暫時不一致，屬刻意範圍邊界）。
- **決定（不改 `%APPDATA%\VoiceType4TW` 等實際路徑值）**：維護者明確指示第一階段不動，已用 grep 核對未被觸碰。

## 2026-07-21 — 品牌規格定案表與署名鏈補充（原 `docs/BRANDING.md`，內容併入本檔）

- **品牌呈現細節補充**（中文品牌／英文品牌／中文標語已見上一則決策，此處補完整名稱與英文標語）：完整名稱「聲成文｜本地優先 AI 語音輸入工具」；英文副標「Local-first AI Voice Typing for Traditional Chinese」；英文標語「Speak naturally. Write clearly.」。
- **署名鏈三層**（NOTICE／README／About／AGENTS.md 均需完整呈現）：①原創作者吉米丘（Jimmy）、CC58TW；②上游 Windows 專用版維護 go-mask（`win-go-mask-202607` 分支）；③本 fork（Windows）維護 SanHsien。
- **「無遷移邏輯」決定不重複**：第一階段保留理由與第二階段推翻理由（本機從未實際使用過本程式，無真實資料需要遷移，六條遷移原則因此整批作廢不實作）已完整記錄於上一則「品牌改名第二階段」條目，此處不重寫。
- `docs/BRANDING.md` 全篇內容經核對後確認無獨家未記錄資訊，本則僅補上一則決策未逐字列出的品牌呈現細節與署名三層列表；原檔已刪除。

## 2026-07-21 — 上游更新自動檢查：`last_merged`／`last_reviewed` 雙欄設計

- **決定（雙欄設計）**：`last_merged`（已合併的最後上游 commit）與 `last_reviewed`（已審視過，含決定不採用者）分開記錄，避免「有沒有合併」當判準會讓不適用的 macOS 專屬 commit 永遠重複回報成雜訊。
- **決定（Skipped 表防決策失憶）**：每次審視後決定「不採用」，除推進 `last_reviewed`，必須同時在 Skipped 表補一列，避免日後查無所獲。
- **決定（compare API 而非 `git log` 手動比對；解析失敗必須非 0 退出）**：避免在 CI runner 上全歷史 clone，也避免把「文件被改壞」誤判成「沒有更新」這種更危險的靜默失敗。

## 2026-07-21 — `ui/settings_window.py` god file 拆分（REVIEW.md #7）

前一個 agent 已建立 `ui/settings/` 子套件的部分頁面但未接線進主檔就中斷；本次先驗證半成品可信度，再完成剩餘頁面拆分並接線。

- **驗證半成品**：用 `ast` 逐一抽取並與原始碼 `difflib` 逐行比對，三個既有檔案全部通過，僅空白行尾端空格差異，判定可信、可直接沿用。
- **決定（多重繼承 mixin 而非組合/委派）**：現樹的 `_create_*_page` 方法大量互相依賴同一個 `self`，改組合會是「順手優化」而非機械搬移、範圍大幅超出任務；mixin 讓方法搬到別檔但 `self.xxx` 呼叫方式不變，唯一能同時滿足「純機械搬移」與「拆分」兩要求。
- **決定（`STT_ENGINES` 常數搬到 `common.py`，同步改測試解析目標）**：避免在殼檔重複宣告常數製造兩份定義的技術債。
- **意外發現並修正（`_run_self_check` 的 `__file__` 路徑計算）**：檔案搬到更深一層目錄後，原本兩層 `dirname` 反推 repo root 的邏輯會算錯路徑，補了一次 `os.path.dirname()`；用 `ast` 逐一比對原始檔與新檔（共 63 個項目）後確認這是唯一必要的非空白差異。
- **對外契約**：`from ui.settings_window import SettingsWindow` 不變，`ui/app.py` 零 diff。
- **測試**：`python -m pytest tests/ -v`：246 passed, 10 skipped（拆分前 241 passed）。PyQt6 實機建構煙霧測試：乾淨 venv 直接 import 真正的 `SettingsWindow`，逐一切換全部 7 個分頁並存取關鍵 widget，exit code 0。
- **commit**：`1252a68`。

## 2026-07-20 — v3.1.0 發版工程收尾（UPSTREAM 追蹤、-NoModel 打包、release/dependency-freshness workflow、版本推進）

維護者指示：v3.1.0 發版前最後一批工程項，完成後 fork 全部 commit 將 squash 成單一 commit。

- **決定（`docs/UPSTREAM.md` 記錄雙上游祖先鏈）**：本 fork 同時追蹤 Windows 線與 Mac 主線兩條祖先鏈，squash commit 保留雙親（`51094bf`＋`e5ddc02`），避免日後合併找不到正確共同祖先。
- **決定（`release_win.ps1` 新增 `-NoModel` 而非只有 Lite/Full）**：滿足「有 CUDA 加速但不綁 medium 模型」的中間選項需求。
- **決定（release workflow 只打包 Lite + NoModel，不含 Full）**：Full 版模型體積會讓 ZIP 逼近 GitHub Releases 2GB 上限，且 CI runner 無模型快取。
- **測試**：`python -m pytest tests/ -v`：233 passed, 10 skipped。

## 2026-07-20 — 上游同步（win-go-mask-202607 三步驟安裝＋MIT 補授權）與雙軌授權收斂為全 MIT

- **決定（合併用 merge commit，保留歷史）**：`git merge --no-ff`，只有 `README.md` 產生衝突。
- **決定（README.md 衝突解法）**：保留本 fork 骨架，整合上游三步驟安裝流程，下載連結改指向本 fork，不引入下游販售/贊助段落。
- **決定（LICENSE 全面改版為全 MIT）**：上游已正式補齊 MIT，雙軌授權聲明失去存在理由，改寫為單一 MIT 文件（上游全文＋本 fork 新增部分附加聲明）。
- **測試**：232 passed, 10 skipped，與改動前一致（本批不涉及 `.py` 邏輯變更）。

## 2026-07-20 — Mac 主線吸收收尾批次（13-1／7-5／7-6／11-3）＋剩餘 bug/死碼清理

- **決定（推翻先前「13-1 刻意不搬」的批次範圍限制）**：13-1（`llm/prompts.py`）本次做完，`refine()` 簽章不變，只加防禦性 fallback。
- **決定（11-3 診斷包 Windows 化改寫）**：改用 `platform.win32_ver()` + ctypes `GlobalMemoryStatusEx`（不額外依賴 `psutil`）。
- **決定（順手修復假 stub，非任務外加碼）**：`_run_mic_test` 的「非 macOS 拒絕」擋板是誤植死碼（其後邏輯本來就跨平台），移除並取消 Windows 隱藏。
- **維持不動**：MiniMax 引擎、`target_pid` 精準注入等項目重新檢視後沒有新事證，維持原判斷。
- **測試**：232 passed, 10 skipped（起始 193 passed）；本次開發機仍無 `PyQt6`/`sounddevice`，未實機驗證。

## 2026-07-20 — subprocess_whisper worker 補讀詞彙庫 prompt 欄位（既有 bug 修復）

- **問題**：worker 端 `_stt_worker` 從未讀取 IPC 訊息的 `"prompt"` 欄位，永遠用硬編預設字串，詞彙庫學到的專有名詞從未真正影響本地 Whisper 辨識。
- **決定（修法）**：`_run_transcribe()` 新增 `initial_prompt` 參數，worker 改讀 `msg.get("prompt")`，空/缺 fallback 回預設字串。
- **決定（比照 Mac 版語義，取代而非串接）**：`build_vocab_prompt()` 回傳值本身已是完整語句，正確語義是整個取代而非拼接；`stt/local_whisper.py` 本來就正確接線。
- **測試**：新增 4 個回歸測試，193 passed, 10 skipped。

## 2026-07-20 — Mac 主線功能吸收第 2-5 項（13-2／16-4／7-1~7-3／7-4）

- **決定（13-2 抗幻覺轉錄參數）**：`no_speech_threshold=0.6` + `condition_on_previous_text=False`，比照 Mac 版數值原封不動搬。
- **決定（7-1/7-2/7-3 麥克風裝置/增益/AGC，架構層面最大取捨）**：現樹是 callback-based，Mac 版已改 polling-thread——選擇把功能織進現樹既有架構而非整檔覆蓋，因兩種架構在「加裝置參數、放大 PCM、算 RMS」幾個切入點完全等價。純數學抽成 `audio/gain.py`（無 sounddevice 依賴，可單元測試）。
- **決定（7-4 靜音預檢）**：放在 `_on_audio_complete` 而非 `_process_audio`，避免 VAD 路徑誤判 PTT 殘留狀態。
- **誠實聲明**：本次開發機無 `PyQt6`/`sounddevice`，UI 接線與真實 Whisper 效果未實機驗證，純邏輯部分有 mock/純函式單元測試覆蓋。

## 2026-07-19 — llm/claude.py 欄位名不一致修復（追加，六項修復時的意外發現）

- **決定**：改 `llm/claude.py` 對齊 config/UI 既有欄位名（`anthropic_*`）而非反向改 config，零遷移成本。此 bug 導致 Claude LLM 引擎自始拿到空 key，靜默回傳原文。
- **全 provider 檢查**：grep 全部 provider 逐一比對 DEFAULT_CONFIG，僅 claude 一處中雷。
- **防回歸**：新增 `tests/test_llm_config_keys.py`，AST 靜態掃描驗證欄位名存在於 DEFAULT_CONFIG。

## 2026-07-19 — REVIEW.md 風險表六項修復（API Key 同步／逾時／PTT-VAD 互斥／eval／diagnose_mic／Monaco）

- **決定（API Key 本地化＋一次性遷移，風險表 #4）**：所有 `*_api_key` 欄位動態併入 `LOCAL_KEYS`，並對既有 `config_global.json` 做一次性遷移即刻落盤，避免洩漏窗口。
- **決定（逾時統一常數）**：只補完全沒有 timeout 的兩個 SDK 呼叫點，已有合理 timeout 的呼叫點不動。
- **決定（PTT/VAD 互斥採 PTT 優先）**：PTT 是主動按鍵意圖明確，VAD 是被動偵測可能誤觸發，對使用者最不意外的行為是「照我按的來」。
- **決定（eval → ast 白名單）**：擋節點類型而非字串黑名單，`__import__` 等繞法在結構上不可能通過。
- **決定（diagnose_mic.py 重寫而非刪除）**：刪檔會斷打包鏈（`release_win.ps1` 按檔名複製），且麥克風診斷有實際支援價值。
- **決定（Monaco → Consolas）**：等寬字型比黑體更適合編輯區，且 Windows 內建無 fallback 風險。

## 2026-07-19 — REVIEW.md 四項修復（installer 死引用／Gemini STT／幻覺過濾／paths 死碼）

- **決定（installer）**：移除引用不存在的 `platform_layer\*`，找不到任何歷史紀錄顯示曾規劃具體用途。
- **決定（Gemini STT）**：補分派分支而非移除 UI 選項（實作邏輯平台無關）；順手修正簽章不符與 WAV 重複編碼兩個既有 bug。
- **決定（幻覺過濾）**：抽成不依賴任何 STT 引擎的 `stt/hallucination_filter.py`，接在統一路徑，對本地與雲端引擎一視同仁生效。
- **決定（paths.py 死碼）**：`VOCAB_DIR`/`MEMORY_DIR`/`STATS_DIR` 已 grep 驗證零引用，直接移除而非補實作（跨裝置同步是另一個需求變更）。
- **意外發現（已處理）**：`stt/openrouter_stt.py` 有與修復前 `GeminiSTT` 完全相同的 bug，已比照修法處理。

## 2026-07-19 — README Windows 化改寫

- **決定**：`README.md`/`README.en.md` 改寫為「本 repo 只做 Windows 10/11」定位，功能特色與設定欄位表全部對照現行程式碼重寫。
- **理由**：避免使用者照著 macOS 步驟卡關，或誤以為這裡有 macOS 支援。

## 2026-07-19 — 11 項開發鷹架落地（依 `dev-env-best-practices.md` 範本）

- **決定**：補齊 `CLAUDE.md`、`pyproject.toml`、`tests/` + pytest、`CHANGELOG.md`、`.gitattributes`、`.github/workflows/ci.yml`；全面改寫 `AGENTS.md`/`SKILL.md`/`docs/DEVELOPMENT.md`，清除「Mac 純化版 main」時代遺留的錯誤描述。
- **決定（測試移植策略）**：從舊版 Mac 主線撈回的 6 支 `test_*.py`，只有 2 支測試對象仍存在可移植，其餘跳過並記明原因，不硬套對不存在行為斷言的測試。
- **理由**：`AGENTS.md`/`SKILL.md` 曾宣稱 `CLAUDE.md` 存在但實際不存在，是文件對外承諾與現況不符的直接缺口。

## 2026-07-19 — 雙軌授權聲明 + 引入上游 win-stable 分支

- **決定（授權）**：雙軌 `LICENSE`——上游程式碼誠實揭露無正式授權，SanHsien 新增部分掛 MIT。
- **決定（Windows 路線）**：以活躍維護的 `win-stable`（含完整 Windows 工具鏈）為開發基底，不走「把 Mac 純化的 main 修回跨平台」路線。
- **理由**：main 分支自 v2.9.0 起被 Mac 純化（Windows 健康分數 2/10），`win-stable` 成本低、風險小。

## 2026-07-19 — 建立開發鷹架，比照 sticker-forge / gpt-ai-assistant

- **決定**：補上 `AGENTS.md`、`NOTICE.md`、`SKILL.md`、`docs/DEVELOPMENT.md`、`docs/DECISIONS.md`（本檔）、`README.en.md`，格式比照既有兩個 repo。
- **Review 採 latest-only**：`REVIEW.md` 只放最新一次覆核，不逐版累積歷史。
- **授權誠實揭露**：查證上游與本 fork 都沒有正式 `LICENSE` 檔，如實記錄查證過程與結論，不捏造授權聲明。
- **理由**：讓 AI agent 接手時有一致的專案定位與驗證方式，文件需明確標註平台差異。


## 2026-08-29：上游檢查真的看 PR 與 issue 兩個面向

**決定**：`tools/check_upstream_updates.py` 補上以 GitHub REST `state=all` 收集上游 PR 與 issue
的邏輯，結果併進報告與 `has_updates` / exit code；新增 `tests/test_upstream_tickets.py`。
`docs/UPSTREAM.md` sync-points 裡的 `tickets.reviewed_pr_through` / `reviewed_issue_through`
不動。

**理由**：那兩個欄位早就寫在 sync-points 裡，但**沒有任何程式讀它們**——檢查器只比對各分支的
`last_reviewed`。PR 與 issue 不是「查過沒發現」，是根本沒查，而每週的排程報告長得跟查過一樣綠。
這是艦隊層級的問題（`SanHsien/repo-fleet-ops` 的 `docs/INCIDENTS.md` 第十條，24 個 fork 裡 21 個
都這樣）。

三個實作決定：

- **走本檔既有的 urllib + `GITHUB_TOKEN` 路徑，不引 `gh`。** 艦隊其他 repo 用 `gh`，但這個 repo
  的上游查詢一直是 REST；多引一個 CLI 依賴等於多一條行為不同的路。workflow 本來就給了
  `GITHUB_TOKEN`，不需要改。
- **`state=all`**：一個項目在兩次排程之間被開了又關，對本 fork 來說仍然是從沒審過；而未合併就
  關閉的 PR 永遠不會出現在 commit 軸上。
- **查詢失敗記成 error 不是空清單**，併進既有的「不把這次結果當成確認沒有更新」的非 0 exit code。

**兩個實作陷阱（測試抓到的）**：

1. GitHub 的 issue 端點會把 PR 一起回傳（兩者共用編號空間）。過濾要用「`pull_request` 欄位在不在」
   判斷，**不能用真假值**——回傳空物件時 PR 會被當成 issue 混進來，兩個面向重複計數。
2. 一開始沿用艦隊其他 repo 的 `watermark` 命名，被 `test_no_watermark_jargon_in_source_module`
   擋下來。本 repo 明文只用 `last_merged` / `last_reviewed`，已改成 `last_reviewed_number`。

**證據**：`python -m pytest tests/ -q` → 483 passed / 10 skipped；實跑檢查器 exit 0，報告多出
「上游 Pull requests」與「上游 Issues」兩節，分別停在 `#9` 與 `#8`、之後皆無新項目。

**觸發條件**：報告列出項目時逐筆判斷，理由寫進本檔，再推進 sync-points 的
`tickets.reviewed_*_through`。

## 2026-10-26：第二輪深度掃描的取捨

修復清單見 `REVIEW.md` 31-1～31-13。幾個有取捨的決定：

- **標點全形化只保護「資料」不保護「句讀」**：數字之間的 `,` `:`（1,000、3:30）與 `://` 保持半形，其餘 `, ? ! : ;` 照舊轉全形。英文句子裡的逗號仍會被轉成全形（舊行為），沒有改成「依前後是否為中文」判斷——那會改變既有輸出，屬產品決定。
- **設定視窗只在「目前未顯示」時重讀磁碟設定**：已開著的視窗再被叫出來時不重載，避免洗掉使用者編輯到一半的內容。
- **記憶歸檔衝突用 `_2`、`_3` 後綴，不改檔名規則**：既有歸檔檔名與讀取端都不受影響。
- **翻譯指令的措辭是新寫的**：`llm/prompts.py` 的 `TRANSLATION_INSTRUCTIONS` 只做「翻成目標語文、只輸出譯文」，沒有加語氣或專有名詞規則；要調整措辭屬產品決定。只在一般潤飾路徑附加，助理模式（action_mode）不翻。
- **原子寫入在 Windows 的取捨**：`os.replace` 在目標檔被他人（雲端同步、防毒）以無 FILE_SHARE_DELETE 方式開著時會 PermissionError，直接覆寫反而成功。`write_json_atomic` 先重試 10 次×50ms，仍失敗就退回直接覆寫（等同改動前行為），所以最壞情況不會比改動前差。
- **同步遷移遇到重疊目錄直接跳過並記 log，不彈窗**：這是防呆；要不要改成明確提示使用者屬 UI 決定。
- **原子寫入只套用在設定／記憶／統計／詞彙**（損毀會讓資料歸零的檔案）。`ui_positions.json`、歸檔檔、`sync_path.txt` 損毀的代價低，未動。

**觀察清單（確認存在、刻意不修，需維護者決定）**：

1. `apply_vocab_correction` 對 5 字以上的 ASCII 詞彙也做 edit-distance 1 模糊比對：預設詞庫的 `Slack` 會把使用者講的 `black` 改成 `Slack`。屬上游行為與產品取捨（要不要把 ASCII 詞彙也排除在模糊比對外）。
2. `stats`／`memory`／`vocab` 的讀改寫沒有跨執行緒鎖：VAD 全時模式的 worker 與 PTT 執行緒同時結束時可能互相覆蓋一筆紀錄。補鎖是低風險，但沒有穩定的重現方式，未做。
3. 設定／記憶／統計檔損毀時載入端仍退回空值，下一次存檔就覆蓋掉損毀檔，無法事後搶救。改成「先把損毀檔改名保留」是行為變更，等維護者決定。
4. 選單的情境名稱用 `re.sub(r'^[\W_]+', '', name)` 去前綴，檔名以符號開頭的情境（如 `_work.md`）會對不到檔。
5. Silero VAD 模型下載後沒有雜湊驗證；來源已釘 tag，風險低。
6. 「快速翻譯」只在 LLM 開啟時生效；選單選了翻譯但 LLM 關著時畫面沒有任何提示（既有產品行為，是否要提示屬 UI 決定）。

## 2026-11-08：決定發布 v3.4.5 patch 版本

**決定**：發布 v3.4.5。版本號由 3.4.4 推進至 3.4.5，將累積於 `[Unreleased]` 的 13 項缺陷修復（含 Gemini API key 安全標頭修復、atomic JSON 寫入防損毀、Windows 熱鍵修正等）與依賴防護封裝為正式 patch 版。外部建立 release／tag 動作由維護者／coordinator 審核後執行。

**理由**：
- 維護者已授權代為決定。
- 最新 release 為 v3.4.4，累積之修復已完整通過 CI 與 py_compile 及本機單元測試（516 passed），具備正式發版穩定度。
- 外部 GitHub writes（建立 tag `v3.4.5`、`gh release create --repo SanHsien/voxprose`）依艦隊規則列於報告中由協調員執行。

**重新檢視條件**：
- 下次有新功能或缺陷修正累積需要發版時。

## 2026-12-25：決定發布 v3.4.6 patch 版本

**決定**：發布 v3.4.6，收錄潤飾失敗提示、日誌去除口述內容、Claude 預設模型修正與相依套件更新。

**理由**：v3.4.5 的預設 Claude 模型已退役，潤飾會失敗卻顯示「完成」，而且口述原文會隨診斷包匯出；使用者需要拿到修正。

**限制**：沒有真人音訊與真實 API key 的實測；本機也沒有 Ollama 模型，冷啟動等待時間未量測。

**重新檢視條件**：下次有新功能或缺陷修正需要發版時。

## 2026-12-25：v3.4.6 改以 v3.4.7 發布

**經過**：`nvidia-cublas-cu12` 的下限在同日升到 12.9.3.13，但那一版只有 Linux wheel，v3.4.6 的 NoModel 建置失敗；有 NVIDIA 顯卡的使用者重跑安裝也會失敗。CI 沒有安裝 CUDA 清單，所以當時全綠。

**決定**：下限改為 12.9.2.10，新版列入暫緩；CI 加上「只解析、不安裝」的 CUDA 清單檢查。v3.4.6 的標籤保留、不改寫，發行檔從 v3.4.7 開始。

## 2026-12-28：兩個套件不跟著提高下限

**決定**：Dependabot 開的 10 個套件更新一次處理，其中 8 個採用；`onnxruntime` 與 `nvidia-cublas-cu12` 不採用，並設定不再提醒同樣的更新。

**理由**：`onnxruntime` 1.24.3 沒有 Python 3.10 的版本，提高下限會讓 3.10 裝不起來；現在的寬範圍本來就會讓較新的 Python 裝到新版。`nvidia-cublas-cu12` 12.9.3.13 沒有 Windows 安裝檔，與 v3.4.6 發布失敗同一個原因。

**重新檢視條件**：不再支援 Python 3.10，或 NVIDIA 發布下一版（只略過這一版，之後照常提醒）。

## 2026-12-30：減少不必要的 Actions 執行

維護者有其他 repo 因為推送時執行太多流程而被 GitHub 停用 Actions。本 repo 改為：只改維護紀錄的推送不跑 CI，只改文件的推送不跑 CodeQL。PR、排程與手動執行不變，所以必過檢查不受影響。維護紀錄的連結由推送前的本機檢查把關。

**重審條件**：文件類修改弄壞檢查卻沒被發現時。
