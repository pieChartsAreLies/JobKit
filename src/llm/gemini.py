from src.llm.base import LLMProvider


class GeminiProvider(LLMProvider):
    def __init__(
        self,
        api_key: str,
        scoring_model: str = "gemini-2.0-flash",
        resume_model: str = "gemini-2.5-flash",
        **kwargs,
    ):
        self.api_key = api_key
        self.scoring_model = scoring_model
        self.resume_model = resume_model
        self._client = None

    def _get_client(self):
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        model: str | None = None,
    ) -> str:
        from google.genai import types

        client = self._get_client()
        use_model = model or self.scoring_model
        response = client.models.generate_content(
            model=use_model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=temperature,
            ),
        )
        return response.text

    def validate_connection(self) -> tuple[bool, str]:
        try:
            from google.genai import types

            client = self._get_client()
            response = client.models.generate_content(
                model=self.scoring_model,
                contents="Respond with exactly: OK",
                config=types.GenerateContentConfig(
                    temperature=0,
                    max_output_tokens=10,
                ),
            )
            if "OK" in response.text:
                return True, ""
            return False, "Unexpected response from API. Key may be invalid."
        except Exception as e:
            return False, str(e)

    @staticmethod
    def _parse_json_response(raw: str) -> dict:
        return LLMProvider._parse_json_response(raw)
