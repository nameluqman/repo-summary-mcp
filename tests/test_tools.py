"""Tests with fake GitHub responses, so they run offline and never hit rate limits."""

import asyncio

import httpx
import pytest

from repo_summary_mcp import github
from repo_summary_mcp.server import mcp

REPO = {
    "full_name": "acme/widget", "description": "A tiny widget library", "homepage": "",
    "topics": ["widgets", "python"], "stargazers_count": 42, "forks_count": 3,
    "license": {"spdx_id": "MIT"}, "default_branch": "main",
    "pushed_at": "2026-11-01T00:00:00Z", "fork": False, "archived": False,
}
TREE = {"truncated": False, "tree": [
    {"path": "README.md", "type": "blob"},
    {"path": "pyproject.toml", "type": "blob"},
    {"path": "src", "type": "tree"},
    {"path": "src/widget/core.py", "type": "blob"},
    {"path": "src/widget/util.py", "type": "blob"},
    {"path": "node_modules/junk/index.js", "type": "blob"},
    {"path": "docs/guide.md", "type": "blob"},
]}


def fake_get(url, headers=None, params=None, timeout=None):
    path = url.replace(github.API, "")
    req = httpx.Request("GET", url)
    if path == "/repos/acme/widget":
        return httpx.Response(200, json=REPO, request=req)
    if path == "/repos/acme/widget/languages":
        return httpx.Response(200, json={"Python": 900, "Shell": 100}, request=req)
    if path == "/repos/acme/widget/readme":
        return httpx.Response(200, text="# Widget\n" + "x" * 7000, request=req)
    if path == "/repos/acme/widget/git/trees/main":
        return httpx.Response(200, json=TREE, request=req)
    return httpx.Response(404, json={}, request=req)


@pytest.fixture(autouse=True)
def _mock(monkeypatch):
    monkeypatch.setattr(httpx, "get", fake_get)


def test_overview():
    o = github.get_overview(github.parse_repo_url("acme/widget"))
    assert o["name"] == "acme/widget" and o["license"] == "MIT"
    assert o["languages"] == {"Python": "90%", "Shell": "10%"}


def test_readme_is_trimmed():
    r = github.get_readme(github.parse_repo_url("acme/widget"))
    assert r["truncated"] and len(r["readme"]) == github.MAX_README_CHARS


def test_structure_skips_noise_and_finds_key_files():
    s = github.get_structure(github.parse_repo_url("acme/widget"))
    assert "pyproject.toml" in s["key_files"]
    assert not any("node_modules" in x for x in s["top_level_folders"])
    assert "src/ (2 files)" in s["top_level_folders"]


def test_missing_repo_gives_friendly_error():
    with pytest.raises(github.RepoError, match="private"):
        github.get_overview(github.parse_repo_url("acme/nope"))


def test_server_lists_expected_tools():
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert {"get_repo_context", "get_repo_overview", "get_repo_readme", "get_repo_structure"} <= names
