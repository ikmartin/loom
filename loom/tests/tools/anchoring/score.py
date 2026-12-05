"""Score the anchoring rules (`loom.anchoring`) on v0.1's anchoring scenarios: its unit cases, and its harness's co-author edits replayed as data on real papers.

Usage: uv run python tests/tools/anchoring/score.py [PAPER ...] [--thresholds 0.3,0.4,0.5,0.6,0.7] [--v01 RUN_DIR] [--by-scenario]

A PAPER is a directory holding a paper's source; its main file is the one top-level `.tex` with a `\\documentclass`, or name it as `DIR:MAIN.tex`. Papers are read, never written. The statements are found by a light reader here, standing in for TeX's report: theorem-like environments as the preamble declares them, proofs, sections and paragraphs of prose. They are laid out as loom lays out a compile for `anchoring.place` (`version`): the results; each result's proofs, those right after it; and the prose, headings and paragraphs, a proof that follows no result read as a paragraph. On each, the harness's targets get a quoted note, a whole note, a two-word note and a suggested edit on the quote; each scenario changes the statements as the harness changed the files, and every record is judged against where its statement and its words really are, its counts given for each layer, results, proofs and prose, and in all. A file renamed, split or backed up changes no statement TeX reports, and an `\\input` commented out is a file this reader cannot follow, so those scenarios are left out, here and in v0.1's counts.

`--v01 RUN_DIR` reads v0.1's harness results for the same papers (`run.py`'s `<paper>.json`, run at the tag `v0.1`) and prints the same counts for them.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from collections.abc import Callable
from itertools import count
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[3] / "src"))
sys.path.insert(0, str(HERE.parents[2]))

from anchoring_cases import CASES, doc  # noqa: E402
from loom.anchoring import Comment, Edit, Placement, Statement, Version, follow, place  # noqa: E402

DECLARED = re.compile(r"\\(?:newtheorem|spnewtheorem|declaretheorem(?:\[[^\]]*\])?)\*?\s*\{([^}]+)\}")
HEADING = ("section", "subsection", "subsubsection")
STATEMENTISH = ("stmt-label", "stmt-none", "eq", "id-lookalike")

Entry = dict[str, object]


# ---------------------------------------------------------------- reading a paper


def flatten(path: Path, depth: int = 0) -> str:
    """A file's text with every `\\input` and `\\include` it names put in place, comments blanked."""
    text = re.sub(r"(?<!\\)%[^\n]*", "", path.read_text(encoding="utf-8", errors="replace"))
    if depth > 5:
        return text

    def put(m: re.Match[str]) -> str:
        name = path.parent / m.group(1).strip()
        found = next((p for p in (name, name.with_name(name.name + ".tex")) if p.is_file()), None)
        return flatten(found, depth + 1) if found and found.suffix in (".tex", "") else m.group(0)

    return re.sub(r"\\(?:input|include)\s*\{([^}]+)\}", put, text)


def _close(text: str, at: int, env: str) -> tuple[int, int]:
    """Where `\\end{env}` closes the environment whose `\\begin` ends at `at`: its start and end."""
    depth = 1
    for m in re.finditer(r"\\(begin|end)\{" + re.escape(env) + r"\}", text[at:]):
        depth += 1 if m.group(1) == "begin" else -1
        if depth == 0:
            return at + m.start(), at + m.end()
    return len(text), len(text)


def _label(text: str) -> str:
    """A statement's own label: the first `\\label` before any environment inside it."""
    m = re.search(r"\\label\{([^}]*)\}", text)
    return m.group(1) if m and "\\begin{" not in text[: m.start()] else ""


