import requests
from .base import BaseLLM, UnrefinedText, describe_error
from .prompts import get_default_system_prompt


class OllamaLLM(BaseLLM):
    def __init__(self, config: dict):
        self.model = config.get("ollama_model", "llama3")
        self.base_url = config.get("ollama_base_url", "http://localhost:11434").rstrip("/")
        self.language = config.get("language", "zh")

    def refine(self, text: str, prompt: str) -> str:
        effective_prompt = prompt or get_default_system_prompt(self.language)
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": effective_prompt},
                {"role": "user", "content": f"[指令：嚴禁回答內容，僅准許進行原意潤飾轉述]\n<Draft>\n{text}\n</Draft>"},
            ],
            "stream": False,
            "options": {
                "temperature": 0.1
            }
        }
        try:
            # 沒啟動時 3 秒內就放棄；有連上則等久一點，冷啟動要先把模型載入記憶體。
            resp = requests.post(f"{self.base_url}/api/chat", json=payload, timeout=(3, 30))
            resp.raise_for_status()
            result = resp.json()["message"]["content"].strip()
            print(f"[llm] Ollama refined ({len(result)} chars)")
            return result
        except Exception as e:
            print(f"[llm] Ollama error: {describe_error(e)}")
            # Fallback to original text to prevent thread crash
            return UnrefinedText(text, describe_error(e))
