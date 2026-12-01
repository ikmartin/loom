"""Prepare, inspect and incorporate an agent document's changes without accepting mathematics."""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import shlex
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from loom import own
from loom.clock import stamp
from loom.history.ledger import History, append_entry, load_history
from loom.history.steps import free_name, plan_freeze, slug, stamp_document, text_hash, write_step
from loom.paths import ADOPTION_DECISIONS, ADOPTION_PREVIEWS, documents_named, under
from loom.reshape.linearize import flatten
from loom.scan.diagnostics import gates
from loom.scan.hashing import hash_text, pair_hash
from loom.scan.labels import next_local, plain_key, rename_labels
from loom.scan.memo import Memo
from loom.scan.owntext import own_text
from loom.scan.quilt import Quilt, QuiltConfig, resolve_author
from loom.scan.scan import ScanResult, scan
from loom.sync import SyncError

_MARKER = re.compile(r"% !LOOM adopt-node: ([^\n]+)\n")
_INCLUDE = re.compile(r"\\(?:input|include|nest)\s*\{([^}]+)\}")


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _marker(key: str) -> str:
    return f"% !LOOM adopt-node: {key}\n"


def _mapped(key: str, mapping: dict[str, str]) -> str:
    head, separator, tail = key.partition("/")
    return mapping.get(key, mapping.get(head, head) + separator + tail)


def _rename(text: str, mapping: dict[str, str]) -> str:
    text = rename_labels(text, mapping)
    return _MARKER.sub(lambda match: _marker(_mapped(match[1], mapping)), text)


def _history(result: ScanResult) -> History:
    return load_history(result.quilt.history_dir)


def _shape(result: ScanResult, document: str) -> tuple[dict[str, str], dict[str, tuple[str, int, int]], dict[str, str]]:
    """Mask node bodies recursively, retaining independent statement and proof choices.

    A node with no id, keyed by its file and position (`drafting/main.tex#remark:2`) or by its label, stays in the skeleton as prose: its key differs between the document and its flat snapshot, so it can be offered only as a document-level change.
    """
    nodes = [
        n
        for n in result.nodes.values()
        if document in n.reached_by and n.kind in ("environment", "proof") and "#" not in n.key and not n.marker
    ]
    spans: dict[str, tuple[str, int, int]] = {}
    for n in nodes:
        text = result.files[n.file].text
        start = n.start
        # Node directives immediately before a statement belong to its proposal.
        while start > 0:
            at = text.rfind("\n", 0, start - 1) + 1
            if not re.fullmatch(r"\s*%\s*!LOOM[^\n]*\n?", text[at:start]):
                break
            start = at
        spans[plain_key(n.key)] = (n.file, start, n.end)
    bodies: dict[str, str] = {}
    skeletons: dict[str, str] = {}
    for file in result.expansions[document].reached:
        if file not in result.files:
            continue
        text = result.files[file].text
        entries = [(k, a, b) for k, (f, a, b) in spans.items() if f == file]

        def mask(
            a: int, b: int, owner: str | None, entries: list[tuple[str, int, int]] = entries, text: str = text
        ) -> str:
            children = [(k, lo, hi) for k, lo, hi in entries if k != owner and a <= lo and hi <= b]
            direct = [
                (k, lo, hi) for k, lo, hi in children if not any(j != k and x <= lo and hi <= y for j, x, y in children)
            ]
            value = text[a:b]
            for key, lo, hi in sorted(direct, key=lambda e: e[1], reverse=True):
                bodies[key] = rename_labels(mask(lo, hi, key), plain=True)
                value = value[: lo - a] + _marker(key) + value[hi - a :]
            return value

        skeletons[file] = rename_labels(mask(0, len(text), None), plain=True)
    return bodies, spans, skeletons


def _flat_shape(result: ScanResult, text: str, base: str) -> tuple[dict[str, str], str]:
    """`text` scanned as a document in `base`, the directory its source compiles from, beside the styles and bibliographies the quilt's documents load; its node bodies and skeleton.

    Made once for each input in use (`_shapes`): an agent copy is compared on every build, and its sides seldom change from one to the next.
    """
    # Local theorem declarations must remain visible to the scanner: every file a preamble loads, read from disk, since the scan reads a local .sty on demand and never lists it in `files`.
    loaded = {f for c in result.closures.values() for f in c.files if f not in result.masters}
    beside = {
        name: (result.quilt.root / name).read_text()
        for name in sorted(loaded | {n for n in result.files if n.endswith(".bib")})
        if (result.quilt.root / name).is_file()
    }
    key = (
        _text_digest(text),
        base,
        tuple((name, _text_digest(content)) for name, content in beside.items()),
        repr(result.quilt.config),
    )
    bodies, skeleton = _shapes.get(key, lambda: _flat_shape_made(result.quilt.config, text, base, beside))
    return dict(bodies), skeleton


def _flat_shape_made(config: QuiltConfig, text: str, base: str, beside: dict[str, str]) -> tuple[dict[str, str], str]:
    with tempfile.TemporaryDirectory(prefix="loom-adopt-shape-") as temporary:
        root = Path(temporary)
        doc = under(base, "adoption-snapshot.tex")
        (root / doc).parent.mkdir(parents=True, exist_ok=True)
        (root / doc).write_text(rename_labels(text, plain=True))
        for name, content in beside.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
        snap = scan(Quilt(root, config), copy=True)
        bodies, _, skeletons = _shape(snap, doc)
        return bodies, skeletons[doc]


def _text_digest(text: str) -> bytes:
    return hashlib.blake2b(text.encode("utf-8"), digest_size=16).digest()


#: Each shape in use, by what `_flat_shape` makes it from: the text, its base, each file copied beside it by its contents, and the quilt's config.
_shapes: Memo[tuple[bytes, str, tuple[tuple[str, bytes], ...], str], tuple[dict[str, str], str]] = Memo(built=True)


