"""Render a synthetic top-down table clip to test the live camera page without a webcam.

    python scripts/make_live_test_video.py
    then open http://localhost:8000/live?src=/static/media/live_test.mp4

Script of the clip (seconds):
  0-2.5   still table, items on the left (shelf)        -> page learns the table
  2.5-7   hand carries the red box shelf -> cart         -> "Added to cart"
  9-13.5  hand carries the yellow box shelf -> cart      -> "Added to cart"
  15-18.5 hand brings a green box in from outside        -> "Not from the shelf"
  20-24.5 hand takes the red box cart -> shelf           -> "Removed from cart"
"""

import subprocess
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "static" / "media" / "live_test.mp4"
W, H, FPS = 1280, 720, 30

rng = np.random.default_rng(3)
table = np.full((H, W, 3), (150, 170, 185), np.uint8)
table = cv2.add(table, rng.integers(0, 18, (H, W, 3), dtype=np.uint8))
for x in range(0, W, 160):
    cv2.line(table, (x, 0), (x, H), (140, 158, 172), 2)
table = cv2.GaussianBlur(table, (3, 3), 0)

items = {  # name: [x, y, w, h, colour BGR]
    "red": [260, 200, 120, 90, (40, 40, 210)],
    "yellow": [300, 450, 100, 130, (40, 200, 230)],
    "blue": [120, 330, 90, 90, (200, 110, 40)],
}
green = [0, 0, 110, 80, (60, 170, 60)]
HOME = (640, 820)  # the hand rests below the frame


def lerp(a, b, u):
    u = max(0.0, min(1.0, u))
    u = u * u * (3 - 2 * u)
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)


def move(t, t0, item_from, item_to):
    """Hand path for one carry: reach (1 s), grab (.5), carry (1.4), release (.4), leave (1.2)."""
    k = [t0, t0 + 1.0, t0 + 1.5, t0 + 2.9, t0 + 3.3, t0 + 4.5]
    if t < k[0] or t > k[5]:
        return None, False
    if t < k[1]:
        return lerp(HOME, item_from, (t - k[0]) / 1.0), False
    if t < k[2]:
        return item_from, True
    if t < k[3]:
        return lerp(item_from, item_to, (t - k[2]) / 1.4), True
    if t < k[4]:
        return item_to, False
    return lerp(item_to, HOME, (t - k[4]) / 1.2), False


def draw_item(img, it, cx=None, cy=None):
    x, y, w, h, c = it
    if cx is not None:
        x, y = int(cx - w / 2), int(cy - h / 2)
    cv2.rectangle(img, (x + 6, y + 6), (x + w + 6, y + h + 6), (110, 125, 135), -1)  # shadow
    cv2.rectangle(img, (x, y), (x + w, y + h), c, -1)
    cv2.rectangle(img, (x + 10, y + 10), (x + w - 10, y + 22), (245, 245, 245), -1)  # label stripe


def draw_hand(img, p):
    x, y = int(p[0]), int(p[1])
    cv2.line(img, (x, y), (int(HOME[0] + (x - HOME[0]) * 0.3), H + 80), (120, 150, 200), 70)  # arm (sleeve)
    cv2.circle(img, (x, y), 46, (140, 175, 225), -1)  # hand (skin)


def centre(it):
    return (it[0] + it[2] / 2, it[1] + it[3] / 2)


carries = [  # (start, item, from, to)
    (2.5, "red", None, (980, 260)),
    (9.0, "yellow", None, (1020, 500)),
    (20.0, "red", (980, 260), (300, 245)),
]
proc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-movflags", "+faststart", str(OUT)], stdin=subprocess.PIPE)
state = {k: list(v) for k, v in items.items()}
green_placed = False
for f in range(int(26 * FPS)):
    t = f / FPS
    img = table.copy()
    hand, held = None, None
    for t0, name, frm, to in carries:
        src = frm or centre(items[name])
        p, carrying = move(t, t0, src, to)
        if p is not None:
            hand = p
            if carrying:
                held = name
            elif t > t0 + 2.9:  # released: the item now sits at the destination
                it = state[name]
                it[0], it[1] = int(to[0] - it[2] / 2), int(to[1] - it[3] / 2)
    # green box arrives from outside the frame into the cart
    gp, gcarry = move(t, 15.0, (1150, 820), (1000, 640 - 60))
    if gp is not None:
        if t < 15.0 + 1.5:
            gp_draw = None
        hand = gp
        if t >= 15.0 and t < 15.0 + 2.9:
            held = "green"
            green[0], green[1] = int(gp[0] - green[2] / 2), int(gp[1] - green[3] / 2)
        elif t >= 15.0 + 2.9:
            green_placed = True
            green[0], green[1] = 1000 - 55, 580 - 40
    for name, it in state.items():
        if name != held:
            draw_item(img, it)
    if green_placed and held != "green":
        draw_item(img, green)
    if held == "green":
        draw_item(img, green)
    elif held:
        draw_item(img, state[held], hand[0], hand[1])
    if hand is not None:
        draw_hand(img, hand)
    proc.stdin.write(img.tobytes())
proc.stdin.close()
proc.wait()
print(OUT, round(OUT.stat().st_size / 1e6, 2), "MB")
