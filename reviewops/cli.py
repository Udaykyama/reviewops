"""Command line entry point.

    python -m reviewops sample  --out sample_data
    python -m reviewops capacity --data sample_data [--area cyber_abuse]
    python -m reviewops access   --data sample_data
    python -m reviewops quality  --data sample_data [--by vendor]
    python -m reviewops report   --data sample_data --out report.md

Each command prints Markdown so the output can be pasted into a doc or ticket.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from . import io
from .access_review import review_access
from .capacity import CapacityConfig, build_plan
from .quality import confusion, score
from .sample import AS_OF, generate
from .vendor import scorecard


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def _num(x: float | None, fmt: str = ".2f") -> str:
    return "n/a" if x is None else format(x, fmt)


class Data:
    def __init__(self, d: Path):
        self.roster = io.load_roster(d / "roster.csv")
        self.grants = io.load_grants(d / "access_grants.csv")
        self.qa = io.load_qa(d / "qa_samples.csv")
        self.demand = io.load_demand(d / "demand.csv")
        self.commitments = io.load_commitments(d / "commitments.csv")
        self.policy = io.load_json(d / "policy.json")
        self.capacity = CapacityConfig.from_dict(io.load_json(d / "capacity.json"))


def capacity_md(data: Data, as_of: date, areas: list[str]) -> str:
    cfg = data.capacity
    out = ["## Capacity plan", "",
           f"Productive hours per FTE per week: {cfg.productive_hours:.1f} "
           f"({cfg.hours_per_week:g}h x {1-cfg.shrinkage:.0%} after shrinkage x "
           f"{cfg.occupancy:.0%} occupancy). Lead time {cfg.lead_time_weeks} weeks, "
           f"ramp {cfg.ramp}, attrition {cfg.weekly_attrition:.1%}/week.", ""]
    for area in areas:
        plan = build_plan(data.demand, data.roster, area, as_of, cfg)
        out += [f"### {area}", "",
                "| Week | Required FTE | Effective FTE | Headcount | Gap | Hires starting |",
                "|---:|---:|---:|---:|---:|---:|"]
        for w in plan.weeks:
            out.append(f"| {w.week} | {w.required_fte:.1f} | {w.effective_fte:.1f} | "
                       f"{w.headcount:.1f} | {w.gap:+.1f} | {w.hires_starting or ''} |")
        early = plan.uncontrollable_gap_weeks()
        out += ["", f"Total hires: **{plan.total_hires}**."]
        if early:
            worst = max(early, key=lambda w: w.gap)
            out.append(f"Weeks {early[0].week}-{early[-1].week} are short (worst: week "
                       f"{worst.week}, {worst.gap:.1f} FTE) before any new hire can be "
                       f"fully ramped (week {plan.first_controllable_week}). Cover with "
                       f"overtime, a vendor surge, or queue prioritisation.")
        out.append("")
    return "\n".join(out)


def access_md(data: Data, as_of: date) -> str:
    rep = review_access(data.roster, data.grants, data.policy, as_of)
    out = ["## Access review", "",
           f"As of {as_of}. Findings: {rep.count('critical')} critical, "
           f"{rep.count('high')} high, {rep.count('medium')} medium, "
           f"{rep.count('info')} info.", "",
           f"Offboarded workers: {rep.offboarded_workers}; access fully revoked within "
           f"SLA ({data.policy.get('revocation_sla_hours', 24)}h): "
           f"{rep.revoked_within_sla} ({_pct(rep.sla_attainment)}). "
           f"Median time to revoke after last day: "
           f"{_num(rep.median_hours_to_revoke, '.1f')}h.", "",
           "| Severity | Finding | Worker | Vendor | Entitlement | Detail |",
           "|---|---|---|---|---|---|"]
    for f in rep.findings:
        out.append(f"| {f.severity} | {f.kind} | {f.worker_id} | {f.vendor} | "
                   f"`{f.entitlement}` | {f.detail} |")
    return "\n".join(out) + "\n"


def quality_md(data: Data, by: str) -> str:
    rows = score(data.qa, data.roster, by)
    out = [f"## Reviewer quality by {by}", "",
           "Target accuracy 90%. A group is flagged only when the top of its 95% "
           "confidence interval is under target; groups under 20 samples are never "
           "flagged. Kappa under 0.40 is flagged as low agreement.", "",
           "| Group | Samples | Accuracy | 95% CI | Kappa | Flag |",
           "|---|---:|---:|---:|---:|---|"]
    for r in rows:
        if by == "worker" and not r.flagged:
            continue
        flags = [f for f, on in (("below target", r.below_target),
                                 ("low kappa", r.low_agreement)) if on]
        out.append(f"| {r.group} | {r.n} | {r.accuracy:.1%} | "
                   f"{r.ci_low:.0%}-{r.ci_high:.0%} | {_num(r.kappa)} | "
                   f"{', '.join(flags)} |")
    if by == "worker":
        out.append(f"\n({sum(1 for r in rows if not r.flagged)} reviewers with no flag "
                   "not shown.)")
    cm = confusion(data.qa)
    labels = sorted({g for g, _ in cm} | {l for _, l in cm})
    out += ["", "Confusion matrix (rows = gold, columns = reviewer label):", "",
            "| gold \\ label | " + " | ".join(labels) + " |",
            "|---|" + "---:|" * len(labels)]
    for g in labels:
        out.append(f"| {g} | " + " | ".join(str(cm.get((g, l), 0)) for l in labels) + " |")
    return "\n".join(out) + "\n"


def vendor_md(data: Data, as_of: date) -> str:
    rep = review_access(data.roster, data.grants, data.policy, as_of)
    rows = scorecard(data.roster, data.commitments, rep,
                     score(data.qa, data.roster, "vendor"), as_of)
    out = ["## Vendor scorecard", "",
           "| Vendor | Commitments met | Fill rate | Active HC | Attrition | "
           "Open access findings | Accuracy | Kappa |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        out.append(f"| {r.vendor} | {r.commitments_met}/{r.commitments_due} | "
                   f"{_pct(r.fill_rate)} | {r.active_headcount} | {r.attrition_rate:.0%} | "
                   f"{r.access_findings} | {_pct(r.accuracy)} | {_num(r.kappa)} |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="reviewops", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample", help="write a synthetic dataset")
    s.add_argument("--out", type=Path, default=Path("sample_data"))
    s.add_argument("--seed", type=int, default=7)
    for name in ("capacity", "access", "quality", "vendors", "report"):
        c = sub.add_parser(name)
        c.add_argument("--data", type=Path, default=Path("sample_data"))
        c.add_argument("--as-of", type=date.fromisoformat, default=AS_OF)
        if name == "capacity":
            c.add_argument("--area", action="append")
        if name == "quality":
            c.add_argument("--by", choices=["worker", "vendor", "harm_area"], default="vendor")
        if name == "report":
            c.add_argument("--out", type=Path)
    a = p.parse_args(argv)

    if a.cmd == "sample":
        generate(a.out, a.seed)
        print(f"wrote sample data to {a.out}/")
        return 0

    data = Data(a.data)
    areas = sorted({d.harm_area for d in data.demand})
    if a.cmd == "capacity":
        text = capacity_md(data, a.as_of, a.area or areas)
    elif a.cmd == "access":
        text = access_md(data, a.as_of)
    elif a.cmd == "quality":
        text = quality_md(data, a.by)
    elif a.cmd == "vendors":
        text = vendor_md(data, a.as_of)
    else:
        text = "\n".join([
            f"# Review workforce report ({a.as_of})", "",
            vendor_md(data, a.as_of), access_md(data, a.as_of),
            quality_md(data, "vendor"), quality_md(data, "worker"),
            capacity_md(data, a.as_of, areas)])
        if a.out:
            a.out.write_text(text)
            print(f"wrote {a.out}")
            return 0
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
