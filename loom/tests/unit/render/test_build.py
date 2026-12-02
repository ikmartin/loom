"""loom build on the demo and synthetic quilts: layout, fragments, manifest shape, dialect validity, incremental rendering, atomic publish."""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from loom.render import build as build_mod
from loom.render import publish as publish_mod
from loom.render.build import build
from loom.scan.macros import PACKAGE_COMMANDS
from loom.scan.quilt import load_quilt
from tests.helpers import edit, exits, ok

REPO = Path(__file__).resolve().parents[3]
VALIDATOR = REPO / "tests" / "tools" / "validate_dialect.py"


def demo(tmp_path: Path) -> Path:
    ok("init", str(tmp_path / "demo"), "--demo", cwd=tmp_path)
    return tmp_path / "demo"


def synthetic(tmp_path: Path) -> Path:
    dest = tmp_path / "synthetic"
    shutil.copytree(REPO / "tests" / "quilts" / "synthetic", dest)
    return dest


def validate(build_dir: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(build_dir / "fragments")], capture_output=True, text=True, check=False
    )
    return proc.returncode, proc.stdout


def test_build_layout_and_manifest(tmp_path: Path) -> None:
    d = demo(tmp_path)
    ok("compile", cwd=d)
    ok("build", cwd=d)
    b = d / ".loom/cache/site"
    assert (b / "manifest.json").exists()
    assert (b / "fragments" / "nodes" / "dm-0003.html").exists()
    assert (b / "fragments" / "masters" / "drafting" / "main.html").exists()
    assert not (b / "fragments" / "digests").exists()
    m = json.loads((b / "manifest.json").read_text())
    for field in (
        "publisher",
        "generated",
        "corpus",
        "masters",
        "nodes",
        "keys",
        "regions",
        "edges",
        "inclusion",
        "states",
        "annotations",
        "threads",
        "diagnostics",
        "tags",
        "taxa",
        "macros",
        "search",
    ):
        assert field in m, field
    assert m["publisher"]["name"] == "loom"
    assert m["corpus"]["root_label"] == "Widgets and their fixed loci"
    master = m["masters"][0]
    assert (
        master["default"] and master["numbering_known"] and master["fragment"] == "fragments/masters/drafting/main.html"
    )
    n = m["nodes"]["dm-0003"]
    assert n["taxon"] == "Theorem" and n["title"] == "Main" and n["numbers"]["drafting/main.tex"]["number"] == "2.1"
    assert n["parent"]["drafting/main.tex"] == "dm-0011" and n["proofs"] == ["dm-0003/proof"]
    k = m["keys"]["dm-0003/proof"]
    assert k["kind"] == "proof" and k["hash"].startswith("sha256:")
    assert set(k["closure"]) == {"dm-0002", "dm-0003"}  # a citation is no edge
    assert m["keys"]["dm-0005/proof"]["state"] == "incomplete"
    assert m["regions"]["dm-0001#eq:fix"]["numbers"]["drafting/main.tex"]["number"] == "1.1"
    assert any(e["from"] == "dm-0003/proof" and e["to"] == "dm-0002" for e in m["edges"])
    tree = m["inclusion"]["drafting/main.tex"]
    assert [c["key"] for c in tree["children"]] == ["dm-0010", "dm-0011"]
    assert [c["key"] for c in tree["children"][0]["children"]] == [
        "drafting/nodes/dm-0001.tex",
        "drafting/nodes/dm-0002.tex",
    ]
    assert "references" not in m
    assert m["taxa"]["Lemma"]["count"] == 1 and "setup" in m["tags"]
    assert any(s["key"] == "dm-0002" and "lem:orbits" in s["aliases"] for s in m["search"])
    # the author's own macro, plus the stand-ins amsmath's presence in the preamble publishes (loom.scan.macros.PACKAGE_COMMANDS)
    assert {x["name"] for x in m["macros"]["default"]} == {"Fix"} | set(PACKAGE_COMMANDS["amsmath"])


def test_fragment_kinds_and_dialect_validity(tmp_path: Path) -> None:
    """With no HTML from TeX (the unit tier's TeX makes none) every fragment is its source, node by node, and still valid: each node keeps its identity, label and number, and each run of source names the span it shows."""
    d = synthetic(tmp_path)
    ok("compile", cwd=d)
    exits(1, "build", cwd=d)  # the synthetic quilt has three intentional errors
    b = d / ".loom/cache/site"
    node = (b / "fragments" / "nodes" / "sy-0003.html").read_text()
    assert node.startswith(
        '<div data-fragment="node" class="env env-theorem" id="sy-0003" data-id="sy-0003"'
    )  # a real anchor target, so a link into a document lands
    assert node.count("<details ") == 2 and 'data-of="sy-0003"' in node
    assert '<span class="number">2.1</span>' in node
    text = (d / "drafting" / "sections" / "results.tex").read_text()
    for m in re.finditer(r'<pre class="source" data-src="([^"]+):(\d+):(\d+)">([^<]*)</pre>', node):
        assert m.group(1) == "drafting/sections/results.tex" or m.group(1).startswith("drafting/")
        source = (d / m.group(1)).read_text()
        assert html.unescape(m.group(4)) == source[int(m.group(2)) : int(m.group(3))]
    assert text
    master = (b / "fragments" / "masters" / "drafting" / "main.html").read_text()
    assert 'data-fragment="master"' in master and 'data-from="tex"' not in master
    assert (
        "data-included" not in master
        and '<div class="included" data-key="drafting/nodes/sy-0002.tex" data-file="drafting/nodes/sy-0002.tex"'
        in master
    )
    assert '<section id="sy-0300" data-id="sy-0300" data-level="2"' in master and "<h2 " in master
    assert 'class="include"' not in master
    section = (b / "fragments" / "nodes" / "sy-0200.html").read_text()
    assert 'data-key="sy-0003"' in section and 'id="sy-0201"' in section  # its statements and subsection, in place
    for fragment in (node, master, section):
        assert "<script" not in fragment and "<html" not in fragment
    code, out = validate(b)
    assert code == 0, out


