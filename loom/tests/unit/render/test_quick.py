"""The stream's `drafted` event (a demonstration): a save's changed blocks, as source, said before the build that publishes them."""

from __future__ import annotations

import json
import os
import time
import urllib.request

from tests.helpers import PATIENCE
from tests.unit.render._serve import get


def test_a_save_s_changed_statement_is_said_as_source_before_its_build_publishes(session) -> None:  # type: ignore[no-untyped-def]
    """A word saved in a lemma comes over the stream as the lemma's new body, keyed by the `data-src` the published page gives the lemma, naming the build that then publishes it, with how far the word moves every offset past it; the proof beside it, unchanged, is not said, and the file is only read."""
    s, d = session
    node = d / "drafting" / "nodes" / "dm-0002.tex"
    old = node.read_text(encoding="utf-8")
    start = old.index("\\begin{lemma}")
    end = old.index("\\end{lemma}") + len("\\end{lemma}")
    published = (d / ".loom/cache/site/fragments/nodes/dm-0002.html").read_text(encoding="utf-8")
    assert json.loads(get(s.url + "_api")[2])["stream"] is True
    with urllib.request.urlopen(s.url + "_api/stream", timeout=PATIENCE) as resp:
        while resp.readline() != b"event: built\n":
            pass
        resp.readline(), resp.readline()
        time.sleep(0.3)
        saved = old.replace("one or two points", "one or two marked points")
        node.write_text(saved, encoding="utf-8")
        os.utime(node, None)
        events: list[tuple[str, dict]] = []  # type: ignore[type-arg]
        event = ""
        deadline = time.monotonic() + PATIENCE
        while time.monotonic() < deadline and not (events and events[-1][0] == "built"):
            line = resp.readline()
            if line.startswith(b"event: "):
                event = line[len(b"event: ") :].strip().decode()
            elif line.startswith(b"data: ") and event in ("drafted", "built"):
                events.append((event, json.loads(line[len(b"data: ") :])))
    assert [e for e, _ in events] == ["drafted", "built"]
    draft, built = events[0][1], events[1][1]
    assert draft["server"] == os.getpid() and draft["build"] == built["published"]
    assert draft["blocks"] == [
        {
            "src": f"drafting/nodes/dm-0002.tex:{start}:{end}",
            "kind": "env",
            "body": "\\label{dm-0002}\\label{lem:orbits}\nEvery orbit of a widget has one or two marked points, and $\\Fix(\\sigma)$ is the union of the one-point orbits.\n",
        }
    ]
    assert draft["moves"] == {
        "drafting/nodes/dm-0002.tex": [[old.index("one or two ") + len("one or two "), len("marked ")]]
    }
    assert f'data-src="{draft["blocks"][0]["src"]}"' in published
    assert node.read_text(encoding="utf-8") == saved


