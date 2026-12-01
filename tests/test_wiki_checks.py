"""KH-57: page format and the lint checks, each on a case it must catch and a case it must not."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date

from knowledgeharness.memory import checks
from knowledgeharness.memory.pagefmt import Anchor, ParsedPage, parse_page, render_page, slugify
from knowledgeharness.memory.rawsrc import RawSource
from knowledgeharness.memory.store import Link

SRC_TEXT = (
    "---\nauthor: Josiah Pell\n---\n\n===== PAGE 1 =====\n"
    "The drainage board may perhaps have delayed the sewer works through the summer, though the "
    "minutes do not say so. What is certain is that the works were not finished before the "
    "autumn rains.\n\n===== PAGE 2 =====\n"
    "The mill stood idle for the whole of the winter of 1847. Some tenants paid late. "
    "Ground rents rose by 12 per cent between 1841 and 1848 and the rise was heavy.\n"
)
SOURCES: Mapping[str, RawSource | None] = {
    "pell": RawSource.from_text("pell", SRC_TEXT),
    "gone": None,
}


def mk(*lines: str, title: str = "T", front: str = "") -> ParsedPage:
    text = f"---\ntitle: {title}\n{front}---\n# {title}\n\n" + "\n".join(lines) + "\n"
    return parse_page("wiki/t.md", text)


def codes(found: list[checks.Finding]) -> list[str]:
    return [f.code for f in found]


# -- page format -------------------------------------------------------------------------------


def test_a_page_round_trips_through_render_and_parse() -> None:
    text = render_page(
        title="Calder Mill",
        sources=[("pell", "e85a7f0e38ec")],
        updated="2026-11-10",
        statements=[("The mill closed in 1848.", Anchor("pell", 2, "paraphrase"))],
        embeds=["![[map.png]]"],
        see_also=["[[Sewer Works]]"],
    )
    page = parse_page("wiki/calder-mill.md", text)
    assert page.title == "Calder Mill"
    assert page.front["sources"] == ["pell@e85a7f0e38ec"]
    assert page.front["updated"] == "2026-11-10"
    assert [(s.text, s.anchor) for s in page.statements] == [
        ("The mill closed in 1848.", Anchor("pell", 2, "paraphrase"))
    ]
    assert page.unstructured == ()


def test_anchors_with_and_without_a_page_and_a_bare_statement() -> None:
    page = mk("- A. ^[s1 p.12 | quote]", "- B. ^[s2 | inferred]", "- C with no anchor.")
    assert [s.anchor for s in page.statements] == [
        Anchor("s1", 12, "quote"),
        Anchor("s2", None, "inferred"),
        None,
    ]
    assert page.statements[0].text == "A." and page.statements[2].text == "C with no anchor."


def test_lines_that_are_not_statements_headings_see_also_or_embeds_are_unstructured() -> None:
    page = mk(
        "- ok. ^[s1 p.1 | paraphrase]",
        "A loose sentence stating a fact.",
        "![[map.png]]",
        "See also: [[X]]",
    )
    assert [text for _n, text in page.unstructured] == ["A loose sentence stating a fact."]


def test_slugify_is_stable() -> None:
    assert slugify("Calder Mill") == "calder-mill"
    assert slugify("  The Lower  Ward's Rents! ") == "the-lower-ward-s-rents"


def test_a_raw_source_splits_into_pages_and_hashes_its_bytes() -> None:
    src = SOURCES["pell"]
    assert src is not None
    assert len(src.pages) == 2 and "sewer works" in src.pages[0]
    assert src.meta["author"] == "Josiah Pell"
    assert len(src.sha12) == 12 and src.sha256.startswith(src.sha12)
    one = RawSource.from_text("x", "just text, no marks")
    assert one.pages == ("just text, no marks",) and one.paged is False


# -- chain of checks on a statement ------------------------------------------------------------


def test_a_statement_with_no_anchor_is_reported() -> None:
    assert codes(checks.unanchored(mk("- Bare claim."))) == ["UNANCHORED STATEMENT"]
    assert checks.unanchored(mk("- Fine. ^[pell p.1 | paraphrase]")) == []


def test_unstructured_lines_are_reported() -> None:
    assert codes(checks.unstructured_lines(mk("Loose prose."))) == ["UNSTRUCTURED LINE"]
    assert checks.unstructured_lines(mk("- A. ^[pell p.1 | paraphrase]")) == []


def test_a_missing_source_and_a_page_out_of_range() -> None:
    page = mk(
        "- A. ^[gone p.1 | paraphrase]",
        "- B. ^[nowhere p.1 | paraphrase]",
        "- C. ^[pell p.9 | paraphrase]",
        "- D. ^[pell p.2 | paraphrase]",
    )
    assert codes(checks.missing_sources(page, SOURCES)) == ["SOURCE NOT FOUND"] * 2
    assert codes(checks.pages_out_of_range(page, SOURCES)) == ["PAGE OUT OF RANGE"]


def test_a_quotation_must_be_on_the_cited_page_word_for_word() -> None:
    ok = mk('- "stood idle for the whole of the winter" says it. ^[pell p.2 | quote]')
    assert checks.quote_findings(ok, SOURCES) == []
    curly = mk("- “Stood idle, for the whole of the winter” says it. ^[pell p.2 | quote]")
    assert checks.quote_findings(curly, SOURCES) == []
    elsewhere = mk('- "may perhaps have delayed the sewer works" ^[pell p.2 | quote]')
    assert codes(checks.quote_findings(elsewhere, SOURCES)) == ["QUOTE ELSEWHERE"]
    absent = mk('- "stood idle for most of the winter" ^[pell p.2 | quote]')
    assert codes(checks.quote_findings(absent, SOURCES)) == ["QUOTE NOT ON PAGE"]
    none = mk("- It has no quotation at all. ^[pell p.2 | quote]")
    assert codes(checks.quote_findings(none, SOURCES)) == ["NO QUOTATION IN QUOTE STATEMENT"]
    short = mk('- A "scare quote" here. ^[pell p.2 | paraphrase]')
    assert checks.quote_findings(short, SOURCES) == []


def test_the_claim_pre_checks_run_on_a_paraphrase_against_its_page() -> None:
    cases = {
        "Ground rents rose by 15 per cent between 1841 and 1848.": "NUMBER NOT IN PASSAGE",
        "The reeve Morrow noted that the mill stood idle in 1847.": "NAME NOT IN PASSAGE",
        "The rise proved the mill stood idle for the winter.": None,
    }
    for text, code in cases.items():
        found = checks.precheck_findings(mk(f"- {text} ^[pell p.2 | paraphrase]"), SOURCES)
        assert (code in codes(found)) if code else True, text
    strong = mk("- The board certainly proved it delayed the works. ^[pell p.1 | paraphrase]")
    assert "STRENGTH RAISED" in codes(checks.precheck_findings(strong, SOURCES))
    wide = mk("- All tenants paid late. ^[pell p.2 | paraphrase]")
    assert "SCOPE WIDENED" in codes(checks.precheck_findings(wide, SOURCES))
    clean = mk("- Ground rents rose by 12 per cent between 1841 and 1848. ^[pell p.2 | paraphrase]")
    assert checks.precheck_findings(clean, SOURCES) == []
    assert checks.precheck_findings(mk("- 15 per cent. ^[pell p.2 | inferred]"), SOURCES) == []


def test_a_statement_the_page_barely_touches_has_low_support() -> None:
    low = mk("- Forty families were evicted from the quay by the agent. ^[pell p.2 | paraphrase]")
    assert codes(checks.support_findings(low, SOURCES)) == ["LOW SUPPORT"]
    fine = mk("- The mill stood idle for the whole winter. ^[pell p.2 | paraphrase]")
    assert checks.support_findings(fine, SOURCES) == []


def test_a_dropped_hedge_is_reported_and_a_kept_one_is_not() -> None:
    dropped = mk("- The drainage board delayed the sewer works. ^[pell p.1 | paraphrase]")
    assert codes(checks.hedge_findings(dropped, SOURCES)) == ["HEDGE DROPPED"]
    kept = mk("- The drainage board may have delayed the sewer works. ^[pell p.1 | paraphrase]")
    assert checks.hedge_findings(kept, SOURCES) == []
    other_word = mk("- The board probably delayed the sewer works. ^[pell p.1 | paraphrase]")
    assert checks.hedge_findings(other_word, SOURCES) == []
    # the hedge is in another sentence than the one the statement restates
    elsewhere = mk(
        "- The works were not finished before the autumn rains. ^[pell p.1 | paraphrase]"
    )
    assert checks.hedge_findings(elsewhere, SOURCES) == []


def test_status_is_verified_only_for_a_quote_found_on_its_page() -> None:
    page = mk(
        '- "stood idle for the whole of the winter" ^[pell p.2 | quote]',
        '- "stood idle for most of the winter" ^[pell p.2 | quote]',
        "- The mill stood idle for the whole winter. ^[pell p.2 | paraphrase]",
        "- Something I infer. ^[pell | inferred]",
        "- Bare.",
    )
    got = [checks.statement_status(s, SOURCES) for s in page.statements]
    assert got == ["VERIFIED", "RELAYED", "RELAYED", "RELAYED", "RELAYED"]


# -- staleness ---------------------------------------------------------------------------------


def test_a_source_that_changed_since_the_page_was_written() -> None:
    src = SOURCES["pell"]
    assert src is not None
    good = mk("- A. ^[pell p.1 | paraphrase]", front=f"sources:\n  - pell@{src.sha12}\n")
    assert checks.changed_sources(good, SOURCES) == []
    stale = mk("- A. ^[pell p.1 | paraphrase]", front="sources:\n  - pell@000000000000\n")
    assert codes(checks.changed_sources(stale, SOURCES)) == ["SOURCE CHANGED"]


def test_a_superseded_source_makes_its_pages_stale() -> None:
    old = RawSource.from_text("old", "---\nsuperseded_by: new\n---\ntext")
    page = mk("- A. ^[old | paraphrase]", "- B. ^[pell p.1 | paraphrase]")
    found = checks.superseded_sources(page, {"old": old, "pell": SOURCES["pell"]})
    assert codes(found) == ["SOURCE SUPERSEDED"] and "new" in found[0].detail


def test_an_old_page_is_reported_by_the_run_date() -> None:
    old = mk("- A. ^[pell | paraphrase]", front="updated: 2025-11-01\n")
    new = mk("- A. ^[pell | paraphrase]", front="updated: 2026-01-01\n")
    odd = mk("- A. ^[pell | paraphrase]", front="updated: sometime\n")
    today = date(2026, 11, 20)
    assert codes(checks.old_page(old, today)) == ["PAGE OLD"]
    assert checks.old_page(new, today) == [] and checks.old_page(odd, today) == []


# -- between pages -----------------------------------------------------------------------------


def _pages(**texts: str) -> dict[str, ParsedPage]:
    return {f"wiki/{k}.md": parse_page(f"wiki/{k}.md", v) for k, v in texts.items()}


def _doc(*statements: str) -> str:
    return "---\ntitle: X\n---\n# X\n\n" + "\n".join(
        f"- {s} ^[pell p.1 | paraphrase]" for s in statements
    )


def test_orphans_ignore_self_links_and_count_only_other_pages() -> None:
    pages = _pages(a=_doc("A."), b=_doc("B."), c=_doc("C."))
    links = {
        "wiki/a.md": [Link("b", "wiki/b.md", False), Link("a", "wiki/a.md", False)],
        "wiki/b.md": [Link("a", "wiki/a.md", False)],
        "wiki/c.md": [Link("a", "wiki/a.md", False)],
    }
    found = checks.orphan_pages(pages, links)
    assert [(f.code, f.page) for f in found] == [("ORPHAN PAGE", "wiki/c.md")]


def test_dead_links_and_dead_embeds_are_reported() -> None:
    links = {
        "wiki/a.md": [
            Link("Ghost", None, False),
            Link("ok", "wiki/b.md", False),
            Link("m.png", None, True),
        ]
    }
    found = checks.dead_links(links)
    assert [(f.code, f.target) for f in found] == [
        ("DEAD LINK", "Ghost"),
        ("DEAD LINK", "m.png"),
    ]


def test_near_duplicate_pages_are_reported_once_per_pair() -> None:
    one = _doc(
        "Ground rents in the Lower Ward rose by 12 per cent.", "The rise fell on small holdings."
    )
    two = _doc(
        "Ground rents in the Lower Ward rose by 12 per cent.", "The rise fell upon small holdings."
    )
    other = _doc("The vestry voted to lay a second pump at the quay.", "It cost sixty pounds.")
    found = checks.near_duplicates(_pages(a=one, b=two, c=other))
    assert [(f.code, f.page, f.other) for f in found] == [
        ("NEAR-DUPLICATE PAGE", "wiki/a.md", "wiki/b.md")
    ]


def test_contradictions_by_number_and_by_negation_and_not_otherwise() -> None:
    a = _doc("The Calder Mill closed its doors in 1848.")
    b = _doc("The Calder Mill closed for good in 1851.")
    found = checks.contradictions(_pages(a=a, b=b))
    assert [(f.code, f.page, f.other) for f in found] == [
        ("CONTRADICTION", "wiki/a.md", "wiki/b.md")
    ]
    neg_a = _doc("The vestry paid for the second pump from the rate.")
    neg_b = _doc("The vestry did not pay for the second pump from the rate.")
    assert codes(checks.contradictions(_pages(a=neg_a, b=neg_b))) == ["CONTRADICTION"]
    same = _doc("The Calder Mill closed its doors in 1848.")
    assert checks.contradictions(_pages(a=a, b=same)) == []
    unrelated = _doc("The vestry voted in 1850 to lay a second pump at the quay.")
    assert checks.contradictions(_pages(a=a, b=unrelated)) == []
    both = _doc(
        "The Calder Mill closed its doors in 1848.", "The Calder Mill closed for good in 1851."
    )
    assert codes(checks.contradictions(_pages(a=both))) == ["CONTRADICTION"]  # within one page


# -- index and log -----------------------------------------------------------------------------


def test_index_entries_and_pages_must_agree() -> None:
    pages = _pages(a=_doc("A."), b=_doc("B."))
    index = "# Index\n\n- [[X]] (`wiki/a.md`): A.\n- [[Y]] (`wiki/gone.md`): Z.\n"
    found = checks.index_findings(index, pages)
    assert sorted((f.code, f.page) for f in found) == [
        ("INDEX ENTRY WITHOUT PAGE", "wiki/gone.md"),
        ("NOT IN INDEX", "wiki/b.md"),
    ]
    full = "# Index\n\n- [[X]] (`wiki/a.md`): A.\n- [[X]] (`wiki/b.md`): B.\n"
    assert checks.index_findings(full, pages) == []


def test_log_headings_and_dates_are_checked() -> None:
    good = "# Log\n\n## [2026-11-09] ingest | a\n- x\n\n## [2026-11-09] lint | b\n"
    assert checks.log_findings(good) == []
    bad = "# Log\n\n## 2026-11-09 ingest a\n"
    assert codes(checks.log_findings(bad)) == ["LOG MALFORMED"]
    back = "# Log\n\n## [2026-11-10] ingest | a\n\n## [2026-11-09] ingest | b\n"
    assert codes(checks.log_findings(back)) == ["LOG MALFORMED"]
