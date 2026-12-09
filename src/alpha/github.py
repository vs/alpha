"""The GitHub REST API calls the registry check makes: an action's releases and
the commit a tag points to."""

import http.client
import json
import os
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any, cast

from alpha.registry import Release

API = "https://api.github.com"
TIMEOUT = 30.0  # seconds: an API answer that takes longer is a network problem


class GitHubError(Exception):
    """The API couldn't be reached or answered something unexpected."""


def _get(path: str, accept: str) -> bytes:
    headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{API}{path}", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body: bytes = response.read()
            return body
    except urllib.error.HTTPError as e:
        if e.code in (403, 429) and not token:
            fix = "Set GITHUB_TOKEN to a token to lift the rate limit, then retry."
        elif e.code == 404:
            fix = "Check the repository and tag in registry/actions.toml."
        else:
            fix = "Retry later; GitHub's status page says whether it's down."
        raise GitHubError(f"GitHub answered {e.code} for {path}. {fix}") from e
    except (OSError, http.client.HTTPException) as e:
        raise GitHubError(
            f"Could not reach GitHub for {path} ({e}). Check the network, then retry."
        ) from e


def parse_releases(repo: str, payload: object) -> list[Release]:
    """The stable, published releases in an API answer for `repo`."""
    if not isinstance(payload, list):
        raise GitHubError(f"GitHub's release list for {repo} is not a list.")
    found: list[Release] = []
    for item in cast(list[Any], payload):
        try:
            entry = cast(dict[str, Any], item)
            if entry["draft"] or entry["prerelease"]:
                continue
            published = datetime.fromisoformat(entry["published_at"]).date()
            found.append(Release(str(entry["tag_name"]), published))
        except (TypeError, KeyError, ValueError) as e:
            raise GitHubError(
                f"GitHub's release list for {repo} has an entry alpha can't read "
                f"({e!r}). Retry; if it persists, the API changed."
            ) from e
    return found


def releases(repo: str) -> list[Release]:
    """`repo`'s latest stable releases, newest first."""
    body = _get(f"/repos/{repo}/releases?per_page=100", "application/vnd.github+json")
    try:
        payload = json.loads(body)
    except ValueError as e:
        raise GitHubError(f"GitHub's release list for {repo} isn't JSON.") from e
    return parse_releases(repo, payload)


def tag_commit(repo: str, tag: str) -> str:
    """The commit SHA `tag` points to, peeled when the tag is annotated."""
    return _get(f"/repos/{repo}/commits/{tag}", "application/vnd.github.sha").decode()
