"""Rebuild fixtures/holdings-01/input from the text in this file.

Every work, name and identifier is invented. Usage: python build_holdings01.py
Writes only under fixtures/holdings-01/input/. Standard library only.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "holdings-01" / "input"
DELIM = "===== PAGE {n} ====="

ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii"]

# ---- W1: book, "extracts" layout, 6 front-matter pages then printed pages 1-40 -------------
W1_POOL = [
    "Most societies of this kind began as a handful of friends who wanted to see films the local cinema would not book. They borrowed a hall, a screen and a machine, and they learned the trade of exhibition by doing it badly for a season or two.",
    "The committee minutes are uneven. Some secretaries wrote a page after every meeting; others recorded only the date and the word carried. Where the minutes are thin, the account here leans on newspaper notices and on the recollections of surviving members.",
    "A society needed three things before it could show anything: a room that would take a projector, someone who could thread it, and a supply of prints. The third was usually the hardest, since prints came from a few lending libraries and arrived when they arrived.",
    "Programme notes were written by volunteers, and the better ones are small essays. They explain the director's reputation, the film's place in a national tradition, and, with some anxiety, why the audience should stay to the end.",
    "Local newspapers treated the societies kindly but vaguely. A notice would announce a screening, praise the committee's enterprise, and leave out the title. Readers who wanted to know what had been shown were expected to ask someone who went.",
    "The relationship with the commercial cinema was never simple. Managers lent a hand when it cost them nothing, and complained when a society's evening fell on the night they most needed a full house.",
    "Rooms mattered more than films to the daily life of a society. A damp cellar, a cold chapel or a warm schoolroom shaped who came, how long they stayed and whether they came back the following month.",
    "Members tended to remember the discussions rather than the screenings. After the film the chairs were turned, someone put the kettle on, and the evening's argument began, often about something the film had barely touched.",
    "The secretaries of these societies were, in the main, careful people, and their ledgers repay attention. They show which months were thin, which weeks the rent was late, and how often a visiting speaker was paid in tea.",
    "Distance shaped the repertoire. A society a long way from a railway depot booked fewer titles, kept each one longer, and showed the same short subject so often that members could recite its commentary.",
    "It would be wrong to describe these evenings as solemn. Accounts of audiences laughing, heckling and falling asleep are as common as accounts of rapt attention, and the committees seem to have preferred it that way.",
    "The next chapter turns from the rooms to the people who ran them, and asks how a small group of volunteers kept an unpaid enterprise going for the better part of two decades.",
]
W1_KEY = {
    12: "The Marlow Green Film Society was formed in 1934. For its first season it met in a room above Dunmore's grocery, where subscribers paid two shillings a year and brought their own chairs when the supply ran short.",
    14: "The first programme was chosen from the catalogue of a lending library of sixteen-millimetre prints. The committee settled the order of films by a show of hands, and the secretary, who disliked the result, recorded it without comment.",
    18: "The move to the Corn Exchange room in the autumn raised the annual rent considerably, and the committee debated for three meetings whether a better room was worth fewer evenings.",
    29: "Membership figures survive only in the treasurer's annual returns. They show about two hundred subscribers in the middle of the 1950s, with a slow decline in the years that followed. The returns do not say who left, and the minutes give no reasons.",
    34: "The society's projector was bought second-hand from a cinema that had closed its doors. It cost eleven pounds, which the committee raised by a raffle of donated books and a collection at the door.",
}
W1_FRONT = [
    "THE BASEMENT SCREEN\nFilm Societies in Provincial Towns\n\nIlse Varnholt\n\nFennimore Press\nMarlow Green",
    "First published 2011 by Fennimore Press, Marlow Green.\nAll rights reserved.\nThis is a synthetic text written for a test fixture; no real work is meant.",
    "Contents\n\nPreface .......... v\n1 The Rooms .......... 1\n2 The People .......... 21\nNotes .......... 38",
    "",
    "Preface\n\nThis book began with a box of minute books found in a church hall. It asks what a film society was for, and how much of that can be recovered from the paper it left behind.",
    "I owe a debt to the secretaries, living and dead, whose handwriting I have learned to read. Errors that remain are my own.",
]

# ---- W2: chapter, "flat" layout, printed 45-68, folio printed at foot, none on opener -------
W2_POOL = [
    "The parish hall was the most common venue for amateur exhibition in small towns, and the least suited to it. Built for tea, dances and meetings, it offered a platform, a piano and a floor that creaked under a projector's stand.",
    "Projector lamps were the chief expense of the evening after the hire of the film. They burned hot, failed without warning, and had to be ordered from a supplier who might take a fortnight to reply.",
    "The operator, usually a volunteer with a technical hobby, carried a spare lamp in his coat and a roll of tape for the film. Societies prized such a person and worried constantly about what would happen if he moved away.",
    "Power supplies in outlying halls were uncertain. A fall in voltage dimmed the picture and slowed the sound, and an audience that had put up with the first would tolerate the second only for a reel.",
    "Seating was whatever the hall owned. Stackable chairs were a luxury; benches from the Sunday school were common, and a long programme was judged by how long the benches could be borne.",
    "Church authorities were more tolerant than might be expected. Where objections arose, they concerned the use of the hall on a feast day rather than the films, which the clergy seldom troubled to watch.",
    "A society's equipment lived in a cupboard, a trunk or the operator's spare room. Moving it to the hall and back on screening day was a chore that consumed the better part of an afternoon.",
    "Fire regulations were a recurring worry. Nitrate stock had been replaced by safety film in most small-gauge prints, but inspectors did not always know this, and committees learned to carry a letter explaining it.",
    "Cost sharing between neighbouring societies reduced the burden. A lamp bought for two societies served both, and the habit of lending equipment created a loose network that outlasted several of the societies themselves.",
    "Few of these arrangements were written down. What survives is mostly correspondence, and its tone is that of people who expected to meet again next week.",
]
W2_KEY = {
    52: "Few parish halls had any means of darkening their windows. Winter screenings could begin at dusk, but summer ones had to wait for the light to fail, and an evening society sometimes began its programme after the audience's usual bedtime.",
    56: "Operators learned to think of the lamp as the clock of the evening. As one organiser put it, the lamp, not the film, set the length of the evening, and a programme was cut or extended according to how much life the lamp had left.",
}

# ---- W3: article, "extracts" layout, OCR text, printed 22-41 ------------------------------
W3_POOL = [
    "The four societies examined here kept their financial records in different ways, but all of them kept subscription books, and these books are the most continuous evidence that survives.",
    "A subscription book records who paid, when and how much. It says nothing about who attended, and it is a mistake to treat payment as presence, though the temptation to do so is strong.",
    "Transcribing the books took the better part of a year. Hands varied, abbreviations changed with each treasurer, and in one society a flood had left several pages legible only under raking light.",
    "Where two books overlap in date, they sometimes disagree. The discrepancies are small, a missing name or a transposed sum, but they warn against reading any single book as a complete register.",
    "Members are identified by surname and initial, which makes families hard to separate. Brothers and cousins appear under the same name, and the same member may be listed twice if he moved house.",
    "The books suggest that joining was seasonal. Most new names appear in the autumn, at the start of a programme, and renewals cluster in the weeks after Christmas, when subscriptions fell due.",
    "Lapsed members are rarely marked as such. A name simply stops recurring, and the historian must decide how many seasons of silence amount to departure.",
    "Comparison across the four societies is possible only for the later years, when all of them adopted a common printed form supplied by the regional federation.",
    "Treasurers' remarks in the margins are the most revealing material. A note that a member had paid in kind, or that a subscription was waived for a widow, tells more about the society than its totals.",
    "The argument of this article is modest: that subscription books can bear some weight, if they are read as records of money and not of people.",
]
W3_KEY = {
    27: "All four societies recorded their subscriptions in ruled ledgers bought from the same stationer in the regional town, and the uniform layout makes comparison across societies easier than their different treasurers might suggest.",
    33: "The ledger records attendance only when someone remembered to write it down, and for most seasons nobody did.",
}
# OCR noise is applied to these printed pages only (page 27 stays clean on purpose).
W3_NOISE_PAGES = {33, 35, 39}
NOISE = [
    ("attendance", "attendence"),
    ("remembered", "rernembered"),
    ("most", "rnost"),
    ("the", "tlie"),
    ("members", "rnembers"),
    ("and", "aud"),
]


def _noisy(text: str, printed: int) -> str:
    """Deterministic OCR-like damage. Page 33 always loses two words of the quotation."""
    if printed == 33:
        return (
            text.replace("attendance", "attendence")
            .replace("remembered", "rernembered")
            .replace("most seasons", "rnost seasons")
        )
    out = text
    for i, (a, b) in enumerate(NOISE[3:]):
        if (printed + i) % 2 == 0:
            out = re.sub(rf"\b{a}\b", b, out, count=2)
    return out


def _filler(pool: list[str], seed: int) -> str:
    n = len(pool)
    return "\n\n".join(pool[(seed * 3 + k * 5) % n] for k in range(2))


def pages_w1() -> list[str]:
    pages = list(W1_FRONT)
    for printed in range(1, 41):
        body = W1_KEY.get(printed)
        text = (body + "\n\n" + pool_pick(W1_POOL, printed)) if body else _filler(W1_POOL, printed)
        pages.append(text)
    return pages


def pool_pick(pool: list[str], seed: int) -> str:
    return pool[(seed * 7) % len(pool)]


def pages_w2() -> list[str]:
    pages = []
    for printed in range(45, 69):
        body = W2_KEY.get(printed)
        text = (body + "\n\n" + pool_pick(W2_POOL, printed)) if body else _filler(W2_POOL, printed)
        if printed == 45:
            text = "PROJECTOR LAMPS AND PARISH HALLS\nTomasz Rekkerd\n\n" + text
        else:
            text += f"\n\n{printed}"
        pages.append(text)
    return pages


def pages_w3() -> list[str]:
    pages = []
    for printed in range(22, 42):
        body = W3_KEY.get(printed)
        text = (body + "\n\n" + pool_pick(W3_POOL, printed)) if body else _filler(W3_POOL, printed)
        if printed in W3_NOISE_PAGES:
            text = _noisy(text, printed)
        pages.append(text)
    return pages


def render(pages: list[str]) -> str:
    return "".join(f"{DELIM.format(n=i)}\n{t}\n" for i, t in enumerate(pages, start=1))


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def meta(source: str, pages: int, printed: list[str], *, ocr: bool) -> str:
    doc = {
        "source_file": source,
        "page_count": pages,
        "ocr": ocr,
        "printed_page_map": {str(i): p for i, p in enumerate(printed, start=1)},
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


TABLE_HEAD = [
    "# HOLDINGS_IDENTIFIERS (synthetic snapshot for fixtures/holdings-01; every row is invented)",
    "# built: 2026-11-15T09:00:00-05:00",
    "# last-modified-version: 4821",
]
COLS = [
    "key",
    "itemType",
    "title",
    "creators",
    "date",
    "DOI",
    "ISBN",
    "arXiv",
    "url",
    "title_normalised",
    "collections",
    "attachments",
    "extra",
]
SH = "Sources/indexed/Provincial film societies/"
ROWS = [
    [
        "K3WQ7R2T",
        "book",
        "The Basement Screen: Film Societies in Provincial Towns",
        "Varnholt, Ilse",
        "2011",
        "",
        "",
        "",
        "",
        "",
        "Provincial film societies",
        SH + "Varnholt - 2011 - The Basement Screen.pdf",
        "",
    ],
    [
        "M8DF4N6B",
        "bookSection",
        "Projector Lamps and Parish Halls",
        "Rekkerd, Tomasz; Brandvold, Odile (editor)",
        "2016",
        "",
        "",
        "",
        "",
        "",
        "Provincial film societies",
        SH + "Rekkerd - 2016 - Projector Lamps and Parish Halls.pdf",
        "",
    ],
    [
        "P2HX9C5V",
        "journalArticle",
        "Counting Members: Subscription Books of Four Film Societies",
        "Brandvold, Odile",
        "2019",
        "10.99999/jpss.2019.8.1.22",
        "",
        "",
        "",
        "",
        "Provincial film societies",
        SH + "Brandvold - 2019 - Counting Members [10.99999_jpss.2019.8.1.22].pdf",
        "",
    ],
    [
        "R5TJ3W8E",
        "journalArticle",
        "Reels in the Post: Circulation of Society Prints by Rail",
        "Haldane-Okoro, Priya",
        "2014",
        "10.99999/jpss.2014.3.2.101",
        "",
        "",
        "",
        "",
        "Provincial film societies",
        "",
        "No file by design: BORROWED",
    ],
    # Decoys: share an author or title words with a cited work, and are not that work.
    [
        "T6LB2K9A",
        "journalArticle",
        "Silent Screens in Provincial Weeklies",
        "Castellane, Dov",
        "2004",
        "10.99999/lpr.2004.12.3.30",
        "",
        "",
        "",
        "",
        "Provincial film societies",
        SH + "Castellane - 2004 - Silent Screens in Provincial Weeklies.pdf",
        "",
    ],
    [
        "V4NC8Q3F",
        "journalArticle",
        "Basement Screens in Memory",
        "Varnholt, Ilse",
        "2008",
        "10.99999/lpr.2008.16.1.7",
        "",
        "",
        "",
        "",
        "Provincial film societies",
        SH + "Varnholt - 2008 - Basement Screens in Memory.pdf",
        "",
    ],
    [
        "W9ZD5H4G",
        "book",
        "Small Gauge, Large Claims: Essays on Amateur Exhibition",
        "Brandvold, Odile (editor)",
        "2016",
        "",
        "",
        "",
        "",
        "",
        "Provincial film societies",
        "",
        "",
    ],
    [
        "X2MR7J6S",
        "journalArticle",
        "Counting Members: A Note on Parish Rolls",
        "Pelham, Joss",
        "2021",
        "10.99999/pr.2021.4.2.88",
        "",
        "",
        "",
        "",
        "Parish records",
        SH + "Pelham - 2021 - Counting Members.pdf",
        "",
    ],
    [
        "Y7KP3D2N",
        "journalArticle",
        "Lamp Life: Carbon Arcs in Village Halls",
        "Okoro, Chidi",
        "2012",
        "10.99999/hte.2012.5.1.14",
        "",
        "",
        "",
        "",
        "Exhibition technology",
        "",
        "",
    ],
    [
        "Z3FH6B8T",
        "book",
        "Ferry Timetables of the Eastern Estuary",
        "Quillfeather, Anselm",
        "1998",
        "",
        "",
        "",
        "",
        "",
        "Transport",
        "",
        "",
    ],
    [
        "B5CN9L4W",
        "journalArticle",
        "The Weather in Provincial Diaries",
        "Sundqvist, Marta",
        "2015",
        "10.99999/ml.2015.2.1.3",
        "",
        "",
        "",
        "",
        "Climate history",
        "",
        "",
    ],
    [
        "D8GT2P7Y",
        "webpage",
        "Society minute books: a finding aid",
        "Marlow Green Record Office",
        "2017",
        "",
        "",
        "",
        "https://records.example.org/marlow-green/finding-aid",
        "",
        "Provincial film societies",
        "",
        "",
    ],
]


def table() -> str:
    lines = list(TABLE_HEAD)
    lines.append("\t".join(COLS))
    for row in ROWS:
        row = list(row)
        row[9] = re.sub(r"[^a-z0-9 ]", "", row[2].lower())
        lines.append("\t".join(row))
    return "\n".join(lines) + "\n"


def main() -> None:
    w1, w2, w3 = pages_w1(), pages_w2(), pages_w3()
    stem1 = "Varnholt - 2011 - The Basement Screen"
    stem3 = "Brandvold - 2019 - Counting Members [10.99999_jpss.2019.8.1.22]"
    stem2 = "Rekkerd - 2016 - Projector Lamps and Parish Halls"
    printed1 = ROMAN[:6] + [str(i) for i in range(1, 41)]
    printed3 = [str(i) for i in range(22, 42)]
    base = OUT / "sidecars"
    write(base / "_extracts" / stem1 / "text.txt", render(w1))
    write(
        base / "_extracts" / stem1 / "text.meta.json",
        meta(stem1 + ".pdf", len(w1), printed1, ocr=False),
    )
    write(base / "_extracts" / stem3 / "text.txt", render(w3))
    write(
        base / "_extracts" / stem3 / "text.meta.json",
        meta(stem3 + ".pdf", len(w3), printed3, ocr=True),
    )
    write(base / "_text" / (stem2 + ".txt"), render(w2))
    write(OUT / "HOLDINGS_IDENTIFIERS.tsv", table())


if __name__ == "__main__":
    main()
