"""Wire the agent from settings: the chat model, the indexed filing, web search and the graph."""

from collections.abc import Generator
from contextlib import contextmanager

import psycopg

from fin_assist.agent.filing import PostgresFiling
from fin_assist.agent.graph import AgentSettings, build_graph, memory_checkpointer
from fin_assist.agent.session import Session
from fin_assist.agent.tools import Ledger, build_tools
from fin_assist.agent.tracing import make_tracer
from fin_assist.agent.web import TavilySearch
from fin_assist.config import Settings, secret
from fin_assist.embedding import load_embedder
from fin_assist.llm import make_chat_model
from fin_assist.retrieval.search import SearchSettings


def agent_settings(settings: Settings, planning: bool | None = None) -> AgentSettings:
    return AgentSettings(
        planning=settings.planning_enabled if planning is None else planning,
        guard=settings.guardrails_enabled,
        tool_rounds=settings.agent_tool_rounds,
        history_turns=settings.history_turns,
    )


@contextmanager
def open_session(
    settings: Settings, *, planning: bool | None = None, command: str = "ask"
) -> Generator[Session]:
    """A session over the indexed filing; the database connection closes when it ends.

    Raises `ConfigError` (model provider), `EmbeddingError`, `SearchError` (nothing indexed)
    or `psycopg.OperationalError` (database unreachable) before any question is asked.
    """
    model = make_chat_model(settings)
    embedder = load_embedder(
        settings.embedding_cache_dir, query_instruction=settings.embedding_query_instruction
    )
    search = SearchSettings(
        top_k=settings.retrieval_top_k,
        candidates=settings.retrieval_candidates,
        rrf_k=settings.rrf_k,
    )
    with psycopg.connect(settings.database_url, autocommit=True) as connection:
        filing = PostgresFiling(connection, embedder, search)
        api_key = secret(settings.tavily_api_key)
        web = TavilySearch(api_key, settings.web_search_results) if api_key else None
        config = agent_settings(settings, planning)
        graph = build_graph(
            model, build_tools(filing, web, Ledger()), config, memory_checkpointer()
        )
        tracer = make_tracer(
            settings,
            name=command,
            metadata={
                "model": settings.model,
                "planning": str(config.planning).lower(),
                "guard": str(config.guard).lower(),
                "tool_rounds": str(config.tool_rounds),
            },
        )
        try:
            yield Session(graph, tool_rounds=config.tool_rounds, tracer=tracer)
        finally:
            tracer.flush()
