"""The quilt's own settings (`loom.quiltfile`): `quilt.toml` read and written line by line, its main document and engine, where agents may not write as `.gitignore` reads it, the file tree's marks and their toggle, and Claude Code's permission file kept to match beside the person's own rules."""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

from loom import person, quiltfile, variants
from loom.serve import Session

#: The rules loom writes whatever the list says.
LOOMS = [
    "Edit(/quilt.toml)",
    "Edit(/.loom/*.*)",
    "Edit(/.loom/library/**)",
    "Edit(/.loom/local/**)",
    "Edit(/.loom/cache/**)",
    "Edit(/.loom/records/**)",
]
DOC = "\\documentclass{article}\\begin{document}x\\end{document}\n"


def _quilt(tmp_path: Path, toml: str | None = None) -> Path:
    """A quilt with two drafts, a Markdown file and a notes folder, and `toml` as its `quilt.toml` where given."""
    q = tmp_path / "q"
    for rel, text in {
        "a.tex": DOC,
        "b/b.tex": DOC,
        "README.md": "# r\n",
        "notes/x.md": "x\n",
        "notes/y/z.md": "z\n",
    }.items():
        (q / rel).parent.mkdir(parents=True, exist_ok=True)
        (q / rel).write_text(text, encoding="utf-8")
    if toml is not None:
        (q / "quilt.toml").write_text(toml, encoding="utf-8")
    return q


def _listed(q: Path) -> list[str]:
    return sorted(
        p.relative_to(q).as_posix()
        for p in q.rglob("*")
        if p.is_file() and ".loom" not in p.parts and ".claude" not in p.parts
    )


def _claude(q: Path) -> list[str]:
    return list(json.loads((q / quiltfile.CLAUDE).read_text(encoding="utf-8"))["permissions"]["deny"])


def test_with_no_file_the_defaults_hold_and_a_value_loom_cannot_use_is_its_default_said_as_a_problem(
    tmp_path: Path,
) -> None:
    q = _quilt(tmp_path)
    assert quiltfile.read(q) == person.Read({**quiltfile.DEFAULTS, "variants": variants.DEFAULTS}, [])
    (q / "quilt.toml").write_text(
        '[tex]\nmain = "gone.tex"\nengine = "context"\n[agents]\ndeny = ["!x"]\n', encoding="utf-8"
    )
    read = quiltfile.read(q)
    assert read.settings == {**quiltfile.DEFAULTS, "variants": variants.DEFAULTS}
    assert [t for t, _ in read.problems] == ["tex", "tex", "agents"]
    assert read.problems[0][1].startswith("tex.engine is one of") and "lets agents back in" in read.problems[2][1]
    assert read.problems[1] == ("tex", "tex.main is no setting of the quilt's; ignored")


def test_the_library_s_prefix_is_a_key_of_quilt_toml_read_here_and_one_it_cannot_use_is_a_problem(
    tmp_path: Path,
) -> None:
    from loom.library import store

    q = _quilt(tmp_path, '[library]\nprefix = "rl"\n')
    assert store.prefix(q) == "rl" and quiltfile.read(q).settings["library"]["prefix"] == "rl"
    (q / "quilt.toml").write_text('[library]\nprefix = "r-l"\n', encoding="utf-8")
    assert store.prefix(q) == store.PREFIX
    assert quiltfile.read(q).problems == [("library", "library.prefix is letters and digits; ignored")]


def test_a_document_s_own_tex_program_line_overrides_the_quilt_s_engine(tmp_path: Path) -> None:
    q = _quilt(tmp_path, '[tex]\nengine = "lualatex"\n')
    assert quiltfile.engine(q, "a.tex") == "lualatex"
    (q / "a.tex").write_text("% !TEX TS-program = XeLaTeX\n" + DOC, encoding="utf-8")
    assert quiltfile.engine(q, "a.tex") == "xelatex" and quiltfile.program(q, "a.tex") == "xelatex"
    (q / "a.tex").write_text("%!TEX program = context\n" + DOC, encoding="utf-8")
    assert quiltfile.engine(q, "a.tex") == "lualatex"
    with pytest.raises(person.Refused, match="is one of"):
        quiltfile.save(q, {"tex": {"engine": "latex"}})