def _baseline(result: ScanResult, copy: str) -> dict[str, Any]:
    """What the copy and its document are compared from: the last adoption's or refresh's base, else the copy as made.

    An adoption whose kept version (`kept_as`, its stamp's step) was restored since is undone, so its base is passed over and the changes it took wait again.
    """
    from loom.history.acts import RESTORE

    history = _history(result)
    restored: set[int] = set()
    for entry in reversed(history.entries):
        if entry.action == RESTORE:
            put = entry.get("from")
            if isinstance(put, dict) and isinstance(put.get("step"), int):
                restored.add(put["step"])
            continue
        path = str(entry.get("to" if entry.action == "copy" else "copy", ""))
        if history.current_document(path, result.masters) != copy:
            continue
        if entry.action == "adopt" and entry.get("kept_as") in restored:
            continue
        if entry.action in ("adopt", "refresh") and entry.get("adoption_base"):
            return dict(entry.get("adoption_base"))
        if entry.action == "copy":
            recorded = history.dir / (entry.dir or "") / Path(str(entry.get("from"))).name
            from loom.section_drafts import pinned_inputs

            bodies, skeleton = _flat_shape(pinned_inputs(result, copy), recorded.read_text(), result.base_of(copy))
            return {"nodes": bodies, "document": skeleton, "mapping": {}}
    raise SyncError(f"{copy} has no recorded baseline; an agent document starts as `loom draft DOC --ai NAME`")


#: The `% !LOOM` lines a result's text may open with, which say things about it and are not its mathematics.
_LEADING_DIRECTIVES = re.compile(r"(?:[ \t]*%[ \t]*!LOOM[^\n]*\n)*")


def _mathematics(text: str) -> str:
    """A result's text without its leading `% !LOOM` lines, as the published `own_text` starts at the environment."""
    lead = _LEADING_DIRECTIVES.match(text)
    return text[lead.end() :] if lead else text


def _merge(base: str, ours: str, theirs: str) -> tuple[str, bool]:
    if ours == base or ours == theirs:
        return theirs, False
    if theirs == base:
        return ours, False
    names = ("working", "base", "proposal")
    with tempfile.TemporaryDirectory(prefix="loom-adopt-merge-") as temporary:
        paths = [Path(temporary) / name for name in names]
        for path, text in zip(paths, (ours, base, theirs), strict=True):
            path.write_text(text)
        from loom import gitprog

        # the conflict markers name each side by what it is, not by the temporary path, so the same merge reads the same every time
        labels = [arg for name in names for arg in ("-L", name)]
        try:
            if not gitprog.usable():
                raise FileNotFoundError("git")
            run = subprocess.run(["git", "merge-file", "-p", *labels, *map(str, paths)], capture_output=True)
        except FileNotFoundError:
            raise SyncError(
                "Merging the document's prose with your edits needs the git program, which is not installed; install git (loom doctor checks for it)"
            ) from None
        # git merge-file exits with the number of conflicts, capped at 127, and negative (255 to a shell) on error
        if not 0 <= run.returncode <= 127:
            raise SyncError(run.stderr.decode() or "Document merge failed")
        return run.stdout.decode(), run.returncode != 0


def _resolve(result: ScanResult, copy: str) -> tuple[str, str]:
    if copy not in result.masters:
        matches = documents_named(copy, result.masters)
        if len(matches) > 1:
            raise SyncError(f"{copy} names {len(matches)} documents, {', '.join(matches)}; give its path")
        if matches:
            copy = matches[0]
    if result.document_role(copy) != "agent":
        raise SyncError(f"{copy} is not a live agent document")
    history = _history(result)
    source = history.copy_of(copy, result.masters)
    if not source:
        # a document written straight into `.loom/agents/copies/` has no step, so no source and no bases (loom:agent-document-unrecorded)
        raise SyncError(
            f"{copy} is not a copy: no copy step made it, so it has no working document to be incorporated into or updated from; an agent document drafted from one starts as `loom draft DOC --ai NAME`"
        )
    if result.document_role(source) != "person":
        raise SyncError("The original working document is unavailable; restore it before incorporating")
    return copy, source


def comparison(result: ScanResult, copy: str) -> dict[str, Any]:
    """Describe a contribution without changing source or acceptance records.

    Parameters
    ----------
    result : ScanResult
        Current quilt scan.
    copy : str
        Agent document path, filename or unique stem.

    Returns
    -------
    dict
        Normalized comparison, baseline and revision fingerprint.
    """
    copy, source = _resolve(result, copy)
    from loom.section_drafts import check_overlap, extract, metadata

    meta = metadata(result, copy)
    scope = meta.get("scope", {"kind": "document"})
    baseline = _baseline(result, copy)
    proposed_text = rename_labels(flatten(result.quilt.root, copy, base=result.base_of(copy)).text, plain=True)
    current_text = flatten(result.quilt.root, source).text
    if scope.get("kind") == "section":
        check_overlap(result, source, scope, exclude=copy)
        proposed_text = extract(proposed_text, scope, proposal=True)
        current_text = extract(current_text, scope)
    from loom.section_drafts import pinned_inputs

    proposed, proposal_document = _flat_shape(pinned_inputs(result, copy), proposed_text, result.base_of(copy))
    current, current_document = _flat_shape(result, current_text, result.base_of(source))
    mapping = baseline.get("mapping", {})
    if mapping:
        proposed = {_mapped(k, mapping): _rename(v, mapping) for k, v in proposed.items()}
        proposal_document = _rename(proposal_document, mapping)
    changes = []
    for key in sorted(set(baseline["nodes"]) | set(proposed) | set(current)):
        base, ours, theirs = (baseline["nodes"].get(key), current.get(key), proposed.get(key))
        if ours == theirs:
            kind = "unchanged" if ours == base else "identical"
        elif theirs == base:
            kind = "author-only"
        elif ours == base:
            kind = "removed" if theirs is None else "new" if base is None else "proposal-only"
        else:
            kind = "conflict"
        # both sides changed it: merged line by line, as the prose and the preamble are, and offered only when the edits fall apart
        merged = ""
        if kind == "conflict" and ours is not None and theirs is not None:
            text, clash = _merge(base or "", ours, theirs)
            if not clash:
                kind, merged = "merged", text
        outside = base is None and key in result.nodes and source not in result.nodes[key].reached_by
        if outside and theirs is not None:
            kind = "separate-result"
        node = result.nodes.get(key)
        changes.append(
            {
                "key": key,
                "class": kind,
                "current": ours or "",
                "proposed": theirs or "",
                "base": base or "",
                "name": (node.directives.get("name") or node.title) if node else key,
                "documents": node.reached_by if node else [],
                "merged": merged,
                "offered": kind not in ("unchanged", "identical", "author-only", "conflict"),
                "math_changed": pair_hash(_mathematics(ours or "")) != pair_hash(_mathematics(merged or theirs or "")),
            }
        )
    from loom.section_drafts import split_preamble

    base_pre, base_body = split_preamble(baseline["document"])
    current_pre, current_body = split_preamble(current_document)
    proposed_pre, proposed_body = split_preamble(proposal_document)
    merged_body, conflict = _merge(base_body, current_body, proposed_body)
    merged_pre, preamble_conflict = _merge(base_pre, current_pre, proposed_pre)
    merged = current_pre + merged_body
    data = {
        "scope": scope,
        "suffix": meta.get("suffix", "-ai"),
        "context": meta.get("context"),
        "preamble_changed": proposed_pre != base_pre and proposed_pre != current_pre,
        "preamble_conflict": preamble_conflict,
        "current_preamble": current_pre,
        "proposed_preamble": proposed_pre,
        "merged_preamble": merged_pre,
        "copy": copy,
        "source": source,
        "changes": changes,
        "document_changed": proposed_body != base_body and proposed_body != current_body,
        "document_conflict": conflict,
        "current_document": current_document,
        "proposed_document": proposal_document,
        "merged_document": merged,
        "baseline": baseline,
    }
    # Pin the comparison's own inputs, so a save to an unrelated file keeps a saved choice and the preview: the copy and its baseline (in `comparison`), the target document's files and preamble, the one config key allocation reads, the history's entries for this copy, and the context's inputs. Taking it in decides again under the lock, so an id taken or a dependency changed elsewhere since is still refused there (`_incorporate`).
    from loom.history.steps import document_files

    data["fingerprint"] = _digest(
        {
            "files": {k: result.files[k].text for k in document_files(result, source) if k in result.files},
            "copy": (result.quilt.root / copy).read_text(),
            "prefix": result.quilt.config.prefix,
            "history": [e.to_dict() for e in _history(result).entries if _about_copy(e.data, copy)],
            "comparison": data,
            "preamble": result.closures[source].raw_text() if source in result.closures else None,
            "context_inputs": {
                name: hashlib.sha256((result.quilt.root / name).read_bytes()).hexdigest()
                if (result.quilt.root / name).is_file()
                else None
                for name in (meta.get("context") or {}).get("hashes", {})
                if not name.endswith(".tex")
            },
        }
    )
    return data


