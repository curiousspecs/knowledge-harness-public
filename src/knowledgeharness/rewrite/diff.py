"""Layer 3: the plain-text side-by-side view, by aligned sentence group (FINDINGS 7.5).

Word-level diff inside each group (`[-old-]{+new+}`), findings in a margin line, abstained
units shown and labelled, and a closing line that says in words what the view does not certify.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Sequence

from knowledgeharness.rewrite.compare import Finding, GroupView

NOT_CERTIFIED = (
    "Sentences with no finding were not certified: the checks found nothing in them, "
    "which is not a statement that their meaning is unchanged."
)
_ORDER = [
    "placeholder",
    "front_matter",
    "code",
    "link",
    "number",
    "unit",
    "date",
    "quotation",
    "citation",
    "negation",
    "hedge",
    "quantifier",
    "causal",
    "attribution",
    "entity",
    "order",
    "dropped",
    "added",
]


def word_diff(before: str, after: str) -> str:
    tok = re.compile(r"\w+|\s+|[^\w\s]")
    a, b = tok.findall(before), tok.findall(after)
    out: list[str] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        old, new = "".join(a[i1:i2]), "".join(b[j1:j2])
        if op == "equal":
            out.append(old)
            continue
        if old:
            out.append(f"[-{old}-]")
        if new:
            out.append(f"{{+{new}+}}")
    return "".join(out)


def _rank(f: Finding) -> int:
    return _ORDER.index(f.cls) if f.cls in _ORDER else len(_ORDER)


def render(
    groups: Sequence[GroupView],
    findings: Sequence[Finding],
    *,
    layer_status: dict[str, str],
    abstentions: Sequence[tuple[str, str]],
    counts: dict[str, int],
    citation_lines: Sequence[str] = (),
) -> str:
    lines: list[str] = []
    ordered = sorted(findings, key=lambda f: (f.layer, _rank(f), f.group))
    if citation_lines:
        lines.append("Citations (reported before the gate):")
        lines += [f"  {c}" for c in citation_lines]
        lines.append("")
    if ordered:
        lines.append("Findings, most structural first:")
        for f in ordered:
            lines.append(
                f"  group {f.group + 1}: {f.verdict} {f.cls}"
                + (f" ({f.direction})" if f.direction else "")
                + (f" before: {f.before_span!r}" if f.before_span else "")
                + (f" after: {f.after_span!r}" if f.after_span else "")
            )
        lines.append("")
    for layer, status in sorted(layer_status.items()):
        if status != "ok":
            lines.append(f"Layer {layer}: {status}: not checked: read these groups yourself")
    for unit, reason in abstentions:
        lines.append(f"  ABSTAIN ({unit}): {reason}")
    if abstentions or any(s != "ok" for s in layer_status.values()):
        lines.append("")
    by_group: dict[int, list[Finding]] = {}
    for f in findings:
        by_group.setdefault(f.group, []).append(f)
    abstained = layer_status.get("1") != "ok"
    for g in groups:
        before, after = " ".join(g.before), " ".join(g.after)
        lines.append(f"--- group {g.index + 1} ({g.kind})")
        lines.append(f"before: {before}")
        lines.append(f"after:  {after}")
        lines.append(f"diff:   {word_diff(before, after)}")
        fs = by_group.get(g.index, [])
        if fs:
            lines += [f"margin: {f.verdict} {f.cls}" for f in fs]
        elif abstained:
            lines.append("margin: not checked: read this one")
        else:
            lines.append("margin: NO FINDING")
    lines.append("")
    lines.append(
        f"{counts.get('CHANGED', 0)} CHANGED, {counts.get('SUSPECT', 0)} SUSPECT, "
        f"{counts.get('ABSTAIN', 0)} ABSTAIN. {NOT_CERTIFIED}"
    )
    return "\n".join(lines) + "\n"
