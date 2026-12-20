"""compose: the contact sheet and the tag comparison, made from the rendered scenes with Pillow (nearest-neighbour for enlarging)."""
from PIL import Image, ImageDraw, ImageFont

import subprocess


def _match(pattern, fallback):
    r = subprocess.run(["fc-match", "-f", "%{file}", pattern], capture_output=True, text=True)
    return r.stdout.strip() or fallback


FONT = _match("sans-serif", "DejaVuSans.ttf")
BOLD = _match("sans-serif:bold", "DejaVuSans-Bold.ttf")
BG = (32, 35, 38)
TEXT = (252, 252, 252)
MUTED = (161, 169, 177)


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def paste_scaled(canvas, im, xy, scale=None, size=None, nearest=False):
    if size is not None:
        im = im.resize(size, Image.NEAREST if nearest else Image.LANCZOS)
    elif scale is not None and scale != 1:
        im = im.resize((round(im.width * scale), round(im.height * scale)), Image.NEAREST if nearest else Image.LANCZOS)
    canvas.paste(im, xy)
    return im.size


def overview(path, items, table, legend):
    """items: [(png path, title, lines)] (A, B, C) at half size: A with the comparison table beside it, B and C below, the legend at the bottom.
    table: rows of cells (first row = header); legend: list of sentences."""
    import textwrap
    ims = [Image.open(p).convert("RGB") for p, _, _ in items]
    s = 0.5
    pad = 24
    head = 62
    f_t, f_s, f_b = font(20, True), font(14), font(14, True)
    sizes = [(round(im.width * s), round(im.height * s)) for im in ims]
    w = max(sizes[0][0] + 560 + pad * 3, sizes[1][0] + sizes[2][0] + pad * 3)
    row1_h = head + sizes[0][1] + 16
    row2_h = head + max(sizes[1][1], sizes[2][1]) + 16
    wrap = (w - 2 * pad) // 7
    lines = []
    for ln in legend:
        lines += textwrap.wrap(ln, wrap) + [""]
    legend_h = 34 + 18 * len(lines)
    canvas = Image.new("RGB", (w, pad + row1_h + row2_h + legend_h + pad), BG)
    d = ImageDraw.Draw(canvas)

    def put(i, x, y):
        p, title, caps = items[i]
        d.text((x, y), title, font=f_t, fill=TEXT)
        for k, ln in enumerate(caps):
            d.text((x, y + 28 + 17 * k), ln, font=f_s, fill=MUTED)
        canvas.paste(ims[i].resize(sizes[i], Image.LANCZOS), (x, y + head))
        d.rectangle((x - 1, y + head - 1, x + sizes[i][0], y + head + sizes[i][1]), outline=(58, 63, 68))

    put(0, pad, pad)
    put(1, pad, pad + row1_h)
    put(2, pad * 2 + sizes[1][0], pad + row1_h)
    # the comparison table beside A
    tx, ty = pad * 2 + sizes[0][0], pad
    d.text((tx, ty), "At a glance", font=f_t, fill=TEXT)
    colx = [tx, tx + 150, tx + 270, tx + 390]
    y = ty + 40
    for r, row in enumerate(table):
        for c, cell in enumerate(row):
            d.text((colx[c], y), cell, font=(f_b if r == 0 or c == 0 else f_s), fill=(TEXT if r == 0 else MUTED if c == 0 else TEXT))
        y += 26
    # the legend at the bottom
    y = pad + row1_h + row2_h + 8
    d.text((pad, y), "How to read the pictures", font=f_t, fill=TEXT)
    y += 34
    for ln in lines:
        d.text((pad, y), ln, font=f_s, fill=MUTED)
        y += 18
    canvas.save(path)


def tags_compare(path, panels):
    """panels: [(title, [(png path, crop box, caption), ...])]: each row is one scene, each column a treatment; enlarged 2x, nearest."""
    f_t, f_s = font(18, True), font(14)
    pad = 20
    rows = []
    for title, cols in panels:
        crops = []
        for p, box, cap in cols:
            im = Image.open(p).convert("RGB").crop(box)
            crops.append((im.resize((im.width * 2, im.height * 2), Image.NEAREST), cap))
        rows.append((title, crops))
    w = pad + max(sum(c[0].width + pad for c in crops) for _, crops in rows)
    h = pad
    for title, crops in rows:
        h += 34 + 24 + max(c[0].height for c in crops) + pad
    canvas = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(canvas)
    y = pad
    for title, crops in rows:
        d.text((pad, y), title, font=f_t, fill=TEXT)
        y += 34
        x = pad
        for im, cap in crops:
            d.text((x, y), cap, font=f_s, fill=MUTED)
            canvas.paste(im, (x, y + 24))
            d.rectangle((x - 1, y + 23, x + im.width, y + 24 + im.height), outline=(58, 63, 68))
            x += im.width + pad
        y += 24 + max(c[0].height for c in crops) + pad
    canvas.save(path)
