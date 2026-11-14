from __future__ import annotations


def get_chat_model():
    """Create the configured LangChain chat model, or return None for evidence-only mode."""
    from ..config import settings

    if not settings.llm_provider or not settings.llm_model:
        return None
    try:
        from langchain.chat_models import init_chat_model
        return init_chat_model(
            settings.llm_model, model_provider=settings.llm_provider, temperature=0
        )
    except ImportError as exc:
        raise RuntimeError(
            f"Provider '{settings.llm_provider}' is not installed. "
            "Install its LangChain provider integration."
        ) from exc
