import pytest
from pydantic import ValidationError

from fin_assist.config import Settings


def make(**values: object) -> Settings:
    # _env_file=None: read only the environment the test prepared, never the developer's .env.
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]


def test_defaults_use_bedrock_and_the_compose_database(clean_env: pytest.MonkeyPatch) -> None:
    settings = make()
    assert settings.llm_provider == "bedrock"
    assert settings.aws_region == "us-east-1"
    assert settings.database_url == "postgresql://fin:fin@localhost:5433/fin_assist"
    assert settings.tavily_api_key is None


def test_default_model_depends_on_the_provider(clean_env: pytest.MonkeyPatch) -> None:
    assert make().model == "global.anthropic.claude-sonnet-4-6"
    assert make(llm_provider="anthropic").model == "claude-sonnet-4-6"


def test_llm_model_overrides_the_default(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("LLM_MODEL", "global.anthropic.claude-haiku-4-5-20251001-v1:0")
    assert make().model == "global.anthropic.claude-haiku-4-5-20251001-v1:0"


def test_empty_values_count_as_unset(clean_env: pytest.MonkeyPatch) -> None:
    # .env.example ships `TAVILY_API_KEY=`; an empty key must read as "missing", not as "".
    clean_env.setenv("TAVILY_API_KEY", "")
    clean_env.setenv("LLM_MODEL", "")
    settings = make()
    assert settings.tavily_api_key is None
    assert settings.model == "global.anthropic.claude-sonnet-4-6"


def test_secrets_are_hidden_in_repr(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("TAVILY_API_KEY", "tvly-secret")
    settings = make()
    assert settings.tavily_api_key is not None
    assert settings.tavily_api_key.get_secret_value() == "tvly-secret"
    assert "tvly-secret" not in repr(settings)


def test_unknown_provider_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ValidationError):
        make()


def test_aws_keys_must_come_in_pairs(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="AWS_SECRET_ACCESS_KEY"):
        make(aws_access_key_id="AKIA-test")
    with pytest.raises(ValidationError, match="AWS_ACCESS_KEY_ID"):
        make(aws_secret_access_key="secret")


def test_aws_session_token_needs_the_keys(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="AWS_SESSION_TOKEN"):
        make(aws_session_token="token")
