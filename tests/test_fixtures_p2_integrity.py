"""Internal consistency of the P2 fixtures: each label agrees with the input it labels.

These are fixture-integrity tests and read truth files, as scorer code does. No detector reads
them. They use the standard library only, so they run in CI without the builders' dependencies.
"""

from __future__ import annotations

import base64
import itertools
import json
import re
import wave
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, timedelta
from pathlib import Path

import pytest
from conftest import FIXTURES_ROOT

DELIM = re.compile(r"^===== PAGE (\d+) =====$", re.M)


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _pages(text: str) -> list[str]:
    marks = list(DELIM.finditer(text))
    assert [int(m.group(1)) for m in marks] == list(range(1, len(marks) + 1))
    return [
        text[m.end() + 1 : (marks[i + 1].start() if i + 1 < len(marks) else len(text))].rstrip("\n")
        for i, m in enumerate(marks)
    ]


# ---------------------------------------------------------------- holdings-01 and note-02

H = FIXTURES_ROOT / "holdings-01" / "input"
VARN = "Varnholt - 2011 - The Basement Screen"
BRAND = "Brandvold - 2019 - Counting Members [10.99999_jpss.2019.8.1.22]"
REKK = "Rekkerd - 2016 - Projector Lamps and Parish Halls"


def _extracts(stem: str) -> tuple[list[str], dict]:
    base = H / "sidecars" / "_extracts" / stem
    return (
        _pages((base / "text.txt").read_text(encoding="utf-8")),
        _json(base / "text.meta.json"),
    )


def _flat(stem: str) -> list[str]:
    return _pages((H / "sidecars" / "_text" / f"{stem}.txt").read_text(encoding="utf-8"))


def _at(pages: list[str], meta: dict, printed: int) -> str:
    inverse = {v: int(k) for k, v in meta["printed_page_map"].items()}
    return pages[inverse[str(printed)] - 1]


def test_sidecar_delimiters_and_meta_agree() -> None:
    truth = _json(FIXTURES_ROOT / "holdings-01" / "truth" / "TRUTH.json")
    counts = {s["stem"]: s["pages"] for s in truth["sidecars"]}
    for stem in (VARN, BRAND):
        pages, meta = _extracts(stem)
        assert len(pages) == meta["page_count"] == counts[stem]
        assert len(meta["printed_page_map"]) == len(pages)
    assert _extracts(BRAND)[1]["ocr"] is True
    assert _extracts(VARN)[1]["ocr"] is False
    assert len(_flat(REKK)) == counts[REKK]


def test_sidecar_page_maps_are_as_labelled() -> None:
    _, meta = _extracts(VARN)
    assert [meta["printed_page_map"][str(i)] for i in range(1, 7)] == list(
        ("i", "ii", "iii", "iv", "v", "vi")
    )
    assert meta["printed_page_map"]["6"] == "vi" and meta["printed_page_map"]["7"] == "1"
    assert meta["printed_page_map"]["46"] == "40"
    _, bmeta = _extracts(BRAND)
    assert bmeta["printed_page_map"]["1"] == "22" and bmeta["printed_page_map"]["20"] == "41"
    flat = _flat(REKK)
    assert flat[0].splitlines()[0] == "PROJECTOR LAMPS AND PARISH HALLS"
    assert not flat[0].rstrip().splitlines()[-1].strip().isdigit()
    for k, page in enumerate(flat[1:], start=2):
        assert page.rstrip().splitlines()[-1] == str(44 + k)


def test_holdings_table_rows_and_decoys() -> None:
    lines = (H / "HOLDINGS_IDENTIFIERS.tsv").read_text(encoding="utf-8").splitlines()
    assert [ln for ln in lines if ln.startswith("#")][-1].startswith("# last-modified-version")
    header = lines[3].split("\t")
    rows = [dict(zip(header, ln.split("\t"), strict=True)) for ln in lines[4:]]
    assert len(rows) == 12 and all(len(ln.split("\t")) == 13 for ln in lines[3:])
    by_key = {r["key"]: r for r in rows}
    assert "BORROWED" in by_key["R5TJ3W8E"]["extra"] and by_key["R5TJ3W8E"]["attachments"] == ""
    titles = {r["title"] for r in rows}
    assert "The Silent Majority Screens" not in titles
    assert {"Silent Screens in Provincial Weeklies", "Basement Screens in Memory"} <= titles
    truth = _json(FIXTURES_ROOT / "holdings-01" / "truth" / "TRUTH.json")
    for lookup in truth["lookups"]:
        if lookup["key"]:
            assert lookup["key"] in by_key
    for key in truth["decoys"] + truth["unrelated_rows"]:
        assert key in by_key or key == "W9ZD5H4G"


