import json
import pytest
from src.llm.base import LLMProvider, get_provider
from src.llm.gemini import GeminiProvider

def test_base_interface_methods():
    assert hasattr(LLMProvider, "complete")
    assert hasattr(LLMProvider, "validate_connection")

def test_get_provider_gemini():
    provider = get_provider("gemini", api_key="fake-key")
    assert isinstance(provider, GeminiProvider)

def test_get_provider_unknown():
    with pytest.raises(ValueError, match="Unknown provider"):
        get_provider("unknown_provider", api_key="x")

def test_gemini_parse_json_from_fenced():
    raw = '```json\n{"score": 8, "archetype": "Leader"}\n```'
    result = GeminiProvider._parse_json_response(raw)
    assert result["score"] == 8

def test_gemini_parse_json_plain():
    raw = '{"score": 5, "archetype": "Test"}'
    result = GeminiProvider._parse_json_response(raw)
    assert result["score"] == 5

def test_gemini_parse_json_with_surrounding_text():
    raw = 'Here is the result:\n{"score": 7, "archetype": "Builder"}\nDone.'
    result = GeminiProvider._parse_json_response(raw)
    assert result["score"] == 7

def test_gemini_parse_json_failure():
    raw = "This is not JSON at all"
    result = GeminiProvider._parse_json_response(raw)
    assert result == {}
