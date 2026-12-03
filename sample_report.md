# Review workforce report (2026-12-01)

## Vendor scorecard

| Vendor | Commitments met | Fill rate | Active HC | Attrition | Open access findings | Accuracy | Kappa |
|---|---:|---:|---:|---:|---:|---:|---:|
| BPO-North | 1/1 | 100% | 22 | 19% | 2 | 91% | 0.75 |
| BPO-South | 1/2 | 88% | 20 | 26% | 2 | 85% | 0.63 |
| Vendor-Atlas | 0/1 | 75% | 17 | 6% | 1 | 92% | 0.81 |

## Access review

As of 2026-12-01. Findings: 12 critical, 4 high, 1 medium, 2 info.

Offboarded workers: 16; access fully revoked within SLA (24h): 11 (69%). Median time to revoke after last day: 4.0h.

| Severity | Finding | Worker | Vendor | Entitlement | Detail |
|---|---|---|---|---|---|
| critical | ORPHANED_ACCESS | W0007 | internal | `review-tool:queue.read` | worker ended 2026-05-20 (195d ago) but access is still active |
| critical | ORPHANED_ACCESS | W0007 | internal | `review-tool:label.write` | worker ended 2026-05-20 (195d ago) but access is still active |
| critical | ORPHANED_ACCESS | W0007 | internal | `review-tool:escalate` | worker ended 2026-05-20 (195d ago) but access is still active |
| critical | ORPHANED_ACCESS | W0009 | internal | `review-tool:queue.read` | worker ended 2026-06-05 (179d ago) but access is still active |
| critical | ORPHANED_ACCESS | W0009 | internal | `review-tool:label.write` | worker ended 2026-06-05 (179d ago) but access is still active |
| critical | ORPHANED_ACCESS | W0009 | internal | `review-tool:escalate` | worker ended 2026-06-05 (179d ago) but access is still active |
| critical | ORPHANED_ACCESS | W0009 | internal | `review-tool:qa.audit` | worker ended 2026-06-05 (179d ago) but access is still active |
| critical | ORPHANED_ACCESS | W0012 | internal | `review-tool:queue.read` | worker ended 2026-07-03 (151d ago) but access is still active |
| critical | ORPHANED_ACCESS | W0012 | internal | `review-tool:label.write` | worker ended 2026-07-03 (151d ago) but access is still active |
| critical | RESTRICTED_FOR_WORKER_TYPE | W0034 | BPO-North | `admin-console:user.manage` | bpo workers may never hold this entitlement |
| critical | RESTRICTED_FOR_WORKER_TYPE | W0062 | BPO-South | `data-warehouse:export` | bpo workers may never hold this entitlement |
| critical | UNKNOWN_IDENTITY | W9999 | ? | `review-tool:label.write` | active access for an ID that is not on the roster |
| high | EXCESS_PRIVILEGE | W0004 | internal | `review-tool:qa.audit` | not in the least-privilege set for role 'reviewer' |
| high | EXCESS_PRIVILEGE | W0016 | Vendor-Atlas | `data-warehouse:query` | not in the least-privilege set for role 'reviewer' |
| high | LATE_REVOCATION | W0032 | BPO-North | `review-tool:escalate` | revoked 63h after last day (SLA 24h) |
| high | LATE_REVOCATION | W0061 | BPO-South | `wiki:read` | revoked 63h after last day (SLA 24h) |
| medium | EARLY_GRANT | W0070 | BPO-South | `wiki:read` | granted 2025-11-20, start date 2025-12-04 |
| info | UPCOMING_OFFBOARDING | W0006 | internal | `*` | last day 2026-12-04; schedule revocation |
| info | UPCOMING_OFFBOARDING | W0041 | BPO-North | `*` | last day 2026-12-07; schedule revocation |

## Reviewer quality by vendor

Target accuracy 90%. A group is flagged only when the top of its 95% confidence interval is under target; groups under 20 samples are never flagged. Kappa under 0.40 is flagged as low agreement.

| Group | Samples | Accuracy | 95% CI | Kappa | Flag |
|---|---:|---:|---:|---:|---|
| BPO-North | 877 | 90.5% | 88%-92% | 0.75 |  |
| BPO-South | 898 | 85.0% | 82%-87% | 0.63 | below target |
| Vendor-Atlas | 625 | 92.3% | 90%-94% | 0.81 |  |
| internal | 416 | 92.3% | 89%-94% | 0.77 |  |

Confusion matrix (rows = gold, columns = reviewer label):

| gold \ label | allow | escalate | violating |
|---|---:|---:|---:|
| allow | 2023 | 114 | 121 |
| escalate | 12 | 130 | 5 |
| violating | 24 | 22 | 365 |

## Reviewer quality by worker

Target accuracy 90%. A group is flagged only when the top of its 95% confidence interval is under target; groups under 20 samples are never flagged. Kappa under 0.40 is flagged as low agreement.