def test_a_change_keeps_the_person_s_comments_and_order_and_a_deny_list_over_lines(tmp_path: Path) -> None:
    toml = '# my quilt\n[agents]\n# keep them out of my notes\ndeny = [\n  "/notes/",  # mine\n]\n\n[tex]\nengine = "pdflatex"  # fastest\n'
    q = _quilt(tmp_path, toml)
    quiltfile.save(q, {"tex": {"engine": "xelatex"}, "agents": {"deny": ["/notes/", "*.bib", "*.bib"]}})
    assert (q / "quilt.toml").read_text(encoding="utf-8") == (
        '# my quilt\n[agents]\n# keep them out of my notes\ndeny = [\n  "/notes/",  # mine\n  "*.bib",\n]\n\n[tex]\nengine = "xelatex"  # fastest\n'
    )


def test_a_click_in_the_tree_edits_a_deny_list_over_lines_entry_by_entry_and_a_list_on_one_line_stays_so(
    tmp_path: Path,
) -> None:
    """Each entry's own comment survives: an entry added takes a line of its own, an entry removed takes only its line, and the last entry gains the comma it lacked; a list on one line stays on one line."""
    by_hand = '[agents]\ndeny = [\n    "/a.tex",  # the plain draft is mine\n    "*.md"     # and every Markdown file\n]  # by hand\n'
    q = _quilt(tmp_path, by_hand)
    files = _listed(q)
    quiltfile.toggle(q, "b", True, files)
    assert (q / "quilt.toml").read_text(encoding="utf-8") == (
        '[agents]\ndeny = [\n    "/a.tex",  # the plain draft is mine\n    "*.md",     # and every Markdown file\n    "/b/",\n]  # by hand\n'
    )
    quiltfile.toggle(q, "a.tex", False, files)
    assert (q / "quilt.toml").read_text(encoding="utf-8") == (
        '[agents]\ndeny = [\n    "*.md",     # and every Markdown file\n    "/b/",\n]  # by hand\n'
    )
    (q / "quilt.toml").write_text('[agents]\ndeny = ["/a.tex"]  # mine\n', encoding="utf-8")
    quiltfile.toggle(q, "b", True, files)
    assert (q / "quilt.toml").read_text(encoding="utf-8") == '[agents]\ndeny = ["/a.tex", "/b/"]  # mine\n'


@pytest.mark.parametrize(
    ("pattern", "hit", "missed"),
    [
        ("notes/", ["notes/x.md", "b/notes/k.md"], ["notes", "notesx/k.md"]),
        ("/notes/", ["notes/x.md"], ["b/notes/k.md"]),
        ("*.bib", ["refs.bib", "b/c/refs.bib"], ["refs.bibx"]),
        ("b/*.tex", ["b/b.tex"], ["b/c/b.tex", "c/b/b.tex"]),
        ("**/y", ["notes/y/z.md", "y"], ["notes/yy/z.md"]),
        ("\\*.md", ["*.md"], ["a.md"]),
    ],
)
def test_a_pattern_reads_as_gitignore_reads_it_from_the_quilt_s_top(
    pattern: str, hit: list[str], missed: list[str]
) -> None:
    p = quiltfile.compile_pattern(pattern)
    assert isinstance(p, quiltfile.Pattern)
    assert [r for r in hit if p.hits(r)] == hit and [r for r in missed if p.hits(r)] == []


def test_a_pattern_that_negates_or_leaves_the_quilt_is_refused_in_the_person_s_words(tmp_path: Path) -> None:
    for bad in ("!notes/", "../x", "/", "~/x"):
        assert isinstance(quiltfile.compile_pattern(bad), str), bad
    q = _quilt(tmp_path)
    with pytest.raises(person.Refused) as refused:
        quiltfile.save(q, {"agents": {"deny": ["/notes/", "../outside"]}})
    assert str(refused.value) == "../outside names no place in this quilt" and not (q / "quilt.toml").exists()


@pytest.mark.parametrize(
    ("pattern", "globs"),
    [
        ("research/", ["**/research/**"]),
        ("/research/", ["research/**"]),
        ("dev/eval", ["dev/eval", "dev/eval/**"]),
        ("*.tex", ["**/*.tex", "**/*.tex/**"]),
        ("/docs/*.md", ["docs/*.md", "docs/*.md/**"]),
        ("**/notes/", ["**/notes/**"]),
        ("a{b}", ["**/a\\{b\\}", "**/a\\{b\\}/**"]),
    ],
)
def test_a_scope_pattern_is_the_claude_code_globs_that_name_what_gitignore_reads_it_to(
    pattern: str, globs: list[str]
) -> None:
    p = quiltfile.compile_pattern(pattern, "scope")
    assert isinstance(p, quiltfile.Pattern) and quiltfile.globs(p) == globs
    # read back as globs, from the quilt's top, they name just the files the pattern does
    files = ["research/a.md", "x/research/b/c.md", "researchx/a.md", "dev/eval/run.py", "dev/eval", "dev/evalx", "a.tex", "b/c.tex", "b/c.tex/d", "docs/a.md", "docs/b/a.md", "notes/y.md", "a{b}", "q/a{b}/z"]  # fmt: skip
    read = [re.compile(quiltfile._glob(g)) for g in globs]
    assert [f for f in files if any(r.fullmatch(f) for r in read)] == [f for f in files if p.hits(f)]


