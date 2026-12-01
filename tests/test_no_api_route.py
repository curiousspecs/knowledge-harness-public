"""D7 / KH-36: no API route to a hosted model exists. The runtime package opens no connection;
the only routes are local models and the logged-in CLI."""

from __future__ import annotations

import ast
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1] / "src" / "knowledgeharness" / "runtime"
FORBIDDEN = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp",
    "anthropic", "openai", "ftplib", "smtplib", "websockets",
}  # fmt: skip


def test_the_runtime_package_imports_nothing_that_can_reach_a_network() -> None:
    files = sorted(RUNTIME.glob("*.py"))
    assert files, "runtime package not found"
    offenders = []
    for f in files:
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            offenders += [f"{f.name}: {n}" for n in names if n.split(".")[0] in FORBIDDEN]
    assert offenders == []


def test_the_gateway_routes_are_local_cli_and_the_test_stub_only() -> None:
    from knowledgeharness.runtime.gateway import ROUTES

    assert set(ROUTES) == {"local", "cli", "stub"}
