from datetime import date

import pytest

from alpha.github import GitHubError, parse_releases
from alpha.registry import Action, Release, newer_release

PINNED = Action("demo/action", "v5.2.7", "b" * 40)
TODAY = date(2026, 12, 9)


def test_R12_1_an_action_release_past_the_cooldown_is_newer():
    releases = [
        Release("v5.6.0", date(2026, 12, 7)),
        Release("v5.4.0", date(2026, 11, 28)),
        Release("v5.3.0", date(2026, 11, 21)),
        Release("v5.2.7", date(2026, 11, 1)),
    ]
    assert newer_release(PINNED, releases, TODAY, 7) == releases[1]
    assert newer_release(PINNED, releases, TODAY, 0) == releases[0]


def test_a_release_exactly_cooldown_days_old_counts():
    release = Release("v5.3.0", date(2026, 12, 2))
    assert newer_release(PINNED, [release], TODAY, 7) == release
    assert newer_release(PINNED, [release], TODAY, 8) is None


def test_versions_compare_as_numbers_and_odd_tags_are_ignored():
    releases = [
        Release("v5.10.0", date(2026, 11, 1)),
        Release("v5.9.0", date(2026, 11, 1)),
        Release("v6", date(2026, 11, 1)),
        Release("v6.0.0-rc.1", date(2026, 11, 1)),
        Release("nightly", date(2026, 11, 1)),
    ]
    assert newer_release(PINNED, releases, TODAY, 7) == releases[0]


def test_nothing_newer_than_the_pin():
    releases = [
        Release("v5.2.7", date(2026, 11, 1)),
        Release("v4.9.9", date(2026, 1, 1)),
    ]
    assert newer_release(PINNED, releases, TODAY, 7) is None


def test_parse_releases_drops_drafts_and_prereleases():
    payload = [
        {
            "tag_name": "v2.0.0",
            "published_at": "2026-12-01T10:00:00Z",
            "draft": False,
            "prerelease": True,
        },
        {
            "tag_name": "v1.9.0",
            "published_at": None,
            "draft": True,
            "prerelease": False,
        },
        {
            "tag_name": "v1.8.0",
            "published_at": "2026-11-20T14:06:19Z",
            "draft": False,
            "prerelease": False,
        },
    ]
    assert parse_releases("demo/action", payload) == [
        Release("v1.8.0", date(2026, 11, 20))
    ]


def test_parse_releases_names_the_repo_on_an_unexpected_answer():
    with pytest.raises(GitHubError, match="demo/action"):
        parse_releases("demo/action", {"message": "Not Found"})
    with pytest.raises(GitHubError, match="demo/action"):
        parse_releases("demo/action", [{"tag_name": "v1.0.0"}])