| Group | Samples | Accuracy | 95% CI | Kappa | Flag |
|---|---:|---:|---:|---:|---|
| W0038 | 36 | 83.3% | 68%-92% | 0.00 | low kappa |
| W0059 | 38 | 86.8% | 73%-94% | 0.24 | low kappa |
| W0060 | 42 | 78.6% | 64%-88% | 0.60 | below target |
| W0061 | 35 | 77.1% | 61%-88% | 0.54 | below target |
| W0064 | 25 | 76.0% | 57%-89% | 0.53 | below target |
| W0067 | 25 | 76.0% | 57%-89% | 0.47 | below target |
| W0081 | 37 | 75.7% | 60%-87% | 0.53 | below target |
| W0083 | 25 | 84.0% | 65%-94% | 0.31 | low kappa |

(76 reviewers with no flag not shown.)

Confusion matrix (rows = gold, columns = reviewer label):

| gold \ label | allow | escalate | violating |
|---|---:|---:|---:|
| allow | 2023 | 114 | 121 |
| escalate | 12 | 130 | 5 |
| violating | 24 | 22 | 365 |

## Capacity plan

Productive hours per FTE per week: 23.8 (40h x 70% after shrinkage x 85% occupancy). Lead time 3 weeks, ramp [0.25, 0.5, 0.75], attrition 1.5%/week.

### cyber_abuse

| Week | Required FTE | Effective FTE | Headcount | Gap | Hires starting |
|---:|---:|---:|---:|---:|---:|
| 0 | 19.3 | 23.0 | 23.0 | -3.7 |  |
| 1 | 19.6 | 22.7 | 22.7 | -3.1 |  |
| 2 | 20.7 | 22.3 | 22.3 | -1.6 |  |
| 3 | 20.6 | 25.0 | 34.0 | -4.3 | 12 |
| 4 | 23.1 | 28.1 | 35.5 | -4.9 | 2 |
| 5 | 23.2 | 31.0 | 34.9 | -7.8 |  |
| 6 | 31.9 | 34.4 | 36.4 | -2.5 | 2 |
| 7 | 33.3 | 35.1 | 36.9 | -1.8 | 1 |
| 8 | 32.5 | 36.3 | 40.3 | -3.8 | 4 |
| 9 | 34.4 | 37.5 | 39.7 | -3.1 |  |
| 10 | 35.0 | 38.1 | 39.1 | -3.2 |  |
| 11 | 38.3 | 38.5 | 38.5 | -0.3 |  |

Total hires: **21**.

### fraud_spam

| Week | Required FTE | Effective FTE | Headcount | Gap | Hires starting |
|---:|---:|---:|---:|---:|---:|
| 0 | 13.7 | 23.0 | 23.0 | -9.3 |  |
| 1 | 14.9 | 22.7 | 22.7 | -7.7 |  |
| 2 | 16.2 | 22.3 | 22.3 | -6.1 |  |
| 3 | 16.6 | 22.0 | 22.0 | -5.3 |  |
| 4 | 17.1 | 21.7 | 21.7 | -4.5 |  |
| 5 | 17.0 | 21.3 | 21.3 | -4.3 |  |
| 6 | 17.4 | 21.3 | 22.0 | -3.8 | 1 |
| 7 | 18.9 | 21.2 | 21.7 | -2.3 |  |
| 8 | 18.7 | 21.4 | 22.4 | -2.7 | 1 |
| 9 | 20.1 | 21.5 | 22.0 | -1.4 |  |
| 10 | 19.9 | 21.4 | 21.7 | -1.5 |  |
| 11 | 21.3 | 21.4 | 21.4 | -0.0 |  |

Total hires: **2**.

### hate_harassment

| Week | Required FTE | Effective FTE | Headcount | Gap | Hires starting |
|---:|---:|---:|---:|---:|---:|
| 0 | 16.1 | 22.0 | 22.0 | -5.9 |  |
| 1 | 17.2 | 21.7 | 21.7 | -4.5 |  |
| 2 | 18.1 | 21.3 | 21.3 | -3.2 |  |
| 3 | 17.7 | 21.3 | 22.0 | -3.5 | 1 |
| 4 | 19.5 | 21.2 | 21.7 | -1.7 |  |
| 5 | 18.3 | 21.4 | 22.4 | -3.1 | 1 |
| 6 | 20.6 | 21.8 | 23.0 | -1.2 | 1 |
| 7 | 19.5 | 22.5 | 24.7 | -2.9 | 2 |
| 8 | 21.2 | 23.1 | 24.3 | -1.8 |  |
| 9 | 21.5 | 23.5 | 24.0 | -1.9 |  |
| 10 | 23.0 | 23.6 | 23.6 | -0.6 |  |
| 11 | 22.6 | 23.2 | 23.2 | -0.6 |  |

Total hires: **5**.
