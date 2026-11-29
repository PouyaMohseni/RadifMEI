"""A RadifText line drawn as a score (the editor's converter for the MEI, Verovio for the drawing, resvg for the
picture): notes, rhythm, beams, accidentals (koron, sori), barlines, slurs and the common articulations. The radif's
own signs that the editor draws in the browser (its font, repeat brackets) are not all drawn here."""
import json
import shutil
import subprocess

from .encoding import RADIFTEXT

_JS = """const R = require(process.argv[1]);
let t = ''; process.stdin.on('data', d => t += d).on('end', () => {
  const r = R.convert(t); console.log(JSON.stringify({mei: r.mei || '', errors: r.errors || []}));
});"""
_tk = None


def to_mei(text: str) -> dict:
    node = shutil.which("node")
    if not node:
        return {"mei": "", "errors": [{"msg": "node is not installed"}]}
    r = subprocess.run([node, "-e", _JS, str(RADIFTEXT)], input=text, capture_output=True, text=True, timeout=60)
    if r.returncode:
        return {"mei": "", "errors": [{"msg": (r.stderr or r.stdout).strip()[:300]}]}
    return json.loads(r.stdout)


def png(mei: str, width: int = 1800) -> bytes:
    """The MEI drawn on one line, as a PNG about width pixels wide."""
    global _tk
    import resvg_py
    import verovio
    if _tk is None:
        try:
            verovio.enableLog(verovio.LOG_OFF)
        except Exception:
            pass
        _tk = verovio.toolkit()
    _tk.setOptions({"pageWidth": 6000, "adjustPageWidth": True, "adjustPageHeight": True, "breaks": "none", "scale": 40,
                    "footer": "none", "header": "none", "pageMarginLeft": 30, "pageMarginRight": 30})
    if not _tk.loadData(mei):
        raise ValueError("Verovio could not read the MEI")
    svg = _tk.renderToSVG(1)
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, width=width, background="white"))
