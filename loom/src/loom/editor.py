"""The person's editor, the program Open in starts for a text file: `[files] editor` in their own settings (`person`), such as `emacsclient -n {path}`.

It is set only once they choose Set in a dialog loom opens outside the browser (`confirm`), which neither a page nor an agent can answer, as the new-note command is (`notes`). `files.open_command` splits it as a shell splits it and runs it with no shell, `{path}` replaced inside its own argument by the file's absolute path, or the path added as the last argument where none holds it. With none set a Mac opens text in its default text editor.
"""

from __future__ import annotations

from loom import notes, person


def command() -> str:
    """The person's editor command, '' where none is set."""
    return str(person.read().settings["files"]["editor"]).strip()


def confirm(value: str) -> bool:
    """Whether the person chose Set in loom's dialog for `value`; the tests stand in for it, and never raise a real dialog."""
    return notes.ask_in_dialog(value, "Open in", "[files] editor")


def set_command(value: str) -> person.Read:
    """Keep `value` as the person's editor command; '' removes it.

    Parameters
    ----------
    value : str
        The command, as Settings › Files takes it.

    Returns
    -------
    person.Read
        The person's settings as their file now holds them.

    Raises
    ------
    notes.Refused
        A command that does not split (`bad-command`), or a new or changed one the person did not Set in loom's dialog (`not-confirmed`, `no-dialog`); removing it, or saving it unchanged, asks nothing.
    """
    value = value.strip()
    if value:
        notes.check_command(value)
    if value and value != command() and not confirm(value):
        raise notes.Refused("not-confirmed", "the command was not set: it is set only when you choose Set in the dialog loom opens")  # fmt: skip
    person.write(person.path(), {"files": {"editor": value}}, person.why_not, person.shown())
    return person.read()
