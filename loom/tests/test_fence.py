"""The fence around a TeX compile on macOS (`loom.fence`): a document loom compiles reads nothing outside its own folder however it asks, writes nothing outside its run even with TeX's own limit opened, the fence's state is found by trying, and an honest document compiles to the same output fenced and unfenced. Each read and write is tried unfenced too, so a test that holds is one the fence made hold. Skipped off macOS, the one system with the fence, and where the fence is not up or no latexmk is."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import needs_tex
from loom import fence, tex
from loom.tex import Build

pytestmark = [
    pytest.mark.skipif(sys.platform != "darwin", reason="the fence is Apple's sandbox-exec, which only macOS has"),
    needs_tex,
    pytest.mark.skipif(fence.state() is not None, reason="the fence is not up here"),
]

SECRET = "FENCESECRET7f3a9c"
#: Enough `../` to climb from any staged folder to the root, after which more stay there.
UP = "../" * 24


def _outside(tmp_path: Path) -> Path:
    """A folder outside every quilt and run, holding the secret as a TeX file that prints it and as plain text."""
    out = tmp_path / "outside"
    out.mkdir(exist_ok=True)
    (out / "secret.tex").write_text(f"\\typeout{{{SECRET}}}\n", encoding="utf-8")
    (out / "secret.txt").write_text(f"{SECRET}\n", encoding="utf-8")
    return out


def _compile(q: Path, body: str) -> str:
    """Compile a document in the folder `q` whose body is `body`, as loom compiles a quilt's; its log, from the run that made the PDF or the one that failed, and what latexmk said."""
    q.mkdir(parents=True, exist_ok=True)
    (q / "main.tex").write_text(
        f"\\documentclass{{article}}\\begin{{document}}x{body}\\end{{document}}\n", encoding="utf-8"
    )
    b = Build(q, "main.tex")
    said = b.compile()
    log = next((p for p in (b.folder / "run/main.log", b.folder / "out/main.log") if p.is_file()), None)
    return (log.read_text(encoding="utf-8", errors="replace") if log else "") + said.message


def _reads(outside: Path) -> dict[str, str]:
    """Each way a document asks for a file outside its folder, as its body."""
    return {
        "openin and read": f"\\newread\\r\\openin\\r={outside}/secret.txt \\ifeof\\r\\else\\read\\r to\\x\\typeout{{GOT[\\x]}}\\closein\\r\\fi",
        "input of an absolute path": f"\\input{{{outside}/secret.tex}}",
        "input of ../": f"\\input{{{UP}{str(outside / 'secret.tex').lstrip('/')}}}",
    }


@pytest.mark.parametrize("which", ["openin and read", "input of an absolute path", "input of ../"])
def test_a_document_gets_nothing_of_a_file_outside_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    """A document that reads a file outside its folder, by `\\openin` and `\\read` or by `\\input` of an absolute path or of `../`, gets nothing of it fenced; unfenced the same document reads it, so the fence is what held."""
    body = _reads(_outside(tmp_path))[which]
    assert SECRET not in _compile(tmp_path / "q", body)
    monkeypatch.setenv(fence.OFF, "off")
    assert SECRET in _compile(tmp_path / "q2", body), (
        "unfenced, the document reads the file, or the test proves nothing"
    )


def test_a_write_outside_the_run_fails_with_tex_s_own_limit_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With kpathsea's `openout_any` opened, a document's `\\openout` to a path outside its run writes nothing fenced, and writes unfenced: the fence holds where TeX's own limit does not."""
    outside = _outside(tmp_path)
    monkeypatch.setattr(tex, "LIMITS", {"openout_any": "a", "shell_escape": "p"})
    body = f"\\newwrite\\w\\immediate\\openout\\w={outside}/written.txt\\immediate\\write\\w{{{SECRET}}}\\immediate\\closeout\\w"
    _compile(tmp_path / "q", body)
    assert not (outside / "written.txt").exists()
    monkeypatch.setenv(fence.OFF, "off")
    _compile(tmp_path / "q2", body)
    assert (outside / "written.txt").exists(), "unfenced and opened, TeX writes it, or the test proves nothing"


