r"""A document that prints another's numbers by `\externaldocument` (`xr`, `xr-hyper`) is given them from that document's last good compile, wherever the two stand in the quilt, and nothing from outside it; the server compiles it again when they change, and only then, and two documents that print each other's come to rest."""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from click.testing import CliRunner

from conftest import needs_tex
from loom import documents, fence, review, texreport
from loom.cli import main
from loom.serve import ROUNDS, Session
from loom.tex import NUMBERS, Build, Outcome

HEAD = "\\documentclass{article}\n\\usepackage{xr}\n\\newtheorem{lemma}{Lemma}\n"
#: A document whose lemma, labelled `one`, has `%s` before it.
ONE = HEAD + "\\begin{document}\n%s\n\\begin{lemma}\\label{one}\nOne.\n\\end{lemma}\n\\end{document}\n"
#: A document with `%s` in its preamble and in its body.
TWO = HEAD + "%s\n\\begin{document}\n%s\n\\end{document}\n"
LEMMA = "\\begin{lemma}Before.\\end{lemma}"


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        part = root / f"{rel}.part"
        part.write_text(text, encoding="utf-8")
        part.replace(root / rel)
    return root


def _prints(b: Build) -> str:
    """The words of a build's last good PDF, on one line."""
    doc = pdfium.PdfDocument(b.pdf.read_bytes())
    return " ".join(" ".join(p.get_textpage().get_text_range() for p in doc).split())


def _compile(quilt: Path, document: str) -> Build:
    b = Build(quilt, document)
    done = b.compile()
    assert done.ok, done.message
    return b


# ---------------------------------------------------------------- one compile


@needs_tex
@pytest.mark.parametrize(
    ("one", "two", "files", "preamble", "ref"),
    [
        ("drafts/one.tex", "notes/deep/two.tex", {}, "\\externaldocument{../../drafts/one}", "one"),
        ("notes/one.tex", "notes/two.tex", {}, "\\externaldocument[P-]{one} % \\externaldocument{none}", "P-one"),
        ("one.tex", "a/two.tex", {"a/set/up.tex": "\\externaldocument{../one}\n"}, "\\input{set/up}", "one"),
        ("sub/one.tex", "two.tex", {}, "\\usepackage{hyperref}\\externaldocument[P-][nocite]{sub/one}", "P-one"),
    ],
    ids=["another folder", "its own folder, with a prefix", "named in an input file", "a folder below, with hyperref"],
)
def test_a_document_prints_the_numbers_of_the_other_s_last_good_compile(
    tmp_path: Path, one: str, two: str, files: dict[str, str], preamble: str, ref: str
) -> None:
    """The path is read from the document's own folder, as LaTeX reads it; an `.aux` left beside the other's source is never what is read, and nothing is written in the quilt."""
    preamble = preamble.replace("\\usepackage{hyperref}", "\\usepackage{xr-hyper}\\usepackage{hyperref}")
    text = (TWO % (preamble, f"See \\ref{{{ref}}}.")).replace(
        "\\usepackage{xr}\n", "" if "hyper" in preamble else "\\usepackage{xr}\n"
    )
    q = _write(tmp_path / "q", {one: ONE % LEMMA, two: text, **files})
    _write(q, {one.replace(".tex", ".aux"): "\\relax\n\\newlabel{one}{{77}{1}}\n"})
    before = sorted(q.rglob("*"))
    b = _compile(q, two)
    assert "??" in _prints(b) and b.numbers() == {one: ""}
    _compile(q, one)
    assert not b.current() and _compile(q, two).current()
    assert "See 2." in _prints(b) and "??" not in _prints(b)
    assert b.inputs() == {two, *files} and sorted(q.rglob("*")) == before


