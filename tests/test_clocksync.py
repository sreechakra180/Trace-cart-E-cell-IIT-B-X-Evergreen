"""ClockSync: honest customers with a wrong phone clock must not be flagged."""

import copy

import pytest

from tracecart.clocksync import estimate_offset
from tracecart.config import Config
from tracecart.pipeline import run
from tracecart.schema import (
    DecisionState,
    Provenance,
    ReasonCode,
    TransactionScanEvent,
    TxnStatus,
    VisualTransferEvent,
)

T0 = 1_800_000_000.0
SESSION = "sess-clock"


@pytest.fixture
def cfg():
    c = Config()
    c.sku_to_class = {
        "SKU-WATER": "bottle",
        "SKU-APPLE": "apple",
        "SKU-ORANGE": "orange",
        "SKU-YOGURT": "cup",
    }
    return c


def _visual(i, t_bag, cls):
    return VisualTransferEvent(
        v_id=f"V{i}", provenance=Provenance.VIDEO_CV, session_id=SESSION,
        camera_id="cam0", store_zone="aisle04", track_id=i,
        t_pick=t_bag - 2.0, t_bag=t_bag, t_ref=t_bag, t_ingest=t_bag + 0.2,
        cls_votes={cls: 0.9, "other": 0.1}, det_conf_median=0.85, track_continuity=0.95,
        gap_max_s=0.2, n_persons_max=1, luma_mean=130.0, blur_var_min=200.0,
        n_frames=40, quality_flags=[], source_ref={"clip": "t"},
    )


def _scan(i, t_scan, sku, t_ingest):
    return TransactionScanEvent(
        s_id=f"S{i}", provenance=Provenance.SYNTHETIC_GENERATED, session_id=SESSION,
        t_scan=t_scan, t_ingest=t_ingest, sku=sku, qty=1, zone_hint="aisle04",
        txn_status=TxnStatus.COMMITTED, txn_line_id=f"L{i}", quality_flags=[],
        source_ref={"feed": "t"},
    )


ITEMS = [(10.0, "bottle", "SKU-WATER"), (31.0, "apple", "SKU-APPLE"), (52.0, "cup", "SKU-YOGURT")]


def _basket(skew, scanned=(True, True, True), lag=1.0):
    visuals, scans = [], []
    for i, ((t, cls, sku), ok) in enumerate(zip(ITEMS, scanned)):
        visuals.append(_visual(i, T0 + t, cls))
        if ok:
            # true scan moment on the store clock; phone writes it shifted by skew
            scans.append(_scan(i, T0 + t + lag + skew, sku, T0 + t + lag + 0.5))
    close = {SESSION: T0 + 200.0}
    return visuals, scans, close


def _states(decisions):
    return sorted(d.state.value for d in decisions)


@pytest.mark.parametrize("skew", [-90.0, -25.0, 18.0, 45.0, 600.0, 19800.0])
def test_honest_basket_with_skewed_phone_is_matched(cfg, skew):
    visuals, scans, close = _basket(skew)
    decisions = run(visuals, scans, cfg, session_close=close)
    assert _states(decisions) == ["MATCHED"] * 3
    assert abs(decisions[0].timing["clock_offset_s"] - skew) < 1.5
    assert any("clock_skew_corrected" in w for w in decisions[0].warnings)


def test_without_clocksync_the_same_honest_basket_is_accused(cfg):
    """The original engine (no ClockSync, no session-close pass) accuses all 3."""
    cfg_off = copy.deepcopy(cfg)
    cfg_off.clock_sync_enabled = False
    cfg_off.session_reconcile_enabled = False
    visuals, scans, close = _basket(45.0)
    decisions = run(visuals, scans, cfg_off, session_close=close)
    assert _states(decisions) == ["REVIEW"] * 3


def test_correct_clock_is_left_alone(cfg):
    visuals, scans, close = _basket(0.0)
    est = estimate_offset(visuals, scans, cfg)
    assert est.status == "not_needed"
    assert est.offset_s == 0.0
    assert _states(run(visuals, scans, cfg, session_close=close)) == ["MATCHED"] * 3


