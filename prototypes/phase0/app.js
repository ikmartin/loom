// The phase-0 reader: the compiled PDF in PDF.js, each statement outlined from the sidecar, a selection sent to the server to be mapped to source. In the console, runCases() and sweep(name) give the report's selection numbers.
import * as pdfjs from "./node_modules/pdfjs-dist/build/pdf.mjs";

pdfjs.GlobalWorkerOptions.workerSrc = "./node_modules/pdfjs-dist/build/pdf.worker.mjs";
const SCALE = Number(new URLSearchParams(location.search).get("scale") || 1.4);
const [pagesEl, resultEl, paperEl] = ["pages", "result", "paper"].map((id) => document.getElementById(id));
const views = []; // per page: {viewport, el}
let paper, report, last;

async function open(name, only = null) {
  paper = name;
  pagesEl.innerHTML = "";
  views.length = 0;
  report = await (await fetch(`paper/${name}/report.json`)).json();
  const doc = await pdfjs.getDocument({ url: `paper/${name}/doc.pdf` }).promise;
  for (let n = 1; n <= doc.numPages; n++) {
    if (only && !only.includes(n)) continue;
    const page = await doc.getPage(n);
    const viewport = page.getViewport({ scale: SCALE });
    const el = Object.assign(document.createElement("div"), { className: "page" });
    el.dataset.page = n;
    el.style.cssText = `width:${viewport.width}px; height:${viewport.height}px; --scale-factor:${SCALE}; --total-scale-factor:${SCALE}`;
    const canvas = Object.assign(document.createElement("canvas"), { width: viewport.width, height: viewport.height });
    const text = Object.assign(document.createElement("div"), { className: "textLayer" });
    el.append(canvas, text);
    pagesEl.append(el);
    views[n] = { viewport, el };
    await page.render({ canvasContext: canvas.getContext("2d"), viewport }).promise;
    await new pdfjs.TextLayer({ textContentSource: page.streamTextContent(), container: text, viewport }).render();
  }
  drawOutlines();
}

// A statement spans from its begin mark to its end mark, across the text block's width; pages between are covered whole.
function drawOutlines() {
  const B = report.block;
  const blockTop = B.paperheight - B.top, blockBottom = B.paperheight - B.top - B.height;
  for (const s of report.statements) {
    if (!s.b || !s.e) continue;
    const e = s.e.page > s.b.page || s.e.y <= s.b.y ? s.e : s.b;
    for (let p = s.b.page; p <= e.page; p++) {
      const v = views[p];
      if (!v) continue;
      const top = p === s.b.page ? s.b.y + 12 : blockTop, bottom = p === e.page ? e.y - 4 : blockBottom;
      const [x1, y1] = v.viewport.convertToViewportPoint(B.left - 4, bottom);
      const [x2, y2] = v.viewport.convertToViewportPoint(B.left + B.width + 4, top);
      const box = document.createElement("div");
      box.className = "outline" + (p > s.b.page ? " cont" : "");
      Object.assign(box.style, { left: `${Math.min(x1, x2)}px`, top: `${Math.min(y1, y2)}px`, width: `${Math.abs(x2 - x1)}px`, height: `${Math.abs(y2 - y1)}px` });
      if (p === s.b.page) box.innerHTML = `<span>${s.printed || s.env}${s.labels.length ? " · " + s.labels[0] : ""}</span>`;
      v.el.append(box);
    }
  }
}

// The selection's page and the PDF point of its middle, which pick the statement (and SyncTeX's line); its text, which the server aligns.
async function resolveSelection(sel) {
  const range = sel.getRangeAt(0);
  const pageEl = range.startContainer.parentElement.closest(".page");
  const n = Number(pageEl.dataset.page);
  const r = range.getBoundingClientRect(), p = pageEl.getBoundingClientRect();
  const [x, y] = views[n].viewport.convertToPdfPoint((r.left + r.right) / 2 - p.left, (r.top + r.bottom) / 2 - p.top);
  const body = { paper, page: n, x, y, text: sel.toString() };
  last = await (await fetch("resolve", { method: "POST", body: JSON.stringify(body) })).json();
  last.selected = body.text;
  show(last);
  return last;
}

function show(r) {
  const esc = (t) => String(t).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);
  if (!r.ok) return (resultEl.innerHTML = "<p>No source found for this selection.</p>");
  const s = r.statement;
  resultEl.innerHTML = `<p><b>${s ? esc(s.printed) : "prose"}</b> ${s ? esc(s.label || "fp " + s.fingerprint) : ""}${r.display ? " · whole display" : ""} · ${r.matched}/${r.words} words · ${r.ms} ms</p>
    <p>Selected on the page:</p><pre>${esc(r.selected)}</pre><p>Source (${esc(r.file)}, chars ${r.start}–${r.end}):</p><pre>${esc(r.quote)}</pre>
    <input id="comment" placeholder="note" style="width:100%"><button id="save">Store note</button><pre id="stored"></pre>`;
  document.getElementById("save").onclick = async () => {
    const note = await (await fetch("note", { method: "POST", body: JSON.stringify({ paper, resolved: r, comment: document.getElementById("comment").value }) })).json();
    document.getElementById("stored").textContent = JSON.stringify(note, null, 1);
  };
}

