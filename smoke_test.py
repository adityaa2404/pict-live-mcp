
import asyncio
from pprint import pprint

from fastmcp import Client

from main import mcp
from app.browser.crawl4ai_runtime import crawl4ai_runtime


async def main():
    try:
        async with Client(mcp) as client:

            # Test 1: Discover registered MCP tools
            tools = await client.list_tools()
            names = {tool.name for tool in tools}

            print("\nRegistered MCP tools:")
            for name in sorted(names):
                print("-", name)

            expected = {
                "refresh_live_data",
                "search_company",
                "get_candidate_interviews",
                "get_company_questions_by_topic",
                "check_company_experience",
                "get_interview",
                "get_profile",
                "get_comments",
                "search_role",
                "search_technology",
                "compare_interviews",
                "latest_experiences",
                "company_statistics",
                "search_keyword",
                "summarize_interview",
                "extract_questions",
                "pict_live_resume",
                "placed27_refresh",
                "placed27_resume",
                "placed27_status",
                "placed27_search",
                "placed27_get_page",
                "placed27_ask",
                "placed27_inventory",
                "placed27_list_pages",
                "placed27_list_tables",
            }

            missing = expected - names

            if missing:
                raise RuntimeError(f"Missing MCP tools: {missing}")

            print(f"\nTool registration passed: {len(names)} tools")

            # Test 2: Force a fresh crawl of PICT Live
            print("\nRefreshing live PICT data...")

            refresh = await client.call_tool(
                "refresh_live_data",
                {"max_pages": 25},
            )

            pprint(
                refresh.data
                if refresh.data is not None
                else refresh.content
            )

            # Test 3: Retrieve latest experiences
            print("\nFetching latest experiences...")

            result = await client.call_tool(
                "latest_experiences",
                {"limit": 5}
            )

            records = (
                result.data
                if result.data is not None
                else result.content
            )

            pprint(records)

            print("\nSmoke test completed.")

    finally:
        await crawl4ai_runtime.close()


if __name__ == "__main__":
    asyncio.run(main())