def test_a_save_made_while_a_build_holds_the_publication_is_said_at_once(session) -> None:  # type: ignore[no-untyped-def]
    """A save seen while another build holds the publication lock is said before that build ends, numbered for the build that begins next, which reads it; that build then publishes it."""
    import threading

    s, d = session
    node = d / "drafting" / "nodes" / "dm-0002.tex"
    old = node.read_text(encoding="utf-8")
    holding, release = threading.Event(), threading.Event()

    def build_under_way() -> None:
        # what a build through TeX does to the lock, and what it reads (`ServeSession._building`)
        with s.lock:
            with s._counting:
                s._building = dict(s.published)
                s._begun += 1
            holding.set()
            release.wait(PATIENCE)
            with s._counting:
                s._building = None
            s.publications.published(s._begun)

    with urllib.request.urlopen(s.url + "_api/stream", timeout=PATIENCE) as resp:
        while resp.readline() != b"event: built\n":
            pass
        resp.readline(), resp.readline()
        holder = threading.Thread(target=build_under_way)
        holder.start()
        assert holding.wait(PATIENCE)
        under_way = s._begun
        node.write_text(old.replace("one or two points", "one or two marked points"), encoding="utf-8")
        os.utime(node, None)
        event, draft = "", None
        deadline = time.monotonic() + PATIENCE
        while draft is None and time.monotonic() < deadline:
            line = resp.readline()
            if line.startswith(b"event: "):
                event = line[len(b"event: ") :].strip().decode()
            elif line.startswith(b"data: ") and event == "drafted":
                draft = json.loads(line[len(b"data: ") :])
        # said while the build under way still holds the lock
        assert holder.is_alive() and draft is not None and draft["build"] == under_way + 1
        assert [b["kind"] for b in draft["blocks"]] == ["env"]
        release.set()
        holder.join(PATIENCE)
        while time.monotonic() < deadline:
            line = resp.readline()
            if line.startswith(b"event: "):
                event = line[len(b"event: ") :].strip().decode()
            elif line.startswith(b"data: ") and event == "built":
                built = json.loads(line[len(b"data: ") :])
                if built["published"] >= draft["build"]:
                    break
    assert built["published"] == draft["build"]
    assert "one or two marked points" in (d / ".loom/cache/site/fragments/nodes/dm-0002.html").read_text(
        encoding="utf-8"
    )


def test_a_save_made_while_the_last_save_builds_is_said_before_that_build_ends(session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Two saves a moment apart: the second is said while the first's build still runs, numbered for the build after it, and that build says it again against the page the first published, then publishes it."""
    import threading

    from loom.render import serve as serve_mod

    s, d = session
    real, started, release = serve_mod.build, threading.Event(), threading.Event()

    def slow(*a, **k):  # type: ignore[no-untyped-def]
        # held once the scan is read, where a build's TeX runs
        told = k.get("progress")

        def progress(stage, *rest):  # type: ignore[no-untyped-def]
            if stage == "rendering" and not release.is_set():
                started.set()
                release.wait(PATIENCE)
            if told is not None:
                told(stage, *rest)

        return real(*a, **{**k, "progress": progress})

    monkeypatch.setattr(serve_mod, "build", slow)
    lemma, proof = d / "drafting" / "nodes" / "dm-0002.tex", d / "drafting" / "nodes" / "dm-0003.tex"
    events: list[tuple[str, dict]] = []  # type: ignore[type-arg]

    def until(pred, resp) -> None:  # type: ignore[no-untyped-def]
        event, deadline = "", time.monotonic() + PATIENCE
        while time.monotonic() < deadline and not pred():
            line = resp.readline()
            if line.startswith(b"event: "):
                event = line[len(b"event: ") :].strip().decode()
            elif line.startswith(b"data: ") and event in ("drafted", "built"):
                events.append((event, json.loads(line[len(b"data: ") :])))

    def said(word: str) -> list[dict]:  # type: ignore[type-arg]
        return [e for k, e in events if k == "drafted" and any(word in b["body"] for b in e["blocks"])]

    with urllib.request.urlopen(s.url + "_api/stream", timeout=PATIENCE) as resp:
        while resp.readline() != b"event: built\n":
            pass
        resp.readline(), resp.readline()
        time.sleep(0.3)
        lemma.write_text(lemma.read_text(encoding="utf-8").replace("one or two points", "one or two marked points"))
        until(lambda: said("marked"), resp)
        assert started.wait(PATIENCE)
        proof.write_text(proof.read_text(encoding="utf-8").replace("gives the parity", "gives the stated parity"))
        until(lambda: said("stated"), resp)
        first = said("marked")[0]["build"]
        # said while the first save's build still waits, and numbered for the one after it
        assert not release.is_set() and said("stated")[0]["build"] == first + 1
        release.set()
        until(lambda: any(k == "built" and e["published"] >= first + 1 for k, e in events), resp)
    assert len(said("stated")) == 2
    assert "gives the stated parity" in (d / ".loom/cache/site/fragments/nodes/dm-0003.html").read_text(
        encoding="utf-8"
    )
