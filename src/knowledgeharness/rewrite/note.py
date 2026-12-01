"""The disclosure note, rendered from the AI-use log and nothing else (KH-12, FINDINGS 9.2).

It never reads how the prose looks and never a detector score. It is behind the switch decision
D2 sets (off until the owner rules); the log is always on. Whether to submit the note is the
owner's, outside the harness.
"""

from __future__ import annotations

from dataclasses import dataclass

from knowledgeharness.rewrite.blobs import put_blob
from knowledgeharness.rewrite.gate import RewriteGate, RewriteRefused


@dataclass(frozen=True)
class Note:
    text: str
    generated_from: list[str]


def _join(items: list[str]) -> str:
    items = sorted(set(items))
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def disclosure_note(gate: RewriteGate, piece_id: str, target_profile: str = "base") -> Note:
    if not gate.settings.disclosure_note:
        raise RewriteRefused("the disclosure note generator is off (decision D2); the log is on")
    rows = gate.log(piece_id).current()
    if not rows:
        return Note("No AI tool was recorded as touching this piece.", [])
    tools = [f"{r['tool_name']} {r['tool_version']} ({r['provider']})" for r in rows]
    cats = [str(r["use_category"]) for r in rows]
    sections = [str(r["section_id"]) for r in rows]
    dates = sorted(str(r["at"])[:10] for r in rows)
    span = dates[0] if dates[0] == dates[-1] else f"{dates[0]} to {dates[-1]}"
    parts = [
        "AI-assisted technologies were used in preparing this work.",
        f"{_join(tools)} was used for {_join(cats)} in section(s) {_join(sections)}, on {span}.",
    ]
    if any(c == "rewriting for style" for c in cats):
        parts.append(
            "The tool rewrote sentences for style in these sections; changes to sentence "
            "structure were made."
        )
    reviews = [r["human_review"] for r in rows if r.get("human_review")]
    if reviews:
        rej = sum(int(v.get("rejected", 0)) + int(v.get("edited", 0)) for v in reviews)
        parts.append(
            f"All output was reviewed by the author; {rej} proposed change(s) were rejected or "
            "edited, and the author takes full responsibility for the content."
        )
    if all(r["local_or_hosted"] == "local" for r in rows):
        parts.append("All processing was local; no text was sent to an external service.")
    parts.append("Prompts and outputs are retained and available on request.")
    text = " ".join(parts)
    ids = [str(r["aiu_id"]) for r in rows]
    gate._append(  # the note's own record, in the piece's rewrite store
        piece_id,
        {
            "kind": "disclosure_note", "target_profile": target_profile,
            "generated_from": ids, "text_ref": put_blob(gate.root, text),
        },
    )  # fmt: skip
    return Note(text, ids)