def test_note02_labels_agree_with_the_sidecars() -> None:
    n = FIXTURES_ROOT / "note-02"
    truth = _json(n / "truth" / "TRUTH.json")
    claims = {c["n"]: c for c in truth["claims"]}
    note = (n / "input" / "note.md").read_text(encoding="utf-8")
    for num, claim in claims.items():
        assert f"[{num}] {claim['text']}" in note
    varn, vmeta = _extracts(VARN)
    rekk = _flat(REKK)
    brand, bmeta = _extracts(BRAND)
    assert "two shillings a year" in _at(varn, vmeta, 12)  # C01
    assert "show of hands" in _at(varn, vmeta, 14)  # C02
    assert "Membership" in _at(varn, vmeta, 29) and "340" not in "".join(varn)  # C03
    assert "eleven pounds" in _at(varn, vmeta, 34)  # C04 is on 34 ...
    assert "eleven pounds" not in _at(varn, vmeta, 18)  # ... and not on the cited 18
    assert "darkening their windows" in rekk[52 - 45]  # C05
    quote = "the lamp, not the film, set the length of the evening"
    assert quote in rekk[56 - 45] and quote not in rekk[55 - 45]  # C06
    assert "ruled ledgers bought from the same stationer" in _at(brand, bmeta, 27)  # C07
    assert "58" not in bmeta["printed_page_map"].values()  # C08
    exact = "the ledger records attendance only when someone remembered to write it down"
    assert exact in claims[9]["text"] and exact not in " ".join(brand)  # C09
    assert "attendence" in _at(brand, bmeta, 33) and "rernembered" in _at(brand, bmeta, 33)
    assert not any("Haldane" in p.name for p in (H / "sidecars").rglob("*"))  # C10: no sidecar
    assert claims[11]["label"] == claims[12]["label"] == "NO_CITATION"
    assert not re.search(r"\[\^\d+\]", claims[11]["text"] + claims[12]["text"])
    refs = (n / "input" / "refs.bib").read_text(encoding="utf-8")
    assert "castellane2020" in refs  # C13 is presented as a reference
    labels = [c["label"] for c in truth["claims"]]
    assert {k: labels.count(k) for k in set(labels)} == truth["label_counts"]


# ---------------------------------------------------------------- spans-01


def test_spans_offsets_round_trip() -> None:
    s = FIXTURES_ROOT / "spans-01"
    truth = _json(s / "truth" / "TRUTH.json")
    data = (s / "input" / "doc.md").read_bytes()
    text = data.decode("utf-8")
    assert b"\r" not in data and chr(0xA0) in text
    for span in truth["spans"]:
        assert data[span["start_byte"] : span["end_byte"]].decode("utf-8") == span["text"]
        assert text[span["start_char"] : span["end_char"]] == span["text"]
    kinds = [x["srs_type"] for x in truth["spans"]]
    assert {k: kinds.count(k) for k in set(kinds)} == truth["span_counts"]
    for neg in truth["negatives"]:
        assert not any(x["start_char"] <= neg["start_char"] < x["end_char"] for x in truth["spans"])


# ---------------------------------------------------------------- todo-01

T = FIXTURES_ROOT / "todo-01"


