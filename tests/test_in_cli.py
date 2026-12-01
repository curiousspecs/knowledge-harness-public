"""The command line builds the Write Gate and the reference-manager connection from the
installation profile (increment I2, owner answer 3; increment I1 had the same gap), and
`kh ingest ocr` runs the hand-back after OCR finishes.

Nothing here reaches an account or the network: the reference manager is the recording stand-in
(`FakeZotero`), the OCR engine is the stub engine, and one test at the end uses the real
Tesseract where it is installed. No test reads a truth file.

Writes are sent only with a write key. With no key the command runs every gate, plans the writes
and records them as not sent (nothing before increment 10 writes to the owner's accounts).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from cc_rig import Sleeper, no_network  # noqa: F401
from in_rig import WRITE_KEY, front_page, make_pdf, short_root
from ocr_rig import (
    GOOD_TEXT,
    StubEngine,
    marker_page,
    needs_tesseract,
    recognition,
    scan_pdf,
    wrapped,
)
from zotero_world import FakeZotero

from knowledgeharness.cli import main
from knowledgeharness.ingest import connect, records
from knowledgeharness.ingest.ocr import TesseractEngine
from knowledgeharness.refsource.zotero_write import ZoteroConnector

pytestmark = pytest.mark.usefixtures("no_network")

READ_KEY = {"user": {}, "groups": {"30": {"library": True}}}
WRITE_ENV, READ_ENV = "KH_TEST_ZOTERO_WRITE", "KH_TEST_ZOTERO_READ"
SECRET_W, SECRET_R = "WRITE-SECRET-0123456789", "READ-SECRET-0123456789"
FRONT = [
    "Lamp Oil and Licences in the Harbour Parishes",
    "Ingrid Lindgren and Tunde Abara",
    "Harbour Economic Review 7 (2): 40-57 (2021)",
]
SCAN = "scan_0100.pdf"
# the name hand-back gives the scan below: already in library form, so the shelved file and its
# sidecar folder carry the same stem as the deposit's file
LIBRARY_SCAN = "Lindgren-Abara - 2021 - Lamp Oil and Licences in the Harbour Parishes.pdf"
TEXT_FILE = "Quill - 2020 - A Test of Page Markers [10.99999_hae.2020.9.1.1].pdf"


class Rig:
    def __init__(self, tmp: Path, mp: pytest.MonkeyPatch, *, write_key: bool, reference: bool):
        self.tmp = tmp
        self.data = tmp / "data"
        self.tree = short_root()
        self.deposit = tmp / "dep"
        self.deposit.mkdir()
        self.keys: list[str | None] = []
        self.built = 0
        self.fake = FakeZotero(key_access=WRITE_KEY if write_key else READ_KEY)
        self.fake.add_collection("COLL0001", "Parish evenings")
        self.profile = tmp / "profile.toml"
        text = f'data_root = "{self.data.as_posix()}"\n'
        if reference:
            text += (
                f'[reference]\nlibrary = "groups/30"\nwrite_key_env = "{WRITE_ENV}"\n'
                f'read_key_env = "{READ_ENV}"\n'
            )
        self.profile.write_text(text, encoding="utf-8")
        mp.setenv(READ_ENV, SECRET_R)
        if write_key:
            mp.setenv(WRITE_ENV, SECRET_W)
        else:
            mp.delenv(WRITE_ENV, raising=False)
        mp.setattr(connect, "connector_factory", self._connector)

    def _connector(self, library: str, api_key: str | None) -> ZoteroConnector:
        self.built += 1
        self.keys.append(api_key)
        return ZoteroConnector(library, self.fake, api_key=api_key, sleep=Sleeper())

    def kh(self, *args: str) -> int:
        return main(["--profile", str(self.profile), "ingest", *args])

    def rows(self, kind: str = "ingest_item") -> list[dict[str, Any]]:
        return records.rows(self.data, kind)

    def queue(self) -> list[dict[str, Any]]:
        return json.loads((self.data / "ocr_queue.json").read_text(encoding="utf-8"))

    def add_text_file(self) -> None:
        pages = [front_page("The first page has an ordinary body line of text."),
                 ["The second page has an ordinary body line of text as well."]]  # fmt: skip
        (self.deposit / TEXT_FILE).write_bytes(make_pdf(pages))

    def add_scan(self, name: str = SCAN) -> None:
        scan_pdf(self.deposit / name, [marker_page("upright", (360, 480))])

    def stub_engine(self, mp: pytest.MonkeyPatch) -> None:
        def read(image, lang, psm):  # type: ignore[no-untyped-def]
            return recognition("\n".join(FRONT + wrapped(GOOD_TEXT)))

        mp.setattr(TesseractEngine, "find", classmethod(lambda cls: StubEngine(read)))

    def ocr(self, *extra: str) -> int:
        return self.kh("ocr", "--sources", str(self.tree), "--dpi", "72", *extra)

    def deposit_cmd(self) -> int:
        return self.kh("deposit", str(self.deposit), "--sources", str(self.tree))

    def posts(self) -> int:
        return len(self.fake.writes())


@pytest.fixture
def live(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Rig:
    return Rig(tmp_path, monkeypatch, write_key=True, reference=True)


@pytest.fixture
def dry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Rig:
    return Rig(tmp_path, monkeypatch, write_key=False, reference=True)


# -- a deposit from the command line (the gap increment I1 left) ----------------------------


def test_a_deposit_from_the_command_line_is_shelved_and_catalogued_through_the_gate(
    live: Rig, capsys: pytest.CaptureFixture[str]
) -> None:
    live.add_text_file()
    assert live.deposit_cmd() == 0
    out = capsys.readouterr().out
    (row,) = live.rows()
    assert row["disposition"] == "INGESTED" and row["record_key"] in live.fake.items
    assert (live.tree / row["shelf"]).is_dir() and Path(row["shelved_path"]).is_file()
    assert "INGESTED" in out
    writes = (live.data / "writes.jsonl").read_text(encoding="utf-8")
    assert "ref.create_item" in writes and "files.shelve" in writes
    assert live.keys == [SECRET_W]


def test_a_deposit_with_no_write_key_runs_the_gates_and_sends_nothing(
    dry: Rig, capsys: pytest.CaptureFixture[str]
) -> None:
    dry.add_text_file()
    assert dry.deposit_cmd() == 0
    out = capsys.readouterr().out
    (row,) = dry.rows()
    assert row["disposition"] == "PLANNED-NOT-SENT"
    assert row["identity"] == "VERIFIED" and row["gates"]["name"] == "ok"
    assert row["record_key"] is None and row["shelved_path"] is None
    planned = " | ".join(row["planned"])
    for op in ("files.shelve", "ref.create_item", "ref.attach_linked_file"):
        assert op in planned
    assert "not sent" in out.lower() and WRITE_ENV in out
    assert dry.posts() == 0 and not dry.fake.items
    assert not list(dry.tree.rglob("*.pdf"))
    assert dry.keys == [SECRET_R]


def test_a_planned_file_is_not_counted_as_ingested_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dry run leaves the deposit as it found it: a later run with a key ingests the file."""
    rig = Rig(tmp_path, monkeypatch, write_key=False, reference=True)
    rig.add_text_file()
    assert rig.deposit_cmd() == 0
    assert rig.rows()[0]["disposition"] == "PLANNED-NOT-SENT"
    monkeypatch.setenv(WRITE_ENV, SECRET_W)
    rig.fake.key_access = WRITE_KEY
    assert rig.deposit_cmd() == 0
    assert rig.rows()[-1]["disposition"] == "INGESTED"


