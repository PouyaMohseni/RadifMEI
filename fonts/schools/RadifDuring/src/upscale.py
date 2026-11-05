"""Upscale the tiny During source scans (nearest-neighbour, with a pixel grid) for inspection."""
import sys, glob, os
from PIL import Image, ImageDraw
SRC = '/Users/home/Desktop/DDMAL/RadifMEI/osf_upload/glyphs'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'scans')
os.makedirs(OUT, exist_ok=True)
for f in sorted(glob.glob(SRC + '/during-*')):
    im = Image.open(f).convert('L')
    s = max(8, 600 // max(im.size))
    big = im.resize((im.width * s, im.height * s), Image.NEAREST).convert('RGB')
    d = ImageDraw.Draw(big)
    for x in range(0, big.width, s):
        d.line([(x, 0), (x, big.height)], fill=(200, 220, 255) if (x // s) % 5 else (120, 160, 255))
    for y in range(0, big.height, s):
        d.line([(0, y), (big.width, y)], fill=(200, 220, 255) if (y // s) % 5 else (120, 160, 255))
    big.save(os.path.join(OUT, os.path.basename(f).replace('.jpg', '_x%d.png' % s)))
    print(os.path.basename(f), s)
