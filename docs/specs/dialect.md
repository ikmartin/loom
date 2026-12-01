# Dialect: the semantic HTML of fragments

A fragment is an HTML file with no page shell. It carries structure through a fixed vocabulary of elements, classes, and `data-` attributes. Everything visual (layout, colour, fonts, math rendering) belongs to the viewer.

## 1. Envelope

**[decided]**

1. A fragment is a sequence of block elements; no `<html>`, `<head>`, `<body>`, `<script>`, `<style>`, `<link>`, `<iframe>`, or inline event handlers. A fragment containing any of these is invalid.
2. No external resources: images are `img` with `src` relative to the build directory (`svg/<hash>.svg`, a graphic the source includes or a picture TeX drew, published there by its content), or inline `svg`.
3. Encoding UTF-8. Void elements self-closed or not; both are valid.
4. Every block element that originates in source carries `data-src="FILE:START:END"` where `START` and `END` are character offsets in the file. Every fragment's text is made by TeX: a document's from the page its compile made, and text no compile makes (a node no document reaches, a landmark, a comparison, a proposal) from snippets TeX made under the preamble of the document that owns it. Such a fragment says so with `data-from="tex"` on its first element, and there a block carries `data-src` only where loom placed its words in the source: a section, a node, a display and a list or table environment always do, and a block TeX printed itself, such as an item's label, a date or a bibliography entry, does not. Text TeX has made nothing of, a document not yet compiled, one whose page lost a statement loom cannot find on it, or a text TeX refused, is shown as its source (§2.6), never as an approximation of what TeX would print.

**[decided]** A **file's body** (manifest §1, `files`) is not a fragment, and the rules above do not bind it: it is a Markdown file drawn by the publisher, and it alone among published bodies may hold the HTML its author wrote. An annotation, a message, a page and an overview escape theirs (manifest §9, §10.1). A viewer inserts a body into its own page, which holds the write token (write-api §3), and agents write Markdown files, so a publisher writes that HTML back out through an allowlist, with every attribute value and run of text escaped, and never passes it through as written. Each block Markdown makes in it (a paragraph, a heading, a list and its items, a quote, a table and its rows, a code block) carries `data-src="FILE:START:END"`, the offsets of its lines in the file, its last line break left out, and the annotations on the file are marked in it as §2.9 says, on their words as the page prints them (T033); a notebook's cells carry none. The lists are `loom/src/loom/raw_html.py`:

- Kept: what an ordinary README uses (paragraphs and headings, lists, tables, `details`, `figure`, `img`, inline elements such as `kbd`, `sub` and `abbr`), with `audio`, `video` and `iframe`; `id`, `title`, `lang` and `dir` on any of them, and what each element needs (`colspan`, `open`, `alt`, `align`). A player always has `controls` and never `autoplay`.
- A URL is either relative, resolved against the shown files as Markdown's own are, or on a scheme for its use: `http`, `https`, `mailto`, `quilt`, `cited` or `app` for a link, `http` or `https` for anything fetched, and for an `img` also `data:` of a bitmap image. Any other URL is dropped.
- Never kept: a handler, `class`, `style`, `name`, and tags such as `script`, `style`, `svg`, `math`, `form`, `object`, `embed`, `base`, `meta` and the viewer's own landmarks (`nav`, `aside`, `main`).
- A refused tag shows as its own text, so nothing goes silently missing and a word in angle brackets stays a word. A refused attribute is dropped, and a comment is not shown.

**[decided]** An `<iframe>` in a file's body loads only an `https:` address that names a host, a protocol-relative one being taken as `https:`, and is otherwise shown as text. It keeps its `src`, `width`, `height` and the attributes any element may keep, and everything else about it is the publisher's: `sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox allow-forms allow-presentation"`, so a player runs and the frame cannot navigate the viewer; `allow="fullscreen; encrypted-media; picture-in-picture"`; `allowfullscreen`; `referrerpolicy="strict-origin-when-cross-origin"`; `loading="lazy"`. It is written shut, so nothing after it is read as its contents. A viewer draws it at the column's width, in the shape its `width` and `height` name, at a fixed height where it names only `height`, and at 16:9 where it names neither.

