"""Upscale small source scans for inspection (writes src/up/<name>.png)."""
import sys
from pathlib import Path
from PIL import Image
OSF = Path(__file__).resolve().parents[4] / "osf_upload" / "glyphs"
OUT = Path(__file__).resolve().parent / "up"
OUT.mkdir(exist_ok=True)
for name in sys.argv[1:]:
    im = Image.open(OSF / name).convert("RGB")
    k = max(1, round(480 / max(im.size)))
    im.resize((im.width * k, im.height * k), Image.LANCZOS).save(OUT / (Path(name).stem + ".png"))
    print(name, im.size, "x", k)
