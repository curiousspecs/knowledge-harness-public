"""Check the OCR verdict thresholds (15 tokens, good-word ratio 0.55) on real scanned pages.

The pages are 14 single-page PDFs of the Library of Congress Chronicling America collection
(American newspapers 1774 to 1809; public domain; published as CC0 in the Hugging Face dataset
RevolutionCrossroads/loc_chronicling_america_1770-1810). They are downloaded, checked against the
hashes below (a file with another hash is refused) and are not stored in this repository. Each page is rendered to a bitmap (the file's own
hidden text layer is ignored) and read as an image-only page by the OCR code. The file's hidden text
layer is the library's own OCR; it is used only as a rough yardstick (share of the engine's words
found in it), not as truth.

Run: python check_real_scans.py <download folder> [--dpi 300]
Needs network access to huggingface.co the first time, and Tesseract.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

import pypdfium2 as pdfium

from knowledgeharness.ingest.ocr import OcrSettings, TesseractEngine
from knowledgeharness.ingest.ocr import page as ocrpage

BASE = (
    "https://huggingface.co/datasets/RevolutionCrossroads/loc_chronicling_america_1770-1810"
    "/resolve/main/media/"
)
HASHES = {  # page path under BASE -> sha256 of the file as downloaded on 2026-11-29
    "sn82014782/1791-04-16_2_2.pdf": "d58ee629353c19281ae60dd42d2ad188e2f1d44ad7edb44bfd2fbd96e6d06781",
    "sn82014782/1795-06-06_1_4.pdf": "e5c732086df06e00c9ba47764443234da31466243ce157f094243d27c55ef5fa",
    "sn82016133/1778-02-17_1_1.pdf": "0e1b6f83abe4f2d8920286ed07b09eddfb6e275443c42117d26f4790190da565",
    "sn82016133/1778-02-17_1_2.pdf": "ec9673e471745ea64aff28f137916eff18f2e0b108b224416f86a6ed7ac4e0f1",
    "sn82016376/1774-02-08_1_4.pdf": "39ba39aa9001740a740df64fd9246bfe215f7876ee6d953438ab650a8af18024",
    "sn82016376/1774-03-22_1_2.pdf": "686295be6b17b921b0cf8ae69294ff4116e2cdb7744b506ea46579c481bd17b9",
    "sn83016063/1800-03-31_1_2.pdf": "145e81de21775671a4387c2972588a5d8e2a70ae6168f18d808e2e6d543a3b64",
    "sn83016063/1801-02-09_1_3.pdf": "e4699eecd559141acea24af7dce593c4f175bd5d5ec20511e69f09bb8c675961",
    "sn83020452/1776-07-19_1_1.pdf": "2f642732b728aa6d4bd8ffd417734567e9d44126630a9ac6964e7eb8ba2f4fe0",
    "sn83020452/1776-07-19_1_3.pdf": "6161fcf3f380294aaee727bcfa90e40e039a3f1c59505e72c08df7578b63cc1f",
    "sn82014385/1809-07-08_1_1.pdf": "73edc82b6c773bef7b9759de0b96c4d7f7283534b19ea8979d38bf727ccbf2e7",
    "sn82014385/1809-07-08_1_2.pdf": "279fc21d637ee0bbce004b24f3927f2078451e387dd8b639a8adfa5a7ead0a77",
    "sn82014385/1809-07-12_1_1.pdf": "28f4f8656f9bb9dd848d254dc64e0bdc0bac49e41125a68225ba6fabe161cc49",
    "sn82014385/1809-07-15_1_3.pdf": "bfaaeb6756c03bd473e1a3e5ffc8bc03fb30fe6664a338b6bf84e75e6b24e877",
}
PAGES = list(HASHES)


def fetch(folder: Path, name: str) -> Path:
    dest = folder / name.replace("/", "_")
    if not dest.exists():
        with urllib.request.urlopen(BASE + name, timeout=120) as resp:
            dest.write_bytes(resp.read())
    return dest


def words(text: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Za-z]{3,}", text)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--dpi", type=int, default=300)
    args = ap.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    engine = TesseractEngine.find()
    if engine is None:
        print("not checked: Tesseract not found", file=sys.stderr)
        return 2
    settings = OcrSettings(lang="eng", dpi=args.dpi)
    rows = []
    for name in PAGES:
        path = fetch(args.folder, name)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        if HASHES.get(name) != sha:
            print(f"hash differs for {name}: {sha}", file=sys.stderr)
            return 1
        page = pdfium.PdfDocument(str(path))[0]
        width, height = page.get_size()
        dpi = ocrpage.render_dpi(width, height, settings)
        lib_words = set(words(ocrpage.native_text(page)))
        text, note = ocrpage._read_image(ocrpage.render(page, dpi), engine, settings, dpi)
        got = words(text)
        found = sum(1 for w in got if w in lib_words)
        rows.append(
            {
                "page": name, "sha256": sha, "dpi": dpi, "tokens": note.tokens, "good": note.good,
                "ratio": note.ratio, "verdict": note.verdict, "rotation": note.rotation,
                "collapsed": note.collapsed, "second_pass": note.second_pass,
                "words_3plus": len(got), "found_in_library_text": found,
                "share_found": round(found / len(got), 3) if got else None,
            }
        )  # fmt: skip
        print(json.dumps(rows[-1]), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
