"""The person's own settings in their config file: read with defaults, written line by line so their comments and order survive, and refused where a value or a layout would not hold."""

from __future__ import annotations

from pathlib import Path

import pytest

from loom import person


def test_the_file_is_in_loom_s_folder_of_xdg_config_home_and_its_absence_gives_the_defaults(
    isolated_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert person.path() == isolated_home / ".config/loom/config.toml"
    assert person.shown() == "~/.config/loom/config.toml"
    read = person.read()
    assert read.settings == person.DEFAULTS and read.problems == [] and person.name() == ""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(isolated_home / "elsewhere"))
    assert person.path() == isolated_home / "elsewhere/loom/config.toml"


def test_a_change_is_written_line_by_line_and_the_person_s_comments_order_and_tables_survive() -> None:
    p = person.path()
    p.parent.mkdir(parents=True)
    p.write_text(
        '# mine\n[author]\nname = "Ada"  # as I sign\n\n[reader]\nmarks = true\n\n[lean]\nfetch = false\n',
        encoding="utf-8",
    )
    person.save({"author": {"name": "  Ada Lovelace "}, "reader": {"zoom": 1.4}, "appearance": {"theme": "dark"}})
    assert p.read_text(encoding="utf-8") == (
        '# mine\n[author]\nname = "Ada Lovelace"  # as I sign\n\n[reader]\nmarks = true\nzoom = 1.4\n\n[lean]\nfetch = false\n'
        '\n[appearance]\ntheme = "dark"\n'
    )
    read = person.save({"reader": {"zoom": "fit", "review_copy": "beside"}})
    assert read.settings["reader"] == {"leader": "Ctrl-l", "marks": True, "zoom": "fit", "review_copy": "beside"}
    assert read.settings["appearance"]["theme"] == "dark" and person.name() == "Ada Lovelace"


def test_a_value_loom_cannot_use_is_refused_and_one_in_the_file_is_its_default_said_as_a_problem() -> None:
    p = person.path()
    p.parent.mkdir(parents=True)
    p.write_text(
        '[appearance]\ntheme = "blue"\nsize = 3\n[files]\nhide_aux = false\n[reader]\nleader = "q"\n', encoding="utf-8"
    )
    before = p.read_text(encoding="utf-8")
    for change, said in (
        ({"appearance": {"theme": "blue"}}, 'appearance.theme is one of "auto", "light", "dark"'),
        ({"reader": {"zoom": 9}}, 'reader.zoom is "fit" or a zoom from 0.25 to 5'),
        ({"files": {"hide_aux": "yes"}}, "files.hide_aux is true or false"),
        ({"author": {"name": "a\nb"}}, "author.name holds no control character"),
        ({"author": {"email": "a@b"}}, "author.email is no setting of loom's"),
        ({"author": "Ada"}, "author is not a table of settings"),
        (
            {"reader": {"leader": "Ctrl-L"}},
            'reader.leader is a chord holding Ctrl, Alt or ⌘, as Settings writes it, such as "Ctrl-l"',
        ),
    ):
        with pytest.raises(person.Refused, match=said):
            person.save(change)
    assert p.read_text(encoding="utf-8") == before
    read = person.read()
    assert read.settings["appearance"]["theme"] == "auto" and read.settings["files"]["hide_aux"] is False
    assert read.settings["reader"]["leader"] == "Ctrl-l"
    assert read.problems == [
        ("appearance", 'appearance.theme is one of "auto", "light", "dark"; ignored'),
        ("appearance", "appearance.size is a string; ignored"),
        ("reader", 'reader.leader is a chord holding Ctrl, Alt or ⌘, as Settings writes it, such as "Ctrl-l"; ignored'),
    ]
    for chord in ("Ctrl-l", "Alt-Shift-.", "Ctrl-⌘-Shift--", "Alt-F5", "Ctrl-Space"):
        assert person.why_not("reader", "leader", chord) is None, chord
    for chord in ("q", "Shift-j", "Ctrl-", "Ctrl-é", "Alt-Ctrl-l"):
        assert person.why_not("reader", "leader", chord), chord


def test_a_file_that_does_not_read_or_whose_layout_the_edit_would_misread_is_left_as_it_is() -> None:
    p = person.path()
    p.parent.mkdir(parents=True)
    p.write_text("[author\nname = 1\n", encoding="utf-8")
    [(table, said)] = person.read().problems
    assert person.read().settings == person.DEFAULTS and table == "" and "does not read" in said
    with pytest.raises(person.Refused, match="does not read"):
        person.save({"author": {"name": "Ada"}})
    p.write_text('author.name = "Ada"\n', encoding="utf-8")
    with pytest.raises(person.Refused, match="cannot change it line by line"):
        person.save({"author": {"name": "Grace"}})
    assert p.read_text(encoding="utf-8") == 'author.name = "Ada"\n' and person.name() == "Ada"


def test_a_file_that_is_a_link_is_written_where_it_leads(isolated_home: Path) -> None:
    kept = isolated_home / "dotfiles/loom.toml"
    kept.parent.mkdir()
    kept.write_text("# from my dotfiles\n", encoding="utf-8")
    person.path().parent.mkdir(parents=True)
    person.path().symlink_to(kept)
    person.save({"author": {"name": "Ada"}})
    assert (
        person.path().is_symlink()
        and kept.read_text(encoding="utf-8") == '# from my dotfiles\n\n[author]\nname = "Ada"\n'
    )
