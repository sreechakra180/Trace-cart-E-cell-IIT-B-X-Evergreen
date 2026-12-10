"""Test TraceCart's evidence-gate thresholds against hand-labelled ground truth.

Runs YOLOv8n on COCO val2017 images that contain grocery or bagging objects,
matches every detection to the human-drawn boxes (IoU >= 0.5, same class), and
measures how often detections are right:

  * above vs below the gate's detector-confidence threshold (det_conf_min)
  * by number of people in the picture (crowding check)
  * by light level and sharpness of the picture (luma / blur checks)

Run with the vision environment:

    .venv-vision/Scripts/python scripts/calibrate_gate_coco.py --max-images 1500

Needs data/coco/annotations_trainval2017.zip (downloaded from cocodataset.org).
Images are fetched one by one from images.cocodataset.org into data/coco/val2017.
Output: reports/gate_calibration_coco.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from tracecart.config import Config  # noqa: E402

GROCERY = ["bottle", "cup", "wine glass", "bowl", "banana", "apple", "orange", "broccoli",
           "carrot", "sandwich", "pizza", "donut", "cake", "handbag", "backpack"]
COCO = ROOT / "data" / "coco"


def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((c - m) / d, 4), round((c + m) / d, 4)]


def rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def load_annotations():
    with zipfile.ZipFile(COCO / "annotations_trainval2017.zip") as z:
        data = json.loads(z.read("annotations/instances_val2017.json"))
    cats = {c["id"]: c["name"] for c in data["categories"]}
    images = {im["id"]: im for im in data["images"]}
    gt = defaultdict(list)
    for a in data["annotations"]:
        x, y, w, h = a["bbox"]
        gt[a["image_id"]].append({"cls": cats[a["category_id"]], "box": [x, y, x + w, y + h], "crowd": a["iscrowd"]})
    return images, gt


def fetch(im: dict) -> Path:
    p = COCO / "val2017" / im["file_name"]
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(im["coco_url"], headers={"User-Agent": "tracecart-research/1.0"})
        p.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return p


def main(max_images: int, seed: int) -> None:
    from ultralytics import YOLO

    cfg = Config.from_yaml(ROOT / "configs" / "policy.yaml")
    images, gt = load_annotations()
    ids = sorted(i for i in images if any(g["cls"] in GROCERY and not g["crowd"] for g in gt[i]))
    random.Random(seed).shuffle(ids)
    ids = ids[:max_images]
    print(f"{len(ids)} images with grocery/bag objects; fetching", flush=True)
    t0 = time.perf_counter()
    with ThreadPoolExecutor(8) as ex:
        paths = list(ex.map(lambda i: fetch(images[i]), ids))
    print(f"fetched in {time.perf_counter() - t0:.0f} s", flush=True)

    model = YOLO(str(ROOT / "data" / "models" / "yolov8n.pt"))
    preds = []          # one row per detection of a grocery class
    n_gt = defaultdict(int)
    gt_found = {0.25: defaultdict(int), cfg.det_conf_min: defaultdict(int)}
    t0 = time.perf_counter()
    for k, (iid, path) in enumerate(zip(ids, paths)):
        img = cv2.imread(str(path))
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        scale = 640 / max(gray.shape)
        small = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
        luma = float(gray.mean())
        blur = float(cv2.Laplacian(small, cv2.CV_64F).var())
        g_all = gt[iid]
        persons = sum(g["cls"] == "person" for g in g_all)
        res = model.predict(img, conf=0.05, imgsz=640, verbose=False)[0]
        dets = [{"cls": res.names[int(b.cls)], "conf": float(b.conf), "box": [float(v) for v in b.xyxy[0]]}
                for b in res.boxes]
        for cls in GROCERY:
            g = [x for x in g_all if x["cls"] == cls]
            real = [x for x in g if not x["crowd"]]
            n_gt[cls] += len(real)
            used = set()
            for d in sorted((d for d in dets if d["cls"] == cls), key=lambda d: -d["conf"]):
                best, bj = 0.0, -1
                for j, x in enumerate(g):
                    if j in used:
                        continue
                    v = iou(d["box"], x["box"])
                    if v > best:
                        best, bj = v, j
                if best >= 0.5:
                    used.add(bj)
                    if g[bj]["crowd"]:
                        continue  # matched a crowd region: neither right nor wrong
                    for th in gt_found:
                        if d["conf"] >= th:
                            gt_found[th][cls] += 1
                    ok = True
                else:
                    ok = False
                bw, bh = d["box"][2] - d["box"][0], d["box"][3] - d["box"][1]
                preds.append({"cls": cls, "conf": d["conf"], "ok": ok, "persons": persons, "luma": luma,
                              "blur": blur, "area": bw * bh / (img.shape[0] * img.shape[1])})
        if (k + 1) % 250 == 0:
            print(f"{k + 1} images, {len(preds)} detections", flush=True)
    infer_s = time.perf_counter() - t0

    th = cfg.det_conf_min
    above = [p for p in preds if p["conf"] >= th]
    band = [p for p in preds if 0.25 <= p["conf"] < th]
    low = [p for p in preds if p["conf"] < 0.25]
    bins = []
    edges = [0.05, 0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 1.01]
    for a, b in zip(edges, edges[1:]):
        s = [p for p in preds if a <= p["conf"] < b]
        bins.append({"lo": a, "hi": min(b, 1.0), **rate(sum(p["ok"] for p in s), len(s))})

    def by(key, buckets):
        out = []
        for name, f in buckets:
            s = [p for p in above if f(p[key])]
            out.append({"bucket": name, **rate(sum(p["ok"] for p in s), len(s))})
        return out

    total_gt = sum(n_gt.values())
    per_class = []
    for cls in GROCERY:
        s = [p for p in above if p["cls"] == cls]
        per_class.append({"cls": cls, "gt": n_gt[cls], "precision": rate(sum(p["ok"] for p in s), len(s)),
                          "recall": rate(gt_found[th][cls], n_gt[cls])})
    out = {
        "dataset": "COCO val2017, images containing grocery or bag objects (human-labelled boxes)",
        "source": "https://cocodataset.org (annotations CC BY 4.0; images under their Flickr licences)",
        "detector": "YOLOv8n (COCO-pretrained, not fine-tuned), CPU, imgsz 640",
        "seed": seed, "n_images": len(ids), "n_gt_objects": total_gt, "n_detections": len(preds),
        "ms_per_image": round(1000 * infer_s / max(1, len(ids)), 1),
        "classes": GROCERY, "iou_match": 0.5,
        "det_conf_min": th,
        "precision_above_gate": rate(sum(p["ok"] for p in above), len(above)),
        "precision_band_025_to_gate": rate(sum(p["ok"] for p in band), len(band)),
        "precision_below_025": rate(sum(p["ok"] for p in low), len(low)),
        "recall_at_gate": rate(sum(gt_found[th].values()), total_gt),
        "recall_at_025": rate(sum(gt_found[0.25].values()), total_gt),
        "precision_by_confidence": bins,
        "precision_by_people": by("persons", [("0 to 1 people", lambda v: v <= 1), ("2 to 3 people", lambda v: 2 <= v <= 3),
                                              ("4 or more people", lambda v: v >= 4)]),
        "precision_by_light": by("luma", [(f"dark (below {cfg.luma_min:.0f})", lambda v: v < cfg.luma_min),
                                          ("normal", lambda v: cfg.luma_min <= v <= cfg.luma_max),
                                          (f"glare (above {cfg.luma_max:.0f})", lambda v: v > cfg.luma_max)]),
        "precision_by_sharpness": by("blur", [(f"blurry (below {cfg.blur_var_min:.0f})", lambda v: v < cfg.blur_var_min),
                                              ("medium (50 to 200)", lambda v: cfg.blur_var_min <= v < 200),
                                              ("sharp (200 or more)", lambda v: v >= 200)]),
        "precision_by_size": by("area", [("tiny (under 0.5% of frame)", lambda v: v < 0.005),
                                         ("small (0.5% to 3%)", lambda v: 0.005 <= v < 0.03),
                                         ("large (3% or more)", lambda v: v >= 0.03)]),
        "per_class": per_class,
        "thresholds": {"det_conf_min": th, "n_persons_max": cfg.n_persons_max, "luma_min": cfg.luma_min,
                       "luma_max": cfg.luma_max, "blur_var_min": cfg.blur_var_min},
        "caveat": "COCO photos are not store CCTV. This measures how trustworthy the detector's output is under each "
                  "condition the gate checks; it does not measure theft detection.",
    }
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "gate_calibration_coco.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("n_images", "n_detections", "precision_above_gate", "precision_band_025_to_gate",
                                           "precision_below_025", "recall_at_gate", "precision_by_people")}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-images", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    main(a.max_images, a.seed)
