import math
from datetime import date, datetime

import pytest

from reviewops import io
from reviewops.access_review import review_access
from reviewops.capacity import CapacityConfig, build_plan, required_fte
from reviewops.cli import Data, main
from reviewops.io import DemandWeek, Grant, QASample, Worker
from reviewops.quality import cohen_kappa, score, wilson_interval
from reviewops.sample import AS_OF, generate

D = date.fromisoformat
T = datetime.fromisoformat


# ---------------------------------------------------------------- capacity

def test_required_fte_matches_hand_calculation():
    cfg = CapacityConfig(hours_per_week=40, shrinkage=0.3, occupancy=0.85, qa_overlap=0.10)
    # 1000 items * 6 min = 100h, +10% QA = 110h; 40*0.7*0.85 = 23.8 productive h
    assert required_fte(1000, 6, cfg) == pytest.approx(110 / 23.8)


def test_ramp_productivity():
    cfg = CapacityConfig(ramp=[0.25, 0.5])
    assert [cfg.productivity(t) for t in (-1, 0, 1, 2, 10)] == [0, 0.25, 0.5, 1, 1]


def _flat_demand(area, weeks, volume, aht):
    return [DemandWeek(w, area, volume, aht) for w in range(weeks)]


def test_plan_hires_to_cover_demand_after_lead_time_and_ramp():
    cfg = CapacityConfig(weekly_attrition=0.0, lead_time_weeks=2, ramp=[0.5])
    # Demand needs exactly 10 FTE; nobody on staff.
    vol = math.floor(10 * cfg.productive_hours * 60 / (6 * (1 + cfg.qa_overlap)))
    plan = build_plan(_flat_demand("x", 8, vol, 6), [], "x", D("2026-01-01"), cfg)
    assert plan.first_controllable_week == 3
    assert plan.total_hires == 10
    for w in plan.weeks:
        if w.week >= plan.first_controllable_week:
            assert w.gap <= 0.01
    # Weeks before hires can be productive are reported as uncontrollable.
    assert [w.week for w in plan.uncontrollable_gap_weeks()] == [0, 1, 2]


def test_plan_counts_existing_staff_and_attrition():
    cfg = CapacityConfig(weekly_attrition=0.10, lead_time_weeks=1, ramp=[])
    roster = [Worker(f"w{i}", "bpo", "B", "reviewer", "x", D("2025-01-01"), None)
              for i in range(10)]
    vol = math.floor(10 * cfg.productive_hours * 60 / (6 * (1 + cfg.qa_overlap)))
    plan = build_plan(_flat_demand("x", 6, vol, 6), roster, "x", D("2026-01-01"), cfg)
    assert plan.weeks[0].effective_fte == pytest.approx(10)
    w1 = plan.weeks[1]
    assert w1.headcount - w1.hires_starting == pytest.approx(9)  # 10% attrition
    assert plan.total_hires > 0               # and backfilled
    assert all(w.gap <= 0.01 for w in plan.weeks[1:])


def test_plan_ignores_people_who_already_left():
    cfg = CapacityConfig()
    roster = [Worker("a", "fte", "internal", "reviewer", "x", D("2025-01-01"), D("2025-06-01")),
              Worker("b", "fte", "internal", "reviewer", "x", D("2025-01-01"), None)]
    plan = build_plan(_flat_demand("x", 2, 100, 1), roster, "x", D("2026-01-01"), cfg)
    assert plan.weeks[0].headcount == 1


# ------------------------------------------------------------------ access

POLICY = {
    "revocation_sla_hours": 24,
    "roles": {"reviewer": ["tool:read"]},
    "restricted_by_worker_type": {"bpo": ["dw:export"]},
}


def _w(wid, end=None, wtype="bpo", start="2026-01-05"):
    return Worker(wid, wtype, "B", "reviewer", "x", D(start), D(end) if end else None)


def _kinds(rep):
    return sorted((f.kind, f.worker_id) for f in rep.findings)


def test_access_findings_each_kind():
    roster = [_w("ok"), _w("gone", end="2026-03-01"), _w("late", end="2026-03-01"),
              _w("extra"), _w("restricted"), _w("soon", end="2026-03-12"),
              _w("early", start="2026-03-01")]
    grants = [
        Grant("ok", "tool", "read", T("2026-01-05T09:00"), None),
        Grant("gone", "tool", "read", T("2026-01-05T09:00"), None),
        Grant("late", "tool", "read", T("2026-01-05T09:00"), T("2026-03-04T09:00")),
        Grant("extra", "tool", "admin", T("2026-01-05T09:00"), None),
        Grant("restricted", "dw", "export", T("2026-01-05T09:00"), None),
        Grant("ghost", "tool", "read", T("2026-01-05T09:00"), None),
        Grant("soon", "tool", "read", T("2026-01-05T09:00"), None),
        Grant("early", "tool", "read", T("2026-02-01T09:00"), None),
    ]
    rep = review_access(roster, grants, POLICY, D("2026-03-10"))
    assert _kinds(rep) == [
        ("EARLY_GRANT", "early"),
        ("EXCESS_PRIVILEGE", "extra"),
        ("LATE_REVOCATION", "late"),
        ("ORPHANED_ACCESS", "gone"),
        ("RESTRICTED_FOR_WORKER_TYPE", "restricted"),
        ("UNKNOWN_IDENTITY", "ghost"),
        ("UPCOMING_OFFBOARDING", "soon"),
    ]
    # Sorted most severe first.
    assert rep.findings[0].severity == "critical"
    # Two offboarded people, neither revoked inside 24h.
    assert rep.offboarded_workers == 2 and rep.revoked_within_sla == 0


