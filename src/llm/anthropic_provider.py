from src.llm.base import LLMProvider


class AnthropicProvider(LLMProvider):
    def __init__(
        self,
        api_key: str,
        scoring_model: str = "claude-haiku-4-5-20251001",
        resume_model: str = "claude-sonnet-4-6",
        **kwargs,
    ):
        self.api_key = api_key
        self.scoring_model = scoring_model
        self.resume_model = resume_model
        self._client = None

    def _get_client(self):
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(api_key=self.api_key)
        return self._client

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        model: str | None = None,
        **kwargs,
    ) -> str:
        client = self._get_client()
        use_model = model or self.scoring_model
        response = client.messages.create(
            model=use_model,
            max_tokens=4096,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
            temperature=temperature,
        )
        return response.content[0].text

    def validate_connection(self) -> tuple[bool, str]:
        try:
            client = self._get_client()
            response = client.messages.create(
                model=self.scoring_model,
                max_tokens=10,
                messages=[{"role": "user", "content": "Respond with: OK"}],
                temperature=0,
            )
            if "OK" in response.content[0].text:
                return True, ""
            return False, "Unexpected response from API. Key may be invalid."
        except Exception as e:
            return False, str(e)
