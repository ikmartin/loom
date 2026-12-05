# The Fast gate on relloc

Measures the bar's gate "Fast" (`docs/plans/0.33-v0.2.md`): a save reaches the page within one pdflatex run plus a second, and a hover, a click and a keystroke are answered within 100 ms. It works on a scratch copy of relloc, with `loom serve` from this tree and the built viewer in headless Chromium at 1440×900, and takes each measure three times.

## Running it

You need TeX Live (pdflatex, latexmk, biber), `uv sync` done in `loom/`, and in `viewer/` `npm ci`, `npm run build` and Playwright's Chromium (`npx playwright install chromium`). relloc is copied from the main checkout's `tests/fixtures/relloc`, or from `--paper DIR`.

```
cd loom
node tests/tools/fast/measure.mjs --root SCRATCH/fast            # three runs of each measure
node tests/tools/fast/measure.mjs --root SCRATCH/fast --reps 5
```

`--root` is a new folder, or one an earlier run made; the script refuses one that holds anything else. In it the run makes `relloc/` (the copy `loom serve` shows), `plain/` (the copy pdflatex and latexmk compile), `home/` (HOME and every XDG folder for `loom serve` and the TeX runs, so loom's cache and settings stay there; kept between runs, so a second run's first compile is warm), `texmf-var/` and `fast.json`, every number in milliseconds. `loom serve` listens on a free port, runs with no agent marker set, and is stopped when the script ends.

## What it measures

**Save to page.** Each save appends ` (edit N)` to the sentence before relloc's Definition 2.1, on the page in view. The time runs from the moment the file is written to the next frame after the viewer puts the new PDF's drawn pages in place of the old (`pdf.ts`, which swaps them only once the pages in view are drawn). Beside it, in `plain/` and after the same kind of save, one plain `pdflatex -interaction=nonstopmode -synctex=1 draft3.tex` run and one `latexmk -pdf` run, each timed from its start to its end; their aux files are warm from a first, untimed latexmk. The three are taken in turn in each run, so a busy moment falls on all of them. `loom: its compile` is the compile's own time as `loom serve` reports it (sync, latexmk with loom's hooks, the records carried over); `served` is when `/api/state` says the new PDF is there, which adds the look at the folder (every 0.2 s) to the compile. The bar's line compares each run's page time with the pdflatex run beside it.

**In the viewer.** Each time runs from the input event's own timestamp to the next frame after the page shows the answer:

| measure | the act | the answer | designed delay |
|---|---|---|---|
| hover on a mark | the pointer moves onto the comment the script files on Definition 2.1 | its card | 80 ms, `DWELL` in `Docs.svelte` |
| hover on a bar control | onto the reader bar's first control, no hover card shown for 800 ms | its hover card | 250 ms, `QUICK` in `hovercards.svelte.ts` |
| the next control | on to the second control while the first's card shows | its hover card | none: a card within `WARM` of the last shows at once |
| Resolve | a click on Resolve on the comment's held card | its mark gone from the page | none |
| Reopen | a click on Reopen on the same card | its mark back | none |
| leader key | Ctrl-l | the which-key list | 250 ms, `WHICH_KEY_DELAY` in `+page.svelte` |
| ⌘K | Ctrl-K | the box that goes to a result | none |

A designed delay is the author's choice, so an answer is within the bar when it comes within 100 ms of that delay. The 300 ms on a result's glyph (`NAMED` in `Docs.svelte`) covers none of these measures.

## Reading it

The numbers are the machine's at that moment: a pdflatex run of relloc takes about 3 s, and another busy program moves it by half a second either way. The load average at the start and the end is printed with the table; read a run that fails beside it, and run the script again when the machine is quiet.
