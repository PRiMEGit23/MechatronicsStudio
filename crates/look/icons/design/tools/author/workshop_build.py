#!/usr/bin/env python3
"""Draw every Workshop icon master.

usage: workshop_build.py [--only a,b] [--sheet target/workshop.png] [--missing]

Every id that has a master in design/svg is drawn; an id without a recipe is reported (and, with
--missing, listed and nothing written). Titles are kept from the masters being replaced.
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import workshop  # noqa: E402
from workshop import Scene, write  # noqa: E402

RECIPES = {}
for mod in ('workshop_solids', 'workshop_construct', 'workshop_sketch', 'workshop_docs', 'workshop_render', 'workshop_weld',
            'workshop_flat', 'workshop_misc'):
    try:
        m = __import__(mod)
    except ModuleNotFoundError as e:
        if e.name != mod:
            raise
        continue
    RECIPES.update(m.R)


def masters():
    out = {}
    for f in sorted(glob.glob(os.path.join(workshop.DESIGN, 'svg', '*', '*.svg'))):
        fam = os.path.basename(os.path.dirname(f))
        name = os.path.basename(f)[:-4]
        m = re.search(r'<title>(.*?)</title>', open(f).read())
        out[(fam, name)] = m.group(1) if m else name.replace('_', ' ').capitalize()
    return out


def main():
    args = sys.argv[1:]
    only = None
    if '--only' in args:
        only = set(args[args.index('--only') + 1].split(','))
    todo = masters()
    missing = [n for (f, n) in todo if n not in RECIPES and f != 'small']
    if '--missing' in args:
        print(len(missing), 'without a recipe:')
        print(' '.join(sorted(missing)))
        return
    written = []
    for (fam, name), title in todo.items():
        if only and name not in only:
            continue
        if name not in RECIPES:
            continue
        sc = Scene(name, title, 'flat' if fam == 'flat' else 'model')
        if fam == 'workspace':
            sc.fit_box = 54
        RECIPES[name](sc)
        written.append(write(sc, fam))
    print(f'{len(written)} written; {len(missing)} ids without a recipe')
    if '--sheet' in args:
        sheet(written, args[args.index('--sheet') + 1])


def sheet(files, out):
    import cairosvg
    from PIL import Image, ImageDraw
    pal = {'#34465b': '#1d1c1b', '#e2e8ef': '#b8b2a9', '#b8c3cf': '#918b83', '#8e9faf': '#6c6761', '#b9ddf8': '#f5c75e', '#328bd3': '#eaa921',
           '#236ead': '#c88a0c', '#ffffff': '#232325', '#6f879c': '#9c958b', 'currentColor': '#e6e1d8'}
    cell = 84
    cols = 12
    rows = (len(files) + cols - 1) // cols
    W = Image.new('RGB', (cols * cell, rows * (cell + 14)), (36, 36, 39))
    d = ImageDraw.Draw(W)
    for i, f in enumerate(sorted(files, key=os.path.basename)):
        s = open(f).read()
        for k, v in pal.items():
            s = s.replace(k, v)
        png = cairosvg.svg2png(bytestring=s.encode(), output_width=64, output_height=64)
        import io
        im = Image.open(io.BytesIO(png)).convert('RGBA')
        x, y = (i % cols) * cell, (i // cols) * (cell + 14)
        W.paste(im, (x + 10, y + 4), im)
        d.text((x + 2, y + 70), os.path.basename(f)[:-4][:14], fill=(200, 196, 188))
    W.save(out)
    print('sheet', out)


if __name__ == '__main__':
    main()
