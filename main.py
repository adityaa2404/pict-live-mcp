from fastmcp import FastMCP

from app.tools.mcp_tools import register_tools
from app.utils.logger import logger


mcp = FastMCP(
    "PICT Live MCP Server",
    instructions=(
        "Live MCP server for the public PICT Interview Room. "
        "Tools use current pict.live pages and cached live data. "
        "Missing source values are returned as null rather than invented."
    ),
)

register_tools(mcp)

if __name__ == "__main__":
    logger.info("Starting PICT Live MCP Server over stdio")
    mcp.run(transport="stdio")
