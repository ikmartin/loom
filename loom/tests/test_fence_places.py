"""What the fence hands its profile: never a folder that holds the person's files."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from loom import fence


def test_a_tinytex_in_library_hands_the_profile_its_trees_and_never_library(
    isolated_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A TinyTeX at its default `~/Library/TinyTeX` gives the profile its programs and trees, none of which holds `~/Library`, the home folder or loom's cache; a TeX whose tree did would make the fence count itself as leaking."""
    home = Path(os.path.realpath(isolated_home))
    tiny = home / "Library/TinyTeX"
    named = {
        "SELFAUTOLOC": tiny / "bin/universal-darwin",
        "SELFAUTOPARENT": tiny,
        "TEXMFDIST": tiny / "texmf-dist",
        "TEXMFLOCAL": tiny / "texmf-local",
        "TEXMFSYSVAR": tiny / "texmf-var",
        "TEXMFSYSCONFIG": tiny / "texmf-config",
        "TEXMFHOME": home / "Library/texmf",
    }

    def ask(argv: list[str], env: dict[str, str]) -> str:
        return "\n".join(str(named[name]) for _, name in fence._TREES) + "\n" if argv[0] == "kpsewhich" else ""

    monkeypatch.setattr(fence, "_ask", ask)
    fence._places.cache_clear()
    try:
        places = fence._machine(dict(os.environ))
    finally:
        fence._places.cache_clear()
    assert places["TEXBIN"] == str(tiny / "bin/universal-darwin") and places["TEXDIST"] == str(tiny / "texmf-dist")
    assert not fence._holds_the_person_s(places), places
    assert fence._holds_the_person_s({**places, "TEXDIST": str(home / "Library")})
    assert fence._holds_the_person_s({**places, "TEXLOCAL": str(home)})
    assert fence._holds_the_person_s({**places, "TEXLOCAL": str(fence.cache_dir().parent)})