def test_revocation_within_sla_is_compliant():
    roster = [_w("a", end="2026-03-01")]
    grants = [Grant("a", "tool", "read", T("2026-01-05T09:00"), T("2026-03-02T08:00"))]
    rep = review_access(roster, grants, POLICY, D("2026-03-10"))
    assert rep.findings == []
    assert rep.sla_attainment == 1.0
    assert rep.median_hours_to_revoke == pytest.approx(8, abs=0.01)


def test_one_late_grant_makes_whole_offboarding_late():
    roster = [_w("a", end="2026-03-01")]
    grants = [Grant("a", "tool", "read", T("2026-01-05T09:00"), T("2026-03-02T01:00")),
              Grant("a", "tool", "write", T("2026-01-05T09:00"), T("2026-03-05T01:00"))]
    rep = review_access(roster, grants, POLICY, D("2026-03-10"))
    assert rep.revoked_within_sla == 0


def test_revocation_scheduled_in_future_still_counts_as_active():
    roster = [_w("a", end="2026-03-01")]
    grants = [Grant("a", "tool", "read", T("2026-01-05T09:00"), T("2026-04-01T00:00"))]
    rep = review_access(roster, grants, POLICY, D("2026-03-10"))
    assert _kinds(rep) == [("ORPHANED_ACCESS", "a")]


# ----------------------------------------------------------------- quality

def test_kappa_known_values():
    assert cohen_kappa([("a", "a"), ("b", "b")]) == pytest.approx(1.0)
    # Always answering the majority label: high accuracy, zero kappa.
    pairs = [("allow", "allow")] * 9 + [("allow", "block")]
    assert cohen_kappa(pairs) == pytest.approx(0.0)
    assert cohen_kappa([]) is None
    assert cohen_kappa([("a", "a")] * 5) is None


def test_kappa_textbook_example():
    # 2x2 table: yes/yes 20, yes/no 5, no/yes 10, no/no 15 -> kappa 0.4
    pairs = ([("y", "y")] * 20 + [("y", "n")] * 5 +
             [("n", "y")] * 10 + [("n", "n")] * 15)
    assert cohen_kappa(pairs) == pytest.approx(0.4)


def test_wilson_interval():
    lo, hi = wilson_interval(27, 30)
    assert lo < 0.9 < hi
    assert wilson_interval(0, 0) == (0.0, 1.0)


def test_small_or_noisy_samples_are_not_flagged():
    roster = [_w("r")]
    # 26/30 = 87%: under 90% but the CI still covers 90%, so no flag.
    s = [QASample(str(i), "r", "a" if i < 26 else "b", "a")
         for i in range(30)]
    row = score(s, roster, "worker")[0]
    assert row.accuracy < 0.90 and not row.below_target
    # Five items, all wrong: under min_samples, never flagged.
    s2 = [QASample(str(i), "r", "b", "a") for i in range(5)]
    assert not score(s2, roster, "worker")[0].flagged


# ------------------------------------------------- end to end on sample data

@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    d = tmp_path_factory.mktemp("data")
    generate(d)
    return d


def test_sample_data_planted_issues_are_found(sample):
    data = Data(sample)
    rep = review_access(data.roster, data.grants, data.policy, AS_OF)
    kinds = {f.kind for f in rep.findings}
    assert kinds >= {"ORPHANED_ACCESS", "LATE_REVOCATION", "EXCESS_PRIVILEGE",
                     "RESTRICTED_FOR_WORKER_TYPE", "UNKNOWN_IDENTITY", "EARLY_GRANT",
                     "UPCOMING_OFFBOARDING"}
    assert len({f.worker_id for f in rep.findings if f.kind == "ORPHANED_ACCESS"}) == 3

    vendors = {r.group: r for r in score(data.qa, data.roster, "vendor")}
    assert vendors["BPO-South"].below_target
    assert not vendors["BPO-North"].below_target

    workers = score(data.qa, data.roster, "worker")
    stamper = [r for r in workers if r.kappa == 0.0]
    assert len(stamper) == 1 and stamper[0].low_agreement


def test_cli_report_runs(sample, tmp_path, capsys):
    out = tmp_path / "report.md"
    assert main(["report", "--data", str(sample), "--out", str(out)]) == 0
    text = out.read_text()
    for heading in ("Vendor scorecard", "Access review", "Reviewer quality",
                    "Capacity plan"):
        assert heading in text


def test_loaders_roundtrip(sample):
    assert len(io.load_roster(sample / "roster.csv")) == 84
    assert all(isinstance(g.granted_at, datetime)
               for g in io.load_grants(sample / "access_grants.csv"))
