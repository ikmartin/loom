"""`loom link THING` (plan 0.14 phase 3): print a link the viewer can follow, so an agent never composes one by hand."""

from __future__ import annotations

import click

from loom.cli._quilt import open_scan, quilt_option
from loom.errors import EnvError


@click.command(name="link")
@click.argument("thing")
@click.option(
    "--at",
    "at",
    default=None,
    help="A place in THING: a key inside the document or node, a heading's id in a Markdown file or notebook, page=N in a PDF, L and a line number in a text file.",
)
@click.option("--page", type=int, default=None, help="A page of a work's PDF, from 1.")
@click.option(
    "--quote",
    default=None,
    help="Words to open at and light: on the work's page, on the PDF's page given by --at page=N, at the place in a document, or in a Markdown file; anywhere in it with no page or place.",
)
@click.option(
    "--box",
    default=None,
    metavar="X0,Y0,X1,Y1",
    help="A region on the PDF's page, in points from its top left, which the viewer lights: with --page on a work, or --at page=N on a PDF.",
)
@quilt_option
def link_command(
    thing: str, at: str | None, page: int | None, quote: str | None, box: str | None, quilt_path: str | None
) -> None:
    """Print a markdown link to THING that the viewer can follow.

    THING is a node or any key in it, a document's path, an annotation id, a session id, a work (its reference, or the key its entry has), or a file the viewer shows by its path (`notes/day1.md`, `--at` a heading's id; a PDF `--at page=N`; a text file `--at L12`). `--box` carries a region drawn on a PDF's page, a scanned one's among them. `--quote` carries words in a document, a project PDF, a Markdown file or a work, which the viewer opens at and lights. The link's text is empty: the viewer names the thing itself, as `Theorem 3.1`, and keeps the name right when the document is renumbered; write your own words between the brackets to show those instead. A thing the viewer does not show is refused, with why.
    """
    from loom.cli.review import _work_target
    from loom.links import LinkError, quilt_link, resolve

    result = open_scan(quilt_path)
    root = result.quilt.root
    work = _work_target(result, thing)
    if work is not None:
        if at is not None:
            raise EnvError("--at is for a place in a document, a node or a file; a work takes --page and --quote")
        if box is not None and page is None:
            raise EnvError("--box is a region on a page: give the work's --page")
        at = _boxed(f"page={page}" if page else "", box)
        link = quilt_link(work, at, quote)
    elif page is not None:
        raise EnvError(f"--page is for a work, and {thing} names none: a PDF's page is --at page=N")
    else:
        if box is not None and not (at or "").startswith("page="):
            raise EnvError("--box is a region on a PDF's page: give --at page=N")
        at = _boxed(at or "", box)
        link = quilt_link(thing, at, quote)
    href = link[len("[](") : -1]
    try:
        target = resolve(result, root, href)
    except LinkError as exc:
        # a link to nothing the viewer shows: the argument names nothing linkable, which is usage
        raise EnvError(str(exc)) from None
    if target.kind in ("node", "document") and target.key != thing:
        link = quilt_link(target.key, at or "", quote)
    click.echo(link)


def _boxed(place: str, box: str | None) -> str:
    """`place` with `&box=x0,y0,x1,y1` after it, the corners as numbers to the hundredth of a point; `place` alone with no box.

    One rectangle, as a link holds one; the link's own check refuses a place it does not take.
    """
    if box is None:
        return place
    from loom.cli.review import _rects

    rects = _rects(box)
    if len(rects) != 1:
        raise EnvError("--box is one region in a link, x0,y0,x1,y1")
    x0, y0, x1, y1 = rects[0]
    if x1 <= x0 or y1 <= y0:
        raise EnvError("--box wants x0,y0 above and left of x1,y1")
    corners = ",".join(f"{n:.2f}".rstrip("0").rstrip(".") for n in (x0, y0, x1, y1))
    return f"{place}&box={corners}"
