"""The `loom` command group, to which each command is added."""

from __future__ import annotations

import click

from loom import __version__


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, "--version", "-V", prog_name="loom", message="%(prog)s %(version)s")
def main() -> None:
    """loom: a research workspace in which papers, notes, references, code and agents meet at the level of individual statements."""