def _tasks() -> dict[str, dict]:
    out: dict[str, dict] = {}
    section = ""
    for line in (T / "input" / "FX.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:]
            continue
        if not line.startswith("- ["):
            continue
        head, _, tail = line[6:].partition(" 🆔 ")
        tid, _, rest = tail.partition(" ")
        assert tid.startswith("FX-"), line
        out[tid] = {
            "section": section,
            "status": line[3],
            "action": re.split(r" [@#]", head, maxsplit=1)[0],
            "fields": dict(re.findall(r'@(\w+)(?::("[^"]*"|\S+))?', head)),
            "deps": re.findall(r"⛔ (\S+)", rest),
            "due": (re.search(r"📅 (\d{4}-\d{2}-\d{2})", rest) or [None, None])[1],
            "follow": (re.search(r"⏳ (\d{4}-\d{2}-\d{2})", rest) or [None, None])[1],
        }
    return out


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def _jaccard(a: str, b: str) -> float:
    x, y = _words(a), _words(b)
    return len(x & y) / len(x | y)


def test_todo_counts_fields_and_plants() -> None:
    tasks = _tasks()
    truth = _json(T / "truth" / "TRUTH.json")
    sections = [t["section"] for t in tasks.values()]
    assert {s: sections.count(s) for s in set(sections)} == {"Open": 11, "Gates": 2, "Closed": 4}
    used = {k for t in tasks.values() for k in t["fields"]}
    assert used == set(truth["fields_in_use"])
    assert _jaccard(tasks["FX-004"]["action"], tasks["FX-005"]["action"]) == pytest.approx(0.8)
    assert _jaccard(tasks["FX-004"]["action"], tasks["FX-006"]["action"]) < 0.6
    for a, b in itertools_pairs(
        [k for k, t in tasks.items() if t["section"] == "Open" and k not in ("FX-004", "FX-005")]
    ):
        assert _jaccard(tasks[a]["action"], tasks[b]["action"]) < 0.6, (a, b)
    assert tasks["FX-014"]["section"] == "Closed"
    assert "evidence" not in tasks["FX-014"]["fields"] and "by" not in tasks["FX-014"]["fields"]
    for tid in ("FX-013", "FX-015", "FX-016"):
        assert {"evidence", "by"} <= set(tasks[tid]["fields"])
    assert tasks["FX-G001"]["follow"] == "2026-11-09"
    assert (date(2026, 11, 16) - date(2026, 11, 9)).days == 7
    assert "gate:FX-G001" not in " ".join(str(t["fields"].get("src", "")) for t in tasks.values())
    for tid, t in tasks.items():
        if t["section"] == "Open":
            assert t["due"] or "undated" in t["fields"], tid
        if t["section"] == "Gates":
            assert "holder" in t["fields"], tid
    for gate in ("FX-G001", "FX-G002"):
        assert any(gate in " ".join(t["deps"]) for t in tasks.values()), gate


def itertools_pairs(items: list[str]) -> list[tuple[str, str]]:
    return [(a, b) for i, a in enumerate(items) for b in items[i + 1 :]]


def test_todo_calendar_links() -> None:
    tasks = _tasks()
    events = {e["id"]: e for e in json.loads((T / "input" / "calendar.json").read_text("utf-8"))}
    assert tasks["FX-002"]["due"] == events["evt-b01"]["start"][:10]
    assert tasks["FX-003"]["due"] != events["evt-b02"]["start"][:10]
    assert tasks["FX-003"]["fields"]["cal"] == "evt-b02"
    linked = {t["fields"]["cal"] for t in tasks.values() if "cal" in t["fields"]}
    assert "evt-b03" not in linked


def test_todo_file_is_in_canonical_order() -> None:
    tasks = _tasks()
    open_ids = [k for k, t in tasks.items() if t["section"] == "Open"]
    pri = {"🔺": 0, "⏫": 1, "🔼": 2, "🔽": 3, "⏬": 4}
    lines = {
        ln.split(" 🆔 ")[1].split()[0]: ln
        for ln in (T / "input" / "FX.md").read_text(encoding="utf-8").splitlines()
        if " 🆔 " in ln
    }

    def key(tid: str) -> tuple[str, int, str]:
        p = next((v for k, v in pri.items() if k in lines[tid]), 9)
        return (tasks[tid]["due"] or "9999", p, tid)

    assert open_ids == sorted(open_ids, key=key)
    gate_ids = [k for k, t in tasks.items() if t["section"] == "Gates"]
    assert gate_ids == sorted(gate_ids, key=lambda g: tasks[g]["follow"])
    data = (T / "input" / "FX.md").read_bytes()
    assert b"\r" not in data and data.endswith(b"\n") and b" \n" not in data


# ---------------------------------------------------------------- project-01

P = FIXTURES_ROOT / "project-01" / "input"


def _front(path: Path) -> str:
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    return text.split("---\n")[1]


def _tracks(path: Path) -> dict[str, str]:
    block = _front(path).split("tracks:\n")[1]
    out = {}
    for name, after in re.findall(r"- name: (.+)\n    after:(.*)", block):
        out[name] = after.strip().strip('"')
    return out


def _track_state(after: str) -> str:
    if after.startswith("none-because:"):
        return "NONE-RECORDED"
    return "HARVESTED" if after and (P / after).is_file() else "UNHARVESTED"


def test_project_harvest_states_are_as_labelled() -> None:
    truth = _json(FIXTURES_ROOT / "project-01" / "truth" / "TRUTH.json")
    panel = P / "activities" / "2026-11-panel-Ångström.md"
    tracks = {n: _track_state(a) for n, a in _tracks(panel).items()}
    assert tracks == truth["plants"][0]["tracks"]
    visit = P / "activities" / "2026-10-reading-room-visit.md"
    first = {n: _track_state(a) for n, a in _tracks(visit).items()}
    assert "UNHARVESTED" not in first.values() and "NONE-RECORDED" in first.values()
    assert "status: planned" in _front(P / "activities" / "2026-12-site-visit.md")


def test_project_series_decisions_and_status() -> None:
    def occurrences(path: Path) -> set[str]:
        return set(re.findall(r"- date: (\S+)", _front(path)))

    start = date(2026, 10, 5)
    weekly = {(start + timedelta(weeks=k)).isoformat() for k in range(6)}  # to 2026-11-09
    assert weekly - occurrences(P / "obligations/minute-queue-check.md") == {"2026-11-02"}
    biweekly = {(date(2026, 10, 2) + timedelta(weeks=2 * k)).isoformat() for k in range(4)}
    assert biweekly == occurrences(P / "obligations/backup-check.md")
    assert "revisit_on: 2026-12-01" in _front(P / "decisions/2026-11-02-keynote.md")
    assert re.search(r"revisit_on:\s*$", _front(P / "decisions/2026-10-20-venue.md"), re.M)
    claims = (P / "status" / "claims-2026-11-16.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (\d) \| (.+?) \|(.*?)\|$", claims, re.M)
    on_disk = {n: bool(a.strip()) and (P / a.strip()).is_file() for n, _, a in rows}
    assert on_disk == {"1": False, "2": True, "3": False, "4": False, "5": True}
    assert "supersedes: R-2026-06-02-abstract-deadline" in _front(
        P / "rulings/R-2026-09-14-abstract-deadline.md"
    )
    assert "stage: DRAFTING" in _front(P / "RECORD.md")
    assert "| SUBMITTED |" in (P / "PROJECT_REGISTER.md").read_text(encoding="utf-8")


def test_project_deadlines_against_the_calendar() -> None:
    events = json.loads((P / "calendar.json").read_text("utf-8"))["events"]
    days = {e["start"][:10] for e in events}
    assert "2027-01-29" in days and "2027-02-05" in days
    assert "2027-03-12" not in days
    assert "12 March 2027" in (P / "sources/fellowship-call.md").read_text("utf-8")


def test_project_byte_features() -> None:
    assert b"\r\n" in (P / "decisions/2026-11-02-keynote.md").read_bytes()
    assert (P / "activities" / "2026-11-panel-Ångström.md").is_file()
    assert chr(0xA0).encode() in (P / "sources/fellowship-call.md").read_bytes()
    others = [p for p in P.rglob("*.md") if p.name != "2026-11-02-keynote.md"]
    assert all(b"\r" not in p.read_bytes() for p in others)


# ---------------------------------------------------------------- deposit-01

D = FIXTURES_ROOT / "deposit-01" / "input"


def _content_streams(raw: bytes) -> list[bytes]:
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\n?endstream", raw, re.S):
        body = m.group(1)
        try:
            if body.rstrip().endswith(b"~>"):
                body = base64.a85decode(body.rstrip()[:-2], adobe=False)
            out.append(zlib.decompress(body))
        except (ValueError, zlib.error):
            out.append(body)
    return out


def _pdf(name: str) -> tuple[int, bool, bool]:
    raw = (D / name).read_bytes()
    pages = len(re.findall(rb"/Type\s*/Page\b", raw))
    has_text = any(b") Tj" in s for s in _content_streams(raw))
    has_image = b"/Subtype /Image" in raw
    return pages, has_text, has_image


def test_deposit_files_match_the_labels() -> None:
    truth = _json(FIXTURES_ROOT / "deposit-01" / "truth" / "TRUTH.json")
    files = truth["files"]
    assert sorted(p.name for p in D.iterdir()) == sorted(files)
    pdfs = {n: t for n, t in files.items() if n.endswith(".pdf")}
    for name, t in pdfs.items():
        pages, has_text, has_image = _pdf(name)
        assert pages == t.get("pages", files.get(t.get("of"), {}).get("pages")), name
        if name == "scan_0042.pdf":
            assert has_image and not has_text
        else:
            assert has_text, name
    a, b = (D / n for n in files if "Door Counts" in n)
    assert a.read_bytes() == b.read_bytes()
    assert files[b.name]["sha256_equal"] is True
    near = files["bellweather_carbon_arcs_scan-ocr.pdf"]
    assert near["token_jaccard_vs_keeper"] >= 0.80
    assert truth["max_token_jaccard_between_distinct_works"] < 0.42
    assert _pdf("fetch_result.pdf")[0] == 1
    assert (D / "fetch_result.pdf").stat().st_size < 6000
    assert _pdf("Lindgren-Abara - 2021 - Lamp Oil and Licences [10.99999_hae.2021.7.2.40].pdf")[2]


def test_deposit_epub_and_audio() -> None:
    with zipfile.ZipFile(D / "Oyelaran - 2008 - A Short Account of the Kinema Club.epub") as z:
        first = z.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
        assert z.read("mimetype") == b"application/epub+zip"
        for name in z.namelist():
            if name.endswith((".xml", ".xhtml", ".opf")):
                ET.fromstring(z.read(name))
        assert b"A Short Account of the Kinema Club" in z.read("OEBPS/content.opf")
        assert len([n for n in z.namelist() if n.startswith("OEBPS/ch")]) == 3
    with wave.open(str(D / "clip-0007.wav")) as w:
        seconds = w.getnframes() / w.getframerate()
        assert w.getnchannels() == 1 and w.getframerate() == 16000
    assert 5 < seconds < 20
    truth = _json(FIXTURES_ROOT / "deposit-01" / "truth" / "TRUTH.json")
    script = (FIXTURES_ROOT / "deposit-01" / "truth" / "audio-script.txt").read_text("utf-8")
    assert truth["files"]["clip-0007.wav"]["words"] == len(script.split())


def test_deposit_ocr_reference_has_four_pages() -> None:
    ref = (FIXTURES_ROOT / "deposit-01" / "truth" / "ocr-reference.txt").read_text("utf-8")
    assert len(_pages(ref)) == 4
    manifest = (D / "_DEPOSIT_MANIFEST.md").read_text(encoding="utf-8")
    for p in D.iterdir():
        if p.name != "_DEPOSIT_MANIFEST.md":
            assert p.name in manifest


# ---------------------------------------------------------------- transcribe-01

TR = FIXTURES_ROOT / "transcribe-01"


def test_transcribe_01_passage_offsets_agree_with_the_wav_and_the_scripts() -> None:
    truth = _json(TR / "truth" / "TRUTH.json")
    minutes = truth["files"]["reading_room_minutes.wav"]
    with wave.open(str(TR / "input" / "reading_room_minutes.wav")) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
        seconds = w.getnframes() / 16000
    passages = minutes["passages"]
    assert len(passages) == 3 and passages[0]["start_s"] == 0.0
    assert passages[-1]["end_s"] == pytest.approx(seconds, abs=0.001)
    for before, after in itertools.pairwise(passages):
        assert after["start_s"] - before["end_s"] == pytest.approx(truth["gap_seconds"], abs=0.001)
    script = (TR / "truth" / minutes["script"]).read_text(encoding="utf-8").splitlines()
    assert script == [p["text"] for p in passages]
    for name in ("reading_room_minutes.wav", "map_cabinet_notice.mp4", "stocktake_reminder.wav"):
        entry = truth["files"][name]
        read = (TR / "truth" / entry["script"]).read_text(encoding="utf-8")
        assert " ".join(read.split()) == " ".join(p["text"] for p in entry["passages"])


def test_transcribe_01_silence_between_passages_is_digital_silence() -> None:
    truth = _json(TR / "truth" / "TRUTH.json")
    p = truth["files"]["reading_room_minutes.wav"]["passages"]
    with wave.open(str(TR / "input" / "reading_room_minutes.wav")) as w:
        w.setpos(int(p[0]["end_s"] * 16000) + 100)
        gap = w.readframes(int(truth["gap_seconds"] * 16000) - 200)
    assert gap == b"\x00" * len(gap)


def test_transcribe_01_the_damaged_file_is_not_a_wav_and_the_video_is_an_mp4() -> None:
    damaged = TR / "input" / "damaged_recording.wav"
    assert damaged.read_bytes()[:4] == b"RIFF"
    with pytest.raises((wave.Error, EOFError)), wave.open(str(damaged)):
        pass
    assert (TR / "input" / "map_cabinet_notice.mp4").read_bytes()[4:8] == b"ftyp"