def test_unscanned_item_still_flagged_after_correction(cfg):
    """Correcting the clock must not hide a genuinely unscanned item."""
    visuals, scans, close = _basket(45.0, scanned=(True, False, True))
    decisions = {d.unit["v_id"]: d for d in run(visuals, scans, cfg, session_close=close)}
    assert decisions["V0"].state == DecisionState.MATCHED
    assert decisions["V2"].state == DecisionState.MATCHED
    assert decisions["V1"].state == DecisionState.REVIEW


def test_single_item_far_scan_abstains_instead_of_accusing(cfg):
    """One pair cannot prove a clock offset; with an unverifiable SKU: abstain, never REVIEW."""
    visuals = [_visual(0, T0 + 10.0, "bottle")]
    scans = [_scan(0, T0 + 10.0 + 40.0, "SKU-NOT-IN-MAP", T0 + 11.0)]
    decisions = run(visuals, scans, cfg, session_close={SESSION: T0 + 200.0})
    assert decisions[0].state == DecisionState.ABSTAIN
    assert decisions[0].rule_id == "R23"
    assert ReasonCode.CLOCK_SKEW_SUSPECTED in decisions[0].reason_codes


def test_late_compatible_scan_is_reconciled_at_session_close(cfg):
    """Item scanned 40 s after bagging: paid for, so MATCHED at session close (R14)."""
    visuals = [_visual(0, T0 + 10.0, "bottle")]
    scans = [_scan(0, T0 + 10.0 + 40.0, "SKU-WATER", T0 + 51.0)]
    d = run(visuals, scans, cfg, session_close={SESSION: T0 + 200.0})[0]
    assert d.state == DecisionState.MATCHED
    assert d.rule_id == "R14"
    assert ReasonCode.SESSION_RECONCILED in d.reason_codes


def test_session_close_cannot_clear_item_with_incompatible_scan(cfg):
    """A cheap scan of a different-looking product must not clear an item."""
    visuals = [_visual(0, T0 + 10.0, "bottle"), _visual(1, T0 + 30.0, "orange")]
    scans = [_scan(1, T0 + 31.0, "SKU-ORANGE", T0 + 31.5), _scan(2, T0 + 90.0, "SKU-APPLE", T0 + 90.5)]
    ds = {d.unit["v_id"]: d for d in run(visuals, scans, cfg, session_close={SESSION: T0 + 200.0})}
    assert ds["V1"].state == DecisionState.MATCHED
    assert ds["V0"].state == DecisionState.REVIEW


def test_class_incompatible_scans_cannot_fake_an_offset(cfg):
    """Scans of visually different products must not vote for a skew."""
    visuals = [_visual(0, T0 + 10.0, "bottle"), _visual(1, T0 + 31.0, "bottle")]
    scans = [
        _scan(0, T0 + 10.0 + 50.0, "SKU-APPLE", T0 + 11.0),
        _scan(1, T0 + 31.0 + 50.0, "SKU-ORANGE", T0 + 32.0),
    ]
    est = estimate_offset(visuals, scans, cfg)
    assert est.status == "not_needed"
    states = _states(run(visuals, scans, cfg, session_close={SESSION: T0 + 200.0}))
    assert "MATCHED" not in states


def test_offset_is_recorded_in_evidence_packet(cfg):
    visuals, scans, close = _basket(-25.0)
    d = run(visuals, scans, cfg, session_close=close)[0]
    assert "clock_offset_s" in d.timing and "clock_inliers" in d.timing
    assert d.timing["clock_inliers"] == 3.0


def test_unmatched_option_stops_forced_cross_product_pairings():
    """Hungarian must be allowed to leave an item unmatched instead of forcing
    it onto a neighbour's scan of another product (a fake barcode-swap REVIEW)."""
    import random

    from tracecart.eval.stress import CATALOG, simulate_session

    def false_swaps(enabled):
        c = Config()
        c.sku_to_class = {sku: cls for sku, cls, _ in CATALOG}
        c.assign_unmatched_option = enabled
        rng = random.Random(7)
        n = 0
        for i in range(400):
            s = simulate_session(rng, i, skew_s=0.0, kind="honest")
            for d in run(s.visuals, s.scans, c, session_close={s.session_id: s.close_t}):
                n += d.rule_id == "R12"
        return n

    assert false_swaps(True) < false_swaps(False)
