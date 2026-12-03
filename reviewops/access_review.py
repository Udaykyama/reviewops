"""Access review: reconcile who *should* have access (the roster) against who
*does* (an entitlement export from the IdP / systems), using a least-privilege
role policy.

Policy file shape (JSON)::

    {
      "revocation_sla_hours": 24,
      "roles": {"reviewer": ["review-tool:queue.read", "review-tool:label.write"], ...},
      "restricted_by_worker_type": {"bpo": ["data-warehouse:export"], ...}
    }

Entitlements are written ``system:entitlement``.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from .io import Grant, Worker

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "info": 3}


@dataclass(frozen=True)
class Finding:
    severity: str
    kind: str
    worker_id: str
    vendor: str
    entitlement: str
    detail: str


@dataclass
class AccessReport:
    findings: list[Finding]
    offboarded_workers: int
    revoked_within_sla: int
    median_hours_to_revoke: float | None

    @property
    def sla_attainment(self) -> float | None:
        if self.offboarded_workers == 0:
            return None
        return self.revoked_within_sla / self.offboarded_workers

    def count(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)


def _key(g: Grant) -> str:
    return f"{g.system}:{g.entitlement}"


def _end_of_day(d: date) -> datetime:
    """Access should be gone by the end of a worker's last day."""
    return datetime.combine(d, time(23, 59, 59))


def review_access(roster: list[Worker], grants: list[Grant], policy: dict,
                  as_of: date, upcoming_days: int = 7) -> AccessReport:
    sla = timedelta(hours=policy.get("revocation_sla_hours", 24))
    roles: dict[str, list[str]] = policy.get("roles", {})
    restricted: dict[str, list[str]] = policy.get("restricted_by_worker_type", {})
    by_id = {w.worker_id: w for w in roster}
    now = _end_of_day(as_of)
    findings: list[Finding] = []

    # Per offboarded worker: the latest revocation time across their grants,
    # or None if anything is still active.
    latest_revoke: dict[str, datetime | None] = {}

    for g in grants:
        w = by_id.get(g.worker_id)
        ent = _key(g)
        active = g.revoked_at is None or g.revoked_at > now

        if w is None:
            if active:
                findings.append(Finding(
                    "critical", "UNKNOWN_IDENTITY", g.worker_id, "?", ent,
                    "active access for an ID that is not on the roster"))
            continue

        ended = w.end_date is not None and w.end_date <= as_of
        if ended:
            prev = latest_revoke.get(w.worker_id, datetime.min)
            if active or prev is None:
                latest_revoke[w.worker_id] = None
            else:
                latest_revoke[w.worker_id] = max(prev, g.revoked_at)

            if active:
                days = (as_of - w.end_date).days
                findings.append(Finding(
                    "critical", "ORPHANED_ACCESS", w.worker_id, w.vendor, ent,
                    f"worker ended {w.end_date} ({days}d ago) but access is still active"))
            elif g.revoked_at - _end_of_day(w.end_date) > sla:
                hrs = (g.revoked_at - _end_of_day(w.end_date)).total_seconds() / 3600
                findings.append(Finding(
                    "high", "LATE_REVOCATION", w.worker_id, w.vendor, ent,
                    f"revoked {hrs:.0f}h after last day (SLA {sla.total_seconds()/3600:.0f}h)"))
            continue

        if not active:
            continue

        if ent in restricted.get(w.worker_type, []):
            findings.append(Finding(
                "critical", "RESTRICTED_FOR_WORKER_TYPE", w.worker_id, w.vendor, ent,
                f"{w.worker_type} workers may never hold this entitlement"))
        elif ent not in roles.get(w.role, []):
            findings.append(Finding(
                "high", "EXCESS_PRIVILEGE", w.worker_id, w.vendor, ent,
                f"not in the least-privilege set for role '{w.role}'"))

        if g.granted_at.date() < w.start_date - timedelta(days=3):
            findings.append(Finding(
                "medium", "EARLY_GRANT", w.worker_id, w.vendor, ent,
                f"granted {g.granted_at.date()}, start date {w.start_date}"))

    # Offboarding prep: people leaving soon who still hold access.
    holders = {g.worker_id for g in grants if g.revoked_at is None}
    for w in roster:
        if (w.end_date and as_of < w.end_date <= as_of + timedelta(days=upcoming_days)
                and w.worker_id in holders):
            findings.append(Finding(
                "info", "UPCOMING_OFFBOARDING", w.worker_id, w.vendor, "*",
                f"last day {w.end_date}; schedule revocation"))

    # Offboarded workers with no grants at all count as compliant.
    for w in roster:
        if w.end_date is not None and w.end_date <= as_of and w.worker_id not in latest_revoke:
            latest_revoke[w.worker_id] = datetime.min

    within = 0
    hours = []
    for wid, ts in latest_revoke.items():
        if ts is None:
            continue
        if ts == datetime.min:
            within += 1
            continue
        delta = ts - _end_of_day(by_id[wid].end_date)
        hours.append(max(delta.total_seconds() / 3600, 0.0))
        if delta <= sla:
            within += 1

    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.kind, f.worker_id))
    return AccessReport(
        findings=findings,
        offboarded_workers=len(latest_revoke),
        revoked_within_sla=within,
        median_hours_to_revoke=statistics.median(hours) if hours else None,
    )