**[decided]** A frame may load any `https:` host; there is no list of hosts. A project's HTML file can already embed anything from the frames origin, and a list would decide for a reader which sites may teach them. The cost is that any Markdown file, an agent's included, can make the reader's browser load any site when the file is opened. The sandbox keeps that site from the viewer's page and its token, but not from being loaded, or from what it shows in the column.

## 2. Structure

### 2.1 Fragment kinds

**[decided]** The manifest says which kind a fragment is; the fragment itself carries `data-fragment="node|master|canon"` on its first element as a courtesy, not as authority. A landmark's fragment also carries `data-macros` there, naming its set in the manifest's `macros.sets` (specs/manifest.md §14), which a viewer defines before typesetting it. A master fragment made from TeX's page also carries `data-documentclass`, the document's class as `\documentclass` names it (`article`, `amsart`), which a viewer's paper formats set the title and heads by; beneath the title, `p.author` and `p.date` hold what `\maketitle` printed.

**[decided]** A **report's blocks** are marked in the message that carries it, not in a fragment of their own: in a transcript message's `body_html` (specs/manifest.md §10.1), each bracketed heading an agent wrote opens a `<section data-block="NAME">` holding the heading and what follows it, up to the next. `NAME` is the block's name without its brackets, and the heading shows that name, or what the agent wrote after the brackets. Anything before the first heading stands outside every section. A message with no bracketed heading has none.

### 2.2 Headings

**[decided]** Sectioning renders as `h1`–`h6` by level. A sectioning unit that is a node wraps its heading and own text in `section` with `id`, `data-id` (or `data-key` for untagged units) and `data-level`. Heading text may include a number in `span.number`.

```html
<section id="rl-0020" data-id="rl-0020" data-level="1" data-src="drafting/main.tex:1204:1298">
  <h1><span class="number">3</span> The residue map</h1>
  <p>We construct ...</p>
  <div class="include" data-key="rl-0011"></div>
</section>
```

**[decided]** Every element that is a node — `section`, `div.env`, `details.env-proof` — carries a real `id`, the element's `data-key` slugged by `[^A-Za-z0-9]+` to `-`, trimmed and lowercased, which is the rule display equations already use. It is the anchor a link into a document lands on; without it a fragment has no anchor targets and every in-document link dead-ends. Ids are unique within a fragment unless the document includes the same file twice, which is itself reported as `double-inclusion`.

### 2.3 Inclusions

**[decided]** In a node fragment, a child inclusion is `<div class="include" data-key="KEY"></div>`, empty; the viewer may expand it from the child's fragment or link it. In a master fragment, inclusions are expanded in place: the child's elements appear where the placeholder would be, wrapped in `div.included` with `data-key` and `data-file`.

### 2.4 Theorem-like environments

**[decided]**

```html
<div class="env env-lemma" id="rl-0004" data-id="rl-0004" data-key="rl-0004" data-taxon="Lemma"
     data-style="plain" data-src="nodes/rl-0004.tex:104:611">
  <p class="env-label"><span class="taxon">Lemma</span> <span class="number">3.4</span>
     <span class="title">(Residue independent of embedding)</span></p>
  <p>Let <span class="math inline">\(\iota\)</span> be ...</p>
</div>
```

Rules: the class `env-<taxon-slug>` uses the lowercased, hyphenated taxon (`env-lemma`, `env-main-theorem`); `data-taxon` carries the display name; `data-style` one of `plain`, `definition`, `remark`; `number` omitted when unknown; `title` omitted when absent. Untagged nodes have `data-key` only.

