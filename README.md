# reviewops

Workforce lifecycle tooling for a human review (trust & safety) team that is staffed by a mix of full-time employees, contractors, vendors and BPO partners.

It answers the four questions a review-workforce program manager gets asked every week:

| Question | Command | What it does |
|---|---|---|
| Do we have enough reviewers for the next quarter, and when do we need to hire? | `capacity` | Turns weekly volume and handle time into required FTE, then simulates headcount with ramp, attrition and hiring lead time to produce a weekly hiring plan. |
| Does anyone have access they shouldn't? | `access` | Reconciles the roster against an entitlement export using a least-privilege role policy. Finds orphaned accounts, late revocations, excess privilege, restricted entitlements, unknown identities, and upcoming offboardings. |
| Are reviewers and vendors making the right calls? | `quality` | Scores decisions against gold labels: accuracy with a 95% confidence interval, Cohen's kappa, and a confusion matrix. |
| Are vendors keeping their commitments? | `vendors` | One scorecard row per vendor/BPO: onboarding commitments met, attrition, open access findings, and quality. |

`report` runs all four and writes one Markdown file. See [`sample_report.md`](sample_report.md) for the output on the bundled synthetic data.

Pure Python standard library, no dependencies. All inputs are flat CSV/JSON files so it can sit on top of whatever the real systems export (HRIS roster, IdP/Okta group export, QA tool).

## Quick start

```bash
python -m reviewops sample --out sample_data   # synthetic dataset (all fake)
python -m reviewops report --out sample_report.md
python -m reviewops access                     # just one section
python -m reviewops quality --by worker
python -m reviewops capacity --area cyber_abuse
pip install pytest && python -m pytest         # 16 tests
```

## Inputs

| File | Columns | Real-world source |
|---|---|---|
| `roster.csv` | worker_id, worker_type (fte/contractor/vendor/bpo), vendor, role, harm_area, start_date, end_date | HRIS / contingent-workforce system |
| `access_grants.csv` | worker_id, system, entitlement, granted_at, revoked_at | IdP group membership + app audit logs |
| `policy.json` | revocation SLA, allowed entitlements per role, entitlements banned per worker type | Security / IT access policy |
| `qa_samples.csv` | item_id, worker_id, label, gold_label | QA audit tool |
| `demand.csv` | week, harm_area, volume, aht_minutes | Queue forecast |
| `commitments.csv` | vendor, harm_area, headcount, due_date | Vendor SOW / business review notes |
| `capacity.json` | hours, shrinkage, occupancy, QA overlap, attrition, lead time, ramp | Workforce-management assumptions |

## How it works

### Capacity plan (`reviewops/capacity.py`)

The core formula is a standard workload model:

```
workload hours = volume x AHT / 60 x (1 + QA overlap)
productive hrs = 40 x (1 - shrinkage) x occupancy      # 40 x 0.70 x 0.85 = 23.8 h
required FTE   = workload hours / productive hours
```

Headcount is tracked as **cohorts by start week**, which makes two real effects visible:

- **Ramp.** A new reviewer is 25%, 50%, then 75% productive in their first three weeks.
- **Attrition.** Every cohort loses 1.5% a week (about 54% a year, which is normal for outsourced review work).

Hiring is greedy: in week *t*, a hire would start at *t + lead time* and be fully productive *len(ramp)* weeks later. The planner hires enough people now that projected capacity at that fully-ramped week covers demand. Gaps **before** that week can't be fixed by hiring, so the report calls them out separately and suggests overtime, a vendor surge, or re-prioritising queues. That distinction is the main thing the model is for: it tells you how far ahead you have to open requests to vendors.

On the sample data, a launch increases cyber-abuse volume 35% in week 6. The plan opens 12 hires to start in week 3 so they are ramped by week 6, and calls for 28 hires across three harm areas over 12 weeks.

Limits: it's a workload model, not an Erlang/queueing model, so it doesn't reason about service-level response times within a day. Attrition is an expected value (fractional headcount), not a simulation of individuals.

### Access review (`reviewops/access_review.py`)

For every grant, it looks up the worker on the roster and checks:

| Finding | Severity | Rule |
|---|---|---|
| `UNKNOWN_IDENTITY` | critical | Active access for an ID not on the roster |
| `ORPHANED_ACCESS` | critical | Worker's last day has passed, access still active |
| `RESTRICTED_FOR_WORKER_TYPE` | critical | e.g. a BPO reviewer with data export |
| `EXCESS_PRIVILEGE` | high | Entitlement not in the role's least-privilege set |
| `LATE_REVOCATION` | high | Revoked more than the SLA (24h) after end of last day |
| `EARLY_GRANT` | medium | Granted more than 3 days before the start date |
| `UPCOMING_OFFBOARDING` | info | Leaving within 7 days and still holds access: the prep list |

It also reports **revocation SLA attainment**: the share of offboarded workers whose *every* grant was gone within the SLA. One late grant makes the whole offboarding late, because that is how an auditor would count it. A revocation dated in the future counts as still active.

### Reviewer quality (`reviewops/quality.py`)

- **Accuracy** against gold labels, with a **Wilson 95% confidence interval**. A reviewer is flagged only when the *top* of the interval is under the 90% target. With about 30 QA items per person, a reviewer at 87% is often just unlucky, and flagging them would be unfair. On the sample data, a plain "under 90%" rule flags 45 of 84 reviewers; the confidence-interval rule flags 5.
- **Cohen's kappa**, agreement corrected for chance. With 80% of items being "allow", a reviewer who always says "allow" scores about 80% accuracy and **kappa 0**. The sample data plants one such reviewer (W0038: 83% accuracy, kappa 0.00) and the kappa floor catches them while accuracy alone would not.
- **Confusion matrix**, to tell missed violations (under-enforcement) apart from over-enforcement.

These are the same metrics used to evaluate a classifier or an LLM grader against a gold set; here the "model" being evaluated is a person, a vendor, or a harm area.

### Vendor scorecard (`reviewops/vendor.py`)

Combines the other three into one row per partner for a business review. Commitment headcount is cumulative per vendor and harm area ("10 by March, 20 by May" means 10 more), and only commitments already due are scored.

## Sample results (synthetic data, seed 7, as of 2026-12-01)

- 84 reviewers across 4 sources (internal, 1 contractor firm, 2 BPOs) and 3 harm areas.
- Access review: 12 critical, 4 high, 1 medium, 2 info findings. All 7 planted issue types found. Revocation SLA attainment 69% (11 of 16 offboardings), median time to revoke 4h.
- Quality: BPO-South flagged at 85.0% accuracy (95% CI 82-87%, kappa 0.63); 8 of 84 reviewers flagged (5 below target, 3 low kappa).
- Capacity: 28 hires over 12 weeks; the cyber-abuse launch needs hires starting 3 weeks ahead.

## Project layout

```
reviewops/
  io.py            CSV/JSON loaders and dataclasses
  capacity.py      workload model, cohorts, hiring plan
  access_review.py roster vs entitlements vs policy
  quality.py       accuracy, Wilson CI, Cohen's kappa, confusion matrix
  vendor.py        vendor scorecard
  sample.py        seeded synthetic data with planted problems
  cli.py           Markdown output for each command
tests/             16 pytest tests: hand-computed values plus end-to-end checks on sample data
```

All data in this repo is synthetic.
