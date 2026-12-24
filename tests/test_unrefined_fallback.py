"""潤飾失敗時的行為：保留原文、讓使用者知道，而且日誌不留口述內容。

不連線：各引擎的 HTTP 呼叫都被換掉。
"""
import logging
from types import SimpleNamespace

import pytest

from llm.base import UnrefinedText, describe_error

SECRET = "這句是口述的私人內容"


def _http_engines():
    from llm.deepseek import DeepSeekLLM
    from llm.gemini import GeminiLLM
    from llm.openrouter import OpenRouterLLM
    from llm.qwen import QwenLLM

    return [
        ("httpx.post", DeepSeekLLM, "deepseek_api_key"),
        ("httpx.post", GeminiLLM, "gemini_api_key"),
        ("httpx.post", OpenRouterLLM, "openrouter_api_key"),
        ("httpx.post", QwenLLM, "qwen_api_key"),
    ]


def _boom(*args, **kwargs):
    raise RuntimeError(f"server echoed: {SECRET}")


def test_failed_engines_return_marked_original_text_and_log_no_content(monkeypatch, capsys):
    monkeypatch.setattr("httpx.post", _boom)
    for _, engine, key in _http_engines():
        result = engine({key: "k"}).refine(SECRET, "p")
        assert result == SECRET, engine
        assert isinstance(result, UnrefinedText), engine
        assert SECRET not in result.reason, engine
    assert SECRET not in capsys.readouterr().out


def test_missing_api_key_is_reported_as_unrefined():
    for _, engine, _key in _http_engines():
        assert engine({}).refine(SECRET, "p").reason == "未設定 API 金鑰"


def test_ollama_failure_is_marked_and_success_is_not_logged(monkeypatch, capsys):
    from llm.ollama import OllamaLLM

    seen = {}

    def ok(url, json, timeout):
        seen["timeout"] = timeout
        return SimpleNamespace(raise_for_status=lambda: None,
                               json=lambda: {"message": {"content": f" {SECRET}。 "}})

    monkeypatch.setattr("requests.post", ok)
    result = OllamaLLM({}).refine(SECRET, "p")
    assert result == f"{SECRET}。" and not isinstance(result, UnrefinedText)
    connect, read = seen["timeout"]
    assert connect <= 5 < read  # 沒啟動要快速放棄，冷啟動要等得到

    monkeypatch.setattr("requests.post", _boom)
    assert isinstance(OllamaLLM({}).refine(SECRET, "p"), UnrefinedText)
    assert SECRET not in capsys.readouterr().out


def test_describe_error_keeps_status_but_not_message():
    error = RuntimeError(SECRET)
    error.response = SimpleNamespace(status_code=400)
    assert describe_error(error) == "RuntimeError（HTTP 400）"


def test_vocab_learning_ignores_unrefined_text(monkeypatch):
    """潤飾失敗時回傳的是整句原文，不能被當成「AI 抓到的關鍵字」存進詞庫。"""
    from vocab import manager

    saved = []
    monkeypatch.setattr(manager, "load_auto_memory", dict)
    monkeypatch.setattr(manager, "_save_auto_memory", saved.append)
    client = SimpleNamespace(refine=lambda text, prompt: UnrefinedText(text, "逾時"))
    manager.learn_from_text_with_llm(client, SECRET)
    assert saved == []


@pytest.mark.parametrize("outcome, state, notice", [
    (UnrefinedText(SECRET, "逾時"), "error", "未潤飾，已保留原文"),
    (RuntimeError(SECRET), "error", "未潤飾，已保留原文"),
    ("潤飾後的句子", "done", None),
])
def test_app_tells_the_user_when_text_was_not_refined(monkeypatch, caplog, outcome, state, notice):
    pytest.importorskip("PyQt6")
    from ui import app as app_module

    signals, injected = [], []

    def refine(text, prompt):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    fake = SimpleNamespace(
        config={"llm_enabled": True},
        ui_signal=SimpleNamespace(emit=signals.append),
        stt=SimpleNamespace(transcribe=lambda audio, language: SECRET),
        llm=SimpleNamespace(refine=refine),
        injector=SimpleNamespace(inject=injected.append),
        _get_effective_scenario=lambda: "default",
        _build_llm_prompt=lambda text, is_assistant: "p",
        _apply_basic_soul_rules=lambda text: text,
    )
    monkeypatch.setattr("stats.tracker.record_session", lambda *a: None)
    monkeypatch.setattr("memory.manager.add_entry", lambda *a: None)
    monkeypatch.setattr("vocab.manager.apply_vocab_correction", lambda text: text)
    with caplog.at_level(logging.DEBUG):
        app_module.VoiceTypeApp._process_audio(fake, [0] * 9000)

    assert injected == [SECRET if notice else outcome]
    assert [s["value"] for s in signals if s["type"] == "state"][-1] == state
    assert [s["value"] for s in signals if s["type"] == "suffix"] == ([notice] if notice else [])
    assert SECRET not in caplog.text
