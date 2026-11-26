#!/usr/bin/env python3
"""The signs beyond the 23 shared glyphs: grammar values that had no glyph (thumb, string 2, malesh down, …)
and the forms single books print instead of their school's. Signs outside the grammar (echo, kandan, shalal, …)
are not drawn: the encoding grammar is closed, and a book's own glyph without a grammar value is referenced
with [mark@id] to its glyph table.

    python make_book_glyphs.py      writes every font's glyphs/<name>.svg, its style.json "sources",
                                    and the "optional" glyph list in spec.json

Rules (the user's):
  * every printed shape has its own code point, so the consensus font (RadifEngraved) holds them all;
  * a school font gets only the shapes printed in its own lineage, never a ghost of another's;
  * a "books" form is used only for those books (the file declares the book); a sign with no
    "books" is the lineage's own form, used for every book of that school.

Most signs are traced from the book's scan (trace_scan.py); waves and dots that sit on staff lines
in the scan are drawn by hand from the scan's measurements (see DRAWN).
"""

import json
from pathlib import Path

from trace_scan import svg, trace

KIT = Path(__file__).resolve().parent
FONTS = KIT.parent
FONT_DIR = {"Engraved": FONTS / "styles/RadifEngraved", "Vaziri": FONTS / "schools/RadifVaziri",
            "Hedayat": FONTS / "schools/RadifHedayat", "During": FONTS / "schools/RadifDuring",
            "Talai": FONTS / "schools/RadifTalai"}


# ---------------------------------------------------------------------------------- hand-drawn
def plus(arm, pen):
    return (f'<line x1="{-arm}" y1="0" x2="{arm}" y2="0" stroke="black" stroke-width="{pen}"/>'
            f'<line x1="0" y1="{-arm}" x2="0" y2="{arm}" stroke="black" stroke-width="{pen}"/>')


def arc_dots(n, width, sag, r):
    out = []
    for i in range(n):
        t = i / (n - 1)
        out.append(f'<circle cx="{t * width:.1f}" cy="{sag * 4 * t * (1 - t):.1f}" r="{r}" fill="black"/>')
    return "".join(out)


def tr_bar():
    import re as _re
    p = trace("vohdani-1997_ds_tr.jpg", height_sp=0.9)
    w = max(float(v) for v in _re.findall(r"(-?\d+\.\d+),", p))
    return p + f'<rect x="{w * 0.18:.0f}" y="-95" width="{w * 0.72:.0f}" height="30" fill="black"/>'


