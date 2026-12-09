"""Live-engine endpoints for the finals console.

Every number this module returns is computed by the engine at request time:
scenarios S09-S12 (clock skew, late scan, barcode swap, timezone bug), the
interactive Clock-Skew Lab, and the stored stress-benchmark report.
"""

from __future__ import annotations

import copy
import json
import time
from collections.abc import Callable
from pathlib import Path

from tracecart.baseline import run_baseline
from tracecart.clocksync import estimate_offset
from tracecart.config import Config
from tracecart.pipeline import run
from tracecart.schema import (
    Decision,
    Provenance,
    TransactionScanEvent,
    TxnStatus,
    VisualTransferEvent,
)

# Product catalogue used by the live scenarios and the lab (name, sku, class).
PRODUCTS: list[tuple[str, str, str]] = [
    ("Almond Beverage 1L", "SKU-ALMOND-1L", "bottle"),
    ("Greek Yogurt Cup", "SKU-YOGURT-CUP", "cup"),
    ("Hass Avocado 4-pack", "SKU-AVOCADO-4PK", "apple"),
    ("Organic Oranges", "SKU-ORANGE-ORGANIC", "orange"),
    ("Single Origin Coffee 250g", "SKU-COFFEE-250G", "bottle"),
    ("Sourdough Loaf", "SKU-SOURDOUGH-500G", "cup"),
    ("Mineral Water 500ml", "SKU-WATER-500ML", "bottle"),
    ("Bananas (loose)", "SKU-BANANA", "banana"),
]
SKU_CLASS = {sku: cls for _, sku, cls in PRODUCTS}
SKU_NAME = {sku: name for name, sku, _ in PRODUCTS}


def _tag(session_id: str) -> str:
    parts = session_id.split("-")
    return parts[1] if len(parts) > 2 else session_id[-6:]


def _visual(session_id: str, i: int, t_bag: float, cls: str, name: str, **q) -> VisualTransferEvent:
    base = dict(
        det_conf_median=0.9, track_continuity=0.96, gap_max_s=0.15, n_persons_max=1,
        luma_mean=140.0, blur_var_min=210.0, n_frames=42,
    )
    base.update(q)
    other = "cup" if cls != "cup" else "bottle"
    return VisualTransferEvent(
        v_id=f"V-{_tag(session_id)}-{i}", provenance=Provenance.VIDEO_CV, session_id=session_id,
        camera_id="CAM_04", store_zone="AISLE_04", track_id=100 + i,
        t_pick=t_bag - 3.0, t_bag=t_bag, t_ref=t_bag, t_ingest=t_bag + 0.3,
        cls_votes={cls: 0.92, other: 0.08}, quality_flags=[],
        source_ref={"product": name}, **base,
    )


def _scan(session_id: str, i: int, t_true: float, sku: str, skew: float, delay: float = 0.6) -> TransactionScanEvent:
    return TransactionScanEvent(
        s_id=f"SCAN-{_tag(session_id)}-{i}", provenance=Provenance.SYNTHETIC_GENERATED,
        session_id=session_id, t_scan=t_true + skew, t_ingest=t_true + delay, sku=sku, qty=1,
        zone_hint="AISLE_04", txn_status=TxnStatus.COMMITTED, txn_line_id=f"L-{i}",
        quality_flags=[], source_ref={"feed": "mobile_app", "product": SKU_NAME.get(sku, sku)},
    )