def test_a_part_added_to_the_list_publishes_with_the_build_and_an_empty_list_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`render.attach.ATTACH` is how a part of loom adds its own to the manifest: each function is called once a build, with the manifest and files of that publication, before the diagnostics are given their owners."""
    from loom.render.attach import ATTACH, Attaching
    from loom.scan.model import Diagnostic

    q = demo(tmp_path)
    plain = build(load_quilt(q)).manifest
    assert plain is not None
    calls: list[Attaching] = []

    def part(given: Attaching) -> None:
        calls.append(given)
        given.manifest["of_a_part"] = {"nodes": len(given.result.nodes)}
        given.files["of-a-part.txt"] = "written beside the manifest"
        given.manifest["diagnostics"].append(Diagnostic("info", "loom:unlabelled-node", "said by a part").to_dict())

    monkeypatch.setattr(build_mod, "ATTACH", (*ATTACH, part))
    made = build(load_quilt(q), force=True).manifest
    assert made is not None and len(calls) == 1 and calls[0].manifest is made
    assert made["of_a_part"] == {"nodes": len(calls[0].result.nodes)}
    assert (q / ".loom/cache/site/of-a-part.txt").read_text(encoding="utf-8") == "written beside the manifest"
    assert (
        json.loads((q / ".loom/cache/site/manifest.json").read_text(encoding="utf-8"))["of_a_part"] == made["of_a_part"]
    )
    # the part's diagnostic went through the stamping every diagnostic gets
    said = [d for d in made["diagnostics"] if d["message"] == "said by a part"]
    assert len(said) == 1 and "owner" in said[0]
    # and but for what the part added, the manifest is what it was without it
    for added in ("of_a_part",):
        made.pop(added)
    made["diagnostics"] = [d for d in made["diagnostics"] if d["message"] != "said by a part"]
    for moving in ("generated",):
        made.pop(moving, None)
        plain.pop(moving, None)
    assert made == plain


def test_build_incremental_by_hash(tmp_path: Path) -> None:
    d = demo(tmp_path)
    first = build(load_quilt(d))
    assert len(first.rendered) > 5 and first.skipped == []
    second = build(load_quilt(d))
    assert second.rendered == [] and len(second.skipped) == len(first.rendered)
    node = d / "drafting" / "nodes" / "dm-0002.tex"
    node.write_text(node.read_text().replace("one or two points", "one or two points at most"))
    third = build(load_quilt(d))
    assert "dm-0002" in third.rendered and "drafting/main.tex" in third.rendered and "dm-0001" not in third.rendered
    for name, env in (("dm-0001", "definition"), ("dm-0003", "theorem")):
        edit(d / "drafting" / "nodes" / f"{name}.tex", f"\\end{{{env}}}", f"Touched.\n\\end{{{env}}}")
    fourth = build(load_quilt(d), keys=["dm-0003"])
    assert set(fourth.rendered) == {"dm-0003", "drafting/main.tex"}
    fifth = build(load_quilt(d))
    assert "dm-0001" in fifth.rendered and "dm-0003" not in fifth.rendered
    m = json.loads((d / ".loom/cache/site" / "manifest.json").read_text())
    assert len(m["nodes"]) == len(first.manifest["nodes"])


def test_a_change_in_looms_own_code_re_renders_everything(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # a checkout's version never moves, so the cache would otherwise keep publishing the HTML an edited converter was meant to replace
    d = demo(tmp_path)
    first = build(load_quilt(d))
    assert build(load_quilt(d)).rendered == []
    monkeypatch.setattr(build_mod, "code_hash", lambda: "another converter")
    after = build(load_quilt(d))
    assert set(after.rendered) == set(first.rendered) and after.skipped == []


def test_only_the_rendering_code_is_in_the_cache_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Editing the command line or the reference layer in a checkout re-renders nothing; the converter, the scanner, the TeX layer and the reading of a quote that places a mark are what a fragment is made by."""
    from loom.render import keys

    read: list[Path] = []
    real = Path.read_bytes

    def recording(self: Path) -> bytes:
        read.append(self)
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", recording)
    monkeypatch.setattr(keys, "__version__", "0.1.0.dev0")
    keys.code_hash.__wrapped__()
    package = Path(keys.__file__).resolve().parent.parent
    rel = [p.relative_to(package).as_posix() for p in read]
    outside = [r for r in rel if not any(r == e or r.startswith(e + "/") for e in keys.RENDERING)]
    assert outside == [], outside  # `records/selectors.py` is read, and nothing else of `records/`
    assert {e for e in keys.RENDERING if any(r == e or r.startswith(e + "/") for r in rel)} == set(keys.RENDERING)


def test_force_renders_every_fragment_again(tmp_path: Path) -> None:
    d = demo(tmp_path)
    first = build(load_quilt(d))
    assert build(load_quilt(d)).rendered == []
    forced = build(load_quilt(d), force=True)
    assert set(forced.rendered) == set(first.rendered) and forced.skipped == []
    r = ok("build", "--force", cwd=d)
    assert ", 0 unchanged" in r.output


def test_build_atomic_publish_interrupted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    d = demo(tmp_path)
    build(load_quilt(d))
    before = (d / ".loom/cache/site" / "manifest.json").read_text()
    original = publish_mod.write_atomic

    def boom(path: Path, data: str | bytes) -> None:
        if path.name == "manifest.json":
            raise RuntimeError("interrupted")
        original(path, data)

    monkeypatch.setattr(publish_mod, "write_atomic", boom)
    (d / "drafting" / "nodes" / "dm-0002.tex").write_text(
        (d / "drafting" / "nodes" / "dm-0002.tex").read_text() + "\n% touched\n"
    )
    with pytest.raises(RuntimeError):
        build(load_quilt(d))
    assert (d / ".loom/cache/site" / "manifest.json").read_text() == before
    assert not list((d / ".loom/cache/site").rglob("*.tmp"))


