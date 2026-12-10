"""Pool the per-video detection files into one evidence-gate summary.

    python scripts/build_corpus.py

Reads app/static/media/*_detections.json (written by scripts/detect_real.py)
and writes app/static/media/corpus.json: per-video and pooled shot counts,
gate pass rates and the reasons shots were rejected.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEDIA = ROOT / "app" / "static" / "media"

REASON = {
    "det_conf_median": "Detector unsure of the item",
    "track_continuity": "Item track broken",
    "n_frames": "Item seen too briefly",
    "n_persons_max": "More than one person in view",
    "frame_quality_luma": "Too dark or too bright",
    "frame_quality_blur": "Too blurry",
}


def main() -> None:
    videos, reasons, all_shots = [], Counter(), []
    for p in sorted(MEDIA.glob("*_detections.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        name = d.get("name") or p.stem.replace("_detections", "")
        shots = d["shots"]
        frames = d["frames"]
        seconds = len(frames) / d["fps"]
        passed = [s for s in shots if s["gate_pass"]]
        pass_s = sum(s["t_end"] - s["t_start"] + 1 / d["fps"] for s in passed)
        for s in shots:
            for r in s["gate_failed"]:
                reasons[r] += 1
        all_shots += shots
        videos.append({
            "name": name, "title": d.get("title") or d["source"], "page": d.get("page", ""),
            "license": d["license"], "video": f"/static/media/{name}.mp4",
            "detections": f"/static/media/{name}_detections.json",
            "seconds": round(seconds, 1), "frames": len(frames),
            "boxes": sum(len(f["dets"]) for f in frames),
            "shots": len(shots), "shots_pass": len(passed),
            "seconds_pass": round(pass_s, 1),
            "ms_per_frame": d["ms_per_frame"],
            "frames_crowded": sum(1 for f in frames if sum(x["cls"] == "person" for x in f["dets"]) >= 2),
        })
    n = len(all_shots)
    out = {
        "detector": "YOLOv8n (COCO-pretrained) + ByteTrack, CPU",
        "n_videos": len(videos),
        "seconds": round(sum(v["seconds"] for v in videos), 1),
        "frames": sum(v["frames"] for v in videos),
        "boxes": sum(v["boxes"] for v in videos),
        "shots": n,
        "shots_pass": sum(v["shots_pass"] for v in videos),
        "seconds_pass": round(sum(v["seconds_pass"] for v in videos), 1),
        "frames_crowded": sum(v["frames_crowded"] for v in videos),
        "reject_reasons": [
            {"code": k, "label": REASON.get(k, k), "shots": c, "share": round(c / n, 4) if n else 0}
            for k, c in reasons.most_common()
        ],
        "videos": videos,
    }
    (MEDIA / "corpus.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"{out['n_videos']} videos, {out['seconds']} s, {out['frames']} frames, {out['boxes']} boxes, "
          f"{out['shots_pass']}/{n} shots pass")
    for r in out["reject_reasons"]:
        print(f"  {r['label']}: {r['shots']} shots ({100 * r['share']:.0f}%)")


if __name__ == "__main__":
    main()
