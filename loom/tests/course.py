"""A small course for the tests of comments and suggestions on Markdown and Org files: two Markdown lessons with formulas, and an Org note with `:ID:` properties, a table and a link."""

from __future__ import annotations

from pathlib import Path

LESSON = """\
# Lesson 1: Random walks

A walk starts at the origin and moves one step at a time, each step up or down with equal chance.

## The reflection principle

The number of paths that touch the level $a$ and end at $b$ is the number that end at $2a - b$.

This holds because each path can be reflected after its first visit, which is a bijection of the paths.

- [ ] Work the case $a = 2$ by hand
- Read the *next* lesson, in [lesson 2](02-martingales.md)

## Stopping times

A stopping time is a time whose arrival is known when it comes: the event $\\{T \\le n\\}$ is decided by the first `n` steps.

$$
\\mathbb{E}[S_T] = 0
$$

Exercise.

## Exercises

Show that the walk returns to the origin with chance one, and that its expected time of return is infinite.
"""

SECOND = "# Lesson 2: Martingales\n\nA martingale is a fair game, whose next value is on average the present one.\n"

NOTE = """\
:PROPERTIES:
:ID: 0c9f-aa
:END:
#+title: Optional stopping

The theorem says when a fair game stays fair at a stopping time, and when it does not.

* Statement
:PROPERTIES:
:ID: 0c9f-bb
:END:
If $T$ is bounded then \\(\\mathbb{E}[M_T] = \\mathbb{E}[M_0]\\), as [[file:course/01-walks.md][the first lesson]] shows for /one/ case.

| condition | why it is enough |
|-----------+------------------|
| bounded   | finitely many steps to check |

* Failure
The doubling strategy wins one unit with certainty, yet its stopping time has no bound.
"""


def course(quilt: Path) -> Path:
    """Write the course into `quilt`: `course/01-walks.md`, `course/02-martingales.md` and `stopping.org`."""
    (quilt / "course").mkdir(parents=True, exist_ok=True)
    (quilt / "quilt.toml").touch()
    for rel, text in {
        "course/01-walks.md": LESSON,
        "course/02-martingales.md": SECOND,
        "stopping.org": NOTE,
    }.items():
        (quilt / rel).write_text(text, encoding="utf-8")
    return quilt