def read_paper(given: str) -> list[Entry]:
    """The statements, sections and paragraphs of a paper's body, in reading order, as entries the scenarios change."""
    where, _, named = given.partition(":")
    root = Path(where)
    mains = [
        p for p in sorted(root.glob("*.tex")) if "\\documentclass" in p.read_text(encoding="utf-8", errors="replace")
    ]
    main = root / named if named else mains[0]
    text = flatten(main)
    styles = "".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(root.glob("*.sty")))
    names = set(DECLARED.findall(text + styles)) | {"proof"}
    body = text[text.find("\\begin{document}") + len("\\begin{document}") :]
    cut = [
        m.start()
        for m in re.finditer(r"\\end\{document\}|\\bibliography\{|\\begin\{thebibliography\}|\\printbibliography", body)
    ]
    body = body[: min(cut)] if cut else body
    pattern = re.compile(
        r"\\begin\{(" + "|".join(map(re.escape, sorted(names))) + r")\}|\\(" + "|".join(HEADING) + r")\*?\s*\{"
    )
    out: list[Entry] = []
    pos = 0

    def prose(upto: int) -> None:
        for piece in re.split(r"\n\s*\n", body[pos:upto]):
            if len(re.findall(r"[A-Za-z]{2,}", piece)) >= 3:
                out.append({"env": "para", "text": piece.strip(), "label": ""})

    while m := pattern.search(body, pos):
        prose(m.start())
        if m.group(1):
            start, end = _close(body, m.end(), m.group(1))
            inner = body[m.end() : start]
            out.append({"env": m.group(1), "text": inner, "label": _label(inner)})
            pos = end
        else:
            depth, i = 1, m.end()
            while i < len(body) and depth:
                depth += {"{": 1, "}": -1}.get(body[i], 0)
                i += 1
            lab = re.match(r"\s*\\label\{([^}]*)\}", body[i:])
            out.append({"env": m.group(2), "text": body[m.end() : i - 1], "label": lab.group(1) if lab else ""})
            pos = i + (lab.end() if lab else 0)
    prose(len(body))
    for uid, e in enumerate(out):
        e["uid"] = uid
    return out


def version(entries: list[Entry]) -> tuple[Version, list[Statement]]:
    """A version's entries as loom lays out a compile, in one reading order: its results; each result's proofs, those right after it, keyed `RESULT/K`; and its prose, a paragraph (or a proof following no result) in the heading before it, a heading's text its title. Also each entry's statement, in the entries' order."""
    seen: Counter[str] = Counter()
    keyed: list[tuple[str, str, str]] = []  # key, layer, section
    owner = section = ""
    for e in entries:
        env = str(e["env"])
        if env == "proof" and owner:
            keyed.append((f"{owner}/{seen[owner]}", "proof", ""))
            seen[owner] += 1
            continue
        seen[env] += 1
        key = f"{env}:{seen[env]}"
        layer = "prose" if env in ("proof", "para", *HEADING) else "result"
        owner, section = key if layer == "result" else "", key if env in HEADING else section
        keyed.append((key, layer, section if env in ("proof", "para") else ""))
    made = [
        Statement(
            key,
            "para" if e["env"] == "proof" and layer == "prose" else str(e["env"]),
            str(e["text"]),
            n,
            str(e["label"]),
            section,
        )
        for n, ((key, layer, section), e) in enumerate(zip(keyed, entries, strict=True))
    ]
    layers = [layer for _, layer, _ in keyed]
    proofs: dict[str, list[Statement]] = {s.key: [] for s, layer in zip(made, layers, strict=True) if layer == "result"}
    for s, layer in zip(made, layers, strict=True):
        if layer == "proof":
            proofs[s.key.rpartition("/")[0]].append(s)
    results = [s for s, layer in zip(made, layers, strict=True) if layer == "result"]
    prose = [s for s, layer in zip(made, layers, strict=True) if layer == "prose"]
    return Version(results, proofs, prose), made


# ---------------------------------------------------------------- targets and records