DRAWN = {
    # Tajvidi 1991's portamento as its pieces print it (u4e31ad7 p. 79, tajvidi-1991_po_panj.png, 13 x 14 px): a plain
    # Persian five (۵), a teardrop with its point up and a heavier base; the crop is too faint to trace whole
    "panj-tajvidi": (lambda: '<path d="M80,6 C58,56 14,118 14,170 C14,210 42,228 80,228 C118,228 146,210 146,170 C146,118 102,56 80,6 Z" '
                     'fill="none" stroke="black" stroke-width="24" stroke-linejoin="round"/>'
                     '<path d="M26,206 C50,224 110,224 134,206" fill="none" stroke="black" stroke-width="20" stroke-linecap="round"/>',
                     "Tajvidi 1991, tajvidi-1991_po_panj.png (the printed ۵)"),
    # During 1995 (ds_rz-le): eight dots on a shallow arc, sagging in the middle
    "riz-long-arc": (lambda: arc_dots(8, 700, 150, 26), "During 1995, during-1995_ds_rz-le.jpg (dots on an arc)"),
    # Vaziri 1933 (ds_na, 33x40 px, faint on toned paper): a ring (centre 22,14; 6.5 x 7 px) and a thin tail from its
    # lower left curving down to 6,37; drawn at 10 font units per pixel
    "naleh-1933": (lambda: '<ellipse cx="220" cy="140" rx="72" ry="78" fill="none" stroke="black" stroke-width="32" transform="rotate(-15 220 140)"/>'
                   '<path d="M168,188 C150,240 120,290 100,320 C88,340 75,355 62,368" fill="none" stroke="black" stroke-width="28" stroke-linecap="round"/>',
                   "Vaziri 1933, vaziri-1933_ds_na.jpg (ring and tail, measured)"),
    # bedun as the note's own head: a short slash about one staff space tall, its ends cut vertically (centred on the pitch line)
    "slash-small": (lambda: '<polygon points="0,35 0,150 280,-35 280,-150" fill="black"/>',
                    "short slash notehead (SMuFL noteheadSlashVerticalEndsSmall), one staff space tall"),
    "slash-small-white": (lambda: '<path fill-rule="evenodd" d="M0,35 L0,150 L280,-35 L280,-150 Z M34,92 L34,115 L246,-27 L246,-50 Z" fill="black"/>',
                          "short open slash notehead, for half and whole notes"),
    # Vohdani 1997's open string (its dbz): an open circle a little taller than wide; its scan is too faint to trace
    "open-circle": (lambda: '<ellipse cx="0" cy="0" rx="118" ry="130" fill="none" stroke="black" stroke-width="34"/>',
                    "Vohdani 1997, vohdani-1997_ds_dbz.jpg (an open circle, measured)"),
    # Massoudieh 1985's ornament circle (over the note: from above, tekiyeh; under it: from below, payin): small, about
    # half a staff space, as its pages print it
    "small-circle": (lambda: '<ellipse cx="0" cy="0" rx="66" ry="70" fill="none" stroke="black" stroke-width="26"/>',
                     "Massoudieh 1985 (a small open circle, measured on its pages)"),
    # Vohdani 1997's trill on a single string: its tr (traced) with the bar of tak sim over it
    "tr-bar": (lambda: tr_bar(), "Vohdani 1997, vohdani-1997_ds_tr.jpg with the bar of vohdani-1997_ds_ts.jpg over it"),
    # the consensus thumb: a plain cross (9 of 12 editions print +)
    "plus": (lambda: plus(105, 36), "consensus form: + (9 of 12 editions)"),
}

# ---------------------------------------------------------------------------------- the glyphs
# name, code point, meaning (grammar tokens), category,
# school (whose lineage), books (None = the lineage's own form), fonts and their source
# Source: ("trace", file, kwargs) | ("drawn", key) | ("copy", path relative to fonts/)
T = lambda f, **kw: ("trace", f, kw)
D = lambda k: ("drawn", k)
C = lambda p: ("copy", p)
ENGR = "styles/RadifEngraved/glyphs/"

