"""A read's work kept while nothing it read changed, and made once for requests that arrive together."""

from __future__ import annotations

import threading
from pathlib import Path

from loom.evidence.memo import forget, kept
from tests.helpers import PATIENCE


def test_reads_that_arrive_together_wait_for_the_first_and_take_what_it_made(tmp_path: Path) -> None:
    """Two requests for the same read under the same scan, the second arriving while the first computes, compute it once: an open Review asks for its counts and its list together, each over every row."""
    scan = object()
    started, release = threading.Event(), threading.Event()
    made: list[int] = []

    def make() -> list[int]:
        made.append(1)
        started.set()
        release.wait(PATIENCE)
        return made

    answers: list[object] = []
    first = threading.Thread(target=lambda: answers.append(kept(tmp_path, "together", scan, list, make)))
    first.start()
    assert started.wait(PATIENCE)
    second = threading.Thread(target=lambda: answers.append(kept(tmp_path, "together", scan, list, make)))
    second.start()
    second.join(0.2)
    release.set()
    first.join(PATIENCE)
    second.join(PATIENCE)
    forget(tmp_path, "together")
    assert made == [1] and len(answers) == 2 and answers[0] is answers[1]