def _window(text: str, n: int = 6) -> str:
    """A run of `n` plain words standing once in `text`, nearest its middle; '' when there is none."""
    toks = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    order = sorted(range(max(0, len(toks) - n + 1)), key=lambda i: abs(i - len(toks) // 2))
    for i in order:
        a, b = toks[i][0], toks[i + n - 1][1]
        if re.fullmatch(r"[A-Za-z][A-Za-z,.;:' -]*", text[a:b].replace("\n", " ")) and text.count(text[a:b]) == 1:
            return text[a:b]
    return ""


def _spread(items: list[int], k: int) -> list[int]:
    return items if len(items) <= k else [items[int((i + 1) * len(items) / (k + 1))] for i in range(k)]


EXERCISES: list[tuple[str, str, str]] = [
    ("{env}", "Exercise: show that every finite tree with at least two vertices has a leaf.", "ex-9X01"),
    ("proof", "", ""),
    ("{env}", "Exercise: show that the complete graph on five vertices is not planar.", "ex-9X02"),
    ("proof", "", ""),
    ("{env}", "Every planar graph is five colourable, by a counting argument on degrees.", "ex-9X03"),
    (
        "proof",
        "Induct on vertices: a vertex of degree at most five exists, remove it, colour the rest, and recolour along a Kempe chain.",
        "",
    ),
    (
        "proof",
        "Use the discharging method with charges six minus degree on every vertex, and reduce to unavoidable configurations.",
        "",
    ),
    (
        "{env}",
        "Let f be a morphism of finite dimensional vector spaces over k of equal dimension. If f is injective then f is an isomorphism.",
        "ex-9X04",
    ),
    (
        "{env}",
        "Let f be a morphism of finite dimensional vector spaces over k of equal dimension. If f is surjective then f is an isomorphism.",
        "",
    ),
]


def targets(entries: list[Entry]) -> list[tuple[str, int, str]]:
    """The harness's targets, as (kind, uid, quote), picked from the paper's own statements before its exercises are put at the end of the body."""
    envs = [str(e["env"]) for e in entries]
    own = len(entries)
    owner = next(
        (
            envs[i]
            for i in range(len(envs) - 1)
            if envs[i] not in ("proof", "para", *HEADING) and envs[i + 1] == "proof"
        ),
        "",
    )
    if owner:
        for env, text, label in EXERCISES:
            entries.append({"env": env.format(env=owner), "text": text, "label": label, "uid": len(entries)})
    envs = [str(e["env"]) for e in entries]
    stmt = [i for i in range(own) if envs[i] not in ("proof", "para", *HEADING)]
    after = [i for i in range(1, own) if envs[i] == "proof" and envs[i - 1] not in ("proof", "para", *HEADING)]
    alone = [i for i in range(own) if envs[i] == "proof" and i not in after]
    words = [len(str(e["text"]).split()) for e in entries]
    paras: dict[bool, list[int]] = {True: [], False: []}
    head = None
    for i, env in enumerate(envs[:own]):
        head = i if env in HEADING else head
        if env == "para" and head is not None and words[i] > 30:
            paras[bool(entries[head]["label"])].append(i)
    picked = [
        *(("stmt-label", i) for i in _spread([i for i in stmt if entries[i]["label"]], 3)),
        *(("stmt-none", i) for i in _spread([i for i in stmt if not entries[i]["label"]], 2)),
        *(("proof-of-label", i) for i in _spread([i for i in after if entries[i - 1]["label"]], 1)),
        *(("proof-of-none", i) for i in _spread([i for i in after if not entries[i - 1]["label"]], 1)),
        *(("proof-alone", i) for i in _spread([i for i in alone if words[i] > 8], 3)),
        *(("sec-label", i) for i in _spread(paras[True], 1)),
        *(("sec-none", i) for i in _spread(paras[False], 1)),
        *(
            ("eq", i)
            for i in [next((i for i in stmt if re.search(r"\\begin\{equation\}\\label", str(entries[i]["text"]))), -1)]
            if i >= 0
        ),
        *(
            ("master", i)
            for i in [next((i for i, env in enumerate(envs) if env in HEADING), 0)]
            if i > 0 and envs[0] == "para"
        ),
    ]
    empty = [i for i in alone if words[i] <= 2]
    out = [(kind, i, _window(str(entries[i]["text"]))) for kind, i in picked]
    if len(empty) >= 2:
        out.append(("proof-empty", empty[len(empty) // 2], ""))
    for label, kind, step in (("ex-9X02", "id-empty", 1), ("ex-9X03", "id-proof", 1), ("ex-9X04", "id-lookalike", 0)):
        i = next((i for i, e in enumerate(entries) if e["label"] == label), -1)
        if i >= 0:
            out.append((kind, i + step, "" if kind == "id-empty" else _window(str(entries[i + step]["text"]))))
    for n, (kind, i, quote) in enumerate(out):
        if kind == "eq":
            text = str(entries[i]["text"])
            m = re.search(r"\\begin\{equation\}\\label\{[^}]*\}\s*([^\n]{8,40})", text)
            out[n] = (kind, i, m.group(1).rstrip() if m and text.count(m.group(1).rstrip()) == 1 else quote)
    return [
        (kind, int(entries[i]["uid"]), quote) for kind, i, quote in out if quote or kind in ("proof-empty", "id-empty")
    ]


def records(
    entries: list[Entry], picked: list[tuple[str, int, str]]
) -> tuple[list[Comment], list[Edit], dict[str, tuple[str, int, str]]]:
    """A quoted, a whole and a two-word note and an edit on each target, filed on the first version; and each record's target."""
    at = {e["uid"]: s for e, s in zip(entries, version(entries)[1], strict=True)}
    notes, edits, of = [], [], {}
    for t in picked:
        kind, uid, quote = t
        s = at[uid]
        notes.append(Comment(f"{uid}:w", s.key))
        of[f"{uid}:w"] = (kind, uid, "")
        if not quote:
            continue
        start = s.text.find(quote)
        notes.append(Comment(f"{uid}:q", s.key, quote, (start, start + len(quote))))
        edits.append(Edit(f"{uid}:e", s.key, quote, quote + "X", start))
        of[f"{uid}:q"] = of[f"{uid}:e"] = t
        short = next(
            (
                " ".join(quote.split()[:k])
                for k in range(2, len(quote.split()))
                if s.text.count(" ".join(quote.split()[:k])) == 1
            ),
            "",
        )
        if short:
            notes.append(Comment(f"{uid}:s", s.key, short, (start, start + len(short))))
            of[f"{uid}:s"] = (kind, uid, short)
    return notes, edits, of


# ---------------------------------------------------------------- the harness's co-author edits, as data

Step = Callable[[list[Entry], list[tuple[str, int, str]]], list[Entry]]


def _ix(es: list[Entry], uid: int) -> int:
    return next((i for i, e in enumerate(es) if e["uid"] == uid), -1)


NEW = count(10_000)


def _new(es: list[Entry], env: str, text: str, label: str = "") -> Entry:
    return {"env": env, "text": text, "label": label, "uid": next(NEW)}


def _with_proofs(es: list[Entry], i: int) -> int:
    """The end of the statement at `i` with the proofs right after it."""
    j = i + 1
    while j < len(es) and es[j]["env"] == "proof" and es[i]["env"] != "proof":
        j += 1
    return j


def _stmts(ts: list[tuple[str, int, str]], kinds: tuple[str, ...] = STATEMENTISH) -> list[tuple[str, int, str]]:
    return [t for t in ts if t[0] in kinds]


def insert_above(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    first = min(_ix(es, uid) for _, uid, _ in ts if _ix(es, uid) >= 0)
    block: list[Entry] = []
    for env in dict.fromkeys(
        str(es[_ix(es, uid) - (k.startswith("proof-of"))]["env"])
        for k, uid, _ in ts
        if k in (*STATEMENTISH, "proof-of-label", "proof-of-none")
    ):
        block += [_new(es, env, "A new result a co-author added above."), _new(es, "proof", "Its short proof.")]
    if any(k == "proof-empty" for k, _, _ in ts):
        block.append(_new(es, "proof", ""))
    if any(k == "proof-alone" for k, _, _ in ts):
        block.append(_new(es, "proof", "A new answer a co-author added above."))
    return es[:first] + block + es[first:]


def insert_section(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    at = next((i for i, e in enumerate(es) if e["env"] == "section"), 0)
    return (
        es[:at]
        + [
            _new(es, "section", "A section a co-author added"),
            _new(es, "para", "Some words of the new section, put in above."),
        ]
        + es[at:]
    )


def light(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    for _, uid, _ in ts:
        if (i := _ix(es, uid)) >= 0:
            es[i] = {
                **es[i],
                "text": str(es[i]["text"]).rstrip()
                + (
                    " Indeed, a co-author added this sentence."
                    if str(es[i]["text"]).strip()
                    else "The person's own answer, written in."
                ),
            }
    return es


def heavy(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    for _, uid, quote in ts:
        if (i := _ix(es, uid)) >= 0 and quote:
            labels = "".join(re.findall(r"\\label\{[^}]*\}", str(es[i]["text"]).replace(quote, "")))
            es[i] = {
                **es[i],
                "text": f"Rewritten by a co-author: the argument now runs differently, and {quote} in the new wording, with more words after.{labels}",
            }
    return es


def quote_edited(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    for _, uid, quote in ts:
        if (i := _ix(es, uid)) >= 0 and quote:
            es[i] = {**es[i], "text": str(es[i]["text"]).replace(quote, "words a co-author wrote instead")}
    return es


def move(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    for kind, uid, _ in _stmts(ts, (*STATEMENTISH, "proof-of-label", "proof-of-none", "proof-alone", "proof-empty")):
        i = _ix(es, uid) - kind.startswith("proof-of")
        j = i + 1 if kind in ("proof-alone", "proof-empty") else _with_proofs(es, i)
        es = es[:i] + es[j:] + es[i:j]
    return es


def move_section(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    for _, uid, _ in _stmts(ts, ("sec-label", "sec-none")):
        i = max(k for k in range(_ix(es, uid) + 1) if es[k]["env"] in HEADING)
        j = next(
            (k for k in range(i + 1, len(es)) if es[k]["env"] in HEADING[: HEADING.index(str(es[i]["env"])) + 1]),
            len(es),
        )
        rest = es[:i] + es[j:]
        heads = [k for k, e in enumerate(rest) if e["env"] == "section"]
        later = [k for k in heads if k >= i]
        to = later[-1] if later else (heads[0] if heads else 0)
        es = rest[:to] + es[i:j] + rest[to:]
    return es


def rename_label(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    old = {str(es[_ix(es, uid)]["label"]) for _, uid, _ in ts if _ix(es, uid) >= 0} - {""}
    old |= {
        m
        for _, uid, _ in _stmts(ts, ("eq",))
        for m in re.findall(r"\\begin\{equation\}\\label\{([^}]*)\}", str(es[_ix(es, uid)]["text"]))
    }
    for i, e in enumerate(es):
        text = str(e["text"])
        for lab in old:
            text = text.replace("{" + lab + "}", "{" + lab + "-renamed}")
        es[i] = {**e, "text": text, "label": f"{e['label']}-renamed" if e["label"] in old else e["label"]}
    return es


def delete(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    for kind, uid, _ in _stmts(ts, ("stmt-label", "stmt-none", "proof-alone", "proof-empty", "id-empty", "id-proof")):
        i = _ix(es, uid)
        es = es[:i] + es[(i + 1 if kind.startswith(("proof", "id-")) else _with_proofs(es, i)) :]
    return es


def label_reused(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    for _, uid, _ in _stmts(ts, ("stmt-label",)):
        i = _ix(es, uid)
        env, label = str(es[i]["env"]), str(es[i]["label"])
        es = es[:i] + es[_with_proofs(es, i) :] + [_new(es, env, "A different result that took over the label.", label)]
    return es


def duplicate_label(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    first = min(_ix(es, uid) for _, uid, _ in ts if _ix(es, uid) >= 0)
    copies = [{**es[_ix(es, uid)], "uid": next(NEW)} for _, uid, _ in _stmts(ts, ("stmt-label",))]
    return es[:first] + copies + es[first:]


def copy_to_end(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    return es + [{**es[_ix(es, uid)], "uid": next(NEW)} for _, uid, _ in _stmts(ts, ("stmt-label", "stmt-none"))]


def swap(es: list[Entry], ts: list[tuple[str, int, str]], keep: bool = True) -> list[Entry]:
    for _, uid, _ in _stmts(ts, ("stmt-label", "stmt-none")):
        i = _ix(es, uid)
        nxt = next((k for k in range(i + 1, len(es)) if es[k]["env"] not in ("para", *HEADING)), -1)
        if nxt < 0:
            continue
        moved, rest = es[nxt], es[:i] + es[i + 1 : nxt] + es[nxt + 1 :]
        es = rest[:i] + [moved] + rest[i:] + ([es[i]] if keep else [])
    return es


def label_move(es: list[Entry], ts: list[tuple[str, int, str]]) -> list[Entry]:
    for kind, uid, _ in _stmts(ts, ("stmt-label", "sec-label", "id-lookalike")):
        i = _ix(es, uid)
        if kind == "sec-label":
            i = max(k for k in range(i + 1) if es[k]["env"] in HEADING)
        same = (
            HEADING
            if kind == "sec-label"
            else tuple(str(e["env"]) for e in es if e["env"] not in ("proof", "para", *HEADING))
        )
        nxt = next((k for k in range(i + 1, len(es)) if es[k]["env"] in same), -1)
        if nxt >= 0 and es[i]["label"]:
            es[nxt], es[i] = {**es[nxt], "label": es[i]["label"]}, {**es[i], "label": ""}
    return es


def copy_beside(es: list[Entry], ts: list[tuple[str, int, str]], below: bool) -> list[Entry]:
    for _, uid, _ in _stmts(ts, ("stmt-label", "id-lookalike")):
        i = _ix(es, uid)
        copy = {**es[i], "label": "", "uid": next(NEW)}
        es = es[: i + 1] + [copy] + es[i + 1 :] if below else es[:i] + [copy] + es[i:]
    return light(es, _stmts(ts, ("stmt-label", "id-lookalike")))


STEPS: dict[str, Step] = {
    "insert": insert_above,
    "insert_section": insert_section,
    "light": light,
    "heavy": heavy,
    "quote": quote_edited,
    "move": move,
    "move_section": move_section,
    "rename_label": rename_label,
    "delete": delete,
    "label_reused": label_reused,
    "duplicate_label": duplicate_label,
    "copy_to_end": copy_to_end,
    "swap": swap,
    "move_in": lambda es, ts: swap(es, ts, keep=False),
    "label_move": label_move,
    "copy_below": lambda es, ts: copy_beside(es, ts, True),
    "copy_above": lambda es, ts: copy_beside(es, ts, False),
}

#: v0.1's scenarios (`harness.SCENARIOS`) but those on files: renaming, splitting or backing up a file changes no statement, and an input commented out is not read here.
SCENARIOS = {
    "insert-above": ["insert"],
    "insert-section-above": ["insert_section"],
    "light-edit": ["light"],
    "heavy-edit-keep-quote": ["heavy"],
    "quoted-words-edited": ["quote"],
    "move-statement": ["move"],
    "move-section": ["move_section"],
    "rename-label": ["rename_label"],
    "delete-statement": ["delete"],
    "insert-above+light-edit": ["insert", "light"],
    "insert-above+heavy-edit": ["insert", "heavy"],
    "move-statement+light-edit": ["move", "light"],
    "rename-label+light-edit": ["rename_label", "light"],
    "label-reused": ["label_reused"],
    "duplicate-label": ["duplicate_label"],
    "copy-then-edit-original": ["copy_to_end", "light"],
    "swap": ["swap"],
    "swap+light-edit": ["swap", "light"],
    "delete+move-in": ["move_in"],
    "label-moved": ["label_move"],
    "copy-below-then-edit": ["copy_below"],
    "copy-above-then-edit": ["copy_above"],
}


# ---------------------------------------------------------------- judging


def judge(kind: str, got: Placement, truth: Statement | None, words: int | None) -> str:
    """One record's outcome: a note `right`, `wrong` (another statement), `lost` (on none while its statement stands) or `honest`; an edit `right`, `wrong` (kept at a wrong place), `lost` (stale while its words stand at its place) or `honest`."""
    if kind == "e":
        if got.state == "placed":
            return (
                "right"
                if truth is not None and got.statement == truth.key and got.span is not None and got.span[0] == words
                else "wrong"
            )
        return "lost" if truth is not None and words is not None else "honest"
    if got.statement is None:
        return "lost" if truth is not None else "honest"
    return "right" if truth is not None and got.statement == truth.key else "wrong"


#: Each target's layer, as loom keys a record on it.
LAYERS = {
    "result": ("stmt-label", "stmt-none", "eq", "id-lookalike"),
    "proof": ("proof-of-label", "proof-of-none", "id-proof", "id-empty"),
    "prose": ("sec-label", "sec-none", "master", "proof-alone", "proof-empty"),
}


def run_paper(given: str, thresholds: list[float], tally: dict[tuple[float, str], Counter[str]]) -> None:
    base = read_paper(given)
    picked = targets(base)
    notes, edits, of = records(base, picked)
    before = version(base)[0]
    layer = {kind: name for name, kinds in LAYERS.items() for kind in kinds}
    for name, steps in SCENARIOS.items():
        es = [dict(e) for e in base]
        for step in steps:
            es = STEPS[step](es, picked)
        after, made = version(es)
        where = {e["uid"]: s for e, s in zip(es, made, strict=True)}
        for t in thresholds:
            got = place(before, after, notes, edits, threshold=t)
            for rid, placed in got.items():
                kind, uid, quote = of[rid]
                truth = where.get(uid)
                stands = truth is not None and quote and "quote" not in steps and truth.text.count(quote) == 1
                words = truth.text.find(quote) if stands and truth is not None else None
                outcome = judge(rid.rsplit(":", 1)[1], placed, truth, words)
                record = "edit" if rid.endswith(":e") else "comment"
                said = [f"{record} {outcome}"]
                if record == "comment" and outcome == "right" and quote:
                    near = (
                        "right"
                        if placed.span and placed.span[0] == words
                        else "whole"
                        if placed.state == "whole"
                        else "near"
                    )
                    said.append(f"words {near}")
                for k in said:
                    tally[t, name][k] += 1
                    tally[t, layer[kind]][k] += 1


def run_cases(thresholds: list[float]) -> dict[float, Counter[str]]:
    """The ported unit cases: each whole note judged against `truth`, at each threshold."""
    out: dict[float, Counter[str]] = {t: Counter() for t in thresholds}
    for c in CASES:
        before, after = doc(*c.before), doc(*c.after)
        for t in thresholds:
            got = follow(before, after, [Comment("w", before[c.on].key)], threshold=t)["w"]
            placed = next((i for i, s in enumerate(after) if s.key == got.statement), None)
            out[t][
                "right"
                if placed is not None and placed in c.truth
                else "wrong"
                if placed is not None
                else "lost"
                if c.truth
                else "honest"
            ] += 1
    return out


def v01(run: Path, papers: list[str]) -> Counter[str]:
    """v0.1's harness results in the same terms, on the scenarios run here: a note on another block `wrong`, on none while its block and words stand `lost`; an edit kept at another block or other words `wrong`, and one unplaced but listed on another block `lost`."""
    out: Counter[str] = Counter()
    for f in sorted(run / f"{Path(p.partition(':')[0]).name}.json" for p in papers):
        for name, rows in json.loads(f.read_text())["rows"].items():
            if name not in SCENARIOS:
                continue
            for r in rows:
                record, o, d = ("edit" if r["type"] == "edit" else "comment"), r["outcome"], r.get("detail", "")
                if o == "wrong" and record == "comment":
                    o = "right" if d == "other-words" else "wrong"
                elif o == "wrong":
                    o = "wrong" if d in ("other-block", "other-words") else "lost"
                elif o in ("detached", "lost", "untouched"):
                    o = "lost" if d.startswith("miss") or o == "untouched" else "honest"
                out[f"{record} {o}"] += 1
    return out


COLUMNS = (
    "comment right",
    "comment wrong",
    "comment lost",
    "comment honest",
    "edit right",
    "edit wrong",
    "edit lost",
    "edit honest",
    "words right",
    "words near",
    "words whole",
)


def main(argv: list[str]) -> None:
    thresholds = [0.3, 0.4, 0.5, 0.6, 0.7]
    if "--thresholds" in argv:
        at = argv.index("--thresholds")
        thresholds = [float(x) for x in argv[at + 1].split(",")]
        del argv[at : at + 2]
    run = None
    if "--v01" in argv:
        at = argv.index("--v01")
        run = Path(argv[at + 1])
        del argv[at : at + 2]
    by_scenario = "--by-scenario" in argv
    papers = [a for a in argv if not a.startswith("--")]
    cases = run_cases(thresholds)
    v01_cases = Counter(c.v01 for c in CASES)
    print("ported unit cases (whole notes):", len(CASES))
    print(f"  {'v0.1':>6}  " + "  ".join(f"{k} {v01_cases[k]}" for k in ("right", "wrong", "lost", "honest")))
    for t in thresholds:
        print(f"  {t:>6}  " + "  ".join(f"{k} {cases[t][k]}" for k in ("right", "wrong", "lost", "honest")))
    if not papers:
        return
    tally: dict[tuple[float, str], Counter[str]] = {
        (t, s): Counter() for t in thresholds for s in [*SCENARIOS, *LAYERS]
    }
    for given in papers:
        run_paper(given, thresholds, tally)
    print("\nharness scenarios on", ", ".join(Path(p.partition(":")[0]).name for p in papers))
    print(f"{'':10}" + "".join(f"{c:>13}" for c in COLUMNS))
    if run is not None:
        old = v01(run, papers)
        print(f"{'v0.1':10}" + "".join(f"{old[c]:>13}" for c in COLUMNS))
    for t in thresholds:
        total = sum((tally[t, s] for s in SCENARIOS), Counter())
        print(f"{t:<10}" + "".join(f"{total[c]:>13}" for c in COLUMNS))
        for name in LAYERS:
            print(f"  {name:<8}" + "".join(f"{tally[t, name][c]:>13}" for c in COLUMNS))
    if by_scenario:
        t = 0.5 if 0.5 in thresholds else thresholds[0]
        print(f"\nby scenario at {t}")
        for s in SCENARIOS:
            print(f"{s:30}" + "".join(f"{tally[t, s][c]:>6}" for c in COLUMNS))


if __name__ == "__main__":
    main(sys.argv[1:])