GLYPHS = [
    # --- bedun (no stroke) drawn as the note's head: the editor's convention, so every font has it
    ("noteheadSlashVerticalEndsSmall", "U+E105", "st.nostroke", "notehead", "Consensus", None,
     {f: D("slash-small") for f in ["Engraved", "Vaziri", "Hedayat", "During", "Talai"]}),
    ("radifNoteheadSlashWhiteSmall", "U+F5EA", "st.nostroke", "notehead", "Consensus", None,
     {f: D("slash-small-white") for f in ["Engraved", "Vaziri", "Hedayat", "During", "Talai"]}),
    # --- finger and string
    ("radifShast", "U+F5B5", "perf.fing perf.f.thumb", "sign", "Vaziri", None,
     {"Vaziri": T("vaziri-1922_ds_sh.jpg", height_sp=0.9), "Talai": T("fereydouni-2004_ds_sh.jpg", height_sp=0.9), "Engraved": D("plus")}),
    ("radifShastShin", "U+F5B6", "perf.fing perf.f.thumb", "sign", "Vaziri", ["saba-1951"],
     {"Vaziri": T("saba-1951_ds_sh.jpg", height_sp=1.2)}),
    ("radifShastMosallas", "U+F5B7", "perf.fing perf.f.thumb", "sign", "Hedayat", None,
     {"Hedayat": T("hedayat-1920_ds_sh.jpg", height_sp=0.9)}),
    ("radifShastDayereh", "U+F5B8", "perf.fing perf.f.thumb", "sign", "Hedayat", ["hedayat-2013"],
     {"Hedayat": T("hedayat-2013_ds_sh.jpg", height_sp=0.9)}),
    ("radifShastQatreh", "U+F5B9", "perf.fing perf.f.thumb", "sign", "Hedayat", ["hedayat-2012"],
     {"Hedayat": T("hedayat-2012_ds_sh.jpg", height_sp=1.0, erase=[(36, 36, 40, 44)])}),
    ("radifSimDo", "U+F5BA", "perf.fing perf.s.2", "sign", "Hedayat", None,
     {"Hedayat": T("hedayat-1920_ds_si-do.jpg", height_sp=0.9)}),
    ("radifMaleshPayin", "U+F5C6", "vib.strong vib.d.down", "sign", "Vaziri", None,
     {"Vaziri": T("lashgari-2003_ds_ml-pa.jpg", height_sp=1.0, erase=[(0, 28, 3, 40)])}),
    # malesh toward the higher note: the 5-like sign (Lashgari 2003, its preface item 12; the owner's crop ml-ba)
    ("radifMaleshBala", "U+F5FD", "vib.strong vib.d.up", "sign", "Vaziri", None,
     {"Vaziri": T("lashgari-2003_ds_ml-ba.jpg", height_sp=1.0)}),
    ("radifMaleshYekTarafeh", "U+F5C7", "vib.strong vib.d.onesided", "sign", "Vaziri", None,
     {"Vaziri": T("vohdani-1997_ds_ma-yk.jpg", height_sp=1.0)}),
    ("radifVibratoBala", "U+F5C8", "vib.unspecified vib.d.up", "sign", "Vaziri", None,
     {"Vaziri": T("tajvidi-1991_A239_0.png", width_sp=1.6)}),
    ("radifTerilHedayat", "U+F5CA", "tr.trill", "sign", "Hedayat", None,
     {"Hedayat": T("hedayat-1920_ds_tr.jpg", width_sp=1.3, box=(0, 0, 70, 31))}),
    ("radifTakSim", "U+F5CC", "tr.k.singlestring", "sign", "Vaziri", None,
     {"Vaziri": T("vohdani-1997_ds_ts.jpg", width_sp=0.9)}),
    # --- forms of single books (Vaziri lineage)
    ("radifTekiyehDayereh", "U+F5CD", "aux.type1", "sign", "Vaziri",
     ["saba-1951", "lotfi-1976", "payvar-1996", "payvar-2007", "nariman-2008", "ghafouri-2004", "salehi-2011", "mehrani-2001", "pirniakan-2001", "pirniakan-2011",
      "ebrahimi-and-samadpour-1998",  # Hormozi prints a circle in booklets 1-3 (the user's tk-2)
      "maroufi-1963"],  # Maroufi: the circle (its tk-2), on the user's ruling
     {"Vaziri": T("payvar-2007_ds_tk.jpg", height_sp=0.6)}),
    ("radifTekiyehGerehdar", "U+F5CE", "aux.type1", "sign", "Vaziri", [],  # Hormozi's knotted form (tk-1, booklet 5): not used while only booklets 1-3 are read
     {"Vaziri": T("ebrahimi-and-samadpour-1998_ds_tka.jpg", height_sp=1.0)}),
    # Mehrani 2001's chap on the fifth string (its up-pa, مضراب چپ سیم پنج): the chap V with both arms curled back like
    # horns (♈), over the note; [chap, s5] in the text, the two signs drawn as this one (the dash beside it erased)
    ("radifChapSimPanj", "U+F5FF", "st.chap perf.fing perf.s.5", "sign", "Vaziri", ["mehrani-2001"],
     {"Vaziri": T("mehrani-2001_ds_up-pa.jpg", height_sp=1.0, erase=[(24, 16, 28, 30)])}),
    ("radifTekiyehShakhdar", "U+F5CF", "aux.type1", "sign", "Vaziri", ["vohdani-1997"],
     {"Vaziri": T("vohdani-1997_ds_tk.jpg", height_sp=0.8)}),
    # Lashgari 2003's tekiyeh: a bold 0 over or under the note (one standing between two notes goes on the first); the
    # owner's ruling (2026-11-25): not the open string. Traced from its p. 58 (book page), Abu-ata
    ("radifTekiyehSefr", "U+F5FE", "aux.type1", "sign", "Vaziri", ["lashgari-2003"],
     {"Vaziri": T("lashgari-2003_ds_tk.jpg", height_sp=0.8)}),
    ("radifNalehVaziri1936", "U+F5D0", "vib.light", "sign", "Vaziri", ["vaziri-1936", "nariman-2008"],
     {"Vaziri": T("vaziri-1936_ds_na.jpg", height_sp=0.9)}),
    ("radifNalehVaziri1933", "U+F5E9", "vib.light", "sign", "Vaziri", ["vaziri-1933"],
     {"Vaziri": D("naleh-1933")}),
    ("radifNalehMoj", "U+F5D1", "vib.light", "sign", "Vaziri", ["lashgari-2003"],
     {"Vaziri": T("lashgari-2003_ds_na.jpg", width_sp=1.6)}),
    ("radifNalehVib", "U+F5D2", "vib.light", "sign", "Vaziri", ["mehrani-2001"],
     {"Vaziri": T("mehrani-2001_ds_na.jpg", height_sp=0.6, box=(0, 0, 67, 42))}),
    ("radifMaleshVib", "U+F5D3", "vib.strong", "sign", "Vaziri", ["mehrani-2001"],
     {"Vaziri": T("mehrani-2001_ds_ma.jpg", height_sp=0.7)}),
    ("radifMaleshSeGush", "U+F5D4", "vib.strong", "sign", "Vaziri", ["pirniakan-2001", "vohdani-1997"],
     {"Vaziri": T("vohdani-1997_ds_ma.jpg", height_sp=0.8)}),
    ("radifMaleshKaseh", "U+F5D5", "vib.strong", "sign", "Vaziri", ["nariman-2008"],
     {"Vaziri": T("nariman-2008_ds_ma.jpg", width_sp=1.4, level=0.3)}),
    ("radifDorrabDoKuh", "U+F5D6", "cs.dorrab", "sign", "Vaziri", ["pirniakan-2001"],
     {"Vaziri": T("pirniakan-2001_ds_db.jpg", width_sp=1.3)}),
    ("radifDorrabMim", "U+F5D7", "cs.dorrab", "sign", "Vaziri", ["vohdani-1997"],
     {"Vaziri": T("vohdani-1997_ds_db.jpg", height_sp=0.8, box=(0, 0, 36, 27))}),
    ("radifDorrabMoj", "U+F5D8", "cs.dorrab", "sign", "Vaziri", ["barkhordar-2018"],
     {"Vaziri": T("barkhordar-2018_ds_db.jpg", width_sp=1.1)}),
    ("radifDorrabQolab", "U+F5D9", "cs.dorrab", "sign", "Vaziri", ["tajvidi-1991"],
     {"Vaziri": T("tajvidi-1991_ds_db.jpg", height_sp=0.9, box=(0, 0, 30, 25))}),
    ("radifDorrabNoqteh", "U+F5DA", "cs.dorrab", "sign", "Vaziri", ["nariman-2008"],
     {"Vaziri": T("nariman-2008_ds_db.jpg", width_sp=0.55)}),
    ("radifRizKutahPeykan", "U+F5DB", "st.rast cs.riz", "sign", "Vaziri", ["mehrani-2001"],  # a riz with a right stroke: one sign in Mehrani
     {"Vaziri": T("mehrani-2001_ds_rz-tk.jpg", height_sp=1.0)}),
    ("radifBedunMezrabQolab", "U+F5DC", "st.nostroke", "sign", "Vaziri", [],  # Mehrani's foot: not used, the user wants its unplucked drawn as During's (a slash head)
     {"Vaziri": T("mehrani-2001_ds_np.jpg", height_sp=1.0)}),
    # portamento ([portamento], no grammar value): books that print a mark of their own for it, drawn instead of "port."
    ("radifPortamentoTajvidi", "U+F5F1", "x.portamento", "sign", "Vaziri", ["tajvidi-1991"],
     {"Vaziri": ("drawn", "panj-tajvidi")}),  # the plain ۵ its pieces print (p. 79) and its footnote
    # names; the preface's crop (tajvidi-1991_ds_po.jpg) is blurred into a tail
    ("radifPortamentoDuring1995", "U+F5F2", "x.portamento", "sign", "During", ["during-1995"],
     {"During": T("during-1995_ds_po.jpg", width_sp=1.4)}),
    ("radifPortamentoDuring2006", "U+F5F3", "x.portamento", "sign", "During", ["during-2006"],
     {"During": T("during-2006_ds_po.jpg", height_sp=1.0)}),
    # --- Massoudieh 1985 (drawn in the consensus font, its own profile): its koron, a flag at the top of a stem, the
    # flag at the pitch (its kr), and its ornament circle
    ("accidentalKoronMassoudieh", "U+F5F5", "acc.koron", "accidental", "Massoudieh", ["massoudieh-1985"],
     {"Engraved": T("massoudieh-1985_ds_kr.jpg", origin=(15, 15.5), k=20.8)}),
    ("radifTekiyehDayerehKuchak", "U+F5F6", "aux.type1", "sign", "Massoudieh", ["massoudieh-1985"],
     {"Engraved": D("small-circle")}),
    # --- Vohdani 1997's own: its dorrab a bold M (db), with the 3 over it (db-se); its trill on one string, tr with a bar
    # over it; its strokes a plain V and Λ (the consensus shapes, not the Vaziri lineage's)
    ("radifDorrabVohdani", "U+F5F7", "cs.dorrab", "sign", "Vaziri", ["vohdani-1997"],
     {"Vaziri": T("vohdani-1997_ds_db.jpg", height_sp=0.8)}),
    ("radifDorrabSevvomVohdani", "U+F5F8", "cs.dorrab cs.dorrab.f3", "sign", "Vaziri", ["vohdani-1997"],
     {"Vaziri": T("vohdani-1997_ds_db-se.jpg", height_sp=1.5)}),
    ("radifTerilTakSimVohdani", "U+F5F9", "tr.trill tr.k.singlestring", "sign", "Vaziri", ["vohdani-1997"],
     {"Vaziri": D("tr-bar")}),
    ("radifMezrabChapSadeh", "U+F5FB", "st.chap", "sign", "Vaziri", ["vohdani-1997"],
     {"Vaziri": C(ENGR + "radifMezrabChap.svg")}),
    ("radifMezrabRastSadeh", "U+F5FC", "st.rast", "sign", "Vaziri", ["vohdani-1997"],
     {"Vaziri": C(ENGR + "radifMezrabRast.svg")}),
    # Lashgari 2003's vibrato: a short wave (its na), drawn for [vibrato] and [naleh]
    ("radifVibratoLashgari", "U+F5FA", "vib.unspecified", "sign", "Vaziri", ["lashgari-2003"],
     {"Vaziri": T("lashgari-2003_ds_na.jpg", width_sp=1.3)}),
    # Vohdani 1997 prints the open string as a circle (its dbz), not the numeral 0
    ("radifDastBazDayereh", "U+F5F4", "perf.fing perf.f.0", "sign", "Vaziri", ["vohdani-1997"],
     {"Vaziri": D("open-circle")}),
    # kandan, the left hand plucks: written [pizz-left] (a Western sign, no grammar value); these books print a small
    # horned loop (their own crops ghafouri-2004_ds_ka, mehrani-2001_ds_ka; Hormozi: the user's screenshot), drawn instead of the Western +
    ("radifKandan", "U+F5EB", "x.kandan", "sign", "Vaziri", ["ghafouri-2004", "mehrani-2001", "ebrahimi-and-samadpour-1998", "salehi-2011", "pirniakan-2011"],  # Salehi 2011: its ka; Pirniakan 2011 prints the same (the owner)
      # Hormozi: the user's screenshot (Golriz, p. 7), the loop under a grace note
     {"Vaziri": T("ghafouri-2004_ds_ka.jpg", height_sp=0.9)}),
    # --- Talai lineage: Fereydouni 2004 prints riz and dorrab as Vaziri's school does
    ("radifRizT", "U+F5DD", "cs.riz", "sign", "Talai", ["fereydouni-2004"],
     {"Talai": T("fereydouni-2004_ds_rz.jpg", height_sp=0.8)}),
    ("radifDorrabHat", "U+F5DE", "cs.dorrab", "sign", "Talai", ["fereydouni-2004"],
     {"Talai": T("fereydouni-2004_ds_db.jpg", height_sp=0.8)}),
    # --- Hedayat lineage: the 2012 and 2013 editions
    ("accidentalKoronSadeh", "U+F5DF", "acc.koron", "accidental", "Hedayat", ["hedayat-2012", "hedayat-2013"],
     {"Hedayat": C(ENGR + "accidentalKoron.svg")}),
    ("accidentalSoriSadeh", "U+F5E0", "acc.sori", "accidental", "Hedayat", ["hedayat-2013"],
     {"Hedayat": C(ENGR + "accidentalSori.svg")}),
    ("radifRizMoj", "U+F5E1", "cs.riz", "sign", "Hedayat", ["hedayat-2012", "hedayat-2013"],
     {"Hedayat": T("hedayat-2013_ds_rz.jpg", width_sp=1.6)}),
    ("radifTekiyehRizKutahV", "U+F5E2", "aux.type1 st.rast cs.riz", "sign", "Hedayat", ["hedayat-2013"],  # a tekiyeh with a riz and a right stroke
     {"Hedayat": T("hedayat-2013_ds_tk-rz.jpg", height_sp=1.1)}),
    ("radifEshareBeBalaOPayinS", "U+F5E3", "aux.type3", "sign", "Hedayat", ["hedayat-2012", "hedayat-2013"],
     {"Hedayat": T("hedayat-2013_ds_esh-bp.jpg", width_sp=1.1)}),
    ("radifBedunMezrabV", "U+F5E4", "st.nostroke", "sign", "Hedayat", ["hedayat-2012"],  # Hedayat 2013: its V (np-1) only where the text names it, [unplucked@np-1] (spec.json book_forms_smufl)
     {"Hedayat": T("hedayat-2013_ds_npa.jpg", height_sp=0.8)}),
    # Hedayat 2013 prints unplucked mostly as ^ (its np-2; 541 of its 603 are under the note), a riz with a right stroke as four dots (rz-tk),
    # its trill as a plain bold tr; Hedayat 1920 and 2013 print a short tremolo as × (rz-ku), and 1920 a second unplucked form (np-2)
    ("radifBedunMezrabHat", "U+F5EC", "st.nostroke", "sign", "Hedayat", ["hedayat-2013"],
     {"Hedayat": T("hedayat-2013_ds_npb.jpg", height_sp=0.7)}),
    ("radifRizKutahChaharNoqteh", "U+F5ED", "st.rast cs.riz", "sign", "Hedayat", ["hedayat-2013"],
     {"Hedayat": T("hedayat-2013_ds_rz-tk.jpg", width_sp=1.4)}),
    ("radifTerilHedayat2013", "U+F5EE", "tr.trill", "sign", "Hedayat", ["hedayat-2013"],
     {"Hedayat": T("hedayat-2013_ds_tr.jpg", width_sp=1.3)}),
    ("radifRizKutahZarbdar", "U+F5EF", "cs.riz cs.riz.short", "sign", "Hedayat", [],  # where the text names it (rz-ku): spec.json book_forms_smufl
     {"Hedayat": T("hedayat-2013_ds_rz-ku.jpg", height_sp=0.8)}),
    ("radifBedunMezrabKaj", "U+F5F0", "st.nostroke", "sign", "Hedayat", [],  # Hedayat 1920's np-2, where the text names it
     {"Hedayat": T("hedayat-1920_ds_npb.jpg", height_sp=0.8)}),
    ("radifNalehKaj", "U+F5E5", "vib.light", "sign", "Hedayat", ["hedayat-2012"],
     {"Hedayat": T("hedayat-2012_ds_na.jpg", height_sp=0.8)}),
    ("radifMaleshKhat", "U+F5E6", "vib.strong", "sign", "Hedayat", ["hedayat-2012"],
     {"Hedayat": T("hedayat-2012_ds_ma.jpg", width_sp=1.6, box=(0, 0, 92, 26))}),
]

