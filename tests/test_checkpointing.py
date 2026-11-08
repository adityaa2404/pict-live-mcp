import pytest
from langgraph.graph import END, START, StateGraph

from app.agent.checkpointing import checkpoint_config, open_sqlite_checkpointer


@pytest.mark.asyncio
async def test_sqlite_checkpointer_persists_graph_state_between_connections(tmp_path):
    database = tmp_path / "checkpoints" / "agent.sqlite3"
    graph_builder = StateGraph(dict)
    graph_builder.add_node("complete", lambda state: {"value": state["value"] + 1})
    graph_builder.add_edge(START, "complete")
    graph_builder.add_edge("complete", END)

    config = checkpoint_config("placed27:test-run")
    async with open_sqlite_checkpointer(str(database)) as saver:
        graph = graph_builder.compile(checkpointer=saver)
        result = await graph.ainvoke({"value": 4}, config=config)
        assert result["value"] == 5

    async with open_sqlite_checkpointer(str(database)) as saver:
        snapshot = await saver.aget_tuple(config)
        assert snapshot is not None
        assert snapshot.config["configurable"]["thread_id"] == "placed27:test-run"


def test_checkpoint_config_requires_thread_id():
    with pytest.raises(ValueError, match="thread_id"):
        checkpoint_config(" ")
