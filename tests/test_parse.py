import pytest

from repo_summary_mcp.github import RepoError, parse_repo_url


@pytest.mark.parametrize(
    "url, owner, repo, ref",
    [
        ("https://github.com/psf/requests", "psf", "requests", None),
        ("https://github.com/psf/requests/", "psf", "requests", None),
        ("http://www.github.com/psf/requests.git", "psf", "requests", None),
        ("github.com/psf/requests", "psf", "requests", None),
        ("psf/requests", "psf", "requests", None),
        ("https://github.com/psf/requests/tree/main/src", "psf", "requests", "main"),
        ("https://github.com/psf/requests/blob/v2/README.md", "psf", "requests", "v2"),
        ("https://github.com/psf/requests?tab=readme", "psf", "requests", None),
    ],
)
def test_valid_urls(url, owner, repo, ref):
    parsed = parse_repo_url(url)
    assert (parsed.owner, parsed.repo, parsed.ref) == (owner, repo, ref)


@pytest.mark.parametrize("url", ["", "not a url", "https://github.com/psf", "https://github.com/orgs/foo"])
def test_invalid_urls(url):
    with pytest.raises(RepoError):
        parse_repo_url(url)
