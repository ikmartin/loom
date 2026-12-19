"""Who gets loom's orientation (`loom.roles`, `loom.modes`): a tick changes the one line of a role's file it needs and a second puts the file back byte for byte, whatever its layout; a file loom cannot read for certain is listed and never written; a change of the choice takes back only what loom wrote; and the orientation is a rule or a skill, never both as loom wrote them."""

from __future__ import annotations

import json
import shutil
import threading
from pathlib import Path

import pytest
from click.testing import CliRunner

from loom import door, modes, quiltfile, roles
from loom.cli import main
from loom.serve import Session, listen, quilted
from test_serve import _get, _post

ROLE = roles.AGENTS / "reader.md"
#: A role's front matter, less its name, by the choice: each with the line a click on it leaves ('' for none) and the line it stood as.
SHAPES = {
    "except": [
        ("model: haiku", "", "omitClaudeMd: true"),
        ("description: Use when: x. Say: y\nmodel: haiku  # quick", "", "omitClaudeMd: true"),
        ("omitClaudeMd:   false   # I want mine\nmodel: haiku", "omitClaudeMd:   false   # I want mine", "omitClaudeMd: true"),
        ("omitClaudeMd : 'false'", "omitClaudeMd : 'false'", "omitClaudeMd: true"),
    ],
    "request": [
        ("model: haiku", "", "skills: [loom]"),
        ("skills: [a, 'b:c' ,]   # mine\nmodel: haiku", "skills: [a, 'b:c' ,]   # mine", "skills: [a, 'b:c', loom ,]   # mine"),
        ("skills: [ ]", "skills: [ ]", "skills: [ loom]"),
        ("skills: [ ] # none yet", "skills: [ ] # none yet", "skills: [ loom] # none yet"),
        ("skills:  a,b # mine", "skills:  a,b # mine", "skills:  a,b, loom # mine"),
        ("skills: # mine\n  # these\n   -  a\n\n   -  \"b\" # second\n# done\nmodel: haiku", "", "   -  loom"),
        ("skills:\n- a\nmodel: haiku", "", "- loom"),
        ("skills:\nmodel: haiku", "", "  - loom"),
        ("description: |\n  skills: [x]\n  - y\ntools: [Read,\n  Bash]", "", "skills: [loom]"),
    ],
}  # fmt: skip
#: Front matter loom cannot read for certain, whichever the choice, with a word of why.
UNREAD = [
    ("No front matter.\n", "settings"),
    ("\n---\nname: r\n---\n", "settings"),
    ("---\nname: r\n", "settings"),
    ("---\ndescription: nameless\n---\n", "no name"),
    ("---\nname: r\n---\n", "no description"),
    ('---\nname: r\ndescription: ""  # none\nmodel: a\n---\n', "no description"),
    ("---\nname: r\ndescription: one --- two\n---\n", "---"),
    ("---\nname: r\nmodel: a\nmodel: b\n---\n", "twice"),
    ('---\nname: r\ndescription: "open\nmodel: x\n  closed"\n---\n', "quotation"),
    ("---\nname: r\n{model: x}\n---\n", "{model: x}"),
    ("---\nname: r\n\tmodel: x\n---\n", "model: x"),
]
#: And front matter one choice alone cannot read.
UNREAD_FOR = [
    ("except", "omitClaudeMd: yes"),
    ("except", "omitClaudeMd: true # mine"),
    ("except", "omitClaudeMd:\n  true"),
    ("request", "skills: [a,\n  b]"),
    ("request", "skills: &all [a]"),
    ("request", 'skills: "a"'),
    ("request", 'skills: "a, loom"'),
    ("request", "skills: a b"),
    ("request", "skills: [loom, a, loom]"),
    ("request", "skills:\n  - loom\n  - loom"),
    ("request", "skills:\n  - a\n    - b"),
    ("request", "skills:\n  - a: b"),
]


def _quilt(tmp_path: Path, choice: str, front: str = "model: haiku") -> Path:
    """A quilt with loom's orientation placed under `choice` and one role, `front` its front matter after its name and, where it gives none, a description."""
    front = front if "description:" in front else f"description: Reads.\n{front}"
    (tmp_path / ROLE).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / ROLE).write_bytes(f"---\nname: reader\n{front}\n---\n\nYou read.\n".encode())
    _choose(tmp_path, choice)
    modes.place(tmp_path)
    return tmp_path


def _choose(quilt: Path, choice: str) -> None:
    quiltfile.save(quilt, {"agents": {"orientation": choice}})
    modes.orient(quilt)
    roles.back(quilt)


