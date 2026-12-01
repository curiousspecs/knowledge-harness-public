"""Test rig for ingestion (increment I1). Nothing here touches an account or the network.

`make_world` copies the inputs of `deposit-01` (and nothing else) into a run folder, starts a
Write Gate over a recording stand-in for api.zotero.org (`FakeZotero`) and returns the
environment `ingest_deposit` takes. A DELETE reaching the stand-in fails the test.
"""

from __future__ import annotations

import atexit
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cc_rig import Sleeper
from helpers_gate import ATTENDED, GRANT, make_calendar, make_profile
from zotero_world import FakeZotero, raw_item

from knowledgeharness.clock import FixedClock
from knowledgeharness.fixtures import prepare_run
from knowledgeharness.gate import WriteGate, manifest_digest
from knowledgeharness.ingest import IngestEnv
from knowledgeharness.refsource.zotero_write import ZOTERO_OPERATIONS, ZoteroConnector

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = REPO_ROOT / "fixtures"
WRITE_KEY = {"user": {}, "groups": {"30": {"library": True, "write": True}}}

KEEPER_PAIR_EXACT = "Ostrander - 2013 - Door Counts at Parish Film Evenings.pdf"
EXACT_COPY = "Ostrander - 2013 - Door Counts at Parish Film Evenings (1).pdf"
NEAR_KEEPER = "Bellweather - 2017 - Carbon Arcs and Village Halls.pdf"
NEAR_COPY = "bellweather_carbon_arcs_scan-ocr.pdf"
IMAGE_ONLY = "scan_0042.pdf"
TEXT_LAYER = "Lindgren-Abara - 2021 - Lamp Oil and Licences [10.99999_hae.2021.7.2.40].pdf"
EPUB = "Oyelaran - 2008 - A Short Account of the Kinema Club.epub"
REFUSAL = "fetch_result.pdf"
MISNAMED = "Hartigan - 2010 - The Travelling Projectionist [10.99999_hae.2010.1.1.5].pdf"
AUDIO = "clip-0007.wav"
INGESTED = (KEEPER_PAIR_EXACT, NEAR_KEEPER, TEXT_LAYER, EPUB)


def short_root() -> Path:
    """A new empty folder with a short path, removed when the test run ends."""
    root = Path(tempfile.mkdtemp(prefix="kh"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    return root


@dataclass
class World:
    tmp: Path
    deposit: Path
    tree: Path
    data: Path
    gate: WriteGate
    fake: FakeZotero
    clock: FixedClock
    env: IngestEnv


def make_world(
    tmp_path: Path,
    clock: FixedClock,
    *,
    deposit: Path | None = None,
    library: list[dict[str, Any]] | None = None,
    collections: tuple[tuple[str, str], ...] = (("COLL0001", "Parish evenings"),),
    sources: Path | None = None,
    **env_kw: Any,
) -> World:
    if deposit is None:
        run = prepare_run(FIXTURES_ROOT, "deposit-01", tmp_path / "run")
        deposit = run / "input"
    fake = FakeZotero(key_access=WRITE_KEY)
    for key, name in collections:
        fake.add_collection(key, name)
    for item in library or []:
        fake.add(item)
    conn = ZoteroConnector("groups/30", fake, api_key="WRITEKEY", sleep=Sleeper())
    # a short root: the sidecar path repeats the file stem, and Windows temp folders are long
    tree = sources or short_root()
    tree.mkdir(parents=True, exist_ok=True)
    profile = make_profile(
        tmp_path,
        sources_tree=tree,
        manifest_pins={
            "cal": manifest_digest(make_calendar()[0].list_operations()),
            "ref": manifest_digest(ZOTERO_OPERATIONS),
        },
    )
    data = tmp_path / "data"
    gate = WriteGate.start(
        profile, data, {"cal": make_calendar()[0], "ref": conn}, clock=clock, run_id="run-IN"
    )
    env = IngestEnv(
        data_root=data,
        sources_tree=tree,
        gate=gate,
        clock=clock,
        run_id="run-IN",
        approval=GRANT,
        caller=ATTENDED,
        **env_kw,
    )
    return World(tmp_path, deposit, tree, data, gate, fake, clock, env)


def library_item(key: str, **fields: Any) -> dict[str, Any]:
    """A book already in the library (an item the ingestion did not make)."""
    return raw_item(key, fields.pop("itemType", "journalArticle"), **fields)


def copy_into(src: Path, folder: Path, name: str | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (name or src.name)
    shutil.copyfile(src, dest)
    return dest


def deposit_file(name: str) -> Path:
    return FIXTURES_ROOT / "deposit-01" / "input" / name


def make_pdf(pages: list[list[str]]) -> bytes:
    """A small text-layer PDF, one list of lines per page (Helvetica, no compression)."""

    def esc(line: str) -> str:
        return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objs: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, lines in enumerate(pages):
        body = (
            "BT /F1 11 Tf 14 TL 50 780 Td " + " ".join(f"({esc(t)}) Tj T*" for t in lines) + " ET"
        )
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {5 + 2 * i} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>".encode()
        )
        objs.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream".encode())
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def front_page(*body: str) -> list[str]:
    """First-page lines in the form the front-matter reader takes: title, authors, the citation
    line, a DOI, then the body."""
    return [
        "A Test of Page Markers",
        "Ada Quill",
        "Annals of Amateur Exhibition 9 (1): 1-3 (2020)",
        "https://doi.org/10.99999/hae.2020.9.1.1",
        *body,
    ]
