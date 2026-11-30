"""A block's render key: what its fragment says, never where it stands. A save renders the blocks it changed and those whose numbers, references, macros or citations moved; every other block keeps its HTML with its offsets moved, and the site is what a forced build makes."""

from __future__ import annotations

import os
import re
from pathlib import Path

from loom.paths import SITE, document_build
from loom.render.build import BuildReport, build
from loom.scan.quilt import load_quilt
from tests.helpers import edit, ok

MAIN = "drafting/main.tex"
NODES = {"dm-0001", "dm-0002", "dm-0003", "dm-0004", "dm-0005", "dm-0006", "dm-0007"}


def demo(tmp_path: Path) -> Path:
    ok("init", str(tmp_path / "demo"), "--demo", cwd=tmp_path)
    return tmp_path / "demo"


def compiled(d: Path, numbers: dict[str, str], cites: dict[str, str] | None = None) -> None:
    """Stand in for a compile of the demo's document: an aux giving `numbers` by label and `cites` by citation key."""
    lines = [f"\\newlabel{{{label}}}{{{{{n}}}{{1}}}}" for label, n in numbers.items()]
    lines += [f"\\bibcite{{{key}}}{{{label}}}" for key, label in (cites or {}).items()]
    aux = d / document_build(MAIN) / "main.aux"
    aux.parent.mkdir(parents=True, exist_ok=True)
    aux.write_text("\\relax\n" + "\n".join(lines) + "\n", encoding="utf-8")
    st = aux.stat()
    os.utime(aux, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))


NUMBERS = {"dm-0001": "1.1", "dm-0002": "1.2", "lem:orbits": "1.2", "eq:fix": "1", "dm-0003": "2.1", "dm-0004": "2.2"}
CITES = {"Calloway14": "Cal14"}


def built(d: Path) -> BuildReport:
    return build(load_quilt(d), tex=False)


def rendered(report: BuildReport) -> set[str]:
    return {k for k in report.rendered if k in NODES}


SVG = re.compile(r"svg/[0-9a-f]+\.svg")


def site(d: Path) -> dict[str, str]:
    """Every fragment of the site, by its path."""
    root = d / SITE / "fragments"
    return {p.relative_to(root).as_posix(): SVG.sub("svg/X", p.read_text()) for p in sorted(root.rglob("*.html"))}


def same_as_forced(d: Path) -> None:
    """The site as the incremental builds left it is what a build rendering every fragment again makes."""
    incremental = site(d)
    build(load_quilt(d), tex=False, force=True)
    forced = site(d)
    assert incremental.keys() == forced.keys()
    differ = [p for p in incremental if incremental[p] != forced[p]]
    assert differ == [], differ


def test_a_save_renders_the_block_it_changed_and_moves_the_offsets_of_those_after_it(tmp_path: Path) -> None:
    d = demo(tmp_path)
    compiled(d, NUMBERS, CITES)
    built(d)
    edit(d / MAIN, "matters; a merely continuous", "matters; even a merely continuous")
    report = built(d)
    # the remark, the section holding it and the document: the proposition after it moved and was not rendered
    assert rendered(report) == {"dm-0004"} and {"dm-0011", MAIN} <= set(report.rendered)
    assert "dm-0005" in report.moved
    page = (d / SITE / "fragments/nodes/dm-0005.html").read_text()
    text = (d / MAIN).read_text()
    start = text.index("\\begin{proposition}[Functoriality]")
    assert f'data-src="{MAIN}:{start}:' in page
    same_as_forced(d)


def test_words_added_before_a_block_move_it_and_render_nothing_of_it(tmp_path: Path) -> None:
    d = demo(tmp_path)
    compiled(d, NUMBERS, CITES)
    built(d)
    edit(d / MAIN, "We fix conventions here", "We fix our conventions here, at length,")
    report = built(d)
    assert rendered(report) == set() and {"dm-0004", "dm-0005"} <= set(report.moved)
    same_as_forced(d)