def _tick(quilt: Path, on: bool) -> None:
    roles.tick(quilt, ROLE.as_posix(), door.digest((quilt / ROLE).read_bytes()), on)


@pytest.mark.parametrize("how", ["LF", "CRLF", "BOM", "no last newline"])
@pytest.mark.parametrize(("choice", "shape"), [(c, s) for c, shapes in SHAPES.items() for s in shapes])
def test_a_tick_changes_one_line_and_another_puts_the_file_back_byte_for_byte(tmp_path: Path, choice: str, shape: tuple[str, str, str], how: str) -> None:  # fmt: skip
    front, was, now = shape
    q = _quilt(tmp_path, choice, front)
    data = (q / ROLE).read_bytes()
    data = {"CRLF": data.replace(b"\n", b"\r\n"), "BOM": b"\xef\xbb\xbf" + data, "no last newline": data[:-1]}.get(how, data)  # fmt: skip
    (q / ROLE).write_bytes(data)
    (role,) = roles.listed(q)
    start = choice == "except"  # each role starts with it unless left out, or only where ticked
    assert (role["name"], role["on"], role["line"], role["click"], role["why"]) == ("reader", start, was, now, "")
    _tick(q, not start)
    eol = b"\r\n" if how == "CRLF" else b"\n"
    before, after = data.split(eol), (q / ROLE).read_bytes().split(eol)
    if was:
        assert after == [now.encode() if line == was.encode() else line for line in before]
    else:
        at = next(i for i, line in enumerate(after) if line == now.encode())
        assert after[:at] + after[at + 1 :] == before
    (role,) = roles.listed(q)
    assert (role["on"], role["line"], role["click"], role["stale"]) == (not start, now, was, "")
    _tick(q, not start)  # ticked already: nothing to write
    assert (q / ROLE).read_bytes().split(eol) == after
    _tick(q, start)
    assert (q / ROLE).read_bytes() == data
    _tick(q, not start)
    _choose(q, "every")
    assert (q / ROLE).read_bytes() == data  # and so does a change of the choice


@pytest.mark.parametrize(("text", "word"), UNREAD)
def test_a_file_loom_cannot_read_is_listed_with_why_and_never_written(tmp_path: Path, text: str, word: str) -> None:
    for choice in roles.KEYS:
        q = _quilt(tmp_path, choice)
        (q / ROLE).write_text(text)
        (role,) = roles.listed(q)
        assert word in role["why"] and role["name"] == "reader" and "on" not in role
        with pytest.raises(door.Refused):
            _tick(q, choice == "request")
        _choose(q, "every")
        assert (q / ROLE).read_text() == text


@pytest.mark.parametrize(("choice", "front"), UNREAD_FOR)
def test_a_line_loom_cannot_read_for_certain_is_left_too(tmp_path: Path, choice: str, front: str) -> None:
    q = _quilt(tmp_path, choice, front)
    data = (q / ROLE).read_bytes()
    assert roles.listed(q)[0]["why"]
    for on in (True, False):
        with pytest.raises(door.Refused):
            _tick(q, on)
    assert (q / ROLE).read_bytes() == data


def test_a_role_that_is_a_link_out_of_the_quilt_or_no_utf8_is_listed_and_left(tmp_path: Path) -> None:
    q, out = _quilt(tmp_path / "q", "except"), tmp_path / "mine.md"
    (q / ROLE).rename(out)
    (q / ROLE).symlink_to(out)
    (q / roles.AGENTS / "deep").mkdir()
    (q / roles.AGENTS / "deep" / "latin.md").write_bytes(b"---\nname: caf\xe9\n---\n")
    assert [("link" in r["why"], "UTF-8" in r["why"]) for r in roles.listed(q)] == [(False, True), (True, False)]
    data = out.read_bytes()
    with pytest.raises(door.Refused):
        _tick(q, False)
    assert out.read_bytes() == data


