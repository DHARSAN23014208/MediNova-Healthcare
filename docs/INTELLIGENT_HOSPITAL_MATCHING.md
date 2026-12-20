# Intelligent Hospital & Specialty Matching

Implemented in `utils/appointment_scheduler.py` (`rank_hospitals_explainable`) and exposed via `POST /api/hospitals/match`.

## Scoring Criteria (Max 100 Points — Strictly Real Data)
| Factor | Points | Source |
|---|---|---|
| Specialty alignment | `+50` | Matches `specialty_label`, `specialties`, `facility_type`, or name |
| Verified directory flag | `+20` | Only when `verified=True` or `verification_status='verified'` |
| Distance proximity | `0–25` | Scaled from real `distance_km` (0 km = 25 pts, ≥50 km = 0 pts) |
| Contact completeness | `+5` | Real phone or website listed |

Never fabricates ratings, prices, doctor counts, or live slots. Every returned entry includes `match_reasons` and a clinical disclaimer stating ranking does not replace a clinician referral.
