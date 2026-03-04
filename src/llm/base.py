from abc import ABC, abstractmethod


class LLMProvider(ABC):
    @abstractmethod
    def complete(self, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str:
        ...

    @abstractmethod
    def validate_connection(self) -> tuple[bool, str]:
        ...

    @staticmethod
    def _parse_json_response(raw: str) -> dict:
        import json
        import re

        cleaned = re.sub(r"```json\s*", "", raw)
        cleaned = re.sub(r"```\s*", "", cleaned)
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if not match:
            return {}
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}


def get_provider(name: str, **kwargs) -> LLMProvider:
    if name == "gemini":
        from src.llm.gemini import GeminiProvider

        return GeminiProvider(**kwargs)
    elif name == "ollama":
        from src.llm.ollama import OllamaProvider

        return OllamaProvider(**kwargs)
    elif name == "openai":
        from src.llm.openai_provider import OpenAIProvider

        return OpenAIProvider(**kwargs)
    elif name == "anthropic":
        from src.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(**kwargs)
    raise ValueError(f"Unknown provider: {name}")
