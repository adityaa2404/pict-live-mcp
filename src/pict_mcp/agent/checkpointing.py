from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")


@asynccontextmanager
async def open_sqlite_checkpointer(database_path: str) -> AsyncIterator[object]:
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    path = Path(database_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(path)) as saver:
        yield saver


def checkpoint_config(thread_id: str) -> dict:
    if not thread_id or not thread_id.strip():
        raise ValueError("A non-empty checkpoint thread_id is required.")
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": 50}