def _expand(text: str, bodies: dict[str, str], stack: tuple[str, ...] = ()) -> str:
    def replace(match: re.Match[str]) -> str:
        key = match[1]
        if key not in bodies:
            raise SyncError(f"{key} is missing: select its proposal or revise the document-level changes")
        if key in stack:
            raise SyncError(f"{key} has a cyclic node placement")
        return _expand(bodies[key], bodies, (*stack, key))

    return _MARKER.sub(replace, text)


def _edits(a: str, b: str) -> list[tuple[int, int, int, int]]:
    """Where `b` differs from `a`, as `(lo, hi, start, end)`: `a[lo:hi]` becomes `b[start:end]`, in order.

    Matched by lines, after the lines both share at either end, and by characters only inside a run of lines that differs: a whole paper matched character by character takes minutes for one changed sentence.
    """
    left, right = a.splitlines(keepends=True), b.splitlines(keepends=True)
    head = 0
    while head < min(len(left), len(right)) and left[head] == right[head]:
        head += 1
    tail = 0
    while tail < min(len(left), len(right)) - head and left[-1 - tail] == right[-1 - tail]:
        tail += 1
    at_a = [0]
    for line in left:
        at_a.append(at_a[-1] + len(line))
    at_b = [0]
    for line in right:
        at_b.append(at_b[-1] + len(line))
    out: list[tuple[int, int, int, int]] = []
    lines = difflib.SequenceMatcher(
        None, left[head : len(left) - tail], right[head : len(right) - tail], autojunk=False
    )
    for kind, i1, i2, j1, j2 in lines.get_opcodes():
        if kind == "equal":
            continue
        lo, hi, start, end = at_a[head + i1], at_a[head + i2], at_b[head + j1], at_b[head + j2]
        chars = difflib.SequenceMatcher(None, a[lo:hi], b[start:end], autojunk=False)
        out += [(lo + x1, lo + x2, start + y1, start + y2) for k, x1, x2, y1, y2 in chars.get_opcodes() if k != "equal"]
    return out


def _project(result: ScanResult, source: str, bodies: dict[str, str], document: str) -> dict[str, str]:
    """Restore source inclusions; merge edits crossing file boundaries require explicit reconciliation."""
    old_bodies, _, skeletons = _shape(result, source)
    root = result.quilt.root
    atomic: dict[str, str] = {}
    for file, text in skeletons.items():
        matches = list(_MARKER.finditer(text))
        if file != source and matches and not _MARKER.sub("", text).strip():
            atomic[file] = text
    representations: dict[str, str] = {}
    base = result.base_of(source)  # inclusions name files against the document's directory (P12)

    # An atomic file can contain a statement and its proofs; preserve the original inclusion as a unit.
    def flatten_spine(
        file: str, stack: tuple[str, ...] = (), preserve_atomic: bool = False
    ) -> tuple[str, list[tuple[str, int]]]:
        text = skeletons[file]
        out = ""
        locations: list[tuple[str, int]] = []
        at = 0
        for match in _INCLUDE.finditer(text):
            child = under(base, match[1] if match[1].endswith(".tex") else match[1] + ".tex")
            if child not in skeletons or child in stack:
                continue
            out += text[at : match.start()]
            locations.extend((file, i) for i in range(at, match.start()))
            if child in atomic and preserve_atomic:
                part = match[0]
                out += part
                locations.extend((file, i) for i in range(match.start(), match.end()))
            elif child in atomic:
                part = atomic[child]
                representations[part] = match[0]
                out += part
                locations.extend((file, match.start()) for _ in part)
            else:
                part, locs = flatten_spine(child, (*stack, file), preserve_atomic)
                out += part
                locations.extend(locs)
            at = match.end()
        out += text[at:]
        locations.extend((file, i) for i in range(at, len(text)))
        return out, locations

    spine, locations = flatten_spine(source)
    # The scanner's flat form may contain harmless inclusion newlines. Match its whitespace using a three-way merge.
    flat_spine = flatten(root, source, overlay=skeletons).text
    target, conflict = _merge(flat_spine, spine, document)
    if conflict:
        raise SyncError(
            "Document structure conflicts with source inclusions; reconcile the working document and refresh the comparison"
        )
    for part, inclusion in sorted(representations.items(), key=lambda row: len(row[0]), reverse=True):
        if part in target:
            target = target.replace(part, inclusion)
    current_spine, locations = flatten_spine(source, preserve_atomic=True)
    edits: dict[str, list[tuple[int, int, str]]] = {}
    for lo, hi, start, end in _edits(current_spine, target):
        covered = locations[lo:hi]
        if covered:
            file, at = covered[0]
            if covered != [(file, at + i) for i in range(len(covered))]:
                raise SyncError(
                    "Prose changes cross an inclusion boundary; reconcile the working files and reload Review"
                )
            stop = covered[-1][1] + 1
        elif lo < len(locations):
            file, at = locations[lo]
            stop = at
        else:
            file, at = locations[-1]
            at += 1
            stop = at
        edits.setdefault(file, []).append((at, stop, target[start:end]))
    for file, changes in edits.items():
        for lo, hi, text in sorted(changes, reverse=True):
            skeletons[file] = skeletons[file][:lo] + text + skeletons[file][hi:]
    overlay = {}
    for file, skeleton in skeletons.items():
        # Removing an inclusion never erases its reusable node file.
        local_bodies = {**old_bodies, **bodies} if file in atomic else bodies
        rendered = _expand(skeleton, local_bodies)
        if rendered != result.files[file].text:
            overlay[file] = rendered
    return overlay


