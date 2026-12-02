"""What the fence hands its profile, and what loom reads for TeX4ht outside the fence: never a folder that holds the person's files, and xr's external aux only from the quilt; and what a PDF compile is given of xr's external aux, copies from the quilt's compile folders alone, with each it could not open said and why."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from loom import fence
from loom.paths import document_build
from loom.tex.runner import EXTERNALS, stage_externals, unread_externals
from loom.tex.tex4ht import external_labels


def _layout(monkeypatch: pytest.MonkeyPatch, kpsewhich: dict[str, str]) -> dict[str, str]:
    """The profile's parameters for a TeX whose kpsewhich names `kpsewhich`."""
    from loom.fence import _TREES

    def ask(argv: list[str], env: dict[str, str]) -> str:
        if argv[0] == "kpsewhich":
            return "\n".join(kpsewhich.get(name, "") for _, name in _TREES) + "\n"
        return ""

    monkeypatch.setattr(fence, "_ask", ask)
    fence._places.cache_clear()
    try:
        return fence._machine()
    finally:
        fence._places.cache_clear()


def test_a_tinytex_in_library_hands_the_profile_its_trees_and_never_library(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A TinyTeX at its default `~/Library/TinyTeX` gives the profile its programs and trees, none of which holds `~/Library`, the home folder or loom's data, where the person's cookies and loom's write tokens are; a TeX whose tree did would make the fence count itself as leaking (R2-34)."""
    home = Path(os.path.realpath(isolated_env))
    tiny = home / "Library/TinyTeX"
    places = _layout(
        monkeypatch,
        {
            "SELFAUTOLOC": str(tiny / "bin/universal-darwin"),
            "SELFAUTOPARENT": str(tiny),
            "TEXMFDIST": str(tiny / "texmf-dist"),
            "TEXMFLOCAL": str(tiny / "texmf-local"),
            "TEXMFSYSVAR": str(tiny / "texmf-var"),
            "TEXMFSYSCONFIG": str(tiny / "texmf-config"),
            "TEXMFHOME": str(home / "Library/texmf"),
        },
    )
    assert places["TEXBIN"] == str(tiny / "bin/universal-darwin") and places["TEXDIST"] == str(tiny / "texmf-dist")
    assert not fence._holds_the_person_s(places), places
    assert fence._holds_the_person_s({**places, "TEXDIST": str(home / "Library")})
    assert fence._holds_the_person_s({**places, "TEXLOCAL": str(home)})


def test_xr_s_external_aux_is_read_only_from_the_quilt(tmp_path: Path) -> None:
    """Loom reads xr's external aux itself, outside the fence, so it reads one only where its real file lies in the quilt: an absolute path or a `../` out of the quilt gives no label (R2-32)."""
    q = tmp_path / "q"
    (q / "a").mkdir(parents=True)
    (q / "a/other.aux").write_text("\\newlabel{inside}{{1}{1}}\n", encoding="utf-8")
    out = tmp_path / "outside"
    out.mkdir()
    (out / "x.aux").write_text("\\newlabel{secret}{{SECRET}{1}}\n", encoding="utf-8")
    text = f"\\externaldocument{{other}}\\externaldocument{{{out}/x}}\\externaldocument{{../../outside/x}}"
    _, lines = external_labels(text, q / "a", q)
    assert any("{inside}" in line for line in lines) and not any("secret" in line for line in lines), lines


@pytest.mark.parametrize("clones", [True, False])
def test_a_run_s_tex_cache_is_its_own_copy_of_loom_s_seed_and_kept_across_its_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, clones: bool
) -> None:
    """A fenced run's `TEXMFVAR` is its own copy of loom's seed in its folder: a clone, or a plain copy where none can be made, as on another volume. What it writes there leaves the seed as it was, and a later pass in the same folder keeps the cache it began with."""
    from loom import fence

    seed = fence.texmf_var()
    (seed / "luatex-cache").mkdir(parents=True)
    (seed / "luatex-cache" / "kept.lua").write_text("seed\n", encoding="utf-8")
    if not clones:
        real = fence.subprocess.run

        def run(argv: list[str], *args: object, **kwargs: object) -> object:
            if argv[:2] == ["/bin/cp", "-c"]:
                return fence.subprocess.CompletedProcess(argv, 1, b"", b"cp: clonefile failed")
            return real(argv, *args, **kwargs)  # type: ignore[call-overload]

        monkeypatch.setattr(fence.subprocess, "run", run)
    var = fence.run_var(tmp_path / "run", lua=False)
    assert var == tmp_path / "run" / "texmf-var" and (var / "luatex-cache" / "kept.lua").read_text() == "seed\n"
    (var / "luatex-cache" / "planted.lua").write_text("run\n", encoding="utf-8")
    assert not (seed / "luatex-cache" / "planted.lua").exists()
    assert fence.run_var(tmp_path / "run", lua=False) == var and (var / "luatex-cache" / "planted.lua").is_file()


def _no_file(name: str) -> str:
    """xr's warning in a log for an external `.aux` it could not open."""
    return f"Package xr Warning: \nNo file {name}\nLABELS NOT IMPORTED.\n on input line 4.\n"


