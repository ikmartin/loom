# The blocks of a mode's report

Each skill carries the lines here for the blocks its mode names, under its own heading; nothing else of this file is placed.

- [summary] Three lines at the top of a report: what was done, the main finding, what the person must decide.
- [intuition] One or two sentences giving the conceptual core of an answer in exact technical language, never an analogy. It opens a question's report, where a summary opens others.
- [overview] A 10–20 line summary of the main results of the paper, its novelty, and the hardest section of the proof.
- [proof-basics] The key definitions, lemmas, theorems and corollaries, verbatim where needed, and the main proof strategies, each with its precise location: section, theorem or lemma number, page or line.
- [dependencies] The conceptual dependency flow: which results depend on which, and where each hypothesis is used.
- [reconstruction-plan] A step-by-step plan that builds up to a proof of the main theorems: the prerequisites, the key sequence of lemmas, and the key identities.
- [gaps-and-ambiguities] Missing definitions, ambiguous statements, unproven claims and circular references, each with the exact place where it arises. Each item is also a note.
- [worked-examples] At least two concrete test cases that exercise non-trivial equations or algorithms: inputs, intermediate steps and exact outputs.
- [counterexample] Each equation tested numerically on reasonable small cases, and each non-trivial algebraic transformation walked through line by line for symbolic error; every theoretical or numerical counterexample found.
- [referee-review] A structured critique under Major Issues, Minor Issues, Clarity/Exposition and Reproducibility. Each item gives how serious its note or suggested edit says it is, its location, the fix proposed, and the result it is filed on. The seriousness is the notes' own; keep no second scale here.
- [referee-revised] The revised proof or derivation: the suggested edits filed, each by the result it is on.
- [decision] The final recommendation, Reject, Major Revision, Minor Revision or Accept, with a one-paragraph justification tied to the blocks above. It changes nothing on the page.
- [definition] Formal definitions of every related mathematical concept, then their motivation and history.
- [edge-cases] At least one non-trivial boundary or degenerate case, worked in the same detail as the regular ones.
- [stress-test] Why every assumption is necessary, and what breaks when each is relaxed.
- [answer] A systematic and thorough answer.
- [follow-up] One example that bears on the question, as a follow-up, suggested and not worked; and a related concept, where one is pertinent.
- [open-questions] What could not be decided, and what would decide it: a computation to run, a paper to read, a definition to fix.
- [hypothesis-ledger] For every standing and local hypothesis: where it is stated, every step that consumes it, and a verdict from {load-bearing here, load-bearing only for X, redundant, implied by another hypothesis, stated but never used}. Include the hypotheses you checked and found necessary.
- [citation-ledger] For every external fact: the work and its locator, or "unlocated"; `file-verified` against the work's page or source, or `memory-grade`; whether the cited result covers the use made of it; whether a sharper form exists. Where an argued fact can be replaced by a citation, check that it can, and list it here.
- [uses-ledger] For each proof: the facts its argument invokes that no `\ref`, `\uses` or citation names, and the `\uses` entries it never consumes. Each finding is a note on the words of the proof it concerns.
- [self-containedness] Every theorem, lemma and definition that does not parse standalone with what it uses: undefined symbols, back-references, invisible standing hypotheses, notation introduced after its first use.
- [sharpenings] Places where a proof gives more than its statement claims, or where a hypothesis can be weakened without touching the argument.
- [patch-list] The concrete changes, ordered by location: the suggested edits and notes filed, each with its old text → new text where meaning could shift.
- [simplifications] One entry per change, each tagged by type, with its location. Types include new-citation (an argument replaced by a citation: give the work and its locator, and say you read the result there, `file-verified`; only then replace, otherwise the candidate goes in [rejected]), unnecessary-hypothesis (a hypothesis removed: say where you confirmed that no step consumes it; where removing it needs a new argument, propose it in [rejected] instead), condensation (a wordy statement rewritten: old and new text) and merge-or-delete (redundant lemmas, duplicated arguments or scaffolding removed). Every entry states its type, location, what changed and what licenses the change. Name a new type in the same lowercase hyphenated style and define it in one clause at its first use.
- [structure-map] The passage's results, definitions and paragraphs in their current order, each with what uses it, and the proposed order. Say which numbered results move, merge into a paragraph or split; if nothing moves, say so.
- [flow-edits] One entry per change to reading order or clarity, tagged by type, with its location, and old → new text where meaning could shift.
- [rejected] Changes considered and not made, with the reasons; in particular every place where a shorter or smoother form would have changed what is proved. Where nothing was rejected, name the areas examined and found already tight.
- [revised] The revised text: the suggested edits filed, each by the result it is on.
- [meaning-drift-check] For each passage changed, a comparison with the original confirming that its meaning is unchanged; a drift is flagged and explained, and where preservation is not obvious, say why it holds.
- [rubric] Criteria for the pass, each with a good and a bad example taken from the text, and the text graded against them before and after.
- [fresh-reader] What a reader given only what the target reader knows found unclear in the result, and what was done about each.
- [could-not-do] What was asked and not done, and why: a step the plan got wrong, a proof that would not close, a reference that could not be found, a trial that could not be run.