def _not_offered(unknown: list[str], data: dict[str, Any], offered: dict[str, Any]) -> str:
    """The refusal of keys that name no change, with what the copy does offer and the command that lists it.

    A `.tex` name among the keys is a reader asking adoption to write a new document, which it never does, so that case says where the changes go instead.
    """
    copy, source = Path(data["copy"]).name, data["source"]
    lines = [f"{', '.join(unknown)}: not a result with a change in {copy}"]
    if any(k.endswith(".tex") for k in unknown):
        lines.append(
            f"Adoption revises {source}, the document {copy} was copied from; it never writes another document. Name results by key, or name none to take every change."
        )
    shown = sorted(offered)[:8]
    if shown:
        lines.append(
            f"Changed results: {', '.join(shown)}"
            + (f" and {len(offered) - len(shown)} more" if len(offered) > len(shown) else "")
        )
    lines.append(f"Run `loom adopt {copy}` to see every change.")
    return "\n".join(lines)


def prepare(
    result: ScanResult,
    copy: str,
    keys: list[str] | None = None,
    document: bool = False,
    reviewer: str | None = None,
    stage: Callable[[str], None] | None = None,
    *,
    data: dict[str, Any] | None = None,
    preamble: bool | None = None,
) -> dict[str, Any]:
    """Pin the exact selected patch for inspection before any author-file write.

    Parameters
    ----------
    result : ScanResult
        Current quilt scan.
    copy : str
        Agent document path or unique name.
    keys : list of str, optional
        Canonical node keys to use; None selects all offered nodes.
    document : bool, default False
        Include proposed prose and ordering.
    reviewer : str, optional
        Reviewer identity; defaults to the local author.
    stage : callable, optional
        Told each stage as it begins, for a progress line (`report.Progress.next_stage`).
    data : dict, optional
        A `comparison` already made for this copy in the same request; default compare afresh.
    preamble : bool, optional
        Include the proposed preamble; default `document`, except for a section copy, whose preamble is offered only when asked for.

    Returns
    -------
    dict
        Immutable token, exact patch, paths, selection and baseline updates.
    """
    root = result.quilt.root
    tell = stage or (lambda _: None)
    tell(f"comparing {Path(copy).name} with the document it was drafted from")
    who = resolve_author(reviewer, root)[0]
    data = data if data is not None else comparison(result, copy)
    from loom.section_drafts import replace_section, split_preamble

    if preamble is None:
        preamble = document and data["scope"].get("kind") != "section"
    offered = {row["key"]: row for row in data["changes"] if row["offered"]}
    clashing = {row["key"] for row in data["changes"] if row["class"] == "conflict"}
    # taking everything takes the clashes too, so they are refused by name rather than quietly left
    selected = sorted(set(offered) | clashing if keys is None else set(keys))
    issues = [
        f"{key}: you and the agent both changed it and the edits clash; reconcile it in your editor, then refresh the agent document"
        for key in selected
        if key in clashing
    ]
    unknown = sorted(set(selected) - offered.keys() - clashing)
    if unknown:
        raise SyncError(_not_offered(unknown, data, offered))
    if document and data["document_conflict"]:
        issues.append("Document prose or ordering conflicts; reconcile in your editor and reload Review")
    if preamble and data["preamble_conflict"]:
        issues.append("Preamble changes conflict; reconcile them before including this group")
    if issues:
        raise SyncError("\n".join(issues))
    bodies = {r["key"]: r["current"] for r in data["changes"] if r["current"]}
    new_mapping = dict(data["baseline"].get("mapping", {}))
    from loom.reshape.copy import derived_key
    from loom.reshape.fork import plan_fork
    from loom.scan.alloc import visible_locals

    reserved = visible_locals(result, result.quilt.config.prefix)
    fork_bodies: dict[str, str] = {}
    for key in selected:
        row = offered[key]
        head = key.split("/", 1)[0]
        if row["class"] == "separate-result" and head not in new_mapping:
            target = result.quilt.config.prefix + "-" + next_local(reserved)
            fork = plan_fork(
                result, _history(result), derived_key(head, data["suffix"]) or head, data["copy"], as_id=target
            )
            if fork.refusal:
                raise SyncError(fork.refusal)
            new_mapping[head] = fork.new_id
            reserved.add(target.split("-", 1)[1])
            fork_bodies.update(_flat_shape(result, fork.patched, result.base_of(data["source"]))[0])
        elif row["class"] == "new" and "/" not in key and head not in new_mapping:
            # An identity recorded in history belongs to that old result, even if it is currently absent.
            if head in _history(result).recorded_ids():
                target = result.quilt.config.prefix + "-" + next_local(reserved)
                new_mapping[head] = target
                reserved.add(target.split("-", 1)[1])
    for key in selected:
        row = offered[key]
        target = _mapped(key, new_mapping)
        if row["proposed"]:
            text = fork_bodies.get(target, row.get("merged") or row["proposed"])
            bodies[target] = _rename(text, new_mapping)
        else:
            bodies.pop(key, None)
    spine = _rename(data["merged_document"] if document else data["current_document"], new_mapping)
    _, chosen_body = split_preamble(spine)
    spine = (data["merged_preamble"] if preamble else data["current_preamble"]) + chosen_body
    for key in selected:
        row = offered[key]
        if not row["proposed"]:
            spine = spine.replace(_marker(key), "")
        elif row["class"] in ("new", "separate-result") and _marker(_mapped(key, new_mapping)) not in spine:
            raise SyncError(
                f"{key} is a new result, and placing it changes the document; run `loom adopt {Path(data['copy']).name} --document-changes`, with the keys you chose"
            )
    for row in data["changes"]:
        if row["key"] in selected and not row["proposed"]:
            bodies = {key: text.replace(_marker(row["key"]), "") for key, text in bodies.items()}
    final_text = _expand(spine, bodies)
    if not preamble and data["preamble_changed"]:
        from loom.scan.macros import LOOM_MACROS, parse_macros, redefined
        from loom.scan.source import blank_comments

        # what the proposal defines that the paper has nowhere: not in its preamble, not in a `.sty` it loads, not loom's own, and not merely redefined
        proposed = blank_comments(data["proposed_preamble"])
        closure = result.closures.get(data["source"])
        added = (
            set(parse_macros(proposed))
            - set(parse_macros(blank_comments(data["current_preamble"])))
            - set(closure.macros if closure else ())
            - set(LOOM_MACROS)
            - redefined(proposed)
        )
        used = set(re.findall(r"\\([A-Za-z@]+)", split_preamble(final_text)[1]))
        missing = sorted(added & used)
        if missing:
            raise SyncError(
                "Selected edits need proposed preamble definitions: "
                + ", ".join("\\" + name for name in missing)
                + ". Include Preamble changes or revise the edits."
            )
    final_bodies, _ = _flat_shape(result, final_text, result.base_of(data["source"]))
    for row in data["changes"]:
        if row["key"] not in selected and row["current"] and row["key"] not in final_bodies:
            raise SyncError(f"Document changes would remove kept result {row['key']}; revise the selection or document")
    for key in selected:
        target = _mapped(key, new_mapping)
        if offered[key]["proposed"] and target not in final_bodies:
            raise SyncError(f"{key} has no placement in the selected document")
    tell(f"checking {data['source']} with the selected changes")
    projection_bodies = bodies
    projection_spine = spine
    if data["scope"].get("kind") == "section":
        all_bodies, _, full_skeletons = _shape(result, data["source"])
        full_spine = flatten(root, data["source"], overlay=full_skeletons).text
        outside = {k: v for k, v in all_bodies.items() if k not in {r["key"] for r in data["changes"]}}
        projection_bodies = {**outside, **bodies}
        projection_spine = replace_section(full_spine, spine, data["scope"]) if document else full_spine
        _, full_body = split_preamble(projection_spine)
        projection_spine = split_preamble(spine)[0] + full_body
    overlay = _project(result, data["source"], projection_bodies, projection_spine)
    after = scan(result.quilt, overlay=overlay)
    # what a gate refuses is by code (`gates`), so a regrade never lets in what it refused
    before_errors = {(d.code, d.message) for d in result.diagnostics + result.lint if gates(d)}
    errors = [
        d.message for d in after.diagnostics + after.lint if gates(d) and (d.code, d.message) not in before_errors
    ]
    # References to an unselected new proposal are never satisfied by the agent document.
    for edge in after.edges.edges:
        if edge.file in overlay and edge.to not in after.nodes and edge.to not in after.assembly.regions:
            errors.append(f"Unresolved dependency {edge.label}; include its proposal or revise the selection")
    if errors:
        raise SyncError("\n".join(dict.fromkeys(errors)))
    paths = sorted(overlay)
    patch = "".join(
        "".join(
            difflib.unified_diff(
                result.files[path].text.splitlines(True),
                text.splitlines(True),
                fromfile="a/" + path,
                tofile="b/" + path,
            )
        )
        for path, text in sorted(overlay.items())
    )
    moved = json.loads(json.dumps(data["baseline"]))
    for row in data["changes"]:
        if row["key"] in selected or row["class"] == "identical":
            key = _mapped(row["key"], new_mapping)
            moved["nodes"].pop(row["key"], None)
            if row["proposed"]:
                # a merged result's next base is the copy's own text, so the person's side of the merge reads as theirs and is never offered back
                moved["nodes"][key] = _rename(row["proposed"], new_mapping) if row.get("merged") else bodies[key]
    base_pre, base_body = split_preamble(moved["document"])
    proposed_pre, proposed_body = split_preamble(data["proposed_document"])
    moved["document"] = _rename(
        (proposed_pre if preamble else base_pre) + (proposed_body if document else base_body), new_mapping
    )
    moved["mapping"] = new_mapping
    prepared = {
        "copy": data["copy"],
        "source": data["source"],
        "fingerprint": data["fingerprint"],
        "proposal_hash": _digest((root / data["copy"]).read_text()),
        "reviewer": who,
        "keys": selected,
        "document": document,
        "preamble": preamble,
        "document_waiting": bool(data["document_changed"]) and not document,
        "preamble_waiting": bool(data["preamble_changed"]) and not preamble,
        "unselected": [r["key"] for r in data["changes"] if r["offered"] and r["key"] not in selected],
        "patch": patch,
        "paths": paths,
        "overlay": overlay,
        "adoption_base": moved,
    }
    prepared["decision"] = decisions(result, copy, who, data=data)
    prepared["token"] = _digest(prepared)
    home = root / ADOPTION_PREVIEWS
    own.mkdir(home, root=root)
    own.write_text(
        home / (prepared["token"] + ".json"), json.dumps(prepared, indent=2) + "\n", encoding=None, root=root
    )
    return prepared


