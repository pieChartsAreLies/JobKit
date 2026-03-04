import httpx

from src.llm.base import LLMProvider


class OllamaProvider(LLMProvider):
    def __init__(
        self,
        host: str = "http://localhost:11434",
        model: str = "gemma2",
        **kwargs,
    ):
        self.host = host.rstrip("/")
        self.model = model

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        **kwargs,
    ) -> str:
        response = httpx.post(
            f"{self.host}/api/generate",
            json={
                "model": self.model,
                "prompt": f"{system_prompt}\n\n{user_prompt}",
                "stream": False,
                "options": {"temperature": temperature},
            },
            timeout=120,
        )
        response.raise_for_status()
        return response.json()["response"]

    def validate_connection(self) -> tuple[bool, str]:
        try:
            r = httpx.get(f"{self.host}/api/tags", timeout=5)
            if r.status_code == 200:
                return True, ""
            return False, f"Ollama returned status {r.status_code}"
        except httpx.ConnectError:
            return False, f"Could not connect to Ollama at {self.host}. Is it running? (ollama serve)"
        except Exception as e:
            return False, str(e)