def test_the_scope_is_a_list_of_patterns_as_the_deny_is_and_none_is_the_whole_quilt(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    assert quiltfile.read(q).settings["agents"]["scope"] == [] and quiltfile.scope(quiltfile.read(q)) == []
    quiltfile.save(q, {"agents": {"scope": ["research/", "/docs/", "research/"]}})
    assert quiltfile.read(q).settings["agents"]["scope"] == ["research/", "/docs/"]
    assert [p.text for p in quiltfile.scope(quiltfile.read(q))] == ["research/", "/docs/"]
    with pytest.raises(person.Refused) as refused:
        quiltfile.save(q, {"agents": {"scope": ["!docs/"]}})
    assert str(refused.value) == "!docs/ takes a pattern back, which this list cannot do: list only what it names"
    assert "Edit(/research/**)" not in _claude(q)  # the scope keeps agents from nothing


def test_the_folders_widgets_read_are_a_list_of_patterns_as_the_deny_is_and_none_is_read_by_default(
    tmp_path: Path,
) -> None:
    q = _quilt(tmp_path)
    assert quiltfile.read(q).settings["widgets"] == {"sites": [], "read": []}
    quiltfile.save(q, {"widgets": {"read": ["/data/pipeline/", "*.jsonl", "/data/pipeline/"]}})
    assert [p.text for p in quiltfile.reads(quiltfile.read(q))] == ["/data/pipeline/", "*.jsonl"]
    for bad in ("!data/x", "../x"):
        with pytest.raises(person.Refused):
            quiltfile.save(q, {"widgets": {"read": ["/data/", bad]}})
    assert quiltfile.read(q).settings["widgets"]["read"] == ["/data/pipeline/", "*.jsonl"]


def test_the_tree_s_marks_say_what_keeps_agents_out_and_a_click_toggles_a_folder_and_a_file(tmp_path: Path) -> None:
    q = _quilt(tmp_path, '[agents]\ndeny = ["*.md"]\n')
    files = _listed(q)
    marks = quiltfile.marks(q, files)
    assert marks["quilt.toml"] == {"by": "quilt.toml", "always": True, "own": False}
    assert marks["notes/x.md"] == {"by": "*.md", "always": False, "own": False} and "b" not in marks
    # a folder agents may write, holding what they may not, names what it holds
    assert marks["notes"] == {"by": "", "always": False, "own": True, "partial": ["x.md", "y/z.md"]}
    assert marks["notes/y"]["partial"] == ["z.md"]
    with pytest.raises(person.Refused, match=r"kept from agents by \*\.md"):
        quiltfile.toggle(q, "README.md", False, files)
    quiltfile.save(q, {"agents": {"deny": []}})
    quiltfile.toggle(q, "notes", True, files)
    marks = quiltfile.marks(q, files)
    assert marks["notes"]["own"] and marks["notes/y"] == {"by": "/notes/", "always": False, "own": False}
    assert quiltfile.read(q).settings["agents"]["deny"] == ["/notes/"]
    quiltfile.toggle(q, "a.tex", False, files)
    assert "Edit(/notes/**)" in _claude(q) and "Edit(/a.tex)" in _claude(q)
    quiltfile.toggle(q, "notes", True, files)
    assert quiltfile.read(q).settings["agents"]["deny"] == ["/a.tex"] and "Edit(/notes/**)" not in _claude(q)
    with pytest.raises(person.Refused):
        quiltfile.toggle(q, "quilt.toml", False, files)
    # a click on a folder holding a denied file keeps agents out of the folder whole, the file's own entry kept
    quiltfile.toggle(q, "notes/y/z.md", False, files)
    assert quiltfile.marks(q, files)["notes"]["partial"] == ["y/z.md"]
    quiltfile.toggle(q, "notes", True, files)
    assert quiltfile.read(q).settings["agents"]["deny"] == ["/a.tex", "/notes/y/z.md", "/notes/"]
    assert "partial" not in quiltfile.marks(q, files)["notes"]


def test_a_folder_with_no_file_listed_is_marked_and_toggled_as_any_other(tmp_path: Path) -> None:
    q = _quilt(tmp_path, '[agents]\ndeny = ["drafts/"]\n')
    listed, bare = _listed(q), ["drafts", "new", "new/drafts"]
    marks = quiltfile.marks(q, listed, bare)
    assert marks["drafts"] == {"by": "drafts/", "always": False, "own": False}  # its entry names another folder too
    assert marks["new"]["partial"] == ["drafts"]
    quiltfile.toggle(q, "new", True, listed, bare)
    assert quiltfile.marks(q, listed, bare)["new"] == {"by": "/new/", "always": False, "own": True}
    quiltfile.toggle(q, "new", True, listed, bare)
    assert quiltfile.read(q).settings["agents"]["deny"] == ["drafts/"]


def test_claude_code_s_file_denies_what_quilt_toml_does_and_keeps_the_person_s_own_rules(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    (q / ".claude").mkdir()
    mine = {"model": "opus", "permissions": {"allow": ["Bash(make)"], "deny": ["Edit(/notes/**)", "Bash(rm *)"]}}
    (q / quiltfile.CLAUDE).write_text(json.dumps(mine), encoding="utf-8")
    quiltfile.save(q, {"agents": {"deny": ["/notes/", "drafts", "*.bib"]}})
    data = json.loads((q / quiltfile.CLAUDE).read_text(encoding="utf-8"))
    assert data["model"] == "opus" and data["permissions"]["allow"] == ["Bash(make)"]
    assert data["permissions"]["deny"] == [
        "Edit(/notes/**)",
        "Bash(rm *)",
        *LOOMS,
        "Edit(/**/drafts)",
        "Edit(/**/drafts/**)",
        "Edit(/**/*.bib)",
        "Edit(/**/*.bib/**)",
    ]
    quiltfile.save(q, {"agents": {"deny": []}})
    assert _claude(q) == ["Edit(/notes/**)", "Bash(rm *)", *LOOMS]
    (q / quiltfile.CLAUDE).write_text("{not json", encoding="utf-8")
    _, said = quiltfile.save(q, {"agents": {"deny": ["/a.tex"]}})
    assert "does not read" in said and (q / quiltfile.CLAUDE).read_text(encoding="utf-8") == "{not json"


def test_every_record_loom_names_in_its_folder_is_kept_from_agents_and_their_own_folder_is_not(tmp_path: Path) -> None:
    """Each `.loom/...` path loom's source names is held to the rules as git reads them, so a record loom gains that they miss fails here."""
    source = Path(quiltfile.__file__).parent
    named = {
        m.strip("./")
        for f in source.rglob("*")
        if f.suffix in (".py", ".md", ".toml")
        for m in re.findall(r"""\.loom(?:/|["']\)? / ["'])([\w.-]+(?:/[\w.-]+)*)""", f.read_text(encoding="utf-8"))
    }
    assert {"comments.jsonl", "lean.jsonl", "roles.json", "local", "library/nodes"} <= named
    records = [f".loom/{n}" if Path(n).suffix else f".loom/{n}/x" for n in sorted(named) if n.split("/")[0] != "agents"]
    records += [".loom/.gitignore", ".loom/local/lock", ".loom/records/edits/log.jsonl"]
    theirs = [".loom/agents/note.md", ".loom/agents/s-1/scratch/a.b.py"]
    q = _quilt(tmp_path, '[agents]\ndeny = ["*.bib"]\n')
    subprocess.run(["git", "init", "-q", str(q)], check=True)
    (q / ".gitignore").write_text("".join(f"{r[5:-1]}\n" for r in LOOMS), encoding="utf-8")
    asked = ["git", "-C", str(q), "check-ignore", "--no-index", *records, *theirs]
    assert subprocess.run(asked, capture_output=True, text=True).stdout.splitlines() == records
    assert {quiltfile.keeps(q, q / r) for r in records} == {".loom/"}
    assert [quiltfile.keeps(q, q / r) for r in theirs] == [None, None]
    # the person's own list holds there too, and neither `..` nor a link there opens a record
    assert quiltfile.keeps(q, q / ".loom/agents/refs.bib") == "*.bib"
    (q / ".loom/agents").mkdir(parents=True)
    (q / ".loom/agents/out").symlink_to(q / ".loom")
    assert quiltfile.keeps(q, q / ".loom/agents/../comments.jsonl") == ".loom/"
    assert quiltfile.keeps(q, q / ".loom/agents/out/comments.jsonl") == ".loom/"


def test_serving_a_quilt_takes_out_the_rule_loom_wrote_over_its_whole_folder(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    old = ["Edit(/quilt.toml)", "Edit(/.loom/**)"]
    for at, said in ((quiltfile.CLAUDE, {"permissions": {"deny": ["Bash(rm *)", *old]}}), (quiltfile.RECORD, old)):
        (q / at).parent.mkdir()
        (q / at).write_text(json.dumps(said), encoding="utf-8")
    session = Session(q, poll=0.05)
    session.start()
    session.stop()
    assert _claude(q) == ["Bash(rm *)", *LOOMS]


def test_without_a_claude_folder_only_a_change_through_loom_makes_the_file(tmp_path: Path) -> None:
    q = _quilt(tmp_path, '[agents]\ndeny = ["/notes/"]\n')
    assert quiltfile.claude(q) == "" and not (q / ".claude").exists()
    quiltfile.save(q, {"tex": {"engine": "xelatex"}})
    assert _claude(q) == [*LOOMS, "Edit(/notes/**)"]


def test_the_file_the_quilt_opens_on_is_none_until_the_person_names_one_and_no_agent_may(tmp_path: Path) -> None:
    q = _quilt(tmp_path, "# ours\n[viewer] # what shows first\n")
    assert quiltfile.read(q).settings["viewer"] == {"open_on": ""}
    read, _ = quiltfile.save(q, {"viewer": {"open_on": "README.md"}})
    assert read == person.Read({**quiltfile.DEFAULTS, "viewer": {"open_on": "README.md"}, "variants": variants.DEFAULTS}, [])  # fmt: skip
    assert (
        quiltfile.path(q).read_text(encoding="utf-8") == '# ours\n[viewer] # what shows first\nopen_on = "README.md"\n'
    )
    assert quiltfile.save(q, {"viewer": {"open_on": ""}})[0].settings["viewer"] == {"open_on": ""}
    quiltfile.path(q).write_text("[viewer]\nopen_on = 3\n", encoding="utf-8")
    assert quiltfile.read(q).problems == [("viewer", "viewer.open_on is a string on one line; ignored")]
    assert quiltfile.keeps(q, quiltfile.path(q)) == "quilt.toml" and "Edit(/quilt.toml)" in _claude(q)


def test_codex_s_profile_reads_everything_writes_the_project_and_keeps_agents_from_what_quilt_toml_does(
    tmp_path: Path,
) -> None:
    q = _quilt(tmp_path, '# mine\n[agents]\ndeny = ["/drafting/", "*.bib", "notes/old.md"]\n')
    (q / "refs").mkdir()
    (q / "refs/a.bib").write_text("x", encoding="utf-8")
    (q / ".codex").mkdir()
    (q / quiltfile.CODEX).write_text('model = "mine"\n\n[mcp_servers.x]\ncommand = "x"\n', encoding="utf-8")
    assert quiltfile.codex(q) == ""
    text = (q / quiltfile.CODEX).read_text(encoding="utf-8")
    held = tomllib.loads(text)
    assert (
        held["default_permissions"] == "loom" and held["model"] == "mine" and held["mcp_servers"]["x"]["command"] == "x"
    )
    assert held["permissions"]["loom"]["filesystem"][":root"] == "read"
    assert held["permissions"]["loom"]["filesystem"][":workspace_roots"] == {".": "write", "quilt.toml": "read", ".loom": "read", ".loom/agents": "write", "drafting": "read", "notes/old.md": "read", "refs/a.bib": "read"}  # fmt: skip
    assert json.loads((q / quiltfile.CODEX_RECORD).read_text()) == text.split("\n\n")[0].splitlines()
    quiltfile.save(q, {"agents": {"clients": ["claude"]}})
    assert (q / quiltfile.CODEX).read_text(encoding="utf-8") == 'model = "mine"\n\n[mcp_servers.x]\ncommand = "x"\n'


def test_codex_s_config_is_left_where_it_fights_the_profile_or_loom_s_lines_were_edited(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    (q / ".codex").mkdir()
    (q / quiltfile.CODEX).write_text('sandbox_mode = "read-only"\n', encoding="utf-8")
    assert quiltfile.codex(q) == ".codex/config.toml sets sandbox_mode itself, so loom left it as it is"
    (q / quiltfile.CODEX).unlink()
    assert quiltfile.codex(q) == "" and quiltfile.CODEX_BEGIN in (q / quiltfile.CODEX).read_text()
    (q / quiltfile.CODEX).write_text((q / quiltfile.CODEX).read_text().replace('"loom"', '"mine"', 1))
    assert "edited" in quiltfile.held(q)
    assert quiltfile.why_not("agents", "clients", ["cursor"]) == 'is a list of "claude", "codex"'
