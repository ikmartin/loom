"""A first open's early publication: the documents published once their blocks are made, marked `preparing`, before Review's previews; the whole publication after it is the one a build without it makes."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from loom.render.build import build
from loom.scan.quilt import load_quilt
from tests.unit._quilts import demo, opened

WHO = "Tester"
SITE = ".loom/cache/site"


@pytest.fixture
def q(tmp_path: Path) -> Path:
    """The demo, open to agents, with a look taken and its suggested edit left open: a change whose block is a preview."""
    from loom.looks import take
    from loom.scan.quilt import save_author

    save_author(WHO)
    root = opened(demo(tmp_path))
    take(load_quilt(root), WHO)
    return root


def _manifest(q: Path) -> dict[str, Any]:
    return json.loads((q / SITE / "manifest.json").read_text())  # type: ignore[no-any-return]


def test_a_cold_build_publishes_the_documents_marked_preparing_before_the_previews(q: Path) -> None:
    seen: list[dict[str, Any]] = []

    def early() -> None:
        m = _manifest(q)
        blocks = [c["block"]["fragment"] for c in m["changes"] if c.get("block")]
        seen.append({"m": m, "written": [(q / SITE / b).exists() for b in blocks]})

    build(load_quilt(q), early=early)
    (first,) = seen
    ahead, final = first["m"], _manifest(q)
    assert ahead["preparing"] is True and "preparing" not in final
    # the documents and the lists are whole; only the previews' files wait
    assert ahead["masters"] == final["masters"] and ahead["nodes"] == final["nodes"]
    assert [c["id"] for c in ahead["changes"]] == [c["id"] for c in final["changes"]] and ahead["changes"]
    assert ahead["unresolved"] == final["unresolved"]
    assert first["written"] and not any(first["written"])
    assert all((q / SITE / c["block"]["fragment"]).is_file() for c in final["changes"] if c.get("block"))


def test_the_whole_publication_is_the_one_a_build_without_it_makes(tmp_path: Path, q: Path) -> None:
    other = tmp_path / "other" / q.name
    shutil.copytree(q, other)
    called: list[bool] = []
    build(load_quilt(q), early=lambda: called.append(True))
    build(load_quilt(other))
    assert called
    one, two = _manifest(q), _manifest(other)
    for m in (one, two):
        m.pop("generated")
    assert json.dumps(one, sort_keys=True).replace(str(q), "") == json.dumps(two, sort_keys=True).replace(
        str(other), ""
    )
    files = sorted(p.relative_to(q / SITE).as_posix() for p in (q / SITE).rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(other / SITE).as_posix() for p in (other / SITE).rglob("*") if p.is_file())


def test_a_build_that_renders_nothing_publishes_once(q: Path) -> None:
    build(load_quilt(q))
    called: list[bool] = []
    build(load_quilt(q), early=lambda: called.append(True))
    assert not called and "preparing" not in _manifest(q)
