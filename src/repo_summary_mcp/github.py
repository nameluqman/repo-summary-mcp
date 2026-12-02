"""Small, dependency-light client for the parts of the GitHub REST API we need."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

import httpx

API = "https://api.github.com"
MAX_README_CHARS = 6000
MAX_TREE_ENTRIES = 60
TIMEOUT = 15.0

# Folders that add noise but no meaning to a summary.
SKIP_DIRS = {
    "node_modules", ".git", ".github", "dist", "build", "__pycache__", ".venv",
    "venv", "vendor", ".idea", ".vscode", "target", "coverage", ".next",
}
# Files that quickly tell you what a project is and how it runs.
KEY_FILES = {
    "package.json", "pyproject.toml", "requirements.txt", "setup.py", "Cargo.toml",
    "go.mod", "pom.xml", "build.gradle", "Gemfile", "composer.json", "Dockerfile",
    "docker-compose.yml", "Makefile", "pubspec.yaml", "CMakeLists.txt", "LICENSE",
}

_NAME = r"[A-Za-z0-9_.-]+"
_URL_RE = re.compile(
    rf"^(?:https?://)?(?:www\.)?(?:github\.com/)?(?P<owner>{_NAME})/(?P<repo>{_NAME})"
    rf"(?:/(?:tree|blob)/(?P<ref>[^/?#]+))?(?:[/?#].*)?$"
)


class RepoError(Exception):
    """A problem the user (or the AI) can understand and act on."""


@dataclass(frozen=True)
class RepoRef:
    owner: str
    repo: str
    ref: str | None = None

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"


def parse_repo_url(url: str) -> RepoRef:
    """Accept 'https://github.com/o/r', 'github.com/o/r.git', 'o/r', '/tree/branch' links, etc."""
    match = _URL_RE.match(url.strip())
    if not match:
        raise RepoError(
            f"Could not read a GitHub repo from {url!r}. "
            "Use a link like https://github.com/owner/repo."
        )
    repo = match["repo"]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not repo or match["owner"].lower() in {"github.com", "orgs", "settings", "topics", "marketplace"}:
        raise RepoError(f"{url!r} does not look like a repository link.")
    return RepoRef(match["owner"], repo, match["ref"])


def _headers(accept: str = "application/vnd.github+json") -> dict[str, str]:
    headers = {
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "repo-summary-mcp",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _get(path: str, *, accept: str = "application/vnd.github+json", params: dict | None = None) -> httpx.Response:
    try:
        resp = httpx.get(f"{API}{path}", headers=_headers(accept), params=params, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise RepoError(f"Could not reach GitHub: {exc}") from exc

    if resp.status_code == 404:
        raise RepoError(
            "Not found. The repo may not exist, may be private, or the link may be wrong. "
            "This tool only reads public repos."
        )
    if resp.status_code in (403, 429) and resp.headers.get("x-ratelimit-remaining") == "0":
        raise RepoError(
            "GitHub's rate limit was reached. Wait a while, or set a GITHUB_TOKEN "
            "environment variable to raise the limit."
        )
    if resp.status_code >= 400:
        raise RepoError(f"GitHub returned an error ({resp.status_code}).")
    return resp


def get_overview(ref: RepoRef) -> dict:
    data = _get(f"/repos/{ref.owner}/{ref.repo}").json()
    langs = _get(f"/repos/{ref.owner}/{ref.repo}/languages").json()
    total = sum(langs.values()) or 1
    languages = {name: f"{round(100 * size / total)}%" for name, size in langs.items()}
    return {
        "name": data["full_name"],
        "description": data.get("description"),
        "homepage": data.get("homepage") or None,
        "topics": data.get("topics", []),
        "languages": languages,
        "stars": data["stargazers_count"],
        "forks": data["forks_count"],
        "license": (data.get("license") or {}).get("spdx_id"),
        "default_branch": data["default_branch"],
        "last_push": data.get("pushed_at"),
        "is_fork": data["fork"],
        "is_archived": data["archived"],
    }


def get_readme(ref: RepoRef) -> dict:
    params = {"ref": ref.ref} if ref.ref else None
    try:
        resp = _get(
            f"/repos/{ref.owner}/{ref.repo}/readme",
            accept="application/vnd.github.raw+json",
            params=params,
        )
    except RepoError as exc:
        if str(exc).startswith("Not found"):
            return {"readme": None, "note": "This repo has no README."}
        raise
    text = resp.text
    truncated = len(text) > MAX_README_CHARS
    return {
        "readme": text[:MAX_README_CHARS],
        "truncated": truncated,
        "note": f"README cut to the first {MAX_README_CHARS} characters." if truncated else None,
    }


def get_structure(ref: RepoRef) -> dict:
    branch = ref.ref or _get(f"/repos/{ref.owner}/{ref.repo}").json()["default_branch"]
    data = _get(
        f"/repos/{ref.owner}/{ref.repo}/git/trees/{branch}", params={"recursive": "1"}
    ).json()

    top_dirs: dict[str, int] = {}
    top_files: list[str] = []
    key_files: list[str] = []
    for item in data.get("tree", []):
        parts = item["path"].split("/")
        if any(part in SKIP_DIRS for part in parts[:-1]) or (item["type"] == "tree" and parts[-1] in SKIP_DIRS):
            continue
        if item["type"] == "blob":
            if len(parts) == 1:
                top_files.append(parts[0])
            if parts[-1] in KEY_FILES and len(parts) <= 3:
                key_files.append(item["path"])
        if len(parts) > 1 and item["type"] == "blob":
            top_dirs[parts[0]] = top_dirs.get(parts[0], 0) + 1

    return {
        "branch": branch,
        "top_level_folders": [f"{name}/ ({count} files)" for name, count in sorted(top_dirs.items())[:MAX_TREE_ENTRIES]],
        "top_level_files": sorted(top_files)[:MAX_TREE_ENTRIES],
        "key_files": sorted(key_files)[:MAX_TREE_ENTRIES],
        "listing_truncated": bool(data.get("truncated")),
    }
