from unittest.mock import patch, MagicMock

from src.llm.ollama import OllamaProvider


def test_ollama_init_defaults():
    p = OllamaProvider()
    assert p.host == "http://localhost:11434"
    assert p.model == "gemma2"


def test_ollama_init_custom():
    p = OllamaProvider(host="http://192.168.1.100:11434/", model="llama3")
    assert p.host == "http://192.168.1.100:11434"
    assert p.model == "llama3"


def test_ollama_get_provider():
    from src.llm.base import get_provider

    p = get_provider("ollama")
    assert isinstance(p, OllamaProvider)


@patch("src.llm.ollama.httpx.post")
def test_ollama_complete(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"response": "test output"}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    p = OllamaProvider()
    result = p.complete("system", "user")
    assert result == "test output"
    mock_post.assert_called_once()


@patch("src.llm.ollama.httpx.get")
def test_ollama_validate_success(mock_get):
    mock_get.return_value = MagicMock(status_code=200)
    ok, error = OllamaProvider().validate_connection()
    assert ok is True
    assert error == ""


@patch("src.llm.ollama.httpx.get")
def test_ollama_validate_failure(mock_get):
    mock_get.side_effect = Exception("Connection refused")
    ok, error = OllamaProvider().validate_connection()
    assert ok is False
    assert "Connection refused" in error