def test_a_block_whose_own_number_changed_is_rendered_again_and_no_other(tmp_path: Path) -> None:
    d = demo(tmp_path)
    compiled(d, NUMBERS, CITES)
    built(d)
    compiled(d, {**NUMBERS, "dm-0004": "2.3"}, CITES)
    report = built(d)
    assert rendered(report) == {"dm-0004"}
    assert '<span class="number">2.3</span>' in (d / SITE / "fragments/nodes/dm-0004.html").read_text()
    same_as_forced(d)


def test_a_block_whose_reference_shows_another_number_is_rendered_again(tmp_path: Path) -> None:
    """dm-0003 refers to `lem:orbits`, dm-0006 to `dm-0002`, dm-0002 to `eq:fix`, which dm-0001 numbers: each renders when a number it shows moves, and only then."""
    d = demo(tmp_path)
    compiled(d, NUMBERS, CITES)
    built(d)
    compiled(d, {**NUMBERS, "lem:orbits": "1.3"}, CITES)
    # dm-0002 carries the label too
    assert rendered(built(d)) == {"dm-0002", "dm-0003"}
    compiled(d, {**NUMBERS, "lem:orbits": "1.3", "dm-0002": "1.3"}, CITES)
    # dm-0003's proof names dm-0002 in `\uses`, which prints nothing: a label any command takes counts, so it renders too
    assert rendered(built(d)) == {"dm-0002", "dm-0003", "dm-0006"}
    compiled(d, {**NUMBERS, "lem:orbits": "1.3", "dm-0002": "1.3", "eq:fix": "2"}, CITES)
    assert rendered(built(d)) == {"dm-0001", "dm-0002"}
    same_as_forced(d)


def test_a_reference_made_through_a_macro_of_the_preamble_is_followed(tmp_path: Path) -> None:
    """A label is found as any command's argument, so a macro of the document's own that prints a `\\ref` re-renders its block when the number moves."""
    d = demo(tmp_path)
    edit(d / MAIN, "\\newcommand{\\Fix}", "\\newcommand{\\lemref}[1]{Lemma~\\ref{#1}}\n\\newcommand{\\Fix}")
    edit(d / "drafting/nodes/dm-0001.tex", "\\end{definition}", "See \\lemref{eq:fix}.\n\\end{definition}")
    compiled(d, NUMBERS, CITES)
    built(d)
    compiled(d, {**NUMBERS, "eq:fix": "7"}, CITES)
    assert rendered(built(d)) == {"dm-0001", "dm-0002"}
    same_as_forced(d)


def test_a_change_to_the_preamble_renders_every_block_it_is_read_under(tmp_path: Path) -> None:
    """A macro redefined in the paper's preamble renders every block the paper reaches; dm-0006 and dm-0007, which only the outline reaches, are read under the outline's and keep their HTML."""
    d = demo(tmp_path)
    compiled(d, NUMBERS, CITES)
    built(d)
    edit(d / MAIN, "\\newcommand{\\Fix}{\\operatorname{Fix}}", "\\newcommand{\\Fix}{\\mathrm{Fix}}")
    assert rendered(built(d)) == NODES - {"dm-0006", "dm-0007"}
    edit(d / "drafting/outline.tex", "\\newcommand{\\Fix}{\\operatorname{Fix}}", "\\newcommand{\\Fix}{\\mathrm{Fix}}")
    assert rendered(built(d)) == {"dm-0001", "dm-0002", "dm-0006", "dm-0007"}
    same_as_forced(d)


def test_a_block_citing_an_entry_whose_label_changed_is_rendered_again(tmp_path: Path) -> None:
    d = demo(tmp_path)
    compiled(d, NUMBERS, CITES)
    built(d)
    compiled(d, NUMBERS, {"Calloway14": "Cal15"})
    assert rendered(built(d)) == {"dm-0003"}
    compiled(d, NUMBERS, {"Calloway14": "Cal15", "Unused99": "Un99"})
    assert rendered(built(d)) == set()
    same_as_forced(d)


