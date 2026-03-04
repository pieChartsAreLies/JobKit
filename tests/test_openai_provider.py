from unittest.mock import patch, MagicMock

from src.llm.openai_provider import OpenAIProvider


def test_openai_init():
    p = OpenAIProvider(api_key="sk-test")
    assert p.scoring_model == "gpt-4o-mini"
    assert p.resume_model == "gpt-4o"


def test_openai_get_provider():
    from src.llm.base import get_provider

    p = get_provider("openai", api_key="sk-test")
    assert isinstance(p, OpenAIProvider)


@patch("src.llm.openai_provider.OpenAIProvider._get_client")
def test_openai_complete(mock_get_client):
    mock_client = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = "test response"
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[mock_choice]
    )
    mock_get_client.return_value = mock_client

    p = OpenAIProvider(api_key="sk-test")
    result = p.complete("system", "user")
    assert result == "test response"


@patch("src.llm.openai_provider.OpenAIProvider._get_client")
def test_openai_complete_custom_model(mock_get_client):
    mock_client = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = "custom model response"
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[mock_choice]
    )
    mock_get_client.return_value = mock_client

    p = OpenAIProvider(api_key="sk-test")
    result = p.complete("system", "user", model="gpt-4o")
    assert result == "custom model response"
    call_kwargs = mock_client.chat.completions.create.call_args[1]
    assert call_kwargs["model"] == "gpt-4o"
