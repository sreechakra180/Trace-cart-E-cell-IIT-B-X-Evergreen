"""Detect shelf interactions (reach in, take, pull back) on the MERL Shopping
Dataset and score them against MERL's human labels.

This is the "pick" half of TraceCart's transfer event, run on real video from a
fixed overhead store camera. It uses TraceCart's own OpenCV approach
(background subtraction inside a zone polygon), no deep model:

  1. A shelf zone polygon is drawn once for the fixed camera.
  2. Background subtraction finds moving pixels inside the zone: an arm or a
     product leaving the shelf.
  3. An interaction starts when enough of the zone is moving and ends when it
     settles. The end time is TraceCart's t_pick (hand back out of the shelf).
  4. Comparing the shelf before and after each interaction shows whether the
     shelf changed (an item taken or moved).

Ground truth: MERL labels "reach to shelf", "hand in shelf" and "retract from
shelf" (start/end frames). Each run of those labels is one true interaction.

Thresholds are tuned on MERL training videos only (subjects 1-20) and scored
on test videos (subjects 27-41), following MERL's own split.

    python scripts/merl_picks.py tune  1_1 2_1 3_1
    python scripts/merl_picks.py eval  27_1 28_1 29_1 30_1 31_1 32_1 33_1 34_1

The MERL Shopping Dataset (Mitsubishi Electric Research Laboratories) is for
non-commercial research use. Videos and labels are not redistributed in this
repository; download them into data/merl/ (see README).
"""

from __future__ import annotations

import itertools
import json
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import scipy.io as sio

ROOT = Path(__file__).resolve().parent.parent
MERL = ROOT / "data" / "merl"
OUT_MEDIA = ROOT / "app" / "static" / "media" / "merl"
SRC_FPS = 30
STEP = 2                     # analyse every 2nd frame: 15 fps
SCALE = 0.5                  # analyse at 460x340
# Shelf zone in full-resolution (920x680) pixels, drawn once for this fixed camera.
SHELF = np.array([[195, 30], [880, 30], [880, 345], [195, 345]], np.int32)
DEFAULT = {"on": 0.012, "off": 0.006, "min_s": 0.4, "gap_s": 0.6}


def labels(video: str) -> list[tuple[float, float]]:
    """True interactions: merge reach / hand-in-shelf / retract intervals (seconds)."""
    m = sio.loadmat(str(MERL / "Labels_MERL_Shopping_Dataset" / f"{video}_label.mat"))["tlabs"]
    iv = []
    for cls in (0, 1, 2):
        arr = m[cls][0]
        for a, b in arr.reshape(-1, 2) if arr.size else []:
            iv.append((float(a) / SRC_FPS, float(b) / SRC_FPS))
    iv.sort()
    merged: list[list[float]] = []
    for a, b in iv:
        if merged and a - merged[-1][1] <= 0.5:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged]


def motion_signal(video: str):
    """Per analysed frame: time, share of shelf zone moving, centroid of motion."""
    cap = cv2.VideoCapture(str(MERL / f"{video}_crop.mp4"))
    W, H = int(cap.get(3)), int(cap.get(4))
    mask = np.zeros((int(H * SCALE), int(W * SCALE)), np.uint8)
    cv2.fillPoly(mask, [(SHELF * SCALE).astype(np.int32)], 255)
    area = float((mask > 0).sum())
    bg = cv2.createBackgroundSubtractorMOG2(history=600, varThreshold=32, detectShadows=False)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    rows, shelf_frames, i = [], [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % STEP == 0:
            small = cv2.resize(frame, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_AREA)
            fg = bg.apply(small, learningRate=0.003)
            fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, kernel)
            fg = cv2.bitwise_and(fg, mask)
            share = float((fg > 0).sum()) / area
            ys, xs = np.nonzero(fg)
            c = [round(float(xs.mean()) / SCALE), round(float(ys.mean()) / SCALE)] if len(xs) > 30 else None
            rows.append({"t": round(i / SRC_FPS, 3), "m": round(share, 4), "c": c})
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            shelf_frames.append(cv2.bitwise_and(gray, mask))
        i += 1
    cap.release()
    return rows, shelf_frames, (W, H)