**[decided]** A node whose key names an id also carries `data-pair`, its key with any derived id made plain (`rl-0004` for `rl-0004-ai`), and `data-hash`, the `sha256:` hash compare pairs by: the node's own text with its display-name directives dropped and every derived label made plain. A landmark's environments carry the two as well, taken from the versions its stamp kept, and still no `data-key` or `data-id`, so no live wiring reaches them; a proof in a landmark takes the pair of the statement before it, `<statement>/proof`, then `/proof/2`.

### 2.5 Proofs

**[decided]**

```html
<details class="env env-proof" id="rl-0004-proof" data-key="rl-0004/proof" data-of="rl-0004"
         data-src="nodes/rl-0004.tex:612:1420" open>
  <summary class="env-label">Proof of Theorem 3.4</summary>
  <p>...</p>
</details>
```

The label is the proof's optional argument, as `amsthm` prints it: `\begin{proof}[Answer]` reads `Answer`, and a proof with none reads `Proof`. A labelled proof node carries `data-id` as well, and a proof of a statement with an id carries `data-pair` and `data-hash` as a statement does (2.4). The tombstone TeX printed at a proof's end is `span.qed`, round its formula where the document's `\qedsymbol` is one: printed text the source does not hold, which a quote leaves out. `open` is a hint the viewer may ignore.

### 2.6 Paragraphs and inline markup

**[decided]** `p`; `em`, `strong`, `code`, `span.smallcaps`, `u`, `sup`, `sub`; `a.url[href]`; `span.footnote` containing the note text, with `data-n`, and `sup.footnote-mark`, the mark TeX printed, which a quote leaves out; `blockquote`; `div.center`; `pre`, `code` for verbatim; `pre.source`, text shown as its source because TeX has made nothing of it, whose text is exactly the span its `data-src` names, so a selection in it is a selection in the file, and which sits inside its node's own element, label and all, so the node keeps its identity; `ul`, `ol`, `dl` with `li`, `dt`, `dd`; `hr`. In a fragment made from TeX, a list whose labels TeX printed is a `dl` whose `dt` is each item's label as printed (`1.1.`, `(a)`), and `p.noindent` is a paragraph TeX set without an indent: one opening a section or an item, one continuing after a display, every one in a list. A footnote's `span.footnote` follows its mark, and the mark prints once. The table of contents TeX printed is one `p` with no `data-src`, an entry to a line, each its number and title as printed, a `br` between.

**[decided]** No block stands inside a `p`: a browser ends a `p` at the first block inside it, and the words after that block then stand in no paragraph. A paragraph that holds a display (`div.math.display`, `figure.diagram`) is therefore `div.paragraph`, with the classes and attributes it would have as a `p` (`div.paragraph.noindent`, its `data-src` the place of all its words), and a viewer sets it, selects it and quotes it as it does a `p`. In a fragment made from TeX it is rare, since TeX4ht ends a paragraph at a display and begins another after it: it holds the words TeX4ht leaves in no paragraph after the first display of a statement or a proof, with the displays among them.

**[decided]** A paragraph whose only content is empty inline math and space — `$ $` on a line of its own, which LaTeX is given to start a list on the line after a theorem's heading — is not emitted: a list in HTML starts on its own line already, and drawn it was a blank line between the heading and the list (DR-317-ikmartin).

**[decided]** `\textcolor{NAME}{text}` in prose is `<span class="tex-color" data-color="NAME">text</span>`. The colour's LaTeX name travels as written, because a publisher cannot know a document's colour definitions and a viewer knows only the names it chooses to; a name the viewer does not know inherits the surrounding colour. Dropping the colour instead loses an author's own convention, and an author who writes `\red{...}` to mark unverified text means it to be visible.

### 2.7 Math

**[decided]** Inline: `<span class="math inline">\(...\)</span>`, its TeX as the source writes it, which is what a quote copies; a fragment made from TeX takes it from the source where it reads as TeX4ht's does but for spacing. Display: `<div class="math display" id="LABEL-ID" data-label="eq:main" data-number="3.2">\[...\]</div>`, the id being the qualified key slug. TeX is passed through inside, save for what the viewer's typesetter cannot read: `\label` is removed, `\ref` is replaced by its number or label, and a macro of the author's used inside a `\text{…}` is written between dollars (DR-130). Each numbered row carries its number as a `\tag`: its label's number from the aux, else, on a document's own page, the number TeX printed there. The viewer renders it with the macro set from the manifest (plus a per-fragment set if the fragment's first element carries `data-macros="NAME"` naming a set in the manifest).

