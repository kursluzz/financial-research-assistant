import pytest
from anthropic import Anthropic
from anthropic.lib.bedrock import AnthropicBedrock

from fin_assist.config import Settings
from fin_assist.errors import ConfigError
from fin_assist.llm import make_client


def make(**values: object) -> Settings:
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]


def test_bedrock_client_uses_the_configured_region(clean_env: pytest.MonkeyPatch) -> None:
    client = make_client(make(aws_region="eu-west-1"))
    assert isinstance(client, AnthropicBedrock)
    assert str(client.base_url) == "https://bedrock-runtime.eu-west-1.amazonaws.com"


def test_bedrock_client_takes_the_aws_profile(clean_env: pytest.MonkeyPatch) -> None:
    client = make_client(make(aws_profile="research"))
    assert isinstance(client, AnthropicBedrock)
    assert client.aws_profile == "research"


def test_bedrock_client_takes_explicit_keys(clean_env: pytest.MonkeyPatch) -> None:
    client = make_client(
        make(
            aws_access_key_id="AKIA-test",
            aws_secret_access_key="secret",
            aws_session_token="token",
        )
    )
    assert isinstance(client, AnthropicBedrock)
    assert client.aws_access_key == "AKIA-test"
    assert client.aws_secret_key == "secret"
    assert client.aws_session_token == "token"


def test_anthropic_client_needs_an_api_key(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigError, match="ANTHROPIC_API_KEY"):
        make_client(make(llm_provider="anthropic"))


def test_anthropic_client_uses_the_api_key(clean_env: pytest.MonkeyPatch) -> None:
    client = make_client(make(llm_provider="anthropic", anthropic_api_key="sk-ant-test"))
    assert isinstance(client, Anthropic)
    assert client.api_key == "sk-ant-test"
