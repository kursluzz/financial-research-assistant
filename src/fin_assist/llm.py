"""The chat model. The provider is chosen in settings; the rest of the code sees one LangChain
chat model, so the agent graph does not know whether it talks to Bedrock or the Anthropic API.

Retries are the SDKs' own, in one layer: botocore's `standard` mode on Bedrock, the `anthropic`
SDK's on the Anthropic API. What is still raised after them is a provider error
(`PROVIDER_ERRORS`), and the agent ends the turn as `failed`.
"""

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


def make_chat_model(settings: Settings) -> BaseChatModel:
    """The chat model of the configured provider, at LLM_TEMPERATURE (0 unless set)."""
    temperature = None if settings.llm_temperature == "default" else settings.llm_temperature
    if settings.llm_provider == "anthropic":
        api_key = secret(settings.anthropic_api_key)
        if api_key is None:
            raise ConfigError("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY in .env")
        return ChatAnthropic(
            model_name=settings.model,
            api_key=settings.anthropic_api_key,  # pyright: ignore[reportArgumentType]
            temperature=temperature,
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
        temperature=temperature,
        max_tokens=settings.llm_max_tokens,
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
