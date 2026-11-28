#!/usr/bin/env python3
"""Draw the ship orbiting Earth as GIFs for the website and the sign-up email.

The art is the app's own: Earth, the Moon and the orbiting ship are read from
tally-native's shared/design/destination-planets.md, the orbit's steps and the
sky colours from shared/design/arcade.md (Destinations > The orbit, Pinned down
in #524 part 2, Theme colours). Run from anywhere:

    python3 tools/orbit-gif.py [--design ~/projects/tally-native/shared/design] [--out images]

It writes, at twice the CSS size so the pixels stay sharp on a phone:
    images/orbit-dark.gif, images/orbit-light.gif         (the orbit, played once)
    images/orbit-dark-still.gif, images/orbit-light-still.gif  (the still frame)

The orbit follows Goal reached's clock: steps 0 to 7 of the 14, one every
8000 / 14 ms, then the ship jumps to the front of its orbit and stays (the
moment's 5-second rule, WCAG 2.2.2). No loop extension, so it plays once.
"""
import argparse
import math
import os
import random
import re
import struct

CSS_W, CSS_H = 200, 124
DPR = 2                      # device pixels per CSS pixel
PLANET_SCALE = 3             # CSS px per sprite pixel (a destination's sheet: planet 3x)
SHIP_SCALE = 2               # the ship at 2x round a 3x planet
CX, CY = 100, 62             # planet centre, CSS px
RX, RY = 76, 22              # the 3x orbit's radii (arcade.md > The orbit)
STEPS_0_TO_6 = [(-76, 0), (-58, 14), (-35, 19), (-12, 22), (12, 22), (35, 19), (58, 14)]
STEP_CS = round(8000 / 14 / 10)   # GIF delays are in hundredths of a second

THEMES = {
    'dark': dict(sky=((0x0A, 0x14, 0x40), (0x03, 0x06, 0x1A)),
                 far=['#4F5F9E', '#3A4A8A'], near=['#FFFFFF', '#BFD0FF', '#FFE066'],
                 route='#4FE3FF'),
    'light': dict(sky=((0xF4, 0xF7, 0xFF), (0xE1, 0xE8, 0xFB)),
                  far=['#C3CCF5', '#B3BEF0'], near=['#7C8BE6', '#98A6EE', '#E59A1A'],
                  route='#0891B2'),
}


def hex_rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def read_sprite(md, heading):
    """The palette and rows of the sprite under `heading` (a markdown heading line)."""
    start = md.index(heading)
    block = md[start:]
    table_end = block.index('```')
    palette = {sym: hex_rgb(col) for sym, col in
               re.findall(r"\| `(\S)` \| `(#[0-9A-Fa-f]{6})` \|", block[:table_end])}
    code = block[table_end + 3:]
    rows = code[code.index('\n') + 1:code.index('```')].strip('\n').split('\n')
    return palette, rows


def blend(a, b, t):
    return tuple(round(a[i] * (1 - t) + b[i] * t) for i in range(3))


class Canvas:
    def __init__(self, w, h, fill):
        self.w, self.h = w, h
        self.px = [fill(y) for y in range(h) for _ in range(w)]

    def rect(self, x, y, w, h, colour):
        for yy in range(max(0, y), min(self.h, y + h)):
            row = yy * self.w
            for xx in range(max(0, x), min(self.w, x + w)):
                self.px[row + xx] = colour

    def sprite(self, palette, rows, x, y, scale, flip=False):
        """Draw at device-pixel (x, y), `scale` device pixels per sprite pixel."""
        for r, line in enumerate(rows):
            cells = line[::-1] if flip else line
            for c, sym in enumerate(cells):
                if sym != '.':
                    self.rect(x + c * scale, y + r * scale, scale, scale, palette[sym])


