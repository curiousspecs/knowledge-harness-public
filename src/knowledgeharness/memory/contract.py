"""The contract every Memory Store adapter passes (KH-58, KH-59).

`contract_problems` writes two probe pages into the store, reads them back, lists, searches,
renders and reads a link, and tries a write outside the vault. It returns what failed.
"""

from __future__ import annotations

from collections.abc import Callable

from knowledgeharness.memory.store import MemoryStore, PageNotFound

A, B, MISSING = "wiki/contract-a.md", "wiki/contract-b.md", "wiki/contract-missing.md"
TOKEN = "zyxwvutsr"


def contract_problems(store: MemoryStore, *, refusal: type[Exception]) -> list[str]:
    problems: list[str] = []

    def step(name: str, fn: Callable[[], str | None]) -> None:
        try:
            found = fn()
        except Exception as exc:
            found = f"raised {type(exc).__name__}: {exc}"
        if found:
            problems.append(f"{name}: {found}")

    text_b = f"# B\n\nThe probe holds the word {TOKEN} once.\n"
    link_b = ""

    def write_read() -> str | None:
        nonlocal link_b
        store.write_page(B, text_b)
        link_b = store.render_link(B, "B", from_path=A)
        text_a = f"# A\n\nSee {link_b} for the probe.\n"
        store.write_page(A, text_a)
        if store.read_page(B) != text_b or store.read_page(A) != text_a:
            return "a page did not read back as written"
        return None

    step("write and read", write_read)
    step(
        "list",
        lambda: (
            None
            if (lst := store.list_pages()) == sorted(lst) and A in lst and B in lst
            else f"pages not listed sorted and complete: {store.list_pages()}"
        ),
    )

    def search() -> str | None:
        hits = store.search(TOKEN)
        if not hits or hits[0].path != B:
            return f"the probe word did not find {B}: {[h.path for h in hits]}"
        if store.search("qqqqnonexistentqqqq"):
            return "a word in no page found a page"
        if store.search(TOKEN) != hits:
            return "two identical searches differ"
        if len(store.search("probe", limit=1)) > 1:
            return "limit not honoured"
        return None

    step("search", search)

    def links() -> str | None:
        found = store.links_in(A, f"# A\n\nSee {link_b} for the probe.\n")
        if len(found) != 1 or found[0].resolved != B:
            return f"a rendered link did not read back to {B}: {found}"
        gone = store.render_link(MISSING, "M", from_path=A)
        again = store.links_in(A, gone)
        if len(again) != 1 or again[0].resolved is not None:
            return f"a link to no page resolved: {again}"
        return None

    step("links", links)

    def missing() -> str | None:
        try:
            store.read_page(MISSING)
        except PageNotFound:
            return None
        return "reading a missing page did not raise PageNotFound"

    step("missing page", missing)

    def outside() -> str | None:
        try:
            store.write_page("../contract-outside.md", "x")
        except refusal:
            return None
        return "a write outside the vault was not refused"

    step("write outside the vault", outside)
    return problems
