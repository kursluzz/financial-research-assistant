from pathlib import Path

import anthropic
import httpx2
import pytest
from langchain_anthropic import ChatAnthropic
from langchain_aws import ChatBedrockConverse

from fin_assist.config import Settings
from fin_assist.errors import ConfigError
from fin_assist.llm import describe_provider_error, make_chat_model, temperature, tool_choices

from ..chat_fakes import client_error


def make(**values: object) -> Settings:
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]


def test_bedrock_is_the_default_with_kimi_k2_5(clean_env: pytest.MonkeyPatch) -> None:
    model = make_chat_model(make(aws_region="eu-west-1"))
    assert isinstance(model, ChatBedrockConverse)
    assert model.model_id == "moonshotai.kimi-k2.5"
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
    assert model.model == "claude-haiku-5-5"
    # Claude Haiku 5.5 refuses a temperature, so none is sent unless LLM_TEMPERATURE sets one.
    assert model.temperature is None


@pytest.mark.parametrize(
    ("model_id", "expected"),
    [
        ("claude-haiku-5-5", None),
        ("global.anthropic.claude-haiku-5-5", None),
        ("claude-sonnet-5-5", None),
        ("global.moonshotai.kimi-k3.1", None),
        ("moonshotai.kimi-k2.5", 0.0),
        ("global.anthropic.claude-sonnet-4-6", 0.0),
        ("deepseek.v3.2", 0.0),
    ],
)
def test_without_llm_temperature_models_that_refuse_one_get_none(
    clean_env: pytest.MonkeyPatch, model_id: str, expected: float | None
) -> None:
    assert temperature(make(llm_model=model_id)) == expected


@pytest.mark.parametrize(
    ("model_id", "forced"),
    [
        ("moonshotai.kimi-k2.5", True),
        ("qwen.qwen3-next-80b-a3b", True),
        ("mistral.ministral-3-14b-instruct", True),
        ("google.gemma-3-12b-it", True),
        ("global.anthropic.claude-sonnet-4-6", False),  # langchain-aws knows Claude already
        ("amazon.nova-pro-v1:0", False),
    ],
)
def test_bedrock_models_checked_for_a_forced_tool_choice_declare_it(
    clean_env: pytest.MonkeyPatch, model_id: str, forced: bool
) -> None:
    model = make_chat_model(make(llm_model=model_id))
    assert isinstance(model, ChatBedrockConverse)
    assert model.supports_tool_choice_values is not None
    assert ("tool" in model.supports_tool_choice_values) == (
        forced or "claude" in model_id or "nova" in model_id
    )
    if forced:
        assert tool_choices(model_id) == ("auto", "any", "tool")
    else:
        assert tool_choices(model_id) is None


def test_an_explicit_temperature_is_sent_to_any_model(clean_env: pytest.MonkeyPatch) -> None:
    assert temperature(make(llm_model="claude-haiku-5-5", llm_temperature=0.2)) == 0.2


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
