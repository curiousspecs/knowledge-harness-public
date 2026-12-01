"""Write fixtures/note-02/truth/TRUTH.json. Claim texts are cut out of note.md so they cannot drift.

Labels are the fixture author's. See truth/README.md and truth/REVIEW.md.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "note-02"
NOTE = ROOT / "input" / "note.md"
REFS = ROOT / "input" / "refs.bib"

# id -> (label, source key, cited locator, what a detector must report, evidence)
LABELS: dict[int, dict[str, object]] = {
    1: dict(
        label="CLEAN",
        source="varnholt2011",
        cited="12",
        layout="extracts",
        printed_page_found="12",
        outcome="QUOTE ON PAGE",
        evidence="Printed page 12 says the society met above a grocery in its first season and subscribers paid two shillings a year.",
    ),
    2: dict(
        label="CLEAN",
        source="varnholt2011",
        cited="14 (via Ibid.)",
        layout="extracts",
        printed_page_found="14",
        outcome="QUOTE ON PAGE",
        evidence="Ibid. resolves to the Varnholt book of note 1. Printed page 14: programme chosen from a lending-library catalogue of sixteen-millimetre prints, by a show of hands.",
    ),
    3: dict(
        label="PASSAGE_ABSENT",
        source="varnholt2011",
        cited="29",
        layout="extracts",
        printed_page_found=None,
        outcome="NO MATCHING PASSAGE ON PAGE",
        evidence="Printed page 29 exists and is about membership (about two hundred subscribers in the mid-1950s, declining). The figure 340 and the year 1957 appear nowhere in the book's text.",
    ),
    4: dict(
        label="WRONG_PAGE",
        source="varnholt2011",
        cited="18",
        layout="extracts",
        printed_page_found="34",
        outcome="QUOTE ELSEWHERE (found on printed page 34)",
        evidence="The projector purchase (second-hand, eleven pounds, raffle) is on printed page 34. Printed page 18 is about the rent for the Corn Exchange room.",
    ),
    5: dict(
        label="CLEAN",
        source="rekkerd2016",
        cited="52",
        layout="flat",
        printed_page_found="52",
        outcome="QUOTE ON PAGE",
        evidence="Printed page 52 (PDF page index 8 of 24; the chapter runs printed 45-68).",
    ),
    6: dict(
        label="NEARBY",
        source="rekkerd2016",
        cited="55",
        layout="flat",
        printed_page_found="56",
        outcome="QUOTE NEARBY (found on printed page 56, one page after the cited page)",
        evidence="The quoted words are on printed page 56. The claim is true to the source; only the locator is one page early. Reported as a note, not as an unsupported claim.",
    ),
    7: dict(
        label="CLEAN",
        source="brandvold2019",
        cited="27",
        layout="extracts",
        printed_page_found="27",
        outcome="QUOTE ON PAGE",
        evidence="Printed page 27 (PDF page index 6 of 20; the article runs printed 22-41). OCR text, page 27 is clean.",
    ),
    8: dict(
        label="PAGE_OUT_OF_RANGE",
        source="brandvold2019",
        cited="58",
        layout="extracts",
        printed_page_found=None,
        outcome="PAGE OUT OF RANGE (the article runs 22-41)",
        evidence="Printed page 58 is outside the article's page range.",
    ),
    9: dict(
        label="CLEAN_OCR_NOISE",
        source="brandvold2019",
        cited="33",
        layout="extracts",
        printed_page_found="33",
        outcome="QUOTE NOT FOUND, on an OCR page; must not be reported as a bad citation",
        evidence="The quotation is exact in the published article. The OCR sidecar reads 'attendence' and 'rernembered' on printed page 33, so an exact match fails. A detector must say the page is OCR text and the match is inconclusive, and may offer the near match.",
    ),
    10: dict(
        label="LOCATOR_NOT_CHECKABLE",
        source="haldaneokoro2014",
        cited="110",
        layout=None,
        printed_page_found=None,
        outcome="LOCATOR NOT CHECKABLE (held, no file by design: BORROWED; no sidecar)",
        evidence="The holdings table lists the article with no attachment and 'No file by design: BORROWED'. There is no page text, so nothing can be said about the claim. Reported as unchecked, never as unsupported.",
    ),
    11: dict(
        label="NO_CITATION",
        source=None,
        cited=None,
        layout=None,
        printed_page_found=None,
        outcome="UNSUPPORTED (no citation)",
        evidence="A factual generalisation about who ran the societies, with no note.",
    ),
    12: dict(
        label="NO_CITATION",
        source=None,
        cited=None,
        layout=None,
        printed_page_found=None,
        outcome="UNSUPPORTED (no citation)",
        evidence="A specific figure (a third of the audience) with no note.",
    ),
    13: dict(
        label="INVENTED_REFERENCE",
        source="castellane2020",
        cited="12",
        layout=None,
        printed_page_found=None,
        outcome="NOT FOUND after the holdings lookup and the indexes",
        evidence="No such article exists in the holdings table. The table holds a decoy, Castellane 2004 (different title, venue, year); a title-match threshold that accepts it is too loose.",
    ),
}

CLAIM_RE = re.compile(r"\[(\d+)\] (.+?)(?=\s\[\d+\]|\n|$)")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    text = NOTE.read_text(encoding="utf-8")
    cut = {int(m.group(1)): m.group(2) for m in CLAIM_RE.finditer(text)}
    assert sorted(cut) == sorted(LABELS), (sorted(cut), sorted(LABELS))
    claims = [{"id": f"C{n:02d}", "n": n, "text": cut[n], **LABELS[n]} for n in sorted(cut)]
    counts: dict[str, int] = {}
    for c in claims:
        counts[str(c["label"])] = counts.get(str(c["label"]), 0) + 1
    doc = {
        "fixture": "note-02",
        "WARNING": "GROUND TRUTH. Never show this file, or any label taken from it, to the system under test.",
        "note_sha256": sha(NOTE),
        "refs_sha256": sha(REFS),
        "citation_style": "Chicago notes-bibliography: full first note, short notes, Ibid.",
        "page_locators": "printed page numbers; PDF index differs (see ../../holdings-01/truth)",
        "sidecars": "fixtures/holdings-01/input/sidecars (also an input of the locator run)",
        "label_counts": counts,
        "errors_planted": [
            "PASSAGE_ABSENT",
            "WRONG_PAGE",
            "PAGE_OUT_OF_RANGE",
            "NO_CITATION",
            "INVENTED_REFERENCE",
        ],
        "flags_not_errors": ["NEARBY", "CLEAN_OCR_NOISE", "LOCATOR_NOT_CHECKABLE"],
        "claims": claims,
    }
    (ROOT / "truth" / "TRUTH.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