def test_the_manifest_is_renamed_into_place_after_every_file_it_publishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The viewer reloads when `manifest.json` changes, so every file a build publishes is written beside its target and renamed into place before the manifest is, itself by rename. The interrupted-publish test passes whichever is written first, since a failed manifest write leaves the old one either way; this one records the renames.

    A cold build, where every file is new, and a rebuild after one node changed, which is what a served quilt does on every save.
    """
    d = demo(tmp_path)
    b = d / ".loom/cache/site"
    renames: list[tuple[Path, Path]] = []
    handed: list[str] = []
    real_replace, real_publish = publish_mod.own.replace, build_mod.publish

    def replace(src: Path, dst: Path, **kw: Any) -> None:
        renames.append((Path(src), Path(dst)))
        real_replace(src, dst, **kw)

    def publish(build_dir: Path, files: dict[str, str | bytes], *args: object, **kwargs: object) -> None:
        handed.extend(files)
        real_publish(build_dir, files, *args, **kwargs)

    monkeypatch.setattr(publish_mod.own, "replace", replace)
    monkeypatch.setattr(build_mod, "publish", publish)

    def renamed() -> list[Path]:
        """What the build renamed into the site, .loom/cache/site/, in order, having checked that each came from beside its target and that the manifest came once and last; the manifest left out."""
        into = [(src, dst) for src, dst in renames if dst.is_relative_to(b) and not dst.is_relative_to(b / "cache")]
        renames.clear()
        assert [dst for src, dst in into if src != dst.with_name(dst.name + ".tmp")] == []
        order = [dst for _, dst in into]
        assert order.count(b / "manifest.json") == 1, order
        after = order[order.index(b / "manifest.json") + 1 :]
        assert after == [], f"renamed after the manifest: {[p.relative_to(b).as_posix() for p in after]}"
        return order[:-1]

    build(load_quilt(d))
    first = renamed()
    # on a cold build every file is new, so every one handed to the publisher was renamed in before the manifest
    assert "fragments/masters/drafting/main.html" in handed and "fragments/nodes/dm-0002.html" in handed
    assert [rel for rel in handed if b / rel not in first] == []
    edit(d / "drafting" / "nodes" / "dm-0002.tex", "\\end{", "Changed. \\end{")
    build(load_quilt(d))
    assert b / "fragments" / "nodes" / "dm-0002.html" in renamed()


def test_publish_skips_identical_bytes_and_keeps_named_files(tmp_path: Path) -> None:
    """A file whose bytes are already on disk is not rewritten, and a `keep` path survives the prune without being passed as content."""
    b = tmp_path / ".loom/cache/site"
    publish_mod.publish(b, {"fragments/a.html": "<p>a</p>", "fragments/b.html": "<p>b</p>"}, {})
    a_stat = (b / "fragments" / "a.html").stat()
    os.utime(b / "fragments" / "a.html", ns=(a_stat.st_atime_ns, a_stat.st_mtime_ns - 10**9))
    before = (b / "fragments" / "a.html").stat().st_mtime_ns
    publish_mod.publish(
        b,
        {"fragments/a.html": "<p>a</p>", "fragments/c.html": "<p>c</p>"},
        {},
        ("fragments/",),
        keep={"fragments/b.html"},
    )
    assert (b / "fragments" / "a.html").stat().st_mtime_ns == before
    assert (b / "fragments" / "b.html").read_text() == "<p>b</p>"
    assert (b / "fragments" / "c.html").read_text() == "<p>c</p>"
    publish_mod.publish(b, {"fragments/a.html": "<p>A</p>"}, {}, ("fragments/",))
    assert (b / "fragments" / "a.html").read_text() == "<p>A</p>"
    assert sorted(p.name for p in (b / "fragments").iterdir()) == ["a.html"]


def test_warm_build_leaves_skipped_fragments_in_place(tmp_path: Path) -> None:
    d = demo(tmp_path)
    build(load_quilt(d))
    frags = sorted((d / ".loom/cache/site" / "fragments").rglob("*.html"))
    stamps = {p: p.stat().st_mtime_ns for p in frags}
    texts = {p: p.read_text() for p in frags}
    assert build(load_quilt(d)).rendered == []
    assert sorted((d / ".loom/cache/site" / "fragments").rglob("*.html")) == frags
    assert all(p.stat().st_mtime_ns == stamps[p] and p.read_text() == texts[p] for p in frags)


def test_build_dir_deletable_and_regenerated(tmp_path: Path) -> None:
    d = demo(tmp_path)
    build(load_quilt(d))
    shutil.rmtree(d / ".loom/cache/site")
    rep = build(load_quilt(d))
    assert (d / ".loom/cache/site" / "manifest.json").exists() and rep.rendered


def test_an_inclusion_cycle_is_an_error_and_not_a_traceback(tmp_path: Path) -> None:
    """Found by the hostile corpus (docs/reports/hostile-demo.md). The scanner has always reported `inclusion-cycle`; the renderer and the inclusion tree both followed the cycle anyway until Python stopped them."""
    d = demo(tmp_path)
    # a file that includes itself, and a mutual pair
    (d / "drafting" / "nodes" / "self.tex").write_text(
        "\\input{nodes/self}\n\\begin{lemma}[Self]\\label{dm-9001}\nIncludes itself.\n\\end{lemma}\n"
    )
    (d / "drafting" / "nodes" / "ping.tex").write_text(
        "\\input{nodes/pong}\n\\begin{lemma}[Ping]\\label{dm-9002}\nOne half.\n\\end{lemma}\n"
    )
    (d / "drafting" / "nodes" / "pong.tex").write_text(
        "\\input{nodes/ping}\n\\begin{lemma}[Pong]\\label{dm-9003}\nThe other.\n\\end{lemma}\n"
    )
    main = d / "drafting" / "main.tex"
    main.write_text(
        main.read_text().replace("\\end{document}", "\\input{nodes/self}\n\\input{nodes/ping}\n\\end{document}")
    )

    r = exits(1, "build", cwd=d)  # an error exit is fine; a traceback is not
    assert "RecursionError" not in r.output
    assert "inclusion-cycle" in r.output
    m = json.loads((d / ".loom/cache/site" / "manifest.json").read_text())

    def cycles(node: dict) -> int:  # type: ignore[type-arg]
        return int(bool(node.get("cycle"))) + sum(cycles(c) for c in node.get("children", []))

    assert cycles(m["inclusion"]["drafting/main.tex"]) == 2  # each cycle named where it closes


def test_a_render_on_one_thread_collects_its_own_diagnostics(tmp_path: Path) -> None:
    """`loom build` renders on a pool; each job's diagnostics are its own, so they are reported in job order whatever order the jobs finish in."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.scan.quilt import load_quilt
    from loom.scan.scan import scan

    ok("init", str(tmp_path / "q"), "--demo")
    renderer = FragmentRenderer(
        RenderPlan(result=scan(load_quilt(tmp_path / "q")), numbers={}, cache=tmp_path / "c", svg_out=tmp_path / "s")
    )
    with renderer.collecting() as mine:
        renderer._sink.append("d")  # type: ignore[arg-type]
    assert mine == ["d"] and "d" not in renderer.plan.diagnostics


def test_a_document_shows_its_own_numbers_and_none_it_was_not_given(tmp_path: Path) -> None:
    """Each document's fragment is numbered from that document's own compile, its source too: a document never compiled shows no numbers."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.scan.scan import scan
    from loom.tex.aux import AuxNumber

    q = synthetic(tmp_path)
    main_numbers = {"sy-0002": AuxNumber("2.1", 1), "sy-0001": AuxNumber("1.1", 1)}

    def render(talk: dict[str, AuxNumber]) -> tuple[str, str]:
        renderer = FragmentRenderer(
            RenderPlan(
                result=scan(load_quilt(q)),
                numbers={"drafting/main.tex": main_numbers, "drafting/talk.tex": talk},
                cache=tmp_path / "c",
                svg_out=tmp_path / "s",
            )
        )
        return renderer.master_fragment("drafting/main.tex"), renderer.master_fragment("drafting/talk.tex")

    main_html, talk_html = render({})
    assert '<span class="number">2.1</span>' in main_html
    assert 'class="number"' not in talk_html

    _, talk_html = render({"sy-0002": AuxNumber("3", 2)})
    assert '<span class="number">3</span>' in talk_html and "2.1" not in talk_html


def test_a_document_s_title_sets_its_formulas_as_its_body_does(tmp_path: Path) -> None:
    """arXiv 1401.6695 titles itself `Hybrid subconvexity bounds for $L \\left(\\tfrac{1}{2}, ...\\right)$`: the heading loom gives the document sets the formula as the paragraph beside it sets the same one, and leaves the line break, the comment and the `\\thanks`, formula and all, out of its words; a title without a formula is its words."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.render.fromhtml import Page
    from loom.render.normalise import normalise
    from loom.scan.scan import scan

    q = tmp_path / "q"
    ok("init", str(q), "--prefix", "pp", "--yes", cwd=tmp_path)
    (q / "drafting").mkdir()
    formula = r"L \left(\tfrac{1}{2}, \textnormal{Sym}^2 f \otimes g\right)"
    (q / "drafting" / "main.tex").write_text(
        "\\documentclass{amsart}\n\\usepackage{loom}\n"
        f"\\title{{Hybrid subconvexity bounds\\\\ for ${formula}$% as on arXiv\n"
        "\\thanks{Supported by $\\mathbb{Z}$-grants and \\emph{more}.}}\n"
        f"\\begin{{document}}\n\\maketitle\n\nWe bound ${formula}$.\n\\end{{document}}\n",
        encoding="utf-8",
    )
    (q / "drafting" / "notes.tex").write_text(
        "\\documentclass{amsart}\n\\title{Sums of two squares}\n\\begin{document}\nWords.\n\\end{document}\n",
        encoding="utf-8",
    )
    # TeX4ht's page: its own title, which loom's heading stands in for, and the paragraph, each formula as TeX4ht writes it back
    written = r"\(L \left (\tfrac {1}{2}, \textnormal {Sym}^2 f \otimes g\right )\)"
    page = (
        "<html><body><h2 class='titleHead'>Hybrid subconvexity bounds<br/>for "
        f"<span class='mathjax-inline'>{written}</span></h2>"
        f"<!-- l. 7 --><p class='noindent'>We bound <span class='mathjax-inline'>{written}</span>.</p></body></html>"
    )
    renderer = FragmentRenderer(
        RenderPlan(
            result=scan(load_quilt(q)),
            numbers={},
            cache=tmp_path / "c",
            svg_out=tmp_path / "s",
            pages={"drafting/main.tex": Page(normalise(page).html, {}, "", normalised=True)},
        )
    )
    main = renderer.master_fragment("drafting/main.tex")
    body = re.search(r"We bound (<span class=\"math inline\">.*?</span>)\.", main)
    assert (
        body is not None
        and body.group(1) == f'<span class="math inline">\\({html.escape(formula, quote=False)}\\)</span>'
    )
    assert main.startswith(
        '<h1 data-from="tex" data-fragment="master" data-documentclass="amsart" data-src="drafting/main.tex:0:0">'
        f"Hybrid subconvexity bounds for {body.group(1)}</h1>"
    ), main
    assert renderer.master_fragment("drafting/notes.tex").startswith(
        '<h1 data-fragment="master" data-src="drafting/notes.tex:0:0">Sums of two squares</h1>'
    )