def episodes(rows, p) -> list[dict]:
    """Hysteresis on the motion share; warm-up (first 2 s) ignored."""
    out, cur, quiet = [], None, 0
    for k, r in enumerate(rows):
        if r["t"] < 2.0:
            continue
        if cur is None:
            if r["m"] >= p["on"]:
                cur = {"k0": k, "k1": k}
                quiet = 0
        else:
            if r["m"] >= p["off"]:
                cur["k1"] = k
                quiet = 0
            else:
                quiet += 1
                if quiet / (SRC_FPS / STEP) > p["gap_s"]:
                    out.append(cur)
                    cur = None
    if cur:
        out.append(cur)
    eps = []
    for e in out:
        t0, t1 = rows[e["k0"]]["t"], rows[e["k1"]]["t"]
        if t1 - t0 >= p["min_s"]:
            eps.append({"t0": t0, "t1": t1, "k0": e["k0"], "k1": e["k1"]})
    return eps


def shelf_change(shelf_frames, e) -> float:
    """Mean absolute change of the shelf between 1 s before and 1 s after."""
    fps = SRC_FPS / STEP
    a = max(0, e["k0"] - int(1.5 * fps)), max(1, e["k0"] - int(0.5 * fps))
    b = min(len(shelf_frames) - 1, e["k1"] + int(0.5 * fps)), min(len(shelf_frames), e["k1"] + int(1.5 * fps))
    if a[1] <= a[0] or b[1] <= b[0]:
        return 0.0
    before = np.median(np.stack(shelf_frames[a[0]:a[1]]), axis=0)
    after = np.median(np.stack(shelf_frames[b[0]:b[1]]), axis=0)
    d = np.abs(before.astype(np.float32) - after.astype(np.float32))
    return float((d > 25).mean())


def match(pred, truth, min_overlap=0.3):
    """One-to-one matching by overlap share of the shorter interval."""
    pairs = []
    for i, p in enumerate(pred):
        for j, (a, b) in enumerate(truth):
            inter = max(0.0, min(p["t1"], b) - max(p["t0"], a))
            short = max(1e-6, min(p["t1"] - p["t0"], b - a))
            if inter / short >= min_overlap:
                pairs.append((inter / short, i, j))
    pairs.sort(reverse=True)
    used_p, used_t, m = set(), set(), []
    for _, i, j in pairs:
        if i not in used_p and j not in used_t:
            used_p.add(i)
            used_t.add(j)
            m.append((i, j))
    return m


def score(pred, truth):
    m = match(pred, truth)
    end_err = [abs(pred[i]["t1"] - truth[j][1]) for i, j in m]
    start_err = [abs(pred[i]["t0"] - truth[j][0]) for i, j in m]
    return {"tp": len(m), "fp": len(pred) - len(m), "fn": len(truth) - len(m),
            "end_err": end_err, "start_err": start_err, "pairs": m}


def f1(s):
    p = s["tp"] / max(1, s["tp"] + s["fp"])
    r = s["tp"] / max(1, s["tp"] + s["fn"])
    return 2 * p * r / max(1e-9, p + r)


def tune(videos):
    cache = {v: (motion_signal(v), labels(v)) for v in videos}
    best = None
    for on, off, min_s, gap in itertools.product([0.002, 0.003, 0.004, 0.006, 0.009, 0.012, 0.016],
                                                 [0.001, 0.0015, 0.002, 0.003, 0.005], [0.2, 0.4, 0.8], [0.2, 0.4, 0.7, 1.0]):
        if off >= on:
            continue
        p = {"on": on, "off": off, "min_s": min_s, "gap_s": gap}
        tot = {"tp": 0, "fp": 0, "fn": 0}
        for v, ((rows, _, _), truth) in cache.items():
            s = score(episodes(rows, p), truth)
            for k in tot:
                tot[k] += s[k]
        f = f1(tot)
        if best is None or f > best[0]:
            best = (f, p, tot)
    print("best on training videos:", best)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "merl_tuned_params.json").write_text(
        json.dumps({"params": best[1], "train_f1": round(best[0], 4), "train_counts": best[2], "train_videos": videos}, indent=1),
        encoding="utf-8")


def transcode(video: str) -> str:
    OUT_MEDIA.mkdir(parents=True, exist_ok=True)
    dst = OUT_MEDIA / f"{video}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(MERL / f"{video}_crop.mp4"), "-vf", "scale=640:-2,fps=15",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p", "-an",
                    "-movflags", "+faststart", str(dst)], check=True)
    return f"/static/media/merl/{video}.mp4"


