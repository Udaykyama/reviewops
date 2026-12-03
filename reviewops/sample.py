"""Generate a synthetic but realistic dataset so the toolkit can be demoed.

All data is fake. The generator is seeded and plants a known set of problems
(orphaned access, late revocations, excess privilege, a weak vendor, a
reviewer who rubber-stamps "allow") so the tests can check they are found.
"""
from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

AS_OF = date(2026, 12, 1)
HARM_AREAS = ["cyber_abuse", "fraud_spam", "hate_harassment"]
VENDORS = {  # vendor -> (worker_type, base accuracy)
    "internal": ("fte", 0.96),
    "Vendor-Atlas": ("contractor", 0.93),
    "BPO-North": ("bpo", 0.92),
    "BPO-South": ("bpo", 0.84),
}
POLICY = {
    "revocation_sla_hours": 24,
    "roles": {
        "reviewer": ["review-tool:queue.read", "review-tool:label.write", "wiki:read"],
        "senior_reviewer": ["review-tool:queue.read", "review-tool:label.write",
                            "review-tool:escalate", "wiki:read"],
        "qa_lead": ["review-tool:queue.read", "review-tool:label.write",
                    "review-tool:escalate", "review-tool:qa.audit",
                    "data-warehouse:query", "wiki:read"],
    },
    "restricted_by_worker_type": {
        "bpo": ["data-warehouse:export", "admin-console:user.manage"],
        "contractor": ["data-warehouse:export", "admin-console:user.manage"],
    },
}
CAPACITY = {
    "hours_per_week": 40, "shrinkage": 0.30, "occupancy": 0.85, "qa_overlap": 0.10,
    "weekly_attrition": 0.015, "lead_time_weeks": 3, "ramp": [0.25, 0.5, 0.75],
}
LABELS = ["allow", "violating", "escalate"]
GOLD_MIX = [0.80, 0.15, 0.05]


