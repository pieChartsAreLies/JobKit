from src.llm.base import LLMProvider


class OpenAIProvider(LLMProvider):
    def __init__(
        self,
        api_key: str,
        scoring_model: str = "gpt-4o-mini",
        resume_model: str = "gpt-4o",
        **kwargs,
    ):
        self.api_key = api_key
        self.scoring_model = scoring_model
        self.resume_model = resume_model
        self._client = None

    def _get_client(self):
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(api_key=self.api_key)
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
        response = client.chat.completions.create(
            model=use_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
        )
        return response.choices[0].message.content

    def validate_connection(self) -> tuple[bool, str]:
        try:
            client = self._get_client()
            response = client.chat.completions.create(
                model=self.scoring_model,
                messages=[{"role": "user", "content": "Respond with: OK"}],
                temperature=0,
                max_tokens=10,
            )
            if "OK" in response.choices[0].message.content:
                return True, ""
            return False, "Unexpected response from API. Key may be invalid."
        except Exception as e:
            return False, str(e)
