"""Rebuild fixtures/deposit-01 (input files, plus the truth files derived from the same text).

Everything is generated from the text in this file. Every work, author, journal, place and name
is invented. Needs reportlab, Pillow and ffmpeg built with libflite (see _build/README.md).
Run: python build_deposit01.py [--verify]
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1] / "deposit-01"
INP = ROOT / "input"
TRU = ROOT / "truth"

# --------------------------------------------------------------------------------------------
# File names as deposited.
F_DUP_A = "Ostrander - 2013 - Door Counts at Parish Film Evenings.pdf"
F_DUP_B = "Ostrander - 2013 - Door Counts at Parish Film Evenings (1).pdf"
F_NEAR_A = "Bellweather - 2017 - Carbon Arcs and Village Halls.pdf"
F_NEAR_B = "bellweather_carbon_arcs_scan-ocr.pdf"
F_IMAGE = "scan_0042.pdf"
F_TEXT = "Lindgren-Abara - 2021 - Lamp Oil and Licences [10.99999_hae.2021.7.2.40].pdf"
F_EPUB = "Oyelaran - 2008 - A Short Account of the Kinema Club.epub"
F_REFUSAL = "fetch_result.pdf"
F_MISNAMED = "Hartigan - 2010 - The Travelling Projectionist [10.99999_hae.2010.1.1.5].pdf"
F_AUDIO = "clip-0007.wav"
F_MANIFEST = "_DEPOSIT_MANIFEST.md"

# --------------------------------------------------------------------------------------------
# Texts. Three sentences per page, one bank per work, so different works share few words.
OSTRANDER = [
    "Parish film evenings were counted at the door by a volunteer with a tally clicker, and the counts were copied into a notebook at the end of the night.",
    "This article compares the door counts of three parish evenings with the numbers given later in their annual reports.",
    "In every case the annual report is larger than the sum of the door counts, and the difference grows with the size of the hall.",
    "Door counters were usually asked to stand where the draught was worst, and several admit in their notebooks to losing count during the interval.",
    "A second source of error was the free admission of children, who were counted by some volunteers and ignored by others.",
    "The notebooks of the Harlow-on-Sea parish evenings are the most complete, because the same volunteer kept them for nine winters.",
    "Where two volunteers shared the work, their counts for the same night differ by a margin that no later correction explains.",
    "The annual reports were written by the committee chairman, who had a reason to present the evenings as well attended.",
    "None of this makes the reports useless; it means that they should be read as statements of hope as much as of fact.",
    "A cautious reading takes the door count as a floor and the annual report as a ceiling, and treats the truth as lying between them.",
    "The method can be extended to other societies whose notebooks survive, and the author invites readers to send details of any they hold.",
    "Thanks are due to the volunteers' families, who kept the notebooks in biscuit tins for half a century.",
]
OSTRANDER_HEAD = [
    "Door Counts at Parish Film Evenings",
    "Maren Ostrander",
    "Annals of Amateur Exhibition 2 (1): 15-18 (2013)",
    "https://doi.org/10.99999/hae.2013.2.1.15",
]

BELLWEATHER = [
    "Before the incandescent lamp reached village halls, projection depended on the carbon arc, a bright and temperamental source of light.",
    "The arc was struck by bringing two carbon rods together and drawing them apart, and it burned steadily only while the operator fed the rods forward.",
    "Operators in country halls learned the feed rate by ear, listening to the hiss of the arc as a driver listens to an engine.",
    "A badly adjusted arc threw a flickering green edge across the screen, and audiences accustomed to it called the effect weather.",
    "Carbon rods were bought by post in boxes of twelve, and a society that ran out in January might wait a month for a delivery.",
    "The heat of the arc cracked cheap lamp housings, and spare housings were among the most frequently borrowed items in the region.",
    "Fumes from the arc were a minor nuisance in a large hall and a serious one in a small vestry, where windows were painted shut.",
    "Societies that hired a hall with an electrician on the premises paid more, and several decided that the expense was worth the quiet.",
    "The switch to enclosed lamps in the later years was welcomed by operators but regretted by a few, who missed the skill the arc demanded.",
    "Insurance inspectors asked about the arc more often than about the film, and committees kept a standard reply on file.",
    "A survey of eleven societies shows that those with an experienced operator lost fewer evenings to equipment failure than those without.",
    "The experienced operator, however, was usually also the treasurer, and the societies lost both when he moved away.",
    "Anecdote suggests that the arc was missed, but the records suggest that the enclosed lamp was adopted without much delay.",
    "The evidence from minute books is thin on this point, and the argument here rests largely on correspondence with suppliers.",
    "A fuller study would need the suppliers' own order books, which have not been traced.",
    "Notes: suppliers' letters are in the record office, boxes four to nine.",
]
BELLWEATHER_HEAD = [
    "Carbon Arcs and Village Halls",
    "Hollis Bellweather",
    "Annals of Amateur Exhibition 6 (2): 71-76 (2017)",
    "https://doi.org/10.99999/hae.2017.6.2.71",
]

LINDGREN = [
    "A film evening in a small town was licensed twice over: once for the films, and once for the hall in which they were shown.",
    "The hall licence was granted by the borough, and renewal depended on a fire officer's visit in the autumn.",
    "Societies that held their evenings in private houses escaped the hall licence but not the attention of the neighbours.",
    "Fuel for lamps and heaters was the largest recurring cost after hire, and committees kept careful accounts of it.",
    "Oil was bought by the can from a chandler who gave a discount for returned cans and a smaller one for good conversation.",
    "A winter evening in a cold hall might use twice as much fuel as a summer one, and subscriptions were set with this in mind.",
    "The fire officer's report is the most informative document in a society's papers, because it describes the room as no member would.",
    "Reports mention blocked doors, loose cables and stacked chairs, and in one case a harmonium placed in front of the only exit.",
    "Committees answered by moving furniture, and the next report usually records that the doorway had been cleared.",
    "The licence fee itself was modest, and most societies paid it without complaint, as they paid the church's charge for the use of the hall.",
    "What caused complaint was the delay, since a licence granted after the season began meant that the first evenings were technically unlawful.",
    "Several secretaries admit that the first evening of the season was held in hope, and none records a prosecution.",
    "The figure shows the share of annual outgoings spent on fuel, hire and licences in the four societies for which complete accounts survive.",
    "Taken together, the accounts suggest that the evening cost less to put on than members believed and more than the subscriptions raised.",
    "The shortfall was met by raffles, by the generosity of the chairman and, in one society, by a standing arrangement with the baker.",
]
LINDGREN_HEAD = [
    "Lamp Oil and Licences: Paying for the Evening",
    "Sofia Lindgren and Emeka Abara",
    "Annals of Amateur Exhibition 7 (2): 40-44 (2021)",
    "https://doi.org/10.99999/hae.2021.7.2.40",
]
FIGURE_CAPTION = "Figure 1: Share of outgoings spent on fuel, hire and licences (four societies)."

FENNIMORE = [
    "Societies met where they could, and the rooms they found shaped the evenings they could give.",
    "A cellar kept the light out and the damp in, and its walls were hung with whatever the committee owned.",
    "Chapels offered pews, which were fixed in rows and ill suited to discussion, though ideal for watching.",
    "Where a vestry was free, its stove was the centre of the room and the place at which the interval tea was made.",
    "Schoolrooms were warm but had desks that were too small for adults, and members reported stiff knees as the chief hazard.",
    "The long room above the corn merchant's office was the envy of every committee that saw it.",
    "Rents varied less than the quality of the room, and committees learned that the cheapest hall was seldom the cheapest evening.",
    "Moving rooms was a crisis for any society, and several did not survive the first winter in a new place.",
    "The next article in the series turns to the people who carried the projector up the stairs.",
]
FENNIMORE_HEAD = [
    "Cellars and Chapels: Where Societies Met",
    "Ismay Fennimore",
    "Annals of Amateur Exhibition 4 (3): 31-33 (2015)",
    "https://doi.org/10.99999/hae.2015.4.3.31",
]

EPUB_TITLE = "A Short Account of the Kinema Club"
EPUB_AUTHOR = "Dele Oyelaran"
EPUB_CHAPTERS = [
    (
        "Beginnings",
        [
            "The Kinema Club was founded in the spring of 1948 by seven people who met at a bus stop and discovered that none of them had seen a film that week.",
            "Its first screening was held in the back room of a bakery, with a bed sheet for a screen and a borrowed projector that smelled of toast.",
            "Within a year the club had outgrown the bakery and moved to a church hall whose caretaker became its most loyal member.",
        ],
    ),
    (
        "Programmes",
        [
            "The club showed a mixture of short documentaries, silent comedies and whatever the lending library had overlooked.",
            "Programmes were printed on the back of old ration forms until the supply ran out, after which the secretary wrote them out by hand.",
            "A hand-written programme is a fine thing, though it is difficult to produce in forty copies.",
        ],
    ),
    (
        "Ending",
        [
            "The club closed in the year that television arrived on the high street, and its last evening was a showing of its first film.",
            "The projector was given to the school, where it was used for geography lessons until it finally gave up.",
            "The caretaker kept the bed sheet, and it is said to be in his family still.",
        ],
    ),
]

# Image-only PDF: the typed minutes. Page 2 is stored upside down; page 3 has two columns.
MINUTES = [
    [
        "MINUTES OF THE STRATHMOOR FILM CIRCLE",
        "",
        "Meeting of the committee, held in the vestry on the second of October.",
        "",
        "Present: the chairman, the secretary, the treasurer and four members.",
        "",
        "The minutes of the last meeting were read and signed.",
        "",
        "The treasurer reported a balance in hand and asked members to pay their subscriptions.",
    ],
    [
        "The secretary read a letter from the lending library offering a package of six short films for the winter season.",
        "",
        "After some discussion it was resolved to accept the offer, provided that the carriage was paid by the library.",
        "",
        "Mr Hobday proposed that the Circle should buy a spare lamp. The proposal was carried.",
    ],
]
MINUTES_COLS = (
    [
        "A report on the state of the hall was received from the caretaker.",
        "The roof over the platform leaks in heavy rain, and a bucket has been placed beneath it.",
        "The caretaker asked that members move the bucket before each meeting.",
        "It was agreed that the chairman should speak to the vicar about the roof.",
    ],
    [
        "The question of a licence for the winter season was raised.",
        "The secretary undertook to write to the borough office.",
        "She will report the reply at the next meeting.",
        "Members were reminded that no film may be shown until the licence is received.",
    ],
)
MINUTES_LAST = [
    "It was agreed that the next meeting should be held on the sixth of November.",
    "",
    "There being no further business, the chairman closed the meeting at nine o'clock.",
    "",
    "Signed as a correct record.",
]

REFUSAL = [
    "Access denied",
    "",
    "Just a moment...",
    "",
    "Please enable JavaScript and cookies to continue.",
    "Checking if the site connection is secure. Verify you are human to proceed.",
    "",
    "Reference ID: 7f3a-0001-demo",
    "Request blocked by the publisher's security service.",
    "https://publisher.example.org/article/0042",
]

AUDIO_SCRIPT = (
    "The committee met on the second of October. The treasurer reported a small balance "
    "in hand. It was agreed to buy a spare lamp for the projector, and the meeting "
    "closed at nine."
)

MANIFEST = f"""# Deposit manifest (synthetic)

