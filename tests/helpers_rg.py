"""Builders shared by the rewrite-gate tests: stub rewriters (no model) and text helpers."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from knowledgeharness.rewrite.gate import RewriteGate, RewriterInfo, RewriteSettings

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SPANS_DOC = FIXTURES / "spans-01" / "input" / "doc.md"
NOTE_01 = FIXTURES / "note-01" / "input"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class StubRewriter:
    """A rewriter that is a plain function on the text it is given. Records what it saw."""

    fn: Callable[[str], str]
    info: RewriterInfo = field(
        default_factory=lambda: RewriterInfo(
            tool_name="stub-rewriter",
            tool_version="0",
            provider="none (test double)",
            local_or_hosted="local",
            use_category="rewriting for style",
            purpose="test rewrite",
        )
    )
    seen: list[str] = field(default_factory=list)

    def __call__(self, text: str) -> str:
        self.seen.append(text)
        return self.fn(text)


def identity() -> StubRewriter:
    return StubRewriter(lambda t: t)


def replacing(*pairs: tuple[str, str]) -> StubRewriter:
    def fn(text: str) -> str:
        for old, new in pairs:
            text = text.replace(old, new)
        return text

    return StubRewriter(fn)


def make_gate(
    tmp_path: Path, clock: object, *, run_id: str = "run-TEST", **settings: object
) -> RewriteGate:
    return RewriteGate(
        tmp_path / "data",
        clock=clock,  # type: ignore[arg-type]
        run_id=run_id,
        settings=RewriteSettings(**settings),  # type: ignore[arg-type]
    )