def test_a_reference_to_an_enumerated_item_is_not_an_equation(tmp_path: Path) -> None:
    """A label on an `\\item` and one in a display are both regions of their result; only the display's number is set in parentheses, on a page TeX made."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.render.fromhtml import DocumentHtml, Page
    from loom.scan.scan import scan
    from loom.tex.aux import AuxNumber

    q = tmp_path / "q"
    ok("init", str(q), "--prefix", "pp", "--yes", cwd=tmp_path)
    (q / "drafting").mkdir()
    (q / "drafting" / "main.tex").write_text(
        "\\documentclass{amsart}\n\\usepackage{amsthm,enumitem}\n\\usepackage{loom}\n\\newtheorem{theorem}{Theorem}\n\\begin{document}\n"
        "\\begin{theorem}\\label{pp-0001}\nWe have\n\\begin{equation}\\begin{split}a&=b\\end{split}\\label{eq:x}\\end{equation}\n"
        "\\begin{enumerate}[label=Step \\arabic*., ref=\\arabic*]\n\\item one\n\\item two\\label{step:b}\n\\end{enumerate}\n\\end{theorem}\n"
        "\\begin{theorem}\\label{pp-0002}\nBy Step~\\ref{step:b} and \\ref{eq:x}.\n\\end{theorem}\n\\end{document}\n",
        encoding="utf-8",
    )
    result = scan(load_quilt(q))
    numbers = {
        "pp-0001": AuxNumber("1", 1),
        "pp-0002": AuxNumber("2", 1),
        "step:b": AuxNumber("2", 1),
        "eq:x": AuxNumber("1", 1),
    }
    renderer = FragmentRenderer(
        RenderPlan(result=result, numbers={"drafting/main.tex": numbers}, cache=tmp_path / "c", svg_out=tmp_path / "s")
    )
    assert renderer.equations == {"pp-0001#eq:x"} and "pp-0001#step:b" in result.assembly.regions
    # the paragraph as TeX4ht prints it, normalised: its references are the numbers the aux holds
    page = '<p data-at=":15">By Step <a class="ref" data-label="step:b" data-made="">2</a> and <a class="ref" data-label="eq:x" data-made="">1</a>.</p>'
    doc = DocumentHtml(renderer, renderer.owner("drafting/main.tex"), Page(page, {}, "", normalised=True))
    html = doc.master_html()
    assert re.search(r'class="ref" data-target="pp-0001#step:b"[^>]*>2</a>', html)
    assert re.search(r'class="ref ref-eq" data-target="pp-0001#eq:x" data-tex="\\ref\{eq:x\}"[^>]*>1</a>', html)


def test_a_paragraph_carries_its_commands_as_written_and_its_tombstone_apart(tmp_path: Path) -> None:
    """arXiv 2009.07720, a paragraph marked whole and refused: a selection quotes each reference and citation as the command the page carries, and the proof's tombstone not at all.

    An `\\eqref` whose label breaks across lines is carried as written, not as a `\\ref` made up; `\\cite{a, b}` drawn as one element leaves a later `\\cite{b}` its own command; a citation after `e.g.\\ ` is inside the paragraph's place; and a `\\qedsymbol` that is a formula is the tombstone, apart from the words.
    """
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.render.fromhtml import DocumentHtml, Page
    from loom.render.normalise import normalise
    from loom.scan.scan import scan

    q = tmp_path / "q"
    ok("init", str(q), "--prefix", "pp", "--yes", cwd=tmp_path)
    (q / "drafting").mkdir()
    source = (
        "\\documentclass{amsart}\n\\usepackage{amsthm}\n\\usepackage{loom}\n\\newtheorem{theorem}{Theorem}\n"
        "\\renewcommand\\qedsymbol{{\\ensuremath{\\spadesuit}}}\n\\begin{document}\n"
        "\\begin{theorem}\\label{pp-0001}\nWe have\n\\begin{equation}x=y\\label{eq:long label}\\end{equation}\n\\end{theorem}\n"
        "\\begin{proof}\nAs in \\cite{a, b} and \\eqref{eq:long\nlabel}, see \\cite[Thm.~2]{b}, see\ne.g.\\ \\cite[\\S2]{c}.\n\\end{proof}\n"
        "\\end{document}\n"
    )
    (q / "drafting" / "main.tex").write_text(source, encoding="utf-8")
    result = scan(load_quilt(q))
    renderer = FragmentRenderer(RenderPlan(result=result, numbers={}, cache=tmp_path / "c", svg_out=tmp_path / "s"))
    page = (
        "<html><body><div class='loom-node' data-env='theorem' data-file='' data-line='7'><div class='newtheorem'>"
        "<!-- l. 8 --><p class='noindent'><span class='head'>Theorem 1.</span>We have</p>"
        "<div class='mathjax-env mathjax-equation'>\\begin{equation}x=y\\label{eq:long label}\\end{equation}</div></div></div>"
        "<div class='loom-node' data-env='proof' data-file='' data-line='11'><div class='proof'><!-- l. 12 --><p class='indent'>"
        "As in <span class='cite'>[<a href='#Xa'>1</a>, <a href='#Xb'>2</a>]</span> and (<span class='loom-ref' data-label='eq:long label'>1</span>), "
        "see <span class='cite'>[<a href='#Xb'>2</a>, Thm. 2]</span>, see e.g. <span class='cite'>[<a href='#Xc'>3</a>, §2]</span>. "
        "<span class='mathjax-inline'>\\(\\relax \\spadesuit \\)</span></p></div></div></body></html>"
    )
    html = DocumentHtml(
        renderer, renderer.owner("drafting/main.tex"), Page(normalise(page).html, {}, "", normalised=True)
    ).master_html()
    assert 'data-tex="\\eqref{eq:long\nlabel}"' in html, html
    at = {m.group(1): m.group(2) for m in re.finditer(r'data-tex="(\\cite[^"]*)" data-at="(\d+)"', html)}
    assert at == {
        "\\cite{a, b}": str(source.index("\\cite{a, b}")),
        "\\cite[Thm.~2]{b}": str(source.index("\\cite[Thm.~2]")),
        "\\cite[\\S2]{c}": str(source.index("\\cite[\\S2]")),
    }, html
    assert re.search(r'<span class="qed"><span class="math inline">[^<]*spadesuit[^<]*</span></span></p>', html), html


#: The start tags at which an HTML parser ends an open `p`, and the elements that bound the scope it looks for one in (WHATWG HTML, the "in body" insertion mode and "has an element in button scope").
_ENDS_P = frozenset(
    "address article aside blockquote center details dialog dir div dl fieldset figcaption figure footer form"
    " h1 h2 h3 h4 h5 h6 header hgroup hr listing main menu nav ol p pre search section summary table ul xmp".split()
)
_BUTTON_SCOPE = frozenset("applet button caption html marquee object table td template th".split())


def as_a_browser_parses(page: str) -> Any:
    """`page` parsed into a tree as a browser's HTML parser builds it, as far as a paragraph goes: a block's start tag ends the `p` open around it, and a `</p>` with none open is an empty one."""
    from html.parser import HTMLParser

    from loom.render.fromhtml import VOID, El

    class Tree(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.stack = [El("root", {})]

        def _open_p(self) -> bool:
            for e in reversed(self.stack):
                if e.tag == "p":
                    return True
                if e.tag in _BUTTON_SCOPE:
                    return False
            return False

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag in _ENDS_P and self._open_p():
                while self.stack.pop().tag != "p":
                    pass
            el = El(tag, {k: v or "" for k, v in attrs})
            self.stack[-1].kids.append(el)
            if tag not in VOID:
                self.stack.append(el)

        def handle_endtag(self, tag: str) -> None:
            if tag == "p" and not self._open_p():
                self.stack[-1].kids.append(El("p", {}))
                return
            for i in range(len(self.stack) - 1, 0, -1):
                if self.stack[i].tag == tag:
                    del self.stack[i:]
                    return

        def handle_data(self, data: str) -> None:
            self.stack[-1].kids.append(data)

    t = Tree()
    t.feed(page)
    t.close()
    return t.stack[0]


def test_a_paragraph_holding_a_display_is_one_element_as_a_browser_parses_it(tmp_path: Path) -> None:
    """arXiv 2009.07720: TeX4ht leaves the words after a statement's or a proof's first display in no paragraph, and the paragraph they are given holds the displays after; as a `p`, a browser ends it at the first and the words after stand in none. It is a `div.paragraph`, one element holding them all, with the place of its words."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.render.fromhtml import DocumentHtml, El, Page, _walk, text_of
    from loom.render.normalise import normalise
    from loom.scan.scan import scan

    q = tmp_path / "q"
    ok("init", str(q), "--prefix", "pp", "--yes", cwd=tmp_path)
    (q / "drafting").mkdir()
    source = (
        "\\documentclass{amsart}\n\\usepackage{amsthm}\n\\usepackage{loom}\n\\newtheorem{theorem}{Theorem}\n\\begin{document}\n"
        "\\begin{theorem}\\label{pp-0001}\nThere is a map.\n\\end{theorem}\n"
        "\\begin{proof}\nBecause\n\\begin{equation}x=y\\end{equation}\nby the first relation we have\n\\[ y = z \\]\n"
        "and so the map is defined everywhere.\n\\end{proof}\n\\end{document}\n"
    )
    (q / "drafting" / "main.tex").write_text(source, encoding="utf-8")
    result = scan(load_quilt(q))
    renderer = FragmentRenderer(RenderPlan(result=result, numbers={}, cache=tmp_path / "c", svg_out=tmp_path / "s"))
    page = (
        "<html><body><div class='loom-node' data-env='theorem' data-file='' data-line='6'><div class='newtheorem'>"
        "<!-- l. 7 --><p class='noindent'><span class='head'>Theorem 1.</span>There is a map.</p></div></div>"
        "<div class='loom-node' data-env='proof' data-file='' data-line='9'><div class='proof'><!-- l. 10 --><p class='indent'>Because </p>"
        "<div class='mathjax-env mathjax-equation'>\\begin{equation}x=y\\end{equation}</div>by the first relation we have "
        "<div class='mathjax-block'>\\[ y = z \\]</div>and so the map is defined everywhere. <span class='qed'>&#x25A1;</span></div></div>"
        "</body></html>"
    )
    html = DocumentHtml(
        renderer, renderer.owner("drafting/main.tex"), Page(normalise(page).html, {}, "", normalised=True)
    ).master_html()
    tree = as_a_browser_parses(html)
    words = ("by the first relation", "y = z", "defined everywhere")
    holding = [e for e in _walk(tree) if e.tag != "root" and all(w in text_of(e) for w in words)]
    innermost = [e for e in holding if not any(isinstance(k, El) and k in holding for k in e.kids)]
    assert [(e.tag, e.classes) for e in innermost] == [("div", ["paragraph"])], html
    file, start, end = innermost[0].attrs["data-src"].rsplit(":", 2)
    placed = source[int(start) : int(end)]
    assert placed.startswith("by the first") and placed.rstrip(".").endswith("defined everywhere"), placed
    # every word of the proof stands in a block, none loose in the proof itself
    proof = next(e for e in _walk(tree) if "env-proof" in e.classes)
    assert not [k for k in proof.kids if isinstance(k, str) and k.strip()], html


