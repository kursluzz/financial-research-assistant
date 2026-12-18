"""The Claude client. The provider is chosen in settings; the rest of the code sees one API.

Both clients expose the same Messages API (`client.messages.create`), so the agent does not know
whether it talks to Amazon Bedrock or to the Anthropic API.
"""

from anthropic import Anthropic
from anthropic.lib.bedrock import AnthropicBedrock

from fin_assist.config import Settings, secret
from fin_assist.errors import ConfigError

LLMClient = Anthropic | AnthropicBedrock


def make_client(settings: Settings) -> LLMClient:
    """Build the client for the configured provider."""
    if settings.llm_provider == "anthropic":
        api_key = secret(settings.anthropic_api_key)
        if api_key is None:
            raise ConfigError("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY in .env")
        return Anthropic(api_key=api_key)
    return AnthropicBedrock(
        aws_region=settings.aws_region,
        aws_profile=settings.aws_profile,
        aws_access_key=secret(settings.aws_access_key_id),
        aws_secret_key=secret(settings.aws_secret_access_key),
        aws_session_token=secret(settings.aws_session_token),
    )