@needs_tex
def test_a_change_of_the_other_s_numbers_outdates_a_document_and_any_other_change_does_not(tmp_path: Path) -> None:
    """Other words in the other document, and a label of it moved to the next page, leave a document as it is, unless its source prints a page's number; a number changed there outdates it."""
    q = _write(
        tmp_path / "q",
        {
            "one.tex": ONE % "Words.",
            "two.tex": TWO % ("\\externaldocument{one}", "See \\ref{one}."),
            "paged.tex": TWO % ("\\externaldocument{one}", "On \\pageref{one}."),
        },
    )
    _compile(q, "one.tex")
    two, paged = _compile(q, "two.tex"), _compile(q, "paged.tex")
    _write(q, {"one.tex": ONE % "Other words."})
    _compile(q, "one.tex")
    assert two.current() and paged.current()
    _write(q, {"one.tex": ONE % "Words.\\newpage"})
    _compile(q, "one.tex")
    assert two.current() and not paged.current()
    assert "On 2." in _prints(_compile(q, "paged.tex"))
    _write(q, {"one.tex": ONE % LEMMA})
    _compile(q, "one.tex")
    assert not two.current() and "See 2." in _prints(_compile(q, "two.tex"))


@needs_tex
def test_the_labels_of_the_files_the_other_includes_are_given_and_nothing_its_aux_names_elsewhere(
    tmp_path: Path,
) -> None:
    """An `\\include`d file writes an `.aux` of its own, which the other's names; one that names a file outside its folder, as a document could write by hand, is given nothing of it."""
    q = _write(
        tmp_path / "q",
        {
            "book/one.tex": HEAD + "\\begin{document}\n\\include{part}\n\\end{document}\n",
            "book/part.tex": f"{LEMMA}\\begin{{lemma}}\\label{{one}}One.\\end{{lemma}}\n",
            "two.tex": TWO % ("\\externaldocument{book/one}", "See \\ref{one}."),
        },
    )
    one = _compile(q, "book/one.tex")
    assert "See 2." in _prints(_compile(q, "two.tex"))
    secret = tmp_path / "secret.aux"
    secret.write_text("\\newlabel{secret}{{9}{9}}\n", encoding="utf-8")
    (one.out / "one.aux").write_text(f"\\@input{{{secret}}}\n\\@input{{{'../' * 24}{str(secret)[1:]}}}\n")
    assert "secret" not in one.aux()


@needs_tex
def test_one_whose_source_tex_reads_too_is_read_as_any_other_file(tmp_path: Path) -> None:
    """Where TeX reads the other document's source, as a part of a book reads its preamble, any save of it outdates the one that reads it, numbers or none."""
    guard = "\\ifdefined\\apart\\expandafter\\endinput\\fi\n"
    q = _write(tmp_path / "q", {"one.tex": guard + ONE % "x", "two.tex": TWO % ("\\externaldocument{one}", "See \\ref{one}.")})  # fmt: skip
    _compile(q, "one.tex")
    two = _compile(q, "two.tex")
    assert two.inputs() == {"two.tex"}
    _write(q, {"two.tex": TWO % ("\\externaldocument{one}\\def\\apart{}\\input{one}", "See \\ref{one}.")})
    _compile(q, "two.tex")
    assert two.inputs() == {"one.tex", "two.tex"}
    _write(q, {"one.tex": guard + ONE % "Other words."})
    assert not two.current()


def test_a_path_out_of_the_quilt_or_into_a_hidden_folder_names_no_document(tmp_path: Path) -> None:
    """By `..`, by an absolute path, even one into the quilt, by a link, to a file or a folder, or into `.loom`; a document itself is none of its others, and what a comment names is none."""
    q = _write(tmp_path / "q", {"a/one.tex": ONE % "x", ".loom/cache/one.tex": ONE % "x"})
    out = _write(tmp_path / "out", {"one.tex": ONE % "x", "one.aux": "\\newlabel{one}{{9}{9}}\n"})
    (q / "a/file.tex").symlink_to(out / "one.tex")
    (q / "a/folder").symlink_to(out)
    (q / "a/hidden.tex").symlink_to("../.loom/cache/one.tex")
    paths = ["../../out/one", str(out / "one"), str(q / "a/one"), "file", "folder/one", "hidden", "../.loom/cache/one", "two"]  # fmt: skip
    named = "\n".join(f"\\externaldocument{{{p}}}" for p in paths)
    _write(q, {"a/two.tex": TWO % (named + "\n% \\externaldocument{one}", "See \\ref{one}.")})
    b = Build(q, "a/two.tex")
    assert b.numbers() == {}
    b.sync()
    assert not list(b.root.rglob("*.aux"))
    _write(q, {"a/two.tex": TWO % (named + "\\externaldocument{one}\\externaldocument{none}", "x")})
    assert b.numbers() == {"a/none.tex": "", "a/one.tex": ""}


