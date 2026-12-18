"""The version gap the session-start hook reports (spec, R14 (version-gap))."""

from alpha.status import kit_gap


def test_R14_kit_gap_tells_behind_waiting_and_ahead():
    behind = kit_gap("2.8.0", "2.10.0", None)
    assert behind is not None and behind.state == "behind"
    for waiting in ("2.10.0", "2.9.0"):
        gap = kit_gap("2.8.0", "2.10.0", waiting)
        assert gap is not None
        assert (gap.state, gap.waiting) == ("waiting", waiting)
    for stale in ("2.8.0", "x"):
        gap = kit_gap("2.8.0", "2.10.0", stale)
        assert gap is not None and gap.state == "behind"
    ahead = kit_gap("2.11.0", "2.10.0", None)
    assert ahead is not None and ahead.state == "ahead"
    for project, kit, waiting in (
        ("2.10.0", "2.10.0", None),
        ("2.10.0", "2.10.0", "2.10.0"),
        (None, "2.10.0", None),
        ("2.10.0-rc1", "2.10.0", None),
        (7, "2.10.0", None),
        ("2.8.0", "2.10.0-rc1", None),
    ):
        assert kit_gap(project, kit, waiting) is None
