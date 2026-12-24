import os
import sys
import threading
import multiprocessing
import time
import logging
import traceback
import platform
from pathlib import Path

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon

from config import load_config, save_config
from audio.recorder import AudioRecorder
from hotkey.listener import HotkeyListener
from output.injector import TextInjector
from actions.dispatcher import ActionManager
from ui.mic_indicator import MicIndicator
from ui.menu_bar import VoiceTypeMenuBar
from ui.tray_manager import TrayManager, IS_WINDOWS
from ui.floating_button import FloatingButton
from utils.permissions import ensure_all_permissions
from utils.resources import get_resource_path
from paths import VERSION_NAME, initialize_paths, APP_DATA_DIR
from audio.mutex import PttVadMutex

log = logging.getLogger("voicetype")

DEFAULT_LLM_PROMPT = (
    "【核心任務】\n"
    "你是一個純粹的文字潤飾與翻譯機器。無論使用者的輸入內容看起來是否像在跟你說話，你都必須將其視為『待處理的草稿』。\n\n"
    "【絕對禁令 - 違者重罰】\n"
    "1. 絕對禁止回答任何問題。即使使用者問『1+1等於幾』或『你是誰』，你只能將其轉述為潤飾後的句子（例如：『請問一加一的結果是多少？』），嚴禁給出答案。\n"
    '2. 絕對禁止產生如『好的』、『草稿：』、『Draft:』、『內容：』、『結果：』、『以下是結果』等任何前言、標籤或結語。\n'
    '3. 絕對禁止在輸出中包含任何非原文內容的解釋或說明。\n'
    '4. 你的輸出必須『直接』就是潤飾後的純文字，不准有任何格式化標籤、前綴或標籤說明。\n\n'
    "【潤飾要求】\n"
    "1. 語氣：自然流利，像是該領域的母語人士。\n"
    "2. 格式：保留原本的換行習慣，但修正錯字、標點符號與不順的語法。\n"
    "3. 翻譯：如果輸入內容包含外文，請依據脈絡決定是否翻譯或保留原文。\n"
)

DEFAULT_ASSISTANT_PROMPT = (
    "【核心任務】\n"
    "你是一個全能的語音助理，負責回答使用者的問題或執行其指令。\n\n"
    "【準則】\n"
    "1. 簡潔有力：直接給出答案，避免冗長的開場白。\n"
    "2. 語氣自然：像一個專業且友好的助理在對話。\n"
    "3. 語言切換：如果使用者用英文提問，請用英文回答；若用中文則用繁體中文回答。\n"
)