def test_a_change_of_the_choice_takes_back_only_what_loom_wrote(tmp_path: Path) -> None:
    # the person's own lines stay and show as they are
    q = _quilt(tmp_path, "except", "omitClaudeMd: true\nskills: [loom]")
    data = (q / ROLE).read_bytes()
    assert roles.listed(q)[0]["on"] is False
    _choose(q, "request")
    assert roles.listed(q)[0]["on"] is True
    _choose(q, "every")
    assert (q / ROLE).read_bytes() == data and not (q / roles.RECORD).exists()
    # a list the person went on editing loses loom's word alone
    q = _quilt(tmp_path, "request", "skills: [a]")
    _tick(q, True)
    (q / ROLE).write_text((q / ROLE).read_text().replace("[a, loom]", "[b, loom, c]  # mine"))
    _choose(q, "except")
    assert "\nskills: [b, c]  # mine\n" in (q / ROLE).read_text()
    # a line they rewrote is theirs
    _tick(q, False)
    (q / ROLE).write_text((q / ROLE).read_text().replace("omitClaudeMd: true", 'omitClaudeMd: "true"'))
    _choose(q, "every")
    assert '\nomitClaudeMd: "true"\n' in (q / ROLE).read_text()


def test_loom_knows_its_lines_in_a_clone_and_after_edits_elsewhere_in_the_file(tmp_path: Path) -> None:
    q = _quilt(tmp_path / "q", "except", "omitClaudeMd: false # why\nmodel: haiku")
    _tick(q, False)
    shutil.copytree(q, tmp_path / "clone", ignore=shutil.ignore_patterns("local"))  # what git carries
    clone = tmp_path / "clone"
    (clone / ROLE).write_text((clone / ROLE).read_text().replace("model: haiku", "color: red\nmodel: opus") + "More.\n")
    _choose(clone, "every")
    assert (clone / ROLE).read_text() == "---\nname: reader\ndescription: Reads.\nomitClaudeMd: false # why\ncolor: red\nmodel: opus\n---\n\nYou read.\nMore.\n"  # fmt: skip


def test_a_switch_stands_when_the_same_choice_is_made_again_or_the_variants_change(tmp_path: Path) -> None:
    for choice, on in (("except", False), ("request", True)):
        q = _quilt(tmp_path, choice)
        _tick(q, on)
        data = (q / ROLE).read_bytes()
        _choose(q, choice)
        assert (q / ROLE).read_bytes() == data and roles.listed(q)[0]["on"] is on
        _choose(q, "every")


def test_a_line_loom_could_not_take_back_is_said_and_goes_with_the_next_choice(tmp_path: Path) -> None:
    q = _quilt(tmp_path, "except")
    data = (q / ROLE).read_bytes()
    _tick(q, False)
    (q / ROLE).chmod(0o444)
    _choose(q, "every")
    assert roles.listed(q)[0]["stale"] == "omitClaudeMd: true"
    (q / ROLE).chmod(0o644)
    _choose(q, "every")
    assert roles.listed(q)[0]["stale"] == "" and (q / ROLE).read_bytes() == data


def test_a_role_loom_cannot_read_keeps_its_line_and_is_said_to_opt_out_whatever_the_choice(tmp_path: Path) -> None:
    line = "omitClaudeMd: true"
    # a comment of theirs after it, a key twice, the description gone
    for was, turn in ((line, f"{line} # I agree"), (line, f"{line}\nmodel: b"), ("description: Reads.\n", "")):
        q = _quilt(tmp_path, "except")
        _tick(q, False)
        data = (q / ROLE).read_text().replace(was, turn)
        (q / ROLE).write_text(data)
        for choice in ("every", "every", "request", "every"):
            _choose(q, choice)
            (role,) = roles.listed(q)
            assert role["why"] and role["line"] == line and role["out"] and (q / ROLE).read_text() == data
        (q / roles.RECORD).unlink()
    # a line of the person's own, and a file of whom nothing says so
    for front, out in (("omitClaudeMd: yes", True), ("model: a\nmodel: b", False)):
        q = _quilt(tmp_path, "every", front)
        (role,) = roles.listed(q)
        assert role["why"] and (role["line"], role["out"]) == ("", out)


def test_a_comment_the_person_wrote_beside_loom_in_their_skills_stays(tmp_path: Path) -> None:
    for front, left in (
        ("skills: [loom]  # for drafts", "skills: []  # for drafts"),
        ("skills: loom # for drafts", "skills:  # for drafts"),
        ("skills:\n  - a\n  - loom # for drafts", "skills:\n  - a\n  # for drafts"),
    ):
        q = _quilt(tmp_path, "request", front)
        _tick(q, False)
        assert f"\n{left}\n---" in (q / ROLE).read_text() and roles.listed(q)[0]["on"] is False
    q = _quilt(tmp_path, "request")
    _tick(q, True)
    (q / ROLE).write_text((q / ROLE).read_text().replace("skills: [loom]", "skills: [loom] # for drafts"))
    _choose(q, "every")
    assert "\nskills: [] # for drafts\n" in (q / ROLE).read_text()


