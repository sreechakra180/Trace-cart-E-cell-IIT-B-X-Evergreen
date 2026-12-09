"""ClockSync — per-session phone-clock skew estimation (calibration-free).

The problem nobody models
-------------------------
In Mobile Scan & Go the scan timestamp is written by the *customer's phone*,
while the visual transfer timestamp is written by the *store camera*. Every
timestamp-window matcher (including our own first version) silently assumes
the two clocks agree. They do not:

  * phones with automatic time disabled drift seconds to minutes;
  * apps that log naive local time get read as UTC -> an offset of exactly
    the timezone (19 800 s for IST);
  * in-store dead zones queue scans and some SDKs stamp them on upload.

When the phone clock is off by more than the matching window, every item the
honest customer scanned looks "unscanned", and the system raises REVIEW on an
honest shopper. The error is invisible in aggregate dashboards because it is
per-device, not per-store.

The fix: time differences are corrupted, but the *rhythm* of a basket is
not. If a customer picks items at camera times 10 s, 24 s, 41 s and the phone
records scans at 1 010 s, 1 025 s, 1 041 s, a single shift of ~1 000 s explains
every pair at once. We estimate that shift by consensus voting (a 1-D Hough
transform / RANSAC over candidate offsets) using only class-compatible
pairs, then re-run matching on the corrected clock.

Safety rules (honest-customer first):
  * offset is applied only if it explains strictly more items than no offset
    AND at least ``clock_min_inliers`` items agree (one pair can be chance);
  * if exactly one class-compatible pair supports a large offset, we do NOT
    correct — we mark the session ``clock_skew_suspected`` so the policy
    abstains instead of accusing;
  * the estimate, its support and the original timestamps are written into
    every evidence packet, so a reviewer can audit the correction.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import Config


@dataclass
class ClockEstimate:
    """Result of skew estimation for one session (phone clock - camera clock)."""

    offset_s: float = 0.0          # subtract from t_scan to get camera time
    inliers: int = 0               # items explained at offset_s
    inliers_at_zero: int = 0       # items explained with no correction
    n_visual: int = 0
    n_scans: int = 0
    status: str = "not_needed"     # not_needed | corrected | suspected | disabled
    support: list[tuple[str, str]] = field(default_factory=list)  # (v_id, s_id)

    @property
    def applied(self) -> bool:
        return self.status == "corrected"

    @property
    def suspected(self) -> bool:
        return self.status == "suspected"

    def as_dict(self) -> dict:
        return {
            "offset_s": round(self.offset_s, 3),
            "inliers": self.inliers,
            "inliers_at_zero": self.inliers_at_zero,
            "n_visual": self.n_visual,
            "n_scans": self.n_scans,
            "status": self.status,
        }


def _interval_distance(t: float, t_pick: float, t_bag: float) -> float:
    if t_pick <= t <= t_bag:
        return 0.0
    return min(abs(t - t_pick), abs(t - t_bag))


def _class_compatible(v, s, cfg: Config) -> bool:
    """A scan can only vote for an offset with a visually plausible item.

    Unknown SKU or missing class votes -> compatible (cannot rule it out).
    """
    if not s.sku or s.sku not in cfg.sku_to_class or not v.cls_votes:
        return True
    return v.cls_votes.get(cfg.sku_to_class[s.sku], 0.0) >= cfg.clock_class_min


def _usable_scans(scans) -> list:
    out = []
    for s in scans:
        status = getattr(s.txn_status, "value", s.txn_status)
        if s.t_scan is None or status == "voided":
            continue
        out.append(s)
    return out


def _count_inliers(visuals, scans, compat, offset: float, tol: float):
    """Greedy one-to-one count of (visual, scan) pairs within tol after shift."""
    pairs = []
    for i, v in enumerate(visuals):
        for j, s in enumerate(scans):
            if not compat[i][j]:
                continue
            d = _interval_distance(s.t_scan - offset, v.t_pick, v.t_bag)
            if d <= tol:
                pairs.append((d, i, j))
    pairs.sort()
    used_v, used_s, chosen = set(), set(), []
    residual = 0.0
    for d, i, j in pairs:
        if i in used_v or j in used_s:
            continue
        used_v.add(i)
        used_s.add(j)
        chosen.append((i, j))
        residual += d
    return len(chosen), residual, chosen


def estimate_offset(visuals, scans, cfg: Config) -> ClockEstimate:
    """Estimate the phone-vs-camera clock offset for one session."""
    scans = _usable_scans(scans)
    visuals = [v for v in visuals if v.t_bag is not None]
    est = ClockEstimate(n_visual=len(visuals), n_scans=len(scans))
    if not cfg.clock_sync_enabled:
        est.status = "disabled"
        return est
    if not visuals or not scans:
        return est

    tol = cfg.clock_tol_s
    compat = [[_class_compatible(v, s, cfg) for s in scans] for v in visuals]

    zero_n, zero_res, _ = _count_inliers(visuals, scans, compat, 0.0, tol)
    est.inliers_at_zero = zero_n

    # Candidate offsets: each compatible pair proposes "this scan happened at
    # this item's bagging moment". The true offset is proposed by every pair.
    candidates = set()
    for i, v in enumerate(visuals):
        for j, s in enumerate(scans):
            if not compat[i][j]:
                continue
            for anchor in (v.t_bag, v.t_pick):
                delta = s.t_scan - anchor
                if abs(delta) <= cfg.clock_search_s:
                    candidates.add(round(delta, 3))

    best: tuple[int, float, float, list] | None = None
    for delta in candidates:
        n, res, chosen = _count_inliers(visuals, scans, compat, delta, tol)
        key = (n, -res, -abs(delta))
        if best is None or key > (best[0], -best[1], -abs(best[2])):
            best = (n, res, delta, chosen)

    if best is None:
        return est

    n_best, _, delta_best, chosen = best
    # Refine: median scan-minus-bagging lag of the supporting pairs. Honest
    # customers scan around the bagging moment, so the median lag is the skew.
    if chosen:
        shifts = sorted(scans[j].t_scan - visuals[i].t_bag for i, j in chosen)
        mid = len(shifts) // 2
        delta_best = shifts[mid] if len(shifts) % 2 else 0.5 * (shifts[mid - 1] + shifts[mid])

    est.offset_s = delta_best
    est.inliers = n_best
    est.support = [(visuals[i].v_id, scans[j].s_id) for i, j in chosen]

    if n_best <= zero_n or abs(delta_best) <= cfg.clock_min_offset_s:
        # No offset explains more of the basket than the raw clocks do.
        est.offset_s = 0.0
        est.inliers = zero_n
        est.status = "not_needed"
        est.support = []
        return est

    if n_best >= cfg.clock_min_inliers:
        est.status = "corrected"
    else:
        # A single pair supports a large shift: could be skew, could be chance.
        # Never accuse on this; never silently correct either.
        est.status = "suspected"
    return est


def apply_offset(scans, est: ClockEstimate):
    """Return scans with t_scan moved onto the camera clock (originals kept)."""
    if not est.applied:
        return list(scans)
    out = []
    for s in scans:
        if s.t_scan is None:
            out.append(s)
            continue
        ref = dict(s.source_ref)
        ref["t_scan_phone"] = f"{float(s.t_scan):.3f}"
        out.append(s.model_copy(update={"t_scan": s.t_scan - est.offset_s, "source_ref": ref}))
    return out