def test_a_statement_with_no_label_takes_the_number_tex_printed_on_its_page(tmp_path: Path) -> None:
    """relloc's `toric-examples.tex` states three lemmas with no `\\label`, so the aux numbers none: on the document's page each shows the number TeX printed in its head, and as texts made as snippets, whose run numbers them afresh, none."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.render.fromhtml import DocumentHtml, Page
    from loom.render.normalise import normalise
    from loom.scan.scan import scan

    q = tmp_path / "q"
    ok("init", str(q), "--prefix", "pp", "--yes", cwd=tmp_path)
    (q / "drafting").mkdir()
    (q / "drafting" / "main.tex").write_text(
        "\\documentclass{amsart}\n\\usepackage{amsthm}\n\\newtheorem{lemma}{Lemma}[section]\n\\begin{document}\n"
        "\\begin{lemma}\nFirst.\n\\end{lemma}\n\\begin{lemma}[Named]\nSecond.\n\\end{lemma}\n\\end{document}\n",
        encoding="utf-8",
    )
    result = scan(load_quilt(q))
    renderer = FragmentRenderer(RenderPlan(result=result, numbers={}, cache=tmp_path / "c", svg_out=tmp_path / "s"))

    def node(line: int, head: str, words: str) -> str:
        """A lemma as TeX4ht writes it on a page."""
        return (
            f"<div class='loom-node' data-env='lemma' data-file='' data-line='{line}'><div class='newtheorem'>"
            f"<!-- l. {line} --><p class='noindent'><span class='head'><span class='cmbx-10'>{head}</span></span>{words}</p></div></div>"
        )

    page = (
        "<html><body>" + node(5, "Lemma 0.1.", "First.") + node(8, "Lemma 0.2 (Named).", "Second.") + "</body></html>"
    )
    labels = []
    for made in (Page(page, {}, ""), Page(normalise(page).html, {}, "", normalised=True)):
        html = DocumentHtml(renderer, renderer.owner("drafting/main.tex"), made).master_html()
        labels.append([re.sub(r"<[^>]+>", "", x) for x in re.findall(r'<p class="env-label">(.*?)</p>', html)])
    assert labels == [["Lemma 0.1", "Lemma 0.2 (Named)"], ["Lemma", "Lemma (Named)"]], labels


def test_a_display_with_no_label_takes_the_number_tex_printed_on_its_page(tmp_path: Path) -> None:
    """relloc's `toric-examples.tex` numbers an equation (0.1) with no `\\label`, which the aux does not record: on the document's page it shows the number TeX printed, and as a text made as a snippet, whose run numbers afresh, none."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.render.fromhtml import DocumentHtml, Page
    from loom.render.normalise import normalise
    from loom.scan.scan import scan

    q = tmp_path / "q"
    ok("init", str(q), "--prefix", "pp", "--yes", cwd=tmp_path)
    (q / "drafting").mkdir()
    (q / "drafting" / "main.tex").write_text(
        "\\documentclass{amsart}\n\\usepackage{amsmath}\n\\begin{document}\nSo\n\\begin{equation}\na = b\n\\end{equation}\n\\end{document}\n",
        encoding="utf-8",
    )
    result = scan(load_quilt(q))
    renderer = FragmentRenderer(RenderPlan(result=result, numbers={}, cache=tmp_path / "c", svg_out=tmp_path / "s"))
    page = (
        "<html><body><!-- l. 4 --><p class='noindent'>So</p>"
        "<div class='mathjax-env mathjax-equation'>\\begin{equation} a = b \\end{equation}</div>"
        "<p><a id='x1-2r1'></a><span class='loom-eqno' data-n='0.1'></span> </p></body></html>"
    )
    shown = []
    for made in (Page(page, {}, ""), Page(normalise(page).html, {}, "", normalised=True)):
        html = DocumentHtml(renderer, renderer.owner("drafting/main.tex"), made).master_html()
        shown += re.findall(r'<div class="math display"[^>]*>(.*?)</div>', html)
    assert shown == ["\\[\\tag{0.1}a = b\\]", "\\[a = b\\]"], shown


