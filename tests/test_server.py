import pytest
from fastmcp import Client

from pict_mcp.config import Settings
from pict_mcp.server import create_server
from pict_mcp.store import Store


@pytest.mark.asyncio
async def test_server_exposes_seven_tools_and_calls_data_status(tmp_path):
    store = Store(str(tmp_path / "pict.sqlite"))
    mcp = create_server(store, Settings(db_path=str(tmp_path / "pict.sqlite")))
    async with Client(mcp) as client:
        tools = await client.list_tools()
        result = await client.call_tool("data_status")
    names = {tool.name for tool in tools}
    assert names == {
        "search_experiences",
        "get_experience",
        "list_companies",
        "company_overview",
        "compare_companies",
        "data_status",
        "prepare_for_company",
    }
    assert not getattr(result, "isError", False)
    store.close()
