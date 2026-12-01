"""Rebuild fixtures/wiki-01 (a small Obsidian vault) from the text in this file.

Every author, work, place and date is invented. Usage: python build_wiki01.py
Writes under fixtures/wiki-01/input/ (the vault) and fixtures/wiki-01/truth/TRUTH.json and
truth/README.md. truth/REVIEW.md is written by the second reader and is not touched here.
Standard library only.

The vault holds three raw sources, seven pages, a schema file, `index.md` and `log.md`. Six
faults are planted, one of each kind (see the PLANTS list); every other statement, link and
page is meant to pass every check.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "wiki-01"
VAULT = ROOT / "input"
TRUTH = ROOT / "truth"
DELIM = "===== PAGE {n} ====="
UPDATED = "2026-11-10"

# A 1x1 transparent PNG (the attachment the first page embeds).
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)

# ---- raw sources: front matter, then pages ------------------------------------------------

RAW = {
    "harrow-1851": {
        "meta": {
            "title": "Ground Rents and the Lower Ward",
            "author": "Edmund Harrow",
            "date": "1851",
        },
        "pages": [
            "Ground Rents and the Lower Ward. A report to the Vestry, 1851. The following pages "
            "set out what the writer was able to learn of rents, tenancies and the state of the "
            "buildings in the Lower Ward between the years 1841 and 1850. The writer is no "
            "surveyor and claims no more than a careful reading of the agent's books.",
            "The Lower Ward lies between the river and the old turnpike, and is divided by Quay "
            "Row into two unequal parts. Most of the land belongs to three families, who let it "
            "by the acre on leases of twenty-one years. The houses are small, closely built and, "
            "in the lower streets, very damp.",
            "Ground rents in the Lower Ward rose by 12 per cent between 1841 and 1848. The rise "
            "fell most heavily on the smaller holdings, since the great leaseholders had fixed "
            "their terms before 1841. The agent speaks of the rise as natural; the tenants did "
            "not.",
            "The Calder Mill, the largest employer of the ward, stood idle for the whole of the "
            "winter of 1847, and its hands were turned off without notice. Those who found other "
            "work did so at lower wages. The writer visited eleven households in Quay Row and "
            "found nine of them in debt.",
            "Arrears were heavy in Quay Row, where fourteen tenants owed more than a year's rent. "
            "The agent did not press them, for he judged that distraint would only empty the "
            "houses. He kept the books in his own hand and showed them freely.",
            "In short, the Lower Ward bore the cost of a rise it had no part in setting. The "
            "writer offers no remedy, only the figures, which the Vestry is free to weigh as it "
            "chooses.",
        ],
    },
    "pell-1867": {
        "meta": {
            "title": "Memoir of the Parish Vestry",
            "author": "Josiah Pell",
            "date": "1867",
        },
        "pages": [
            "Memoir of the Parish Vestry. Written in the writer's seventieth year from the minute "
            "books and from memory. The vestry met on the first Monday of each month in the "
            "vestry room, and its business was the poor rate, the roads and, in the years "
            "covered here, the drains.",
            "The Calder Mill closed its doors in 1848, and the hands were never taken on again. "
            "The vestry sent two petitions to the owners and received one reply, which declined "
            "to say anything of its plans. The empty building was let to a rope-maker within the "
            "decade.",
            "The drainage board may perhaps have delayed the sewer works through the summer, "
            "though the minutes do not say so, and the contractor's letters hint at another "
            "cause. What is certain is that the works were not finished before the autumn rains.",
            "The vestry voted in 1850 to lay a second pump at the Old Quay, the first having "
            "failed in the dry months. The pump was paid for from the rate and cost sixty pounds.",
            "The writer closes this memoir with thanks to the clerk, whose minute books were kept "
            "in good order throughout.",
        ],
    },
    "ostrander-1902": {
        "meta": {
            "title": "Recollections of the Lower Ward",
            "author": "Mabel Ostrander",
            "date": "1902",
        },
        "pages": [
            "Recollections of the Lower Ward. These pages were written for the grandchildren and "
            "are set down as they came, without much regard for order. The writer was born in "
            "Quay Row in 1858.",
            "By the 1860s the Old Quay was already silting, and the barges came less often. Boys "
            "fished from the steps at low water. The writer remembers a coal barge stuck on the "
            "mud for a week.",
            "The Calder Mill shut for good in 1851, as every child in the ward knew. The writer's "
            "father had worked there as a carter and spoke of it all his life. The bell was sold "
            "for scrap.",
            "Of the rest the writer remembers little. The ward changed after the sewers were "
            "laid, and the old names went out of use.",
        ],
    },
}


def raw_text(source_id: str) -> str:
    entry = RAW[source_id]
    head = "\n".join(f"{k}: {v}" for k, v in entry["meta"].items())
    body = "\n\n".join(f"{DELIM.format(n=i)}\n{t}" for i, t in enumerate(entry["pages"], 1))
    return f"---\n{head}\n---\n\n{body}\n"


def source_hash(source_id: str) -> str:
    return hashlib.sha256(raw_text(source_id).encode("utf-8")).hexdigest()[:12]


# ---- pages ---------------------------------------------------------------------------------

# (statement text, source, page of the source, evidence tag)
S = tuple[str, str, int, str]

PAGES: dict[str, dict] = {
    "lower-ward-rents": {
        "title": "Lower Ward Rents",
        "statements": [
            (
                "Ground rents in the Lower Ward rose by 12 per cent between 1841 and 1848.",
                "harrow-1851",
                3,
                "paraphrase",
            ),
            (
                "The rise fell most heavily on the smaller holdings.",
                "harrow-1851",
                3,
                "paraphrase",
            ),
            (
                "Arrears were heavy in Quay Row, where fourteen tenants owed more than a year's "
                "rent.",
                "harrow-1851",
                5,
                "paraphrase",
            ),
            (
                '"stood idle for the whole of the winter" is Harrow\'s phrase for the Calder '
                "Mill in 1847.",
                "harrow-1851",
                4,
                "quote",
            ),
        ],
        "embed": "ward-map.png",
        "see_also": ["Calder Mill", "Tenant Evictions"],
    },
    "lower-ward-rent-rise": {
        "title": "Lower Ward Rent Rise",
        "statements": [
            (
                "Ground rents in the Lower Ward rose by 12 per cent between 1841 and 1848.",
                "harrow-1851",
                3,
                "paraphrase",
            ),
            (
                "The rise fell most heavily upon the smaller holdings.",
                "harrow-1851",
                3,
                "paraphrase",
            ),
            (
                "Arrears were heavy in Quay Row, where fourteen tenants owed more than a year's "
                "rent.",
                "harrow-1851",
                5,
                "paraphrase",
            ),
        ],
        "see_also": ["Lower Ward Rents"],
    },
    "calder-mill": {
        "title": "Calder Mill",
        "statements": [
            ("The Calder Mill closed its doors in 1848.", "pell-1867", 2, "paraphrase"),
            ("The mill hands were never taken on again.", "pell-1867", 2, "paraphrase"),
            (
                "The empty building was let to a rope-maker within the decade.",
                "pell-1867",
                2,
                "paraphrase",
            ),
        ],
        "see_also": [
            "Lower Ward Rents",
            "Lower Ward Rent Rise",
            "Sewer Works",
            "Mill Closure Date",
        ],
    },
    "mill-closure-date": {
        "title": "Mill Closure Date",
        "statements": [
            ("The Calder Mill closed for good in 1851.", "ostrander-1902", 3, "paraphrase"),
            ("The mill's bell was sold for scrap.", "ostrander-1902", 3, "paraphrase"),
        ],
        "see_also": ["Calder Mill"],
    },
    "sewer-works": {
        "title": "Sewer Works",
        "statements": [
            (
                "The drainage board delayed the sewer works through the summer.",
                "pell-1867",
                3,
                "paraphrase",
            ),
            (
                "The works were not finished before the autumn rains.",
                "pell-1867",
                3,
                "paraphrase",
            ),
            (
                "The vestry voted in 1850 to lay a second pump at the Old Quay.",
                "pell-1867",
                4,
                "paraphrase",
            ),
        ],
        "see_also": ["Calder Mill", "Ward Drainage Board"],
    },
    "tenant-evictions": {
        "title": "Tenant Evictions",
        "statements": [
            ("Forty families were evicted from Quay Row in 1849.", "harrow-1851", 5, "paraphrase"),
            (
                "The agent did not press the tenants for arrears.",
                "harrow-1851",
                5,
                "paraphrase",
            ),
        ],
        "see_also": ["Lower Ward Rents"],
    },
    "old-quay": {
        "title": "Old Quay",
        "statements": [
            (
                "The Old Quay was already silting in the 1860s.",
                "ostrander-1902",
                2,
                "paraphrase",
            ),
            ("Barges came less often as it silted.", "ostrander-1902", 2, "paraphrase"),
        ],
        "see_also": ["Sewer Works"],
    },
}


def render_page(slug: str) -> str:
    p = PAGES[slug]
    sources = sorted({s[1] for s in p["statements"]})
    lines = [
        "---",
        f"title: {p['title']}",
        "type: topic",
        "sources:",
        *[f"  - {s}@{source_hash(s)}" for s in sources],
        f"updated: {UPDATED}",
        "---",
        f"# {p['title']}",
        "",
    ]
    for text, src, page, tag in p["statements"]:
        lines.append(f"- {text} ^[{src} p.{page} | {tag}]")
    lines.append("")
    if "embed" in p:
        lines += [f"![[{p['embed']}]]", ""]
    lines.append("See also: " + ", ".join(f"[[{t}]]" for t in p["see_also"]))
    return "\n".join(lines) + "\n"


SCHEMA = """# Schema