def build_basket(
    session_id: str,
    t_base: float,
    n_items: int,
    skew_s: float,
    unscanned: list[int] | None = None,
    swap: int | None = None,
    late: dict[int, float] | None = None,
) -> tuple[list[VisualTransferEvent], list[TransactionScanEvent], float]:
    """A basket of n items picked 14 s apart; scans written on a skewed phone clock."""
    unscanned = set(unscanned or [])
    late = late or {}
    visuals, scans = [], []
    t0 = t_base - 40.0 - 14.0 * n_items
    lags = [0.8, -1.2, 1.6, 0.3, -0.6, 2.1, -1.7, 1.1]
    for i in range(n_items):
        name, sku, cls = PRODUCTS[i % len(PRODUCTS)]
        t_bag = t0 + 14.0 * i
        visuals.append(_visual(session_id, i, t_bag, cls, name))
        if i in unscanned:
            continue
        scan_sku = sku
        if swap == i:
            scan_sku = "SKU-BANANA"
        t_true = t_bag + late.get(i, lags[i % len(lags)])
        scans.append(_scan(session_id, i, t_true, scan_sku, skew_s))
    return visuals, scans, t_base


def _scenario(t_base: float, sid: str, title: str, desc: str, expected: str, **kw):
    session_id = f"SESS-{sid}-{int(t_base)}"
    visuals, scans, close = build_basket(session_id, t_base, **kw)
    meta = {
        "title": title, "zone": "AISLE_04", "item_name": f"{len(visuals)}-item basket",
        "expected_state": expected, "desc": desc,
        "session_close": {session_id: close},
        "ground_truth": [],
    }
    unscanned = set(kw.get("unscanned") or [])
    for i, v in enumerate(visuals):
        bad = i in unscanned or kw.get("swap") == i
        meta["ground_truth"].append({
            "v_id": v.v_id, "true_state": "REVIEW" if bad else "MATCHED",
            "scanned": not bad, "adequate": True,
        })
    return visuals, scans, meta


EXTRA_SCENARIOS: dict[str, Callable] = {
    "S09": lambda t: _scenario(
        t, "S09", "Honest shopper, phone clock 47 s behind",
        "Four items, all scanned. The phone's clock runs 47 s slow, so every scan looks "
        "late. A plain timestamp matcher sends most of them to review; ClockSync recovers the offset from "
        "the basket's rhythm and matches them.",
        "MATCHED", n_items=4, skew_s=-47.0),
    "S10": lambda t: _scenario(
        t, "S10", "Scanned 35 s after bagging",
        "Customer bags a yogurt and scans it 35 s later at the end of the aisle. Outside "
        "every time window, but the basket is paid: session-close reconciliation clears it.",
        "MATCHED", n_items=3, skew_s=0.0, late={1: 35.0}),
    "S11": lambda t: _scenario(
        t, "S11", "Barcode swap: avocados scanned as bananas",
        "Three items; the avocado 4-pack is scanned with a loose-banana barcode. The scan "
        "is on time but the product class contradicts the camera: REVIEW (R12).",
        "REVIEW", n_items=3, skew_s=0.0, swap=2),
    "S12": lambda t: _scenario(
        t, "S12", "Timezone bug: phone logs IST as UTC (+5.5 h)",
        "App writes naive local time, server reads it as UTC: every scan is 19 800 s off. "
        "ClockSync finds the offset; one item really was not scanned and is still flagged.",
        "REVIEW", n_items=5, skew_s=19800.0, unscanned=[3]),
}

EXTRA_CATALOG = [
    {"id": "S09", "title": "Phone clock 47 s behind", "expected_state": "MATCHED", "difficulty": "CLOCK_SKEW",
     "description": "Honest 4-item basket on a slow phone clock."},
    {"id": "S10", "title": "Scanned 35 s late", "expected_state": "MATCHED", "difficulty": "SESSION_CLOSE",
     "description": "Late but paid: cleared at checkout."},
    {"id": "S11", "title": "Barcode swap", "expected_state": "REVIEW", "difficulty": "PRODUCT_CONFLICT",
     "description": "Avocados scanned as bananas."},
    {"id": "S12", "title": "Timezone bug + 1 unscanned", "expected_state": "REVIEW", "difficulty": "CLOCK_SKEW",
     "description": "5.5 h offset corrected; real miss still caught."},
]