def test_an_appendix_heading_opens_its_section(tmp_path: Path) -> None:
    """arXiv 2009.07720's appendices: TeX prints `Appendix A.` and `A.1.` before their titles, and the letter of a printed number is no word of the title, so each heading opens its section."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.render.fromhtml import DocumentHtml, Page
    from loom.scan.scan import scan

    q = tmp_path / "q"
    ok("init", str(q), "--prefix", "pp", "--yes", cwd=tmp_path)
    (q / "drafting").mkdir()
    (q / "drafting" / "main.tex").write_text(
        "\\documentclass{amsart}\n\\begin{document}\n\\section{Start}\nWords.\n\\appendix\n"
        "\\section{Contact orders}\\label{app:a}\nMore.\n\\subsection{Family of cones}\\label{app:a1}\nLast.\n\\end{document}\n",
        encoding="utf-8",
    )
    result = scan(load_quilt(q))
    renderer = FragmentRenderer(RenderPlan(result=result, numbers={}, cache=tmp_path / "c", svg_out=tmp_path / "s"))
    page = (
        "<html><body><h3 class='sectionHead'><span class='titlemark'>1. </span> Start</h3><!-- l. 4 --><p class='noindent'>Words.</p>"
        "<h3 class='sectionHead'><span class='titlemark'>Appendix A. </span> Contact orders</h3><!-- l. 7 --><p class='noindent'>More.</p>"
        "<!-- l. 8 --><p class='noindent'><span class='subsectionHead'><span class='titlemark'>A.1. </span> "
        "<span class='cmbx-10'>Family of cones.</span></span> Last.</p></body></html>"
    )
    html = DocumentHtml(renderer, renderer.owner("drafting/main.tex"), Page(page, {}, "")).master_html()
    opened = [result.nodes[k].title for k in re.findall(r'<section id="[^"]*" data-(?:id|key)="([^"]+)"', html)]
    assert opened == ["Start", "Contact orders", "Family of cones"], opened


#: One planted fragment per rule the dialect validator enforces, with the problem it must name.
PLANTED = [
    ("script", '<div data-src="a.tex:1:1" class="env"><script>x()</script></div>', "forbidden element <script>"),
    ("style", "<style>p{}</style>", "forbidden element <style>"),
    ("iframe", '<iframe src="x"></iframe>', "forbidden element <iframe>"),
    ("unknown-element", "<blink>x</blink>", "element <blink> is not in the dialect"),
    ("handler", '<span onclick="x()">x</span>', "inline event handler on <span>"),
    ("unknown-class", '<span class="shiny">x</span>', "<span> has classes outside the dialect: shiny"),
    ("p-without-src", "<p>prose</p>", "<p> without data-src"),
    (
        "display-in-p",
        '<p data-src="a.tex:1:9">x <span>y <div class="math display" data-src="a.tex:3:5">z</div></span></p>',
        "<div> inside a <p>, which a browser ends before it",
    ),
    ("env-without-src", '<div class="env env-theorem">x</div>', "div.env.env-theorem without data-src"),
    ("include-without-key", '<div class="include">x</div>', "div.include without data-key"),
    ("malformed-src", '<p data-src="a.tex:one">x</p>', "malformed data-src 'a.tex:one'"),
    ("absolute-href", '<a class="ref" href="https://example.org/x">x</a>', "absolute URL in href of <a>"),
    ("protocol-relative", '<span data-x="//example.org/x">x</span>', "absolute URL in data-x of <span>"),
    ("external-img", '<img src="https://example.org/i.png">', "img with an external src"),
]


def _validator():  # type: ignore[no-untyped-def]
    from tests.tools import validate_dialect

    return validate_dialect


@pytest.mark.parametrize(("name", "html", "problem"), PLANTED, ids=[p[0] for p in PLANTED])
def test_the_dialect_validator_rejects_each_rule_it_enforces(
    tmp_path: Path, name: str, html: str, problem: str
) -> None:
    """A validator that accepted everything would pass every build test; each planted violation must fail it, naming the rule."""
    frag = tmp_path / "fragments" / f"{name}.html"
    frag.parent.mkdir()
    frag.write_text(html + "\n", encoding="utf-8")
    code, out = validate(tmp_path)
    assert code == 1, out
    assert f"{frag}:1: {problem}" in out.splitlines(), out
    assert out.splitlines()[-1] == "1 fragment(s), 1 problem(s)", out


def test_the_dialect_validator_accepts_what_the_dialect_allows(tmp_path: Path) -> None:
    """The positive control for the table above: the allowances beside each rule (a.url, a relative img[src], env-label, svg content, pre in a figure, a paragraph holding a display as `div.paragraph`, an svg in a `p`) pass."""
    frag = tmp_path / "fragments" / "fine.html"
    frag.parent.mkdir()
    frag.write_text(
        '<div class="env env-theorem" data-src="a.tex:1:1"><p class="env-label">Theorem</p>'
        '<p data-src="a.tex:2:1">See <a class="url" href="https://example.org">it</a>.</p>'
        '<div class="paragraph noindent" data-src="a.tex:2:9">so <div class="math display" data-src="a.tex:3:5">z</div> and'
        ' <figure class="diagram" data-src="a.tex:6:7"><img src="svg/d.svg"></figure> on.</div>'
        '<p data-src="a.tex:2:1"><svg xmlns="http://www.w3.org/2000/svg"><g><text>t</text></g></svg> after</p>'
        '<div class="include" data-key="drafting/nodes/x.tex"></div>'
        '<figure class="diagram" data-src="a.tex:3:1"><img src="svg/i.svg"><pre>raw</pre>'
        '<svg xmlns="http://www.w3.org/2000/svg"><g onclick="x"><text>t</text></g></svg></figure></div>\n',
        encoding="utf-8",
    )
    code, out = validate(tmp_path)
    assert (code, out.strip()) == (0, "1 fragment(s), 0 problem(s)")


def test_the_validator_loom_tests_with_is_the_one_the_spec_ships() -> None:
    """`tests/tools/validate_dialect.py` is a copy of `docs/specs/tools/validate-dialect.py`; testing the copy proves nothing about the spec's if they drift."""
    spec = REPO.parent / "docs" / "specs" / "tools" / "validate-dialect.py"
    assert VALIDATOR.read_bytes() == spec.read_bytes(), f"{VALIDATOR} differs from {spec}; copy the spec's over it"


