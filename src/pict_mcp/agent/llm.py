from __future__ import annotations

from pict_mcp.config import Settings


def get_chat_model(settings: Settings):
    """Return an optional LangChain chat model; no provider is required for basic use."""
    if not settings.llm_provider or not settings.llm_model:
        return None
    from langchain.chat_models import init_chat_model

    return init_chat_model(
        settings.llm_model,
        model_provider=settings.llm_provider,
        temperature=0,
    )
