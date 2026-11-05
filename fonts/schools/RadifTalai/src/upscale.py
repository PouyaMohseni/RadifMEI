"""Upscale the tiny Talai/Fereydouni source scans (nearest neighbour, with a pixel grid) for inspection."""
import sys, os
from PIL import Image, ImageDraw
SRC = '/Users/home/Desktop/DDMAL/RadifMEI/osf_upload/glyphs'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'up')
os.makedirs(OUT, exist_ok=True)
S = 16
for f in sorted(os.listdir(SRC)):
    if not (f.startswith('talai-1995') or f.startswith('fereydouni-2004')):
        continue
    im = Image.open(os.path.join(SRC, f)).convert('L')
    s = S if max(im.size) < 80 else 4
    big = im.resize((im.width * s, im.height * s), Image.NEAREST).convert('RGB')
    d = ImageDraw.Draw(big)
    for x in range(0, im.width + 1):
        d.line([(x * s, 0), (x * s, big.height)], fill=(200, 220, 255) if x % 5 else (120, 160, 255))
    for y in range(0, im.height + 1):
        d.line([(0, y * s), (big.width, y * s)], fill=(200, 220, 255) if y % 5 else (120, 160, 255))
    big.save(os.path.join(OUT, f.replace('.jpg', '.png')))
