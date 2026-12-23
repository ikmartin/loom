"""Loom's modes as skills (`loom.modes`): each names only commands an agent may run and only blocks it defines, and placing them again brings up to date only what nobody edited, by `loom add-modes` and by the server's `/api/modes`."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import threading
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from loom import modes, quiltfile
from loom.cli import AGENT_COMMANDS, main
from loom.serve import Session, listen
from test_serve import _post

#: What v0.1's modes named that v0.2 has none of: its commands beyond the agent's, sessions, agent documents, annotation types.
V01_WORDS = (
    "loom ai",
    "session",
    "transcript",
    "agent document",
    "{type:",
    "loom annotate",
    "loom source",
    "loom downstream",
)


@pytest.mark.parametrize("name", modes.NAMES)
def test_each_mode_is_a_skill_naming_only_what_v02_has(name: str) -> None:
    text = modes.skill(name)
    front, body = text.split("---\n")[1:3]
    lines = front.splitlines()
    assert re.fullmatch(r"# loom wrote this skill \([0-9a-f]{12}\); .*", lines[0])
    assert lines[1] == f"name: loom-{name}" and lines[2].startswith("description: ") and len(lines) == 4
    described = json.loads(lines[2].removeprefix("description: "))  # a double-quoted YAML string
    when = json.loads(lines[3].removeprefix("when_to_use: "))
    # Claude Code matches a request against both, joined, so a mode starts on its name and never on what it does
    assert len(described) > 80 and len(described + when) < 1536 and "Named as" in described
    assert when.startswith("Start it only when the person names it") and f"/loom-{name};" in when
    named = set(re.findall(r"\bloom ([a-z][a-z-]*)", body))
    assert named and named <= {c.split()[0] for c in AGENT_COMMANDS} <= set(main.commands)
    assert not [word for word in V01_WORDS if word in text.lower()]
    assert "keep" in text and "no command does any of" in text  # a person's act appears only as one the agent cannot do
    assert "`loom here` says what they have open" in text  # where the person points, without asking


def test_the_orientation_is_short_names_only_the_agent_s_commands_and_is_kept_once_edited(tmp_path: Path) -> None:
    text = modes.orientation()
    named = set(re.findall(r"`loom ([a-z][a-z-]*(?: [a-z]+)?)", text))  # a command, as code
    assert named == set(AGENT_COMMANDS) - {"mcp"} and len(text.splitlines()) <= 23 and len(text.split()) <= 760
    assert (
        "Their reply asking a change is answered by a revision, `--redoes ID`" in text
        and "--redoes ID`, which stands in its place" in modes.skill("tasks")
    )
    # when an agent may resolve a comment filed for agents, as the modes say it too
    for told in (text, modes.skill("review")):
        assert all(x in told.lower() for x in ("--for agents", "in doubt it is theirs", "only once its finding no longer holds", "once the person keeps it" if told is text else "has that suggestion kept", "if they discard it" if told is text else "if it was discarded, pass"))  # fmt: skip
    assert (
        "keep" in text.lower() and "no command does them" in text
    )  # a person's act appears only as one the agent cannot do
    placed = tmp_path / modes.ORIENTATION
    assert modes.place(tmp_path)["claude"]["orientation"] == "placed" and placed.read_text() == text
    assert not (tmp_path / "CLAUDE.md").exists()
    assert (
        "`[agents] deny`" in text and "`quilt.toml`" in text
    )  # where an agent may not write, pointed to rather than listed
    assert "Working files go in your own folder in `.loom/agents/`" in text
    assert "but your working files, in `.loom/agents/`" in modes.skill("review")
    assert "Edit(/quilt.toml)" in (tmp_path / ".claude/settings.json").read_text()  # Claude Code holds it to that too
    placed.write_text(text.replace("plain text", "plain text, mostly"))
    assert modes.place(tmp_path)["claude"]["orientation"] == "kept" and "mostly" in placed.read_text()
    assert placed.with_name("loom.md.new").read_text() == text


def test_every_block_a_mode_names_is_defined_and_every_block_is_some_mode_s() -> None:
    catalogue = set(re.findall(r"^- \[([a-z-]+)\]", (modes.ASSETS / "blocks.md").read_text(), re.M))
    placed = {b for name in modes.NAMES for b in re.findall(r"^- \[([a-z-]+)\]", modes.skill(name), re.M)}
    assert placed == catalogue
    assert "formalize" in modes.NAMES


def test_placing_again_updates_what_loom_wrote_and_keeps_what_the_person_edited(tmp_path: Path) -> None:
    assert {s for done in modes.place(tmp_path).values() for s in done.values()} == {"placed"}
    assert {s for done in modes.place(tmp_path).values() for s in done.values()} == {"unchanged"}
    skills = tmp_path / modes.SKILLS
    edited, old, gone = skills / "loom-flow" / "SKILL.md", skills / "loom-quick" / "SKILL.md", skills / "loom-draft"
    edited.write_text(edited.read_text().replace("same mathematics", "same mathematics, in my words"))
    earlier = "---\nname: loom-quick\n---\nAn older text.\n"  # as an earlier loom wrote it, its digest in place
    digest = modes._digest(earlier)
    old.write_text(
        earlier.replace("---\n", f"---\n# loom wrote this skill ({digest}); once you edit it, loom leaves it\n", 1)
    )
    for f in gone.iterdir():
        f.unlink()
    gone.rmdir()
    done = modes.place(tmp_path)["claude"]
    assert (done["flow"], done["quick"], done["draft"], done["referee"]) == ("kept", "updated", "placed", "unchanged")
    assert "in my words" in edited.read_text() and edited.with_name("SKILL.md.new").read_text() == modes.skill("flow")
    assert old.read_text() == modes.skill("quick")


def test_loom_add_modes_says_what_it_placed_and_what_it_kept(tmp_path: Path) -> None:
    done = CliRunner().invoke(main, ["add-modes", str(tmp_path)])
    assert done.exit_code == 0 and done.stdout == (
        "loom's 11 modes are skills in .claude/skills, its orientation .claude/rules/loom.md:\n"
        "  placed  referee, review, simplify, flow, audit, question, quick, draft, formalize, ingest, tasks, orientation\n"
        "For Codex, the modes are skills in .agents/skills, its orientation .agents/skills/loom/SKILL.md, and loom's lines in AGENTS.md send every session there:\n"
        "  placed  referee, review, simplify, flow, audit, question, quick, draft, formalize, ingest, tasks, orientation\n"
    )
    flow = tmp_path / modes.SKILLS / "loom-flow" / "SKILL.md"
    flow.write_text("Mine.\n")
    done = CliRunner().invoke(main, ["add-modes", str(tmp_path)])
    assert done.stdout == (
        "loom's 11 modes are skills in .claude/skills, its orientation .claude/rules/loom.md; 1 you edited is kept, loom's text beside each with .new added:\n"
        "  up to date   referee, review, simplify, audit, question, quick, draft, formalize, ingest, tasks, orientation\n"
        "  yours, kept  flow\n"
        "For Codex, the modes are skills in .agents/skills, its orientation .agents/skills/loom/SKILL.md, and loom's lines in AGENTS.md send every session there:\n"
        "  up to date  referee, review, simplify, flow, audit, question, quick, draft, formalize, ingest, tasks, orientation\n"
    )


def test_the_viewer_places_the_modes_through_the_server_and_a_command_cannot(tmp_path: Path) -> None:
    session = Session(tmp_path, look=0.05)
    session.start()
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert _post(port, "/api/modes", b"{}", f"http://127.0.0.1:{port}", site=None)[0] == 403
        assert not (tmp_path / ".claude").exists()
        status, body = _post(port, "/api/modes", b"{}", f"http://127.0.0.1:{port}")
        assert status == 200 and json.loads(body) == {
            "modes": dict.fromkeys(["claude", "codex"], dict.fromkeys([*modes.NAMES, "orientation"], "placed"))
        }
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


def test_codex_gets_the_modes_its_orientation_and_a_block_in_agents_md_and_unticking_it_takes_back_only_loom_s(
    tmp_path: Path,
) -> None:
    mine = "# Ours\r\n\nNo tabs.\r\n"
    (tmp_path / "AGENTS.md").write_bytes(mine.encode())
    (tmp_path / modes.CODEX_SKILLS / "ours").mkdir(parents=True)
    (tmp_path / modes.CODEX_SKILLS / "ours" / "SKILL.md").write_text("---\nname: ours\n---\n")
    quiltfile.save(tmp_path, {"agents": {"deny": ["/drafting/"]}})
    assert modes.place(tmp_path)["codex"]["orientation"] == "placed"
    quick = (tmp_path / modes.CODEX_SKILLS / "loom-quick" / "SKILL.md").read_text()
    assert quick == modes.skill("quick", client="codex") and "when_to_use" not in quick and "as $loom-quick;" in quick
    oriented = (tmp_path / modes.CODEX_ORIENTATION).read_text()
    assert (
        "Codex refuses those writes by loom's profile in `.codex/config.toml`" in oriented
        and "`CODEX_THREAD_ID`" in oriented
    )
    agents = (tmp_path / "AGENTS.md").read_bytes().decode()
    assert (
        agents.startswith(mine) and agents.count("loom's lines end") == 1
    )  # the person's bytes, CRLF and all, then loom's block
    assert "rules, not advice" in agents and "`/drafting/`" in agents and "`.agents/skills/loom/SKILL.md`" in agents
    assert '"drafting" = "read"' in (tmp_path / quiltfile.CODEX).read_text()
    quiltfile.save(tmp_path, {"agents": {"deny": ["/drafting/", "*.bib"]}})
    assert modes.orient(tmp_path)["codex"] == "unchanged" and "`*.bib`" in (tmp_path / "AGENTS.md").read_text()
    quiltfile.save(tmp_path, {"agents": {"clients": ["claude"]}})
    assert modes.orient(tmp_path) == {"claude": "unchanged", "codex": "taken back"}
    assert (tmp_path / "AGENTS.md").read_bytes() == mine.encode() and not (tmp_path / quiltfile.CODEX).exists()
    assert sorted(p.name for p in (tmp_path / modes.CODEX_SKILLS).iterdir()) == ["ours"]  # the person's skill stays


def test_an_edited_block_in_agents_md_is_kept_and_a_file_loom_made_goes_with_its_block(tmp_path: Path) -> None:
    modes.place(tmp_path)
    agents = tmp_path / "AGENTS.md"
    assert agents.read_text() == modes.block(tmp_path)
    quiltfile.save(tmp_path, {"agents": {"clients": ["claude"]}})
    modes.orient(tmp_path)
    assert not agents.exists() and not (tmp_path / ".agents").exists()
    quiltfile.save(tmp_path, {"agents": {"clients": ["claude", "codex"]}})
    assert modes.orient(tmp_path)["codex"] == "placed" and agents.exists()
    agents.write_text(agents.read_text().replace("rules, not advice", "rules, mine"))
    quiltfile.save(tmp_path, {"agents": {"deny": ["/x/"]}})
    assert (
        modes.orient(tmp_path)["codex"] == "kept"
        and "rules, mine" in agents.read_text()
        and "/x/" not in agents.read_text()
    )


def test_the_server_places_codex_s_files_as_it_starts_where_loom_placed_claude_code_s(tmp_path: Path) -> None:
    quiltfile.save(tmp_path, {"agents": {"clients": ["claude"]}})
    modes.place(tmp_path)
    quiltfile.save(tmp_path, {"agents": {"clients": ["claude", "codex"]}})
    session = Session(tmp_path, look=0.05)
    session.start()
    session.stop()
    assert (
        (tmp_path / modes.CODEX_ORIENTATION).exists()
        and (tmp_path / "AGENTS.md").exists()
        and (tmp_path / quiltfile.CODEX).exists()
    )


def test_a_scope_binds_claude_code_s_rule_codex_s_block_and_the_orientation_to_its_files_and_none_changes_nothing(
    tmp_path: Path,
) -> None:
    plain, q = tmp_path / "plain", tmp_path / "q"
    for at in (plain, q):
        at.mkdir()
        modes.place(at)
    unscoped = {f: (plain / f).read_bytes() for f in (modes.ORIENTATION, modes.CODEX_ORIENTATION, Path("AGENTS.md"))}
    assert unscoped[modes.ORIENTATION].startswith(b"<!-- loom wrote this file (")
    assert not [f for f, text in unscoped.items() if b"plain repository" in text or b"{scope}" in text]
    quiltfile.save(plain, {"agents": {"scope": []}})  # an empty scope is the whole quilt, as none is
    assert set(modes.orient(plain).values()) == {"unchanged"}
    quiltfile.save(q, {"agents": {"scope": ["research/", "/docs/"]}})
    assert modes.orient(q) == {"claude": "updated", "codex": "updated"}
    rule = (q / modes.ORIENTATION).read_text()
    lines = rule.splitlines()
    # Claude Code's documented front matter, first in the file: a YAML list of globs under `paths`
    assert lines[:5] == ["---", "paths:", '  - "**/research/**"', '  - "docs/**"', "---"]
    assert lines[5].startswith("<!-- loom wrote this file (") and lines[6] == "# This folder is a loom quilt"
    told = "Loom's rules bind work on the files under `research/`, `/docs/` (patterns as in `.gitignore`), which are the person's text. Elsewhere this folder is a plain repository"  # fmt: skip
    assert told in rule and told in (q / modes.CODEX_ORIENTATION).read_text()
    agents = (q / "AGENTS.md").read_text()
    assert "- Loom's rules bind work on the files under `research/`, `/docs/` (patterns as in `.gitignore`), the person's text; elsewhere this folder is a plain repository" in agents  # fmt: skip
    # loom knows its own scoped rule, so it brings it up to date rather than writing one beside it
    assert set(modes.orient(q).values()) == {"unchanged"}
    quiltfile.save(q, {"agents": {"scope": ["research/", "/docs/", "learning/"]}})
    assert modes.orient(q)["claude"] == "updated" and '  - "**/learning/**"' in (q / modes.ORIENTATION).read_text()
    quiltfile.save(q, {"agents": {"scope": []}})
    assert modes.orient(q) == {"claude": "updated", "codex": "updated"}
    assert {f: (q / f).read_bytes() for f in unscoped} == unscoped and not list(q.rglob("*.new"))
    quiltfile.save(q, {"agents": {"scope": ["docs/"]}})
    modes.orient(q)
    (q / modes.ORIENTATION).write_text((q / modes.ORIENTATION).read_text() + "Mine.\n")
    quiltfile.save(q, {"agents": {"scope": []}})
    assert modes.orient(q)["claude"] == "kept" and (q / modes.ORIENTATION).with_name("loom.md.new").exists()
    # read on request, the orientation is a skill, scoped in its words alone
    quiltfile.save(plain, {"agents": {"scope": ["docs/"], "orientation": "request"}})
    modes.orient(plain)
    asked = (plain / modes.ON_REQUEST).read_text()
    assert "paths:" not in asked and "files under `docs/`" in asked
    said = CliRunner().invoke(main, ["status", str(plain)]).stdout
    assert "Scope: loom's rules bind work on the files under docs/; elsewhere the quilt is a plain repository" in said


def test_loom_status_says_per_client_what_it_enforces_and_what_rests_on_the_agent(tmp_path: Path) -> None:
    quiltfile.save(tmp_path, {"agents": {"deny": ["*.bib"], "clients": ["codex"]}})
    said = CliRunner().invoke(main, ["status", str(tmp_path)]).stdout
    assert said.startswith("Claude Code: not ticked, so loom writes nothing for it; every rule rests on the agent\nCodex: orientation and modes not placed yet (loom add-modes)\n")  # fmt: skip
    assert "only once you trust this project" in said and "CODEX_THREAD_ID" in said and "--sandbox" in said
    assert "that *.bib names" in said
    assert said.endswith("Scope: loom's rules bind work on every file of the quilt\n")


def test_the_server_brings_what_an_older_loom_placed_up_to_date_and_keeps_what_the_person_edited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    quilt, old = tmp_path / "q", tmp_path / "old" / "assets"
    quilt.mkdir()
    shutil.copytree(modes.ASSETS.parent, old)
    for name in ("orientation.md", "modes/quick.md", "modes/flow.md"):
        (old / name).write_text((old / name).read_text() + "\nAn older line.\n")
    current = quiltfile.codex_rules
    with monkeypatch.context() as older:  # what an older loom wrote: its templates, its block, its profile
        older.setattr(modes, "ASSETS", old / "modes")
        older.setattr(modes, "_HELD", {k: v + " An older line." for k, v in modes._HELD.items()})
        older.setattr(
            quiltfile, "codex_rules", lambda q, d: [*current(q, d)[:-1], "# an older line", quiltfile.CODEX_END]
        )
        modes.place(quilt)
    placed = [modes.ORIENTATION, modes.CODEX_ORIENTATION, Path(modes.AGENTS), quiltfile.CODEX]
    placed += [modes._skills(c) / f"loom-{n}" / "SKILL.md" for c in ("claude", "codex") for n in ("quick", "flow")]
    assert all("n older line" in (quilt / p).read_text() for p in placed)
    edited = quilt / modes.SKILLS / "loom-flow" / "SKILL.md"
    edited.write_text(edited.read_text().replace("An older line.", "My line."))
    session = Session(quilt, look=0.05)
    session.start()
    session.stop()
    assert [p for p in placed if "n older line" in (quilt / p).read_text()] == []
    assert (quilt / modes.ORIENTATION).read_text() == modes.orientation(quilt)
    assert (quilt / modes.CODEX_SKILLS / "loom-quick" / "SKILL.md").read_text() == modes.skill("quick", client="codex")
    assert modes.block(quilt) in (quilt / modes.AGENTS).read_text()
    assert "My line." in edited.read_text() and edited.with_name("SKILL.md.new").read_text() == modes.skill("flow")


def _faults(text: str) -> list[str]:
    """Each `loom …` example in `text`, as code, that names a command or an option loom's command tree lacks, or a choice an option refuses."""
    out = []
    for example in re.findall(r"`(loom [^`]*)`", text):
        command: click.Command = main
        words = shlex.split(example)[1:]
        while words:
            word = words.pop(0)
            if isinstance(command, click.Group) and not word.startswith("-"):
                if word not in command.commands:
                    out.append(f"{example}: no command {word}")
                    break
                command = command.commands[word]
                continue
            if not word.startswith("-"):
                continue  # an argument, or a placeholder for one
            flag, _, given = word.partition("=")
            option = next((p for p in command.params if isinstance(p, click.Option) and flag in p.opts + p.secondary_opts), None)  # fmt: skip
            if option is None:
                out.append(f"{example}: no option {flag}")
                break
            value = given or (words.pop(0) if not option.is_flag and words and not words[0].startswith("-") else "")
            if isinstance(option.type, click.Choice) and value.islower() and value not in option.type.choices:
                out.append(f"{example}: {flag} takes no {value}")
    return out


def test_every_loom_example_in_the_orientation_the_modes_and_agents_md_is_a_command_loom_has(tmp_path: Path) -> None:
    quiltfile.save(tmp_path, {"agents": {"deny": ["/drafting/"]}})
    texts = [modes.ASSETS.parent / "orientation.md", *sorted(modes.ASSETS.glob("*.md"))]
    said = {p.name: p.read_text(encoding="utf-8") for p in texts} | {"AGENTS.md": modes.block(tmp_path)}
    assert sum(len(re.findall(r"`loom ", t)) for t in said.values()) > 30
    assert {n: f for n, t in said.items() if (f := _faults(t))} == {}
    stale = "`loom comment WHAT --with 'x'` `loom ai` `loom comments --for persons` `loom tasks done ID --says='x'`"
    assert _faults(stale) == [
        "loom comment WHAT --with 'x': no option --with",
        "loom ai: no command ai",
        "loom comments --for persons: --for takes no persons",
    ]
