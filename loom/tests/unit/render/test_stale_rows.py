"""What a Review row answers at once: a keep or a discard of a change that waits no more, refused before any scan, and a reply, whose answer carries the reply as the manifest will draw it."""

from __future__ import annotations

from pathlib import Path

import pytest

from loom.render.endpoints.base import ApiError
from tests.unit._quilts import demo, opened
from tests.unit.render.write_api._cases import WHO, filed


def _no_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any fresh scan, which is what a stale row waited on for half a minute on a long paper."""

    def refused(*_: object, **__: object) -> None:
        raise AssertionError("a gone change is refused before the quilt is scanned")

    monkeypatch.setattr("loom.cli._quilt.open_scan", refused)


@pytest.mark.parametrize("endpoint", ["change-keep", "change-discard"])
def test_a_suggested_edit_gone_is_refused_before_any_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, endpoint: str
) -> None:
    """A row still drawn after its suggestion was discarded is answered 404 `no-such-change` from the edit log alone."""
    from loom.render.api import handle
    from loom.scan.quilt import save_author

    q = demo(tmp_path)
    save_author(WHO)
    edit = filed(q, "--quote", "one or two points", "--with", "at most two points")
    assert handle(q, "change-discard", {"changes": [edit]})["done"] == [edit]
    _no_scan(monkeypatch)
    for ids in ([edit], ["e-2000-01-01-nowhere"]):
        with pytest.raises(ApiError) as said:
            handle(q, endpoint, {"changes": ids})
        assert (said.value.code, said.value.status) == ("no-such-change", 404)


def test_an_in_place_change_gone_is_refused_from_the_publishers_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An in-place id the publisher's current scan no longer lists is refused from that scan, with no fresh one."""
    from loom.cli._quilt import open_scan
    from loom.render.api import handle, offer_scan
    from loom.scan.quilt import save_author

    q = demo(tmp_path)
    save_author(WHO)
    opened(q)
    handle(q, "change-keep", {"all": True})
    scanned = open_scan(str(q))
    offer_scan(q, lambda: scanned)
    try:
        _no_scan(monkeypatch)
        with pytest.raises(ApiError) as said:
            handle(q, "change-keep", {"changes": ["c-00000000"]})
        assert (said.value.code, said.value.status) == ("no-such-change", 404)
    finally:
        offer_scan(q, lambda: None)


def test_a_reply_is_answered_as_the_manifest_will_draw_it(tmp_path: Path) -> None:
    """The reply's answer carries it whole, its words rendered as a publication renders them, so the popup shows it before that publication."""
    from loom.records.store import render_markdown
    from loom.render.api import handle
    from loom.scan.quilt import save_author

    q = demo(tmp_path)
    save_author(WHO)
    note = handle(q, "annotate", {"target": "dm-0003", "message": "Is this sharp?"})["result"].split()[0]
    said = handle(q, "reply", {"annotation": note, "message": "Yes, by *the* example."})
    reply = said["annotation"]
    assert reply["id"] == said["result"].split()[0] and reply["in_reply_to"] == note
    assert reply["author"]["id"] == WHO and reply["status"] == "open" and reply["created"]
    assert reply["body"] == "Yes, by *the* example."
    assert reply["body_html"] == render_markdown("Yes, by *the* example.") and "<em>the</em>" in reply["body_html"]
