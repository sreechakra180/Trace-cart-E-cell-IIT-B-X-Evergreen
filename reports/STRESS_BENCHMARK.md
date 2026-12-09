# TraceCart stress benchmark (simulated)

**3000 simulated shopping sessions, 11492 items, seed 7.** Mix: {'honest': 2541, 'theft': 298, 'swap': 161}. SIMULATED — controlled comparison, not a field result.

Every system sees exactly the same sessions. Reproduce with `python -m tracecart.eval.stress --sessions 3000 --seed 7`.

## Headline

| System | Honest shoppers wrongly stopped | Unscanned items flagged | Barcode swaps flagged | Abstain rate |
|---|---|---|---|---|
| Naive timestamp window 5 s | 42.9% (1090/2541; 95% CI 41.0-44.8%) | 97.8% (573/586; 95% CI 96.2-98.7%) | 17.4% (28/161; 95% CI 12.3-24.0%) | 0.0% (0/11492; 95% CI 0.0-0.0%) |
| Timestamp window 10 s | 29.0% (738/2541; 95% CI 27.3-30.8%) | 93.0% (545/586; 95% CI 90.6-94.8%) | 12.4% (20/161; 95% CI 8.2-18.4%) | 0.0% (0/11492; 95% CI 0.0-0.0%) |
| Server-arrival time 10 s | 40.8% (1037/2541; 95% CI 38.9-42.7%) | 93.7% (549/586; 95% CI 91.4-95.4%) | 10.6% (17/161; 95% CI 6.7-16.3%) | 0.0% (0/11492; 95% CI 0.0-0.0%) |
| TraceCart v1 (before tonight) | 24.4% (621/2541; 95% CI 22.8-26.1%) | 81.7% (479/586; 95% CI 78.4-84.7%) | 72.0% (116/161; 95% CI 64.7-78.4%) | 9.6% (1107/11492; 95% CI 9.1-10.2%) |
| TraceCart v1 + ClockSync | 7.6% (192/2541; 95% CI 6.6-8.6%) | 80.7% (473/586; 95% CI 77.3-83.7%) | 69.6% (112/161; 95% CI 62.1-76.1%) | 6.7% (766/11492; 95% CI 6.2-7.1%) |
| TraceCart v2 (ClockSync + session-close) | 0.7% (19/2541; 95% CI 0.5-1.2%) | 86.0% (504/586; 95% CI 83.0-88.6%) | 70.2% (113/161; 95% CI 62.7-76.7%) | 4.4% (502/11492; 95% CI 4.0-4.8%) |

## Honest shoppers wrongly stopped, by phone clock skew

| Skew | Naive timestamp window 5 s | Timestamp window 10 s | Server-arrival time 10 s | TraceCart v1 (before tonight) | TraceCart v1 + ClockSync | TraceCart v2 (ClockSync + session-close) |
|---|---|---|---|---|---|---|
| |skew| < 2 s | 22.8% (n=1830) | 9.8% (n=1830) | 40.7% (n=1830) | 7.9% (n=1830) | 6.7% (n=1830) | 0.3% (n=1830) |
| 2-12 s | 89.2% (n=362) | 57.7% (n=362) | 38.7% (n=362) | 37.6% (n=362) | 9.7% (n=362) | 2.2% (n=362) |
| 12-180 s | 100.0% (n=195) | 100.0% (n=195) | 50.8% (n=195) | 98.5% (n=195) | 12.8% (n=195) | 2.6% (n=195) |
| 3-60 min | 100.0% (n=77) | 100.0% (n=77) | 37.7% (n=77) | 96.1% (n=77) | 7.8% (n=77) | 0.0% (n=77) |
| timezone (5.5 h) | 100.0% (n=77) | 100.0% (n=77) | 32.5% (n=77) | 97.4% (n=77) | 5.2% (n=77) | 1.3% (n=77) |

## Skew sweep (250 sessions per point, 80% honest / 20% theft)

