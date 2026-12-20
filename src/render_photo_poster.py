#!/usr/bin/env python3
"""Style 4: photo poster, yellow highlight hook. 1080x1350 PNG."""
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1350
YELLOW = (243, 198, 13)
FONT = "/home/hatch/workspace/insurab/social-styles/fonts/Poppins-Bold.ttf"

def font(size):
    return ImageFont.truetype(FONT, size)

def text_w(draw, s, f):
    b = draw.textbbox((0, 0), s, font=f)
    return b[2] - b[0]

def draw_line(draw, segments, box_top, f):
    """segments: list of (text, highlighted_bool). Centered exactly."""
    gap = 8
    pad = 10
    widths = []
    for text, hl in segments:
        w = text_w(draw, text, f)
        if hl:
            w += pad * 2 + gap * 2
        widths.append(w)
    total = sum(widths)
    # spaces between segments are inside segment text; trim trailing for measure
    x = (W - total) / 2
    baseline = box_top + 50
    for (text, hl), w in zip(segments, widths):
        if hl:
            bx0 = x + gap
            bx1 = x + w - gap
            draw.rounded_rectangle((bx0, box_top, bx1, box_top + 69), radius=6, fill=YELLOW)
            draw.text((bx0 + pad, baseline), text, font=f, fill=(0, 0, 0), anchor="ls")
        else:
            # faint shadow then white
            draw.text((x + 2, baseline + 2), text, font=f, fill=(0, 0, 0), anchor="ls")
            draw.text((x, baseline), text, font=f, fill=(255, 255, 255), anchor="ls")
        x += w
    return total

def main(bg_path, logo_path, out_path):
    bg = Image.open(bg_path).convert("RGB")
    # scale to width 1080, crop height 1350 from top
    scale = W / bg.width
    bg = bg.resize((W, int(bg.height * scale)), Image.LANCZOS)
    # shift subjects down so top-centre logo does not cover faces/hair
    canvas = Image.new("RGB", (W, H))
    canvas.paste(bg.crop((0, 0, W, 110)).transpose(Image.FLIP_TOP_BOTTOM), (0, 0))
    canvas.paste(bg.crop((0, 0, W, min(bg.height, H - 110))), (0, 110))
    bg = canvas
    # black fade: transparent above y=660, solid by y=1050
    fade = Image.new("L", (1, H), 0)
    for y in range(H):
        if y <= 660:
            a = 0
        elif y >= 1050:
            a = 255
        else:
            a = int(255 * (y - 660) / (1050 - 660))
        fade.putpixel((0, y), a)
    fade = fade.resize((W, H))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    im = Image.composite(black, bg, fade)
    draw = ImageDraw.Draw(im, "RGBA")

    # round logo 170px circle, centered, top about 90px, soft shadow
    logo = Image.open(logo_path).convert("RGBA")
    # crop to circle content: profile image has light bg around navy circle
    # center-crop square then circular mask slightly inset
    side = min(logo.size)
    logo = logo.crop(((logo.width - side)//2, (logo.height - side)//2,
                      (logo.width + side)//2, (logo.height + side)//2))
    logo = logo.resize((170, 170), Image.LANCZOS)
    mask = Image.new("L", (170, 170), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse((4, 4, 166, 166), fill=255)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.ellipse(((W-170)//2, 96, (W+170)//2, 266), fill=(0, 0, 0, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    im = Image.alpha_composite(im.convert("RGBA"), shadow)
    im.paste(logo, ((W - 170)//2, 90), mask)
    draw = ImageDraw.Draw(im, "RGBA")

    f = font(54)
    lines = [
        [("Study ", False), ("Nursing", True), (" Abroad", False)],
        [("Nursing Scholarships", True), (" 2027", False)],
        [("Partial Awards up to ", False), ("£6,000", True)],
    ]
    for i, segs in enumerate(lines):
        total = draw_line(draw, segs, 885 + i * 88, f)
        print(f"line {i+1} width {total:.0f} margin {(W-total)/2:.0f}")

    # button
    bf = font(42)
    label = "Link in Caption"
    tw = text_w(draw, label, bf)
    bw = tw + 56
    bh = 62
    bx0 = (W - bw) / 2
    by0 = 885 + 2 * 88 + 69 + 34
    draw.rounded_rectangle((bx0, by0, bx0 + bw, by0 + bh), radius=9, fill=YELLOW)
    draw.text((W/2, by0 + bh/2), label, font=bf, fill=(0, 0, 0), anchor="mm")
    print(f"button y {by0} bottom margin {H-(by0+bh)}")
    im.convert("RGB").save(out_path, "PNG")
    print(out_path)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