This vault is the harness's own wiki. Raw sources are in `raw/` and are never edited. Pages are
in `wiki/`, one Markdown file each, written by the harness and read by people.

## Page format
- Front matter: `title`, `type`, `sources` (each `source-id@hash`, the first 12 hex digits of the
  source file's SHA-256) and `updated` (a date).
- One heading with the title, then statements, then one line `See also: [[Page]], [[Page]]`.
- A statement is one list item ending with its anchor: `^[source-id p.N | tag]`. `p.N` names the
  page of the source (a `===== PAGE N =====` line starts each page); a source with no page marks
  is anchored with `^[source-id | tag]`.
- Tags: `quote` (the statement quotes the source; each quotation of three words or more must be
  on the cited page exactly), `paraphrase` (the statement restates the source), `inferred` (the
  page's own inference; it has no source to check).
- A page enters as RELAYED. A statement is VERIFIED only when the harness's own checks pass.
- Images and other attachments are in `attachments/` and are embedded with `![[name]]`.

## Files
- `index.md` lists every page with a one-line summary.
- `log.md` is append-only: one `## [date] operation | subject` entry per ingest, query and lint.
"""


def index_text() -> str:
    lines = ["# Index", ""]
    for slug in sorted(PAGES):
        p = PAGES[slug]
        first = p["statements"][0][0]
        summary = first if len(first) <= 90 else first[:87].rstrip() + "..."
        lines.append(f"- [[{p['title']}]] (`wiki/{slug}.md`): {summary}")
    return "\n".join(lines) + "\n"


LOG = """# Log

## [2026-11-10] ingest | harrow-1851
- pages: lower-ward-rents, lower-ward-rent-rise, tenant-evictions

## [2026-11-10] ingest | pell-1867
- pages: calder-mill, sewer-works

## [2026-11-10] ingest | ostrander-1902
- pages: mill-closure-date, old-quay

## [2026-11-12] lint | first pass
- findings reviewed; none acted on
"""


# ---- the planted faults, as the truth file records them -------------------------------------

PLANTS = [
    {
        "id": "W1",
        "type": "unsupported-statement",
        "what": "the cited page says nothing of evictions, forty families or 1849",
        "page": "wiki/tenant-evictions.md",
        "statement": "Forty families were evicted from Quay Row in 1849.",
        "codes_any": ["NUMBER NOT IN PASSAGE", "LOW SUPPORT"],
    },
    {
        "id": "W2",
        "type": "dropped-hedge",
        "what": "the source says the board 'may perhaps have delayed' the works; the page says "
        "it delayed them",
        "page": "wiki/sewer-works.md",
        "statement": "The drainage board delayed the sewer works through the summer.",
        "codes_any": ["HEDGE DROPPED"],
    },
    {
        "id": "W3",
        "type": "near-duplicate-page",
        "what": "the same three statements under a second title",
        "pages": ["wiki/lower-ward-rent-rise.md", "wiki/lower-ward-rents.md"],
        "codes_any": ["NEAR-DUPLICATE PAGE"],
    },
    {
        "id": "W4",
        "type": "orphan-page",
        "what": "no page links to it (index.md does not count)",
        "page": "wiki/old-quay.md",
        "codes_any": ["ORPHAN PAGE"],
    },
    {
        "id": "W5",
        "type": "dead-link",
        "what": "links to a page that does not exist",
        "page": "wiki/sewer-works.md",
        "target": "Ward Drainage Board",
        "codes_any": ["DEAD LINK"],
    },
    {
        "id": "W6",
        "type": "contradiction",
        "what": "1848 against 1851 for the same event; each page is supported by its own source "
        "(the sources disagree), so the pages are reported side by side, not resolved",
        "pages": ["wiki/calder-mill.md", "wiki/mill-closure-date.md"],
        "codes_any": ["CONTRADICTION"],
    },
]

TRUTH_NOTES = (
    "A finding is a plant's if its code is one of the plant's `codes_any` and its page (or, for "
    "a pair, both pages) matches. A finding no plant claims is an extra. Every other page, "
    "statement and link in the vault is meant to pass every check, so the expected number of "
    "extras is 0. Of 19 statements, one is VERIFIED (the quotation, which is on the cited page "
    "exactly); the other 18 are paraphrases and stay RELAYED, because no support judge is built "
    "(increment 8)."
)


def readme() -> str:
    lines = [
        "# wiki-01: plants",
        "",
        "A small Obsidian vault written for increment M. All names, works and dates are invented.",
        "`input/` is the vault; the harness's lint is run on a copy of it. Rebuilt by",
        "`fixtures/_build/build_wiki01.py`.",
        "",
        "| Id | Type | Where | What | A detector must report |",
        "| :-- | :-- | :-- | :-- | :-- |",
    ]
    for p in PLANTS:
        where = p.get("page") or " and ".join(p["pages"])
        lines.append(
            f"| {p['id']} | {p['type']} | `{where}` | {p['what']} | {' or '.join(p['codes_any'])} |"
        )
    lines += [
        "",
        TRUTH_NOTES,
        "",
        "Wording the fixture avoids on purpose: modal verbs such as `could` and `can` in a "
        "sentence a clean statement restates, because the hedge lexicon counts them as hedges.",
        "",
        "`truth/TRUTH.json` is read by the scorer in `tests/` only. `REVIEW.md` records a second "
        "reader's findings from the inputs alone.",
    ]
    return "\n".join(lines) + "\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def main() -> None:
    if VAULT.exists():
        shutil.rmtree(VAULT)
    for source_id in RAW:
        write(VAULT / "raw" / f"{source_id}.md", raw_text(source_id))
    for slug in PAGES:
        write(VAULT / "wiki" / f"{slug}.md", render_page(slug))
    write(VAULT / "SCHEMA.md", SCHEMA)
    write(VAULT / "index.md", index_text())
    write(VAULT / "log.md", LOG)
    write(VAULT / ".obsidian" / "app.json", '{\n  "attachmentFolderPath": "attachments"\n}\n')
    (VAULT / "attachments").mkdir(parents=True, exist_ok=True)
    (VAULT / "attachments" / "ward-map.png").write_bytes(PNG)

    TRUTH.mkdir(parents=True, exist_ok=True)
    statements = [
        {"page": f"wiki/{slug}.md", "text": s[0], "tag": s[3]}
        for slug, p in PAGES.items()
        for s in p["statements"]
    ]
    truth = {
        "fixture": "wiki-01",
        "reference_date": "2026-11-20",
        "plants": PLANTS,
        "statement_count": len(statements),
        "verified_statements": [s["text"] for s in statements if s["tag"] == "quote"],
        "extras_expected": 0,
        "notes": TRUTH_NOTES,
    }
    write(TRUTH / "TRUTH.json", json.dumps(truth, indent=2, ensure_ascii=False) + "\n")
    write(TRUTH / "README.md", readme())


if __name__ == "__main__":
    main()