def ellipse_dots():
    """A 2px square every 5px of arc from the left end, as (x, y, near) in CSS px."""
    pts, n = [], 4000
    samples = [(CX - RX * math.cos(2 * math.pi * i / n), CY + RY * math.sin(2 * math.pi * i / n))
               for i in range(n + 1)]
    run, next_at = 0.0, 0.0
    for (x0, y0), (x1, y1) in zip(samples, samples[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        while run + seg >= next_at:
            t = (next_at - run) / seg if seg else 0
            x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            pts.append((math.floor(x - 1), math.floor(y - 1), y >= CY))
            next_at += 5
        run += seg
    return pts


def frame(theme, md_sprites, ship_point, ship_left, stars, dots):
    t = THEMES[theme]
    top, bottom = t['sky']
    W, H = CSS_W * DPR, CSS_H * DPR
    # The sky in 12 bands, as a pixel scene would draw a gradient.
    c = Canvas(W, H, lambda y: blend(top, bottom, round(y / (H - 1) * 11) / 11))
    for (x, y, colour) in stars:
        c.rect(x * DPR, y * DPR, 2 * DPR, 2 * DPR, colour)

    def sky_at(y):
        return blend(top, bottom, round(y * DPR / (H - 1) * 11) / 11)

    route = hex_rgb(t['route'])

    def draw_dots(near):
        for (x, y, is_near) in dots:
            if is_near == near:
                c.rect(x * DPR, y * DPR, 2 * DPR, 2 * DPR, blend(sky_at(y), route, 0.7))

    (pp, prow), (mp, mrow), (sp, srow) = md_sprites
    planet_left, planet_top = CX - 16 * PLANET_SCALE, CY - 16 * PLANET_SCALE

    def draw_ship():
        px, py = ship_point
        x = (px - 6 * SHIP_SCALE) * DPR
        y = (py - (7 * SHIP_SCALE) // 2) * DPR
        c.sprite(sp, srow, x, y, SHIP_SCALE * DPR, flip=ship_left)

    behind = ship_point[1] < CY or (ship_point[1] == CY and ship_left)
    draw_dots(near=False)
    if behind:
        draw_ship()
    c.sprite(pp, prow, planet_left * DPR, planet_top * DPR, PLANET_SCALE * DPR)
    c.sprite(mp, mrow, (planet_left + 34 * PLANET_SCALE) * DPR, (planet_top + 1 * PLANET_SCALE) * DPR,
             PLANET_SCALE * DPR)
    draw_dots(near=True)
    if not behind:
        draw_ship()
    return c


# ---- GIF writing (no third-party library) ----

def lzw(indices, min_size=8):
    clear, end = 1 << min_size, (1 << min_size) + 1
    out, bits, nbits = bytearray(), 0, 0
    size = min_size + 1

    def emit(code):
        nonlocal bits, nbits
        bits |= code << nbits
        nbits += size
        while nbits >= 8:
            out.append(bits & 0xFF)
            bits >>= 8
            nbits -= 8

    table = {bytes([i]): i for i in range(clear)}
    nxt = end + 1
    emit(clear)
    w = b''
    for i in indices:
        wc = w + bytes([i])
        if wc in table:
            w = wc
            continue
        emit(table[w])
        if nxt < 4096:
            table[wc] = nxt
            nxt += 1
            if nxt - 1 == (1 << size) and size < 12:
                size += 1
        else:
            emit(clear)
            table = {bytes([k]): k for k in range(clear)}
            nxt, size = end + 1, min_size + 1
        w = bytes([i])
    if w:
        emit(table[w])
    emit(end)
    if nbits:
        out.append(bits & 0xFF)
    return bytes(out)


def write_gif(path, frames, delays):
    palette = []
    index = {}
    for f in frames:
        for p in f.px:
            if p not in index:
                index[p] = len(palette)
                palette.append(p)
    assert len(palette) <= 256, len(palette)
    while len(palette) < 256:
        palette.append((0, 0, 0))
    w, h = frames[0].w, frames[0].h
    data = bytearray(b'GIF89a' + struct.pack('<HHBBB', w, h, 0xF7, 0, 0))
    for r, g, b in palette:
        data += bytes([r, g, b])
    for f, delay in zip(frames, delays):
        data += b'\x21\xF9\x04' + bytes([0x04]) + struct.pack('<H', delay) + b'\x00\x00'
        data += b'\x2C' + struct.pack('<HHHHB', 0, 0, w, h, 0)
        data += b'\x08'
        body = lzw([index[p] for p in f.px])
        for i in range(0, len(body), 255):
            chunk = body[i:i + 255]
            data += bytes([len(chunk)]) + chunk
        data += b'\x00'
    data += b'\x3B'
    with open(path, 'wb') as fh:
        fh.write(data)
    return len(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--design', default=os.path.expanduser('~/projects/tally-native/shared/design'))
    ap.add_argument('--out', default='images')
    args = ap.parse_args()
    md = open(os.path.join(args.design, 'destination-planets.md')).read()
    sprites = (read_sprite(md, '##### Earth (1st)'),
               read_sprite(md, '#### The Moon (Earth)'),
               read_sprite(md, '#### Orbiting ship'))
    steps = STEPS_0_TO_6 + [(-x, -y) for (x, y) in STEPS_0_TO_6]
    points = [((CX + x), (CY + y), i >= 7) for i, (x, y) in enumerate(steps)]
    front = (CX, CY + RY, False)
    dots = ellipse_dots()
    rng = random.Random(644)
    star_spots = [(rng.randrange(0, CSS_W - 2), rng.randrange(0, CSS_H - 2), rng.random() < 0.6)
                  for _ in range(26)]
    os.makedirs(args.out, exist_ok=True)
    for theme, t in THEMES.items():
        stars = [(x, y, hex_rgb(rng_pick(t['far' if far else 'near'], x + y)))
                 for (x, y, far) in star_spots]
        orbit = [frame(theme, sprites, (px, py), left, stars, dots) for (px, py, left) in points[:8]]
        still = frame(theme, sprites, front[:2], False, stars, dots)
        n1 = write_gif(os.path.join(args.out, f'orbit-{theme}.gif'), orbit + [still],
                       [STEP_CS] * 8 + [0])
        n2 = write_gif(os.path.join(args.out, f'orbit-{theme}-still.gif'), [still], [0])
        print(f'orbit-{theme}.gif {n1} bytes, orbit-{theme}-still.gif {n2} bytes')


def rng_pick(options, seed):
    return options[seed % len(options)]


if __name__ == '__main__':
    main()