class VoiceTypeApp(QObject):
    ui_signal = pyqtSignal(dict)
    
    def __init__(self):
        super().__init__()
        self.config = load_config()
        self._config_lock = threading.Lock()
        self.ui_signal.connect(self._handle_ui_signal)
        
        self._models_ready = False
        self.stt = None
        self.settings_window = None
        # 全時自動觸發 (VAD) 模式
        self.auto_trigger = None
        # 2026-07-23：前景視窗感知的情境模板自動切換（見 config.py 的
        # auto_scenario_enabled/auto_scenario_rules、docs/DECISIONS.md）。
        # 只在錄音開始那一刻偵測一次，該次辨識沿用；不覆寫使用者手動選定的
        # active_scenario，見 _detect_auto_scenario()/_get_effective_scenario()。
        self._session_scenario_override = None
        self._segment_queue = None
        self._segment_worker = None
        # PTT 與 VAD 全時模式的最小互斥（PTT 優先，見 audio/mutex.py 與
        # docs/DECISIONS.md 的決策理由；REVIEW.md 風險排序表 #10）
        self._recording_mutex = PttVadMutex()
        
        # 1. 核心邏輯 (V52: 正確的依賴注入與初始化順序)
        self.injector = TextInjector()
        self.indicator = MicIndicator()
        self.indicator.start_app() 
        
        # v2.8.27_V87: Modular Branding Application
        from utils.branding import apply_branding
        app = QApplication.instance()
        if app:
            apply_branding(app)
        
        self.indicator._signals.show_settings.connect(self._show_settings)

        # 2026-07-23（broad/dead code 清查）：ensure_all_permissions() 過去只被
        # import 卻從未被呼叫，等於整個 utils/permissions.py 是死碼。實際呼叫
        # 一次，讓麥克風權限被拒的情況至少留一筆 log（見 utils/permissions.py）。
        ensure_all_permissions()

        # Mac 主線 7-1/7-2/7-3：麥克風裝置選擇 + 增益 + AGC（見 config.py mic_device/mic_gain/mic_gain_auto）
        self.recorder = AudioRecorder(
            level_callback=self._on_audio_level,
            device=self.config.get("mic_device"),
            gain=self.config.get("mic_gain", 100),
            gain_auto=self.config.get("mic_gain_auto", True),
        )
        print(f"[v2.8.27_V58] Constructing ActionManager with injector={self.injector}, indicator={self.indicator}")
        self.action_dispatcher = ActionManager(self.injector, self.indicator)
        
        # 2. UI 元件
        # v2.8.27_V57: Use white speech icon as requested (原始需求暱稱「講話圖案」，品牌改名後移除舊名字面量，見 2026-07-22 清掃)
        icon_path = get_resource_path("assets/icon-menubar-w.png")
        self.floating_btn = FloatingButton(icon_path)
        self.menu_bar = VoiceTypeMenuBar(
            self.config, 
            on_quit=self.quit,
            on_toggle_llm=self._on_toggle_llm, 
            on_set_translation=self._on_set_translation,
            on_show_settings=self._show_settings,
            on_config_saved=self._on_config_saved
        )
        self.menu_bar.on_set_template = self._on_set_template
        
        self.tray = TrayManager(
            title="聲成文",
            icon_path=icon_path,
            menu_items=self.menu_bar.get_tray_menu_items() if IS_WINDOWS else self.menu_bar.get_menu_items()
        )
        self.menu_bar.tray = self.tray
        self.menu_bar.floating_btn = self.floating_btn
        
        # 3. 熱鍵監聽
        self.hotkey_listener = HotkeyListener(
            hotkey_configs={
                "ptt": self.config.get("hotkey_ptt", "alt_r"),
                "toggle": self.config.get("hotkey_toggle", "f13"),
                "llm": self.config.get("hotkey_llm", "f14"),
            },
            on_start=self._on_start,
            on_stop=self._on_stop,
            config=self.config
        )
        
        # 4. 初始化
        self.recorder.on_stop = self._on_audio_complete
        self.floating_btn.on_click = self._on_toggle_test
        
        # v2.8.27_V57: Force initial UI refresh to link menus to button/tray
        self.menu_bar.refresh_ui()

    def run(self):
        log.info(f"Starting VoxProse {VERSION_NAME}")
        
        # v2.8.27_V87: Ensure QApplication instance for Event Loop
        app_inst = QApplication.instance()
        if not app_inst:
            log.warning("[main] No QApplication instance found in run(). Creating one...")
            app_inst = QApplication(sys.argv)
            from utils.branding import apply_branding
            apply_branding(app_inst)
            
        # v2.8.27_V68: Synchronous load on Windows to prevent ctranslate2/PyQt thread conflict.
        self._sync_preload_models()

        # v2.9.8: 全時自動觸發模式 (若已啟用)
        self._apply_auto_trigger()

        # 先建立 QSystemTrayIcon 再啟動熱鍵監聽，避免 hotkey callback 在 tray
        # 尚未存在時更新狀態。2026-07-23 實機覆核發現 9f95aa1 將原本會
        # 隱含呼叫 start() 的 self.tray.run() 換成 app_inst.exec() 時漏接此步。
        self.tray.start()
        self.hotkey_listener.start()
        if self.config.get("floating_button_enabled", True):
            self.floating_btn.show()
            
        # v2.8.27_V60: Force show dashboard on startup per user request
        self._show_settings(start_page=0)
        
        # This starts the PyQt event loop (blocking)
        sys.exit(app_inst.exec())

    def _sync_preload_models(self):
        """Synchronous load for Windows to prevent Access Violation from thread conflict."""
        try:
            log.info("[main] Starting sync model preload (Windows Safe Mode)...")
            from llm import get_llm
            from stt import get_stt
            self.llm = get_llm(self.config)
            log.info("[main] LLM engine loaded.")
            self.stt = get_stt(self.config)
            log.info("[main] STT engine loaded. Warming up...")
            self.stt.warmup()
            self._models_ready = True
            log.info("[main] All models ready.")
        except Exception as e:
            log.error(f"[main] Sync preload failed: {e}", exc_info=True)

    def _handle_ui_signal(self, data):
        t = data.get("type")
        v = data.get("value")
        if t == "state":
            if v == "processing":
                self.indicator.set_state("processing")
                self.tray.set_icon("⏳")
            elif v == "done":
                self.indicator.set_state("done")
                self.tray.set_icon("🎙")
            elif v == "error":
                self.indicator.set_state("error")
                self.tray.set_icon("🎙")
        elif t == "suffix":
            self.indicator.set_label_suffix(v)
        elif t == "hide":
            self.indicator.hide()
            self.tray.set_icon("🎙")

    def _on_start(self, mode="ptt"):
        if not self._models_ready:
            self.indicator.show()
            self.indicator.set_label_suffix("模型載入中...")
            self.tray.set_icon("⏳")
            return

        # PTT/切換模式優先權高於 VAD 全時模式：若 VAD 正在擷取一段語音，
        # 直接捨棄該段落再開始 PTT 錄音，避免兩路錄音疊加。
        if self._recording_mutex.on_ptt_start() and self.auto_trigger:
            log.info("[mutex] PTT preempts an in-flight VAD segment; discarding it.")
            self.auto_trigger.abandon_current_segment()

        self._detect_auto_scenario()
        self.indicator.show()

        # v2.8.27_V88: Sync indicator state with LLM/AI modes
        llm_enabled = self.config.get("llm_enabled", False)
        if llm_enabled:
            self.indicator.set_state("ai_recording")
        else:
            self.indicator.set_state("recording")

        self.tray.set_icon("🔴")
        self.recorder.start()

    def _on_stop(self, mode="ptt"):
        self._recording_mutex.on_ptt_stop()
        if not self._models_ready:
            self.indicator.hide()
            self.tray.set_icon("🎙")
            return
        self.recorder.stop()

    def _on_audio_level(self, level):
        self.indicator.set_level(level)

    # ── 2026-07-23: 前景視窗感知的情境模板自動切換 ──
    def _detect_auto_scenario(self):
        """錄音開始那一刻（PTT 按下／toggle 開啟／VAD 段落開始）呼叫一次：
        依目前前景程式套用 `auto_scenario_rules` 規則，決定「這一次」辨識要
        用的情境模板覆蓋值。功能關閉、偵測失敗、或無規則命中，一律維持
        `None`——之後 `_get_effective_scenario()` 會 fallback 回使用者手動
        選定的 `active_scenario`，行為與功能關閉前完全一致（見 docs/DECISIONS.md）。

        刻意每次都先重設為 None 再重新判斷，避免上一次錄音的覆蓋值意外沿用到
        這一次（例如上一次命中規則、這一次功能被使用者中途關閉）。
        """
        self._session_scenario_override = None
        if not self.config.get("auto_scenario_enabled", False):
            return
        try:
            from utils.foreground import get_foreground_process_name, resolve_scenario_for_process
            proc_name = get_foreground_process_name()
            if not proc_name:
                return
            rules = self.config.get("auto_scenario_rules", {}) or {}
            scenario = resolve_scenario_for_process(proc_name, rules)
            if scenario:
                self._session_scenario_override = scenario
                log.info(f"[auto_scenario] Foreground process {proc_name!r} -> scenario {scenario!r}")
        except Exception as e:
            log.warning(f"[auto_scenario] Detection failed: {e}")

    def _get_effective_scenario(self):
        """本次辨識實際要用的情境模板名稱：自動切換命中規則時優先，否則沿用
        使用者手動選定的 `active_scenario`。只影響「這一次」，不寫回 config。"""
        return self._session_scenario_override or self.config.get("active_scenario", "default")

    # ── v2.9.8: 全時自動觸發 (VAD) 模式 ──
    def _apply_auto_trigger(self):
        """依 config 啟動或停止 VAD 自動觸發。啟動/設定變更後呼叫。"""
        enabled = self.config.get("auto_trigger_enabled", False)
        if self.auto_trigger:
            self.auto_trigger.stop()
            self.auto_trigger = None
        if not enabled:
            return
        if not self._models_ready:
            log.warning("[auto] Models not ready; auto trigger not armed.")
            return
        try:
            from audio.auto_trigger import AutoTriggerController
            self.auto_trigger = AutoTriggerController(
                on_segment_start=self._on_auto_segment_start,
                on_segment_stop=self._on_auto_segment_stop,
                level_callback=self._on_audio_level,
                sensitivity=float(self.config.get("auto_trigger_sensitivity", 0.15)),
                silence_sec=float(self.config.get("auto_trigger_silence_sec", 1.5)),
                vad_engine=self.config.get("vad_engine", "rms"),
            )
            self.auto_trigger.start()
        except Exception as e:
            log.error(f"[auto] Failed to arm auto trigger: {e}", exc_info=True)
            self.auto_trigger = None

    def _ensure_segment_worker(self):
        """單一 worker 依序處理語音段落，避免連續講話時輸出順序錯亂。"""
        if self._segment_worker and self._segment_worker.is_alive():
            return
        import queue
        self._segment_queue = queue.Queue()

        def worker():
            while True:
                wav = self._segment_queue.get()
                if wav is None:
                    break
                self._process_audio(wav)

        self._segment_worker = threading.Thread(target=worker, daemon=True)
        self._segment_worker.start()

    def _on_auto_segment_start(self):
        # PTT/切換模式正在錄音時，這次 VAD 觸發直接忽略——不疊加第二路
        # 錄音/UI 狀態；對應的音訊在 _on_auto_segment_stop 也會一併丟棄。
        if self._recording_mutex.on_vad_segment_start():
            log.info("[mutex] Ignoring VAD segment while PTT recording is active.")
            return
        self._detect_auto_scenario()
        # UI 回饋（錄音本身由 AutoTriggerController 負責）
        self.indicator.show()
        if self.config.get("llm_enabled", False):
            self.indicator.set_state("ai_recording")
        else:
            self.indicator.set_state("recording")
        self.tray.set_icon("🔴")

    def _on_auto_segment_stop(self, wav_bytes):
        if self._recording_mutex.on_vad_segment_stop():
            return
        self._ensure_segment_worker()
        self._segment_queue.put(wav_bytes)

    def _on_audio_complete(self, audio_data):
        # 7-4（Mac 主線 v2.9.7，比照 51094bf:main.py:357）：整段錄音峰值 RMS
        # 低於門檻（recorder.is_silent，見 audio/recorder.py:stop()）直接跳過
        # STT，省一次呼叫並與幻覺過濾互補。只涵蓋 PTT/toggle 路徑——VAD 全時
        # 模式（audio/auto_trigger.py）走獨立的 AutoTriggerController stream，
        # 不共用這個 recorder 實例，其靜音判斷另由 min_speech_sec 把關。
        if self.recorder.is_silent:
            log.info("[process] Recording is silent (below threshold), skipping STT.")
            self.ui_signal.emit({"type": "hide", "value": None})
            return
        threading.Thread(target=self._process_audio, args=(audio_data,), daemon=True).start()

    def _process_audio(self, audio_data):
        try:
            self.ui_signal.emit({"type": "state", "value": "processing"})
            llm_enabled = self.config.get("llm_enabled", False)
            action_mode = self.config.get("action_mode", False)
            showcase_mode = self.config.get("showcase_mode", False)
            
            if audio_data is None or len(audio_data) < 8000:
                self.ui_signal.emit({"type": "hide", "value": None})
                return

            from stt.language import get_transcription_language
            lang = get_transcription_language(self.config)
            stt_start_time = time.time()
            text = self.stt.transcribe(audio_data, language=lang)
            stt_duration = time.time() - stt_start_time

            if not text or len(text.strip()) < 1:
                self.ui_signal.emit({"type": "hide", "value": None})
                return

            # --- 0.4. Whisper 幻覺過濾（對本地與雲端引擎都生效）---
            # 統一路徑：不管 text 是 stt/subprocess_whisper.py（本地）還是
            # groq_whisper/openrouter_stt/gemini_stt（雲端 API）算出來的，都在
            # 這裡（主行程、拿到轉錄結果之後）過濾一次，避免把過濾邏輯塞進
            # subprocess_whisper.py 的子行程而增加 IPC 訊息格式的複雜度。
            try:
                from stt.hallucination_filter import is_hallucination
                if is_hallucination(text):
                    log.info(f"[process] Hallucination filtered ({len(text)} chars)")
                    self.ui_signal.emit({"type": "hide", "value": None})
                    return
            except Exception as e:
                log.error(f"[process] Hallucination filter error: {e}")

            # --- 0.45. 簡體→繁體後處理（無論是否啟用 LLM 都執行）---
            # 放在幻覺過濾之後、詞彙修正之前：Whisper 偶爾會把中文誤判成簡體
            # 輸出，本產品定位是繁體中文工具，此步驟先把文字統一成繁體，讓
            # 下面 apply_vocab_correction() 的 edit-distance 比對是在一致的
            # 繁體文字上進行（使用者 custom_vocab.json 內的詞彙一律是繁體），
            # 避免殘留簡體字讓詞庫修正比對不到。概念吸收自上游
            # jfamily4tw/voicetype4tw-mac main 分支 805b007，詳見
            # utils/zh_convert.py 與 docs/DECISIONS.md 2026-07-22 條目。
            try:
                from utils.zh_convert import convert_if_enabled
                text = convert_if_enabled(text, self.config)
            except Exception as e:
                log.error(f"[process] zh_convert error: {e}")

            # --- 0.5. 私人詞庫修正（無論是否啟用 LLM 都執行）---
            try:
                from vocab.manager import apply_vocab_correction
                text = apply_vocab_correction(text)
            except Exception as e:
                log.error(f"[process] Vocab correction error: {e}")
                
            # V62: LocalWhisperSTT 不再返回「系統初始化中」，此守衛保留為安全網
            from stt.status import is_stt_not_ready_text
            if is_stt_not_ready_text(text):
                self.ui_signal.emit({"type": "state", "value": "error"})
                self.ui_signal.emit({"type": "suffix", "value": " 引擎尚未就緒，請稍候重試"})
                log.warning(f"[process] STT returned init message: {text}")
                return

            is_demo = self.config.get("is_demo", False)
            if action_mode and not is_demo:
                if self.action_dispatcher.dispatch(text):
                    self._on_config_saved()
                    return

            final_text = text
            is_llm_used = False
            llm_duration = 0
            
            # V80: 分支出三大展示模式邏輯 (Demo, Showcase, Prefix)
            is_demo = self.config.get("is_demo", False)
            showcase_mode = self.config.get("showcase_mode", False)
            mode_prefix_enabled = self.config.get("mode_prefix_enabled", False)
            active_scenario = self._get_effective_scenario()
            llm_enabled = self.config.get("llm_enabled", False)

            output_content = text
            unrefined_reason = None  # 有值代表該潤飾卻沒潤飾成功，貼上後要告訴使用者

            if (llm_enabled or showcase_mode or action_mode or is_demo) and self.llm:
                from llm.base import UnrefinedText, describe_error
                try:
                    if is_demo:
                        # V80: 情境模擬 Demo 版 (全靈魂展示)
                        import glob
                        from concurrent.futures import ThreadPoolExecutor
                        from paths import SOUL_SCENARIO_DIR
                        # 搜尋所有可用靈魂檔案
                        scenario_files = glob.glob(os.path.join(str(SOUL_SCENARIO_DIR), "*.md"))
                        
                        def process_single_soul(filepath):
                            s_name = os.path.splitext(os.path.basename(filepath))[0]
                            try:
                                with open(filepath, "r", encoding="utf-8") as f:
                                    s_prompt_content = f.read()
                                # 組合完整的靈魂 Prompt
                                full_p = f"{DEFAULT_LLM_PROMPT}\n\n情境設定:\n{s_prompt_content}\n\n待處理內容：\n{text}"
                                s_start = time.time()
                                s_refined = self.llm.refine(text, full_p)
                                s_dur = time.time() - s_start
                                if isinstance(s_refined, UnrefinedText):
                                    return f"[{s_name}] 未潤飾（{s_refined.reason}）：{s_refined}"
                                return f"[{s_name}] {s_refined} ({s_dur:.1f}s)"
                            except Exception as e:
                                return f"[{s_name}] 處理失敗: {e}"

                        # 使用 ThreadPoolExecutor 並行處理，提升展示速度
                        with ThreadPoolExecutor(max_workers=5) as executor:
                            soul_results = list(executor.map(process_single_soul, scenario_files))
                        
                        stt_header = f"[STT] {text} ({stt_duration:.1f}s)"
                        output_content = stt_header + "\n\n" + "\n\n".join(soul_results)
                        is_llm_used = True
                        final_text = output_content # For log usage
                    else:
                        # 單一靈魂處理 (包含 Showcase 和 Prefix)
                        use_assistant_prompt = action_mode and not showcase_mode
                        prompt = self._build_llm_prompt(text, is_assistant=use_assistant_prompt)
                        llm_start_time = time.time()
                        refined = self.llm.refine(text, prompt)
                        llm_duration = time.time() - llm_start_time
                        if isinstance(refined, UnrefinedText):
                            unrefined_reason = refined.reason
                        else:
                            is_llm_used = True
                        
                            # 標點處理
                            from utils.punctuation import to_fullwidth_punctuation
                            refined = to_fullwidth_punctuation(refined, self.config.get("translation_lang"))
                        
                            # V88: 通用後處理，硬核剔除可能的前綴雜訊
                            noise_prefixes = ["草稿：", "草稿:", "Draft:", "Result:", "潤飾後：", "潤飾後:"]
                            for prefix in noise_prefixes:
                                if refined.startswith(prefix):
                                    refined = refined[len(prefix):].strip()
                        
                            final_text = refined # Use for session stats
                        
                            if showcase_mode:
                                stt_header = f"[STT] {text} ({stt_duration:.1f}s)"
                                output_content = f"{stt_header}\n\n[{active_scenario}] {refined} ({llm_duration:.1f}s)"
                            elif mode_prefix_enabled:
                                output_content = f"[{active_scenario}] {refined}"
                            else:
                                output_content = refined
                            
                except Exception as e:
                    unrefined_reason = describe_error(e)
                    output_content = text
                    final_text = text

            # --- 2.5. LLM 未啟用時套用輕量版靈魂規則（Mac 主線 7-5 移植）---
            if not is_llm_used:
                output_content = self._apply_basic_soul_rules(output_content)
                final_text = output_content

            self.injector.inject(output_content)
            
            if unrefined_reason is not None:
                # 文字已經貼上，但不是潤飾過的版本：明確告訴使用者，不要顯示成一般的完成。
                log.warning(f"[llm] Not refined, original text kept: {unrefined_reason}")
                self.ui_signal.emit({"type": "state", "value": "error"})
                self.ui_signal.emit({"type": "suffix", "value": "未潤飾，已保留原文"})
            else:
                # V78: 只有在一切成功後才設定為 done。
                self.ui_signal.emit({"type": "state", "value": "done"})

            # v2.8.27_V61: Record session stats
            try:
                from stats.tracker import record_session
                record_session(stt_duration, len(final_text))
            except Exception as e:
                log.error(f"[stats] Failed to record: {e}")

            # v2.9.6: 記憶系統：記錄本次對話
            try:
                from memory.manager import add_entry
                add_entry(text, final_text if is_llm_used else "")
            except Exception as e:
                log.error(f"[memory] Failed to add entry: {e}")
        except Exception as e:
            log.error(f"[process] Error: {e}")
            self.ui_signal.emit({"type": "hide", "value": None})

    def _apply_basic_soul_rules(self, text: str) -> str:
        """Mac 主線 v2.9.7（7-5，`51094bf:main.py:709-745`）移植：LLM 未啟用（或
        showcase/action/demo 都沒觸發）時，STT 原文直出，完全沒有贅詞清理。這裡補上
        一個不需要呼叫任何 LLM API 的輕量版清理——動態讀取 soul md（底層靈魂 + 當前
        情境檔）的「贅詞清除規則」區段，抽出引號內的贅詞逐一刪除。詞語清單完全由
        使用者在 soul 檔裡自行維護，不 hardcode 在程式碼中。實際的字串解析/刪除邏輯
        在 utils/soul_rules.py（純函式，供單元測試），這裡只負責讀檔。"""
        from paths import SOUL_BASE_PATH, SOUL_SCENARIO_DIR
        from utils.soul_rules import apply_basic_soul_rules

        contents = []
        scenario_name = self._get_effective_scenario()
        scenario_path = SOUL_SCENARIO_DIR / f"{scenario_name}.md"
        for path in (SOUL_BASE_PATH, scenario_path):
            try:
                if path and path.exists():
                    contents.append(path.read_text(encoding="utf-8"))
            except Exception as e:
                log.error(f"[process] basic_soul_rules read error ({path}): {e}")

        try:
            return apply_basic_soul_rules(text, contents)
        except Exception as e:
            log.error(f"[process] basic_soul_rules filler error: {e}")
            return text.strip()

    def _build_llm_prompt(self, text, is_assistant=False):
        from paths import SOUL_SCENARIO_DIR
        base_prompt = DEFAULT_ASSISTANT_PROMPT if is_assistant else DEFAULT_LLM_PROMPT
        scenario_name = self._get_effective_scenario()
        scenario_path = SOUL_SCENARIO_DIR / f"{scenario_name}.md"
        parts = [base_prompt]
        if scenario_path.exists():
            try:
                with open(scenario_path, "r", encoding="utf-8") as f:
                    scenario_content = f.read()
                parts.append(f"當前靈魂情境匯入:\n{scenario_content}")
            except Exception as e:
                # 2026-07-23（broad except 清查）：情境檔讀取失敗時原本完全靜默，
                # LLM prompt「無聲少了一段」卻查不到原因。
                log.warning(f"[process] Scenario file read failed ({scenario_path}): {e}")

        # 私人詞庫強制修正提示
        try:
            from vocab.manager import load_custom_vocab
            custom = load_custom_vocab()
            if custom:
                vocab_str = "、".join(list(custom)[:40])
                parts.append(
                    f"【私人詞庫強制修正】\n"
                    f"以下詞彙為使用者定義的正確用字，請優先使用這些詞彙輸出，不得改用同音異字：\n"
                    f"{vocab_str}"
                )
        except Exception as e:
            log.warning(f"[process] Custom vocab injection failed: {e}")

        # 長期記憶注入
        if self.config.get("memory_enabled", False) and not is_assistant:
            try:
                from memory.manager import get_context_for_llm
                mem_ctx = get_context_for_llm()
                if mem_ctx:
                    parts.append(
                        f"【使用者記憶背景】\n{mem_ctx}\n"
                        f"（以上為歷史語境，僅供參考用詞和風格，勿直接複製輸出。）"
                    )
            except Exception as e:
                log.warning(f"[process] Memory context injection failed: {e}")

        # 快速翻譯：放在最後以優先於情境設定（見 llm/prompts.py）
        if not is_assistant:
            from llm.prompts import get_translation_instruction
            translation = get_translation_instruction(self.config.get("translation_lang"))
            if translation:
                parts.append(translation)

        return "\n\n".join(parts)

    def quit(self):
        try:
            if self.auto_trigger: self.auto_trigger.stop()
            if self.tray: self.tray.stop_ticker()
            if self.hotkey_listener: self.hotkey_listener.stop()
        except Exception:
            # 關閉流程中的清理失敗不影響結果（process 即將整個結束）；
            # 這裡只是把 bare except 收窄，避免誤吞 KeyboardInterrupt/SystemExit。
            pass
        os._exit(0)

    def _on_toggle_llm(self, enabled=None):
        if enabled is None:
            enabled = not self.config.get("llm_enabled", False)
        self.config["llm_enabled"] = enabled
        save_config(self.config)
        
        # v2.8.27_V88: Live update indicator color if recording
        if self.recorder._recording:
            if enabled:
                self.indicator.set_state("ai_recording")
            else:
                self.indicator.set_state("recording")
                
        if self.menu_bar: self.menu_bar.refresh_ui()

    def _on_set_translation(self, lang):
        self.config["translation_lang"] = lang
        save_config(self.config)

    def _on_set_template(self, text, name):
        self.injector.inject(text)

    def _on_config_saved(self, new_config=None):
        with self._config_lock:
            self.config = load_config()
            from llm import get_llm
            from stt import get_stt
            self.llm = get_llm(self.config)
            self.stt = get_stt(self.config)
            self._apply_auto_trigger()
            # Mac 主線 7-1/7-2/7-3：麥克風裝置/增益/AGC 設定變更即時套用
            # （不重建 recorder 物件，避免打斷既有 on_start/on_stop 接線；
            # 下一次 start() 才會用新的 device 開新 stream，屬預期行為）
            self.recorder.device = self.config.get("mic_device")
            self.recorder.gain = self.config.get("mic_gain", 100)
            self.recorder.gain_auto = self.config.get("mic_gain_auto", True)
            if self.menu_bar:
                self.menu_bar.config = self.config
                self.menu_bar.refresh_ui()

    def _on_toggle_test(self):
        if not self.recorder._recording:
            self._on_start("toggle")
        else:
            self._on_stop("toggle")

    def _show_settings(self, start_page=0):
        """顯示設置視窗的中央調度器。"""
        if not self.settings_window:
            from ui.settings_window import SettingsWindow
            self.settings_window = SettingsWindow(on_save=self._on_config_saved, start_page=start_page)
            # 連結測試訊號 (由 SettingsWindow 觸發)
            self.settings_window.test_start.connect(lambda: self._on_start("toggle"))
            self.settings_window.test_stop.connect(self._on_stop)
            self.settings_window.test_toggle.connect(self._on_toggle_test)
        elif not self.settings_window.isVisible():
            # 視窗被重用：它的 config 是建立當下的快照，之後托盤／選單的切換
            # （情境、LLM、動作模式…）已直接寫入磁碟。不重讀的話，按「儲存」
            # 會把這些切換悄悄還原。已開著的視窗不重載，避免洗掉使用者編輯中的內容。
            self.settings_window.refresh_config(load_config())

        # 先讓視窗進入 visible 狀態，再等 tray / floating-button menu 關閉後
        # 重新取回前景。Windows 在 QAction callback 尚未返回時直接 activateWindow()
        # 可能被 shell 拒絕，表面上就像「點了沒反應」。
        self.settings_window.show()
        QTimer.singleShot(0, self._activate_settings_window)

    def _activate_settings_window(self):
        if not self.settings_window:
            return
        if self.settings_window.isMinimized():
            self.settings_window.showNormal()
        else:
            self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()
