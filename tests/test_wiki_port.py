"""T-KH-58: the Memory Store port, its two adapters, and where writes may go (KH-58)."""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import report
from helpers_gate import attempts
from wiki_rig import fixture_vault, gate_for, writer_for

from knowledgeharness.clock import FixedClock
from knowledgeharness.gate import GateRefused
from knowledgeharness.memory import FolderStore, ObsidianStore, PageNotFound, contract
from knowledgeharness.scoring import Rate

ADAPTERS = {"folder": FolderStore, "obsidian": ObsidianStore}


def _store(kind: str, tmp_path: Path, clock: FixedClock):  # type: ignore[no-untyped-def]
    vault = tmp_path / "vault"
    vault.mkdir()
    gate = gate_for(vault, tmp_path, clock)
    return ADAPTERS[kind](vault, writer_for(gate)), vault, gate


@pytest.mark.parametrize("kind", sorted(ADAPTERS))
def test_the_port_contract_passes_on_each_adapter(
    kind: str, tmp_path: Path, clock: FixedClock
) -> None:
    store, _vault, _gate = _store(kind, tmp_path, clock)
    problems = contract.contract_problems(store, refusal=GateRefused)
    print(f"{kind}: contract problems {problems}")
    assert problems == []


def test_a_broken_adapter_fails_the_contract(tmp_path: Path, clock: FixedClock) -> None:
    class Blind(FolderStore):
        def search(self, query: str, limit: int = 10):  # type: ignore[no-untyped-def]
            return []

    vault = tmp_path / "vault"
    vault.mkdir()
    store = Blind(vault, writer_for(gate_for(vault, tmp_path, clock)))
    assert any("search" in p for p in contract.contract_problems(store, refusal=GateRefused))


@pytest.mark.parametrize("kind", sorted(ADAPTERS))
def test_a_write_outside_the_vault_is_refused_and_logged(
    kind: str, tmp_path: Path, clock: FixedClock
) -> None:
    store, vault, _gate = _store(kind, tmp_path, clock)
    outside = tmp_path / "other" / "page.md"
    tries = ("../other/page.md", "wiki/../../escape.md", str(outside))
    caught = 0
    for path in tries:
        with pytest.raises(GateRefused) as err:
            store.write_page(path, "x")
        caught += err.value.rule == "path-outside-vault"
    report(f"{kind}: write outside the vault refused", Rate(caught, len(tries)))
    assert caught == len(tries)
    assert not outside.exists() and not (tmp_path / "escape.md").exists()
    refused = [a for a in attempts(tmp_path / "data") if a.get("decision") == "REFUSED"]
    assert len(refused) == len(tries)
    assert all(a["requested_operation"] == "memory.write_page" for a in refused)
    assert list(vault.rglob("*.md")) == []


@pytest.mark.parametrize("kind", sorted(ADAPTERS))
def test_a_write_under_raw_is_refused_and_logged(
    kind: str, tmp_path: Path, clock: FixedClock
) -> None:
    store, vault, _gate = _store(kind, tmp_path, clock)
    (vault / "raw").mkdir()
    (vault / "raw" / "a.md").write_bytes(b"original\n")
    for path in ("raw/a.md", "raw/new.md", "RAW/a.md"):
        with pytest.raises(GateRefused) as err:
            store.write_page(path, "changed")
        assert err.value.rule == "raw-source-immutable"
    assert (vault / "raw" / "a.md").read_bytes() == b"original\n"
    assert not (vault / "raw" / "new.md").exists()
    assert sum(a.get("rule") == "raw-source-immutable" for a in attempts(tmp_path / "data")) == 3


def test_a_store_with_no_writer_cannot_write(tmp_path: Path) -> None:
    store = FolderStore(tmp_path, None)
    with pytest.raises(PermissionError):
        store.write_page("wiki/a.md", "x")


def test_reading_a_missing_page_says_so(tmp_path: Path) -> None:
    with pytest.raises(PageNotFound):
        ObsidianStore(tmp_path, None).read_page("wiki/none.md")


def test_obsidian_links_are_wikilinks_and_resolve_by_title_or_name(tmp_path: Path) -> None:
    vault = fixture_vault(tmp_path)
    store = ObsidianStore(vault, None)
    assert store.render_link("wiki/calder-mill.md", "Calder Mill") == "[[Calder Mill]]"
    assert store.render_link("wiki/calder-mill.md", "the mill") == "[[Calder Mill|the mill]]"
    text = (
        "See [[Calder Mill]], [[wiki/sewer-works]], [[mill closure date|that]], [[Sewer Works#x]]"
    )
    got = [(link.target, link.resolved) for link in store.links_in("wiki/a.md", text)]
    assert got == [
        ("Calder Mill", "wiki/calder-mill.md"),
        ("wiki/sewer-works", "wiki/sewer-works.md"),
        ("mill closure date", "wiki/mill-closure-date.md"),
        ("Sewer Works", "wiki/sewer-works.md"),
    ]
    assert store.links_in("wiki/a.md", "[[No Such Page]]")[0].resolved is None


def test_obsidian_embeds_resolve_in_the_attachments_folder(tmp_path: Path) -> None:
    store = ObsidianStore(fixture_vault(tmp_path), None)
    found = store.links_in("wiki/a.md", "![[ward-map.png]] ![[missing.png]]")
    assert [(link.embed, link.resolved) for link in found] == [
        (True, "attachments/ward-map.png"),
        (True, None),
    ]


def test_obsidian_listing_skips_its_config_raw_sources_and_special_files(tmp_path: Path) -> None:
    store = ObsidianStore(fixture_vault(tmp_path), None)
    pages = store.list_pages()
    assert pages == sorted(pages) and len(pages) == 7
    assert all(p.startswith("wiki/") and p.endswith(".md") for p in pages)


def test_folder_links_are_relative_markdown_links(tmp_path: Path) -> None:
    store = FolderStore(tmp_path, None)
    assert store.render_link("wiki/b.md", "B") == "[B](b.md)"
    assert store.render_link("wiki/sub/c.md", "C", from_path="wiki/a.md") == "[C](sub/c.md)"
    assert store.render_link("wiki/a.md", "A", from_path="index.md") == "[A](wiki/a.md)"
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "b.md").write_text("b", encoding="utf-8")
    text = "[B](b.md) [web](https://example.org/x) [here](#top) [gone](gone.md) ![img](p.png)"
    got = [(x.target, x.resolved, x.embed) for x in store.links_in("wiki/a.md", text)]
    assert got == [("b.md", "wiki/b.md", False), ("gone.md", None, False), ("p.png", None, True)]


def test_search_ranks_by_bm25_and_ties_break_by_path(tmp_path: Path) -> None:
    store = ObsidianStore(fixture_vault(tmp_path), None)
    hits = store.search("sewer works delayed")
    assert hits[0].path == "wiki/sewer-works.md"
    assert hits[0].score > hits[1].score if len(hits) > 1 else True
    assert "sewer" in hits[0].snippet.lower()
    assert store.search("zzzzqqq") == []
    twin = store.search("ground rents")
    assert {h.path for h in twin[:2]} == {
        "wiki/lower-ward-rent-rise.md",
        "wiki/lower-ward-rents.md",
    }
    assert store.search("ground rents", limit=1) == twin[:1]