def waiting(prepared: dict[str, Any]) -> str:
    """What changes a preview leaves behind a flag, and the command that shows them; '' when none wait."""
    kinds, flags = [], []
    if prepared.get("document_waiting"):
        kinds.append("prose or ordering")
        flags.append("--document-changes")
    if prepared.get("preamble_waiting"):
        kinds.append("preamble")
        flags.append("--preamble-changes")
    if not kinds:
        return ""
    return f"{' and '.join(kinds)} changes wait: run loom adopt {Path(prepared['copy']).name} {' '.join(flags)} to see them"


def nothing_to_incorporate(prepared: dict[str, Any]) -> str:
    """What an empty preview says: "nothing" only when nothing waits, and otherwise the flag that shows what does."""
    behind = waiting(prepared)
    return f"No result changes to incorporate; {behind}" if behind else "No changes to incorporate"


def incorporate(result: ScanResult, copy: str, token: str, reviewer: str | None = None) -> dict[str, Any]:
    """Apply a saved, current preview and record its source and provenance together.

    Parameters
    ----------
    result : ScanResult
        Current quilt scan.
    copy : str
        Agent document path or unique name.
    token : str
        Immutable token from an inspected preview.
    reviewer : str, optional
        Reviewer identity; must match the preview.

    Returns
    -------
    dict
        Incorporated paths, the adopt step, and the landmark keeping the document as it was; or a no-change result.
    """
    if not re.fullmatch("[0-9a-f]{64}", token):
        raise SyncError("Invalid preview token")
    from loom import writes

    root = result.quilt.root
    path = root / ADOPTION_PREVIEWS / (token + ".json")
    if not path.is_file():
        raise SyncError("Preview unavailable; inspect the contribution again")
    saved = json.loads(path.read_text())
    supplied = saved.pop("token")
    if supplied != token or _digest(saved) != token:
        raise SyncError("Preview changed; inspect the contribution again")
    who = resolve_author(reviewer, root)[0]
    try:
        # one act through the door: the person's files, the landmark that keeps the document as it was, the adopt step and the review origins are written together or not at all, and a crash is finished or put back whole by recovery (`docs/design/writes.md`)
        with writes.act(root, result.quilt.history_dir, "adopt", who) as w, writes.staging(w):
            done = _incorporate(scan(result.quilt), w, copy, token, saved, who)
    except ValueError as exc:
        if isinstance(exc, SyncError):
            raise
        raise SyncError(str(exc)) from exc
    if done.get("step") is not None:
        # applied: the preview is spent, and a second apply is refused for want of it
        from loom.lifetimes import drop_preview

        drop_preview(root, ADOPTION_PREVIEWS, token)
    return done


