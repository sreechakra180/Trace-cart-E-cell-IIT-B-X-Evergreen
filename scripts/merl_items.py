"""Follow the ITEM in every detected MERL pick: where it was taken from and where it went.

For each pick found by scripts/merl_picks.py:
  1. Taken-from spot: compare the shelf just before the hand went in with the
     shelf just after it came out. The largest changed region is the gap the
     product left (or the spot where something was put back). No change means
     the shopper only touched the shelf.
  2. Carried path: from the moment the hand leaves the shelf, an OpenCV MIL
     tracker follows the hand and the product it holds for up to 3 seconds.

Adds "taken_box", "change_px" and "carry" to app/static/media/merl/<video>.json.

    python scripts/merl_items.py 27_1 28_1 29_1 30_1 31_1 32_1 33_1 34_1
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MERL = ROOT / "data" / "merl"
MEDIA = ROOT / "app" / "static" / "media" / "merl"
FPS = 15
SCALE = 0.5
CARRY_S = 3.0


def read_frames(video: str) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(MERL / f"{video}_crop.mp4"))
    frames, i = [], 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if i % 2 == 0:  # 30 -> 15 fps
            frames.append(cv2.resize(f, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_AREA))
        i += 1
    cap.release()
    return frames


def taken_spot(frames, zone_mask, k0, k1):
    """Largest region of the shelf that differs before vs after the interaction."""
    a0, a1 = max(0, k0 - int(1.5 * FPS)), max(1, k0 - int(0.3 * FPS))
    b0, b1 = min(len(frames) - 1, k1 + int(0.6 * FPS)), min(len(frames), k1 + int(1.8 * FPS))
    if a1 <= a0 or b1 <= b0:
        return None, 0
    g = lambda fs: np.median(np.stack([cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in fs]), axis=0).astype(np.float32)
    before, after = g(frames[a0:a1]), g(frames[b0:b1])
    diff = (np.abs(before - after) > 28).astype(np.uint8) * 255
    diff = cv2.bitwise_and(diff, zone_mask)
    diff = cv2.morphologyEx(diff, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    diff = cv2.morphologyEx(diff, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(diff)
    if n <= 1:
        return None, 0
    i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h, area = stats[i]
    if area < 60:  # under ~240 px at full resolution: noise, not a product
        return None, int(area)
    s = 1 / SCALE
    return [int(x * s), int(y * s), int((x + w) * s), int((y + h) * s)], int(area * s * s)


def carry(frames, k_exit, start_xy):
    """Track the hand + item for up to CARRY_S seconds after it leaves the shelf."""
    if start_xy is None or k_exit >= len(frames) - 2:
        return []
    cx, cy = start_xy[0] * SCALE, start_xy[1] * SCALE
    half = 22
    box = (int(cx - half), int(cy - half), 2 * half, 2 * half)
    tr = cv2.TrackerMIL_create()
    tr.init(frames[k_exit], box)
    out = []
    for k in range(k_exit + 1, min(len(frames), k_exit + int(CARRY_S * FPS))):
        ok, (x, y, w, h) = tr.update(frames[k])
        if not ok:
            break
        s = 1 / SCALE
        out.append([round(k / FPS, 3), int(x * s), int(y * s), int((x + w) * s), int((y + h) * s)])
    return out[::2]  # about 7 points per second is plenty for drawing


def main(videos):
    for v in videos:
        p = MEDIA / f"{v}.json"
        doc = json.loads(p.read_text(encoding="utf-8"))
        frames = read_frames(v)
        zone = np.array(doc["shelf_zone"], np.float32) * SCALE
        mask = np.zeros(frames[0].shape[:2], np.uint8)
        cv2.fillPoly(mask, [zone.astype(np.int32)], 255)
        taken = 0
        for e in doc["pred"]:
            k0, k1 = int(round(e["t0"] * FPS)), int(round(e["t1"] * FPS))
            box, px = taken_spot(frames, mask, k0, k1)
            e["taken_box"], e["change_px"] = box, px
            taken += box is not None
            start = e["path"][-1] if e["path"] else None
            if start:  # start the follow at the shelf's front edge, where the hand comes out
                start = [start[0], min(start[1] + 30, doc["shelf_zone"][2][1] + 10)]
            e["carry"] = carry(frames, max(0, k1 - 2), start)
        doc["items_traced"] = True
        p.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
        print(v, f"{len(doc['pred'])} picks, {taken} with a visible gap on the shelf", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