| Skew (s) | Naive timestamp window 5 s: stopped / caught | Timestamp window 10 s: stopped / caught | Server-arrival time 10 s: stopped / caught | TraceCart v1 (before tonight): stopped / caught | TraceCart v1 + ClockSync: stopped / caught | TraceCart v2 (ClockSync + session-close): stopped / caught |
|---|---|---|---|---|---|---|
| 0 | 16.0% / 98.0% | 10.0% / 90.0% | 42.5% / 92.0% | 6.5% / 84.0% | 6.0% / 80.0% | 1.0% / 86.0% |
| 2 | 58.5% / 96.0% | 9.5% / 92.0% | 38.0% / 94.0% | 7.0% / 74.0% | 5.0% / 76.0% | 1.0% / 88.0% |
| 5 | 88.0% / 100.0% | 21.5% / 94.0% | 35.5% / 100.0% | 3.5% / 90.0% | 3.0% / 90.0% | 1.5% / 96.0% |
| 10 | 100.0% / 92.0% | 85.5% / 90.0% | 35.0% / 98.0% | 67.5% / 84.0% | 5.5% / 80.0% | 0.5% / 90.0% |
| 15 | 99.5% / 90.0% | 99.0% / 76.0% | 42.0% / 94.0% | 89.5% / 84.0% | 8.5% / 90.0% | 2.0% / 88.0% |
| 20 | 100.0% / 92.0% | 100.0% / 90.0% | 43.0% / 98.0% | 97.5% / 78.0% | 11.5% / 80.0% | 2.5% / 82.0% |
| 30 | 100.0% / 88.0% | 100.0% / 86.0% | 30.0% / 94.0% | 96.0% / 84.0% | 12.0% / 92.0% | 1.5% / 92.0% |
| 60 | 100.0% / 100.0% | 100.0% / 100.0% | 40.0% / 98.0% | 97.5% / 90.0% | 10.0% / 86.0% | 0.5% / 86.0% |
| 120 | 100.0% / 100.0% | 100.0% / 100.0% | 40.0% / 100.0% | 97.5% / 94.0% | 9.0% / 88.0% | 1.0% / 86.0% |
| 600 | 100.0% / 100.0% | 100.0% / 100.0% | 43.0% / 94.0% | 97.5% / 94.0% | 7.5% / 80.0% | 0.5% / 82.0% |
| 3600 | 100.0% / 100.0% | 100.0% / 100.0% | 40.5% / 98.0% | 99.5% / 96.0% | 14.5% / 90.0% | 1.5% / 92.0% |
| 19800 | 100.0% / 100.0% | 100.0% / 100.0% | 34.0% / 94.0% | 96.5% / 84.0% | 9.0% / 74.0% | 2.0% / 76.0% |

## Loss value flagged (INR)

- Naive timestamp window 5 s: ₹96,865 of ₹136,130
- Timestamp window 10 s: ₹89,165 of ₹136,130
- Server-arrival time 10 s: ₹89,685 of ₹136,130
- TraceCart v1 (before tonight): ₹103,580 of ₹136,130
- TraceCart v1 + ClockSync: ₹99,435 of ₹136,130
- TraceCart v2 (ClockSync + session-close): ₹105,475 of ₹136,130

## Assumptions

- **basket_size**: 1-10 items, weighted towards 2-4
- **item_spacing_s**: U(5, 25) between picks; bagging U(1, 4) s after pick
- **honest_scan_lag_s**: U(-5, +5) around bagging; 4% scan late U(8, 14) s
- **session_mix**: 85% honest, 10% theft (each item unscanned p=0.5, >=1), 5% barcode swap
- **degraded_evidence**: 12% of items: low light, crowding, blur or short track
- **ingest_delay_s**: 80% U(0.2, 2); 15% U(2, 15); 5% offline burst U(15, 120)
- **phone_clock_skew_s**: 72% N(0, 0.4); 14% +/-U(2, 12); 8% +/-U(12, 180); 3% +/-U(180, 3600); 3% timezone-naive phone (+/-19800 s, IST read as UTC). This mixture is an assumption; the skew sweep reports every system at fixed skews instead.
- **clocks**: camera and server are NTP-synced; only the customer's phone clock is skewed
