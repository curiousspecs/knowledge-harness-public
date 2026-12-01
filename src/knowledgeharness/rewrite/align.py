"""Layer 1, step A: align the sentences of two texts into groups (FINDINGS section 7.3).

Order-insensitive, so a reordering is seen as a reordering. A group holds one or more sentences
from each side (a split or a merge). A sentence with no partner is DROPPED or ADDED.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from knowledgeharness.rewrite.text import Sentence, signature

PAIR_FLOOR = 0.4
SOLE_PAIR_FLOOR = 0.2
CONTAIN = 0.6
CONTAIN_SHARE = 0.25


@dataclass
class Group:
    before: list[int] = field(default_factory=list)
    after: list[int] = field(default_factory=list)

    @property
    def kind(self) -> str:
        if not self.after:
            return "dropped"
        if not self.before:
            return "added"
        if len(self.before) == 1 and len(self.after) == 1:
            return "one-to-one"
        return "split" if len(self.before) == 1 else "merge" if len(self.after) == 1 else "many"


@dataclass(frozen=True)
class Alignment:
    groups: list[Group]
    quality: float
    unaligned_share: float


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def align(before: list[Sentence], after: list[Sentence], stopwords: frozenset[str]) -> Alignment:
    sa = [signature(s.text, stopwords) for s in before]
    sb = [signature(s.text, stopwords) for s in after]
    parent = {("b", i): ("b", i) for i in range(len(before))}
    parent |= {("a", j): ("a", j) for j in range(len(after))}

    def find(x: tuple[str, int]) -> tuple[str, int]:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: tuple[str, int], y: tuple[str, int]) -> None:
        parent[find(x)] = find(y)

    floor = SOLE_PAIR_FLOOR if len(before) == 1 and len(after) == 1 else PAIR_FLOOR
    pairs = sorted(
        ((_jaccard(sa[i], sb[j]), i, j) for i in range(len(before)) for j in range(len(after))),
        key=lambda p: (-p[0], p[1], p[2]),
    )
    used_b: set[int] = set()
    used_a: set[int] = set()
    for sim, i, j in pairs:
        if sim >= floor and i not in used_b and j not in used_a:
            used_b.add(i)
            used_a.add(j)
            union(("b", i), ("a", j))
    # containment: a leftover sentence that lies mostly inside a sentence on the other side
    for i in range(len(before)):
        if i in used_b:
            continue
        for j in range(len(after)):
            inter = len(sa[i] & sb[j])
            if (
                sa[i]
                and inter / len(sa[i]) >= CONTAIN
                and inter / max(len(sb[j]), 1) >= CONTAIN_SHARE
            ):
                union(("b", i), ("a", j))
                used_b.add(i)
                break
    for j in range(len(after)):
        if j in used_a:
            continue
        for i in range(len(before)):
            inter = len(sa[i] & sb[j])
            if (
                sb[j]
                and inter / len(sb[j]) >= CONTAIN
                and inter / max(len(sa[i]), 1) >= CONTAIN_SHARE
            ):
                union(("a", j), ("b", i))
                used_a.add(j)
                break
    comps: dict[tuple[str, int], Group] = {}
    for key in parent:
        g = comps.setdefault(find(key), Group())
        (g.before if key[0] == "b" else g.after).append(key[1])
    groups = list(comps.values())
    for g in groups:
        g.before.sort()
        g.after.sort()
    groups.sort(key=lambda g: (min(g.before) if g.before else 10**9, min(g.after, default=10**9)))
    total = len(before) + len(after)
    lonely = sum(len(g.before) + len(g.after) for g in groups if not g.before or not g.after)
    sims = []
    for g in groups:
        if g.before and g.after:
            ua = frozenset().union(*(sa[i] for i in g.before))
            ub = frozenset().union(*(sb[j] for j in g.after))
            sims.append(_jaccard(ua, ub))
    quality = sum(sims) / len(sims) if sims else 0.0
    return Alignment(groups, quality, lonely / total if total else 0.0)