def _write(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def generate(out: Path, seed: int = 7) -> None:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)

    # --- roster -----------------------------------------------------------
    roster = []
    n = 0
    sizes = {"internal": 4, "Vendor-Atlas": 6, "BPO-North": 9, "BPO-South": 9}
    for vendor, per_area in sizes.items():
        wtype = VENDORS[vendor][0]
        for area in HARM_AREAS:
            for i in range(per_area):
                n += 1
                wid = f"W{n:04d}"
                start = AS_OF - timedelta(days=rng.randint(14, 400))
                end = None
                if rng.random() < 0.18:  # some have already left
                    end = start + timedelta(days=rng.randint(10, (AS_OF - start).days))
                role = "qa_lead" if i == 0 else ("senior_reviewer" if i < 3 else "reviewer")
                roster.append([wid, wtype, vendor, role, area, start.isoformat(),
                               end.isoformat() if end else ""])
    # Two people leaving within the next week (offboarding prep list).
    roster[5][6] = (AS_OF + timedelta(days=3)).isoformat()
    roster[40][6] = (AS_OF + timedelta(days=6)).isoformat()
    _write(out / "roster.csv",
           ["worker_id", "worker_type", "vendor", "role", "harm_area", "start_date", "end_date"],
           roster)

    # --- access grants ----------------------------------------------------
    grants = []
    for wid, wtype, vendor, role, area, start, end in roster:
        s = date.fromisoformat(start)
        e = date.fromisoformat(end) if end else None
        for ent in POLICY["roles"][role]:
            system, name = ent.split(":")
            granted = datetime.combine(s, datetime.min.time()) + timedelta(hours=9)
            revoked = ""
            if e and e <= AS_OF:
                # Most offboardings are revoked same day; a few run late.
                lag = rng.choice([2, 4, 6, 8, 10, 20, 30, 70, 120]) if rng.random() < 0.25 else rng.randint(1, 12)
                revoked = (datetime.combine(e, datetime.min.time())
                           + timedelta(hours=17 + lag)).isoformat(timespec="minutes")
            grants.append([wid, system, name, granted.isoformat(timespec="minutes"), revoked])

    ended = [r for r in roster if r[6] and date.fromisoformat(r[6]) <= AS_OF]
    # Plant: three ended workers whose review-tool access was never revoked.
    for r in ended[:3]:
        for g in grants:
            if g[0] == r[0] and g[1] == "review-tool":
                g[4] = ""
    # Plant: excess privilege and restricted entitlements on active workers.
    active = [r for r in roster if not r[6] or date.fromisoformat(r[6]) > AS_OF]
    def pick(pred, k=0):
        return [r for r in active if pred(r)][k]

    reviewers = lambda r: r[3] == "reviewer"
    plants = [
        (pick(lambda r: reviewers(r) and r[2] == "internal"), "review-tool", "qa.audit"),
        (pick(lambda r: reviewers(r) and r[2] == "Vendor-Atlas"), "data-warehouse", "query"),
        (pick(lambda r: reviewers(r) and r[2] == "BPO-South"), "data-warehouse", "export"),
        (pick(lambda r: reviewers(r) and r[2] == "BPO-North"), "admin-console", "user.manage"),
    ]
    for r, system, name in plants:
        grants.append([r[0], system, name, f"{r[5]}T10:00", ""])
    # Plant: an account nobody can match to the roster.
    grants.append(["W9999", "review-tool", "label.write", "2026-09-14T09:00", ""])
    # Plant: access granted two weeks before the start date.
    early = pick(lambda r: reviewers(r) and r[2] == "BPO-South", 4)
    s = date.fromisoformat(early[5]) - timedelta(days=14)
    grants.append([early[0], "wiki", "read", f"{s}T09:00", ""])
    _write(out / "access_grants.csv",
           ["worker_id", "system", "entitlement", "granted_at", "revoked_at"], grants)

    # --- QA sample --------------------------------------------------------
    qa = []
    item = 0
    rubber_stamper = pick(lambda r: reviewers(r) and r[2] == "BPO-North", 3)[0]
    for wid, wtype, vendor, role, area, start, end in roster:
        acc = VENDORS[vendor][1] + rng.uniform(-0.04, 0.03)
        for _ in range(rng.randint(25, 45)):
            item += 1
            gold = rng.choices(LABELS, GOLD_MIX)[0]
            if wid == rubber_stamper:
                label = "allow"
            elif rng.random() < acc:
                label = gold
            else:
                label = rng.choice([x for x in LABELS if x != gold])
            qa.append([f"Q{item:06d}", wid, label, gold])
    _write(out / "qa_samples.csv", ["item_id", "worker_id", "label", "gold_label"], qa)

    # --- demand (12 weeks) -----------------------------------------------
    demand = []
    base = {"cyber_abuse": 3800, "fraud_spam": 7500, "hate_harassment": 5200}
    aht = {"cyber_abuse": 6.5, "fraud_spam": 2.5, "hate_harassment": 4.0}
    for area in HARM_AREAS:
        for wk in range(12):
            growth = 1 + 0.04 * wk          # steady growth
            if area == "cyber_abuse" and wk >= 6:
                growth *= 1.35              # a launch drives a step change
            vol = int(base[area] * growth * rng.uniform(0.95, 1.05))
            demand.append([wk, area, vol, aht[area]])
    _write(out / "demand.csv", ["week", "harm_area", "volume", "aht_minutes"], demand)

    # --- vendor commitments ----------------------------------------------
    commitments = [
        ["Vendor-Atlas", "cyber_abuse", 4, "2026-06-01"],
        ["BPO-North", "fraud_spam", 6, "2026-05-15"],
        ["BPO-South", "hate_harassment", 12, "2026-11-01"],
        ["BPO-South", "cyber_abuse", 8, "2026-10-01"],
        ["BPO-North", "cyber_abuse", 14, "2027-01-15"],  # not due yet
    ]
    _write(out / "commitments.csv", ["vendor", "harm_area", "headcount", "due_date"], commitments)

    (out / "policy.json").write_text(json.dumps(POLICY, indent=2) + "\n")
    (out / "capacity.json").write_text(json.dumps(CAPACITY, indent=2) + "\n")
