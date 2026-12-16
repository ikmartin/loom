# WQ-81 · A LaTeX paragraph whose section is renamed

**Repo:** loom

## Trigger

A comment or a suggestion on a paragraph of a LaTeX document is lost after its section, which has no label, was renamed.

## Why deferred

A paragraph is looked for in the section it was filed in, found by its label, else its name and title. Renamed with no label, the section is another one, and the paragraph, its words unchanged, has no place until the old title is back. In 200 random documents whose paragraphs often read alike, with about one save in ten renaming a section, 63 lost a record whose words stood untouched, where the same edits to Markdown lost 27. A section with a label keeps its records, and no one has met the loss.

## Rough design

A note's paragraph that is not in its section is found by its text alone where it is long enough and stands once (`records._found`, `anchoring._moved`). Let a LaTeX paragraph be found so too, or match a renamed section by the paragraphs it holds, and measure on the real papers what is then placed wrongly.

## Blast radius

`loom/src/loom/records.py` and `loom/src/loom/anchoring.py`, for every LaTeX document.

## Related

[WQ-76](WQ-76-split-and-merged-paragraphs.md), [WQ-77](WQ-77-look-alike-paragraphs.md).