# During's long riz: dots on an arc (its scan sits on staff lines, so it is drawn from its measurements)
DURING_MAIN = {"radifRizBoland": (D("riz-long-arc"), DRAWN["riz-long-arc"][1] + ", school convention")}
# Vaziri's bedun: only Mehrani 2001 prints one in the lineage (its own ⅃, a book form), so the lineage uses the plain consensus ✓
VAZIRI_MAIN = {"radifBedunMezrab": (C(ENGR + "radifBedunMezrab.svg"), "RadifEngraved form (only Mehrani 2001 prints bedun in the lineage, as its own ⅃)")}


def body(src):
    kind = src[0]
    if kind == "trace":
        return trace(src[1], **src[2]), f"traced from {src[1]}"
    if kind == "drawn":
        return DRAWN[src[1]][0](), DRAWN[src[1]][1]
    return None, f"copied from {src[1]}"


def write(font, name, src, note):
    out = FONT_DIR[font] / "glyphs" / f"{name}.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    b, how = body(src)
    if b is None:
        out.write_text((FONTS / src[1]).read_text())
    else:
        out.write_text(svg(b, f"{name}: {note}; {how}; generated by fonts/kit/make_book_glyphs.py"))
    return how


def source_note(font, books, file_how):
    who = ", ".join(books) if books else f"{font} lineage"
    return f"{who}: {file_how}" + ("" if books else ", lineage form")