def _incorporate(result: ScanResult, w: Any, copy: str, token: str, saved: dict[str, Any], who: str) -> dict[str, Any]:
    """`incorporate` under the door's lock: decided again from `result`, the quilt as scanned under the lock, and staged into the act `w`, which stages loom's records (`writes.staging`).

    A preview made from another state of the quilt, of the copy or of the selection is refused, as is a file of the document that changed since this scan; the document is written whole with its own line endings, and a file that is not UTF-8 is refused (`not-utf8`), as every act refuses one.
    """
    from loom.writes import scan_reading, with_endings

    root = result.quilt.root
    data = comparison(result, copy)
    if data["copy"] != saved["copy"] or data["fingerprint"] != saved["fingerprint"] or who != saved["reviewer"]:
        if who != saved["reviewer"]:
            raise SyncError("Reviewer changed; reload Review and preview again")
        if saved.get("proposal_hash") != _digest((root / data["copy"]).read_text()):
            raise SyncError("The AI draft changed; preview again")
        raise SyncError("The paper or its context changed since this preview; preview again")
    if saved.get("decision") != decisions(result, copy, who, data=data):
        raise SyncError("Selection changed; preview the selected changes again")
    checked = prepare(result, copy, saved["keys"], saved["document"], who, data=data, preamble=saved.get("preamble"))
    if checked["overlay"] != saved["overlay"] or checked["adoption_base"] != saved["adoption_base"]:
        raise SyncError("Result identities or dependencies changed; inspect a fresh preview")
    if not saved["patch"]:
        return {"paths": [], "message": nothing_to_incorporate(saved)}
    from loom.records.store import Records
    from loom.review_origins import read, write
    from loom.review_queue import fingerprint

    history = _history(result)
    for rel in saved["paths"]:
        if rel not in result.files and (root / rel).exists():
            raise SyncError(f"{rel} appeared after the preview; inspect the contribution again")
    source_stem = Path(data["source"]).stem
    landmark = free_name(history, slug(f"{source_stem} before adopt {Path(data['copy']).stem}", limit=120))
    stamp_document(
        result,
        history,
        data["source"],
        landmark,
        f"Before taking changes from the agent document “{Path(data['copy']).stem}”",
        who,
        kept_for="adopt",
    )
    for rel, text in saved["overlay"].items():
        before = w.text(rel)
        if (before is None and rel in result.files) or (
            before is not None
            and (rel not in result.files or scan_reading(before.encode("utf-8")) != result.files[rel].text)
        ):
            raise SyncError(f"{rel} changed since loom read it; nothing was written, preview again")
        # the merge is in the scan's reading; each line the merge leaves keeps its own ending
        w.replace(rel, (with_endings(before, text) if before is not None else text).encode("utf-8"))

    def finish() -> dict[str, Any]:
        history = _history(result)  # re-read: the landmark's stamp step, staged in the act, is now the latest
        # the quilt as the act will leave it, scanned before anything is written so the records go with the files
        after = scan(result.quilt, overlay=saved["overlay"])
        freeze = plan_freeze(after, history, document=data["source"], narrow_to=data["source"])
        freeze.removed = []
        touched = {
            key
            for key in freeze.current
            if key not in result.nodes or own_text(after, after.nodes[key]) != own_text(result, result.nodes[key])
        }
        # A changed proof must retain the exact statement version it proves,
        # including a prior author edit not yet captured in node history.
        touched.update(
            after.nodes[key].of
            for key in list(touched)
            if after.nodes[key].kind == "proof" and after.nodes[key].of in freeze.froze
        )
        freeze.froze = {key: value for key, value in freeze.froze.items() if key in touched}
        freeze.texts = {key: value for key, value in freeze.texts.items() if key in touched}
        freeze.restored = [key for key in freeze.restored if key in touched]
        freeze.of = {key: value for key, value in freeze.of.items() if key in freeze.froze}
        extra = {
            "copy": data["copy"],
            "taken": saved["keys"],
            "kept": [r["key"] for r in data["changes"] if r["offered"] and r["key"] not in saved["keys"]],
            "adoption_base": saved["adoption_base"],
            "preview": token,
            "proposal_fingerprint": data["fingerprint"],
            "proposal": {"path": "proposal.tex", "hash": text_hash(flatten(root, data["copy"]).text)},
            # the step of the version keeping the document as it was: restoring it undoes this adoption (`_baseline`)
            "kept_as": stamped.step if (stamped := history.landmark(landmark)) is not None else None,
        }
        from loom.reshape.copy import derived_key

        bases = {}
        mapping = saved["adoption_base"].get("mapping", {})
        inverse = {value: key for key, value in mapping.items()}
        for chosen in saved["keys"]:
            key = _mapped(chosen, mapping)
            if key not in freeze.current:
                continue
            original = _mapped(key, inverse)
            derived = derived_key(original, data["suffix"])
            if derived:
                latest = history.latest_versions().get(key)
                bases[derived] = {
                    "key": key,
                    "step": history.next_step()
                    if key in freeze.froze
                    else latest[0]
                    if latest
                    else history.next_step(),
                    "hash": freeze.current[key],
                }
        extra["bases"] = bases
        extra["forks"] = {
            key: target
            for key, target in saved["adoption_base"].get("mapping", {}).items()
            if data["baseline"].get("mapping", {}).get(key) != target
        }
        entry = write_step(
            history,
            "adopt",
            "adopt-" + Path(data["copy"]).stem,
            freeze,
            who,
            extra=extra,
            document_text=flatten(root, data["copy"]).text,
            document_name="proposal.tex",
        )
        for old, new in extra["forks"].items():
            if any(row["key"] == old and row["class"] == "separate-result" for row in data["changes"]):
                parent = history.latest_versions().get(old)
                append_entry(
                    history.dir,
                    "fork",
                    {
                        "from": {"id": old, **({"step": parent[0]} if parent else {})},
                        "new": new,
                        "in": data["source"],
                        "via": "adopt",
                    },
                    who,
                )
        origins = read(root)
        changed = {
            k
            for k in after.nodes
            if not after.nodes[k].derived_of
            and k in result.nodes
            and pair_hash(own_text(after, after.nodes[k])) != pair_hash(own_text(result, result.nodes[k]))
        }
        changed |= {
            k
            for k in after.nodes
            if not after.nodes[k].derived_of
            and k not in result.nodes
            and after.nodes[k].kind in ("environment", "proof")
        }
        for key, node in after.nodes.items():
            if node.kind not in ("environment", "proof") or node.derived_of:
                continue
            if (
                key in changed
                or set(Records.closure_hashes(after, key)) & changed
                or (key in result.nodes and fingerprint(after, key) != fingerprint(result, key))
            ):
                previous = origins.get(key, {})
                origins[key] = {
                    "source": f"adopt:{entry.step}",
                    "copy": data["copy"],
                    "label": f"Taken in from the agent document “{Path(data['copy']).stem}”",
                    "changed": key in changed,
                    "baseline": fingerprint(after, key),
                    # when, and the text it brought, by which an acceptance tells it was made since (`Records.persons_own`)
                    "when": stamp(),
                    "text": hash_text(own_text(after, after.nodes[key])) if key in after.nodes else "",
                    "local_before": previous.get("local_before", False)
                    or bool(
                        previous.get("baseline")
                        and key in result.nodes
                        and previous["baseline"] != fingerprint(result, key)
                    ),
                }
        write(root, origins)
        return {
            "paths": saved["paths"],
            "step": entry.step,
            "landmark": landmark,
            "copy": data["copy"],
            "message": f"Changes incorporated; {source_stem} as it was is landmark {landmark}; mathematics remains to be reviewed",
        }

    return finish()


