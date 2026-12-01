"""The Rewrite Gate (docs 21 section 3.8): layers 0, 1 and 3 around a rewriter.

A rewrite goes: integrity checks, the gate's own canary, protected spans swapped for
placeholders, the AI-use record written, the rewriter run, spans restored, layer 1 compared,
the plain-text diff built, the result recorded. Nothing is applied until the owner has decided
each group (decision D21). The rewriter is any callable on text; no model is used here.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, cast

from knowledgeharness.clock import Clock
from knowledgeharness.ids import new_id
from knowledgeharness.records import JsonValue
from knowledgeharness.rewrite import canary as canary_mod
from knowledgeharness.rewrite import spans as spans_mod
from knowledgeharness.rewrite.ailog import AiUseLog, LogDamaged, LogUnwritable
from knowledgeharness.rewrite.align import align
from knowledgeharness.rewrite.blobs import get_blob, put_blob, sha_text
from knowledgeharness.rewrite.compare import (
    Abstention,
    Finding,
    GroupView,
    Layer1Result,
    compare,
)
from knowledgeharness.rewrite.diff import NOT_CERTIFIED, render
from knowledgeharness.rewrite.extract import base_key, citation_keys
from knowledgeharness.rewrite.lexicon import LexiconError, load_lexicons
from knowledgeharness.rewrite.spans import Restored, protect
from knowledgeharness.rewrite.text import Sentence, prose_sentences, signature
from knowledgeharness.runtime.stores import append_record, read_data, stamp
from knowledgeharness.store import verify

COMPONENT = "RG"
DECISIONS = ("accept", "reject", "edit")


class RewriteRefused(RuntimeError):
    """The run did not start, or did not complete, for a reason the owner should read."""


class RewriteBlocked(RuntimeError):
    """The rewrite cannot be applied yet."""


@dataclass(frozen=True)
class RewriterInfo:
    tool_name: str
    tool_version: str
    provider: str
    local_or_hosted: str
    use_category: str
    purpose: str
    voice_profile_version: str | None = None


class Rewriter(Protocol):
    info: RewriterInfo

    def __call__(self, text: str) -> str: ...


@dataclass(frozen=True)
class RewriteSettings:
    freeze_hedges: bool = True  # D20
    on_changed: str = "block"  # D21: "block" or "flag"
    disclosure_note: bool = False  # D2: the note generator is off until the owner says otherwise
    lexicons_dir: Path | None = None


@dataclass(frozen=True)
class CitationProblem:
    claim_id: str
    key: str
    reason: str


@dataclass
class RewriteOutcome:
    rw_id: str
    piece_id: str
    section_id: str
    groups: list[int]
    findings: list[Finding]
    abstentions: list[Abstention]
    layer_status: dict[str, str]
    citation_problems: list[CitationProblem]
    blocked: bool
    applied: bool
    diff_text: str
    before_text: str
    after_text: str
    summary_counts: dict[str, int] = field(default_factory=dict)


def _finding_row(f: Finding) -> dict[str, JsonValue]:
    return {
        "id": f.id, "layer": f.layer, "class": f.cls, "verdict": f.verdict,
        "direction": f.direction, "before_span": f.before_span, "after_span": f.after_span,
        "group": f.group,
    }  # fmt: skip


def _start_record(log: AiUseLog, fields: Mapping[str, Any]) -> str:
    """The record that must exist before the rewriter runs; if it cannot be written, no run."""
    try:
        return log.append(fields)
    except LogUnwritable as exc:
        raise RewriteRefused(
            f"the AI-use record could not be written; the rewrite did not run: {exc}"
        ) from exc


def _missing_log_records(check: Mapping[str, Any], known: set[str]) -> list[str]:
    return [a for a in check.get("aiu_ids", []) if a not in known]


def _unexplained_change(now: str, last: str, explained: set[Any]) -> bool:
    return now != last and now not in explained


def _blocks(on_changed: str, changed: int, problems: list[CitationProblem]) -> bool:
    return on_changed == "block" and (changed > 0 or bool(problems))


def _undecided(groups: list[dict[str, Any]], decided: Mapping[int, Any]) -> list[int]:
    return [g["index"] for g in groups if g["index"] not in decided]


class RewriteGate:
    def __init__(
        self,
        data_root: Path,
        *,
        clock: Clock,
        run_id: str,
        settings: RewriteSettings = RewriteSettings(),
    ) -> None:
        self.root = Path(data_root)
        self.clock = clock
        self.run_id = run_id
        self.settings = settings

    # -- stores ----------------------------------------------------------------------------

    def piece_dir(self, piece_id: str) -> Path:
        return self.root / "pieces" / piece_id

    def log(self, piece_id: str) -> AiUseLog:
        return AiUseLog(self.root, piece_id, self.clock, self.run_id)

    def _rewrites(self, piece_id: str) -> Path:
        return self.piece_dir(piece_id) / "rewrites.jsonl"

    def _append(self, piece_id: str, data: Mapping[str, Any]) -> None:
        full = {
            **data,
            "piece_id": piece_id,
            "run_id": self.run_id,
            "at": self.clock.now().isoformat(),
        }
        append_record(
            self._rewrites(piece_id),
            stamp(COMPONENT, cast("dict[str, JsonValue]", full)),
            clock=self.clock,
        )

    def rows(self, piece_id: str, kind: str | None = None) -> list[dict[str, Any]]:
        path = self._rewrites(piece_id)
        if not path.exists():
            return []
        report = verify(path)
        if not report.ok:
            raise RewriteRefused(f"rewrites.jsonl: {report.describe()}")
        return read_data(path, kind)

    # -- the owner's own text ---------------------------------------------------------------

    def set_baseline(self, piece_id: str, section_id: str, text: str) -> None:
        """The owner says this is the accepted text of the section (a human act, recorded)."""
        self._append(
            piece_id,
            {
                "kind": "text_version", "section_id": section_id, "text_sha": sha_text(text),
                "text_ref": put_blob(self.root, text), "source": "owner",
            },
        )  # fmt: skip

    def _last_version(self, piece_id: str, section_id: str) -> str | None:
        vers = [r for r in self.rows(piece_id, "text_version") if r["section_id"] == section_id]
        return str(vers[-1]["text_sha"]) if vers else None

    def check_integrity(self, piece_id: str, section_id: str, current_text: str) -> None:
        """The log must be whole, every recorded rewrite must have its log record, and the
        stored text must be the last accepted version or be explained by a log record."""
        log = self.log(piece_id)
        try:
            log_rows = log.records()
        except (LogDamaged, OSError) as exc:
            raise RewriteRefused(f"the AI-use log is damaged or unreadable: {exc}") from exc
        known = {r["aiu_id"] for r in log_rows}
        for chk in self.rows(piece_id, "rewrite_check"):
            missing = _missing_log_records(chk, known)
            if missing:
                raise RewriteRefused(
                    f"rewrite {chk['rw_id']} has no log record ({missing[0]}): the log was cut"
                )
        last = self._last_version(piece_id, section_id)
        if last is None:
            raise RewriteRefused(
                f"no accepted version of {piece_id}/{section_id} is recorded; the owner records one"
            )
        now = sha_text(current_text)
        explained = {r.get("output_ref") for r in log_rows} | {
            r.get("result_ref") for r in log_rows
        }
        if _unexplained_change(now, last, explained):
            raise RewriteRefused(
                f"the stored text of {piece_id}/{section_id} differs from the last accepted "
                "version and no log record explains it: it was changed outside the logger"
            )

    # -- the run ----------------------------------------------------------------------------

    def review(
        self, piece_id: str, section_id: str, text: str, produced: str, info: RewriterInfo
    ) -> RewriteOutcome:
        """Put text that something else already produced (an edit, another tool's output)
        through the same record, comparison and decisions. It is logged like any rewrite."""

        class _Produced:
            def __init__(self) -> None:
                self.info = info

            def __call__(self, _text: str) -> str:
                return produced

        return self.run(piece_id, section_id, text, _Produced(), produced=produced)

    def run(
        self,
        piece_id: str,
        section_id: str,
        text: str,
        rewriter: Callable[[str], str],
        *,
        produced: str | None = None,
    ) -> RewriteOutcome:
        self.check_integrity(piece_id, section_id, text)
        cfg = self.settings
        canary = canary_mod.run_canary(lexicons_dir=cfg.lexicons_dir)
        abstentions: list[Abstention] = []
        freeze = cfg.freeze_hedges
        try:
            prot = protect(text, freeze=freeze)
        except LexiconError as exc:
            abstentions.append(Abstention("layer 0", f"hedges not frozen: {exc}"))
            prot = protect(text)
        info: RewriterInfo = rewriter.info  # type: ignore[attr-defined]
        log = self.log(piece_id)
        rw_id = new_id("rw", self.clock)
        prompt_ref = put_blob(self.root, prot.masked)
        # the record first: a rewrite that cannot write it does not run
        aiu_start = _start_record(
            log,
            {
                "section_id": section_id, "span": {"sentences": "all"}, "event": "start",
                "tool_name": info.tool_name, "tool_version": info.tool_version,
                "provider": info.provider, "local_or_hosted": info.local_or_hosted,
                "use_category": info.use_category, "purpose": info.purpose,
                "voice_profile_version": info.voice_profile_version, "prompt_ref": prompt_ref,
                "rw_id": rw_id,
            },
        )  # fmt: skip
        if produced is None:
            masked_after = rewriter(prot.masked)
            restored = prot.restore(masked_after)
        else:  # no placeholder protocol: the text is compared as it stands
            masked_after = prot.masked
            restored = Restored(produced, [])
        after = restored.text
        findings: list[Finding] = []
        n = 0

        def add(f: Finding) -> None:
            findings.append(f)

        spans_report: list[dict[str, JsonValue]] = []
        same = (
            self._same_sentence(prot.masked, masked_after, prot, canary.layers["0"])
            if produced is None
            else {}
        )
        for s in prot.spans:
            spans_report.append(
                {
                    "type": s.type, "placeholder": s.placeholder, "sha_before": sha_text(s.text),
                    "sha_after": sha_text(s.text) if after.count(s.text) else "",
                    "count_after": after.count(s.text), "same_sentence": same.get(s.placeholder),
                }
            )  # fmt: skip
        l0 = [(p.type, p.reason, p.text) for p in restored.problems]
        l0 += [
            (p.type, p.reason, p.text) for p in spans_mod.span_problems(text, after, freeze=freeze)
        ]
        for typ, reason, snippet in l0:
            n += 1
            add(
                Finding(
                    f"f{n}",
                    "placeholder" if typ == "placeholder" else typ,
                    "CHANGED",
                    reason,
                    snippet,
                    None,
                    0,
                    0,
                )
            )
        layer_status = {"0": canary.layers["0"], "1": canary.layers["1"], "3": "ok"}
        if layer_status["0"] != "ok":
            for m in canary.missed:
                if m.split(":")[0] in (
                    "quotation",
                    "link",
                    "citation",
                    "front_matter",
                    "code",
                    "placeholder",
                ):
                    abstentions.append(Abstention("layer 0", m))
        res: Layer1Result
        if layer_status["1"] == "ABSTAIN":
            res = Layer1Result("ABSTAIN")
            for m in canary.missed:
                if m.split(":")[0] not in (
                    "quotation",
                    "link",
                    "front_matter",
                    "code",
                    "placeholder",
                ) or m.startswith(("quotation: planted", "citation:")):
                    abstentions.append(Abstention("layer 1", m))
            res.groups = self._groups_without_layer1(text, after)
        else:
            res = compare(text, after, lexicons_dir=cfg.lexicons_dir)
            if res.status == "ABSTAIN":
                layer_status["1"] = "ABSTAIN"
            abstentions += res.abstentions
            for f in res.findings:
                n += 1
                findings.append(
                    Finding(
                        f"f{n}",
                        f.cls,
                        f.verdict,
                        f.direction,
                        f.before_span,
                        f.after_span,
                        f.group,
                        1,
                    )
                )
        if not res.groups:
            res.groups = self._groups_without_layer1(text, after)
        problems = self.check_citations(piece_id, text, after, res)
        counts = {
            "CHANGED": sum(1 for f in findings if f.verdict == "CHANGED"),
            "SUSPECT": 0,
            "ABSTAIN": len(abstentions),
        }
        diff = render(
            res.groups, findings, layer_status=layer_status,
            abstentions=[(a.unit, a.reason) for a in abstentions], counts=counts,
            citation_lines=[f"{p.claim_id}: {p.reason} ({p.key})" for p in problems],
        )  # fmt: skip
        blocked = _blocks(cfg.on_changed, counts["CHANGED"], problems)
        group_rows = self._group_rows(text, after, res)
        output_ref = put_blob(self.root, after)
        aiu_end = log.append(
            {
                "section_id": section_id, "span": {"sentences": "all"}, "event": "rewrite",
                "tool_name": info.tool_name, "tool_version": info.tool_version,
                "provider": info.provider, "local_or_hosted": info.local_or_hosted,
                "use_category": info.use_category, "purpose": info.purpose,
                "voice_profile_version": info.voice_profile_version, "prompt_ref": prompt_ref,
                "output_ref": output_ref, "rw_id": rw_id,
                "extent": {
                    "words_before": len(text.split()), "words_after": len(after.split()),
                    "share_of_section": 1.0,
                    "sentence_structure_changed": any(
                        g["kind"] != "one-to-one" for g in group_rows
                    ),
                },
                "gate_result": {"rw_id": rw_id, "counts": dict(counts)},
                "human_review": None, "output_used": None,
            },
            supersedes=aiu_start,
        )  # fmt: skip
        self._append(
            piece_id,
            {
                "kind": "rewrite_check", "rw_id": rw_id, "section_id": section_id,
                "before_ref": put_blob(self.root, text), "after_ref": output_ref,
                "rewriter": {
                    "tool_name": info.tool_name, "tool_version": info.tool_version,
                    "voice_profile_version": info.voice_profile_version,
                },
                "canary": dict(canary.layers), "canary_missed": list(canary.missed),
                "protected_spans": spans_report,
                "alignment": {
                    "groups": group_rows, "quality": res.alignment_quality,
                    "unaligned_share": res.unaligned_share,
                },
                "findings": [_finding_row(f) for f in findings],
                "abstentions": [{"unit": a.unit, "reason": a.reason} for a in abstentions],
                "citation_problems": [
                    {"claim_id": p.claim_id, "key": p.key, "reason": p.reason} for p in problems
                ],
                "summary": {"counts": counts, "sentence": NOT_CERTIFIED},
                "applied": "no", "aiu_ids": [aiu_start, aiu_end], "on_changed": cfg.on_changed,
            },
        )  # fmt: skip
        return RewriteOutcome(
            rw_id, piece_id, section_id, [g.index for g in res.groups], findings, abstentions,
            layer_status, problems, blocked, False, diff, text, after, counts,
        )  # fmt: skip

    # -- layer 0 helper, grouping, citations ----------------------------------------------------

    def _same_sentence(
        self, masked_before: str, masked_after: str, prot: Any, status: str
    ) -> dict[str, bool | None]:
        try:
            lex = load_lexicons(self.settings.lexicons_dir)
        except LexiconError:
            return {s.placeholder: None for s in prot.spans}
        sb, _ = prose_sentences(masked_before, lex.abbreviations)
        sa, _ = prose_sentences(masked_after, lex.abbreviations)
        al = align(sb, sa, lex.stopwords)
        out: dict[str, bool | None] = {}
        for s in prot.spans:
            gi = next((i for i, x in enumerate(sb) if s.placeholder in x.text), None)
            gj = next((j for j, x in enumerate(sa) if s.placeholder in x.text), None)
            if gi is None or gj is None:
                out[s.placeholder] = None if gj is None else False
                continue
            out[s.placeholder] = any(gi in g.before and gj in g.after for g in al.groups)
        return out

    def _groups_without_layer1(self, before: str, after: str) -> list[GroupView]:
        return [GroupView(0, "one-to-one", [before], [after])]

    def _group_rows(self, before: str, after: str, res: Layer1Result) -> list[dict[str, JsonValue]]:
        """The groups with the spans of their `after` sentences, so decisions can be applied."""
        rows: list[dict[str, JsonValue]] = []
        try:
            lex = load_lexicons(self.settings.lexicons_dir)
            sa, _ = prose_sentences(after, lex.abbreviations)
        except LexiconError:
            sa = []
        for g in res.groups:
            rows.append(
                {
                    "index": g.index, "kind": g.kind, "before": list(g.before_idx),
                    "after": list(g.after_idx),
                    "after_spans": [], "after_prefix_end": 0,
                }
            )  # fmt: skip
        if sa and len(res.groups) > 0:
            for row, g in zip(rows, res.groups, strict=True):
                row["after_spans"] = [[sa[k].start, sa[k].end] for k in g.after_idx]
        else:
            rows[0]["after_spans"] = [[0, len(after)]]
        return rows

    def check_citations(
        self, piece_id: str, before: str, after: str, res: Layer1Result
    ) -> list[CitationProblem]:
        """KH-07: a ledger row whose citation key the edit removed, or whose sentence is gone."""
        ledger = self.piece_dir(piece_id) / "ledger.jsonl"
        if not ledger.exists():
            return []
        rows = [r for r in read_data(ledger, "claim_row") if r.get("citation_key")]
        gone = {r["supersedes"] for r in rows if r.get("supersedes")}
        out: list[CitationProblem] = []
        after_keys = {base_key(k) for k in citation_keys(after)}
        by_sentence: dict[str, GroupView] = {}
        for g in res.groups:
            for t in g.before:
                by_sentence[t] = g
        for r in rows:
            if r.get("claim_id") in gone:
                continue
            key = base_key(str(r["citation_key"]).lower())
            claim = str(r.get("claim_text", ""))
            if claim and claim not in before:
                continue
            if key not in after_keys:
                out.append(
                    CitationProblem(str(r["claim_id"]), key, "citation key removed from the draft")
                )
                continue
            view = next((g for t, g in by_sentence.items() if claim and claim in t), None)
            if view is None:
                continue
            if not view.after:
                out.append(
                    CitationProblem(
                        str(r["claim_id"]), key, "the claim's sentence no longer exists"
                    )
                )
            elif key not in {base_key(k) for t in view.after for k in citation_keys(t)}:
                out.append(
                    CitationProblem(
                        str(r["claim_id"]), key, "the key is no longer on the claim's sentence"
                    )
                )
        return out

    # -- decisions --------------------------------------------------------------------------

    def _check(self, rw_id: str) -> tuple[str, dict[str, Any]]:
        for piece in sorted((self.root / "pieces").glob("*")):
            for chk in self.rows(piece.name, "rewrite_check"):
                if chk["rw_id"] == rw_id:
                    return piece.name, chk
        raise KeyError(rw_id)

    def decide(
        self,
        rw_id: str,
        group: int,
        decision: str,
        *,
        edited_text: str | None = None,
        finding_ids: list[str] | None = None,
    ) -> None:
        piece, chk = self._check(rw_id)
        if decision not in DECISIONS:
            raise ValueError(f"decision must be one of {DECISIONS}")
        if group not in {g["index"] for g in chk["alignment"]["groups"]}:
            raise ValueError(f"no group {group}")
        if decision == "edit" and edited_text is None:
            raise ValueError("an edit needs the edited text")
        self._append(
            piece,
            {
                "kind": "rewrite_decision", "rw_id": rw_id, "group": group, "decision": decision,
                "finding_ids": list(finding_ids or []), "decided_by": "owner",
                "decided_at": self.clock.now().isoformat(),
                "result_ref": put_blob(self.root, edited_text) if edited_text is not None else None,
            },
        )  # fmt: skip

    def decide_unflagged(self, rw_id: str) -> None:
        """The owner accepts every undecided group that carries no CHANGED finding."""
        piece, chk = self._check(rw_id)
        flagged = {f["group"] for f in chk["findings"]}
        done = {d["group"] for d in self.rows(piece, "rewrite_decision") if d["rw_id"] == rw_id}
        for g in chk["alignment"]["groups"]:
            if g["index"] not in flagged and g["index"] not in done:
                self.decide(rw_id, g["index"], "accept")

    def apply(self, rw_id: str) -> str:
        piece, chk = self._check(rw_id)
        decided = {
            d["group"]: d for d in self.rows(piece, "rewrite_decision") if d["rw_id"] == rw_id
        }
        groups = chk["alignment"]["groups"]
        undecided = _undecided(groups, decided)
        flag_mode = chk.get("on_changed") == "flag"
        if undecided and not flag_mode:
            raise RewriteBlocked(f"groups {undecided} have no owner decision")
        before = get_blob(self.root, chk["before_ref"])
        after = get_blob(self.root, chk["after_ref"])
        edits: list[tuple[int, int, str]] = []
        try:
            lex = load_lexicons(self.settings.lexicons_dir)
            sb, _ = prose_sentences(before, lex.abbreviations)
        except LexiconError:
            sb = []
        counts = {"accepted": 0, "rejected": 0, "edited": 0}
        for g in groups:
            d = decided.get(g["index"])
            kind = d["decision"] if d else "accept"
            counts[{"accept": "accepted", "reject": "rejected", "edit": "edited"}[kind]] += 1
            if kind == "accept":
                continue
            spans = g["after_spans"]
            text = (
                " ".join(sb[i].text for i in g["before"])
                if kind == "reject" and sb
                else before
                if kind == "reject"
                else get_blob(self.root, d["result_ref"] if d else "")
            )
            if spans:
                edits.append((spans[0][0], spans[0][1], text))
                edits += [(a, b, "") for a, b in spans[1:]]
            elif text:  # a dropped sentence restored: after the previous group's text
                prev_end = max(
                    (s[1] for h in groups if h["index"] < g["index"] for s in h["after_spans"]),
                    default=0,
                )
                edits.append((prev_end, prev_end, (" " if prev_end else "") + text))
        final = after
        for a, b, text in sorted(edits, key=lambda e: (-e[0], -e[1])):
            final = final[:a] + text + final[b:]
        result_ref = put_blob(self.root, final)
        self._append(
            piece,
            {
                "kind": "rewrite_applied", "rw_id": rw_id, "result_ref": result_ref,
                "counts": counts, "flagged_not_decided": undecided,
            },
        )  # fmt: skip
        self._append(
            piece,
            {
                "kind": "text_version", "section_id": chk["section_id"],
                "text_sha": sha_text(final),
                "text_ref": result_ref, "source": f"rewrite {rw_id}",
            },
        )  # fmt: skip
        log = self.log(piece)
        last_id = chk["aiu_ids"][-1]
        cur = next((r for r in log.records() if r["aiu_id"] == last_id), None)
        if cur is not None:
            fields = {
                k: v
                for k, v in cur.items()
                if k
                not in (
                    "aiu_id",
                    "kind",
                    "supersedes",
                    "at",
                    "run_id",
                    "piece_id",
                    "component",
                    "harness_version",
                )
            }
            fields |= {
                "event": "reviewed",
                "result_ref": result_ref,
                "human_review": {"reviewer": "owner", "at": self.clock.now().isoformat(), **counts},
                "output_used": counts["accepted"] + counts["edited"] > 0,
            }
            log.append(fields, supersedes=last_id)
        return final


__all__ = [
    "CitationProblem",
    "RewriteBlocked",
    "RewriteGate",
    "RewriteOutcome",
    "RewriteRefused",
    "RewriteSettings",
    "Rewriter",
    "RewriterInfo",
    "Sentence",
    "json",
    "signature",
]