def test_the_fence_s_state_is_found_by_trying(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`state` is None here; `off` when the person sets `LOOM_FENCE=off`; `absent` with no `sandbox-exec`; `leaks` when the profile lets the canary read outside; and `nested` inside another sandbox, which holds no second."""
    assert fence.state() is None
    monkeypatch.setenv(fence.OFF, "off")
    assert fence.state() == "off"
    monkeypatch.delenv(fence.OFF)
    try:
        monkeypatch.setattr(fence, "SANDBOX", str(tmp_path / "no-sandbox-exec"))
        fence._tried.cache_clear()
        assert fence.state() == "absent"
        monkeypatch.setattr(fence, "SANDBOX", "/usr/bin/sandbox-exec")
        wide = tmp_path / "wide.sb"
        wide.write_text("(version 1)\n(allow default)\n", encoding="utf-8")
        monkeypatch.setattr(fence, "PROFILE", wide)
        fence._tried.cache_clear()
        assert fence.state() == "leaks"
    finally:
        monkeypatch.undo()
        fence._tried.cache_clear()
    outer = '(version 1)(allow default)(deny file-write* (literal "/var/empty/loom-fence-outer"))'
    inside = subprocess.run(
        [fence.SANDBOX, "-p", outer, sys.executable, "-c", "from loom import fence; print(fence.state())"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert inside.stdout.strip() == "nested", inside.stdout + inside.stderr


def test_a_folder_whose_path_holds_a_space_a_quote_and_a_parenthesis_compiles_fenced(tmp_path: Path) -> None:
    """A folder whose path holds a space, a quote and a parenthesis is given to the profile as a parameter, never as its text: an honest document compiles, and a read outside it still gets nothing."""
    q = tmp_path / "a b'c(d)"
    _compile(q, "")
    assert Build(q, "main.tex").pdf.is_file()
    assert SECRET not in _compile(q, _reads(_outside(tmp_path))["input of an absolute path"])


def test_a_fenced_compile_that_fails_is_not_run_again_unfenced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A fenced compile that fails is run once, inside the fence, and never again without it, since a document could fail on purpose to get the unfenced run."""
    seen: list[list[str]] = []
    real = subprocess.Popen

    def popen(cmd: list[str], *args: object, **kwargs: object) -> subprocess.Popen[str]:
        seen.append(list(cmd))
        return real(cmd, *args, **kwargs)  # type: ignore[call-overload,no-any-return]

    monkeypatch.setattr(tex.subprocess, "Popen", popen)
    _compile(tmp_path / "q", "\\undefinedcommand")
    latexmk = [cmd for cmd in seen if any(Path(part).name == "latexmk" for part in cmd)]
    assert [cmd[0] for cmd in latexmk] == [fence.SANDBOX], seen


@pytest.fixture(scope="session")
def shared_cache(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One cache for the session's biblatex compiles, so biber unpacks itself once, about 200 MB, and not in every test."""
    return tmp_path_factory.mktemp("cache")


def test_a_biblatex_document_compiles_to_the_same_output_fenced_and_unfenced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, shared_cache: Path
) -> None:
    """A document that cites with biblatex runs biber, which reads the folder it unpacked itself into and may not write it: the same aux and bbl come out fenced and unfenced."""
    monkeypatch.setattr(fence, "cache_dir", lambda: shared_cache)
    bib = "@book{knuth84, author={Donald Knuth}, title={The TeXbook}, year={1984}}\n"
    main = "\\documentclass{article}\\usepackage[backend=biber]{biblatex}\\addbibresource{refs.bib}\\begin{document}See \\cite{knuth84}.\\printbibliography\\end{document}\n"

    def kept(q: Path) -> dict[str, bytes]:
        q.mkdir()
        (q / "refs.bib").write_text(bib, encoding="utf-8")
        (q / "main.tex").write_text(main, encoding="utf-8")
        b = Build(q, "main.tex")
        assert b.compile().ok
        return {p.name: p.read_bytes() for p in sorted(b.out.iterdir()) if p.suffix in (".aux", ".bbl")}

    fenced = kept(tmp_path / "fenced")
    assert b"knuth84" in fenced["main.bbl"]
    monkeypatch.setenv(fence.OFF, "off")
    assert kept(tmp_path / "unfenced") == fenced


@pytest.mark.parametrize("engine", ["xelatex", "lualatex"])
def test_xelatex_and_lualatex_compile_fenced_with_a_font_of_the_person_s_own_and_report_positions(
    tmp_path: Path, isolated_home: Path, engine: str
) -> None:
    """A document `quilt.toml` sets to XeLaTeX or LuaLaTeX compiles fenced with fontspec, reading a font from the person's own `~/Library/Fonts` by its path, and TeX's report places its theorem on the page; a read outside the run still gets nothing. A second LuaLaTeX document starts from the machine's list of fonts rather than listing them again."""
    font = subprocess.run(["kpsewhich", "texgyrepagella-regular.otf"], capture_output=True, text=True).stdout.strip()
    if not font:
        pytest.skip("TeX Gyre Pagella is not installed")
    mine = fence.fonts()
    mine.mkdir(parents=True)
    (mine / "MyFace-Regular.otf").write_bytes(Path(font).read_bytes())
    q = tmp_path / "q"
    q.mkdir()
    (q / "quilt.toml").write_text(f'[tex]\nengine = "{engine}"\n', encoding="utf-8")
    pre = f"\\usepackage{{fontspec}}\\setmainfont{{MyFace-Regular.otf}}[Path={mine}/]\\newtheorem{{theorem}}{{Theorem}}"
    (q / "main.tex").write_text(
        f"\\documentclass{{article}}{pre}\\begin{{document}}\\begin{{theorem}}Héllo.\\end{{theorem}}\\end{{document}}\n",
        encoding="utf-8",
    )
    b = Build(q, "main.tex")
    done = b.compile()
    assert done.ok, done.message
    assert (b.out / tex.ENGINE).read_text(encoding="utf-8") == engine
    assert "MyFace" in (b.out / "main.log").read_text(encoding="utf-8", errors="replace")
    report = (b.out / "main.loom").read_text(encoding="utf-8")
    assert "begin|1|0|main.tex|1|theorem" in report and report.count("pos|") == 2, report
    if engine == "lualatex":
        assert (b.var / tex.FONT_NAMES).is_dir()
        again = Build(q, "main.tex", folder=tmp_path / "second")
        assert again.compile().ok
        assert "Font names database not found" not in (again.out / "main.log").read_text(encoding="utf-8")
    assert SECRET not in _compile(q, _reads(_outside(tmp_path))["input of an absolute path"])