def refresh(result: ScanResult, copy: str, *, write: bool = True) -> dict[str, Any]:
    """Update an agent document from the working document it was drafted from, retaining unresolved proposals.

    Parameters
    ----------
    result : ScanResult
        Current quilt scan.
    copy : str
        Agent document path or unique name.
    write : bool, default True
        False computes the same answer and writes nothing.

    Returns
    -------
    dict
        `copy`, `updated` keys, unresolved `conflicts`, `written` (whether the document changes) and a readable `message`.
    """
    from loom.reshape.copy import derive_labels

    data = comparison(result, copy)
    bodies = {r["key"]: r["proposed"] for r in data["changes"] if r["proposed"]}
    baseline = json.loads(json.dumps(data["baseline"]))
    conflicts = []
    updated = []
    for row in data["changes"]:
        key = row["key"]
        if row["class"] in ("author-only", "identical"):
            if row["current"]:
                bodies[key] = row["current"]
                baseline["nodes"][key] = row["current"]
            else:
                bodies.pop(key, None)
                baseline["nodes"].pop(key, None)
            updated.append(key)
        elif row["class"] == "conflict":
            conflicts.append(key)
    spine, document_conflict = _merge(data["baseline"]["document"], data["proposed_document"], data["current_document"])
    if document_conflict:
        conflicts.append("document prose or ordering")
        spine = data["proposed_document"]
    else:
        baseline["document"] = data["current_document"]
    for row in data["changes"]:
        if row["class"] == "author-only" and not row["current"]:
            spine = spine.replace(_marker(row["key"]), "")
    text = _expand(spine, bodies)
    refreshed, _ = _flat_shape(result, text, result.base_of(copy))
    for key in list(updated):
        if bodies.get(key) and key not in refreshed:
            updated.remove(key)
            if key in data["baseline"]["nodes"]:
                baseline["nodes"][key] = data["baseline"]["nodes"][key]
            else:
                baseline["nodes"].pop(key, None)
            conflicts.append(f"{key}: reconcile document placement")
    # Keep the copy's identities stable when a separate result has been allocated during incorporation.
    reverse = {v: k for k, v in baseline.get("mapping", {}).items()}
    text = rename_labels(text, reverse)
    text, _ = derive_labels(text, data["suffix"])
    path = result.quilt.root / data["copy"]
    if path.is_symlink() or result.document_role(data["copy"]) != "agent":
        raise SyncError(f"{data['copy']} is no longer a live agent document")
    original = path.read_text()
    history = _history(result)
    ledger = history.dir / "ledger.jsonl"
    ledger_before = ledger.read_bytes()
    bases = {}
    freeze = plan_freeze(result, history, document=data["source"], narrow_to=data["source"])
    # Refresh is not a source-history step. Exact raw baselines carry unrecorded author versions.
    for derived, base in history.bases(data["copy"], result.masters).items():
        if base["key"] in updated and base["key"] in freeze.current and base["key"] not in freeze.froze:
            bases[derived] = {
                **base,
                "step": history.latest_versions()[base["key"]][0],
                "hash": freeze.current[base["key"]],
            }
    reconcile = (
        f"{len(conflicts)} changed on both sides, in the working document and in the agent document: {', '.join(conflicts)}; reconcile them in your editor, then run loom ai refresh {shlex.quote(Path(data['copy']).name)} again"
        if conflicts
        else ""
    )
    context = data.get("context")
    if data["scope"].get("kind") == "section":
        from loom.section_drafts import capture_context, context_changed

        if not conflicts and (not context or context_changed(result, context)):
            context = capture_context(result, data["source"], write=write)
    if text == original and baseline == data["baseline"] and context == data.get("context"):
        return {
            "copy": data["copy"],
            "updated": [],
            "conflicts": conflicts,
            "written": False,
            "message": reconcile or "the agent document is already up to date",
        }
    answer = {
        "copy": data["copy"],
        "updated": updated,
        "conflicts": conflicts,
        "written": True,
        "message": "agent document updated" if not conflicts else f"agent document partly updated; {reconcile}",
    }
    if not write:
        return answer
    try:
        temporary = path.with_suffix(".refresh.tmp")
        own.write_text(temporary, text, encoding=None)
        own.replace(temporary, path)
        append_entry(
            history.dir,
            "refresh",
            {"copy": data["copy"], "bases": bases, "adoption_base": baseline, "context": context},
            None,
        )
    except Exception:
        own.write_text(path, original, encoding=None)
        own.write_bytes(ledger, ledger_before)
        raise
    return answer


