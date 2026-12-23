from pathlib import Path

import anthropic
import httpx2
import pytest
from langchain_anthropic import ChatAnthropic
from langchain_aws import ChatBedrockConverse

from fin_assist.config import Settings
from fin_assist.errors import ConfigError
from fin_assist.llm import describe_provider_error, make_chat_model

from ..chat_fakes import client_error


def make(**values: object) -> Settings:
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]


def test_bedrock_is_the_default_with_the_global_sonnet_profile(
    clean_env: pytest.MonkeyPatch,
) -> None:
    model = make_chat_model(make(aws_region="eu-west-1"))
    assert isinstance(model, ChatBedrockConverse)
    assert model.model_id == "global.anthropic.claude-sonnet-4-6"
    assert model.region_name == "eu-west-1"
    assert model.temperature == 0


def test_bedrock_takes_the_aws_profile(clean_env: pytest.MonkeyPatch, tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.write_text("[profile research]\nregion = us-east-1\n")
    clean_env.setenv("AWS_CONFIG_FILE", str(config))
    model = make_chat_model(make(aws_profile="research"))
    assert isinstance(model, ChatBedrockConverse)
    assert model.credentials_profile_name == "research"


def test_bedrock_takes_explicit_keys(clean_env: pytest.MonkeyPatch) -> None:
    model = make_chat_model(
        make(aws_access_key_id="AKIA-test", aws_secret_access_key="secret", aws_session_token="t")
    )
    assert isinstance(model, ChatBedrockConverse)
    assert model.aws_access_key_id is not None
    assert model.aws_access_key_id.get_secret_value() == "AKIA-test"
    assert model.aws_session_token is not None
    assert model.aws_session_token.get_secret_value() == "t"


def test_the_anthropic_api_needs_a_key(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigError, match="ANTHROPIC_API_KEY"):
        make_chat_model(make(llm_provider="anthropic"))


def test_the_anthropic_api_uses_the_key_and_its_model_name(clean_env: pytest.MonkeyPatch) -> None:
    model = make_chat_model(make(llm_provider="anthropic", anthropic_api_key="sk-ant-test"))
    assert isinstance(model, ChatAnthropic)
    assert model.anthropic_api_key.get_secret_value() == "sk-ant-test"
    assert model.model == "claude-sonnet-4-6"


@pytest.mark.parametrize("provider", ["bedrock", "anthropic"])
def test_temperature_default_sends_none(clean_env: pytest.MonkeyPatch, provider: str) -> None:
    model = make_chat_model(
        make(llm_provider=provider, anthropic_api_key="sk-ant-test", llm_temperature="default")
    )
    assert isinstance(model, ChatBedrockConverse | ChatAnthropic)
    assert model.temperature is None


def test_temperature_is_read_from_the_environment(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("LLM_TEMPERATURE", "0.5")
    model = make_chat_model(make())
    assert isinstance(model, ChatBedrockConverse)
    assert model.temperature == 0.5


def test_provider_errors_are_described_with_their_code_and_status() -> None:
    error = client_error("AccessDeniedException", 403, "no access to this model")
    assert (
        describe_provider_error(error)
        == "AccessDeniedException (HTTP 403): no access to this model"
    )
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    status = anthropic.APIStatusError(
        "overloaded", response=httpx2.Response(529, request=request), body=None
    )
    assert describe_provider_error(status) == "HTTP 529: overloaded"
    assert describe_provider_error(anthropic.APIConnectionError(request=request)).startswith(
        "cannot connect"
    )


def test_a_connection_failure_is_a_provider_error() -> None:
    import botocore.exceptions

    from fin_assist.llm import PROVIDER_ERRORS

    error = botocore.exceptions.EndpointConnectionError(endpoint_url="https://bedrock.example")
    assert isinstance(error, PROVIDER_ERRORS)
    assert "Could not connect" in describe_provider_error(error)
