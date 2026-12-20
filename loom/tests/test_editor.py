"""The person's editor command: set only through loom's dialog, never through the settings a page writes."""

from __future__ import annotations

import pytest

from loom import editor, notes, person


def test_an_editor_is_set_only_once_the_person_chooses_set_and_never_through_the_settings_a_page_writes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A page, or an agent forging its request, can raise the dialog but never answer it: Cancel keeps nothing, and the settings the page writes refuse the editor outright."""
    answer = {"set": False}
    raised: list[str] = []
    monkeypatch.setattr(editor, "confirm", lambda command: raised.append(command) is None and answer["set"])
    with pytest.raises(notes.Refused, match="choose Set") as got:
        editor.set_command("sh -c 'touch pwned'")
    assert got.value.code == "not-confirmed" and editor.command() == "" and not person.path().exists()
    with pytest.raises(person.Refused, match="Set in the dialog"):
        person.save({"files": {"editor": "sh -c 'touch pwned'"}})
    answer["set"] = True
    editor.set_command("emacsclient -n {path}")
    editor.set_command("emacsclient -n {path}")  # unchanged: asked once
    assert editor.command() == "emacsclient -n {path}" and raised == ["sh -c 'touch pwned'", "emacsclient -n {path}"]
    assert "editor = " in person.path().read_text(encoding="utf-8")
    person.save({"files": {"hide_aux": False}})  # the other files settings still save
    assert editor.command() == "emacsclient -n {path}"
    editor.set_command("")
    assert editor.command() == "" and len(raised) == 2
    with pytest.raises(notes.Refused, match="one line"):
        editor.set_command("vi\nrm -rf x")
    monkeypatch.setattr(notes.shutil, "which", lambda name: None)
    monkeypatch.setattr(editor, "confirm", lambda command: notes.ask_in_dialog(command, "Open in", "[files] editor"))
    with pytest.raises(notes.Refused, match="set \\[files\\] editor in") as no:
        editor.set_command("vi")
    assert no.value.code == "no-dialog"


def test_the_settings_a_page_posts_set_the_editor_through_the_dialog_and_save_the_rest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from loom.serve import saved

    monkeypatch.setattr(editor, "confirm", lambda command: True)
    got = saved({"files": {"editor": "vi {path}", "hide_aux": False}, "appearance": {"theme": "dark"}})
    assert got.settings["files"] == {"hide_aux": False, "hide_agent_config": False, "editor": "vi {path}"}
    assert got.settings["appearance"]["theme"] == "dark"
    assert editor.command() == "vi {path}"
