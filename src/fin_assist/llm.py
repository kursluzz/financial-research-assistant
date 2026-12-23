"""The chat model. The provider is chosen in settings; the rest of the code sees one LangChain
chat model, so the agent graph does not know whether it talks to Bedrock or the Anthropic API.

Retries are the SDKs' own, in one layer: botocore's `standard` mode on Bedrock, the `anthropic`
SDK's on the Anthropic API. What is still raised after them is a provider error
(`PROVIDER_ERRORS`), and the agent ends the turn as `failed`.
"""

from typing import Literal

import anthropic
import botocore.exceptions
from botocore.config import Config
from langchain_anthropic import ChatAnthropic
from langchain_aws import ChatBedrockConverse
from langchain_core.language_models import BaseChatModel

from fin_assist.config import Settings, secret
from fin_assist.errors import ConfigError

# Errors that mean the provider could not answer: a refused request (access, throttling,
# validation), a connection that failed, or a timeout, after the SDK's own retries.
PROVIDER_ERRORS: tuple[type[Exception], ...] = (
    botocore.exceptions.ClientError,
    botocore.exceptions.BotoCoreError,
    anthropic.APIError,
)

# Up to 3 attempts in all; a long answer can take a while, so the read timeout is generous.
_BEDROCK_CONFIG = Config(retries={"mode": "standard", "max_attempts": 3}, read_timeout=120)
_ANTHROPIC_RETRIES = 2

# Models that answer HTTP 400 to a temperature: the Claude 5 generation on the Anthropic API and
# on Bedrock, and Kimi K3 on Bedrock. Matched as part of the model id.
_NO_TEMPERATURE = (
    "claude-haiku-5",
    "claude-sonnet-5",
    "claude-opus-5",
    "claude-fable-5",
    "claude-mythos-5",
    "kimi-k3",
)


# Bedrock models that obey a forced tool choice, checked with a Converse call on 2026-12-23.
# langchain-aws forces a tool only for the families it lists (Claude, Nova, Mistral Large, GLM,
# DeepSeek); for any other model it sends none, so the planner's structured-output call is a
# suggestion, and a model may answer it by calling a tool from the prompt instead of the plan.
_FORCED_TOOL_CHOICE = (
    "moonshotai.kimi-k2",
    "minimax.",
    "openai.gpt-oss",
    "mistral.",
    "qwen.",
    "google.gemma",
    "nvidia.nemotron",
)


def tool_choices(model: str) -> tuple[Literal["auto", "any", "tool"], ...] | None:
    """The tool choices to declare for a Bedrock model, or None to keep langchain-aws's own."""
    if any(family in model for family in _FORCED_TOOL_CHOICE):
        return ("auto", "any", "tool")
    return None


def temperature(settings: Settings) -> float | None:
    """LLM_TEMPERATURE; unset, 0 for a model that takes one and None (send none) otherwise."""
    if settings.llm_temperature == "default":
        return None
    if settings.llm_temperature is not None:
        return settings.llm_temperature
    return None if any(name in settings.model for name in _NO_TEMPERATURE) else 0.0


def make_chat_model(settings: Settings) -> BaseChatModel:
    """The chat model of the configured provider, at its temperature (see `temperature`)."""
    if settings.llm_provider == "anthropic":
        api_key = secret(settings.anthropic_api_key)
        if api_key is None:
            raise ConfigError("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY in .env")
        return ChatAnthropic(
            model_name=settings.model,
            api_key=settings.anthropic_api_key,  # pyright: ignore[reportArgumentType]
            temperature=temperature(settings),
            max_tokens_to_sample=settings.llm_max_tokens,
            max_retries=_ANTHROPIC_RETRIES,
            timeout=None,
            stop=None,
        )
    return ChatBedrockConverse(
        model=settings.model,
        region_name=settings.aws_region,
        credentials_profile_name=settings.aws_profile,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
        aws_session_token=settings.aws_session_token,
        temperature=temperature(settings),
        max_tokens=settings.llm_max_tokens,
        supports_tool_choice_values=tool_choices(settings.model),
        config=_BEDROCK_CONFIG,
    )


def describe_provider_error(error: Exception) -> str:
    """A one-line description of a provider error: the provider's code and message."""
    if isinstance(error, botocore.exceptions.ClientError):
        details = error.response.get("Error", {})
        code = details.get("Code", "ClientError")
        status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        message = details.get("Message", str(error))
        return f"{code}{f' (HTTP {status})' if status else ''}: {message}"
    if isinstance(error, anthropic.APIStatusError):
        return f"HTTP {error.status_code}: {error.message}"
    if isinstance(error, anthropic.APIConnectionError):
        return f"cannot connect: {error}"
    return f"{type(error).__name__}: {error}"
