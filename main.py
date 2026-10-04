import asyncio
from fastmcp import FastMCP
from app.tools.mcp_tools import register_tools
from app.browser.manager import browser_manager
from app.utils.logger import logger

# Initialize FastMCP Server
mcp = FastMCP(
    "PICT Live MCP Server",
    instructions="MCP Server providing AI assistants with structured access to PICT Live interview experiences, company analytics, and question banks."
)

# Register MCP tools
register_tools(mcp)

if __name__ == "__main__":
    logger.info("Starting PICT Live MCP Server...")
    mcp.run()
