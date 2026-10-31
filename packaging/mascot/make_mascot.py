"""Builds Mingo's mascot from the drawing: background removed, pupils redrawn so they can look left and right.

Usage (needs numpy, scipy, pillow): python packaging/mascot/make_mascot.py packaging/mascot/mascot-source.jpg mingo 22
then copy mingo.webp and mingo.png to mingo/ui/ and rebuild packaging/mingo.ico from mingo.png.
"""
import sys
from PIL import Image
import numpy as np
from scipy import ndimage

src = np.asarray(Image.open(sys.argv[1]).convert("RGB")).astype(float)
H, W, _ = src.shape
r, g, b = src[..., 0], src[..., 1], src[..., 2]
lum = 0.299 * r + 0.587 * g + 0.114 * b
sat = src.max(-1) - src.min(-1)
bg = np.array([240.0, 241.0, 236.0])

# eyes: the non-pink regions around the two pupils
dark = (r < 60) & (g < 60) & (b < 60)
lab, n = ndimage.label(dark)
sizes = ndimage.sum(dark, lab, range(1, n + 1))
pupils = [i + 1 for i, s in enumerate(sizes) if s > 1500]
notpink = (r - g) < 35
nlab, _ = ndimage.label(notpink)
eyes = []
for p in pupils:
    ys, xs = np.where(lab == p)
    cy, cx = int(ys.mean()), int(xs.mean())
    eye = nlab == nlab[cy, cx]
    white = eye & (lum > 170)
    pupil = ndimage.binary_dilation(lab == p, iterations=3)
    interior = ndimage.binary_fill_holes(white | pupil) & ~(eye & (lum < 170) & ~pupil)
    interior = ndimage.binary_fill_holes(interior)
    eyes.append({"cx": cx, "cy": cy, "interior": interior, "pupil": lab == p})
    yy, xx = np.where(interior)
    print("eye", cx, cy, "white x", xx.min(), xx.max(), "y", yy.min(), yy.max(), file=sys.stderr)
eye_any = np.zeros((H, W), bool)
for e in eyes:
    eye_any |= e["interior"]

# background: light and grey, outside the eyes -> transparent, edges soft
a_col = np.clip(((r - g) - 22) / 35, 0, 1)  # pink: the shadow and paper are grey or barely warm
a_dark = np.clip((150 - lum) / 50, 0, 1)
alpha = np.maximum(a_col, a_dark)
alpha[eye_any] = 1
# the eye outline ring (dark) is already opaque; fill body holes that are pink-ish
alpha = ndimage.grey_closing(alpha, size=(2, 2))
rgb = src.copy()
a3 = alpha[..., None]
safe = np.where(a3 > 0.02, a3, 1)
rgb = np.clip((rgb - (1 - a3) * bg) / safe, 0, 255)  # take the background colour out of the soft edges

# eyes without pupils
white_col = np.array([249.0, 250.0, 247.0])
for e in eyes:
    rgb[e["interior"]] = white_col

# the pupil sprite: the right eye's pupil (not covered by hair), with its highlights
R = 47
e0 = max(eyes, key=lambda e: e["pupil"].sum())
cy, cx = e0["cy"], e0["cx"]
yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
dist = np.sqrt(xx ** 2 + yy ** 2)
sprite_a = np.clip(R - dist, 0, 1) * (np.asarray(Image.open(sys.argv[1]).convert("L"))[cy - R:cy + R + 1, cx - R:cx + R + 1] < 200)
sprite_rgb = src[cy - R:cy + R + 1, cx - R:cx + R + 1]
# keep the highlights inside the pupil: everything within the dark disc's radius
disc = dist <= 44
sprite_a = np.where(disc, np.clip(44.5 - dist, 0, 1), 0)

base = np.dstack([rgb, alpha * 255]).astype(np.uint8)
ys, xs = np.where(alpha > 0.05)
box = (xs.min() - 4, ys.min() - 4, xs.max() + 5, ys.max() + 5)


def frame(dx, dy=0, size=256):
    out = base.copy().astype(float)
    for e in eyes:
        px, py = e["cx"] + int(round(dx)), e["cy"] + int(round(dy))
        y0, x0 = py - R, px - R
        region = out[y0:y0 + 2 * R + 1, x0:x0 + 2 * R + 1]
        clip = e["interior"][y0:y0 + 2 * R + 1, x0:x0 + 2 * R + 1]
        a = (sprite_a * clip)[..., None]
        region[..., :3] = region[..., :3] * (1 - a) + sprite_rgb * a
    img = Image.fromarray(out.astype(np.uint8), "RGBA").crop(box)
    side = max(img.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.alpha_composite(img, ((side - img.width) // 2, (side - img.height) // 2))
    return sq.resize((size, size), Image.LANCZOS)


def ease(t):
    return t * t * (3 - 2 * t)


if __name__ == "__main__" and sys.argv[2] != "sheet":
    out = sys.argv[2]
    MAX = float(sys.argv[3]) if len(sys.argv) > 3 else 22
    frames, durations = [], []

    def glide(a, b, steps):
        for i in range(1, steps + 1):
            frames.append(frame(a + (b - a) * ease(i / steps))); durations.append(40)

    def hold(x, ms):
        frames.append(frame(x)); durations.append(ms)

    hold(0, 1800)
    glide(0, MAX, 8); hold(MAX, 900)
    glide(MAX, -MAX, 14); hold(-MAX, 900)
    glide(-MAX, 0, 8)
    frames[0].save(f"{out}.webp", save_all=True, append_images=frames[1:], duration=durations, loop=0,
                   lossless=False, quality=90, method=6)
    static = frame(0)
    static.save(f"{out}.png")
    print(len(frames), "frames", file=sys.stderr)


def gaze_sheet(path: str, size: int = 64, steps: int = 5, max_x: float = 22, max_y: float = 14) -> None:
    """A grid of the mascot looking everywhere (left to right in the rows, up to down in the columns): the island
    shows the one looking at the mouse pointer. Usage: python make_mascot.py <source.jpg> sheet <out.png>"""
    sheet = Image.new("RGBA", (size * steps, size * steps), (0, 0, 0, 0))
    for row in range(steps):
        for col in range(steps):
            dx = -max_x + 2 * max_x * col / (steps - 1)
            dy = -max_y + 2 * max_y * row / (steps - 1)
            sheet.alpha_composite(frame(dx, dy, size), (col * size, row * size))
    sheet.save(path, optimize=True)


if __name__ == "__main__" and len(sys.argv) > 3 and sys.argv[2] == "sheet":
    gaze_sheet(sys.argv[3])
