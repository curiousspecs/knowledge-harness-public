"""Rebuild fixtures/spans-01 (input/doc.md and truth/TRUTH.json) from the segments below.

The document is assembled from (kind, text) segments, so every label offset is computed from the
bytes written and cannot drift. Everything in the document is invented. Standard library only.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "spans-01"
NBSP = "\u00a0"

# kind None is plain prose. Kinds: front_matter, code_block, code_inline, link, quotation,
# citation, table, math.
P = None
SEGMENTS: list[tuple[str | None, str]] = [
    (
        "front_matter",
        '---\ntitle: "A Synthetic Document for Protected Spans"\nauthor: "A. Fixture"\n'
        'date: 2026-11-16\ntags: [fixture, spans, "delve into"]\n---\n',
    ),
    (P, "\n# Protected spans, with some prose around them\n\n"),
    (
        P,
        "In this section we delve into the rich tapestry of small-gauge exhibition. It is important "
        "to note that the argument is modest. ",
    ),
    ("link", "[the survey page](https://survey.example.org/small-gauge?ref=a&b=2)"),
    (P, " collects the evidence, and the editors say so at length "),
    ("citation", "(Varnholt 2011, 12)"),
    (P, ". Their account, in conclusion, is a testament to the care of volunteers.\n\n"),
    (P, "One organiser wrote: "),
    (
        "quotation",
        "\u201cWe set out to delve into every minute book in the county, and we found a rich "
        "tapestry of small quarrels.\u201d",
    ),
    (P, " A second voice is less certain, and says that "),
    ("quotation", '"the lamp set the length of the evening"'),
    (P, " and nothing else did.\n\n"),
    (
        "quotation",
        "> The committee voted to hire the room for the winter.\n> It did not vote on the films.\n",
    ),
    (P, "\nThe tool is invoked as "),
    ("code_inline", "`kh check --all`"),
    (P, " and, when a path has a backtick in it, as "),
    ("code_inline", "`` kh open `dir`" + NBSP + "name ``"),
    (P, ". Navigating the complexities of this is left to the reader.\n\n"),
    (
        "code_block",
        "```python\n# We delve into the tapestry here; this comment is code.\n"
        'def total(prices):\n    return sum(prices)  # "quoted" and [linked](x)\n```\n',
    ),
    (P, "\nA reference-style link reads "),
    ("link", "[the finding aid][fa]"),
    (P, ", and a bare address is written "),
    ("link", "<https://records.example.org/finding-aid>"),
    (P, ". The definition sits below the paragraph.\n\n"),
    ("link", '[fa]: https://records.example.org/finding-aid "Finding aid"\n'),
    (P, "\nThe footnote form is used as well."),
    ("citation", "[^1]"),
    (P, " A second author-date form carries two works "),
    ("citation", "(Rekkerd 2016, 52; Brandvold 2019, 27)"),
    (P, ".\n\n"),
    (
        "citation",
        "[^1]: Ilse Varnholt, *The Basement Screen* (Marlow Green: Fennimore Press, 2011), 12.\n",
    ),
    (
        P,
        "\nPrices were quoted in the minutes as $5 and $10 for the season, which is money and not "
        "mathematics. A range such as (2 of 3) or (1990s) is not a citation, and [sic] is not a link.\n\n",
    ),
    (P, "The relation is "),
    ("math", "$a^2 + b^2 = c^2$"),
    (P, " in the plane, and in general\n\n"),
    ("math", "$$\n\\sum_{i=1}^{n} i = \\frac{n(n+1)}{2}\n$$\n"),
    (P, "\nThe table below is reported, not rewritten.\n\n"),
    (
        "table",
        "| Society | Founded | Members |\n| :-- | --: | --: |\n| Marlow Green | 1934 | 200 |\n"
        "| Harlow-on-Sea | 1946 | 90 |\n",
    ),
    (
        P,
        "\nA last paragraph has accents (caf\u00e9, na\u00efve, \u00c5ngstr\u00f6m) and a long dash \u2014 "
        "so byte and character offsets differ. It ends with plain prose and nothing else.\n",
    ),
]

SRS_TYPE = {
    "front_matter": "front_matter",
    "code_block": "code",
    "code_inline": "code",
    "link": "link",
    "quotation": "quotation",
    "citation": "citation",
    "table": "table",
    "math": "maths",
}
TELLS = [
    "delve into",
    "rich tapestry",
    "It is important to note",
    "in conclusion",
    "testament to",
    "Navigating the complexities",
]


def main() -> None:
    doc = "".join(t for _, t in SEGMENTS)
    data = doc.encode("utf-8")
    spans = []
    pos_char = pos_byte = 0
    for kind, text in SEGMENTS:
        nchar, nbyte = len(text), len(text.encode("utf-8"))
        if kind:
            spans.append(
                {
                    "id": f"S{len(spans) + 1:02d}",
                    "kind": kind,
                    "srs_type": SRS_TYPE[kind],
                    "protected": SRS_TYPE[kind] not in {"table", "maths"},
                    "start_char": pos_char,
                    "end_char": pos_char + nchar,
                    "start_byte": pos_byte,
                    "end_byte": pos_byte + nbyte,
                    "line": doc.count("\n", 0, pos_char) + 1,
                    "text": text,
                }
            )
        pos_char += nchar
        pos_byte += nbyte
    assert data[spans[0]["start_byte"] : spans[0]["end_byte"]].decode() == spans[0]["text"]
    tells = []
    low = doc.lower()
    for phrase in TELLS:
        start = 0
        while (i := low.find(phrase.lower(), start)) != -1:
            inside = next((s["id"] for s in spans if s["start_char"] <= i < s["end_char"]), None)
            tells.append({"phrase": phrase, "start_char": i, "inside_span": inside})
            start = i + 1
    negatives = ["$5 and $10", "(2 of 3)", "(1990s)", "[sic]"]
    neg = []
    for text in negatives:
        i = doc.index(text)
        assert not any(s["start_char"] <= i < s["end_char"] for s in spans), text
        neg.append({"text": text, "start_char": i, "must_not_be_reported_as": "any span"})
    truth = {
        "fixture": "spans-01",
        "WARNING": "GROUND TRUTH. Never show this file, or any label taken from it, to the system under test.",
        "doc": "input/doc.md",
        "doc_sha256": __import__("hashlib").sha256(data).hexdigest(),
        "offsets": "UTF-8 bytes and Unicode characters, 0-based, end exclusive",
        "span_counts": {
            k: sum(1 for s in spans if s["srs_type"] == k) for k in sorted(set(SRS_TYPE.values()))
        },
        "spans": spans,
        "plain_prose_tells": [t for t in tells if t["inside_span"] is None],
        "tells_inside_protected_spans": [t for t in tells if t["inside_span"] is not None],
        "negatives": neg,
    }
    (ROOT / "input").mkdir(parents=True, exist_ok=True)
    (ROOT / "truth").mkdir(parents=True, exist_ok=True)
    (ROOT / "input" / "doc.md").write_bytes(data)
    (ROOT / "truth" / "TRUTH.json").write_text(
        json.dumps(truth, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
