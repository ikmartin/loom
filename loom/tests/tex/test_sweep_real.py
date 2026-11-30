"""TeX tier: what the sweep keeps is everything the build as it stands was made from, so a build of every fragment from the swept cache alone, with no TeX, publishes the same site; and what the build no longer names is gone at the sweep after it.

The same but for blank space in a page: a text two fragments share is sent to TeX by each when the cache is cold, each publishes what its own run made, and the cache keeps the last; two runs can differ in the padding and line breaks TeX4ht writes, so the comparison reads a page with each run of blank space as one.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import pytest

from loom.lifetimes import SUPERSEDED, condemn, on_disk, sweep
from loom.paths import BUILD_INDEX, SITE
from loom.scan.quilt import load_quilt
from loom.scan.scan import scan
from tests.helpers import edit, run
from tests.unit._quilts import showcase


def _site(q: Path) -> dict[str, bytes]:
    out = {}
    for p in sorted((q / SITE).rglob("*")):
        if p.is_file():
            data = p.read_bytes()
            if p.name == "manifest.json":
                manifest = json.loads(data)
                manifest.pop("generated", None)
                data = json.dumps(manifest, sort_keys=True).encode()
            elif p.suffix == ".html":
                data = re.sub(rb"\s+", b" ", data)
            out[p.relative_to(q / SITE).as_posix()] = data
    return out


@pytest.mark.tex
def test_a_cache_swept_after_an_edit_still_makes_every_fragment_without_tex(tmp_path: Path) -> None:
    """Pages compiled, a node edited after its page was made (so its document's page is stale for it), built and swept by that build, then swept once the superseded publication's pictures' time is past: nothing is left to condemn of what a build makes, and every fragment is made again from the cache alone and comes out the same."""
    q = showcase(tmp_path)
    for doc in scan(load_quilt(q)).masters:
        run("compile", doc, "--html", cwd=q)
    run("build", cwd=q)
    edit(q / "drafting/nodes/sh-0006.tex", "\\label{sh-0006}\n", "\\label{sh-0006}\nMoreover $x^2 \\geq 0$ here. ")
    assert "swept .loom/: removed" in run("build", cwd=q).output
    later = time.time() + SUPERSEDED + 1
    swept = sweep(q, scan(load_quilt(q)), index=on_disk(q), now=later)
    assert not swept.failed
    left = condemn(q, scan(load_quilt(q)), index=on_disk(q), now=later).paths
    assert not [p for p, _home in left if "/blocks/" in p.as_posix() or "/site/svg/" in p.as_posix()]
    before = _site(q)
    (q / BUILD_INDEX).unlink()
    run("build", "--no-compile", cwd=q)
    assert _site(q) == before
