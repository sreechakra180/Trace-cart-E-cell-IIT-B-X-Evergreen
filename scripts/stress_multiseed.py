"""Repeat the stress benchmark over independent seeds to show the result is stable.

    python scripts/stress_multiseed.py --seeds 10 --sessions 3000

Each seed draws a completely new set of simulated store visits. The report gives,
per system and metric, the pooled rate (all seeds together, with a 95% Wilson
interval) and the spread across seeds (lowest and highest seed).
Output: reports/stress_multiseed.json  (SIMULATED data, like the main benchmark)
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tracecart.config import Config  # noqa: E402
from tracecart.eval.stress import CATALOG, _rate, build_systems, score_system, simulate_session  # noqa: E402

METRICS = ["honest_shoppers_stopped", "unscanned_items_flagged", "barcode_swaps_flagged", "abstain_rate"]


def main(n_seeds: int, n_sessions: int, first_seed: int) -> None:
    cfg = Config.from_yaml(ROOT / "configs" / "policy.yaml")
    cfg.sku_to_class = cfg.sku_to_class or {sku: cls for sku, cls, _ in CATALOG}
    systems = build_systems(cfg)
    per_seed: dict[str, dict[str, list[dict]]] = {name: {m: [] for m in METRICS} for name in systems}
    n_items = 0
    t0 = time.perf_counter()
    for seed in range(first_seed, first_seed + n_seeds):
        rng = random.Random(seed)
        sessions = [simulate_session(rng, i) for i in range(n_sessions)]
        n_items += sum(len(s.truth) for s in sessions)
        for name, fn in systems.items():
            r = score_system(sessions, fn)
            for m in METRICS:
                per_seed[name][m].append(r[m])
        print(f"seed {seed} done ({time.perf_counter() - t0:.0f} s)", flush=True)

    results = {}
    for name, ms in per_seed.items():
        results[name] = {}
        for m, rows in ms.items():
            k, n = sum(r["k"] for r in rows), sum(r["n"] for r in rows)
            rates = [r["rate"] for r in rows if r["rate"] is not None]
            results[name][m] = {**_rate(k, n), "seed_min": min(rates), "seed_max": max(rates),
                                "per_seed": [round(x, 4) for x in rates]}
    out = {
        "benchmark": "TraceCart stress benchmark repeated over independent seeds (simulated)",
        "provenance": "SIMULATED: controlled comparison, not a field result",
        "seeds": list(range(first_seed, first_seed + n_seeds)),
        "n_sessions_per_seed": n_sessions,
        "n_sessions": n_sessions * n_seeds,
        "n_items": n_items,
        "results": results,
        "runtime_s": round(time.perf_counter() - t0, 1),
    }
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "stress_multiseed.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for name, r in results.items():
        h = r["honest_shoppers_stopped"]
        print(f"{name:45s} honest stopped {100 * h['rate']:.2f}% (seeds {100 * h['seed_min']:.1f}-{100 * h['seed_max']:.1f}%)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--sessions", type=int, default=3000)
    ap.add_argument("--first-seed", type=int, default=101)
    a = ap.parse_args()
    main(a.seeds, a.sessions, a.first_seed)
