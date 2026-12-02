"""Compile a paper copy with and without loom's hooks in an isolated TeX environment, time a save, and read the sidecar into a report.

Usage: python3 compile.py <paper dir> <main stem> [--runs N] [--bib biber|bibtex] [--scratch DIR]
Writes <paper dir>/<stem>.report.json and prints the timings.
"""

import functools
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

TL = "/usr/local/texlive/2024/bin/universal-darwin"
HOOKS = Path(__file__).resolve().parent / "loomhooks.tex"
SP_TO_BP = 72 / 72.27 / 65536


def tex_env(scratch: Path) -> dict:
    """An environment with an empty HOME and TEXMF trees, and no TEXINPUTS, so nothing outside the paper enters a compile."""
    home = scratch / "home"
    for d in ("texmf", "texmf-var", "texmf-config", "texmf-local"):
        (home / d).mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("TEX", "BIB", "XDG"))}
    env.update(HOME=str(home), TEXMFHOME=str(home / "texmf"), TEXMFVAR=str(home / "texmf-var"), TEXMFCONFIG=str(home / "texmf-config"), TEXMFLOCAL=str(home / "texmf-local"), XDG_CONFIG_HOME=str(home / ".config"), XDG_CACHE_HOME=str(home / ".cache"), PATH=f"{TL}:/usr/bin:/bin")
    return env


def pdflatex(d: Path, stem: str, env: dict, hooks: bool, synctex: int = 0) -> float:
    """One pdflatex run, the cost of a save; returns seconds."""
    if hooks:
        args = [f"-jobname={stem}", r"\makeatletter\input{" + str(HOOKS) + r"}\makeatother\input{" + stem + "}"]
    else:
        args = [stem + ".tex"]
    t = time.perf_counter()
    subprocess.run(["pdflatex", "-interaction=nonstopmode", f"-synctex={synctex}", *args], cwd=d, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return time.perf_counter() - t


def build(d: Path, stem: str, env: dict, bib: str | None) -> None:
    pdflatex(d, stem, env, True)
    if bib:
        subprocess.run([bib, stem], cwd=d, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pdflatex(d, stem, env, True)
    pdflatex(d, stem, env, True)


@functools.cache
def source_lines(p: Path) -> list[str]:
    return p.read_text(errors="replace").splitlines() if p.exists() else []


def source_env(d: Path, file: str, line: int) -> str:
    """The environment the author wrote on a statement's first line: TeX sees `namedtheorem` where the source says `named`."""
    text = source_lines(d / file)
    m = re.search(r"\\begin\s*\{([^}]*)\}", text[line - 1]) if 0 < line <= len(text) else None
    return m.group(1) if m else ""


def clean(s: str) -> str:
    """A head field as printed: ties and protects to spaces, groups unbraced."""
    s = re.sub(r"\\protect\s*", "", s).replace("~", " ").replace(r"\nobreakspace {}", " ")
    s = re.sub(r"\\[a-zA-Z@]+\s*", " ", s)
    return re.sub(r"\s+", " ", s.replace("{", "").replace("}", "")).strip()


def read_sidecar(d: Path, stem: str) -> dict:
    stmts, refs, block, decls = {}, [], {}, []
    for raw in (d / f"{stem}.loom").read_text(errors="replace").splitlines():
        f = raw.split("|")
        k = f[0]
        if k == "decl":
            decls.append(f[1])
        elif k == "page":
            ph, tl, tw, tt, th = (int(x) * SP_TO_BP for x in f[1:6])
            block = {"paperheight": ph, "left": tl, "width": tw, "top": tt, "height": th}
        elif k == "begin":
            stmts[f[1]] = {"id": int(f[1]), "parent": int(f[2]), "env": f[3], "file": f[4], "begin": int(f[5]), "labels": [], "refs": []}
        elif k == "head" and f[1] in stmts:
            s = stmts[f[1]]
            s.setdefault("name", clean(f[2]))
            s.setdefault("number", clean(f[3]))
            s.setdefault("note", f[4])
        elif k == "end" and f[1] in stmts:
            stmts[f[1]]["end"] = int(f[2])
        elif k == "pos" and f[2] in stmts:
            stmts[f[2]][f[1]] = {"page": int(f[3]), "x": int(f[4]) * SP_TO_BP, "y": int(f[5]) * SP_TO_BP}
        elif k == "label":
            if f[2] in stmts and stmts[f[2]]["env"] == f[3]:
                stmts[f[2]]["labels"].append(f[1])
        elif k in ("ref", "cite", "uses", "todo"):
            r = {"kind": k, "keys": f[1], "stmt": int(f[2]), "file": f[3], "line": int(f[4])}
            refs.append(r)
            if f[2] in stmts:
                stmts[f[2]]["refs"].append(r)
    for s in stmts.values():
        s["src_env"] = source_env(d, s["file"], s["begin"])
        s["printed"] = " ".join(x for x in (s.get("name", ""), s.get("number", "")) if x)
    return {"block": block, "decls": decls, "statements": list(stmts.values()), "refs": refs}


def main() -> None:  # noqa: D103
    d, stem = Path(sys.argv[1]).resolve(), sys.argv[2]
    opts = dict(zip(sys.argv[3::2], sys.argv[4::2]))
    runs = int(opts.get("--runs", 5))
    scratch = Path(opts.get("--scratch", d.parent / "_tex")).resolve()
    env = tex_env(scratch)
    build(d, stem, env, opts.get("--bib"))
    shutil.copy(d / f"{stem}.pdf", d / f"{stem}.hooks.pdf")
    report = read_sidecar(d, stem)
    with_h, without = [], []
    for _ in range(runs):  # interleaved, so load from other work on the machine falls on both
        without.append(pdflatex(d, stem, env, False))
        with_h.append(pdflatex(d, stem, env, True))
    pdflatex(d, stem, env, False)
    shutil.copy(d / f"{stem}.pdf", d / f"{stem}.plain.pdf")
    pdflatex(d, stem, env, True, synctex=-1)  # the PDF the reader shows, with SyncTeX for prose outside statements
    report["timing"] = {"with_hooks": with_h, "without": without, "median_with": statistics.median(with_h), "median_without": statistics.median(without), "min_with": min(with_h), "min_without": min(without)}
    (d / f"{stem}.report.json").write_text(json.dumps(report, indent=1))
    n = len(report["statements"])
    print(f"{stem}: {n} statements, {len(report['refs'])} refs; save {statistics.median(with_h):.2f}s with hooks, {statistics.median(without):.2f}s without (median of {runs}; min {min(with_h):.2f}s and {min(without):.2f}s)")


if __name__ == "__main__":
    main()
