from abc import ABC, abstractmethod


class UnrefinedText(str):
    """潤飾沒有完成時回傳的原文。

    仍是一般字串，呼叫端可以照貼；要不要提示使用者則用 `isinstance` 判斷。
    用回傳值而不是引擎屬性記錄失敗，因為 Demo 模式會同時用同一個引擎跑多個請求。
    """

    reason: str

    def __new__(cls, text: str, reason: str = ""):
        value = super().__new__(cls, text)
        value.reason = reason
        return value


def describe_error(error: BaseException) -> str:
    """診斷用的錯誤摘要：只有類型與 HTTP 狀態碼，不含訊息本文（可能夾帶口述內容）。"""
    status = getattr(error, "status_code", None) or getattr(
        getattr(error, "response", None), "status_code", None)
    return f"{type(error).__name__}（HTTP {status}）" if status else type(error).__name__


class BaseLLM(ABC):
    @abstractmethod
    def refine(self, text: str, prompt: str) -> str:
        """Refine raw transcription text using the given system prompt."""
        ...

    def warmup(self):
        """Pre-load models or initialize hardware (optional)."""
        pass
