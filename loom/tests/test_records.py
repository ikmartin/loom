"""Comments and suggestions (`loom.records`): filed on the last good compile, carried from compile to compile, kept into the person's file and undone through the door.

The compiles here are written by hand, as a build leaves them: the sources it read and a report with each result's lines; the real paper is compiled with latexmk as `loom serve` compiles it, in an isolated TeX tree, where a copy is at hand (`test_texreport.paper`).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

import pytest

from conftest import needs_tex, serving, stands
from loom import door, fence, records
from loom.records import Refused
from loom.serve import listen
from loom.tex import Build, Outcome
from test_serve import _get, _post
from test_texreport import paper

LEMMA = "Every finite graph with minimum degree three contains an even cycle."
SOURCE = (
    "\\documentclass{amsart}\n\\newtheorem{lemma}{Lemma}\n\\begin{document}\n"
    "\\begin{lemma}\\label{cycle}\n" + LEMMA + "\n\\end{lemma}\n"
    "\\begin{lemma}\nEvery planar graph has a vertex of degree at most five, by counting edges.\n\\end{lemma}\n"
    "\\begin{lemma}\nA tree on n vertices has n minus one edges and at least two leaves.\n\\end{lemma}\n"
    "\\end{document}\n"
)
#: Prose before and between results, in two sections, and a proof.
PROSE = (
    "\\documentclass{amsart}\n\\newtheorem{lemma}{Lemma}\n\\begin{document}\n"
    "Front words of the paper, before any section begins.\n\n"
    "\\section{Graphs}\\label{sec:graphs}\n"
    "Every graph here is finite and simple, and we say so once.\n\n"
    "A second paragraph about cycles and their lengths in graphs.\n"
    "\\begin{lemma}\\label{cycle}\n" + LEMMA + "\n\\end{lemma}\n"
    "\\begin{proof}\nTake a longest path and look at the neighbours of its last vertex.\n\\end{proof}\n\n"
    "\\section{Trees}\nA tree is a connected graph with no cycle at all, and it has leaves.\n"
    "\\end{document}\n"
)


class Quilt:
    """A quilt with one document, or one more `document` of the quilt in `tmp`, and a build output written as a compile leaves it, the records carried on each compile; `out` where `tex.Build` keeps it, for a command to find."""

    def __init__(self, tmp: Path, text: str = SOURCE, out: Path | None = None, document: str = "main.tex") -> None:
        self.root, self.out, self.document = tmp / "quilt", out or tmp / "out", document
        self.root.mkdir(exist_ok=True)
        self.main = self.root / document
        self.main.write_text(text, encoding="utf-8")
        self.compile()

    def compile(self) -> None:
        """What `tex.Build.compile` does once latexmk made a PDF: the sources read and their report in a run, the records carried, the run in place of the output."""
        run = self.out.parent / "run"
        shutil.rmtree(run, ignore_errors=True)
        (run / ".sources").mkdir(parents=True)
        shutil.copy(self.main, run / ".sources" / self.document)
        lines, out, n, s = self.main.read_text().splitlines(), ["loom|1", "env|lemma"], 0, 0
        for i, line in enumerate(lines, 1):
            if "\\section{" in line:
                s += 1
                out += [f"section|{s}|./{self.document}|{i}|section", f"secnum|{s}|{s}"]
            if "\\begin{lemma}" in line:
                n += 1
                out += [
                    f"begin|{n}|0|./{self.document}|{i}|lemma",
                    f"number|{n}|{n}",
                    f"name|{n}|Lemma",
                    f"head|{n}|1|{n}",
                ]
                if label := re.search(r"\\label\{([^{}]*)\}", line):
                    out.append(f"label|{n}|./{self.document}|{i}|{label[1]}|{n}")
            elif "\\end{lemma}" in line:
                out.append(f"end|{n}|{i}")
        (run / self.document).with_suffix(".loom").write_text("\n".join(out) + "\n")
        stands(self.root, self.document, run)
        records.carry(self.root, self.document)(self.out if self.out.is_dir() else None, run)
        shutil.rmtree(self.out, ignore_errors=True)
        run.rename(self.out)

    def now(self) -> records.Compiled:
        got = records.compiled(self.out, self.document)
        assert got is not None
        return got

    def edit(self, old: str, new: str) -> None:
        text = self.main.read_text()
        assert text.count(old) == 1
        self.main.write_text(text.replace(old, new))

    def spots(self) -> dict[str, records.Spot]:
        return records.place(self.root, self.document, self.out)[1]

    def comment(self, statement: int | str = 0, quote: str = "contains an even cycle", body: str = "Why?") -> str:
        return records.file_comment(
            self.root, self.document, self.now(), str(statement), body, quote=quote, by="person"
        ).id

    def suggest(self, statement: int | str = 0, old: str = "an even cycle", new: str = "a cycle of even length") -> str:
        return records.file_suggestion(self.root, self.document, self.now(), str(statement), old, new, by="person").id


@pytest.fixture
def q(tmp_path: Path) -> Quilt:
    return Quilt(tmp_path)


def quoted(q: Quilt, spot: records.Spot) -> str:
    unit = q.now().unit(spot.statement)
    assert unit is not None and spot.span is not None
    return unit.text[spot.span[0] : spot.span[1]]


# ---------------------------------------------------------------- filing


def test_a_comment_and_a_suggestion_are_one_line_each_in_their_own_log_and_stand_where_filed(q: Quilt) -> None:
    n, s = q.comment(), q.suggest()
    assert re.fullmatch(r"m-[a-z2-7]{8}", n) and re.fullmatch(r"s-[a-z2-7]{8}", s)
    for log, rid in ((records.COMMENTS, n), (records.SUGGESTIONS, s)):
        (line,) = (q.root / log).read_text().splitlines()
        e = json.loads(line)
        assert e["id"] == rid and tuple(e) == records.EVENTS[log]["filed"] and e["on"]["label"] == "cycle"
    spots = q.spots()
    assert spots[n].state == spots[s].state == "placed"
    assert quoted(q, spots[n]) == "contains an even cycle" and quoted(q, spots[s]) == "an even cycle"
    assert q.main.read_text() == SOURCE


@pytest.mark.parametrize(
    "kind, args, code",
    [
        ("comment", {"quote": "", "body": " "}, "says-nothing"),
        ("comment", {"quote": "an odd cycle"}, "not-there"),
        ("comment", {"statement": 1, "quote": "e"}, "not-there"),  # standing many times, with no span
        ("suggestion", {"old": "an even cycle", "new": "an even cycle"}, "says-nothing"),
        ("suggestion", {"old": "", "new": "x"}, "says-nothing"),
        ("suggestion", {"statement": 2, "old": "n", "new": "m"}, "not-there"),
        ("suggestion", {"statement": 9}, "no-such-result"),
    ],
)
def test_a_record_that_says_nothing_or_names_words_its_result_lacks_is_refused(
    q: Quilt, kind: str, args: dict[str, object], code: str
) -> None:
    with pytest.raises(Refused) as no:
        q.comment(**args) if kind == "comment" else q.suggest(**args)  # type: ignore[arg-type]
    assert no.value.code == code and not (q.root / ".loom").exists()


def test_ids_drawn_at_once_from_many_threads_are_all_distinct_and_every_line_reads(q: Quilt) -> None:
    got: list[str] = []
    threads = [threading.Thread(target=lambda: got.extend(q.comment() for _ in range(10))) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    read = records.read(q.root)
    assert len(set(got)) == 40 and set(read.comments) == set(got) and read.problems == []


def test_a_line_loom_cannot_read_is_reported_and_an_id_filed_twice_is_neither_placed_nor_kept(q: Quilt) -> None:
    s = q.suggest()
    log = q.root / records.SUGGESTIONS
    first = log.read_text()
    e = json.loads(first)
    log.write_text(
        first
        + first
        + "not json\n"
        + json.dumps({**e, "id": "s-aaaaaaaa", "colour": "red"})
        + "\n"
        + json.dumps({"id": "s-bbbbbbbb", "event": "kept", "time": "t", "by": "person", "act": "k-x"})
        + "\n"
    )
    read = records.read(q.root)
    assert s not in read.suggestions and len(read.problems) == 4
    assert [p.split(":")[0] for p in read.problems] == [f".loom/suggestions.jsonl line {n}" for n in (2, 3, 4, 5)]
    with pytest.raises(Refused, match="no such suggestion"):
        records.keep(q.root, "main.tex", q.out, s, by="person")


def test_a_reply_is_one_line_in_its_record_s_log_its_thread_replayed_in_order_and_a_reply_to_nothing_is_reported(
    q: Quilt,
) -> None:
    n, s = q.comment(), q.suggest()
    assert records.reply(q.root, n, "Because $G$ is bipartite.", by="agent") == ""
    assert records.reply(q.root, s, "Is it even?", by="person") == ""  # no agent spoke in it, so no task
    assert not (q.root / records.TASKS).exists()
    asked = records.reply(q.root, n, "Why bipartite?", by="person")  # an agent spoke in it: a task for one
    assert (records.read(q.root).tasks[asked].kind, records.read(q.root).tasks[asked].record) == ("reply", n)
    e = json.loads((q.root / records.COMMENTS).read_text().splitlines()[1])
    assert (e["id"], e["event"], e["by"], e["body"]) == (n, "replied", "agent", "Because $G$ is bipartite.")
    assert tuple(e) == (*records.EVENTS[records.COMMENTS]["replied"], records.REPLY) and records.REPLY_ID.fullmatch(
        e["reply"]
    )
    read = records.read(q.root)
    assert [(r.by, r.body) for r in read.comments[n].thread] == [("agent", "Because $G$ is bipartite."), ("person", "Why bipartite?")]  # fmt: skip
    assert [r.body for r in read.suggestions[s].thread] == ["Is it even?"] and records.last(
        read.comments[n]
    ) == "person"
    for rid, body, code in ((n, " ", "says-nothing"), ("m-aaaaaaaa", "Why?", "no-such-record")):
        with pytest.raises(Refused) as no:
            records.reply(q.root, rid, body, by="agent")
        assert no.value.code == code
    records.act(q.root, n, "resolved", by="person")
    with pytest.raises(Refused, match="^this comment is resolved, so no one would read a reply$"):
        records.reply(q.root, n, "One more thing.", by="agent")
    with open(q.root / records.COMMENTS, "a") as log:
        log.write(json.dumps({"id": "m-aaaaaaaa", "event": "replied", "time": "t", "by": "agent", "body": "?"}) + "\n")
    assert records.read(q.root).problems == [
        ".loom/comments.jsonl line 5: replied on m-aaaaaaaa, which was never filed"
    ]
    assert q.main.read_text() == SOURCE


def test_a_keep_whose_unit_is_not_two_fingerprints_is_reported_and_not_read(q: Quilt) -> None:
    s = q.suggest()
    log = q.root / records.SUGGESTIONS
    bad = {"id": s, "event": "kept", "time": "t", "by": "person", "act": "k-x", records.UNIT: []}
    log.write_text(log.read_text() + json.dumps(bad) + "\n")
    read = records.read(q.root)
    assert read.problems == [".loom/suggestions.jsonl line 2: a unit that is not two fingerprints"]
    assert not read.suggestions[s].kept


# ---------------------------------------------------------------- carried from compile to compile


def test_a_result_inserted_above_moves_nothing_off_its_words(q: Quilt) -> None:
    n, s = q.comment(), q.suggest()
    q.edit("\\begin{document}\n", "\\begin{document}\n\\begin{lemma}\nA new lemma, put in above.\n\\end{lemma}\n")
    q.compile()
    spots = q.spots()
    assert spots[n].statement == spots[s].statement == "1"
    assert quoted(q, spots[n]) == "contains an even cycle" and quoted(q, spots[s]) == "an even cycle"


def test_an_unlabelled_result_edited_twice_between_compiles_keeps_its_comment_through_each(q: Quilt) -> None:
    n = q.comment(statement=2, quote="at least two leaves")
    q.edit("has n minus one edges", "has exactly n minus one edges")
    q.compile()
    q.edit("and at least two leaves.", "and at least two leaves, when n is two or more.")
    q.compile()
    spot = q.spots()[n]
    assert spot.statement == "2" and quoted(q, spot) == "at least two leaves"


def test_an_unlabelled_result_rewritten_past_likeness_keeps_a_comment_by_its_quote_and_its_suggestion_goes_stale(
    q: Quilt,
) -> None:
    n, s = q.comment(statement=1, quote="vertex of degree at most five"), q.suggest(1, "at most five", "at most 5")
    q.edit(
        "Every planar graph has a vertex of degree at most five, by counting edges.",
        "Rewritten: Euler's formula gives a vertex of degree at most five in it.",
    )
    q.compile()
    spots = q.spots()
    assert spots[n].statement == "1" and quoted(q, spots[n]) == "vertex of degree at most five"
    assert spots[s].state == "removed"


def test_a_record_no_compile_carried_is_found_by_its_label_else_its_fingerprint_else_on_a_removed_statement(
    q: Quilt,
) -> None:
    labelled, plain = q.comment(), q.comment(statement=2, quote="two leaves")
    q.edit(LEMMA, LEMMA.replace("Every", "Each"))
    q.edit("\\begin{lemma}\nA tree", "\\begin{lemma}\nIndeed a tree")
    q.compile()
    (q.out / records.PLACED).unlink()  # as for records a co-author filed, which no compile here carried
    spots = q.spots()
    assert (spots[labelled].state, spots[labelled].statement) == ("placed", "0") and spots[plain].state == "removed"


ALIKE = "Prove the claim by induction on the number of steps taken by the walk."

#: An outline of sections, each its name and its units, `T` the words `ALIKE` and any other letter words of its own; the one of its `T` a record is filed on; the outlines saved after; the `T` it is on then, None where it has lost its place; and whether only the comparison of each two texts can say so.
CASES: dict[str, tuple[str, int, list[str], int | None, bool]] = {
    "deleted": ("S:TxT", 0, ["S:xT"], None, False),
    "deleted, then a copy written in another section": ("S:TxT U:y", 0, ["S:xT U:y", "S:xT U:yT"], None, False),
    "moved to another section in one save": ("S:TxT U:y", 0, ["S:xT U:yT"], None, False),
    "one of three deleted, then a copy": ("S:TxT U:T V:y", 0, ["S:xT U:T V:y", "S:xT U:T V:yT"], None, False),
    "all three deleted, then a copy": ("S:T U:T V:T W:y", 0, ["S:x U:z V:w W:y", "S:x U:z V:w W:yT"], None, False),
    "the first of two sections called alike": ("S:T S:Tx", 0, ["S:y S:Tx"], None, False),
    "deleted, and the other reworded": ("S:Tx U:T", 0, ["S:x U:y"], None, False),
    "deleted and put back": ("S:TxT U:y", 0, ["S:xT U:y", "S:TxT U:y"], 0, False),
    "deleted with its section and put back": ("S:T U:xT", 0, ["U:xT", "S:T U:xT"], 0, False),
    "the other reworded": ("S:Tx U:T", 0, ["S:Tx U:y"], 0, True),
    "the two sections swapped": ("S:T U:T", 0, ["U:T S:T"], 1, False),
    "a copy written, then it deleted": ("S:Tx", 0, ["S:TxT", "S:xT"], None, True),
    "once, and moved": ("S:Tx U:y", 0, ["S:x U:yT"], 0, False),
}


def outlined(kind: str, outline: str) -> str:
    """The outline as a file of `kind`: a note, or LaTeX whose units are paragraphs (`tex`) or lemmas with no label (`lemma`)."""
    head, unit = {"md": ("## Part %s", "%s"), "org": ("* Part %s", "%s"), "tex": ("\\section{Part %s}", "%s"), "lemma": ("\\section{Part %s}", "\\begin{lemma}\n%s\n\\end{lemma}")}[kind]  # fmt: skip
    parts = []
    for section in outline.split():
        name, units = section.split(":")
        parts += [head % name, *(unit % (ALIKE if x == "T" else f"The case {x} is left to the reader of part {x}.") for x in units)]  # fmt: skip
    text = "\n\n".join(parts) + "\n"
    return text if kind in ("md", "org") else SOURCE[: SOURCE.index("\\begin{document}")] + f"\\begin{{document}}\n{text}\\end{{document}}\n"  # fmt: skip


@pytest.mark.parametrize("mode", ["each save seen", "only the last seen", "cache wiped", "filed before"])
@pytest.mark.parametrize("kind", ["md", "org", "tex", "lemma"])
def test_a_record_on_words_that_stand_more_than_once_is_never_on_another_of_them(
    tmp_path: Path, kind: str, mode: str
) -> None:
    """Through each of `CASES`, its comment and its suggestion stand on their own words or have lost their place, and Keep changes those or is refused; `filed before`, the log does not say where those that read alike stood."""
    wrong = {}
    for k, (case, (first, n, later, want, compared)) in enumerate(CASES.items()):
        if compared and mode in ("only the last seen", "cache wiped") or (case, kind) == ("once, and moved", "tex"):
            continue
        root = tmp_path / str(k)
        root.mkdir()
        q = Quilt(root, outlined(kind, first)) if kind in ("tex", "lemma") else None
        quilt, rel = (q.root, q.document) if q else (root, f"n.{kind}")
        if q is None:
            (root / "quilt.toml").touch()

        def seen(text: str, quilt: Path = quilt, rel: str = rel, q: Quilt | None = q) -> Path:
            (quilt / rel).write_text(text)
            if q is None:
                os.utime(quilt / rel, (time.time() - 60,) * 2)
                return records.seen(quilt, rel)
            q.compile()
            return q.out

        out = seen(outlined(kind, first))
        now = records.compiled(out, rel)
        units = now.results if kind == "lemma" else now.prose.paragraphs
        own = [j for j, u in enumerate(units) if ALIKE in u.text][n]
        key = str(own) if kind == "lemma" else f"p{own}"
        c = records.file_comment(quilt, rel, now, key, "Why?", quote="induction", by="person").id
        s = records.file_suggestion(quilt, rel, now, key, "steps taken", "steps made", by="agent").id
        if mode == "filed before":
            for log in (quilt / records.COMMENTS, quilt / records.SUGGESTIONS):
                log.write_text(re.sub(r', "alike": \[\[.*?\]\]', "", log.read_text()))
        for x in later[-1:] if mode == "only the last seen" else later:
            if mode == "cache wiped":
                shutil.rmtree(out if q else fence.cache_dir() / "notes", ignore_errors=True)
            out = seen(outlined(kind, x))
        now, spots = records.place(quilt, rel, out)
        assert now is not None
        text = (quilt / rel).read_text()
        got = []
        for r, words in ((c, "induction"), (s, "steps taken")):
            u, span = now.unit(spots[r].statement), spots[r].span
            got.append(None if u is None or span is None else text[: u.offset + span[0] + len(words)].count(words) - 1)
        try:
            records.keep(quilt, rel, out, s, by="person")
            got.append((quilt / rel).read_text().split("steps made")[0].count("steps taken"))
        except records.Refused:
            got.append(None)
        if got != [want] * 3:
            wrong[case] = got
    assert wrong == {}


def test_records_on_a_proof_and_on_prose_stand_on_their_words_through_edits_above_and_beside_them(
    tmp_path: Path,
) -> None:
    q = Quilt(tmp_path, PROSE)
    words = {
        "0/0": "its last vertex",  # the lemma's proof
        "p0": "before any section begins",  # the front matter
        "p1": "finite and simple",  # Section 1's first paragraph
        "p2": "their lengths",  # its second
    }
    notes = {k: q.comment(k, quote=w) for k, w in words.items()}
    s = q.suggest("0/0", "a longest path", "a maximal path"), q.suggest("p2", "their lengths", "their parities")
    on = json.loads((q.root / records.COMMENTS).read_text().splitlines()[2])["on"]
    assert (on["env"], on["section"], on["paragraph"]) == ("prose", ["section", "sec:graphs", "Graphs"], 0)
    q.edit("\\label{sec:graphs}\n", "\\label{sec:graphs}\nA paragraph put in above.\n\n")
    q.edit("\\begin{proof}\n", "\\begin{proof}\nA first step put in above.\n\n")
    q.edit("\\begin{document}\n", "\\begin{document}\nA line put in above.\n\n")
    q.edit("Front words of the paper,", "These are the front words of the paper,")
    q.edit("A second paragraph about cycles", "Here is another paragraph, about cycles")
    q.edit("Take a longest path and look", "Take a longest path, then look")
    q.compile()
    spots = q.spots()
    assert {k: (spots[n].state, quoted(q, spots[n])) for k, n in notes.items()} == {
        k: ("placed", w) for k, w in words.items()
    }
    assert [spots[x].state for x in s] == ["placed", "placed"]
    assert [q.now().unit(spots[n].statement).key for n in notes.values()] == ["0/0", "p1", "p3", "p4"]  # type: ignore[union-attr]

    text = q.main.read_text()
    q.edit("Every graph here is finite and simple, and we say so once.\n\n", "")
    q.edit(text[text.index("\\begin{proof}") : text.index("\\end{proof}\n") + 12], "")
    q.compile()
    spots = q.spots()
    assert [spots[notes[k]].state for k in ("0/0", "p1")] == ["removed", "removed"] and spots[s[0]].state == "removed"
    assert [spots[notes[k]].state for k in ("p0", "p2")] == ["placed", "placed"]


def test_a_record_on_a_proof_or_prose_no_compile_carried_is_found_by_its_result_or_its_section(tmp_path: Path) -> None:
    q = Quilt(tmp_path, PROSE)
    proof, prose = q.comment("0/0", quote="its last vertex"), q.comment("p1", quote="finite and simple")
    q.edit("\\label{sec:graphs}\n", "\\label{sec:graphs}\nA paragraph put in above.\n\n")
    q.edit(LEMMA, LEMMA.replace("Every", "Each"))
    q.compile()
    (q.out / records.PLACED).unlink()  # as for records a co-author filed, which no compile here carried
    spots = q.spots()
    assert (spots[proof].statement, quoted(q, spots[proof])) == ("0/0", "its last vertex")
    assert (spots[prose].statement, quoted(q, spots[prose])) == ("p2", "finite and simple")


@pytest.mark.parametrize(
    "text, unit, old, before, after",
    [
        (SOURCE, "0", "an even cycle", "graph with minimum", "graph of minimum"),  # a labelled result
        (PROSE, "0/0", "its last vertex", "Take a longest", "Now take a longest"),  # a proof
    ],
)
def test_an_edit_stands_alike_from_a_cold_cache_where_its_statement_changed_elsewhere(
    tmp_path: Path, text: str, unit: str, old: str, before: str, after: str
) -> None:
    q = Quilt(tmp_path, text)
    s = q.suggest(unit, old=old, new="the new words")
    q.edit(before, after)
    q.compile()
    warm = q.spots()[s]
    assert warm.state == "placed" and quoted(q, warm) == old
    (q.out / records.PLACED).unlink()  # a fresh clone, or a cache cleared
    assert q.spots()[s] == warm
    q.compile()
    assert q.spots()[s] == warm


@pytest.mark.parametrize(
    "text, words",
    [(SOURCE, "Every planar graph"), (PROSE, "Every graph here")],  # an unlabelled result, and a paragraph
)
def test_a_keep_records_its_unit_s_new_fingerprint_so_a_sibling_edit_finds_it_from_a_cold_cache_and_a_hand_edit_does_not(
    tmp_path: Path, text: str, words: str
) -> None:
    q = Quilt(tmp_path, text)
    n = q.now()
    unit = str(next(i for i, r in enumerate(n.results) if words in r.text)) if text == SOURCE else ""
    unit = unit or next(f"p{j}" for j, g in enumerate(n.prose.paragraphs) if words in g.text)
    first = q.suggest(unit, old="Every", new="Each")
    second = q.suggest(unit, old=words.split()[-1], new="graph, simple,")
    records.keep(q.root, "main.tex", q.out, first, by="person")
    q.compile()
    (q.out / records.PLACED).unlink()  # a fresh clone, or a cache cleared
    assert q.spots()[second].state == "placed" and quoted(q, q.spots()[second]) == words.split()[-1]
    assert len(json.loads((q.root / records.SUGGESTIONS).read_text().splitlines()[-1])[records.UNIT]) == 2
    q.edit(f"Each {' '.join(words.split()[1:])}", f"Each one {' '.join(words.split()[1:])}")  # by hand
    q.compile()
    (q.out / records.PLACED).unlink()
    assert q.spots()[second].state == "removed"  # loom recorded no hand edit, and searches for nothing


def test_places_kept_without_look_alikes_still_carry_a_record_whose_paragraph_was_edited_by_hand(
    tmp_path: Path,
) -> None:
    q = Quilt(tmp_path, PROSE)
    unit = next(f"p{j}" for j, g in enumerate(q.now().prose.paragraphs) if "Every graph here" in g.text)
    s = q.suggest(unit, old="here", new="below")
    q.edit("Every graph here", "Each graph here")
    q.compile()
    kept = json.loads((q.out / records.PLACED).read_text())
    for spot in kept["records"].values():
        del spot[records.ALIKE]
    (q.out / records.PLACED).write_text(json.dumps(kept))
    assert quoted(q, q.spots()[s]) == "here"
    q.compile()
    assert quoted(q, q.spots()[s]) == "here"


@pytest.mark.parametrize("statement, old", [(0, "an even cycle"), (2, "two leaves")])  # labelled, and not
def test_an_edit_kept_and_undone_stands_again_where_its_statement_changed_elsewhere_since_it_was_filed(
    q: Quilt, statement: int, old: str
) -> None:
    s = q.suggest(statement, old=old, new="the new words")
    q.edit("graph with minimum", "graph of minimum")
    q.edit("A tree on n vertices", "A tree with n vertices")
    q.compile()
    warm = q.spots()[s]
    records.keep(q.root, "main.tex", q.out, s, by="person")
    q.compile()
    records.undo(q.root, s, by="person")
    q.compile()
    assert warm.state == "placed" and q.spots()[s] == warm


# ---------------------------------------------------------------- Keep and undo


def test_keep_writes_only_the_new_text_and_undo_puts_back_the_exact_bytes(q: Quilt) -> None:
    s = q.suggest()
    act = records.keep(q.root, "main.tex", q.out, s, by="person")
    assert q.main.read_text() == SOURCE.replace("an even cycle", "a cycle of even length")
    assert records.read(q.root).suggestions[s].kept == act
    with pytest.raises(Refused) as no:
        records.keep(q.root, "main.tex", q.out, s, by="person")
    assert no.value.code == "kept"
    records.undo(q.root, s, by="person")
    assert q.main.read_bytes() == SOURCE.encode() and records.read(q.root).suggestions[s].kept == ""
    events = [json.loads(x)["event"] for x in (q.root / records.SUGGESTIONS).read_text().splitlines()]
    assert events == ["filed", "kept", "undone"]
    with pytest.raises(Refused) as no:
        records.undo(q.root, s, by="person")
    assert no.value.code == "not-kept"


@pytest.mark.parametrize("mine", ["a cycle of even length at last", ""])  # an edit, and one that deletes
def test_an_edited_keep_writes_the_person_s_text_records_it_beside_the_agent_s_and_undo_takes_it_out(
    q: Quilt, mine: str
) -> None:
    s = q.suggest()
    records.keep(q.root, "main.tex", q.out, s, by="person", new=mine)
    assert q.main.read_text() == SOURCE.replace("an even cycle", mine)
    kept = records.read(q.root).suggestions[s]
    assert (kept.new, kept.edited) == ("a cycle of even length", mine)
    assert json.loads((q.root / records.SUGGESTIONS).read_text().splitlines()[-1])[records.EDITED] == mine
    records.undo(q.root, s, by="person")
    assert q.main.read_bytes() == SOURCE.encode() and records.read(q.root).suggestions[s].edited is None
    records.keep(q.root, "main.tex", q.out, s, by="person", new="a cycle of even length")  # the agent's own text
    assert records.read(q.root).suggestions[s].edited is None
    assert records.EDITED not in json.loads((q.root / records.SUGGESTIONS).read_text().splitlines()[-1])


def test_an_edited_keep_cut_short_before_its_event_is_logged_is_logged_with_the_person_s_text(
    q: Quilt, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = q.suggest()
    journal = door.append
    monkeypatch.setattr(door, "append", lambda path, entry: (_ for _ in ()).throw(KeyboardInterrupt) if entry.get("event") == "kept" else journal(path, entry))  # fmt: skip
    with pytest.raises(KeyboardInterrupt):
        records.keep(q.root, "main.tex", q.out, s, by="person", new="an odd cycle")
    monkeypatch.undo()
    records.keep(q.root, "main.tex", q.out, q.suggest(2, "two leaves", "two ends"), by="person")
    assert records.read(q.root).suggestions[s].edited == "an odd cycle"


def test_keep_and_undo_in_a_proof_and_in_prose_change_only_their_words_byte_for_byte(tmp_path: Path) -> None:
    q = Quilt(tmp_path, PROSE)
    for unit, old, new in (("0/0", "a longest path", "a maximal path"), ("p1", "finite and simple", "finite")):
        s = q.suggest(unit, old, new)
        q.edit("\\begin{document}\n", "\\begin{document}\n%% a comment put in since the last compile\n")
        before = q.main.read_bytes()
        records.keep(q.root, "main.tex", q.out, s, by="person")
        assert q.main.read_bytes() == before.replace(old.encode(), new.encode(), 1) != before
        records.undo(q.root, s, by="person")
        assert q.main.read_bytes() == before


def test_keep_finds_its_place_in_the_source_as_it_stands_since_the_last_compile(q: Quilt) -> None:
    s = q.suggest()
    q.edit("\\begin{document}\n", "\\begin{document}\nSome words added above, not yet compiled.\n")
    records.keep(q.root, "main.tex", q.out, s, by="person")
    assert q.main.read_text() == SOURCE.replace(
        "\\begin{document}\n", "\\begin{document}\nSome words added above, not yet compiled.\n"
    ).replace("an even cycle", "a cycle of even length")


@pytest.mark.parametrize(
    "old, new",
    [
        ("contains an even cycle.", "contains an odd cycle."),  # its old text gone
        ("contains an even cycle.", "contains an even cycle, or an even cycle."),  # standing twice
        ("\\end{document}", "\\begin{lemma}\\label{cycle}\nA copy.\n\\end{lemma}\n\\end{document}"),  # its label twice
    ],
)
def test_keep_refuses_a_suggestion_whose_old_text_no_longer_stands_once_at_its_place(
    q: Quilt, old: str, new: str
) -> None:
    s = q.suggest()
    q.edit(old, new)
    changed = q.main.read_bytes()
    with pytest.raises(Refused) as no:
        records.keep(q.root, "main.tex", q.out, s, by="person")
    assert no.value.code in ("stale", "conflicted") and q.main.read_bytes() == changed
    assert not door.acts(q.root)


def test_a_keep_cut_short_before_its_event_is_logged_has_it_logged_by_the_next_act(
    q: Quilt, monkeypatch: pytest.MonkeyPatch
) -> None:
    s, other = q.suggest(), q.suggest(2, "two leaves", "two ends")
    journal = door.append

    def cut(path: Path, entry: dict[str, object]) -> None:
        if path.name == records.SUGGESTIONS.name and entry["event"] == "kept":
            raise KeyboardInterrupt
        journal(path, entry)

    monkeypatch.setattr(door, "append", cut)
    with pytest.raises(KeyboardInterrupt):
        records.keep(q.root, "main.tex", q.out, s, by="person")
    monkeypatch.undo()
    assert records.read(q.root).suggestions[s].kept == ""
    records.keep(q.root, "main.tex", q.out, other, by="person")
    kept = records.read(q.root).suggestions
    assert kept[s].kept and kept[other].kept and q.main.read_text().count("a cycle of even length") == 1


# ---------------------------------------------------------------- a real paper, compiled as loom serve compiles it


@needs_tex
def test_on_relloc_records_follow_an_edit_and_keep_and_undo_change_only_what_they_say(tmp_path: Path) -> None:
    source = paper("relloc")
    if source is None:
        pytest.skip("no copy of relloc")
    quilt = tmp_path / "relloc"
    shutil.copytree(source, quilt)
    main = quilt / "draft3.tex"
    build = Build(quilt, "draft3.tex", carry=records.carry(quilt, "draft3.tex"))
    assert build.compile().ok
    now = records.compiled(build.out, "draft3.tex")
    assert now is not None and len(now.results) > 30
    i, r = next((i, r) for i, r in enumerate(now.results) if r.label and len(r.text.split()) > 30)
    words = " ".join(r.text.split()[10:14])
    if r.text.count(words) != 1:
        pytest.skip("no run of four words stands once in the chosen result")
    n = records.file_comment(quilt, "draft3.tex", now, str(i), "Is this sharp?", quote=words, by="person").id
    s = records.file_suggestion(quilt, "draft3.tex", now, str(i), words, words.upper(), by="person").id
    text = main.read_text(encoding="utf-8")
    body = text.index("\\begin{document}") + len("\\begin{document}")
    main.write_text(text[:body] + "\n\\begin{remark}\nA remark put in above everything.\n\\end{remark}\n" + text[body:])
    assert build.compile().ok
    spots = records.place(quilt, "draft3.tex", build.out)[1]
    moved = records.compiled(build.out, "draft3.tex")
    assert moved is not None and spots[n].statement is not None and spots[s].state == "placed"
    assert moved.results[int(spots[n].statement)].label == r.label
    before = main.read_bytes()
    records.keep(quilt, "draft3.tex", build.out, s, by="person")
    after = main.read_bytes()
    assert (
        after == before.replace(words.encode(), words.upper().encode(), 1)
        and after.count(words.encode()) == before.count(words.encode()) - 1
    )
    records.undo(quilt, s, by="person")
    assert main.read_bytes() == before
    assert sorted(p.name for p in quilt.iterdir()) == sorted([*(p.name for p in source.iterdir()), ".loom"])


# ---------------------------------------------------------------- through the server


class Served:
    """A build whose output is the quilt's hand-written compile: the server reads its PDF and report and finds nothing to compile."""

    def __init__(self, q: Quilt) -> None:
        self.quilt, self.document, self.out = q.root, "main.tex", q.out
        self.pdf, self.report = q.out / "main.pdf", q.out / "main.loom"
        self.pdf.write_bytes(b"%PDF 1")

    def files(self) -> dict[str, tuple[int, int]]:
        return {}

    def numbers(self) -> dict[str, str]:
        return {}

    def inputs(self) -> set[str]:
        return set()

    def compile(self, **how: object) -> Outcome:
        return Outcome(True, 0.0)

    def stop(self) -> None:
        pass


