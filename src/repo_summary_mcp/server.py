"""MCP server: hand an AI assistant the facts it needs to summarize a public GitHub repo.

The server deliberately contains no LLM. The assistant that calls these tools
(Claude, etc.) writes the summary itself, so users need no extra API key.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import __version__, github

mcp = MCPServer(
    "repo-summary",
    version=__version__,
    instructions=(
        "Tools for reading public GitHub repositories. To summarize a repo, call "
        "get_repo_context with its link, then write ONE short paragraph (under 80 words) "
        "covering what it does, the main technology, and how it is used. Base the summary "
        "only on what the tools return and say so if the README is missing or thin."
    ),
)


@mcp.tool()
def get_repo_context(url: str) -> dict:
    """Get everything needed to summarize a public GitHub repo in one call:
    overview (description, topics, languages, stars, license), README text, and
    file structure. Pass a link such as https://github.com/owner/repo."""
    ref = github.parse_repo_url(url)
    return {
        "overview": github.get_overview(ref),
        "readme": github.get_readme(ref),
        "structure": github.get_structure(ref),
    }


@mcp.tool()
def get_repo_overview(url: str) -> dict:
    """Get a public GitHub repo's description, topics, language mix, stars, forks,
    license, last push date, and whether it is a fork or archived."""
    return github.get_overview(github.parse_repo_url(url))


@mcp.tool()
def get_repo_readme(url: str) -> dict:
    """Get a public GitHub repo's README text (trimmed to a safe length)."""
    return github.get_readme(github.parse_repo_url(url))


@mcp.tool()
def get_repo_structure(url: str) -> dict:
    """Get a public GitHub repo's top-level folders and files, plus key files such as
    package.json, pyproject.toml, requirements.txt or Dockerfile."""
    return github.get_structure(github.parse_repo_url(url))


@mcp.prompt()
def summarize_repo(url: str) -> str:
    """Ask for a one-paragraph summary of a public GitHub repo."""
    return (
        f"Use the repo-summary tools to read {url} and write one short paragraph "
        "(under 80 words) explaining what the repo is about, its main technology, "
        "and who it is for. Do not invent details the tools did not return."
    )


def main() -> None:
    mcp.run()  # stdio transport, which is what Claude Desktop and most clients use


if __name__ == "__main__":
    main()
