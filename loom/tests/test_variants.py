"""The variants of a quilt's comments and suggestions (`loom.variants`): the defaults where `quilt.toml` names none, each change written line by line so the rest of the file survives, a rename keeping the id annotations name, the person's words for a variant that cannot be, an annotation filed with one, and the orientation listing them."""

from __future__ import annotations

import json
import threading
import tomllib
from pathlib import Path

import pytest

from loom import modes, person, quiltfile, records, variants
from loom.serve import Session, listen
from test_quiltfile import _quilt
from test_records import Quilt
from test_serve import _get, _post


def _listed(q: Path) -> list[dict[str, object]]:
    return [{"id": k, **v} for k, v in quiltfile.read(q).settings["variants"].items()]


def test_a_quilt_naming_none_has_comment_and_revision_for_comments_and_one_for_suggestions(tmp_path: Path) -> None:
    q = _quilt(tmp_path)
    assert [(v["id"], v["name"], v["kind"]) for v in _listed(q)] == [
        ("comment", "Comment", "comment"),
        ("revision", "Revision", "comment"),
        ("suggestion", "Suggestion", "suggestion"),
    ]
    assert variants.named(quiltfile.read(q).settings["variants"], "comment", " REVISION ") == "revision"
    assert variants.named(quiltfile.read(q).settings["variants"], "suggestion", "revision") is None


def test_each_change_is_written_line_by_line_a_rename_keeps_the_id_and_the_rest_of_the_file_survives(
    tmp_path: Path,
) -> None:
    q = _quilt(tmp_path, '# my quilt\n[tex]\nengine = "xelatex"  # fonts\n')
    listed = _listed(q)
    listed[1] |= {"name": "Rewrite", "colour": "blue"}
    quiltfile.save(q, {"variants": listed})
    text = (q / "quilt.toml").read_text(encoding="utf-8")
    assert text.startswith('# my quilt\n[tex]\nengine = "xelatex"  # fonts\n\n[variants.comment]\nname = "Comment"\n')
    assert [(v["id"], v["name"], v["colour"]) for v in _listed(q)][1] == ("revision", "Rewrite", "blue")

    # a hand comment in a variant's table stays; one taken out takes its table alone, the comment above the next with it kept
    (q / "quilt.toml").write_text(text.replace("[variants.suggestion]\n", "# for edits\n[variants.suggestion]\n").replace('name = "Rewrite"', 'name = "Rewrite"  # mine'))  # fmt: skip
    listed = [v for v in _listed(q) if v["id"] != "comment"]
    listed[0] |= {"style": "strike", "thickness": 3}
    added = {"name": "Typo fix!", "kind": "suggestion", "colour": "red", "style": "underline", "thickness": 1, "when": "A typo."}  # fmt: skip
    quiltfile.save(q, {"variants": [*listed, added]})
    text = (q / "quilt.toml").read_text(encoding="utf-8")
    assert "[variants.comment]" not in text and 'name = "Rewrite"  # mine' in text and "# for edits\n[variants.suggestion]" in text  # fmt: skip
    assert [(v["id"], v["style"], v["thickness"]) for v in _listed(q)] == [
        ("revision", "strike", 3),
        ("suggestion", "underline", 2),
        ("typo-fix", "underline", 1),
    ]
    assert tomllib.loads(text)["tex"] == {"engine": "xelatex"} and quiltfile.read(q).problems == []

    # one taken out and given back, as Settings' Undo does, keeps its id, so what carries it keeps its look
    gone = _listed(q)
    quiltfile.save(q, {"variants": gone[1:]})
    quiltfile.save(q, {"variants": gone})
    assert [v["id"] for v in _listed(q)] == ["revision", "suggestion", "typo-fix"]

    # none at all is said in the file, so the defaults do not come back
    quiltfile.save(q, {"variants": []})
    assert _listed(q) == [] and "[variants]" in (q / "quilt.toml").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"name": "Comment"}, "Another variant is called Comment already; give this one another name"),
        ({"name": " "}, "A new variant needs a name"),
        ({"colour": "teal"}, "has a colour of yellow, orange"),
        ({"thickness": 9}, "has a thickness from 1 to 4"),
        ({"kind": "note"}, "has a kind of comment or suggestion"),
        ({"when": "two\nlines"}, "has a line for agents of one line"),
    ],
)
def test_a_variant_that_cannot_be_is_refused_in_the_person_s_words_and_nothing_is_written(
    tmp_path: Path, change: dict[str, object], said: str
) -> None:
    q = _quilt(tmp_path, "# mine\n")
    new = {"name": "Typo", "kind": "comment", "colour": "red", "style": "strike", "thickness": 2, "when": ""} | change
    with pytest.raises(person.Refused, match=said):
        quiltfile.save(q, {"variants": [*_listed(q), new]})
    assert (q / "quilt.toml").read_text(encoding="utf-8") == "# mine\n"


