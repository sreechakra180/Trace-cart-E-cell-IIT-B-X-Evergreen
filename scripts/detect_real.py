"""Run YOLOv8n + ByteTrack on real store footage and score every shot with
TraceCart's evidence-quality gate.

Run with the isolated vision environment (ultralytics lives only there):

    .venv-vision/Scripts/python scripts/detect_real.py data/real/kadena_commissary.webm kadena
    .venv-vision/Scripts/python scripts/detect_real.py <video> <name> --seconds 75 --width 640         --license "Public domain (CDC, via Wikimedia Commons)" --title "..." --page <url>

Outputs
  app/static/media/<name>.mp4                 browser-playable H.264 copy (15 fps)
  app/static/media/<name>_detections.json     per-frame boxes, track ids, quality, shots
"""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tracecart.config import Config  # noqa: E402
from tracecart.quality_gate import evaluate_quality  # noqa: E402

ITEM_CLASSES = {
    "bottle", "cup", "wine glass", "bowl", "banana", "apple", "orange", "broccoli",
    "carrot", "sandwich", "pizza", "donut", "cake", "handbag", "backpack", "suitcase",
    "cell phone", "book", "vase", "scissors", "teddy bear", "toothbrush",
}
KEEP = ITEM_CLASSES | {"person"}
FPS_OUT = 15
WIDTH_OUT = 960
SECONDS = 60


def transcode(src: Path, dst: Path, seconds: int = SECONDS, width: int = WIDTH_OUT) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-i", str(src), "-t", str(seconds),
        "-vf", f"scale={width}:-2,fps={FPS_OUT}", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "26", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(dst),
    ], check=True)


def main(src: str, name: str, seconds: int = SECONDS, width: int = WIDTH_OUT,
         license: str = "Public domain (U.S. Marine Corps video, via Wikimedia Commons)",
         title: str = "", page: str = "") -> None:
    from ultralytics import YOLO

    src_p = Path(src)
    media = ROOT / "app" / "static" / "media"
    mp4 = media / f"{name}.mp4"
    transcode(src_p, mp4, seconds, width)

    model = YOLO(str(ROOT / "data" / "models" / "yolov8n.pt"))
    cap = cv2.VideoCapture(str(mp4))
    W, H = int(cap.get(3)), int(cap.get(4))
    frames, prev_hist, shot = [], None, 0
    t0 = time.perf_counter()
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = i / FPS_OUT
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        hist = cv2.calcHist([cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)], [0, 1], None, [32, 32], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        cut = prev_hist is not None and cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA) > 0.28
        if cut:
            shot += 1
        prev_hist = hist
        res = model.track(frame, persist=not cut, tracker="bytetrack.yaml", conf=0.25, verbose=False, imgsz=640)[0]
        dets = []
        if res.boxes is not None:
            for b in res.boxes:
                cls = res.names[int(b.cls)]
                if cls not in KEEP:
                    continue
                x1, y1, x2, y2 = (float(v) for v in b.xyxy[0])
                dets.append({
                    "cls": cls, "conf": round(float(b.conf), 3),
                    "box": [round(x1), round(y1), round(x2), round(y2)],
                    "id": int(b.id) if b.id is not None else None,
                })
        frames.append({
            "t": round(t, 3), "shot": shot, "cut": bool(cut),
            "luma": round(float(gray.mean()), 1),
            "blur": round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1),
            "dets": dets,
        })
        i += 1
    elapsed = time.perf_counter() - t0

    # Evidence-quality gate per shot, using the engine's own gate and thresholds.
    cfg = Config.from_yaml(ROOT / "configs" / "policy.yaml")
    shots = []
    for s in sorted({f["shot"] for f in frames}):
        fs = [f for f in frames if f["shot"] == s]
        items = [d for f in fs for d in f["dets"] if d["cls"] in ITEM_CLASSES]
        persons_per_frame = [sum(d["cls"] == "person" for d in f["dets"]) for f in fs]
        ids = {d["id"] for d in items if d["id"] is not None}
        longest = 0
        for tid in ids:
            longest = max(longest, sum(any(d["id"] == tid for d in f["dets"]) for f in fs))
        det_conf = statistics.median([d["conf"] for d in items]) if items else 0.0
        n_persons = int(np.percentile(persons_per_frame, 90)) if persons_per_frame else 0
        luma = statistics.mean(f["luma"] for f in fs)
        blur = float(np.percentile([f["blur"] for f in fs], 10))
        continuity = (longest / len(fs)) if fs else 0.0
        q = evaluate_quality(
            det_conf_median=det_conf, track_continuity=min(1.0, continuity), gap_max_s=0.2,
            n_frames=longest, n_persons_max=n_persons, luma_mean=luma, blur_var_min=blur,
            timestamps_valid=True, fps_unreliable=False, watermark=None, t_ref=0.0, cfg=cfg,
            has_feed_gap=False,
        )
        failed = [f for f in q.failed if f not in ("feed_unhealthy",)]
        shots.append({
            "shot": s, "t_start": fs[0]["t"], "t_end": fs[-1]["t"],
            "item_tracks": len(ids), "items_seen": sorted({d["cls"] for d in items}),
            "det_conf_median": round(det_conf, 3), "persons_p90": n_persons,
            "luma_mean": round(luma, 1), "blur_p10": round(blur, 1),
            "longest_item_track_frames": longest, "track_continuity": round(min(1.0, continuity), 3),
            "gate_pass": not failed, "gate_failed": failed,
        })

    out = {
        "name": name,
        "source": src_p.name,
        "title": title or src_p.stem,
        "page": page,
        "license": license,
        "detector": "YOLOv8n (COCO) + ByteTrack, CPU",
        "fps": FPS_OUT, "width": W, "height": H,
        "processing_s": round(elapsed, 2),
        "ms_per_frame": round(1000 * elapsed / max(1, len(frames)), 1),
        "frames": frames,
        "shots": shots,
        "thresholds": {
            "det_conf_min": cfg.det_conf_min, "track_continuity_min": cfg.track_continuity_min,
            "n_frames_min": cfg.n_frames_min, "n_persons_max": cfg.n_persons_max,
            "luma_min": cfg.luma_min, "luma_max": cfg.luma_max, "blur_var_min": cfg.blur_var_min,
        },
    }
    (media / f"{name}_detections.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"{len(frames)} frames, {len(shots)} shots, {out['ms_per_frame']} ms/frame")
    for s in shots:
        print(s["shot"], s["t_start"], s["t_end"], s["items_seen"], s["persons_p90"], s["gate_pass"], s["gate_failed"])


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("name")
    ap.add_argument("--seconds", type=int, default=SECONDS)
    ap.add_argument("--width", type=int, default=WIDTH_OUT)
    ap.add_argument("--license", default="Public domain (U.S. Marine Corps video, via Wikimedia Commons)")
    ap.add_argument("--title", default="")
    ap.add_argument("--page", default="")
    a = ap.parse_args()
    main(a.src, a.name, a.seconds, a.width, a.license, a.title, a.page)