def v1_config(cfg: Config) -> Config:
    """The engine as it was before ClockSync and session-close reconciliation."""
    c = copy.deepcopy(cfg)
    c.clock_sync_enabled = False
    c.session_reconcile_enabled = False
    c.assign_unmatched_option = False
    return c


def decision_view(d: Decision, scans_by_id: dict[str, TransactionScanEvent]) -> dict:
    sel = d.association.get("selected_s_id")
    scan = scans_by_id.get(sel) if sel else None
    return {
        "decision_id": d.decision_id,
        "v_id": d.unit.get("v_id"),
        "state": d.state.value,
        "rule_id": d.rule_id,
        "reason_codes": [str(r.value) for r in d.reason_codes],
        "product_seen": (d.visual or {}).get("cls_votes"),
        "selected_s_id": sel,
        "selected_sku": scan.sku if scan else None,
        "best_cost": d.association.get("best_cost"),
        "recommended_action": d.recommended_action,
        "warnings": d.warnings,
        "timing": d.timing,
        "packet": json.loads(d.model_dump_json(by_alias=True)),
    }


def baseline_decisions(visuals, scans, cfg: Config, w_base: float = 5.0) -> list[Decision]:
    """The typical approach: detector events + nearest scan inside a time window."""
    out: list[Decision] = []
    for sid in sorted({v.session_id for v in visuals}):
        out += run_baseline(
            [v for v in visuals if v.session_id == sid],
            [s for s in scans if s.session_id == sid], cfg, w_base=w_base,
        )
    return out


def run_live(visuals, scans, cfg: Config, session_close: dict[str, float] | None = None) -> dict:
    """Run v2 (current), v1 (before ClockSync) and the typical time-window approach."""
    t0 = time.perf_counter()
    v2 = run(visuals, scans, cfg, session_close=session_close)
    ms = (time.perf_counter() - t0) * 1000.0
    v1 = run(visuals, scans, v1_config(cfg), session_close=session_close)
    base = baseline_decisions(visuals, scans, cfg)
    by_id = {s.s_id: s for s in scans}
    clock = None
    if visuals:
        sid = visuals[0].session_id
        est = estimate_offset(
            [v for v in visuals if v.session_id == sid],
            [s for s in scans if s.session_id == sid], cfg,
        )
        clock = est.as_dict()
    t_min = min([v.t_pick for v in visuals] + [s.t_scan for s in scans if s.t_scan is not None] or [0.0])
    offset = clock["offset_s"] if clock and clock["status"] == "corrected" else 0.0
    return {
        "latency_ms": round(ms, 3),
        "clock": clock,
        "events": {
            "t0": visuals[0].t_pick if visuals else t_min,
            "visuals": [
                {"v_id": v.v_id, "t_pick": v.t_pick, "t_bag": v.t_bag,
                 "product": v.source_ref.get("product"), "cls": max(v.cls_votes, key=v.cls_votes.get)}
                for v in visuals
            ],
            "scans": [
                {"s_id": s.s_id, "t_phone": s.t_scan, "t_corrected": (s.t_scan - offset) if s.t_scan is not None else None,
                 "t_ingest": s.t_ingest, "sku": s.sku, "product": SKU_NAME.get(s.sku or "", s.sku)}
                for s in scans
            ],
        },
        "decisions": [decision_view(d, by_id) for d in v2],
        "decisions_v1": [decision_view(d, by_id) for d in v1],
        "decisions_baseline": [decision_view(d, by_id) for d in base],
    }


def lab_run(cfg: Config, skew_s: float, n_items: int, unscanned: list[int], swap: int | None) -> dict:
    n_items = max(1, min(8, int(n_items)))
    skew_s = max(-21600.0, min(21600.0, float(skew_s)))
    unscanned = [i for i in unscanned if 0 <= i < n_items]
    swap = swap if swap is not None and 0 <= swap < n_items else None
    t_base = 1_800_000_000.0
    session_id = "SESS-LAB-000001"
    visuals, scans, close = build_basket(session_id, t_base, n_items, skew_s, unscanned, swap)
    out = run_live(visuals, scans, cfg, {session_id: close})
    out["inputs"] = {"skew_s": skew_s, "n_items": n_items, "unscanned": unscanned, "swap": swap}
    return out


