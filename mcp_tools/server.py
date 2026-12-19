"""게시판 MCP 서버 (stdio): python -m mcp_tools.server

MCP 클라이언트(Claude Desktop, MCP Inspector 등)에 tool 4개를 노출한다.
실제 동작은 tools.call_tool이 하고, 여기서는 MCP 형식으로 감싸기만 한다.
"""
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from db import init_db
from mcp_tools.tools import TOOLS, call_tool

mcp = MCPServer("board-ai")


def run(name, **args):
    response = call_tool(name, args)
    if not response["ok"]:
        # ToolError여야 메시지가 클라이언트까지 간다 (다른 예외는 "Error executing tool"로 가려짐)
        raise ToolError(f"[{response['error']['code']}] {response['error']['message']}")
    return response["result"]


@mcp.tool(description=TOOLS["search_posts"]["description"])
def search_posts(query: str, limit: int = 5) -> list[dict]:
    return run("search_posts", query=query, limit=limit)


@mcp.tool(description=TOOLS["find_similar_posts"]["description"])
def find_similar_posts(text: str, limit: int = 5) -> list[dict]:
    return run("find_similar_posts", text=text, limit=limit)


@mcp.tool(description=TOOLS["get_post"]["description"])
def get_post(post_id: int) -> dict:
    return run("get_post", post_id=post_id)


@mcp.tool(description=TOOLS["recommend_tags"]["description"])
def recommend_tags(title: str, body: str = "", limit: int = 5) -> list[dict]:
    return run("recommend_tags", title=title, body=body, limit=limit)


if __name__ == "__main__":
    init_db()
    mcp.run("stdio")
