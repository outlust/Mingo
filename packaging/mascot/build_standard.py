"""Build the UI assets from the approved portrait and Mingo's supplied video.

Offline asset preparation only; requires Pillow and ffmpeg, never runs in the app.
The video matte is specific to the pink character in mingo_explain.mp4.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat


def channel_mask(rgb):
    r, g, b = rgb.split()
    return ImageChops.multiply(
        ImageChops.subtract(r, g).point(lambda v: 255 if v > 38 else 0),
        ImageChops.subtract(b, g).point(lambda v: 255 if v > 14 else 0))


def matte(rgb):
    """Pink silhouette with enclosed eyes; excludes the desk/laptop."""
    pink = channel_mask(rgb).filter(ImageFilter.MedianFilter(3))
    # The eyes are warm ivory in the footage, so color-keying their whites fails.
    # Recover enclosed regions topologically instead of keying the face by hue.
    outside = pink.copy()
    ImageDraw.floodfill(outside, (0, 0), 128)
    holes = outside.point(lambda v: 255 if v == 0 else 0)
    alpha = ImageChops.lighter(pink, holes)
    alpha = alpha.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    alpha = alpha.filter(ImageFilter.GaussianBlur(.45))
    out = rgb.convert('RGBA')
    out.putalpha(alpha)
    return out


def gaze_sheet(portrait, out):
    """Keep the native/web 5×5 gaze contract with the new 3D face."""
    base = portrait.resize((512, 512), Image.Resampling.LANCZOS)
    # Pupil regions are measured on the approved frontal reference, not inferred at runtime.
    eyes = []
    for box in [(175, 145, 245, 225), (269, 145, 336, 225)]:
        crop = base.crop(box)
        r, g, b, a = crop.split()
        mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v < 95 else 0)
        bounds = mask.getbbox()
        if not bounds:
            raise ValueError('Pupil not found in approved portrait')
        x0, y0, x1, y1 = bounds
        x0 += box[0]; x1 += box[0]; y0 += box[1]; y1 += box[1]
        pupil_box = (x0 - 1, y0 - 1, x1 + 1, y1 + 1)
        pupil = base.crop(pupil_box)
        pm = Image.new('L', pupil.size)
        ImageDraw.Draw(pm).ellipse((1, 1, pupil.width - 2, pupil.height - 2), fill=255)
        pupil.putalpha(pm.filter(ImageFilter.GaussianBlur(.5)))
        # Restore the ivory sclera beneath the original pupil, blending into its shading.
        erase = Image.new('L', base.size)
        ImageDraw.Draw(erase).ellipse((x0 - 3, y0 - 3, x1 + 3, y1 + 3), fill=255)
        erase = erase.filter(ImageFilter.GaussianBlur(2))
        color = tuple(round(v) for v in ImageStat.Stat(base.crop((x0 - 9, y0 + 10, x0 - 3, y1 - 10))).mean[:3])
        base = Image.composite(Image.new('RGBA', base.size, (*color, 255)), base, erase)
        eyes.append((pupil, pupil_box[:2]))
    sheet = Image.new('RGBA', (480, 480))
    for row in range(5):
        for col in range(5):
            face = base.copy()
            for pupil, (x, y) in eyes:
                face.alpha_composite(pupil, (x + (col - 2) * 5, y + (row - 2) * 3))
            # Preserve the exact neutral artwork when movement is disabled.
            if (col, row) == (2, 2):
                face = portrait.resize((512, 512), Image.Resampling.LANCZOS)
            sheet.alpha_composite(face.resize((96, 96), Image.Resampling.LANCZOS), (col * 96, row * 96))
    sheet.save(out, optimize=True)


def build(portrait_path, video_path, out, inspect):
    out.mkdir(parents=True, exist_ok=True)
    portrait = Image.open(portrait_path).convert('RGBA')
    portrait.putalpha(portrait.getchannel('A').point(lambda v: 0 if v < 18 else min(255, round(v * 255 / 250))))
    portrait.thumbnail((384, 384), Image.Resampling.LANCZOS)
    portrait.save(out / 'mingo.png', optimize=True)
    portrait.save(out / 'mingo.webp', quality=92, method=6)
    gaze_sheet(portrait, out / 'mingo-gaze.png')
    # Fixed crop/registration prevents the subject from jumping as its tendrils move.
    # Use only the standing gesture: the earlier squash pose is too emphatic for a widget.
    command = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-ss', '1.8', '-i', str(video_path),
               '-an', '-t', '3', '-vf', 'fps=12,crop=620:500:25:200',
               '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    data = subprocess.check_output(command)
    stride = 620 * 500 * 3
    if not data or len(data) % stride:
        raise ValueError('ffmpeg did not return complete gesture frames')
    frames = []
    for offset in range(0, len(data), stride):
        rgb = Image.frombytes('RGB', (620, 500), data[offset:offset + stride])
        cut = matte(rgb)
        canvas = Image.new('RGBA', (620, 620))
        canvas.alpha_composite(cut, (0, 60))
        frames.append(canvas.resize((384, 384), Image.Resampling.LANCZOS))
    # Ease the seam instead of reversing the character's gesture.
    last = frames[-1]
    for n in range(1, 5):
        frames.append(Image.blend(last, frames[0], n / 4))
    durations = [120] * len(frames)
    durations[-1] = 600
    if inspect:
        inspect.mkdir(parents=True, exist_ok=True)
        sheet = Image.new('RGB', (384 * 3, 384 * 2), '#181920')
        for i, n in enumerate([0, 7, 14, 21, 28, len(frames) - 1]):
            sheet.paste(frames[n], ((i % 3) * 384, (i // 3) * 384), frames[n])
        sheet.save(inspect / 'mascot-video-matte.jpg', quality=95)
        eyes = Image.open(out / 'mingo-gaze.png')
        background = Image.new('RGBA', eyes.size, '#181920')
        background.alpha_composite(eyes)
        background.convert('RGB').save(inspect / 'mascot-gaze.jpg', quality=95)
    print('Matte ready; encoding gesture.', flush=True)
    frames[0].save(out / 'mingo-explain.webp', save_all=True, append_images=frames[1:],
                   duration=durations, loop=0, quality=84, method=4)
    print(json.dumps({'portrait_sha256': hashlib.sha256(portrait_path.read_bytes()).hexdigest(),
                      'video_sha256': hashlib.sha256(video_path.read_bytes()).hexdigest(),
                      'frames': len(frames), 'gesture_ms': sum(durations),
                      'gesture_bytes': (out / 'mingo-explain.webp').stat().st_size}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--portrait', type=Path, required=True)
    parser.add_argument('--video', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--inspect', type=Path)
    args = parser.parse_args()
    build(args.portrait, args.video, args.out, args.inspect)
