"""Settings, read from the environment and from `.env` in the working directory."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["bedrock", "anthropic"]

# The default model of each provider, chosen by the answer evaluation (ADR 0010,
# docs/research/model-eval.md): both passed every check, at 15% and 4% of Claude Sonnet 4.6's cost.
DEFAULT_MODELS: dict[Provider, str] = {
    "bedrock": "moonshotai.kimi-k2.5",
    "anthropic": "claude-haiku-5-5",
}


class Settings(BaseSettings):
    """Every setting the application reads. Field names match the environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,  # `TAVILY_API_KEY=` in .env means "not set"
        extra="ignore",
    )

    llm_provider: Provider = "bedrock"
    llm_model: str | None = None
    # The longest answer the model may write, in tokens.
    llm_max_tokens: int = 4096
    # Sampling temperature. Unset: 0, or none for a model that refuses the parameter (Claude
    # Haiku 5.5 and the other Claude 5 models, Kimi K3). "default" always sends none.
    llm_temperature: float | Literal["default"] | None = None

    # Bedrock. Without explicit keys the client uses the standard AWS chain: AWS_PROFILE,
    # ~/.aws, SSO or a role. Keys are for users who prefer to pass them in .env; the
    # session token comes with temporary keys (SSO, assume-role).
    aws_region: str = "us-east-1"
    aws_profile: str | None = None
    aws_access_key_id: SecretStr | None = None
    aws_secret_access_key: SecretStr | None = None
    aws_session_token: SecretStr | None = None

    anthropic_api_key: SecretStr | None = None
    tavily_api_key: SecretStr | None = None
    database_url: str = "postgresql://fin:fin@localhost:5433/fin_assist"

    # Local embeddings. The model is downloaded once into this folder (about 65 MB).
    embedding_cache_dir: Path = Path.home() / ".cache" / "fin-assist" / "models"
    # Prefix questions with BGE's retrieval instruction. Provisional, until the retrieval
    # evaluation has compared both settings.
    embedding_query_instruction: bool = True

    # Hybrid search: hits returned, candidates taken from each list, and the RRF constant.
    retrieval_top_k: int = 8
    retrieval_candidates: int = 40
    rrf_k: int = 60

    # The agent. Planning adds one model call per question; the choice is made when the graph
    # is built. A tool round is one model turn that asks for tools, however many it asks for.
    planning_enabled: bool = True
    # A scope check before the agent, one short model call: questions outside companies, filings,
    # securities and markets are declined without tools.
    guardrails_enabled: bool = True
    agent_tool_rounds: int = 6
    # Earlier turns of an interactive session the model sees: question and final answer only.
    history_turns: int = 5
    web_search_results: int = 5

    # Langfuse tracing, optional: on when both keys are set.
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_base_url: str = "https://cloud.langfuse.com"

    @model_validator(mode="after")
    def _aws_keys_come_in_pairs(self) -> "Settings":
        if (self.aws_access_key_id is None) != (self.aws_secret_access_key is None):
            raise ValueError("set both AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, or neither")
        if self.aws_session_token is not None and self.aws_access_key_id is None:
            raise ValueError("AWS_SESSION_TOKEN needs AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY")
        if (self.langfuse_public_key is None) != (self.langfuse_secret_key is None):
            raise ValueError("set both LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY, or neither")
        return self

    @property
    def model(self) -> str:
        """The model id to call: LLM_MODEL if set, otherwise the provider's default."""
        return self.llm_model or DEFAULT_MODELS[self.llm_provider]


@lru_cache
def get_settings() -> Settings:
    """The process-wide settings, read once."""
    return Settings()


def secret(value: SecretStr | None) -> str | None:
    """The plain value of an optional secret."""
    return value.get_secret_value() if value is not None else None
