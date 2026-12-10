"""Controlled test of the gate's light and sharpness checks.

COCO contains almost no dark or blurry photos, so the light/sharpness checks
cannot be judged from it directly. Instead we take labelled photos, degrade
them in a controlled way (darken, over-expose, blur) until they fall on the
wrong side of the gate's thresholds, and measure what happens to the detector
against the same human-drawn boxes.

    .venv-vision/Scripts/python scripts/degrade_test_coco.py --max-images 500

Output: reports/gate_degradation_coco.json and
        app/static/media/degrade_example.jpg (one photo, four conditions, detector boxes drawn)
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from calibrate_gate_coco import COCO, GROCERY, iou, load_annotations, rate  # noqa: E402
from tracecart.config import Config  # noqa: E402


def to_luma(img: np.ndarray, target: float) -> np.ndarray:
    y = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).mean()
    if target < y:
        return np.clip(img.astype(np.float32) * (target / max(y, 1.0)), 0, 255).astype(np.uint8)
    # brighten: push towards white so mean luma reaches the target (glare)
    a = (target - y) / max(255.0 - y, 1.0)
    return np.clip(img.astype(np.float32) * (1 - a) + 255.0 * a, 0, 255).astype(np.uint8)


CONDITIONS = {
    "clean": lambda im: im,
    "dark": lambda im: to_luma(im, 22.0),
    "glare": lambda im: to_luma(im, 235.0),
    "blurred": lambda im: cv2.GaussianBlur(im, (0, 0), sigmaX=max(im.shape[:2]) / 160.0),
}
LABEL = {"clean": "Original photo", "dark": "Darkened (light level 22)", "glare": "Over-exposed (light level 235)",
         "blurred": "Blurred"}


def measure(img: np.ndarray) -> tuple[float, float]:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    s = 640 / max(gray.shape)
    small = cv2.resize(gray, None, fx=s, fy=s) if s < 1 else gray
    return float(gray.mean()), float(cv2.Laplacian(small, cv2.CV_64F).var())


def main(max_images: int, seed: int) -> None:
    from ultralytics import YOLO

    cfg = Config.from_yaml(ROOT / "configs" / "policy.yaml")
    th = cfg.det_conf_min
    images, gt = load_annotations()
    ids = sorted(i for i in images if any(g["cls"] in GROCERY and not g["crowd"] for g in gt[i]))
    random.Random(seed).shuffle(ids)
    ids = [i for i in ids if (COCO / "val2017" / images[i]["file_name"]).exists()][:max_images]
    model = YOLO(str(ROOT / "data" / "models" / "yolov8n.pt"))
    stats = {c: {"tp": 0, "fp": 0, "n_gt": 0, "confs": [], "luma": [], "sharp": []} for c in CONDITIONS}
    example = None
    t0 = time.perf_counter()
    for k, iid in enumerate(ids):
        base = cv2.imread(str(COCO / "val2017" / images[iid]["file_name"]))
        g_all = [g for g in gt[iid] if g["cls"] in GROCERY]
        per_cond = {}
        for c, f in CONDITIONS.items():
            img = f(base)
            luma, sharp = measure(img)
            st = stats[c]
            st["luma"].append(luma)
            st["sharp"].append(sharp)
            res = model.predict(img, conf=th, imgsz=640, verbose=False)[0]
            dets = [{"cls": res.names[int(b.cls)], "conf": float(b.conf), "box": [float(v) for v in b.xyxy[0]]}
                    for b in res.boxes if res.names[int(b.cls)] in GROCERY]
            per_cond[c] = (img, dets)
            for cls in GROCERY:
                g = [x for x in g_all if x["cls"] == cls]
                st["n_gt"] += sum(not x["crowd"] for x in g)
                used = set()
                for d in sorted((d for d in dets if d["cls"] == cls), key=lambda d: -d["conf"]):
                    st["confs"].append(d["conf"])
                    best, bj = 0.0, -1
                    for j, x in enumerate(g):
                        if j not in used and (v := iou(d["box"], x["box"])) > best:
                            best, bj = v, j
                    if best >= 0.5:
                        used.add(bj)
                        if not g[bj]["crowd"]:
                            st["tp"] += 1
                    else:
                        st["fp"] += 1
        if example is None and len(per_cond["clean"][1]) >= 3 and len(per_cond["dark"][1]) < len(per_cond["clean"][1]):
            example = (iid, per_cond)
        if (k + 1) % 100 == 0:
            print(f"{k + 1} images ({time.perf_counter() - t0:.0f} s)", flush=True)

    out_c = {}
    for c, st in stats.items():
        out_c[c] = {
            "label": LABEL[c],
            "luma_median": round(float(np.median(st["luma"])), 1),
            "sharpness_median": round(float(np.median(st["sharp"])), 1),
            "precision": rate(st["tp"], st["tp"] + st["fp"]),
            "recall": rate(st["tp"], st["n_gt"]),
            "detections": st["tp"] + st["fp"],
            "conf_median": round(float(np.median(st["confs"])), 3) if st["confs"] else None,
            "passes_light_check": bool(cfg.luma_min <= np.median(st["luma"]) <= cfg.luma_max),
            "passes_sharpness_check": bool(np.median(st["sharp"]) >= cfg.blur_var_min),
        }
    rep = {
        "dataset": "COCO val2017 photos with grocery or bag objects, degraded in a controlled way",
        "detector": "YOLOv8n (COCO-pretrained), CPU, imgsz 640, detections at the gate threshold",
        "n_images": len(ids), "seed": seed, "det_conf_min": th,
        "thresholds": {"luma_min": cfg.luma_min, "luma_max": cfg.luma_max, "blur_var_min": cfg.blur_var_min},
        "conditions": out_c,
        "example_image": "/static/media/degrade_example.jpg" if example else None,
        "example_coco_id": example[0] if example else None,
        "caveat": "Synthetic degradation of real labelled photos. It shows how the detector behaves on the wrong side "
                  "of each threshold; real low light and motion blur differ in detail.",
    }
    (ROOT / "reports" / "gate_degradation_coco.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")

    if example:
        tiles = []
        for c in CONDITIONS:
            img, dets = example[1][c]
            img = img.copy()
            s = 480 / img.shape[1]
            img = cv2.resize(img, None, fx=s, fy=s)
            for d in dets:
                x1, y1, x2, y2 = (int(v * s) for v in d["box"])
                cv2.rectangle(img, (x1, y1), (x2, y2), (224, 87, 31), 2)
                cv2.putText(img, f"{d['cls']} {d['conf']:.2f}", (x1 + 2, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                            (255, 255, 255), 1, cv2.LINE_AA)
            bar = np.full((30, img.shape[1], 3), (32, 21, 10), np.uint8)
            cv2.putText(bar, f"{LABEL[c]}: {len(dets)} found", (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (240, 240, 240), 1,
                        cv2.LINE_AA)
            tiles.append(np.vstack([bar, img]))
        h = min(t.shape[0] for t in tiles)
        tiles = [t[:h] for t in tiles]
        grid = np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])])
        cv2.imwrite(str(ROOT / "app" / "static" / "media" / "degrade_example.jpg"), grid, [cv2.IMWRITE_JPEG_QUALITY, 85])

    for c, r in out_c.items():
        print(f"{c:8s} luma {r['luma_median']:6.1f} sharp {r['sharpness_median']:8.1f}  precision {r['precision']['rate']}"
              f"  recall {r['recall']['rate']}  conf {r['conf_median']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-images", type=int, default=500)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    main(a.max_images, a.seed)