**[decided]** In a body a publisher draws from Markdown (a file's, an annotation's, a message's, a page's), mathematics is written between dollars and read as Pandoc reads it: `$$…$$` is display, and `$…$` is inline when the opening `$` has a non-space character to its right and the closing one has a non-space character to its left and no digit right after it, so the prices in "pays $5 and sells for $7" stay text. Neither holds a blank line, `\$` is a dollar sign, and code in backticks, inline or fenced, is quoted as written. The page, its headings' ids and the lines its task items name read `$` by this one rule (`loom/src/loom/records/store.py`).

### 2.8 References and citations

**[decided]**

```html
<a class="ref" data-target="rl-0004" href="#rl-0004">Lemma 3.4</a>
<a class="ref ref-eq" data-target="rl-0004#eq:main" href="#rl-0004-eq-main">(3.2)</a>
<span class="cite" data-citekey="Man12" data-postnote="Theorem 4.1">[Man12, Theorem 4.1]</span>
<a class="ref ref-dangling" data-target="rl-0099">??</a>
```

`href` values are hints for in-page anchors; the viewer resolves `data-target` through the manifest. `data-citekey` is the key a `cite` cites and `data-postnote`, present only where it has one, its postnote as the source writes it. A `cite` carries `data-target` where loom resolves it (`library.citations`): the node of the one result its postnote names, a stub until the result is read, else the reference of the work its key names; none where the library holds no work for the key. A postnote naming several results reaches their work. A `cite`'s text is the label the compiled document prints for the key (`[GP99]` for `graber-pandharipande_LocalizationVirtualClasses1999` under an alphabetic style), or the citekey when no compile records one; `data-citekey` is always the key. A reference or citation also carries `data-tex`, the command as the source writes it, and `data-at`, that command's offset in its file, by which a quote copies the command, once however many elements it is drawn as.

### 2.9 Marks

**[decided]** `<mark class="annotation" data-annotation="ID">...</mark>` around resolved quotes, in a `pre.source` at the quote's own offsets; `data-annotation` on a block with class `annotation-block` when a quote could not be located within the block's markup; a viewer draws it as it draws a `mark.annotation`, by kind, severity and state. A block may carry several ids space-separated.

**[decided]** An empty `<mark class="annotation gone" data-annotation="ID"></mark>`, one per annotation, stands where the words of an annotation whose quote is gone were in the text now, when loom can say where (specs/manifest.md §9, `version.at`); it is never inside another mark, and a displayed formula has it before its element.

**[decided]** A change's block (specs/manifest.md §1 `changes`), the leaf of the document's fragment that holds it, wraps each side of a change in `<span class="change" data-change="ID" data-side="old|new">`, the words as the person kept them and the words that would replace them, one after the other; a formula or a display that is a side takes the class `change` and both attributes on its own element. `data-change` holds the ids of the changes standing together there, space-separated. An annotation in such a block is drawn on the kept words as `mark.annotation`, and again on the new words as `<mark class="annotation moved">` when a change touches its words. A reference, a citation or any other element TeX made of a command (one carrying `data-tex` and `data-at`) whose source lies in a side is wrapped in that side's `span.change` too, so nothing of either side stands outside one. The block is in the document's terms: each element's `data-src` is the file's own offsets where the file holds its words (an in-place edit's new side, a suggested edit's old one, and everything outside the changes), an element only on words the file does not hold carries `data-new="true"` in place of one, an element at the same place as one of the document's carries its id, and the document's empty `mark.annotation.gone` marks stand in it where the document draws them. A block TeX refused is its `pre.source`, its sides wrapped the same way.