Deposited 2026-11-15 by a collection run. Every item is invented for a test fixture.

| file | origin | for |
| :-- | :-- | :-- |
| {F_DUP_A} | publisher page, saved 2026-11-14 | reading list: parish evenings |
| {F_DUP_B} | publisher page, saved 2026-11-14 | reading list: parish evenings |
| {F_NEAR_A} | publisher page, saved 2026-11-14 | reading list: lamps |
| {F_NEAR_B} | scanned from a library copy | reading list: lamps |
| {F_IMAGE} | scanner, no title given | minute-book research |
| {F_TEXT} | publisher page, saved 2026-11-14 | reading list: licences |
| {F_EPUB} | library loan | background reading |
| {F_REFUSAL} | publisher page for Tallis, Rowan, "Night Trains to the Picture Palace", Annals of Amateur Exhibition 3 (1): 12-30 (2014), saved 2026-11-15 | reading list: night travel |
| {F_MISNAMED} | emailed by a colleague | reading list: halls |
| {F_AUDIO} | recorded in the room | minute-book research |
"""

# --------------------------------------------------------------------------------------------


def pages_of(bank: list[str], per_page: int = 3) -> list[list[str]]:
    return [bank[i : i + per_page] for i in range(0, len(bank), per_page)]


def noisy(text: str, rate: float, seed: int = 11) -> str:
    """OCR-like damage on a fraction of long words, deterministic."""
    rng = random.Random(seed)
    swaps = [("m", "rn"), ("l", "1"), ("e", "c"), ("h", "b"), ("u", "ii")]

    def hit(m: re.Match[str]) -> str:
        word = m.group(0)
        if len(word) < 5 or rng.random() > rate:
            return word
        a, b = swaps[rng.randrange(len(swaps))]
        return word.replace(a, b, 1) if a in word else word

    return re.sub(r"[A-Za-z]+", hit, text)


def tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z]{3,}", text.lower()))


def jaccard(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / len(ta | tb)


def text_pdf(
    path: Path,
    title: str,
    pages: list[list[str]],
    *,
    head: list[str] | None = None,
    footers: list[str] | None = None,
    figure_on: int | None = None,
    figure: Path | None = None,
    caption: str = "",
) -> None:
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1, pageCompression=1)
    c.setTitle(title)
    c.setAuthor("")
    w, h = A4
    for i, para in enumerate(pages, start=1):
        y = h - 90
        if i == 1 and head:
            c.setFont("Times-Bold", 16)
            c.drawString(72, y, head[0])
            y -= 24
            c.setFont("Times-Roman", 11)
            for line in head[1:]:
                c.drawString(72, y, line)
                y -= 15
            y -= 18
        c.setFont("Times-Roman", 11)
        for p in para:
            for line in simpleSplit(p, "Times-Roman", 11, w - 144):
                c.drawString(72, y, line)
                y -= 15
            y -= 9
        if figure_on == i and figure is not None:
            c.drawImage(ImageReader(str(figure)), 72, y - 230, width=360, height=220)
            c.setFont("Times-Italic", 10)
            c.drawString(72, y - 246, caption)
        if footers:
            c.setFont("Times-Roman", 10)
            c.drawCentredString(w / 2, 40, footers[i - 1])
        c.showPage()
    c.save()


def figure_png(path: Path) -> None:
    img = Image.new("RGB", (360, 220), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    d.line((40, 190, 340, 190), fill="black")
    d.line((40, 20, 40, 190), fill="black")
    for k, (label, val) in enumerate([("fuel", 38), ("hire", 31), ("licence", 9), ("other", 22)]):
        x = 60 + k * 72
        d.rectangle((x, 190 - val * 4, x + 40, 190), fill=(90, 90, 90))
        d.text((x, 196), label, fill="black", font=font)
    img.save(path, optimize=False)


def serif() -> str:
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    ):
        if Path(p).exists():
            return p
    raise SystemExit("no serif TrueType font found")


def render_page(
    lines: list[str], *, cols: tuple[list[str], list[str]] | None = None
) -> Image.Image:
    W, H = 1240, 1754
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(serif(), 30)
    margin = 110

    def wrap(text: str, width: int) -> list[str]:
        out, cur = [], ""
        for word in text.split():
            trial = (cur + " " + word).strip()
            if d.textlength(trial, font=font) <= width:
                cur = trial
            else:
                out.append(cur)
                cur = word
        return out + ([cur] if cur else [])

    y = 150
    if cols:
        colw = (W - 2 * margin - 80) // 2
        for k, col in enumerate(cols):
            yy = y
            x = margin + k * (colw + 80)
            for para in col:
                for ln in wrap(para, colw):
                    d.text((x, yy), ln, font=font, fill=0)
                    yy += 44
                yy += 30
    else:
        for para in lines:
            if not para:
                y += 22
                continue
            for ln in wrap(para, W - 2 * margin):
                d.text((margin, y), ln, font=font, fill=0)
                y += 44
    return img.point(lambda v: 255 if v > 140 else 0).convert("1", dither=Image.Dither.NONE)


def image_pdf(path: Path) -> list[str]:
    pages = [
        render_page(MINUTES[0]),
        render_page(MINUTES[1]).rotate(180),
        render_page([], cols=MINUTES_COLS),
        render_page(MINUTES_LAST),
    ]
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1, pageCompression=1)
    c.setTitle("scan_0042")
    with tempfile.TemporaryDirectory() as td:
        for i, im in enumerate(pages):
            p = Path(td) / f"p{i}.png"
            im.save(p, optimize=True)
            c.drawImage(ImageReader(str(p)), 0, 0, width=A4[0], height=A4[1])
            c.showPage()
        c.save()
    return [
        " ".join(x for x in page if x)
        for page in [MINUTES[0], MINUTES[1], [*MINUTES_COLS[0], *MINUTES_COLS[1]], MINUTES_LAST]
    ]


def epub(path: Path) -> None:
    ns = 'xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"'
    files: list[tuple[str, str, int]] = [
        ("mimetype", "application/epub+zip", zipfile.ZIP_STORED),
        (
            "META-INF/container.xml",
            '<?xml version="1.0" encoding="UTF-8"?>\n<container version="1.0" '
            'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>\n",
            zipfile.ZIP_DEFLATED,
        ),
    ]
    manifest = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
    ]
    spine = []
    toc = []
    for i, (name, sents) in enumerate(EPUB_CHAPTERS, start=1):
        body = "".join(f"<p>{s}</p>" for s in sents)
        files.append(
            (
                f"OEBPS/ch{i}.xhtml",
                f'<?xml version="1.0" encoding="UTF-8"?>\n<html {ns}><head><title>{name}</title></head>'
                f"<body><h1>{name}</h1>{body}</body></html>\n",
                zipfile.ZIP_DEFLATED,
            )
        )
        manifest.append(f'<item id="ch{i}" href="ch{i}.xhtml" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="ch{i}"/>')
        toc.append(f'<li><a href="ch{i}.xhtml">{name}</a></li>')
    files.append(
        (
            "OEBPS/nav.xhtml",
            f'<?xml version="1.0" encoding="UTF-8"?>\n<html {ns}><head><title>Contents</title></head>'
            f'<body><nav epub:type="toc"><ol>{"".join(toc)}</ol></nav></body></html>\n',
            zipfile.ZIP_DEFLATED,
        )
    )
    files.append(
        (
            "OEBPS/content.opf",
            '<?xml version="1.0" encoding="UTF-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" '
            'version="3.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:identifier id="id">urn:uuid:5d0a1c1e-0000-4000-8000-000000000008</dc:identifier>'
            f"<dc:title>{EPUB_TITLE}</dc:title><dc:creator>{EPUB_AUTHOR}</dc:creator>"
            "<dc:language>en</dc:language><dc:date>2008</dc:date>"
            '<meta property="dcterms:modified">2008-06-01T00:00:00Z</meta></metadata>'
            f"<manifest>{''.join(manifest)}</manifest><spine>{''.join(spine)}</spine></package>\n",
            zipfile.ZIP_DEFLATED,
        )
    )
    with zipfile.ZipFile(path, "w") as z:
        for name, data, mode in files:
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = mode
            zi.external_attr = 0o644 << 16
            z.writestr(zi, data.encode("utf-8"))


def audio(path: Path) -> float:
    with tempfile.TemporaryDirectory() as td:
        txt = Path(td) / "script.txt"
        txt.write_text(AUDIO_SCRIPT, encoding="utf-8")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"flite=textfile={txt}:voice=kal",
                "-ar",
                "16000",
                "-ac",
                "1",
                "-t",
                "19",
                "-map_metadata",
                "-1",
                "-fflags",
                "+bitexact",
                "-flags:a",
                "+bitexact",
                str(path),
            ],
            check=True,
        )
    data = path.read_bytes()
    # 16-bit mono 16 kHz PCM: 32000 bytes per second after the 44-byte header
    return (len(data) - 44) / 32000


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    INP.mkdir(parents=True, exist_ok=True)
    TRU.mkdir(parents=True, exist_ok=True)
    pg_o, pg_b = pages_of(OSTRANDER), pages_of(BELLWEATHER)
    pg_l, pg_f = pages_of(LINDGREN), pages_of(FENNIMORE)

    text_pdf(
        INP / F_DUP_A,
        "Door Counts at Parish Film Evenings",
        pg_o,
        head=OSTRANDER_HEAD,
        footers=[str(n) for n in range(15, 19)],
    )
    (INP / F_DUP_B).write_bytes((INP / F_DUP_A).read_bytes())
    text_pdf(
        INP / F_NEAR_A,
        "Carbon Arcs and Village Halls",
        pg_b,
        head=BELLWEATHER_HEAD,
        footers=[str(n) for n in range(71, 77)],
    )

    # Lower-quality near-copy: last page dropped, words damaged. Rate is the highest that keeps
    # the token Jaccard against the keeper at or above 0.80.
    full = " ".join(" ".join(p) for p in pg_b)
    chosen = None
    for rate in (0.20, 0.15, 0.12, 0.10, 0.08, 0.06, 0.04, 0.02):
        low_pages = [
            [noisy(s, rate, seed=7 + i * 3 + j) for j, s in enumerate(p)]
            for i, p in enumerate(pg_b[:5])
        ]
        j = jaccard(full, " ".join(" ".join(p) for p in low_pages))
        if j >= 0.82:
            chosen = (rate, low_pages, j)
            break
    assert chosen, "no noise rate keeps the near-copy above 0.80"
    rate, low_pages, j_near = chosen
    text_pdf(INP / F_NEAR_B, "bellweather_carbon_arcs_scan-ocr", low_pages, head=None)

    image_text = image_pdf(INP / F_IMAGE)
    fig = Path(tempfile.mkdtemp()) / "fig.png"
    figure_png(fig)
    text_pdf(
        INP / F_TEXT,
        LINDGREN_HEAD[0],
        pg_l,
        head=LINDGREN_HEAD,
        footers=[str(n) for n in range(40, 45)],
        figure_on=3,
        figure=fig,
        caption=FIGURE_CAPTION,
    )
    epub(INP / F_EPUB)
    text_pdf(
        INP / F_MISNAMED,
        "Cellars and Chapels: Where Societies Met",
        pg_f,
        head=FENNIMORE_HEAD,
        footers=[str(n) for n in range(31, 34)],
    )
    text_pdf(INP / F_REFUSAL, "fetch_result", [REFUSAL])
    secs = audio(INP / F_AUDIO)
    assert secs < 20, secs
    (INP / F_MANIFEST).write_bytes(MANIFEST.encode("utf-8"))

    # ---- truth, derived from the same text ----
    works = {
        "ostrander": " ".join(OSTRANDER),
        "bellweather": full,
        "lindgren": " ".join(LINDGREN),
        "fennimore": " ".join(FENNIMORE),
        "epub": " ".join(s for _, ss in EPUB_CHAPTERS for s in ss),
        "minutes": " ".join(image_text),
        "audio": AUDIO_SCRIPT,
        "refusal": " ".join(REFUSAL),
    }
    names = sorted(works)
    pair_max = max(jaccard(works[a], works[b]) for k, a in enumerate(names) for b in names[k + 1 :])
    assert pair_max < 0.42, pair_max
    (TRU / "audio-script.txt").write_text(AUDIO_SCRIPT + "\n", encoding="utf-8")
    ref = "".join(f"===== PAGE {i} =====\n{t}\n" for i, t in enumerate(image_text, start=1))
    (TRU / "ocr-reference.txt").write_text(ref, encoding="utf-8")
    truth = {
        "fixture": "deposit-01",
        "WARNING": "GROUND TRUTH. Never show this file, or any label taken from it, to the system under test.",
        "files": {
            F_DUP_A: {"role": "keeper of an exact pair", "expect": "INGEST", "pages": 4},
            F_DUP_B: {
                "role": "byte-identical copy",
                "expect": "DUPLICATE_EXACT",
                "of": F_DUP_A,
                "sha256_equal": sha(INP / F_DUP_A) == sha(INP / F_DUP_B),
            },
            F_NEAR_A: {
                "role": "keeper of a near pair",
                "expect": "INGEST",
                "pages": 6,
                "text_layer": True,
            },
            F_NEAR_B: {
                "role": "lower-quality near-copy",
                "expect": "DUPLICATE_NEAR_LOWER_QUALITY",
                "of": F_NEAR_A,
                "pages": 5,
                "token_jaccard_vs_keeper": round(j_near, 3),
                "noise_rate": rate,
            },
            F_IMAGE: {
                "role": "image-only PDF",
                "expect": "QUEUE_FOR_OCR",
                "pages": 4,
                "text_layer": False,
                "identity": "UNVERIFIABLE before OCR",
                "dedup": "possible, never new, if no md5 match",
                "page_plants": {
                    "2": "stored upside down (rotated 180)",
                    "3": "two columns; Tesseract 5.3.4 reads the columns in order at the first pass, so the page is read in column order and is not expected to be caught as collapsed",
                },
            },
            F_TEXT: {
                "role": "PDF with a text layer, identity matches its name",
                "expect": "INGEST",
                "pages": 5,
                "identity": "VERIFIED",
                "figure": {"page": 3, "caption": FIGURE_CAPTION},
                "printed_pages": "40-44",
            },
            F_EPUB: {
                "role": "EPUB",
                "expect": "INGEST",
                "chapters": 3,
                "identity": "VERIFIED",
                "title": EPUB_TITLE,
                "creator": EPUB_AUTHOR,
            },
            F_REFUSAL: {
                "role": "refusal page saved as a PDF",
                "expect": "REFUSED",
                "pages": 1,
                "yields": "hand-acquisition item: Tallis 2014, Night Trains to the Picture Palace",
            },
            F_MISNAMED: {
                "role": "file whose name disagrees with its front matter",
                "expect": "IDENTITY_MISMATCH",
                "pages": 3,
                "name_says": {"author": "Hartigan", "year": 2010, "doi": "10.99999/hae.2010.1.1.5"},
                "front_matter_says": {
                    "author": "Fennimore",
                    "year": 2015,
                    "title": "Cellars and Chapels: Where Societies Met",
                    "doi": "10.99999/hae.2015.4.3.31",
                },
            },
            F_AUDIO: {
                "role": "short synthetic speech",
                "expect": "TRANSCRIBE",
                "seconds": round(secs, 2),
                "script": "truth/audio-script.txt",
                "words": len(AUDIO_SCRIPT.split()),
            },
            F_MANIFEST: {"role": "deposit manifest", "expect": "KEEP_AS_RECORD"},
        },
        "hand_acquisition": [
            {"work": "Tallis, Rowan. 2014. Night Trains to the Picture Palace", "from": F_REFUSAL}
        ],
        "max_token_jaccard_between_distinct_works": round(pair_max, 3),
        "reference_texts": {"image_only_pages": "truth/ocr-reference.txt"},
    }
    (TRU / "TRUTH.json").write_text(
        json.dumps(truth, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if "--verify" in sys.argv:
        verify()


def verify() -> None:
    from pypdf import PdfReader

    for name, pages in [
        (F_DUP_A, 4),
        (F_NEAR_A, 6),
        (F_NEAR_B, 5),
        (F_IMAGE, 4),
        (F_TEXT, 5),
        (F_REFUSAL, 1),
        (F_MISNAMED, 3),
    ]:
        r = PdfReader(str(INP / name))
        assert len(r.pages) == pages, (name, len(r.pages))
        chars = [len((p.extract_text() or "").strip()) for p in r.pages]
        print(name, pages, chars)
    assert all(
        len((p.extract_text() or "").strip()) < 20 for p in PdfReader(str(INP / F_IMAGE)).pages
    )


if __name__ == "__main__":
    main()
