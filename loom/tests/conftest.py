"""Every test runs with HOME, the XDG folders and the TeX trees in its own temporary directory, so none reads or writes the person's own and no TeX compile passes because of a file elsewhere on the machine."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

#: For a test that runs latexmk: skipped where the machine has none, as on CI.
needs_tex = pytest.mark.skipif(shutil.which("latexmk") is None, reason="no latexmk on PATH")


@pytest.fixture(autouse=True)
def isolated_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty HOME, with XDG_CONFIG_HOME, XDG_DATA_HOME, XDG_STATE_HOME and XDG_CACHE_HOME inside it, empty TEXMFHOME, TEXMFLOCAL, TEXMFVAR and TEXMFCONFIG, and no TEXINPUTS or its kin."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    for name, sub in (("CONFIG", ".config"), ("DATA", ".local/share"), ("STATE", ".local/state"), ("CACHE", ".cache")):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(home / sub))
    trees = tmp_path_factory.mktemp("texmf")
    for name in ("TEXMFHOME", "TEXMFLOCAL", "TEXMFVAR", "TEXMFCONFIG"):
        (trees / name).mkdir()
        monkeypatch.setenv(name, str(trees / name))
    for name in os.environ:
        if name.endswith("INPUTS"):
            monkeypatch.delenv(name)
    return home