Review comparison fragments may mark changed prose with `<mark class="review-changed">`, a changed inline or display formula with the `review-changed` class on its math element, and a zero-width insertion or deletion with `<span class="review-change-point">`. TeX makes the text, and the marks go on afterwards where each word TeX printed aligns with the source word it came from; a side TeX refused is its `pre.source`, marked at the changed offsets. These classes occur only in comparison fragments; ordinary reading fragments keep their original markup.

### 2.10 Incomplete markers

**[decided]** `<span class="incomplete" data-key="KEY">TEXT</span>` where the source had `\incomplete{TEXT}`.

### 2.11 Figures and diagrams

**[decided]** `figure` with optional `figcaption`; contents either `img[src]` (relative to the build directory) or inline `svg`. A display the viewer's typesetter cannot set, a diagram (`tikzcd`, `\xymatrix`, a picture), is `figure.diagram` holding the `img` of the picture TeX drew of it, with the display's `data-src`, `data-label` and `data-number`, since the picture is drawn unnumbered; one TeX could not draw is `figure.diagram.failed` holding its source in a `pre`. An included file that writes labels over a graphic it places in a `picture` (xfig's `.pspdftex`, Inkscape's `.pdf_tex`) is one `img` in its figure, graphic and labels drawn together by the document's engine, as the PDF draws them.

### 2.12 Tables

**[decided]** `table`, `thead`, `tbody`, `tr`, `th`, `td`; cell content limited to inline markup and math. In a fragment made from TeX, `tr.rule` is a row TeX ruled above (`\hline`) and `data-align` on a cell is its column's alignment, `left`, `right` or `center`.

### 2.13 Links

**[decided]** `<a href="quilt:KEY">` or `quilt:KEY#PLACE` names something the corpus itself owns by its fixed key (DR-268-ikmartin): `quilt:state` the research state (manifest §1, plan 0.21.3), a node, or any key it holds — a proof, a labelled equation — as the manifest's `keys` and `regions` write them; a document by its path, with a key it reaches after `#`; an annotation by its id; a session by its id; a project file the viewer shows (manifest §1, `files`) by its path with its suffix, percent-encoded, with a heading's `id` after `#` in a Markdown file or notebook, `page=N` in a PDF, `L` and a line number in a text file, or an anchor in an HTML page (`quilt:notes/day1.md#setup`). A node of the library is named by its id (`quilt:tq-00K3`), a place in it by one of its anchors after `#` (`quilt:tq-00K3#tq-00K3-eq00`), and a reference's id names its work (below); a library id and a key of the person's documents are minted from one namespace and never equal (`nodes.md` §3), so one key names one thing. A `.tex` file is linked by its document or its keys, never as a file. A work of the library is named by its reference (`quilt:tq-00A1-ref`), a page of it `page=N` after `#`. **A region** drawn on a page of a work or a project PDF follows its page as `&box=x0,y0,x1,y1`, its corners in points from the page's top left (`quilt:tq-00A1-ref#page=3&box=72,100,300,180`), which is how a region on a scanned page, holding no words to quote, is asked about and noted from; a viewer opens the page with the region lit. **Quoted words** (plan 0.32, T044, T033): a place in a document or a node, a project PDF, a Markdown file or a work may end in `&quote=` and the words, URL-encoded, or be `#quote=…` alone (`quilt:papers/a.pdf#page=3&quote=the%20median%20order`, `quilt:drafting/main.tex#dm-0003&quote=every%20vertex`); a viewer opens there and lights the words where it finds them, on the page given or across the PDF or the document when none is, in a Markdown file wherever its page holds them, and opens the place whole where it does not find them. Words are cut out of the place before it is decoded, so `%26` stays an `&` in them. Any other target refuses quoted words. A note, a quote among them, is linked by its id (`quilt:n-2026-11-02-yy8ca8`), and a viewer opens what it is on. It appears in annotation and message bodies, written in their Markdown as `[text](quilt:sh-0009)` or, with no text, `[](quilt:sh-0009)`, which a viewer names itself as a reader names the thing — `Theorem 3.1` — so the name follows a renumbering. A viewer opens what the link names and, for an annotation, opens what it is on with the annotation shown. **Raw links.** Outside Markdown a link is read where it is written raw, as in an org file (`[[quilt:…][name]]`) or plain text: from `quilt:` or `cited:`, not inside a longer word, to the first whitespace, `]`, `)`, `>`, `<` or `"`, less what a sentence or a markup puts at its end (`.,;:!?'` and `*_~=`/`); an org link in brackets is read whole, to its `]`, spaces and all; an HTML page is read with its entities decoded. A link's words keep a full stop of their own by writing it `%2E`, as `loom link` does. `loom open LINK`, run inside the quilt, opens its viewer at the link, which is how an editor follows one. A publisher refuses such a link from an agent when it names nothing a viewer shows; a viewer shows a key it does not know as the key.