@needs_tex
@pytest.mark.skipif(sys.platform != "darwin" or fence.state() is not None, reason="the fence is not up here")
def test_the_fence_keeps_an_aux_outside_the_quilt_from_a_document(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Named beside a document of the quilt whose numbers it is given, and by a path TeX would open: fenced, its labels are undefined, and unfenced they print, so the fence is what held."""
    out = _write(tmp_path / "out", {"far.tex": ONE % "x", "far.aux": "\\relax\n\\newlabel{far}{{99}{1}}\n"})
    body = "Near \\ref{one}, far \\ref{far}."
    q = _write(
        tmp_path / "q",
        {"one.tex": ONE % "x", "two.tex": TWO % (f"\\externaldocument{{one}}\\externaldocument{{{out}/far}}", body)},
    )
    _compile(q, "one.tex")
    assert "Near 1, far ??." in _prints(_compile(q, "two.tex"))
    monkeypatch.setenv(fence.OFF, "off")
    _write(q, {"two.tex": (q / "two.tex").read_text() + "\n"})
    assert "Near 1, far 99." in _prints(_compile(q, "two.tex"))


@needs_tex
def test_a_label_of_another_document_is_never_one_of_this_one_s(tmp_path: Path) -> None:
    """TeX's report, the labels the viewer's links go by and `loom resolve` all give it to the document that holds it alone."""
    q = _write(
        tmp_path / "q",
        {
            "one.tex": ONE % LEMMA,
            "two.tex": TWO
            % ("\\externaldocument{one}", "\\begin{lemma}\\label{two}By \\ref{one} and \\ref{two}.\\end{lemma}"),
        },
    )
    _compile(q, "one.tex")
    two = _compile(q, "two.tex")
    report = texreport.read(two.report)
    assert set(report.labels) == {"two"} and [r.labels for r in report.results] == [["two"]]
    assert report.target("one") is None and report.stale == []
    assert documents.held(q, ["one.tex", "two.tex"]) == {"one": {"one.tex": "Lemma 2"}, "two": {"two.tex": "Lemma 1"}}
    said = CliRunner().invoke(main, ["resolve", "--quilt", str(q), "one"])
    assert said.exit_code == 0 and "one.tex" in said.output and "two.tex" not in said.output, said.output
    refused = CliRunner().invoke(main, ["resolve", "--quilt", str(q), "--document", "two.tex", "one"])
    assert refused.exit_code != 0, refused.output


@needs_tex
def test_a_review_copy_prints_the_other_s_numbers(tmp_path: Path) -> None:
    q = _write(tmp_path / "q", {"a/one.tex": ONE % LEMMA, "b/two.tex": TWO % ("\\externaldocument{../a/one}", "See \\ref{one}.")})  # fmt: skip
    _compile(q, "a/one.tex")
    made = review.build(_compile(q, "b/two.tex"))
    assert made.pdf is not None, made.failed
    assert "See 2." in pdfium.PdfDocument(made.pdf)[0].get_textpage().get_text_range()


@needs_tex
def test_a_document_that_names_no_other_compiles_in_its_stage_as_it_is(tmp_path: Path) -> None:
    """Nothing is kept of other documents, and the stage is the document's folder, wherever in the quilt it stands; once one is named and no longer, the stage is that again."""
    q = _write(tmp_path / "q", {"one.tex": ONE % "x", "a/two.tex": TWO % ("", "x")})
    b = _compile(q, "a/two.tex")
    assert b.stage == b.folder / "stage" and not (b.out / NUMBERS).exists()
    _write(q, {"a/two.tex": TWO % ("\\externaldocument{../one}", "x")})
    _compile(q, "a/two.tex")
    assert b.stage == b.folder / "stage/a" and (b.out / NUMBERS).is_file()
    _write(q, {"a/two.tex": TWO % ("", "x")})
    _compile(q, "a/two.tex")
    assert b.stage == b.folder / "stage" and not (b.out / NUMBERS).exists()
    assert [p.name for p in b.root.rglob("*") if p.is_file()] == ["two.tex"]


# ---------------------------------------------------------------- the server


class Counted(Build):
    """A build that says when it compiles, in `began`, shared by a session's."""

    began: list[str]

    def compile(self, **how: object) -> Outcome:
        self.began.append(self.document)
        return super().compile(**how)  # type: ignore[arg-type]


class Told(Counted):
    """One that runs no TeX: a compile writes a report and the `.aux` that `gives` says, from how many there have been."""

    gives: Callable[[str, int], str]

    def compile(self, **how: object) -> Outcome:
        self.began.append(self.document)
        aux = type(self).gives(self.document, self.began.count(self.document))
        if not aux:
            return Outcome(False, 0.0, "broken")
        self.given = self.numbers()
        self.out.mkdir(parents=True, exist_ok=True)
        for path, text in ((self.report, "loom|1\n"), (self.out / f"{self.pdf.stem}.aux", aux), (self.pdf, f"%PDF {aux}")):  # fmt: skip
            path.write_text(text, encoding="utf-8")
        return Outcome(True, 0.0, new_pdf=True)


@pytest.fixture
def serving(tmp_path: Path) -> Iterator[Callable[..., tuple[Session, list[str]]]]:
    sessions: list[Session] = []

    def start(quilt: Path, kind: type[Counted], *opened: str) -> tuple[Session, list[str]]:
        began: list[str] = []

        def make(document: str) -> Build:
            build = kind(quilt, document)
            build.began = began
            return build

        session = Session(quilt, make=make, poll=0.02, look=0.1)
        sessions.append(session)
        session.attend("v", opened, opened[:1], 1)
        session.start()
        return session, began

    yield start
    for s in sessions:
        s.stop()


def _rests(session: Session, began: list[str], after: int, timeout: float = 60) -> list[str]:
    """The compiles begun once more than `after` have been and none has run or waited for thirty looks."""
    end, still = time.monotonic() + timeout, 0
    while still < 30:
        assert time.monotonic() < end, began
        time.sleep(0.02)
        busy = any(d.compiling or d.wanted for d in list(session._docs.values()))
        still = 0 if busy or len(began) <= after else still + 1
    return list(began)


@needs_tex
def test_opening_a_document_alone_brings_in_the_numbers_of_one_never_compiled(tmp_path: Path, serving: Callable[..., tuple[Session, list[str]]]) -> None:  # fmt: skip
    """The other is compiled in turn though nobody has it open, then the one open again; after that nothing compiles, and a save of the other while it is closed compiles nothing."""
    q = _write(tmp_path / "q", {"a/one.tex": ONE % LEMMA, "b/two.tex": TWO % ("\\externaldocument{../a/one}", "See \\ref{one}.")})  # fmt: skip
    session, began = serving(q, Counted, "b/two.tex")
    assert _rests(session, began, 2) == ["b/two.tex", "a/one.tex", "b/two.tex"]
    assert "See 2." in _prints(Build(q, "b/two.tex"))
    _write(q, {"a/one.tex": ONE % "x"})
    assert _rests(session, began, 0) == ["b/two.tex", "a/one.tex", "b/two.tex"]


@needs_tex
def test_two_documents_that_print_each_other_s_numbers_settle_after_each_save(tmp_path: Path, serving: Callable[..., tuple[Session, list[str]]]) -> None:  # fmt: skip
    """A save that changes a number compiles the other once; one that changes words alone compiles only its own document."""
    other = "\\externaldocument{%s}"
    body = "%s\\begin{lemma}\\label{%s}By \\ref{%s}.\\end{lemma}"
    q = _write(
        tmp_path / "q",
        {
            "one.tex": TWO % (other % "two", body % ("", "one", "two")),
            "two.tex": TWO % (other % "one", body % (LEMMA, "two", "one")),
        },
    )
    session, began = serving(q, Counted, "one.tex", "two.tex")
    first = _rests(session, began, 2)
    assert len(first) <= 4 and "By 2." in _prints(Build(q, "one.tex")) and "By 1." in _prints(Build(q, "two.tex"))
    began.clear()
    _write(q, {"one.tex": TWO % (other % "two", body % (LEMMA + LEMMA, "one", "two"))})
    assert _rests(session, began, 1) == ["one.tex", "two.tex"] and "By 3." in _prints(Build(q, "two.tex"))
    began.clear()
    _write(q, {"one.tex": TWO % (other % "two", "Words." + body % (LEMMA + LEMMA, "one", "two"))})
    assert _rests(session, began, 0) == ["one.tex"]
    assert Build(q, "one.tex").current() and Build(q, "two.tex").current()


def _pair(tmp_path: Path) -> Path:
    return _write(tmp_path / "q", {"one.tex": TWO % ("\\externaldocument{two}", "x"), "two.tex": TWO % ("\\externaldocument{one}", "x")})  # fmt: skip


def test_two_documents_that_never_settle_stop_until_the_next_save(tmp_path: Path, serving: Callable[..., tuple[Session, list[str]]]) -> None:  # fmt: skip
    """Where each compile changes the document's numbers, so that each outdates the other for ever, a save sets off `ROUNDS` more compiles and no others."""

    class Restless(Told):
        gives = staticmethod(lambda document, n: f"\\newlabel{{{document}}}{{{{{n}}}{{1}}}}\n")

    q = _pair(tmp_path)
    session, began = serving(q, Restless, "one.tex", "two.tex")
    assert len(_rests(session, began, 2)) <= 2 * (ROUNDS + 1)
    began.clear()
    _write(q, {"one.tex": (q / "one.tex").read_text() + "\n"})
    assert _rests(session, began, 1) == ["one.tex", "two.tex", "one.tex", "two.tex"][: ROUNDS + 1]


def test_one_whose_compile_fails_is_tried_again_only_when_its_files_change(tmp_path: Path, serving: Callable[..., tuple[Session, list[str]]]) -> None:  # fmt: skip
    """Nobody has it open, so it is compiled only for its numbers: once for its files as they stand, and the document that prints them again once it has some."""
    mended = threading.Event()

    class Broken(Told):
        gives = staticmethod(lambda document, n: "\\newlabel{x}{{1}{1}}\n" if document == "two.tex" or mended.is_set() else "")  # fmt: skip

    q = _write(tmp_path / "q", {"one.tex": ONE % "x", "two.tex": TWO % ("\\externaldocument{one}", "x")})
    session, began = serving(q, Broken, "two.tex")
    assert _rests(session, began, 1) == ["two.tex", "one.tex"]
    mended.set()
    _write(q, {"one.tex": ONE % "mended"})
    assert _rests(session, began, 2) == ["two.tex", "one.tex", "one.tex", "two.tex"]


def test_a_command_s_compile_of_the_other_compiles_the_open_document_again(tmp_path: Path, serving: Callable[..., tuple[Session, list[str]]]) -> None:  # fmt: skip
    """Another process of loom compiled the one nobody has open: where its numbers changed, the open one is compiled."""

    class Once(Told):
        gives = staticmethod(lambda document, n: "\\newlabel{x}{{1}{1}}\n")

    q = _write(tmp_path / "q", {"one.tex": ONE % "x", "two.tex": TWO % ("\\externaldocument{one}", "x")})
    session, began = serving(q, Once, "two.tex")
    assert _rests(session, began, 2) == ["two.tex", "one.tex", "two.tex"]
    out = Build(q, "one.tex").out
    (out / "one.aux").write_text("\\newlabel{x}{{2}{1}}\n", encoding="utf-8")
    assert _rests(session, began, 3) == ["two.tex", "one.tex", "two.tex", "two.tex"]