@pytest.mark.parametrize(
    ("front", "mute"),
    [("model: a", False), ("tools: Read, Grep", True), ("tools: Read, Skill", False), ("tools: [Read, Skill(loom)]", False), ("tools:\n  - Read # not Skill", True), ("tools:", True), ('tools: "*"', False), ("tools: Bash(git *)", True), ("tools: &t [Read]", False), ("disallowedTools: [Bash, Skill]", True), ("tools: Skill\ndisallowedTools: Skill", True), ("disallowedTools: Bash", False)],
)  # fmt: skip
def test_a_role_whose_tools_leave_out_skill_is_known(tmp_path: Path, front: str, mute: bool) -> None:
    assert roles.listed(_quilt(tmp_path, "request", front))[0]["mute"] is mute


def test_a_readme_a_folder_and_emacs_s_lock_are_passed_over(tmp_path: Path) -> None:
    q = _quilt(tmp_path, "except")
    (q / roles.AGENTS / "README.md").write_text("My roles.\n")
    (q / roles.AGENTS / "old.md").mkdir()
    (q / roles.AGENTS / ".#reader.md").symlink_to("me@here.1")
    assert [r["name"] for r in roles.listed(q)] == ["reader"]


def test_a_record_that_does_not_read_is_kept_and_nothing_is_changed_by_it(tmp_path: Path) -> None:
    q = _quilt(tmp_path, "except")
    for name in ("b", "a"):
        (q / roles.AGENTS / f"{name}.md").write_text(f"---\nname: {name}\ndescription: d\n---\n")
        rel = f"{roles.AGENTS}/{name}.md"
        roles.tick(q, rel, door.digest((q / rel).read_bytes()), False)
    lines = (q / roles.RECORD).read_text().splitlines()
    assert len(lines) == 4 and "/a.md" in lines[1] and "/b.md" in lines[2]  # a role to a line, in order
    torn = "<<<<<<< HEAD\n" + (q / roles.RECORD).read_text()
    (q / roles.RECORD).write_text(torn)
    was = {p: p.read_bytes() for p in (q / roles.AGENTS).iterdir()}
    with pytest.raises(door.Refused, match="roles.json"):
        _tick(q, False)
    toml = quiltfile.path(q).read_bytes()
    status, said = quilted(Session(q), "/api/quilt", {"agents": {"orientation": "every"}})
    assert status == 409 and "roles.json" in said["message"] and quiltfile.path(q).read_bytes() == toml
    assert (q / roles.RECORD).read_text() == torn and all(p.read_bytes() == b for p, b in was.items())
    assert len(roles.listed(q)) == 3


def test_a_file_saved_since_it_was_listed_or_that_is_no_role_is_refused(tmp_path: Path) -> None:
    q = _quilt(tmp_path, "except")
    was = roles.listed(q)[0]["digest"]
    (q / ROLE).write_text((q / ROLE).read_text() + "Saved by someone else.\n")
    data = (q / ROLE).read_bytes()
    with pytest.raises(door.Changed):
        roles.tick(q, ROLE.as_posix(), was, False)
    (q / "notes.md").write_bytes(data)
    for rel in ("notes.md", f"{roles.AGENTS}/../../notes.md"):
        with pytest.raises(door.Refused):
            roles.tick(q, rel, door.digest(data), False)
    _choose(q, "every")
    with pytest.raises(door.Refused):
        _tick(q, False)
    assert (q / ROLE).read_bytes() == data == (q / "notes.md").read_bytes()
    assert not (q / roles.RECORD).exists()


