#!/usr/bin/env python3
"""Opportunities Arena /photo style: photo hook poster, 1080x1350 PNG.

Khalid's spec (26 Dec 2026) + 5 reference posters: his photo scaled
to 1080 wide, subject in the upper two-thirds; dark gradient from
y~780 to 88% black ~240px lower (photo still faintly visible, never a
solid block); OA symbol in a white 140px circle centred at
y=160; 3-line news hook, Poppins Bold 44, white with soft shadow,
exactly one yellow (249,201,5) box per line (56px tall, 9px side
padding, black text), first box top y=960, line pitch 72; yellow
"Apply Now" button (Poppins Bold 33, 50px tall) 36px below the last
line. No links, no red boxes, no "Free".
"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H = 1080, 1350
YELLOW = (249, 201, 5)
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
FONT = os.path.join(ASSETS, "fonts", "Poppins-Bold.ttf")
SIZE = 52  # Khalid 26 Dec: 44 looked too small
BOX_H, PAD, TOP, PITCH = 66, 11, 920, 84
SIDE = 80  # minimum empty space each side
MAX_W = W - 2 * SIDE


def font(size):
    return ImageFont.truetype(FONT, size)


def seg_width(draw, text, fnt, hl):
    w = draw.textlength(text, font=fnt)
    return w + (2 * PAD if hl else 0)


def line_width(draw, segments, fnt=None):
    fnt = fnt or font(SIZE)
    space = draw.textlength(" ", font=fnt)
    return sum(seg_width(draw, t, fnt, h) for t, h in segments) + space * (len(segments) - 1)


def line_px(segments):
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    return line_width(d, segments)


def fits(segments):
    return line_px(segments) <= MAX_W


def load_photo(path):
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    scale = W / im.width
    im = im.resize((W, max(1, round(im.height * scale))), Image.LANCZOS)
    if im.height < H:  # too short: cover the height, crop the sides evenly
        s = H / im.height
        im = im.resize((round(im.width * s), H), Image.LANCZOS)
        x0 = (im.width - W) // 2
        im = im.crop((x0, 0, x0 + W, H))
    elif im.height > H:  # tall: keep the top part (subject in upper 2/3)
        y0 = min(im.height - H, round((im.height - H) * 0.25))
        im = im.crop((0, y0, W, y0 + H))
    return im


def gradient(im, start=740, length=240, peak=0.88):
    shade = Image.new("L", (1, H), 0)
    for y in range(H):
        t = 0 if y < start else min(1.0, (y - start) / length)
        t = t * t * (3 - 2 * t)  # smooth start, no hard edge
        shade.putpixel((0, y), round(255 * peak * t))
    alpha = shade.resize((W, H))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    return Image.composite(black, im, alpha)


def draw_logo(im):
    d = ImageDraw.Draw(im)
    # Same size as Rashid's reference poster: white 116px circle at
    # y=160 with a soft shadow, OA "A" symbol inside (no wordmark).
    from PIL import ImageFilter
    cx, cy, D = W // 2, 160, 116
    P = 30
    sh = Image.new("RGBA", (D + 2 * P, D + 2 * P), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((P, P + 4, P + D, P + D + 4), fill=(0, 0, 0, 110))
    sh = sh.filter(ImageFilter.GaussianBlur(7))
    im.paste(sh, (cx - D // 2 - P, cy - D // 2 - P), sh)
    m = Image.new("L", (D * 4, D * 4), 0)
    ImageDraw.Draw(m).ellipse((0, 0, D * 4 - 1, D * 4 - 1), fill=255)
    m = m.resize((D, D), Image.LANCZOS)
    im.paste(Image.new("RGB", (D, D), (255, 255, 255)), (cx - D // 2, cy - D // 2), m)
    sym = Image.open(os.path.join(ASSETS, "oa-symbol.png")).convert("RGBA")
    sw = 80
    sh2 = round(sym.height * sw / sym.width)
    sym = sym.resize((sw, sh2), Image.LANCZOS)
    im.paste(sym, (cx - sw // 2, cy - sh2 // 2), sym)


def draw_hook(im, lines):
    """lines: 3 x [(text, highlighted)]. Returns box rects + line extents."""
    fnt = font(SIZE)
    d = ImageDraw.Draw(im)
    space = d.textlength(" ", font=fnt)
    shadow = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shadow)
    boxes, extents, plan = [], [], []
    for i, segs in enumerate(lines):
        top = TOP + i * PITCH
        mid = top + BOX_H / 2
        x = (W - line_width(d, segs, fnt)) / 2
        extents.append((x, x + line_width(d, segs, fnt)))
        for text, hl in segs:
            w = seg_width(d, text, fnt, hl)
            plan.append((text, hl, x, top, mid, w))
            if not hl:
                sd.text((x + 2, mid + 3), text, font=fnt, fill=170, anchor="lm")
            x += w + space
    shadow = shadow.filter(ImageFilter.GaussianBlur(4))
    im.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), shadow)
    d = ImageDraw.Draw(im)
    for text, hl, x, top, mid, w in plan:
        if hl:
            d.rectangle((round(x), top, round(x + w), top + BOX_H), fill=YELLOW)
            boxes.append((round(x), top, round(x + w), top + BOX_H))
            d.text((x + PAD, mid), text, font=fnt, fill=(0, 0, 0), anchor="lm")
        else:
            d.text((x, mid), text, font=fnt, fill=(255, 255, 255), anchor="lm")
    return boxes, extents


def draw_button(im, last_bottom):
    d = ImageDraw.Draw(im)
    fnt = font(38)
    tw = d.textlength("Apply Now", font=fnt)
    bw, bh = round(tw + 2 * 28), 58
    top = last_bottom + 36
    x0 = (W - bw) // 2
    d.rectangle((x0, top, x0 + bw, top + bh), fill=YELLOW)
    d.text((W / 2, top + bh / 2), "Apply Now", font=fnt, fill=(0, 0, 0), anchor="mm")
    return (x0, top, x0 + bw, top + bh)


def render_photo_poster(photo_path, lines, out_path):
    im = load_photo(photo_path)
    im = gradient(im)
    draw_logo(im)
    boxes, extents = draw_hook(im, lines)
    last_bottom = TOP + (len(lines) - 1) * PITCH + BOX_H
    button = draw_button(im, last_bottom)
    im.save(out_path)
    # Visual QA on the real geometry.
    bad = []
    if im.size != (W, H):
        bad.append(f"size {im.size}")
    for i, (x0, x1) in enumerate(extents):
        if x0 < SIDE - 1 or x1 > W - SIDE + 1:
            bad.append(f"line {i + 1} outside {SIDE}px margin ({round(x0)}-{round(x1)})")
        if abs((x0 + x1) / 2 - W / 2) > 2:
            bad.append(f"line {i + 1} not centred")
    per_line = [sum(1 for t, h in segs if h) for segs in lines]
    if per_line != [1] * len(lines):
        bad.append(f"yellow boxes per line {per_line} (need exactly 1)")
    if len(lines) != 3:
        bad.append(f"{len(lines)} hook lines (need 3)")
    if H - button[3] < 80:
        bad.append(f"button bottom margin {H - button[3]}px")
    # gradient must leave the photo faintly visible under the text
    px = im.convert("L").crop((0, 1270, W, 1350))
    if max(px.getdata()) == 0 and min(px.getdata()) == 0:
        bad.append("solid black strip at the bottom")
    return bad