def test_the_person_files_keeps_and_undoes_through_the_server_and_only_from_its_own_page(q: Quilt) -> None:
    session = serving(Served(q), poll=0.05, look=0.05)
    session.start()
    server = listen(session, q.root, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    own = f"http://127.0.0.1:{port}"

    def post(path: str, body: dict[str, object], origin: str | None = own) -> tuple[int, dict[str, str]]:
        status, answer = _post(port, path, json.dumps(body).encode(), origin)
        return status, json.loads(answer) if answer else {}

    try:
        reported = q.now().results[0].report
        assert reported is not None
        lemma = reported.id  # its id in /api/report, which outlines only what TeX placed on a page
        status, note = post(
            "/api/comments", {"document": "main.tex", "v": 1, "result": lemma, "quote": "an even cycle", "body": "Why?"}
        )
        assert status == 201
        status, made = post(
            "/api/suggestions",
            {"document": "main.tex", "v": 1, "result": lemma, "old": "an even cycle", "new": "a cycle"},
        )
        assert status == 201
        assert (
            post("/api/suggestions", {"document": "main.tex", "v": 2, "result": lemma, "old": "an", "new": "a"})[1][
                "error"
            ]
            == "stale-pdf"
        )
        assert post("/api/comments", {"document": "main.tex", "v": 1, "result": 99, "body": "x"})[0] == 404
        assert post("/api/keep", {"document": "main.tex", "id": made["id"]}, origin="http://attacker.example")[0] == 403
        assert q.main.read_text() == SOURCE
        listed = json.loads(_get(port, "/api/records?document=main.tex&v=1")[2])
        at = q.now().results[0].text.index("an even cycle")
        assert [(n["id"], n["state"], n["result"], n["span"]) for n in listed["comments"]] == [
            (note["id"], "placed", lemma, [at, at + 13])
        ]
        assert [(s["old"], s["new"], s["state"]) for s in listed["suggestions"]] == [
            ("an even cycle", "a cycle", "placed")
        ]
        status, kept = post("/api/keep", {"document": "main.tex", "id": made["id"]})
        assert status == 200 and q.main.read_text() == SOURCE.replace("an even cycle", "a cycle")
        assert post("/api/keep", {"document": "main.tex", "id": made["id"]})[1]["error"] == "kept"
        assert json.loads(_get(port, "/api/records?document=main.tex")[2])["suggestions"][0]["state"] == "kept"
        assert post("/api/undo", {"id": made["id"]})[0] == 200 and q.main.read_bytes() == SOURCE.encode()
        assert post("/api/undo", {"id": "s-aaaaaaaa"})[0] == 404 and post("/api/undo", {})[0] == 400
        assert post("/api/keep", {"document": "main.tex", "id": made["id"], "new": 3})[0] == 400
        assert post("/api/keep", {"document": "main.tex", "id": made["id"], "new": "an odd cycle"})[0] == 200
        assert q.main.read_text() == SOURCE.replace("an even cycle", "an odd cycle")
        (listed,) = json.loads(_get(port, "/api/records?document=main.tex")[2])["suggestions"]
        assert (listed["new"], listed["edited"], listed["state"]) == ("a cycle", "an odd cycle", "kept")
        assert post("/api/undo", {"id": made["id"]})[0] == 200 and q.main.read_bytes() == SOURCE.encode()
    finally:
        server.shutdown()
        server.server_close()
        session.stop()


def test_what_the_person_files_or_acts_on_carries_their_name_beside_by_and_an_agent_s_does_not(q: Quilt) -> None:
    session = serving(Served(q), poll=0.05, look=0.05)
    session.start()
    server = listen(session, q.root, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    own = f"http://127.0.0.1:{port}"

    def post(path: str, body: dict[str, object]) -> dict[str, object]:
        status, answer = _post(port, path, json.dumps(body).encode(), own)
        assert status in (200, 201), answer
        return json.loads(answer) if answer else {}

    try:
        reported = q.now().results[0].report
        assert reported is not None
        unnamed = post(
            "/api/comments", {"document": "main.tex", "v": 1, "result": reported.id, "body": "Before my name."}
        )["id"]
        post("/api/settings", {"author": {"name": "Ada Lovelace"}})
        note = post(
            "/api/comments",
            {"document": "main.tex", "v": 1, "result": reported.id, "quote": "an even cycle", "body": "Why?"},
        )["id"]
        post("/api/resolve", {"id": note})
        agent = records.file_comment(q.root, "main.tex", q.now(), "0", "An agent's.", by="agent").id
        lines = [json.loads(line) for line in (q.root / records.COMMENTS).read_text().splitlines()]
        assert [(e["id"], e["event"], e["by"], e.get("name")) for e in lines] == [
            (unnamed, "filed", "person", None),
            (note, "filed", "person", "Ada Lovelace"),
            (note, "resolved", "person", "Ada Lovelace"),
            (agent, "filed", "agent", None),
        ]
        logs = records.read(q.root)
        assert logs.problems == [] and logs.comments[note].name == "Ada Lovelace" and logs.comments[agent].name == ""
        post("/api/reopen", {"id": note})
        shown = {
            n["id"]: (n["by"], n["name"])
            for n in json.loads(_get(port, "/api/records?document=main.tex&v=1")[2])["comments"]
        }
        assert shown == {unnamed: ("person", ""), note: ("person", "Ada Lovelace"), agent: ("agent", "")}
    finally:
        server.shutdown()
        server.server_close()
        session.stop()
