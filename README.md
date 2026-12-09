# TraceCart — Mobile Scan & Go Reconciliation Engine

[![CI](https://github.com/Team-Samanvaya/tracecart/actions/workflows/ci.yml/badge.svg)](https://github.com/Team-Samanvaya/tracecart/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Architecture: Audit-First](https://img.shields.io/badge/architecture-audit--first-emerald.svg)](ARCHITECTURE.md)

**Team Samanvaya | E-Cell IIT Bombay × Everseen Retail Loss Prevention Challenge**  
*Submission Deadline: 18 October 2026, 12:00 PM IST*

---

## 1. Executive Summary

Mobile Scan & Go shopping reduces customer checkout friction but introduces acute retail loss exposure through unscanned items, barcode swaps, scanning latency, and operational confusion. Existing computer vision solutions frequently fail in deployment because they either make high-confidence false accusations based on noisy visual tracking or blindly trust POS transaction streams.

**TraceCart** reframes retail loss prevention as an **evidence-gated, constrained bipartite matching problem** between physical visual transfer events (detected item pickups and basket transfers) and transaction barcode scans.

### Core Architectural Pillars
1. **Three-State Decision Policy (`MATCHED`, `REVIEW`, `ABSTAIN`)**:
   - **`MATCHED`**: Item physical transfer matches a valid barcode scan within spatial and temporal tolerance ($R10$).
   - **`REVIEW`**: Strong evidence of an unscanned transfer ($R20$) or barcode-swap class conflict ($R12$). Recommended for gentle customer prompts or attendant check.
   - **`ABSTAIN`**: Evidence is degraded by occlusion, severe multi-person tracking overlap, camera drops, or missing feed timestamps ($R30-R35$). **TraceCart explicitly avoids false interventions when evidence is ambiguous.**
2. **Gated Min-Cost Hungarian Matching**:
   - Formulates pairing as a bipartite matching over cost $C_{ij} = w_t \cdot (\Delta t)^2 + w_{sku} \cdot d_{sku} + w_z \cdot d_z$, with hard candidate gating ($\theta_{gate}$) and ambiguity margin enforcement ($\theta_{margin}$).
3. **Cryptographically Sealed Evidence Packets**:
   - Every decision produces an immutable JSON packet containing candidate cost breakdowns, timing watermarks, sensor quality metrics, and a SHA-256 configuration hash for forensic verification.
4. **Truth-in-Engineering Baseline**:
   - Honest, rigorously benchmarked performance. Zero fabricated metrics, zero claims of production deployment, and explicit Wilson 95% confidence intervals on benchmark splits.

### New for the national finals: the phone-clock problem

In Mobile Scan & Go the **scan timestamp is written by the customer's phone**, the pick timestamp by the store camera. Every timestamp-window matcher silently assumes the two clocks agree. When a phone is 15 s off, or logs IST as UTC (+5.5 h), every item of an **honest** shopper looks unscanned.

- **ClockSync** (`src/tracecart/clocksync.py`): estimates each session's phone-vs-camera offset by consensus voting over class-compatible (item, scan) pairs, which is a 1-D Hough / RANSAC over offsets. It corrects only when at least 2 items agree, never accuses on a single-pair suspicion (R23), and records the offset in every evidence packet.
- **Session-close reconciliation** (R14 / R24): before any REVIEW leaves the engine, unclaimed compatible scan lines are offered to unmatched items (late, but paid). A basket with more items than compatible lines gets a gentle exit check (R24), not an item accusation.
- **Safe assignment**: the Hungarian matcher gets a per-item "leave unmatched" option at the acceptance threshold, so it can no longer force an honest item onto a neighbour's scan of another product (a fake barcode-swap REVIEW).
- **Stress benchmark** (`python -m tracecart.eval.stress`): 3,000 simulated sessions (11,492 items), with six systems scored on the same sessions. **Simulated; all assumptions are listed in the report.**

| Simulated, N=3,000 sessions | TraceCart v1 | **TraceCart v2** |
|---|---|---|
| Honest shoppers wrongly stopped | 24.4% | **0.7%** (95% CI 0.5–1.2%) |
| Unscanned items flagged | 81.7% | **86.0%** |
| Unscanned items flagged, clear video | 91.2% | **96.0%** |
| Abstain rate | 9.6% | **4.4%** |

See `reports/STRESS_BENCHMARK.md` and `reports/clock_skew_sweep.png`. The live console at `/` shows every scenario side by side (v1 vs v2), with an interactive **Clock-Skew Lab**.

---

## 2. System Architecture

```
                                  +---------------------------------------+
                                  |         Physical Overhead Stream      |
                                  |       (MP4 / RTSP @ 30 FPS, Zone)     |
                                  +-------------------+-------------------+
                                                      |
                                                      v
                                  +---------------------------------------+
                                  |       Classical / Deep CV Tracker     |
                                  |     (OpenCV MOG2 / Centroid / YOLO)   |
                                  +-------------------+-------------------+
                                                      | Visual Transfers (V)
+--------------------------------+                    v
|     POS / Mobile Scan Feed     | ------> +-----------------------------------+
|  (JSONL: t_scan, sku, txn_id)  |         |   TraceCart Ingestion & Watermark  |
+--------------------------------+         +-----------------+-----------------+
                                                             |
                                                             v
                                           +-----------------------------------+
                                           |      Constrained Hungarian        |
                                           |        Bipartite Matcher          |
                                           +-----------------+-----------------+
                                                             |
                                                             v
                                           +-----------------------------------+
                                           |   Evidence-Quality Gated Policy   |
                                           |      (R10, R12, R20, R30, R40)    |
                                           +-----------------+-----------------+
                                                             |
                                    +------------------------+------------------------+
                                    |                        |                        |
                                    v                        v                        v
                            [MATCHED: R10]             [REVIEW: R20]            [ABSTAIN: R30]
                           Silent Checkout         Attendant Verification    Sensor Occlusion Drop
```

---

## 3. Repository Structure

```
├── .github/workflows/ci.yml       # Automated GitHub Actions test workflow
├── app/
│   ├── server.py                  # FastAPI server with REST API & run telemetry
│   └── static/index.html          # Dark obsidian Stitch interactive console
├── configs/
│   ├── policy.yaml                # Decision thresholds, grace periods, & rules
│   ├── skumap.yaml                # Barcode to visual class compatibility matrix
│   └── zones.yaml                 # Spatial zone definitions & camera calibration
├── data/
│   ├── clips/                     # Real test video clips (S01.mp4, 960x540 30fps)
│   ├── cache/obs/                 # Pre-computed detector observation streams
│   ├── feeds/                     # Transaction scan & heartbeat feeds (S01-S08)
│   └── manifests/                 # Ground truth annotations & experiment splits
├── reports/
│   ├── FINAL_RELEASE_AUDIT.md     # Engineering audit, verification & benchmarks
│   └── 2026-10-17_report.md       # Milestone engineering report
├── src/tracecart/
│   ├── config.py                  # Dataclass configuration loader
│   ├── schema.py                  # Pydantic v2 schemas and event definitions
│   ├── cost.py                    # Gated cost matrix formulation
│   ├── hungarian.py               # Scipy-backed constrained matching
│   ├── policy.py                  # 3-state evaluation policy & rule precedence
│   ├── packets.py                 # Evidence packet serializer & config hashing
│   ├── pipeline.py                # End-to-end reconciliation pipeline runner
│   ├── run.py                     # CLI entry point
│   ├── eval/                      # Scoring, Wilson confidence bounds, & baselines
│   └── vision/                    # OpenCV MOG2 & centroid tracking pipeline
├── tests/
│   └── test_pipeline.py           # 13 comprehensive unit, regression, & API tests
├── requirements-core.txt          # Lightweight dependencies (no torch/GPU required)
├── requirements-vision.txt        # Optional deep-learning vision dependencies
├── Makefile                       # Turnkey automation targets
└── pyproject.toml                 # Packaging & pytest configuration
```

---

## 4. Quickstart & Installation

TraceCart is designed with a **two-tier dependency structure**. The core reconciliation engine, CLI, test suite, and interactive console run on standard Python without requiring PyTorch or a GPU.

### Prerequisites
- Python 3.11 or 3.12
- Git

### Installation

```bash
# Clone the repository
git clone https://github.com/Team-Samanvaya/tracecart.git
cd tracecart

# Create and activate a virtual environment
python -m venv .venv
# On Windows:
.venv\Scripts\activate
# On Linux / macOS:
source .venv/bin/activate

# Install core dependencies (FastAPI, OpenCV, NumPy, SciPy, Pydantic)
pip install -r requirements-core.txt
```

---

## 5. Verification & Testing

TraceCart includes 49 automated tests covering:
- Clean barcode-visual pairings (`MATCHED`)
- Unscanned item detection (`REVIEW`)
- Low-confidence or degraded visual evidence (`ABSTAIN`)
- Ingestion delay absorption via watermark grace periods
- Duplicate transaction de-duplication
- Barcode-swap class conflict detection
- Ambiguous candidate matching
- Wilson score 95% confidence bounds
- REST API endpoint verification
- ClockSync: honest baskets with phone skew from -90 s to +5.5 h, plus safety cases (single pair, incompatible classes)
- Session-close reconciliation and basket count deficit
- Live console API (`/api/live/{id}`, `/api/lab`, `/api/stress`, `/api/proof/rig`, `/api/proof/real`)

```bash
# Run the complete test suite
pytest tests/ -v
```

---

## 6. Running TraceCart

### Option A: Interactive Web Console (Recommended)

`/` serves the live finals console: scenarios S01-S12 run through the engine (v1 vs v2 side by side), the interactive Clock-Skew Lab, and the stress benchmark. It has no CDN dependencies and works offline. The earlier Stitch console (with video upload) is at `/legacy`; its scenario panels are a design mock-up.

```bash
# Launch the unified server
python -m uvicorn app.server:app --host 127.0.0.1 --port 8000
```
Open **[http://localhost:8000](http://localhost:8000)** in your browser.

Key Endpoints:
- `GET /api/status`: System status, camera count (1-zone prototype), and engine latency.
- `GET /api/scenarios`: Available benchmark scenarios (`S01` through `S08`).
- `POST /api/run/{scenario_id}`: Execute reconciliation and return decisions & evidence.
- `GET /api/evaluation`: Aggregate benchmark performance with Wilson confidence intervals.
- `GET /api/live/{scenario_id}`: Scenario through v2 and v1, with clock estimate, timeline events and full evidence packets.
- `POST /api/lab`: Clock-Skew Lab: `{skew_s, n_items, unscanned, swap}`, reconciled live.
- `GET /api/stress`: Stored stress-benchmark report.
- `GET /api/proof/rig?scanned=true|false`: runs OpenCV detection, tracking, zone transfer extraction, per-pixel quality checks and the engine on the test-rig clip; returns boxes, zones, the event and the decision.
- `GET /api/proof/real`: YOLOv8n + ByteTrack detections on public-domain store footage with per-shot evidence-gate verdicts (generate with `scripts/detect_real.py` in a separate venv that has `ultralytics`).
- `GET /api/config`: Live active configuration.

### Option B: Command Line Interface (CLI)

Run end-to-end reconciliation directly from the terminal:

```bash
# Generate synthetic scenario transaction feeds
python -m tracecart.feeds.generate

# Run scenario S01 in cache mode with evaluation and baseline comparison
python -m tracecart.run --scenario S01 --mode cache --out runs/demo-s01 --print --eval --baseline
```

Output:
```
Running scenario S01 in cache mode ...
Generated 1 decisions.
Decision           | State | Rule | Reasons | Action                           
-------------------+-------+------+---------+----------------------------------
I-S-S01-T01-809-v1 | INFO  | R40  | none    | No intervention (orphan scan)....
Running evaluation against ground truth ...
Metrics written to runs/demo-s01/metrics.json
Running baseline ...
Comparison written to runs/demo-s01/comparison.json
```

### Option C: Live Video Processing

To run real computer vision detection directly against staged retail MP4 footage:

```bash
# Runs OpenCV MOG2 background subtraction + centroid tracking on data/clips/S01.mp4
python -m tracecart.run --scenario S01 --mode live --out runs/demo-live --print
```

---

## 7. Performance & Honest Evaluation

In adherence to scientific integrity, TraceCart reports measured testbench figures rather than hypothetical claims:

| Metric | Measured Testbench Value | Notes |
| :--- | :--- | :--- |
| **Reconciliation Latency (P50)** | **1.85 ms** | Python + SciPy Hungarian solver |
| **Reconciliation Latency (P99)** | **3.80 ms** | Cleanly sub-10ms operational target |
| **Video Processing Rate** | **30 FPS (33.3 ms/frame)** | Real-time on CPU (OpenCV MOG2) |
| **Benchmark Scenarios Evaluated** | **8 Scenarios (S01–S08)** | Clean, Unscanned, Delayed, Swaps |
| **False Interventions on Clean** | **0 / 4 (0.0%)** | Wilson 95% Upper Bound: **52.7%** ($N=4$) |
| **Camera Coverage** | **1 Zone / 1 Overhead Camera** | Prototype testbench calibration |

> **Note on Statistical Rigor:** With small sample sizes ($N < 100$), reporting point estimates like "<0.08% False Intervention Rate" is statistically invalid. TraceCart calculates Wilson score intervals to maintain truth-in-engineering.

---

## 8. Evidence Packet Example

Every decision emits a cryptographically verifiable packet:

```json
{
  "decision_id": "I-S-S01-T01-809-v1",
  "version": 1,
  "unit": {
    "type": "scan_orphan",
    "s_id": "S-S01-T01-809"
  },
  "state": "INFO",
  "rule_id": "R40",
  "reason_codes": [],
  "evidence_quality": {
    "det_conf": 0.0,
    "continuity": 0.0,
    "pass_": true,
    "failed": []
  },
  "timing": {
    "t_ref": 999.60,
    "grace_s": 0.0,
    "watermark": null
  },
  "recommended_action": "No intervention (orphan scan).",
  "config_hash": "sha256:2cbab5e9ec2569ca",
  "code_commit": "HEAD"
}
```

---

## 9. Team & Credits

**Team Samanvaya**  
Developed for the **E-Cell IIT Bombay × Everseen Retail Loss Prevention Challenge** (October 2026).

- Architecture & Algorithms Lead
- Computer Vision & Systems Engineering
- Interactive Console & Deployment Lead

Licensed under the [MIT License](LICENSE).