def main():
    spec = json.loads((KIT / "spec.json").read_text())
    sources = {f: {} for f in FONT_DIR}
    optional = []
    for name, cp, meaning, cat, school, books, fonts in GLYPHS:
        how = None
        for font, src in fonts.items():
            h = write(font, name, src, f"{school}{' (' + ', '.join(books) + ')' if books else ''}")
            sources[font][name] = source_note(font, books, h)
            how = how or h
        if "Engraved" not in fonts:  # the consensus font holds every shape: the book's own, copied
            first = next(iter(fonts))
            (FONT_DIR["Engraved"] / "glyphs" / f"{name}.svg").write_text((FONT_DIR[first] / "glyphs" / f"{name}.svg").read_text())
        entry = {"name": name, "codepoint": cp, "semantic_id": meaning, "category": cat, "optional": True,
                 "school": school, "fonts": sorted(set(fonts) | {"Engraved"}),
                 "size_sp": {"w": [0.2, 3.2], "h": [0.15, 3.0]}, "form": how,
                 "gloss": f"{meaning}: " + (f"the form of {', '.join(books)}" if books else f"the {school} lineage's form")}
        if books is not None:  # [] : a form not used by default (a book's second form, used only where the text names it)
            entry["books"] = books
        optional.append(entry)
    for name, (src, note) in VAZIRI_MAIN.items():
        write("Vaziri", name, src, "Vaziri lineage")
        sources["Vaziri"][name] = note
    for name, (src, note) in DURING_MAIN.items():
        write("During", name, src, "During 1995")
        sources["During"][name] = note
    spec["optional_about"] = ("Signs beyond the shared set: grammar values that had no glyph, and the forms "
                              "single books print instead of their school's. Every one is in the consensus font (RadifEngraved); a "
                              "school font has only the ones printed in its own lineage ('fonts'), and is never filled with a ghost "
                              "of the others. A glyph with 'books' is used only for those books; one without is its lineage's form. "
                              "Written by make_book_glyphs.py.")
    spec["optional"] = optional
    (KIT / "spec.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False) + "\n")
    for font, src in sources.items():
        sj = FONT_DIR[font] / "style.json"
        if font == "Engraved" or not sj.exists():
            continue
        meta = json.loads(sj.read_text())
        meta.setdefault("sources", {}).update(src)
        sj.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(optional)} optional glyphs; per font:", {f: len(s) for f, s in sources.items()})


if __name__ == "__main__":
    main()
