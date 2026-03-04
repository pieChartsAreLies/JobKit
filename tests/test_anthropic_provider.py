from unittest.mock import patch, MagicMock

from src.llm.anthropic_provider import AnthropicProvider


def test_anthropic_init():
    p = AnthropicProvider(api_key="sk-ant-test")
    assert p.scoring_model == "claude-haiku-4-5-20251001"
    assert p.resume_model == "claude-sonnet-4-6"


def test_anthropic_get_provider():
    from src.llm.base import get_provider

    p = get_provider("anthropic", api_key="sk-ant-test")
    assert isinstance(p, AnthropicProvider)


@patch("src.llm.anthropic_provider.AnthropicProvider._get_client")
def test_anthropic_complete(mock_get_client):
    mock_client = MagicMock()
    mock_content = MagicMock()
    mock_content.text = "test response"
    mock_client.messages.create.return_value = MagicMock(content=[mock_content])
    mock_get_client.return_value = mock_client

    p = AnthropicProvider(api_key="sk-ant-test")
    result = p.complete("system", "user")
    assert result == "test response"


@patch("src.llm.anthropic_provider.AnthropicProvider._get_client")
def test_anthropic_complete_custom_model(mock_get_client):
    mock_client = MagicMock()
    mock_content = MagicMock()
    mock_content.text = "sonnet response"
    mock_client.messages.create.return_value = MagicMock(content=[mock_content])
    mock_get_client.return_value = mock_client

    p = AnthropicProvider(api_key="sk-ant-test")
    result = p.complete("system", "user", model="claude-sonnet-4-6")
    assert result == "sonnet response"
    call_kwargs = mock_client.messages.create.call_args[1]
    assert call_kwargs["model"] == "claude-sonnet-4-6"