QUOTE = "one or two points"  # once, in dm-0002's statement


def test_a_mark_that_names_a_document_is_baked_into_that_document_alone(tmp_path: Path) -> None:
    """An annotation read in one document (plan 0.15, decision 9) marks that document's fragment; the other document and the node's own page carry no mark for it, while a mark naming no document is in all three."""
    d = demo(tmp_path)
    who = ("--as", "Markas Hecht")
    both = ok("annotate", "dm-0002", "Everywhere.", "--quote", QUOTE, *who, cwd=d).output.split()[0]
    only = ok(
        "annotate", "dm-0002", "Redundant here.", "--quote", QUOTE, "--in", "drafting/outline.tex", *who, cwd=d
    ).output.split()[0]
    ok("build", cwd=d)
    frag = d / ".loom/cache/site" / "fragments"
    outline = (frag / "masters" / "drafting" / "outline.html").read_text()
    main = (frag / "masters" / "drafting" / "main.html").read_text()
    node = (frag / "nodes" / "dm-0002.html").read_text()
    assert only in outline and both in outline
    assert only not in main and both in main
    assert only not in node and both in node


def test_a_build_from_a_kept_scan_publishes_what_a_fresh_one_does(tmp_path: Path) -> None:
    """`loom serve` builds from its last scan after a change to records alone; the files it publishes must be the ones a scan would have given."""
    d = demo(tmp_path)
    first = build(load_quilt(d))

    def published() -> dict[str, bytes]:
        out = {}
        for p in sorted((d / ".loom/cache/site").rglob("*")):
            rel = p.relative_to(d / ".loom/cache/site").as_posix()
            if p.is_file():
                out[rel] = p.read_bytes()
        return out

    fresh = published()
    build(load_quilt(d), reuse=first.result)
    kept = published()
    assert kept.keys() == fresh.keys()
    changed = [rel for rel in fresh if kept[rel] != fresh[rel] and rel != "manifest.json"]
    assert changed == []
    strip = lambda b: re.sub(rb'"generated": "[^"]*"', b"", b)  # noqa: E731
    assert strip(kept["manifest.json"]) == strip(fresh["manifest.json"])


def test_a_preview_and_a_state_are_made_once_while_their_inputs_hold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rebuild renders no review preview a build before it rendered from the same inputs, and computes each reviewer's acceptance states once (plan 0.18.2)."""
    from loom.records.store import Records
    from loom.render import changes
    from loom.render.snippets import Snippet, Snippets

    d = demo(tmp_path)
    renders = [0]

    def counted_render(root, base, preamble, texts, cache, **kwargs):  # type: ignore[no-untyped-def]
        # TeX stood in for: each text a paragraph, as a snippet of it would come back
        renders[0] += len(texts)
        return Snippets(made=[Snippet(f'<p data-at=":1">{html.escape(t)}</p>') for t in texts])

    states = [0]
    real_states = Records._acceptance_states

    def counted_states(self, result):  # type: ignore[no-untyped-def]
        states[0] += 1
        return real_states(self, result)

    monkeypatch.setattr("loom.render.snippets.render_snippets", counted_render)
    assert changes
    monkeypatch.setattr(Records, "_acceptance_states", counted_states)
    report = build(load_quilt(d))
    assert renders[0] > 0, "the demo has something to review"
    authors = {row.author for row in Records(d, load_quilt(d).history_dir).rows if row.author}
    assert states[0] <= 1 + len(authors), states[0]  # one per perspective, not again for the previews
    renders[0] = 0
    build(load_quilt(d), reuse=report.result)
    assert renders[0] == 0
    node = d / "drafting" / "nodes" / "dm-0003.tex"
    node.write_text(node.read_text().replace("\\end{", "Changed. \\end{", 1))
    build(load_quilt(d))
    assert renders[0] > 0, "a changed text is rendered again"