**[decided]** **Links into works.** `<a href="cited:SCHEME:VALUE?page=N&quote=TEXT">` names a place in a work of the library by its global identifier — `SCHEME` one of `doi`, `arxiv`, `mr`, `zbl`, compared case-insensitively, and `VALUE` as the work's entry states it — never by a citekey, so a link survives a bibliography re-export and means the same thing in a collaborator's corpus. It appears in annotation and message bodies, written in their Markdown as `[text](cited:arxiv:0805.2065v2?page=9)`. The keys are the viewer's own place keys: `page` is 1-based; `quote` is URL-encoded text to look for, on `page` when one is given and across the work when not. The same keys after `#` are read too. The publisher resolves the identifier through the identifiers the library's references state, compared as a DOI without case and an arXiv number without its version, and a viewer opens the work that states it (**not built yet** in loom's viewer, which opens the identifier at its own service until its Library opens a work's pages). `cited:work:…` names nothing: a work stating no identifier is linked as a node, `quilt:REF`.

**[decided]** **Links to applications** (plan 0.22.7). `<a href="app:NAME">` asks the publisher to open the application `NAME` on this machine (`write-api.md`, `open`), on the reader's click; a viewer with no publisher to ask leaves it unfollowed and says why. A link in any other scheme a viewer does not read (`zotero:`, `vscode:`, `https:` to another site) opens outside the viewer, never in its tab, and `javascript:`, `data:`, `file:`, `vbscript:` and `blob:` are never followed.

### 2.14 Task items

**[decided]** A list item of a project's Markdown file or a notebook's Markdown cell whose words open with `[ ] ` or `[x] ` is `<li class="task" data-done="false">`, or `data-done="true"`, with the box taken out of its words. In a Markdown file it also carries `data-task="LINE:HASH"`, its 1-based source line and a hash of that line less its box, which a tick sends back (`write-api.md`, `file-tick`) and which refuses a line that has since changed. A viewer draws the box: one that cannot write, or an item with no `data-task`, draws a box that cannot be changed. Annotations, messages and pages keep the brackets as text.

## 3. Forbidden

**[decided]** Scripts, styles, external stylesheets or fonts, iframes, forms, inline event attributes, absolute URLs except in `a.url`, and any element or class not listed here. A viewer must ignore unknown classes and render unknown elements as generic blocks; a validator must reject them. The ban is on fragments and on every body a publisher draws except a Markdown file's, which §1 governs: a frame belongs to a project's HTML file shown as a file (`write-api.md` §3) or to a Markdown file that embeds one, never to rendered mathematics, a note or a message.

## 4. Validation

**[decided]** The workspace provides `specs/tools/validate-dialect.py` (a small standalone script, a test tool both codebases run) that checks a fragment against sections 1–3: the envelope, the allowed elements, classes, and attributes, `data-src` on blocks, no block inside a `p`, and the forbidden elements. Each codebase's test suite vendors it (loom at `tests/tools/`, the viewer through the fixture check); `refresh-fixture.sh` runs it on every regenerated fragment (settled at M2).
