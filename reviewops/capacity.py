"""Capacity planning: turn review demand into a weekly staffing and hiring plan.

The model is a standard workload model, not a queueing model:

    workload hours  = volume * AHT / 60 * (1 + qa_overlap)
    productive hrs  = hours_per_week * (1 - shrinkage) * occupancy
    required FTE    = workload hours / productive hrs

Headcount is tracked as cohorts by start week so that two real effects show up:

* ramp: a new reviewer is only partly productive for the first few weeks
  (``ramp`` is the productivity fraction for tenure week 0, 1, 2, ...; after
  the list ends they are at 100%).
* attrition: every cohort shrinks by ``weekly_attrition`` each week
  (an expected-value model, so headcount can be fractional).

Hiring is decided greedily. In week ``t`` a hire would start at
``t + lead_time_weeks`` and be fully ramped at ``t + lead_time_weeks +
len(ramp)``. We hire enough people now that projected effective capacity at
that fully-ramped week covers the requirement. Any gap before the first
fully-ramped week cannot be fixed by hiring; the plan reports it so it can be
covered by overtime, a vendor surge, or re-prioritising queues.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

from .io import DemandWeek, Worker


@dataclass
class CapacityConfig:
    hours_per_week: float = 40.0
    shrinkage: float = 0.30          # PTO, training, meetings, wellness breaks
    occupancy: float = 0.85          # share of on-queue time spent handling items
    qa_overlap: float = 0.10         # share of items double-reviewed for QA
    weekly_attrition: float = 0.015  # ~54% annualised; BPO review work is high churn
    lead_time_weeks: int = 3         # request -> vendor sources -> provisioned
    ramp: list[float] = field(default_factory=lambda: [0.25, 0.5, 0.75])

    @classmethod
    def from_dict(cls, d: dict) -> "CapacityConfig":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    @property
    def productive_hours(self) -> float:
        return self.hours_per_week * (1 - self.shrinkage) * self.occupancy

    def productivity(self, tenure_weeks: int) -> float:
        if tenure_weeks < 0:
            return 0.0
        if tenure_weeks < len(self.ramp):
            return self.ramp[tenure_weeks]
        return 1.0


def required_fte(volume: int, aht_minutes: float, cfg: CapacityConfig) -> float:
    workload_hours = volume * aht_minutes / 60 * (1 + cfg.qa_overlap)
    return workload_hours / cfg.productive_hours


@dataclass
class WeekPlan:
    week: int
    required_fte: float
    effective_fte: float
    headcount: float
    hires_starting: int

    @property
    def gap(self) -> float:
        """Positive = understaffed (FTE short), negative = slack."""
        return self.required_fte - self.effective_fte


@dataclass
class Plan:
    harm_area: str
    weeks: list[WeekPlan]
    first_controllable_week: int  # earliest week hiring can fully fix

    @property
    def total_hires(self) -> int:
        return sum(w.hires_starting for w in self.weeks)

    def uncontrollable_gap_weeks(self) -> list[WeekPlan]:
        return [w for w in self.weeks
                if w.week < self.first_controllable_week and w.gap > 0.05]


def starting_cohorts(roster: list[Worker], harm_area: str, as_of: date) -> dict[int, float]:
    """Active reviewers in ``harm_area`` keyed by start week relative to week 0.

    A start week of -10 means they started ten weeks before the plan begins.
    """
    cohorts: dict[int, float] = {}
    for w in roster:
        if w.harm_area != harm_area or w.start_date > as_of:
            continue
        if w.end_date is not None and w.end_date <= as_of:
            continue
        start_week = -((as_of - w.start_date).days // 7)
        cohorts[start_week] = cohorts.get(start_week, 0.0) + 1.0
    return cohorts


def _project(cohorts: dict[int, float], week: int, cfg: CapacityConfig) -> tuple[float, float]:
    """(headcount, effective FTE) at ``week`` given cohorts, applying attrition."""
    head = eff = 0.0
    for start, n in cohorts.items():
        if start > week:
            continue
        # Attrition only applies from the plan start (week 0) onwards; the
        # roster already reflects anyone who left before that.
        weeks_exposed = week - max(start, 0)
        survivors = n * (1 - cfg.weekly_attrition) ** weeks_exposed
        head += survivors
        eff += survivors * cfg.productivity(week - start)
    return head, eff


def build_plan(demand: list[DemandWeek], roster: list[Worker], harm_area: str,
               as_of: date, cfg: CapacityConfig) -> Plan:
    rows = sorted((d for d in demand if d.harm_area == harm_area), key=lambda d: d.week)
    if not rows:
        raise ValueError(f"no demand rows for harm area {harm_area!r}")
    req = {d.week: required_fte(d.volume, d.aht_minutes, cfg) for d in rows}
    last_week = rows[-1].week
    cohorts = starting_cohorts(roster, harm_area, as_of)
    ramp_len = len(cfg.ramp)
    hires: dict[int, int] = {}

    for t in range(rows[0].week, last_week + 1):
        target = t + cfg.lead_time_weeks + ramp_len
        start = t + cfg.lead_time_weeks
        if target > last_week or target not in req:
            continue
        _, eff = _project(cohorts, target, cfg)
        shortfall = req[target] - eff
        if shortfall <= 0:
            continue
        # One hire starting at `start` contributes this much at `target`.
        per_hire = (1 - cfg.weekly_attrition) ** (target - start)
        n = math.ceil(shortfall / per_hire - 1e-9)
        cohorts[start] = cohorts.get(start, 0.0) + n
        hires[start] = hires.get(start, 0) + n

    weeks = []
    for d in rows:
        head, eff = _project(cohorts, d.week, cfg)
        weeks.append(WeekPlan(d.week, req[d.week], eff, head, hires.get(d.week, 0)))
    first_ctrl = rows[0].week + cfg.lead_time_weeks + ramp_len
    return Plan(harm_area, weeks, first_ctrl)
