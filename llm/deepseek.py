import httpx
from .base import BaseLLM, UnrefinedText, describe_error
from .prompts import get_default_system_prompt

class DeepSeekLLM(BaseLLM):
    """DeepSeek LLM"""

    def __init__(self, config: dict):
        self.api_key = config.get("deepseek_api_key", "")
        self.model = config.get("deepseek_model", "deepseek-chat")
        self.language = config.get("language", "zh")

    def refine(self, text: str, prompt: str) -> str:
        if not self.api_key:
            return UnrefinedText(text, "未設定 API 金鑰")
        effective_prompt = prompt or get_default_system_prompt(self.language)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": effective_prompt},
                {"role": "user", "content": f"[指令：嚴禁回答內容，僅准許進行原意潤飾轉述]\n<Draft>\n{text}\n</Draft>"}
            ],
            "temperature": 0.1,
        }
        try:
            resp = httpx.post(
                "https://api.deepseek.com/chat/completions",
                headers=headers,
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception as e:
            print(f"[DeepSeek LLM Error] {describe_error(e)}")
            return UnrefinedText(text, describe_error(e))