def test_a_compile_is_given_read_only_copies_of_the_external_aux_from_the_quilt_s_compile_folders_alone(
    tmp_path: Path,
) -> None:
    """relloc's examples: a file the document inputs names another document's `.aux` in its compile folder, by its full path or a relative one. The stage gets a read-only copy at a path relative to where TeX runs, the same on every run, with the parts' `.aux` it reads; only the staged file is pointed at it, every line where it was, and xr-hyper's link still names the PDF the person named. An `.aux` elsewhere, outside the quilt or reached by a link out of a compile folder, and a commented line, are left as written."""
    q = tmp_path / "q"
    first = q / document_build("a/first.tex")
    (first / "sections").mkdir(parents=True)
    (first / "first.aux").write_text(
        "\\relax\n\\newlabel{one}{{1}{1}}\n\\@input{sections/part.aux}\n", encoding="utf-8"
    )
    (first / "sections/part.aux").write_text("\\newlabel{two}{{2}{1}}\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.aux").write_text("\\newlabel{secret}{{SECRET}{1}}\n", encoding="utf-8")
    evil = q / document_build("a/evil.tex")
    evil.mkdir(parents=True)
    (evil / "evil.aux").symlink_to(outside / "x.aux")
    named = f"{first}/first"
    setup = (
        "\\usepackage{xr-hyper}\n"
        f"\\externaldocument[A-]{{{named}}}\n"
        f"% \\externaldocument{{{named}}}\n"
        f"\\externaldocument{{../{document_build('a/first.tex')}/first}}[https://example.org/first.pdf]\n"
        f"\\externaldocument{{{outside}/x}}\n"
        f"\\externaldocument{{{evil}/evil}}\n"
    )
    (q / "b").mkdir()
    (q / "b/setup.tex").write_text(setup, encoding="utf-8")
    stage = tmp_path / "stage"
    (stage / "b").mkdir(parents=True)
    (stage / "b/setup.tex").write_text(setup, encoding="utf-8")
    stage_externals(stage, "b", q)
    copy = f"{EXTERNALS}/{first.name}/first"
    assert (stage / "b/setup.tex").read_text(encoding="utf-8").splitlines() == [
        "\\usepackage{xr-hyper}",
        f"\\externaldocument[A-]{{{copy}}}[{named}.pdf]",
        f"% \\externaldocument{{{named}}}",
        f"\\externaldocument{{{copy}}}[https://example.org/first.pdf]",
        f"\\externaldocument{{{outside}/x}}",
        f"\\externaldocument{{{evil}/evil}}",
    ]
    staged = stage / "b" / EXTERNALS
    assert sorted(p.relative_to(staged).as_posix() for p in staged.rglob("*") if p.is_file()) == [
        f"{first.name}/first.aux",
        f"{first.name}/sections/part.aux",
    ]
    assert (staged / first.name / "first.aux").read_bytes() == (first / "first.aux").read_bytes()
    assert all(not os.access(p, os.W_OK) for p in staged.rglob("*.aux"))
    assert (q / "b/setup.tex").read_text(encoding="utf-8") == setup


def test_under_plain_xr_the_staged_name_gets_no_link(tmp_path: Path) -> None:
    """xr takes no link after the name, where a `[...]` would be set as text in the preamble, so under xr alone only the name is changed."""
    q = tmp_path / "q"
    first = q / document_build("first.tex")
    first.mkdir(parents=True)
    (first / "first.aux").write_text("\\relax\n", encoding="utf-8")
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / "main.tex").write_text(f"\\usepackage{{xr}}\n\\externaldocument{{{first}/first}}\n", encoding="utf-8")
    stage_externals(stage, "", q)
    assert (stage / "main.tex").read_text(encoding="utf-8").splitlines()[1] == (
        f"\\externaldocument{{{EXTERNALS}/{first.name}/first}}"
    )


def test_an_external_aux_a_compile_could_not_open_is_said_with_why_and_what_to_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each `.aux` xr could not open is said once: one that does not exist, with the document whose compile makes it; a staged copy's as the compile folder's file, made after the compile; one outside the compile folders by its full path as the fence keeping it out where the fence is up, and as made since where it is not; and a relative one as not given to a compile, with the compile folder to name instead. LaTeX's own "No file" for the document's aux is none of these."""
    q = tmp_path / "q"
    (q / "a").mkdir(parents=True)
    (q / "a/first.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    (q / "b").mkdir()
    (q / "b/draft.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    (q / "b/draft.aux").write_text("\\relax\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.aux").write_text("\\relax\n", encoding="utf-8")
    folder = document_build("a/first.tex")
    missing = f"{q}/{folder}/first"
    log = "No file second.aux.\n" + _no_file(f"{missing}.aux") + _no_file(f"{missing}.aux")
    assert unread_externals(log, q / "b", q) == [
        f"\\externaldocument names {folder}/first.aux, which does not exist, so the references into it print ??; compile a/first.tex first"
    ]
    (q / folder).mkdir(parents=True)
    (q / folder / "first.aux").write_text("\\relax\n", encoding="utf-8")
    made = f"\\externaldocument names {folder}/first.aux, which was not there when this document compiled, so the references into it print ??; compile it again"
    assert unread_externals(_no_file(f"{EXTERNALS}/{Path(folder).name}/first.aux"), q / "b", q) == [made]
    monkeypatch.setattr(fence, "state", lambda: None)
    assert unread_externals(_no_file(f"{outside}/x.aux"), q / "b", q) == [
        f"the fence kept TeX from reading {outside}/x.aux, which \\externaldocument names, so the references into it print ??; name the .aux in its document's compile folder, under .loom/cache/tex/"
    ]
    assert unread_externals(_no_file("draft.aux"), q / "b", q) == [
        f"\\externaldocument names b/draft.aux, which a compile is not given, so the references into it print ??: it reads another document's .aux only from that document's compile folder; name {document_build('b/draft.tex')}/draft instead"
    ]
    monkeypatch.setattr(fence, "state", lambda: "off")
    assert unread_externals(_no_file(f"{outside}/x.aux"), q / "b", q) == [
        f"\\externaldocument names {outside}/x.aux, which was not there when this document compiled, so the references into it print ??; compile it again"
    ]