def decisions(
    result: ScanResult, copy: str, reviewer: str | None, *, data: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Read this reviewer's choices for the current contribution revision.

    Parameters
    ----------
    result : ScanResult
        Current quilt scan.
    copy : str
        Agent document path or unique name.
    reviewer : str or None
        Identity whose pending selection is requested.

    Returns
    -------
    dict
        Current selected keys, document choice and comparison fingerprint.
    """
    data = data if data is not None else comparison(result, copy)
    path = result.quilt.root / ADOPTION_DECISIONS
    stored = json.loads(path.read_text()) if path.is_file() else {}
    row = stored.get(reviewer or "", {}).get(data["copy"], {})
    if row.get("fingerprint") == data["fingerprint"]:
        return dict(row)
    signatures = choice_signatures(data)
    previous = row.get("signatures", {})
    valid = {k for k, value in signatures.items() if previous.get(k) == value}
    return {
        "keys": [k for k in row.get("keys", []) if k in valid],
        "kept": [k for k in row.get("kept", []) if k in valid],
        "document": bool(row.get("document") and "document" in valid),
        "preamble": bool(row.get("preamble") and "preamble" in valid),
        "fingerprint": data["fingerprint"],
        "revision": row.get("revision", 0),
        "invalidated": [
            k
            for k in row.get("keys", [])
            + row.get("kept", [])
            + (["document"] if row.get("document") else [])
            + (["preamble"] if row.get("preamble") else [])
            if k not in valid
        ],
    }


def _about_copy(data: dict[str, Any], copy: str) -> bool:
    """Whether a history entry's data is about the agent's copy `copy`: the step that made it, one that took it in, or one moved from it."""
    return any(data.get(k) == copy for k in ("to", "copy", "from"))


def choice_signatures(data: dict[str, Any]) -> dict[str, str]:
    """Inputs deciding whether a saved source choice still has the same meaning."""
    from loom.section_drafts import split_preamble

    signatures = {r["key"]: _digest([r["base"], r["current"], r["proposed"], r["class"]]) for r in data["changes"]}
    parts = [
        split_preamble(t) for t in (data["baseline"]["document"], data["current_document"], data["proposed_document"])
    ]
    signatures["preamble"] = _digest([p[0] for p in parts])
    signatures["document"] = _digest([p[1] for p in parts])
    return signatures


def decide(
    result: ScanResult,
    copy: str,
    keys: list[str],
    document: bool,
    expected: str,
    reviewer: str,
    kept: list[str] | None = None,
    *,
    revision: int | None = None,
    preamble: bool = False,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Save explicit choices against the displayed contribution, without incorporating it.

    Parameters
    ----------
    result : ScanResult
        Current quilt scan.
    copy : str
        Agent document path or unique name.
    keys : list of str
        Selected canonical node keys.
    document : bool
        Whether to include document-level changes.
    expected : str
        Fingerprint of the displayed comparison.
    reviewer : str
        Identity making the selection.

    Returns
    -------
    dict
        Persisted selection for this comparison.
    """
    data = data if data is not None else comparison(result, copy)
    if expected != data["fingerprint"]:
        raise SyncError("Contribution changed; reload Review before selecting changes")
    offered = {r["key"] for r in data["changes"] if r["offered"]}
    clash = sorted(set(keys) & {r["key"] for r in data["changes"] if r["class"] == "conflict"})
    if clash:
        raise SyncError(
            f"{', '.join(clash)}: you and the agent both changed it and the edits clash, so it can't be taken until it is reconciled"
        )
    if set(keys) - offered or set(kept or []) - {r["key"] for r in data["changes"]}:
        raise SyncError("Selection contains an unavailable proposal")
    previous = decisions(result, copy, reviewer, data=data)
    if revision is not None and revision != previous.get("revision", 0):
        raise SyncError("Your selected changes changed in another tab; reload Review")
    row = {
        "revision": previous.get("revision", 0) + 1,
        "preamble": preamble,
        "signatures": choice_signatures(data),
        "fingerprint": expected,
        "keys": sorted(set(keys)),
        "document": document,
        "kept": sorted(set(kept or []) - set(keys)),
    }
    path = result.quilt.root / ADOPTION_DECISIONS
    stored = json.loads(path.read_text()) if path.is_file() else {}
    stored.setdefault(reviewer, {})[data["copy"]] = row
    own.mkdir(path.parent, root=result.quilt.root)
    temporary = path.with_suffix(".tmp")
    own.write_text(temporary, json.dumps(stored, indent=2) + "\n", encoding=None, root=result.quilt.root)
    own.replace(temporary, path, root=result.quilt.root)
    return row