def load_stress_report(base_dir: Path) -> dict | None:
    p = base_dir / "reports" / "stress_benchmark.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


# ── Visual proof: the full CV pipeline on the fixed-camera test rig ──────────

_RIG_CACHE: dict[str, object] = {}


def rig_proof(base_dir: Path, cfg: Config, scanned: bool) -> dict:
    """Run OpenCV detection + tracking + transfer extraction + engine on the rig clip.

    Detection runs live on the first request (and is then cached in memory):
    the response reports which backend ran and how long it took.
    """
    import yaml

    from tracecart.ingest import ingest_scan_events
    from tracecart.pipeline import align_clip_start_epoch, load_cache_detections, load_visuals_from_cache
    from tracecart.vision.detect_track import detect_track_clip

    clip = base_dir / "data" / "clips" / "S01.mp4"
    feed_file = base_dir / "data" / "feeds" / "feed_S01.jsonl"
    obs = base_dir / "runs" / "proof_rig" / "obs.jsonl"
    if "diag" not in _RIG_CACHE:
        obs.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.perf_counter()
        diag = detect_track_clip(str(clip), str(obs), cfg)
        _RIG_CACHE["diag"] = dict(diag, cv_ms=round((time.perf_counter() - t0) * 1000.0, 1))
    feed, _ = ingest_scan_events(feed_file, cfg)
    clip_start = align_clip_start_epoch(feed)
    visuals = load_visuals_from_cache(obs, cfg, clip_start, session_id="S01", video_path=clip)
    scans = feed if scanned else []
    t0 = time.perf_counter()
    decisions = run(visuals, scans, cfg)
    engine_ms = (time.perf_counter() - t0) * 1000.0
    by_id = {s.s_id: s for s in scans}
    zones = yaml.safe_load((base_dir / "configs" / "zones.yaml").read_text(encoding="utf-8"))["zones"]
    rows = load_cache_detections(obs)
    boxes = [
        {"t": r["t"], "id": r["track_id"], "cls": r["class_name"], "conf": r["conf"],
         "box": [r["x1"], r["y1"], r["x2"], r["y2"]]}
        for r in rows
        if (r["x2"] - r["x1"]) * (r["y2"] - r["y1"]) < 0.5 * 960 * 540  # drop MOG2 warm-up frame
    ]
    return {
        "video": "/static/media/rig_s01.mp4",
        "label": "Rendered test rig (fixed overhead camera, 960x540, 30 fps)",
        "width": 960, "height": 540, "fps": 30,
        "cv": _RIG_CACHE["diag"],
        "engine_ms": round(engine_ms, 3),
        "zones": {k: v["polygon"] for k, v in zones.items()},
        "boxes": boxes,
        "events": [
            {"v_id": v.v_id, "t_pick": v.t_pick - clip_start, "t_bag": v.t_bag - clip_start,
             "cls": max(v.cls_votes, key=v.cls_votes.get), "n_frames": v.n_frames,
             "det_conf": v.det_conf_median, "continuity": v.track_continuity,
             "luma": round(v.luma_mean, 1), "sharpness": round(v.blur_var_min, 1),
             "persons": v.n_persons_max}
            for v in visuals
        ],
        "scans": [{"s_id": s.s_id, "t": s.t_scan - clip_start, "sku": s.sku} for s in scans],
        "decisions": [decision_view(d, by_id) for d in decisions],
        "scanned": scanned,
        "thresholds": {"luma_min": cfg.luma_min, "luma_max": cfg.luma_max, "blur_var_min": cfg.blur_var_min,
                       "track_continuity_min": cfg.track_continuity_min, "det_conf_min": cfg.det_conf_min},
    }
