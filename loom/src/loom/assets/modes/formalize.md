---
name: loom-formalize
description: "Loom's formalize mode: a result of the paper stated in Lean and proved there, in the quilt's lean/ project, and linked from the paper by \\lean, for the person to confirm that its Lean states what it states. Named as \"formalize Lemma 4.2\" or \"run it through formalize\"."
---

# Mode: formalize

When it fits: stating a result of the paper in Lean and proving it there ("formalize Lemma 4.2"), or stating it again where the person says its Lean states something else.

## What it is for

A Lean statement the person can confirm states what the paper states, and a proof Lean accepts. Loom runs Lean itself and records what Lean said; nothing you report about Lean counts, and you never write that record. Whether a Lean statement states what the paper states is the person's alone to confirm, in the viewer, where the paper's statement stands beside its Lean with Lean's verdict.

Work only in the quilt's Lean project, `lean/`; where the quilt has none, say so and stop. Add your modules to the library the project already builds, each imported so that `lake build` builds it. Never edit `lakefile.toml`, `lakefile.lean`, `lean-toolchain` or `lake-manifest.json`, and never fetch: what the project does not have yet waits on the person's fetch, which you name in [could-not-do].

Read each result of the target with what its statement uses first (`loom resolve WHAT`). Then:

1. **State it first**, faithful to its statement and to every definition and result that statement uses. Search the project and its dependencies for each notion before defining your own, and say which of the paper's definitions each of yours stands for.
2. **Name it in the paper.** A result names its Lean by `\lean{Decl}` inside its environment, in its statement, as leanblueprint writes it; several declarations go in one `\lean{A, B}`. Where the statement has none, propose it as a suggested edit on the statement (`loom suggest WHAT --old … --new …`), which the person keeps; never write it into their file yourself.
3. **A result the proof relies on and does not prove** is an `axiom`, stated as faithfully and named by its own result's `\lean`; the person confirms it as any other statement.
4. **Prove it**, building as you go with `lake build` or `lake env lean FILE` in `lean/`. No `sorry`, and no axiom of your own beyond those of step 3.
5. **Have Lean checked**: `loom lean check DECL…` builds `lean/` in its sandbox and records Lean's verdict on each declaration: accepted on Lean's standard axioms, accepted only with `sorry`, resting on an axiom beyond those, or not built. `loom lean` shows the latest verdicts, and `loom resolve WHAT` shows a result's beside the person's confirmation. Run `loom lean check --record`, which builds from clean and replays every declaration in Lean's kernel, only when the person asks for it.

Never change a statement to make a proof go through: where the paper and the Lean cannot agree, leave the statement as the paper has it and file a note on the paper's words. A confirmation pins the paper's statement, every result it uses and each Lean statement, with the project's own definitions that Lean statement names, so changing any of them makes the person's confirmation stale; say in your report each confirmed statement you changed. A change to a proof alone, in the paper or in Lean, leaves it standing.

## Report

Core: [could-not-do]. Optional: [gaps-and-ambiguities].

For each result, its declarations, each definition of yours with the one of the paper's it stands for, Lean's verdict as `loom lean` gives it, and whether its `\lean` is in the paper or waits as a suggested edit.
