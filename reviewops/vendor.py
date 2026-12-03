"""Vendor scorecard: one row per vendor/BPO combining the commitments a program
manager holds partners to in a business review.

* onboarding: did the vendor deliver the headcount they committed to, by the
  date they committed to? A commitment's headcount is the *cumulative* number
  of reviewers that vendor should have started in that harm area by its due
  date, so "10 by March" followed by "20 by May" means 10 more.
* attrition: share of everyone the vendor has started who has since left.
* access hygiene: open critical/high access findings against their workers.
* quality: accuracy and kappa from the QA sample.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .access_review import AccessReport
from .io import Commitment, Worker
from .quality import QualityRow


@dataclass
class VendorRow:
    vendor: str
    commitments_due: int
    commitments_met: int
    fill_rate: float | None  # mean of min(started/committed, 1) over due commitments
    active_headcount: int
    attrition_rate: float
    access_findings: int
    accuracy: float | None
    kappa: float | None


def scorecard(roster: list[Worker], commitments: list[Commitment],
              access: AccessReport, quality_by_vendor: list[QualityRow],
              as_of: date) -> list[VendorRow]:
    vendors = sorted({w.vendor for w in roster if w.vendor != "internal"}
                     | {c.vendor for c in commitments})
    q = {r.group: r for r in quality_by_vendor}
    rows = []
    for v in vendors:
        staff = [w for w in roster if w.vendor == v]
        fills = []
        for c in commitments:
            if c.vendor != v or c.due_date > as_of or c.headcount <= 0:
                continue  # not due yet, so not scored
            started = sum(1 for w in staff
                          if w.harm_area == c.harm_area and w.start_date <= c.due_date)
            fills.append(min(started / c.headcount, 1.0))
        active = sum(1 for w in staff if w.end_date is None or w.end_date > as_of)
        left = len(staff) - active
        findings = sum(1 for f in access.findings
                       if f.vendor == v and f.severity in ("critical", "high"))
        qr = q.get(v)
        rows.append(VendorRow(
            vendor=v, commitments_due=len(fills),
            commitments_met=sum(1 for f in fills if f >= 1.0),
            fill_rate=sum(fills) / len(fills) if fills else None,
            active_headcount=active,
            attrition_rate=left / len(staff) if staff else 0.0,
            access_findings=findings,
            accuracy=qr.accuracy if qr else None,
            kappa=qr.kappa if qr else None,
        ))
    return rows