def test_a_hand_written_variant_takes_its_kind_s_plain_look_and_one_loom_cannot_use_is_passed_over(
    tmp_path: Path,
) -> None:
    q = _quilt(
        tmp_path, '[variants.q]\nname = "Question"\nkind = "comment"\n\n[variants.x]\nname = "X"\nkind = "gap"\n'
    )
    assert _listed(q) == [{"id": "q", "name": "Question", "kind": "comment", **variants.PLAIN["comment"], "when": ""}]
    assert quiltfile.read(q).problems == [("variants", "variants.x has a kind of comment or suggestion; ignored")]


def test_a_comment_or_a_suggestion_carries_the_variant_it_is_filed_with_and_one_the_quilt_lacks_is_refused(
    tmp_path: Path,
) -> None:
    q = Quilt(tmp_path)
    comment = records.file_comment(q.root, "main.tex", q.now(), "0", "Reword.", variant="revision", by="agent")
    edit = records.file_suggestion(q.root, "main.tex", q.now(), "0", "an even cycle", "a cycle", variant="suggestion", by="agent")  # fmt: skip
    read = records.read(q.root)
    assert (read.comments[comment.id].variant, read.suggestions[edit.id].variant) == ("revision", "suggestion")
    assert json.loads((q.root / records.COMMENTS).read_text())[records.VARIANT] == "revision"
    for kind, variant in (("comment", "suggestion"), ("suggestion", "revision"), ("comment", "gone")):
        with pytest.raises(records.Refused, match=f"no variant {variant} for {kind}s") as no:
            if kind == "comment":
                records.file_comment(q.root, "main.tex", q.now(), "0", "x", variant=variant, by="agent")
            else:
                records.file_suggestion(q.root, "main.tex", q.now(), "0", "even", "odd", variant=variant, by="agent")
        assert no.value.code == "no-such-variant"


def test_the_orientation_lists_the_variants_with_their_lines_and_follows_a_change_where_loom_placed_it(
    tmp_path: Path,
) -> None:
    q = _quilt(tmp_path)
    assert modes.orient(q) == {}  # placed nowhere, so nothing is written
    said = modes.orientation(q)
    assert "- `--variant NAME`, optional on either" in said and "  - Revision, for comments: Words to rewrite" in said
    assert "{variants}" not in said
    modes.place(q)
    quiltfile.save(q, {"variants": [*_listed(q), {"name": "Typo", "kind": "suggestion", "colour": "red", "style": "strike", "thickness": 2, "when": "A slip of the pen."}]})  # fmt: skip
    assert modes.orient(q)["claude"] == "updated"
    assert "  - Typo, for suggestions: A slip of the pen." in (q / modes.ORIENTATION).read_text(encoding="utf-8")
    quiltfile.save(q, {"variants": []})
    assert modes.orient(q)["claude"] == "updated" and "--variant" not in (q / modes.ORIENTATION).read_text(
        encoding="utf-8"
    )


def test_the_server_gives_the_variants_as_a_list_and_a_post_of_them_writes_quilt_toml_and_the_orientation(
    tmp_path: Path,
) -> None:
    q = _quilt(tmp_path)
    modes.place(q)
    server = listen(Session(q, poll=0.05, look=0.05), tmp_path, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{port}"
    try:
        shown = json.loads(_get(port, "/api/quilt")[2])["settings"]["variants"]
        assert [v["id"] for v in shown] == ["comment", "revision", "suggestion"]
        added = {"name": "Typo", "kind": "suggestion", "colour": "red", "style": "strike", "thickness": 2, "when": "A slip."}  # fmt: skip
        status, body = _post(port, "/api/quilt", json.dumps({"variants": [*shown, added]}).encode(), origin)
        assert status == 200 and json.loads(body)["settings"]["variants"][-1]["id"] == "typo"
        assert "  - Typo, for suggestions: A slip." in (q / modes.ORIENTATION).read_text(encoding="utf-8")
        again = json.dumps({"variants": [*shown, {**added, "name": "comment"}]}).encode()
        status, body = _post(port, "/api/quilt", again, origin)
        assert (
            status == 409
            and json.loads(body)["message"] == "Another variant is called Comment already; give this one another name"
        )
    finally:
        server.shutdown()
        server.server_close()