document.addEventListener("mouseup", () => {
  const sel = window.getSelection();
  if (sel.rangeCount && sel.toString().trim() && sel.anchorNode.parentElement.closest(".textLayer")) resolveSelection(sel);
});

// For measuring: select from the first occurrence of `from` on a page (in a span after the one holding `after`, if given) to the end of the next occurrence of `to`, as a reader's drag would, and resolve it.
window.selectAndResolve = async (n, from, to, after = null) => {
  const spans = [...views[n].el.querySelectorAll(".textLayer span")].filter((s) => s.firstChild?.nodeType === 3);
  const find = (needle, after) => {
    for (let i = after; i < spans.length; i++) {
      const k = spans[i].textContent.indexOf(needle);
      if (k >= 0) return [i, k];
    }
    return null;
  };
  const anchor = after ? find(after, 0) : [0, 0];
  if (!anchor) return { error: `no "${after}" on page ${n}` };
  const a = find(from, anchor[0] + (after ? 1 : 0));
  if (!a) return { error: `no "${from}" on page ${n}` };
  const b = find(to, a[0]);
  if (!b) return { error: `no "${to}" after "${from}"` };
  const range = document.createRange();
  range.setStart(spans[a[0]].firstChild, a[1]);
  range.setEnd(spans[b[0]].firstChild, b[1] + to.length);
  const sel = window.getSelection();
  sel.removeAllRanges();
  sel.addRange(range);
  return resolveSelection(sel);
};
window.openPaper = open;

// Runs cases.json: each selection is resolved and its quote compared with the source the case expects.
window.runCases = async () => {
  const cases = await (await fetch("cases.json")).json();
  const out = [];
  for (const c of cases) {
    await open(c.paper, [c.page]);
    const r = await window.selectAndResolve(c.page, c.from, c.to, c.after);
    const flat = (t) => (t || "").replace(/\s+/g, " ").trim();
    out.push({ case: c.name, selected: r.selected, statement: r.statement?.printed ?? "prose", quote: r.quote, display: r.display, exact: flat(r.quote) === flat(c.expect) && (!c.line || r.line === c.line), line: r.line, covers: flat(r.quote).includes(flat(c.expect)), ms: r.ms, error: r.error });
  }
  return out;
};

// Measures unchosen selections: in each one-page statement, a run of three to eight text-layer items from a seeded random start; a hit lands inside the statement's lines and its quote holds the selection's words of three letters or more, in order.
window.sweep = async (name, seed = 1) => {
  await open(name);
  const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const words = (t) => (t || "").toLowerCase().match(/[a-z]{3,}/g) || [];
  const res = [];
  for (const s of report.statements.filter((s) => s.b && s.e && s.b.page === s.e.page)) {
    const v = views[s.b.page], pr = v.el.getBoundingClientRect();
    const [, top] = v.viewport.convertToViewportPoint(0, s.b.y + 8), [, bottom] = v.viewport.convertToViewportPoint(0, s.e.y - 2);
    const spans = [...v.el.querySelectorAll(".textLayer span")].filter((x) => { const r = x.getBoundingClientRect(); return x.firstChild?.length && r.top - pr.top >= top && r.bottom - pr.top <= bottom + 4; });
    if (spans.length < 3) continue;
    const i = Math.floor(rand() * (spans.length - 2)), j = Math.min(spans.length - 1, i + 2 + Math.floor(rand() * 6));
    const range = document.createRange();
    range.setStart(spans[i].firstChild, 0);
    range.setEnd(spans[j].firstChild, spans[j].firstChild.length);
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    const r = await resolveSelection(window.getSelection());
    const want = words(r.selected);
    let k = 0;
    for (const w of words(r.quote)) if (w === want[k]) k++;
    res.push({ s: s.printed, inside: r.ok && r.line >= s.begin && r.line <= s.end, words: k === want.length, display: r.display, sel: r.selected, quote: r.quote });
  }
  return res;
};

const papers = await (await fetch("papers")).json();
paperEl.innerHTML = papers.map((p) => `<option>${p}</option>`).join("");
paperEl.onchange = () => open(paperEl.value);
const want = new URLSearchParams(location.search).get("paper");
if (want) paperEl.value = want;
const only = new URLSearchParams(location.search).get("pages");
open(paperEl.value, only && only.split(",").map(Number));
