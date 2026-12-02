"""`loom write TARGET TEXT`: write a page, the quilt's research state (plan 0.21.3)."""

from __future__ import annotations

import click

from loom.cli._common import find_session, from_stdin
from loom.cli._quilt import open_scan, quilt_option
from loom.cli.build_cmds import log_run
from loom.cli.report import Report, counted
from loom.errors import ContentError, EnvError
from loom.identity import writer


@click.command(name="write")
@click.argument("target")
@click.argument("text")
@click.option(
    "--base",
    default=None,
    metavar="HASH",
    help="The page's hash as you read it, with or without its sha256: prefix; required once the page exists.",
)
@click.option("--as", "declared", default=None, help="Who is writing. An agent's name ends in Agent.")
@click.option("--session", "which", default=None, envvar="LOOM_SESSION", help="Log this call to the session.")
@click.option("--dry-run", is_flag=True, help="Check everything and write nothing.")
@click.option("--json", "as_json", is_flag=True, help="Print the report as one JSON object.")
@quilt_option
def write(
    target: str,
    text: str,
    base: str | None,
    declared: str | None,
    which: str | None,
    dry_run: bool,
    as_json: bool,
    quilt_path: str | None,
) -> None:
    """Write a page: TARGET `state`, the quilt's research state; `-` reads TEXT from stdin.

    A page is a reading the person edits directly and an agent writes here, never by hand; it says who wrote it, and it is never a source. Once the page exists, --base must be the hash it had when you read it, which `loom ai orient` prints, its 64 hex digits with or without `sha256:`, so an edit you have not seen is never overwritten: a stale base is refused, naming both hashes and showing that edit, and anything else given as --base is refused as no hash. A link that names nothing the viewer shows is refused, as in a message. Every write is recorded in the history, with who made it.
    """
    from loom.links import refuse_bad_links
    from loom.pages import STATE, base_hash, read, state_page, text_hash
    from loom.pages import write as write_page

    (given,) = from_stdin({"TEXT": text})
    body = given or ""
    if not body.strip():
        raise EnvError("nothing to write: a page needs words")
    if not body.endswith("\n"):
        body += "\n"
    if target != STATE:
        raise EnvError(f"no page {target}: TARGET is `{STATE}`, the research state")
    result = open_scan(quilt_path)
    root = result.quilt.root
    page = state_page(result.quilt.config)
    current = read(root, page)
    if current is None and base is not None:
        raise EnvError(f"{page.name} does not exist yet; write it without --base")
    if current is not None and base is None:
        raise EnvError(
            f"{page.name} exists; read it first (`loom ai orient` prints it with its hash) and pass that hash as --base"
        )
    read_as = base_hash(base) if base is not None else None
    if base is not None and read_as is None:
        raise EnvError(
            f"--base {base} is no hash of a page: give the hash `loom ai orient` prints, sha256: and 64 hex digits, or the 64 digits alone"
        )
    if current is not None and read_as != text_hash(current):
        from loom.records.snapshots import read_raw
        from loom.reshape.ids import unified_diff

        seen = read_raw(root, read_as or "", result.quilt.history_dir)
        changed = unified_diff(seen, current, page.path) if seen is not None else ""
        raise ContentError(
            f"{page.name} has changed since you read it: you read {read_as}, and it is now {text_hash(current)}. Read it again, and write over what is there now"
            + (":" if changed else "."),
            verbatim=f"\n{changed}" if changed else "",
        )
    refuse_bad_links(result, root, body)
    name, _kind = writer(root, declared)
    found = find_session(root, which) if which else None
    from loom.pages import linked

    links = linked(result, root, body)
    new = text_hash(body)
    data = {"page": page.kind, "path": page.path, "hash": new, "links": len(links)}
    linking = f", linking {counted(len(links), 'thing')}" if links else ""
    if dry_run:
        Report(f"would write {page.name}{linking}", dry_run=True, data=data).emit(as_json)
        return
    if current == body:
        Report(f"{page.name} already reads so; nothing written", data=data).emit(as_json)
        return
    write_page(result, page, body, actor=name, session=found.id if found else None, seen=current)
    log_run(found.id if found else None, f"loom write {target}", root)
    Report(f"wrote {page.name}{linking}", data=data).emit(as_json)
