"""The real `loom serve` for the end-to-end tests that need its own headers (`served.e2e.ts`): `uv run --project ../loom python tests/e2e/served.py PORT`, from `viewer/`.

It serves a copy of the built viewer with `probe.html` beside it, on a scratch quilt holding a note with a formula and a PDF, with HOME and the XDG folders inside the same scratch folder, so nothing of the person's is read or written, with arXiv and doi.org at an address of this machine where nothing listens, so no request leaves it, and with no agent marker, since the person runs loom serve.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def pdf(lines: list[str]) -> bytes:
    """A PDF of letter pages, each with its line of text in Helvetica, as `stand-in.ts` writes one."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>"]
    objects.append(
        f"<< /Type /Pages /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(len(lines)))}] /Count {len(lines)} >>"
    )
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, line in enumerate(lines):
        text = f"BT /F1 40 Tf 72 {600 - 40 * i} Td ({line}) Tj ET"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>"
        )
        objects.append(f"<< /Length {len(text)} >>\nstream\n{text}\nendstream")
    out, at = "%PDF-1.4\n", []
    for i, o in enumerate(objects):
        at.append(len(out))
        out += f"{i + 1} 0 obj\n{o}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{n:010d} 00000 n \n" for n in at)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


scratch = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.mkdtemp(prefix="loom-served-"))
os.environ["HOME"] = str(scratch / "home")
for name, sub in (("CONFIG", ".config"), ("DATA", ".local/share"), ("STATE", ".local/state"), ("CACHE", ".cache")):
    os.environ[f"XDG_{name}_HOME"] = str(scratch / "home" / sub)
os.environ["LOOM_ARXIV"] = os.environ["LOOM_DOI"] = "http://127.0.0.1:9"
viewer = scratch / "viewer"
shutil.copytree(HERE.parents[1] / "build", viewer)
shutil.copy(HERE / "probe.html", viewer / "probe.html")
quilt = scratch / "quilt"
(quilt / "notes").mkdir(parents=True, exist_ok=True)
(quilt / "notes/a.md").write_text("# A note\n\nIts formula is $x^2 + y^2$.\n", encoding="utf-8")
(quilt / "quilt.toml").touch()  # so an agent's commands run in it know it for a quilt (`filed.e2e.ts`)
(quilt / "plan.pdf").write_bytes(pdf(["one", "two"]))

from loom.cli import AGENT_MARKERS, main  # noqa: E402 -- after HOME and the XDG folders are the scratch ones

for marker in AGENT_MARKERS:  # the tests may be run by an agent; this loom serve is the stand-in person's, on a scratch HOME and quilt
    os.environ.pop(marker, None)

sys.argv = ["loom", "serve", str(quilt), "--port", sys.argv[1], "--viewer", str(viewer)]
if parent := os.environ.get("TEST_RESEARCH_PARENT"):
    sys.argv.extend(["--research-parent", parent])
try:
    main()
finally:
    shutil.rmtree(scratch, ignore_errors=True)
