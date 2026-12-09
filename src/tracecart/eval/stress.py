"""Seeded Scan & Go stress benchmark (thousands of simulated store visits).

Why this exists: the hand-built scenario suite has N=6 events, far too few to
say anything about false interventions. This simulator generates whole
shopping sessions — basket sizes, customer scan habits, network delays,
phone-clock skew, unscanned items, barcode swaps and degraded camera evidence —
and scores every matcher on the *same* sessions.

Everything here is SIMULATED. The value is a controlled comparison between
matchers under stated assumptions, not a field accuracy claim. All
assumptions are listed in ``ASSUMPTIONS`` and written into the report.

Run:  python -m tracecart.eval.stress --sessions 3000 --seed 7
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..baseline import run_baseline
from ..config import Config
from ..pipeline import run
from ..schema import (
    Provenance,
    TransactionScanEvent,
    TxnStatus,
    VisualTransferEvent,
)
from .metrics import upper_bound_zero_failures, wilson_ci

# (sku, detector class, price in INR)
CATALOG: list[tuple[str, str, float]] = [
    ("SKU-WATER-500ML", "bottle", 20.0),
    ("SKU-ALMOND-1L", "bottle", 250.0),
    ("SKU-COFFEE-250G", "bottle", 600.0),
    ("SKU-SOURDOUGH-500G", "cup", 120.0),
    ("SKU-YOGURT-CUP", "cup", 40.0),
    ("SKU-APPLE", "apple", 30.0),
    ("SKU-AVOCADO-4PK", "apple", 350.0),
    ("SKU-ORANGE", "orange", 15.0),
    ("SKU-ORANGE-ORGANIC", "orange", 120.0),
    ("SKU-BANANA", "banana", 10.0),
]
CLASSES = sorted({c for _, c, _ in CATALOG})
IST_OFFSET_S = 19800.0

ASSUMPTIONS = {
    "basket_size": "1-10 items, weighted towards 2-4",
    "item_spacing_s": "U(5, 25) between picks; bagging U(1, 4) s after pick",
    "honest_scan_lag_s": "U(-5, +5) around bagging; 4% scan late U(8, 14) s",
    "session_mix": "85% honest, 10% theft (each item unscanned p=0.5, >=1), 5% barcode swap",
    "degraded_evidence": "12% of items: low light, crowding, blur or short track",
    "ingest_delay_s": "80% U(0.2, 2); 15% U(2, 15); 5% offline burst U(15, 120)",
    "phone_clock_skew_s": (
        "72% N(0, 0.4); 14% +/-U(2, 12); 8% +/-U(12, 180); 3% +/-U(180, 3600); "
        "3% timezone-naive phone (+/-19800 s, IST read as UTC). This mixture is an "
        "assumption; the skew sweep reports every system at fixed skews instead."
    ),
    "clocks": "camera and server are NTP-synced; only the customer's phone clock is skewed",
}


# ── Session simulation ─────────────────────────────────────────────────────


@dataclass
class ItemTruth:
    v_id: str
    kind: str          # honest | unscanned | swap
    adequate: bool
    price: float       # shelf price of the item actually taken
    paid: float        # price of what was scanned (0 if unscanned)


@dataclass
class Session:
    session_id: str
    kind: str          # honest | theft | swap
    skew_s: float
    visuals: list[VisualTransferEvent]
    scans: list[TransactionScanEvent]
    close_t: float
    truth: list[ItemTruth] = field(default_factory=list)


def _skew(rng: random.Random) -> float:
    u = rng.random()
    sign = rng.choice((-1.0, 1.0))
    if u < 0.72:
        return rng.gauss(0.0, 0.4)
    if u < 0.86:
        return sign * rng.uniform(2.0, 12.0)
    if u < 0.94:
        return sign * rng.uniform(12.0, 180.0)
    if u < 0.97:
        return sign * rng.uniform(180.0, 3600.0)
    return sign * IST_OFFSET_S


def _ingest_delay(rng: random.Random) -> float:
    u = rng.random()
    if u < 0.80:
        return rng.uniform(0.2, 2.0)
    if u < 0.95:
        return rng.uniform(2.0, 15.0)
    return rng.uniform(15.0, 120.0)


def _quality(rng: random.Random) -> tuple[dict, bool]:
    q = dict(
        det_conf_median=rng.uniform(0.65, 0.95),
        track_continuity=rng.uniform(0.85, 0.99),
        gap_max_s=rng.uniform(0.05, 0.5),
        n_persons_max=1,
        luma_mean=rng.uniform(90.0, 180.0),
        blur_var_min=rng.uniform(120.0, 300.0),
        n_frames=rng.randint(25, 80),
    )
    if rng.random() >= 0.12:
        return q, True
    fault = rng.choice(("low_light", "crowd", "blur", "short"))
    if fault == "low_light":
        q["luma_mean"] = rng.uniform(15.0, 35.0)
    elif fault == "crowd":
        q["n_persons_max"] = rng.randint(2, 4)
    elif fault == "blur":
        q["blur_var_min"] = rng.uniform(10.0, 45.0)
    else:
        q["n_frames"] = rng.randint(3, 7)
        q["det_conf_median"] = rng.uniform(0.25, 0.44)
    return q, False


def _cls_votes(rng: random.Random, true_cls: str) -> dict[str, float]:
    p = round(rng.uniform(0.6, 0.95), 4)
    other = rng.choice([c for c in CLASSES if c != true_cls])
    return {true_cls: p, other: round(1.0 - p, 4)}


def simulate_session(
    rng: random.Random,
    idx: int,
    skew_s: float | None = None,
    kind: str | None = None,
) -> Session:
    sid = f"SIM-{idx:05d}"
    t0 = 1_800_000_000.0 + idx * 20_000.0
    if kind is None:
        u = rng.random()
        kind = "honest" if u < 0.85 else ("theft" if u < 0.95 else "swap")
    skew = _skew(rng) if skew_s is None else skew_s
    k = rng.choices([1, 2, 3, 4, 5, 6, 8, 10], weights=[15, 20, 20, 15, 10, 8, 7, 5])[0]

    unscanned = [False] * k
    swap_idx = -1
    if kind == "theft":
        unscanned = [rng.random() < 0.5 for _ in range(k)]
        if not any(unscanned):
            unscanned[rng.randrange(k)] = True
    elif kind == "swap":
        swap_idx = rng.randrange(k)

    visuals, scans, truth = [], [], []
    t = t0
    last_ingest = t0
    for i in range(k):
        t += rng.uniform(5.0, 25.0)
        sku, cls, price = rng.choice(CATALOG)
        if i == swap_idx:
            # a swap takes something worth stealing and scans a cheap, different item
            sku, cls, price = rng.choice([c for c in CATALOG if c[2] >= 120.0])
        t_pick = t
        t_bag = t_pick + rng.uniform(1.0, 4.0)
        q, adequate = _quality(rng)
        v_id = f"{sid}-V{i}"
        visuals.append(VisualTransferEvent(
            v_id=v_id, provenance=Provenance.VIDEO_CV, session_id=sid,
            camera_id="CAM_SIM", store_zone="aisle04", track_id=i,
            t_pick=t_pick, t_bag=t_bag, t_ref=t_bag, t_ingest=t_bag + 0.3,
            cls_votes=_cls_votes(rng, cls), quality_flags=[],
            source_ref={"sim": sid}, **q,
        ))
        item_kind = "honest"
        paid = price
        if unscanned[i]:
            item_kind, paid = "unscanned", 0.0
        else:
            scan_sku = sku
            if i == swap_idx:
                cheap = [c for c in CATALOG if c[1] != cls and c[2] <= 30.0]
                scan_sku, _, paid = rng.choice(cheap)
                item_kind = "swap"
            lag = rng.uniform(8.0, 14.0) if rng.random() < 0.04 else rng.uniform(-5.0, 5.0)
            true_scan = t_bag + lag
            t_ingest = true_scan + _ingest_delay(rng)
            last_ingest = max(last_ingest, t_ingest)
            scans.append(TransactionScanEvent(
                s_id=f"{sid}-S{i}", provenance=Provenance.SYNTHETIC_GENERATED,
                session_id=sid, t_scan=true_scan + skew, t_ingest=t_ingest,
                sku=scan_sku, qty=1, zone_hint="aisle04",
                txn_status=TxnStatus.COMMITTED, txn_line_id=f"L{i}",
                quality_flags=[], source_ref={"sim": sid},
            ))
        truth.append(ItemTruth(v_id, item_kind, adequate, price, paid))
        t = t_bag
    close_t = max(t + rng.uniform(30.0, 90.0), last_ingest + 1.0)
    return Session(sid, kind, skew, visuals, scans, close_t, truth)


# ── Systems under test ─────────────────────────────────────────────────────


def _states_tracecart(cfg: Config) -> Callable[[Session], dict[str, str]]:
    def f(s: Session) -> dict[str, str]:
        ds = run(s.visuals, s.scans, cfg, session_close={s.session_id: s.close_t})
        return {d.unit.get("v_id"): d.state.value for d in ds if d.unit.get("type") == "visual_transfer"}
    return f


def _states_baseline(cfg: Config, w: float, use_ingest: bool = False) -> Callable[[Session], dict[str, str]]:
    def f(s: Session) -> dict[str, str]:
        scans = s.scans
        if use_ingest:
            scans = [x.model_copy(update={"t_scan": x.t_ingest}) for x in scans]
        ds = run_baseline(s.visuals, scans, cfg, w_base=w)
        return {d.unit.get("v_id"): d.state.value for d in ds}
    return f


def build_systems(cfg: Config) -> dict[str, Callable[[Session], dict[str, str]]]:
    v1 = copy.deepcopy(cfg)
    v1.clock_sync_enabled = False
    v1.session_reconcile_enabled = False
    v1.assign_unmatched_option = False
    v1_sync = copy.deepcopy(cfg)
    v1_sync.session_reconcile_enabled = False
    v1_sync.assign_unmatched_option = False
    return {
        "Naive timestamp window 5 s": _states_baseline(cfg, 5.0),
        "Timestamp window 10 s": _states_baseline(cfg, 10.0),
        "Server-arrival time 10 s": _states_baseline(cfg, 10.0, use_ingest=True),
        "TraceCart v1 (before tonight)": _states_tracecart(v1),
        "TraceCart v1 + ClockSync": _states_tracecart(v1_sync),
        "TraceCart v2 (ClockSync + session-close)": _states_tracecart(cfg),
    }


# ── Scoring ────────────────────────────────────────────────────────────────


def _rate(k: int, n: int) -> dict:
    if n == 0:
        return {"k": 0, "n": 0, "rate": None, "ci95": [0.0, 1.0]}
    p = k / n
    lo, hi = wilson_ci(p, n)
    if k == 0:
        hi = upper_bound_zero_failures(n)
    return {"k": k, "n": n, "rate": p, "ci95": [lo, hi]}


def score_system(sessions: list[Session], states_fn) -> dict:
    honest_items = honest_flagged = 0
    honest_sessions = honest_sessions_stopped = 0
    theft_items = theft_caught = 0
    theft_adequate = theft_adequate_caught = 0
    swap_items = swap_caught = 0
    bad_sessions = bad_sessions_caught = 0
    abstain = total = 0
    loss_total = loss_flagged = 0.0
    by_skew: dict[str, list[int]] = {}

    t0 = time.perf_counter()
    for s in sessions:
        states = states_fn(s)
        session_flag_on_honest = False
        caught_here = False
        for it in s.truth:
            st = states.get(it.v_id, "ABSTAIN")
            total += 1
            abstain += st == "ABSTAIN"
            review = st == "REVIEW"
            if it.kind == "honest":
                honest_items += 1
                honest_flagged += review
                session_flag_on_honest |= review
            elif it.kind == "unscanned":
                theft_items += 1
                theft_caught += review
                if it.adequate:
                    theft_adequate += 1
                    theft_adequate_caught += review
            else:
                swap_items += 1
                swap_caught += review
            loss = it.price - it.paid
            if loss > 0:
                loss_total += loss
                if review:
                    loss_flagged += loss
                    caught_here = True
        if s.kind == "honest":
            honest_sessions += 1
            honest_sessions_stopped += session_flag_on_honest
            b = _skew_bucket(s.skew_s)
            by_skew.setdefault(b, [0, 0])
            by_skew[b][0] += session_flag_on_honest
            by_skew[b][1] += 1
        else:
            bad_sessions += 1
            bad_sessions_caught += caught_here
    elapsed = time.perf_counter() - t0

    return {
        "false_intervention_items": _rate(honest_flagged, honest_items),
        "honest_shoppers_stopped": _rate(honest_sessions_stopped, honest_sessions),
        "unscanned_items_flagged": _rate(theft_caught, theft_items),
        "unscanned_items_flagged_good_evidence": _rate(theft_adequate_caught, theft_adequate),
        "barcode_swaps_flagged": _rate(swap_caught, swap_items),
        "dishonest_sessions_caught": _rate(bad_sessions_caught, bad_sessions),
        "abstain_rate": _rate(abstain, total),
        "loss_value_flagged_inr": round(loss_flagged, 2),
        "loss_value_total_inr": round(loss_total, 2),
        "honest_stopped_by_skew": {
            b: _rate(v[0], v[1]) for b, v in sorted(by_skew.items(), key=lambda kv: _BUCKET_ORDER.index(kv[0]))
        },
        "ms_per_session": round(1000.0 * elapsed / max(1, len(sessions)), 3),
    }


_BUCKET_ORDER = ["|skew| < 2 s", "2-12 s", "12-180 s", "3-60 min", "timezone (5.5 h)"]


def _skew_bucket(skew: float) -> str:
    a = abs(skew)
    if a < 2.0:
        return _BUCKET_ORDER[0]
    if a < 12.0:
        return _BUCKET_ORDER[1]
    if a < 180.0:
        return _BUCKET_ORDER[2]
    if a < 3601.0:
        return _BUCKET_ORDER[3]
    return _BUCKET_ORDER[4]


def skew_sweep(cfg: Config, seed: int, n_per_point: int, skews: list[float]) -> dict:
    systems = build_systems(cfg)
    out = {name: {"honest_stopped": [], "dishonest_caught": []} for name in systems}
    for skew in skews:
        rng = random.Random(seed * 1000 + int(skew))
        sessions = []
        for i in range(n_per_point):
            kind = "honest" if i % 5 else "theft"  # 80/20 mix at each point
            sign = 1.0 if i % 2 else -1.0
            sessions.append(simulate_session(rng, i, skew_s=sign * skew, kind=kind))
        for name, fn in systems.items():
            r = score_system(sessions, fn)
            out[name]["honest_stopped"].append(r["honest_shoppers_stopped"]["rate"])
            out[name]["dishonest_caught"].append(r["dishonest_sessions_caught"]["rate"])
    return {"skews_s": skews, "n_sessions_per_point": n_per_point, "systems": out}


def run_benchmark(n_sessions: int = 3000, seed: int = 7, sweep_n: int = 250, cfg: Config | None = None) -> dict:
    cfg = cfg or Config.from_yaml("configs/policy.yaml")
    if not cfg.sku_to_class:
        cfg.sku_to_class = {sku: cls for sku, cls, _ in CATALOG}
    rng = random.Random(seed)
    sessions = [simulate_session(rng, i) for i in range(n_sessions)]
    systems = build_systems(cfg)
    results = {name: score_system(sessions, fn) for name, fn in systems.items()}
    n_items = sum(len(s.truth) for s in sessions)
    sweep = skew_sweep(cfg, seed, sweep_n, [0, 2, 5, 10, 15, 20, 30, 60, 120, 600, 3600, IST_OFFSET_S])
    return {
        "benchmark": "TraceCart Scan & Go stress benchmark (simulated)",
        "provenance": "SIMULATED — controlled comparison, not a field result",
        "seed": seed,
        "n_sessions": n_sessions,
        "n_items": n_items,
        "session_mix": {
            k: sum(1 for s in sessions if s.kind == k) for k in ("honest", "theft", "swap")
        },
        "assumptions": ASSUMPTIONS,
        "results": results,
        "skew_sweep": sweep,
        "generated_at_unix": int(time.time()),
    }


# ── Report rendering ───────────────────────────────────────────────────────


def _pct(r: dict) -> str:
    if r["rate"] is None:
        return "n/a"
    return f"{100 * r['rate']:.1f}% ({r['k']}/{r['n']}; 95% CI {100 * r['ci95'][0]:.1f}-{100 * r['ci95'][1]:.1f}%)"


def render_markdown(rep: dict) -> str:
    lines = [
        "# TraceCart stress benchmark (simulated)",
        "",
        f"**{rep['n_sessions']} simulated shopping sessions, {rep['n_items']} items, seed {rep['seed']}.** "
        f"Mix: {rep['session_mix']}. {rep['provenance']}.",
        "",
        "Every system sees exactly the same sessions. Reproduce with "
        f"`python -m tracecart.eval.stress --sessions {rep['n_sessions']} --seed {rep['seed']}`.",
        "",
        "## Headline",
        "",
        "| System | Honest shoppers wrongly stopped | Unscanned items flagged | Barcode swaps flagged | Abstain rate |",
        "|---|---|---|---|---|",
    ]
    for name, r in rep["results"].items():
        lines.append(
            f"| {name} | {_pct(r['honest_shoppers_stopped'])} | {_pct(r['unscanned_items_flagged'])} | "
            f"{_pct(r['barcode_swaps_flagged'])} | {_pct(r['abstain_rate'])} |"
        )
    lines += ["", "## Honest shoppers wrongly stopped, by phone clock skew", ""]
    names = list(rep["results"].keys())
    lines.append("| Skew | " + " | ".join(names) + " |")
    lines.append("|---" * (len(names) + 1) + "|")
    for b in _BUCKET_ORDER:
        row = [b]
        for n in names:
            r = rep["results"][n]["honest_stopped_by_skew"].get(b)
            row.append("n/a" if not r or r["rate"] is None else f"{100 * r['rate']:.1f}% (n={r['n']})")
        lines.append("| " + " | ".join(row) + " |")
    sw = rep["skew_sweep"]
    lines += ["", f"## Skew sweep ({sw['n_sessions_per_point']} sessions per point, 80% honest / 20% theft)", ""]
    lines.append("| Skew (s) | " + " | ".join(f"{n}: stopped / caught" for n in names) + " |")
    lines.append("|---" * (len(names) + 1) + "|")
    for i, sk in enumerate(sw["skews_s"]):
        row = [f"{sk:g}"]
        for n in names:
            h = sw["systems"][n]["honest_stopped"][i]
            c = sw["systems"][n]["dishonest_caught"][i]
            row.append(f"{100 * h:.1f}% / {100 * c:.1f}%")
        lines.append("| " + " | ".join(row) + " |")
    lines += ["", "## Loss value flagged (INR)", ""]
    for name, r in rep["results"].items():
        lines.append(f"- {name}: ₹{r['loss_value_flagged_inr']:,.0f} of ₹{r['loss_value_total_inr']:,.0f}")
    lines += ["", "## Assumptions", ""]
    for k, v in rep["assumptions"].items():
        lines.append(f"- **{k}**: {v}")
    lines.append("")
    return "\n".join(lines)


def render_chart(rep: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sw = rep["skew_sweep"]
    xs = [max(s, 0.5) for s in sw["skews_s"]]
    fig, ax = plt.subplots(figsize=(9, 4.6), dpi=150)
    style = {
        "Naive timestamp window 5 s": ("#9aa0a6", "--"),
        "Timestamp window 10 s": ("#7f8790", "--"),
        "Server-arrival time 10 s": ("#b08f5a", ":"),
        "TraceCart v1 (before tonight)": ("#d06a4e", "-"),
        "TraceCart v1 + ClockSync": ("#5b8fd0", "-"),
        "TraceCart v2 (ClockSync + session-close)": ("#1f8a5b", "-"),
    }
    for name, d in sw["systems"].items():
        color, ls = style.get(name, ("#333", "-"))
        lw = 3.0 if name.startswith("TraceCart v2") else 1.6
        ax.plot(xs, [100 * v for v in d["honest_stopped"]], ls, color=color, lw=lw, marker="o", ms=3.5, label=name)
    ax.set_xscale("log")
    ax.set_xticks(xs)
    ax.set_xticklabels(["0", "2", "5", "10", "15", "20", "30", "60", "120", "600", "1 h", "5.5 h\n(IST bug)"], fontsize=8)
    ax.set_xlabel("Customer phone clock skew vs store camera (seconds, log scale)")
    ax.set_ylabel("Honest shoppers wrongly stopped (%)")
    ax.set_title("A wrong phone clock turns honest shoppers into suspects — ClockSync removes it", fontsize=11)
    ax.grid(True, alpha=0.25)
    ax.set_ylim(-2, 102)
    ax.legend(fontsize=8, loc="center left", frameon=False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sessions", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--sweep-n", type=int, default=250)
    ap.add_argument("--out", default="reports")
    args = ap.parse_args(argv)
    t0 = time.time()
    rep = run_benchmark(args.sessions, args.seed, args.sweep_n)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "stress_benchmark.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    (out / "STRESS_BENCHMARK.md").write_text(render_markdown(rep), encoding="utf-8")
    render_chart(rep, out / "clock_skew_sweep.png")
    print(render_markdown(rep).encode("ascii", "replace").decode("ascii"))
    print(f"\nDone in {time.time() - t0:.1f}s -> {out}/stress_benchmark.json, STRESS_BENCHMARK.md, clock_skew_sweep.png")


if __name__ == "__main__":
    main()
