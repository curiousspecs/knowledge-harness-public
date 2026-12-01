"""Refusal of non-captures: a file is classified by its content, never by its name (KH-53).

A saved script-and-cookie gate, a bot check, an access-denied page, an empty file, a file that
is not a document at all and a blank PDF are refused. Nothing here reads the file's name.
"""

from __future__ import annotations

import re

from knowledgeharness.ingest.pdfdoc import Document

MARKERS = (
    "enable javascript", "enable cookies", "verify you are human", "just a moment",
    "checking if the site connection is secure", "access denied", "request blocked",
    "are you a robot", "unusual traffic", "security service", "captcha", "403 forbidden",
    "attention required", "sign in to continue", "log in to continue", "subscribe to continue",
)  # fmt: skip
SHORT_CHARS = 1500
_URL = re.compile(r"https?://[^\s\"<>]+")


def markers_in(text: str) -> list[str]:
    lowered = " ".join(text.lower().split())
    return [m for m in MARKERS if m in lowered]


def refusal_reason(doc: Document) -> str | None:
    """Why this is not a capture of a work; None when it may go on."""
    if doc.kind == "empty":
        return "empty file"
    if doc.kind == "other":
        return f"not a work: {doc.problem}"
    if doc.kind in ("audio", "video"):
        return None
    found = markers_in(doc.text)
    if len(found) >= 2 and len(doc.text) < SHORT_CHARS and doc.page_count <= 2:
        return (
            f"a captured script-and-cookie gate page, not a work (it says: {', '.join(found[:3])})"
        )
    blank = doc.layer is not None and doc.layer.pages_with_text == 0 and doc.image_pages == 0
    if doc.kind == "pdf" and blank:
        return "blank: no text and no images on any page"
    return None


def source_url(doc: Document) -> str | None:
    """The address a captured page names, if it names one."""
    found = _URL.search(doc.text)
    return found.group(0).rstrip(".,;)") if found else None