def evaluate(videos):
    tuned = json.loads((ROOT / "reports" / "merl_tuned_params.json").read_text(encoding="utf-8"))
    p = tuned["params"]
    per_video, tot, ends, starts = [], {"tp": 0, "fp": 0, "fn": 0}, [], []
    t_start = time.perf_counter()
    for v in videos:
        t0 = time.perf_counter()
        rows, shelf_frames, (W, H) = motion_signal(v)
        ms = (time.perf_counter() - t0) * 1000 / max(1, len(rows))
        truth = labels(v)
        pred = episodes(rows, p)
        for e in pred:
            e["shelf_change"] = round(shelf_change(shelf_frames, e), 4)
            pts = [rows[k]["c"] for k in range(e["k0"], e["k1"] + 1) if rows[k]["c"]]
            e["path"] = pts[:: max(1, len(pts) // 20)]
        s = score(pred, truth)
        for k in tot:
            tot[k] += s[k]
        ends += s["end_err"]
        starts += s["start_err"]
        matched_pred = {i for i, _ in s["pairs"]}
        matched_truth = {j for _, j in s["pairs"]}
        doc = {
            "video": v, "src": transcode(v), "width": W, "height": H, "fps": SRC_FPS / STEP,
            "shelf_zone": SHELF.tolist(), "ms_per_frame": round(ms, 2),
            "signal": [[r["t"], r["m"]] for r in rows],
            "pred": [{"t0": e["t0"], "t1": e["t1"], "matched": i in matched_pred, "shelf_change": e["shelf_change"],
                      "path": e["path"]} for i, e in enumerate(pred)],
            "truth": [{"t0": a, "t1": b, "found": j in matched_truth} for j, (a, b) in enumerate(truth)],
            "counts": {k: s[k] for k in ("tp", "fp", "fn")},
            "median_end_error_s": round(float(np.median(s["end_err"])), 2) if s["end_err"] else None,
        }
        (OUT_MEDIA / f"{v}.json").write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
        per_video.append({"video": v, **doc["counts"], "truth": len(truth), "pred": len(pred),
                          "median_end_error_s": doc["median_end_error_s"], "detail": f"/static/media/merl/{v}.json",
                          "src": doc["src"]})
        print(v, doc["counts"], "end err", doc["median_end_error_s"], flush=True)
    prec = tot["tp"] / max(1, tot["tp"] + tot["fp"])
    rec = tot["tp"] / max(1, tot["tp"] + tot["fn"])
    rep = {
        "dataset": "MERL Shopping Dataset (Mitsubishi Electric Research Laboratories): fixed overhead camera, "
                   "people taking products from a shelf; human-labelled reach / hand-in-shelf / retract",
        "license": "Non-commercial research use (MERL). Videos are not redistributed with TraceCart.",
        "source": "https://www.merl.com/research/downloads/MERL_Shopping_Dataset",
        "split": "Thresholds tuned on training videos " + ", ".join(tuned["train_videos"]) +
                 "; scored on test videos " + ", ".join(videos) + " (MERL's own split: test = subjects 27-41)",
        "method": "TraceCart OpenCV pipeline: background subtraction inside a shelf zone polygon, hysteresis on the "
                  "moving share, no deep model, CPU",
        "params": p,
        "match_rule": "a detected interaction counts as found when it overlaps a labelled one by at least 30% of the "
                      "shorter of the two; one-to-one",
        "videos": per_video,
        "totals": tot,
        "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(2 * prec * rec / max(1e-9, prec + rec), 4),
        "pick_time_error_s": {"median": round(float(np.median(ends)), 2) if ends else None,
                              "p90": round(float(np.percentile(ends, 90)), 2) if ends else None,
                              "within_1s": round(float(np.mean(np.array(ends) <= 1.0)), 4) if ends else None},
        "start_time_error_s": {"median": round(float(np.median(starts)), 2) if starts else None},
        "runtime_s": round(time.perf_counter() - t_start, 1),
        "caveat": "MERL shows the pick step only: there is no cart, bag or scan in these videos. The bag step and "
                  "the scan match are shown on the test rig and in the simulated benchmark.",
    }
    (ROOT / "reports" / "merl_picks.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("totals", "precision", "recall", "f1", "pick_time_error_s")}, indent=1))


if __name__ == "__main__":
    mode, vids = sys.argv[1], sys.argv[2:]
    tune(vids) if mode == "tune" else evaluate(vids)
