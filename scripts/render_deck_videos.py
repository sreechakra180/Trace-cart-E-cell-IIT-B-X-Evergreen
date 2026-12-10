"""Render the pitch-deck videos with TraceCart's overlays burned in.

    python scripts/render_deck_videos.py

Writes deck/media/merl_item.mp4 (real store camera, MERL test video 34_1: the
pick, the gap the item left on the shelf, the item followed in hand) and
deck/media/rig_chain.mp4 (test rig: shelf -> bag -> scan log -> decision).
Needs the MERL videos in data/merl and scripts/merl_picks.py + merl_items.py run.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "deck" / "media"
FONT = "C:/Windows/Fonts/segoeui.ttf"
FONT_B = "C:/Windows/Fonts/segoeuib.ttf"

BLUE, RED, GREEN, AMBER, YELLOW, INK = (79, 140, 255), (230, 70, 60), (11, 160, 100), (200, 130, 0), (255, 209, 102), (10, 21, 32)


def font(size, bold=False):
    try:
        return ImageFont.truetype(FONT_B if bold else FONT, size)
    except OSError:
        return ImageFont.load_default()


def tag(d: ImageDraw.ImageDraw, xy, text, bg, size=22, fg=(255, 255, 255)):
    f = font(size, True)
    x, y = xy
    l, t, r, b = d.textbbox((x, y), text, font=f)
    d.rounded_rectangle((l - 8, t - 5, r + 8, b + 5), 6, fill=bg)
    d.text((x, y), text, font=f, fill=fg)


def bar(img: Image.Image, title, sub):
    """Caption band at the bottom of the frame."""
    d = ImageDraw.Draw(img, "RGBA")
    W, H = img.size
    d.rectangle((0, H - 74, W, H), fill=(10, 21, 32, 225))
    d.text((22, H - 68), title, font=font(26, True), fill=(255, 255, 255))
    d.text((22, H - 34), sub, font=font(19), fill=(190, 205, 220))


def writer(path, w, h, fps):
    return subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-preset", "medium", "-movflags", "+faststart", str(path)],
        stdin=subprocess.PIPE)


def render_merl(video="34_1", t_from=15.0, t_to=41.5):
    doc = json.loads((ROOT / "app/static/media/merl" / f"{video}.json").read_text(encoding="utf-8"))
    cap = cv2.VideoCapture(str(ROOT / "data/merl" / f"{video}_crop.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    W, H = 920, 680
    out = writer(OUT / "merl_item.mp4", W, H + 0, 15)
    cap.set(cv2.CAP_PROP_POS_MSEC, t_from * 1000)
    zone = [tuple(p) for p in doc["shelf_zone"]]
    k = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        t = t_from + k / fps
        k += 1
        if t > t_to:
            break
        if k % 2:  # 15 fps out
            continue
        img = Image.fromarray(cv2.cvtColor(cv2.resize(f, (W, H)), cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(img, "RGBA")
        cur = next((p for p in doc["pred"] if p["t0"] - 0.05 <= t <= p["t1"] + 3.2), None)
        active = cur is not None and t <= cur["t1"]
        if active:
            d.polygon(zone, fill=(79, 140, 255, 45))
        d.line(zone + [zone[0]], fill=BLUE if active else (150, 165, 185), width=3)
        tag(d, (zone[0][0] + 8, zone[0][1] + 6), "Shelf zone", (10, 21, 32))
        title, sub = "Real store camera (MERL Shopping Dataset, test video)", "TraceCart watches the shelf, not the person"
        if cur:
            n = len(cur["path"])
            pts = [tuple(p) for i, p in enumerate(cur["path"]) if cur["t0"] + (cur["t1"] - cur["t0"]) * i / max(1, n - 1) <= t]
            if len(pts) > 1 and active:
                d.line(pts, fill=YELLOW, width=5)
                d.ellipse((pts[-1][0] - 9, pts[-1][1] - 9, pts[-1][0] + 9, pts[-1][1] + 9), fill=YELLOW)
            if active:
                tag(d, (zone[0][0] + 8, zone[2][1] + 14), f"Hand in the shelf since {cur['t0']:.1f} s", (31, 87, 224))
                title, sub = "1. Hand reaches into the shelf", "Motion inside the shelf zone starts a pick"
            else:
                if cur.get("taken_box"):
                    x1, y1, x2, y2 = cur["taken_box"]
                    d.rectangle((x1, y1, x2, y2), fill=(230, 70, 60, 60), outline=RED, width=5)
                    tag(d, (x1, max(4, y1 - 36)), "Item taken from here", (196, 39, 31))
                seen = [c for c in cur.get("carry", []) if c[0] <= t]
                if seen:
                    ctr = lambda c: ((c[1] + c[3]) / 2, (c[2] + c[4]) / 2)
                    start = ((cur["taken_box"][0] + cur["taken_box"][2]) / 2, (cur["taken_box"][1] + cur["taken_box"][3]) / 2) if cur.get("taken_box") else ctr(seen[0])
                    d.line([start] + [ctr(c) for c in seen], fill=YELLOW, width=5)
                    c = seen[-1]
                    d.rectangle((c[1], c[2], c[3], c[4]), outline=YELLOW, width=5)
                    tag(d, (c[1], min(H - 110, c[4] + 8)), "Item in hand, followed", (122, 83, 0))
                title = f"2. Item out of the shelf at {cur['t1']:.1f} s: TraceCart records where and when"
                sub = "Shelf compared before vs after: the red box is the gap the item left"
        lab = next((x for x in doc["truth"] if x["t0"] <= t <= x["t1"]), None)
        tag(d, (W - 285, 14), "Human label: picking" if lab else "Human label: none", (11, 122, 83) if lab else (60, 72, 86), 20)
        tag(d, (14, 14), f"{t:5.1f} s", (10, 21, 32), 20)
        bar(img, title, sub)
        out.stdin.write(np.asarray(img).tobytes())
    out.stdin.close()
    out.wait()


def render_rig(rig: dict):
    cap = cv2.VideoCapture(str(ROOT / "app/static" / rig["video"].lstrip("/").replace("static/", "")))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
    W, H = rig["width"], rig["height"]
    out = writer(OUT / "rig_chain.mp4", W, H, 30)
    ev = rig["events"][0]
    boxes = {}
    for b in rig["boxes"]:
        boxes.setdefault(round(b["t"] * 30), b)
    trail = []

    def draw(i, phase, scanned):
        img = Image.fromarray(frames[min(i, len(frames) - 1)])
        d = ImageDraw.Draw(img, "RGBA")
        t = i / 30
        for name, z, col, lbl in (("Z_PICK", rig["zones"]["Z_PICK"], BLUE, "Shelf (pick zone)"), ("Z_BAG", rig["zones"]["Z_BAG"], GREEN, "Bag zone")):
            pts = [tuple(p) for p in z]
            d.line(pts + [pts[0]], fill=col, width=3)
            tag(d, (pts[0][0] + 6, pts[0][1] + 6), lbl, col)
        b = boxes.get(i)
        if b and phase == "play":
            x1, y1, x2, y2 = b["box"]
            trail.append(((x1 + x2) / 2, (y1 + y2) / 2))
        if len(trail) > 1:
            d.line(trail, fill=YELLOW, width=5)
        if b or phase != "play":
            bb = b or boxes[max(boxes)]
            x1, y1, x2, y2 = bb["box"]
            d.rectangle((x1, y1, x2, y2), outline=YELLOW, width=4)
            tag(d, (x1, max(4, y1 - 34)), f"{bb['cls']} #{bb['id']} {int(bb['conf'] * 100)}%", (122, 83, 0), 20)
        if t >= ev["t_pick"]:
            tag(d, (110, 392), f"Picked at {ev['t_pick']:.1f} s", (31, 87, 224), 20)
        if t >= ev["t_bag"] or phase != "play":
            tag(d, (700, 268), f"In bag at {ev['t_bag']:.1f} s", (11, 122, 83), 20)
        if phase == "play":
            bar(img, "Camera: item picked, item into bag", "Live OpenCV pipeline on the test rig (rendered scene)")
        else:
            d.rectangle((560, 20, W - 20, 230), fill=(10, 21, 32, 235))
            d.text((580, 30), "Phone scan log", font=font(22, True), fill=(255, 255, 255))
            if scanned:
                d.text((580, 66), "bottle scanned at 1.9 s", font=font(22), fill=(190, 205, 220))
                tag(d, (580, 120), "MATCHED", (11, 122, 83), 34)
                d.text((580, 178), "Picked, bagged and paid", font=font(20), fill=(190, 205, 220))
                bar(img, "Shopper scanned it: MATCHED, no alert", "Same video, same engine; only the scan log differs")
            else:
                d.text((580, 66), "no scan for this item", font=font(22), fill=(255, 160, 150))
                tag(d, (580, 120), "REVIEW  (rule R20)", (196, 39, 31), 34)
                d.text((580, 178), "Clear video, item in bag, never paid", font=font(20), fill=(190, 205, 220))
                bar(img, "Shopper did not scan it: REVIEW, with the evidence", "A staff member checks gently; the packet shows the clip and the rule")
        return img

    for rep in range(2):  # play twice at half speed
        trail.clear()
        for i in range(len(frames)):
            img = draw(i, "play", False)
            for _ in range(2):
                out.stdin.write(np.asarray(img).tobytes())
    for scanned in (False, True):
        img = draw(len(frames) - 1, "decide", scanned)
        for _ in range(30 * 3):
            out.stdin.write(np.asarray(img).tobytes())
    out.stdin.close()
    out.wait()


if __name__ == "__main__":
    import sys
    import urllib.request
    OUT.mkdir(parents=True, exist_ok=True)
    render_merl()
    rig = json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/proof/rig?scanned=false"))
    render_rig(rig)
    for p in sorted(OUT.glob("*.mp4")):
        print(p.name, round(p.stat().st_size / 1e6, 2), "MB")