# -- kh ingest ocr runs the hand-back ---------------------------------------------------------


def queue_scan(rig: Rig, mp: pytest.MonkeyPatch) -> None:
    rig.add_scan()
    rig.stub_engine(mp)
    assert rig.deposit_cmd() == 0


def test_ocr_from_the_command_line_hands_the_file_back_and_catalogues_it(
    live: Rig, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    queue_scan(live, monkeypatch)
    capsys.readouterr()
    assert live.ocr() == 0
    out = capsys.readouterr().out
    assert "ocr_complete" in out and "handed back" in out
    entry = live.queue()[0]
    assert entry["status"] == "ocr_complete" and entry["handed_back_at"]
    assert entry["handed_back"] == "INGESTED" and entry["record_key"] in live.fake.items
    row = [r for r in live.rows() if r.get("from_ocr")][-1]
    assert row["disposition"] == "INGESTED" and row["gates"]["receipt"] == "ok"
    assert Path(row["shelved_path"]).is_file()
    assert live.keys.count(SECRET_W) >= 1


def test_ocr_with_no_write_key_plans_the_catalogue_writes_and_says_they_were_not_sent(
    dry: Rig, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    queue_scan(dry, monkeypatch)
    capsys.readouterr()
    assert dry.ocr() == 0
    out = capsys.readouterr().out
    assert "PLANNED-NOT-SENT" in out and "not sent" in out.lower()
    entry = dry.queue()[0]
    assert entry["status"] == "ocr_complete" and "handed_back_at" not in entry
    row = [r for r in dry.rows() if r.get("from_ocr")][-1]
    assert row["disposition"] == "PLANNED-NOT-SENT" and row["from_ocr"] is True
    assert any("ref.create_item" in p for p in row["planned"])
    assert dry.posts() == 0 and not dry.fake.items and not list(dry.tree.rglob("*.pdf"))
    assert SECRET_W not in out and dry.keys[-1] == SECRET_R


def test_the_report_says_planned_writes_were_not_sent(
    dry: Rig, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    queue_scan(dry, monkeypatch)
    assert dry.ocr() == 0
    capsys.readouterr()
    assert main(["--profile", str(dry.profile), "ingest", "report"]) == 0
    text = capsys.readouterr().out
    queued = text.split("## Queued")[1].split("##")[0]
    assert SCAN in queued and "planned, not sent" in queued
    assert "OCR queued" not in queued
    assert "Nothing ingested" in text.split("## Ingested")[1]


def test_a_planned_file_is_handed_back_for_real_once_a_write_key_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = Rig(tmp_path, monkeypatch, write_key=False, reference=True)
    queue_scan(rig, monkeypatch)
    assert rig.ocr() == 0 and rig.posts() == 0
    monkeypatch.setenv(WRITE_ENV, SECRET_W)
    rig.fake.key_access = WRITE_KEY
    assert rig.ocr() == 0
    entry = rig.queue()[0]
    assert entry["handed_back"] == "INGESTED" and entry["record_key"] in rig.fake.items


def test_a_file_handed_back_is_not_handed_back_again(
    live: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue_scan(live, monkeypatch)
    assert live.ocr() == 0
    before = live.posts()
    assert live.ocr() == 0
    assert live.posts() == before


def test_with_nothing_to_hand_back_no_connection_is_built(
    live: Rig, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    live.stub_engine(monkeypatch)
    assert live.ocr() == 0
    assert live.built == 0 and "nothing queued for OCR" in capsys.readouterr().out


def test_a_deposit_with_no_reference_table_in_the_profile_is_not_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rig = Rig(tmp_path, monkeypatch, write_key=True, reference=False)
    rig.add_scan()
    assert rig.deposit_cmd() == 2
    err = capsys.readouterr().err
    assert "not checked" in err and "[reference]" in err
    assert rig.built == 0 and rig.posts() == 0


def test_hand_back_is_not_checked_when_the_profile_has_no_library_but_a_scan_is_queued(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rig = Rig(tmp_path, monkeypatch, write_key=True, reference=True)
    queue_scan(rig, monkeypatch)
    rig.profile.write_text(f'data_root = "{rig.data.as_posix()}"\n', encoding="utf-8")
    capsys.readouterr()
    assert rig.ocr() == 2
    captured = capsys.readouterr()
    assert "ocr_complete" in captured.out  # the OCR itself ran
    assert "hand-back: not checked" in captured.err and "[reference]" in captured.err
    assert "handed_back_at" not in rig.queue()[0]


def test_a_key_the_profile_does_not_allow_refuses_the_start_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rig = Rig(tmp_path, monkeypatch, write_key=True, reference=True)
    rig.fake.key_access = {
        "user": {"write": True, "library": True},
        "groups": {"30": {"library": True, "write": True}},
    }
    rig.add_text_file()
    assert rig.deposit_cmd() == 2
    err = capsys.readouterr().err
    assert "refused" in err and "user-library.write" in err
    assert rig.posts() == 0 and not rig.fake.items and not list(rig.tree.rglob("*.pdf"))


def test_no_key_is_ever_printed_or_recorded(
    live: Rig, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    queue_scan(live, monkeypatch)
    assert live.ocr() == 0
    shown = capsys.readouterr()
    blob = shown.out + shown.err
    for path in live.data.rglob("*"):
        if path.is_file():
            blob += path.read_text(encoding="utf-8", errors="replace")
    assert SECRET_W not in blob and SECRET_R not in blob


def test_the_write_cap_of_the_profile_limits_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = Rig(tmp_path, monkeypatch, write_key=True, reference=True)
    with rig.profile.open("a", encoding="utf-8") as fh:
        fh.write("[numbers]\nmax_writes_per_run = 1\n")
    rig.add_text_file()
    assert rig.deposit_cmd() == 0
    (row,) = rig.rows()
    assert row["disposition"] != "INGESTED"
    assert len([r for r in rig.fake.writes() if "/items" in r.url]) <= 1


def test_the_liveness_rule_is_the_presence_of_the_write_key() -> None:
    assert connect.writes_are_live("k") is True
    assert connect.writes_are_live("") is False
    assert connect.writes_are_live(None) is False


def test_the_connection_module_names_no_hosted_model_route() -> None:
    source = Path(connect.__file__).read_text(encoding="utf-8")
    for word in ("anthropic", "openai", "api.anthropic"):
        assert word not in source


# -- the real engine ------------------------------------------------------------------------


@needs_tesseract
def test_i2_cli_a_scanned_front_page_is_read_and_handed_back_by_one_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from PIL import Image, ImageDraw, ImageFont

    rig = Rig(tmp_path, monkeypatch, write_key=True, reference=True)
    font = ImageFont.load_default(size=34)
    img = Image.new("L", (1240, 1000), 255)
    draw = ImageDraw.Draw(img)
    for n, line in enumerate(FRONT):
        draw.text((80, 100 + 70 * n), line, font=font, fill=0)
    scan_pdf(rig.deposit / "scan_0300.pdf", [img])
    assert rig.deposit_cmd() == 0
    capsys.readouterr()
    assert rig.kh("ocr", "--sources", str(rig.tree)) == 0
    out = capsys.readouterr().out
    entry = rig.queue()[0]
    print(f"I2-CLI handed back: {entry.get('handed_back')}; {out.strip()}")
    assert entry["handed_back"] == "INGESTED", (entry, out)
    item = rig.fake.items[entry["record_key"]]["data"]
    assert "Lindgren" in json.dumps(item["creators"]) and item["date"].startswith("2021")


# -- OCR keeps its working folder apart from the shelf ------------------------------------------


def test_a_scan_already_named_in_library_form_goes_through_ocr_and_hand_back_to_the_shelf(
    live: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    live.add_scan(LIBRARY_SCAN)
    live.stub_engine(monkeypatch)
    assert live.deposit_cmd() == 0
    assert live.ocr() == 0
    (row,) = [r for r in live.rows() if r.get("from_ocr")]
    assert row["disposition"] == "INGESTED", (row["disposition"], row["reasons"], row["unsure"])
    shelved = Path(row["shelved_path"])
    assert shelved.name == LIBRARY_SCAN and shelved.is_file()
    shelf_sidecar = live.tree / "_extracts" / shelved.stem
    assert sorted(p.name for p in shelf_sidecar.iterdir()) == [
        f"{shelved.stem}.md", "text.meta.json", "text.txt",
    ]  # fmt: skip
    assert row["record_key"] in live.fake.items
    entry = live.queue()[0]
    assert entry["handed_back"] == "INGESTED" and entry["record_key"] == row["record_key"]


def test_the_working_folder_of_the_ocr_command_is_the_data_roots_extracts_not_the_shelf(
    live: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    live.add_scan()
    live.stub_engine(monkeypatch)
    assert live.deposit_cmd() == 0
    assert live.ocr() == 0
    assert (live.data / "extracts" / Path(SCAN).stem / "text.txt").is_file()
    assert not (live.tree / "_extracts" / Path(SCAN).stem).exists()


def test_the_ocr_command_takes_a_working_folder_of_its_own(
    live: Rig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    live.add_scan()
    live.stub_engine(monkeypatch)
    assert live.deposit_cmd() == 0
    work = tmp_path / "work"
    assert live.ocr("--extracts", str(work)) == 0
    assert (work / Path(SCAN).stem / "text.txt").is_file()
    assert not (live.data / "extracts").exists()
    assert live.queue()[0]["handed_back"] == "INGESTED"


# -- kh ingest transcribe runs the hand-back, with the same not-sent path -----------------------


def finished_recording(rig: Rig) -> Path:
    """A recording deposited and queued, with the sidecar a finished run leaves, written directly
    (the model's run is tested in test_tr_model.py)."""
    from tr_rig import REMINDER, copy_fixture

    from knowledgeharness.ingest import queue
    from knowledgeharness.ingest.transcribe import check

    copy_fixture(REMINDER, rig.deposit)
    assert rig.deposit_cmd() == 0
    (entry,) = queue.read_queue(rig.data, queue.TRANSCRIPTION)
    folder = rig.data / "extracts" / Path(REMINDER).stem
    folder.mkdir(parents=True)
    segs = (check.Segment(0.0, 1.5, "The annual stocktake begins."),
            check.Segment(1.5, 3.4, "On the twenty first of March."))  # fmt: skip
    (folder / "text.txt").write_text(check.sidecar_text(segs), encoding="utf-8")
    meta = {
        "transcript": True, "source": REMINDER, "source_sha256": entry["sha256"], "kind": "audio",
        "seconds": 3.5, "language": "en", "segments": 2, "words": 10,
        "model": {"name": "stub"}, "route": "stub", "warnings": [], "dropped": [],
        "file_status": "transcribed",
    }  # fmt: skip
    (folder / "text.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    queue.update_entry(rig.data, queue.TRANSCRIPTION, entry["sha256"], status="transcribed")
    return folder


def transcribe(rig: Rig, tmp: Path) -> int:
    return rig.kh("transcribe", "--sources", str(rig.tree), "--model-cache", str(tmp / "none"))


def test_transcribe_from_the_command_line_hands_the_recording_back_and_catalogues_it(
    live: Rig, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    finished_recording(live)
    capsys.readouterr()
    assert transcribe(live, tmp_path) == 0
    out = capsys.readouterr().out
    assert "handed back" in out and "INGESTED" in out
    (row,) = [r for r in live.rows() if r.get("from_transcription")]
    assert row["disposition"] == "INGESTED" and row["record_key"] in live.fake.items
    assert live.keys.count(SECRET_W) >= 1


def test_transcribe_with_no_write_key_plans_the_writes_and_says_they_were_not_sent(
    dry: Rig, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from knowledgeharness.ingest import queue

    finished_recording(dry)
    capsys.readouterr()
    assert transcribe(dry, tmp_path) == 0
    out = capsys.readouterr().out
    assert "PLANNED-NOT-SENT" in out and "not sent" in out.lower() and "handed back" not in out
    (row,) = [r for r in dry.rows() if r.get("from_transcription")]
    assert row["disposition"] == "PLANNED-NOT-SENT"
    assert any("ref.create_item audioRecording" in p for p in row["planned"])
    (entry,) = queue.read_queue(dry.data, queue.TRANSCRIPTION)
    assert entry["status"] == "transcribed" and "handed_back_at" not in entry
    assert dry.posts() == 0 and not dry.fake.items and not list(dry.tree.rglob("*.wav"))
    assert SECRET_W not in out and dry.keys[-1] == SECRET_R


def test_transcribe_without_a_sources_tree_builds_no_connection(live: Rig, tmp_path: Path) -> None:
    finished_recording(live)
    built = live.built
    assert live.kh("transcribe", "--model-cache", str(tmp_path / "none")) == 0
    assert live.built == built and not [r for r in live.rows() if r.get("from_transcription")]