def test_a_moved_block_whose_offsets_lie_outside_its_regions_is_rendered_instead(tmp_path: Path) -> None:
    from loom.render.build import _moved

    html = '<div data-src="a.tex:10:20"><a id="cite-a-tex-12-x" data-at="12">x</a></div>'
    assert _moved(html, [("a.tex", 10, 20)], [("a.tex", 15, 25)]) == (
        '<div data-src="a.tex:15:25"><a id="cite-a-tex-17-x" data-at="17">x</a></div>'
    )
    assert _moved('<div data-src="a.tex:30:40"></div>', [("a.tex", 10, 20)], [("a.tex", 15, 25)]) is None
    assert _moved(html, [("a.tex", 10, 20)], [("a.tex", 15, 26)]) is None


def test_a_page_made_before_a_save_keys_a_block_as_it_did_while_current_unless_the_save_touched_the_block(
    tmp_path: Path,
) -> None:
    """After a save the page TeX made is stale: a block the save did not touch is cut from it as before and keeps its key; one whose lines changed is made again as a snippet (`DocumentHtml._remake`) and does not."""
    from loom.render.build import _input_hash, _Keying
    from loom.render.fromhtml import Page
    from loom.scan.scan import scan

    d = demo(tmp_path)
    result = scan(load_quilt(d))
    text = result.files[MAIN].text
    line = text.count("\n", 0, result.nodes["dm-0004"].start) + 1

    def key(edited: dict[str, list[tuple[int, int]]], node: str = "dm-0004") -> str:
        return _input_hash(result, node, _Keying(pages={MAIN: Page("", {}, "page", edited=edited)}))[0]

    current = key({})
    assert key({MAIN: [(1, 2)]}) == current
    assert key({MAIN: [(line + 1, line + 1)]}) != current
    # a block made again on the line before a heading's blank line is set after the last block before it, which TeX may date to the heading
    heading = text.count("\n", 0, result.nodes["dm-0011"].start) + 1
    assert text.split("\n")[heading - 2] == "" and text.split("\n")[heading - 3].startswith("\\input")
    assert key({MAIN: [(heading - 2, heading - 2)]}, "dm-0011") != key({}, "dm-0011")
    assert key({MAIN: [(heading - 4, heading - 4)]}, "dm-0011") == key({}, "dm-0011")


def test_text_a_fragment_reached_past_its_node_is_in_its_next_key(tmp_path: Path) -> None:
    """A section TeX's page runs on past the next heading (one whose words TeX set otherwise, or inside an `appendix`) holds text outside its node; where its fragment reached is kept beside its key, so an edit there renders it again."""
    from loom.render.build import _extents, _input_hash, _reach
    from loom.scan.scan import scan

    d = demo(tmp_path)
    result = scan(load_quilt(d))
    setup, remark = result.nodes["dm-0010"], result.nodes["dm-0004"]
    assert setup.end <= remark.start
    html = (
        f'<section data-src="{MAIN}:{setup.start}:{setup.end}"><h2>Setup</h2>'
        f'<div data-src="{MAIN}:{remark.start}:{remark.end}"><a class="ref" data-at="{remark.start + 40}">1</a></div></section>'
    )
    reach = _reach(result, setup, html)
    assert reach == [[MAIN, "dm-0004", "dm-0005"]]
    assert _extents(result, reach) == [(MAIN, remark.start, result.nodes["dm-0005"].start)]
    without, with_reach = _input_hash(result, "dm-0010")[0], _input_hash(result, "dm-0010", None, reach)[0]
    edit(d / MAIN, "a merely continuous", "an only continuous")
    again = scan(load_quilt(d))
    assert _input_hash(again, "dm-0010")[0] == without
    assert _input_hash(again, "dm-0010", None, reach)[0] != with_reach
