"""Reviewer quality: score human review decisions against gold (expert) labels.

Two numbers per group:

* accuracy: share of items where the reviewer matched gold.
* Cohen's kappa: agreement corrected for chance. With a skewed label mix
  (e.g. 90% of items are "allow") a reviewer who always says "allow" gets 90%
  accuracy but kappa 0, which is why QA programs look at both.

These are the same metrics used to evaluate an automated classifier or an LLM
grader against a gold set; here the "model" is a reviewer, vendor, or harm area.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from .io import QASample, Worker


def cohen_kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Kappa for (label, gold) pairs. None when undefined (no items, or both
    raters used a single identical label, so chance agreement is 1)."""
    n = len(pairs)
    if n == 0:
        return None
    observed = sum(a == b for a, b in pairs) / n
    a_counts = Counter(a for a, _ in pairs)
    b_counts = Counter(b for _, b in pairs)
    expected = sum(a_counts[k] * b_counts.get(k, 0) for k in a_counts) / (n * n)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% confidence interval for a proportion (Wilson score interval).

    Better than the textbook p +/- z*sqrt(p(1-p)/n) at small n and near 0 or 1,
    which is exactly where per-reviewer QA samples live (30 items, ~90%).
    """
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


@dataclass
class QualityRow:
    group: str
    n: int
    accuracy: float
    ci_low: float
    ci_high: float
    kappa: float | None
    below_target: bool   # confidently under the accuracy target
    low_agreement: bool  # kappa under the floor: right mostly by chance

    @property
    def flagged(self) -> bool:
        return self.below_target or self.low_agreement


def score(samples: list[QASample], roster: list[Worker], by: str,
          accuracy_target: float = 0.90, min_samples: int = 20,
          kappa_floor: float = 0.40) -> list[QualityRow]:
    """Score grouped by ``worker``, ``vendor`` or ``harm_area``.

    A group is flagged only when the *upper* end of its 95% confidence interval
    is below target, i.e. we are confident it is really under target and not
    just unlucky in a small sample. Groups with fewer than ``min_samples``
    items are never flagged, so a reviewer is not put on a coaching plan off
    five tickets. A group is also flagged when kappa is under ``kappa_floor``,
    which catches a reviewer who rubber-stamps the majority label: decent
    accuracy, near-zero kappa.
    """
    if by not in {"worker", "vendor", "harm_area"}:
        raise ValueError("by must be worker, vendor or harm_area")
    workers = {w.worker_id: w for w in roster}
    groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for s in samples:
        w = workers.get(s.worker_id)
        if by == "worker":
            key = s.worker_id
        elif w is None:
            key = "unknown"
        else:
            key = getattr(w, by)
        groups[key].append((s.label, s.gold_label))

    rows = []
    for key, pairs in sorted(groups.items()):
        hits = sum(a == b for a, b in pairs)
        lo, hi = wilson_interval(hits, len(pairs))
        k = cohen_kappa(pairs)
        enough = len(pairs) >= min_samples
        rows.append(QualityRow(key, len(pairs), hits / len(pairs), lo, hi, k,
                               below_target=enough and hi < accuracy_target,
                               low_agreement=enough and k is not None and k < kappa_floor))
    return rows


def confusion(samples: list[QASample]) -> dict[tuple[str, str], int]:
    """(gold, label) -> count. Shows *which* mistakes happen, e.g. missed
    violations (gold=violating, label=allow) versus over-enforcement."""
    return dict(Counter((s.gold_label, s.label) for s in samples))