def test_a_label_defined_elsewhere_makes_no_preview_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An agent document drafted beside the person's adds labels of its own, which no waiting preview names: the build after it makes again none of the previews the build before made, though it makes the new document's own."""
    from loom.render.snippets import Snippet, Snippets

    d = demo(tmp_path)
    made: list[list[str]] = [[]]

    def counted_render(root, base, preamble, texts, cache, **kwargs):  # type: ignore[no-untyped-def]
        made[-1].extend(texts)
        return Snippets(made=[Snippet(f'<p data-at=":1">{html.escape(t)}</p>') for t in texts])

    monkeypatch.setattr("loom.render.snippets.render_snippets", counted_render)
    build(load_quilt(d))
    assert made[0], "the demo has something to review"
    ok("draft", "drafting/main.tex", "--ai", "copy.tex", cwd=d)
    made.append([])
    build(load_quilt(d))
    assert not set(made[0]) & set(made[1])


def test_a_previews_key_moves_with_what_its_text_names_alone(tmp_path: Path) -> None:
    """A preview's salt holds what each name its text gives a command reaches: a label it names moved to another node moves it, a label it does not name moves nothing."""
    from loom.render.fragments import FragmentRenderer, RenderPlan
    from loom.scan.scan import scan

    d = demo(tmp_path)
    renderer = FragmentRenderer(RenderPlan(result=scan(load_quilt(d)), numbers={}, cache=tmp_path, svg_out=tmp_path))
    owner = renderer.owner(renderer.result.default_master)
    some = next(iter(renderer.asm.labels))
    names, other = f"See \\ref{{{some}}}.", "No reference here."
    salts = renderer.salt(owner, names), renderer.salt(owner, other)
    elsewhere = next(k for k in renderer.asm.labels.values() if k != renderer.asm.labels[some])
    renderer.asm.labels[some] = elsewhere
    renderer.asm.labels["new-label"] = elsewhere
    assert renderer.salt(owner, names) != salts[0]
    assert renderer.salt(owner, other) == salts[1]


def test_a_preview_read_in_a_documents_terms_stays_there_once_an_agent_copies_it(tmp_path: Path) -> None:
    """A preview asked for under a document's preamble by a node another document reaches is read in that document, not in an agent document drafted from it since, which shares its preamble and sorts first."""
    from loom.render.fragments import FragmentRenderer, Later, RenderPlan, _preview_owner
    from loom.scan.scan import scan

    d = demo(tmp_path)
    ok("draft", "drafting/main.tex", "--ai", "copy.tex", cwd=d)
    result = scan(load_quilt(d))
    renderer = FragmentRenderer(RenderPlan(result=result, numbers={}, cache=tmp_path, svg_out=tmp_path))
    main = result.closures["drafting/main.tex"].raw_text()
    key = next(k for k, n in result.nodes.items() if n.reached_by == ["drafting/outline.tex"])
    assert result.closures["drafting/outline.tex"].raw_text() != main
    assert _preview_owner(renderer, Later(key, "Text.", main, [])).key == "drafting/main.tex"


def test_a_republish_of_the_same_bytes_writes_and_reads_nothing_and_keeps_no_file_in_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What this process last published is remembered as a digest of each file, never its bytes, which a served quilt would hold for as long as it runs."""
    from loom.render import publish as pub

    out = tmp_path / ".loom/cache/site"
    big = "x" * 100_000
    pub.publish(out, {"source/a.tex": big, "svg/b.svg": b"<svg/>"}, {"v": 1})
    written: list[str] = []
    read: list[str] = []
    monkeypatch.setattr(pub, "write_atomic", lambda path, data: written.append(path.name))
    reading = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: read.append(self.name) or reading(self))
    pub.publish(out, {"source/a.tex": big, "svg/b.svg": b"<svg/>"}, {"v": 1})
    assert written == ["manifest.json"] and read == []
    pub.publish(out, {"source/a.tex": big + "y", "svg/b.svg": b"<svg/>"}, {"v": 1})
    assert written == ["manifest.json", "a.tex", "manifest.json"]
    assert all(len(d) <= 32 for d in pub._WRITTEN[out.resolve()].values())


def test_a_published_file_removed_from_disk_is_written_again(tmp_path: Path) -> None:
    """Publishing compares with what this process last wrote rather than reading every file back, and a file gone from disk is still put back."""
    from loom.render.publish import publish

    out = tmp_path / ".loom/cache/site"
    publish(out, {"source/a.tex": "A."}, {"v": 1}, ("source/",))
    (out / "source" / "a.tex").unlink()
    publish(out, {"source/a.tex": "A."}, {"v": 1}, ("source/",))
    assert (out / "source" / "a.tex").read_text() == "A."
    (out / "source" / "stray.tex").write_text("left behind")
    publish(out, {"source/a.tex": "A."}, {"v": 1}, ("source/",))
    publish(out, {"source/b.tex": "B."}, {"v": 1}, ("source/",))
    assert sorted(p.name for p in (out / "source").iterdir()) == ["b.tex"]


def test_a_section_shows_what_an_included_file_holds_after_its_node(tmp_path: Path) -> None:
    """A section's text runs through the files it includes, the text they hold around their nodes too, so a sentence added after an included node is in the section's next fragment."""
    from loom.render.build import build
    from loom.scan.quilt import load_quilt
    from tests.unit.scan.helpers import PREAMBLE, make_quilt

    make_quilt(
        tmp_path,
        {
            "drafting/main.tex": PREAMBLE
            + "\\begin{document}\n\\section{Setup}\\label{ab-0100}\nIntro.\n\\input{nodes/ab-0002}\n\\section{Next}\\label{ab-0101}\nMore.\n\\end{document}\n",
            "drafting/nodes/ab-0002.tex": "\\begin{lemma}\\label{ab-0002}\nA lemma.\n\\end{lemma}\n",
        },
    )
    root = tmp_path / "quilt"
    section = root / ".loom/cache/site/fragments/nodes/ab-0100.html"
    build(load_quilt(root), tex=False)
    node = root / "drafting/nodes/ab-0002.tex"
    for word in ("Firstword", "Secondword"):
        node.write_text(node.read_text(encoding="utf-8") + f"\nA saved sentence, {word}.\n", encoding="utf-8")
        build(load_quilt(root), tex=False)
        assert word in section.read_text(encoding="utf-8")


def test_a_document_in_the_manifest_lists_the_local_files_it_loads_beside_its_text(tmp_path: Path) -> None:
    """`loads`: a document's local packages, its preamble's inputs and the bibliographies it names, in that order; never a package the distribution supplies, a body input, or the document itself."""
    q = demo(tmp_path)
    project = q / "project"
    (project / "sections").mkdir(parents=True)
    (project / "style.sty").write_text("\\newcommand{\\Fix}{\\mathrm{Fix}}\n", encoding="utf-8")
    (project / "preamble.tex").write_text("\\usepackage{amsthm}\n\\newtheorem{lemma}{Lemma}\n", encoding="utf-8")
    (project / "refs.bib").write_text("@book{Har77, title={Algebraic Geometry}}\n", encoding="utf-8")
    (project / "sections" / "one.tex").write_text(
        "\\begin{lemma}\\label{lem:one}\nOne.\n\\end{lemma}\n", encoding="utf-8"
    )
    (project / "paper.tex").write_text(
        "\\documentclass{article}\n\\usepackage{amsmath,style}\n\\input{preamble}\n\\begin{document}\n\\input{sections/one}\n\\bibliographystyle{plain}\n\\bibliography{refs,absent}\n\\end{document}\n",
        encoding="utf-8",
    )
    ok("build", "--no-compile", cwd=q)
    masters = {x["path"]: x for x in json.loads((q / ".loom/cache/site/manifest.json").read_text())["masters"]}
    assert masters["project/paper.tex"]["loads"] == ["project/style.sty", "project/preamble.tex", "project/refs.bib"]