def test_the_orientation_is_a_rule_or_on_request_a_skill_the_modes_read_first_never_both(tmp_path: Path) -> None:
    q = _quilt(tmp_path, "every")
    rule, skill, quick = q / modes.ORIENTATION, q / modes.ON_REQUEST, q / modes.SKILLS / "loom-quick" / "SKILL.md"
    was = {p: p.read_bytes() for p in (rule, quick)}
    assert not skill.exists() and "/loom`, what every agent" not in quick.read_text()
    _choose(q, "except")
    assert {p: p.read_bytes() for p in (rule, quick)} == was and not skill.exists()
    _choose(q, "request")
    assert not rule.exists() and skill.read_text().split("---\n", 2)[2].strip() == modes.orientation().split("\n", 1)[1].strip()  # fmt: skip
    front = skill.read_text().split("---\n")[1].splitlines()
    assert front[1] == "name: loom" and len(front) == 3
    said = json.loads(front[2].removeprefix("description: "))
    assert all(w in said for w in ("documents", "comments", "suggestions", "library", "what they have open"))
    assert all("First read the skill `/loom`" in modes.skill(n, True) for n in modes.NAMES)
    assert quick.read_text() == modes.skill("quick", True)
    assert set(modes.place(q)["claude"].values()) == {"unchanged"} and modes.unreached(q) == []
    done = CliRunner().invoke(main, ["add-modes", str(q)])
    assert "its orientation .claude/skills/loom/SKILL.md:" in done.stdout and not rule.exists()
    quiltfile.save(q, {"variants": [{"name": "Typo", "kind": "comment", "colour": "red", "style": "highlight", "thickness": 2, "when": "A slip."}]})  # fmt: skip
    assert (
        modes.orient(q)["claude"] == "updated"
        and "Typo, for comments: A slip." in skill.read_text()
        and not rule.exists()
    )
    quiltfile.path(q).unlink()
    assert modes.orient(q)["claude"] == "placed" and {p: p.read_bytes() for p in (rule, quick)} == was
    assert not skill.parent.exists()


def test_an_edited_rule_skill_or_mode_is_kept_and_said_not_to_follow_the_choice(tmp_path: Path) -> None:
    q = _quilt(tmp_path, "every")
    rule, skill, flow = q / modes.ORIENTATION, q / modes.ON_REQUEST, q / modes.SKILLS / "loom-flow" / "SKILL.md"
    rule.write_text(rule.read_text() + "Mine.\n")
    flow.write_text(flow.read_text() + "Mine.\n")
    assert modes.unreached(q) == []
    _choose(q, "request")
    assert "Mine." in rule.read_text() and "Mine." in flow.read_text() and skill.exists()
    assert modes.unreached(q) == [p.relative_to(q).as_posix() for p in (rule, flow)]
    rule.unlink()
    skill.write_text(skill.read_text() + "Mine.\n")
    _choose(q, "every")
    assert "Mine." in skill.read_text() and rule.exists()
    assert modes.unreached(q) == [modes.ON_REQUEST.as_posix()]


def test_settings_chooses_and_ticks_through_the_server_and_loom_places_nothing_unasked(tmp_path: Path) -> None:
    (tmp_path / ROLE).parent.mkdir(parents=True)
    (tmp_path / ROLE).write_text("---\nname: reader\ndescription: Reads.\n---\n")
    (tmp_path / "quilt.toml").write_text("# mine\n[agents]\ndeny = []  # none\n")
    session = Session(tmp_path, look=0.05)
    session.start()
    server = listen(session, tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        origin = f"http://127.0.0.1:{port}"

        def post(path: str, asked: object) -> tuple[int, dict[str, object]]:
            status, body = _post(port, path, json.dumps(asked).encode(), origin)
            return status, json.loads(body)

        status, said = post("/api/quilt", {"agents": {"orientation": "request"}})
        assert status == 200 and said["placed"] is False and not (tmp_path / ".claude/skills").exists()
        assert (tmp_path / "quilt.toml").read_text() == '# mine\n[agents]\ndeny = []  # none\norientation = "request"\n'
        post("/api/modes", {})
        role = json.loads(_get(port, "/api/quilt")[2])["roles"][0]
        assert (role["on"], role["click"]) == (False, "skills: [loom]")
        asked = {"path": role["path"], "digest": role["digest"], "on": True}
        assert _post(port, "/api/role", json.dumps(asked).encode(), origin, site=None)[0] == 403
        assert post("/api/role", {**asked, "on": 1})[0] == 400
        status, said = post("/api/role", asked)
        assert status == 200 and said["roles"][0]["on"] is True  # type: ignore[index]
        assert (tmp_path / ROLE).read_text() == "---\nname: reader\ndescription: Reads.\nskills: [loom]\n---\n"
        status, said = post("/api/role", {**asked, "on": False})  # asked on the file as it was before
        assert status == 409 and "changed" in str(said["message"])
        assert post("/api/quilt", {"agents": {"orientation": "some"}})[0] == 409
        status, said = post("/api/quilt", {"agents": {"orientation": "every"}})
        assert status == 200 and (tmp_path / ROLE).read_text() == "---\nname: reader\ndescription: Reads.\n---\n"
        assert (tmp_path / modes.ORIENTATION).exists() and not (tmp_path / modes.ON_REQUEST).exists()
    finally:
        server.shutdown()
        server.server_close()
        session.stop()
