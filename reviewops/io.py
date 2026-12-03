"""Loading the CSV/JSON inputs into plain dataclasses.

Every input is a flat file so the toolkit can sit on top of whatever the real
system of record exports (an HRIS roster, an IdP entitlement export, a QA tool).
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path


def _date(s: str) -> date | None:
    s = (s or "").strip()
    return date.fromisoformat(s) if s else None


def _dt(s: str) -> datetime | None:
    s = (s or "").strip()
    return datetime.fromisoformat(s) if s else None


@dataclass(frozen=True)
class Worker:
    worker_id: str
    worker_type: str  # fte | contractor | vendor | bpo
    vendor: str       # "internal" for FTEs
    role: str         # e.g. reviewer, senior_reviewer, qa_lead
    harm_area: str
    start_date: date
    end_date: date | None  # None = still active


@dataclass(frozen=True)
class Grant:
    worker_id: str
    system: str
    entitlement: str
    granted_at: datetime
    revoked_at: datetime | None  # None = still active


@dataclass(frozen=True)
class QASample:
    item_id: str
    worker_id: str
    label: str
    gold_label: str


@dataclass(frozen=True)
class DemandWeek:
    week: int
    harm_area: str
    volume: int          # items expected that week
    aht_minutes: float   # average handle time per item


@dataclass(frozen=True)
class Commitment:
    vendor: str
    harm_area: str
    headcount: int
    due_date: date


def _rows(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_roster(path: Path) -> list[Worker]:
    return [
        Worker(r["worker_id"], r["worker_type"], r["vendor"], r["role"],
               r["harm_area"], _date(r["start_date"]), _date(r["end_date"]))
        for r in _rows(path)
    ]


def load_grants(path: Path) -> list[Grant]:
    return [
        Grant(r["worker_id"], r["system"], r["entitlement"],
              _dt(r["granted_at"]), _dt(r["revoked_at"]))
        for r in _rows(path)
    ]


def load_qa(path: Path) -> list[QASample]:
    return [QASample(r["item_id"], r["worker_id"], r["label"], r["gold_label"])
            for r in _rows(path)]


def load_demand(path: Path) -> list[DemandWeek]:
    return [DemandWeek(int(r["week"]), r["harm_area"], int(r["volume"]),
                       float(r["aht_minutes"])) for r in _rows(path)]


def load_commitments(path: Path) -> list[Commitment]:
    return [Commitment(r["vendor"], r["harm_area"], int(r["headcount"]),
                       _date(r["due_date"])) for r in _rows(path)]


def load_json(path: Path) -> dict:
    with open(path) as f:
        return json.load(f)
