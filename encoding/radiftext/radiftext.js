/* RadifText: a short text notation for one-line radif music, converted to MEI 5.1.

   The same file runs in the browser (window.RadifText) and in node:
       node radiftext.js page.rt > page.mei
   Data (grammar, taxonomy, edition records) comes from radiftext-data.js, written by build.py.
   The notation itself is described in README.md and on the editor page.
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./radiftext-data.js"));
  else root.RadifText = factory(root.RADIF_DATA);
})(typeof self !== "undefined" ? self : this, function (DATA) {
  "use strict";

  // ------------------------------------------------------------------ sign names
  // Three rules, so every name can be guessed:
  //  1. One name per grammar value, never per combination. A sign is [value setting setting …].
  //  2. The value's name is the dataset's Persian term (osf_upload/vocabulary.csv) in plain ASCII:
  //     no diacritics, ezafe and "be"/"o" dropped, words joined by "-", and the family word left out
  //     where the type already says it (mezrāb-e rāst → rast, eshāreh be pāyin → payin). Where the
  //     Persian term is itself a Western word (teril, vibrāsiyon), the Western word is the name: trill, vibrato, repeat.
  //     Bedun-e mezrāb (no stroke) is named in English: unplucked.
  //     Fingers and strings are written in English, as fingerings are: f2, f2 s3, thumb.
  //  3. Settings are the grammar's own parameter values in English (short, inverted, koron, third, up …).
  //     A compound value used as a setting joins value and setting with "-" (riz-short, dorrab-inverted).
  //  Signs with no radif meaning use MEI's own English names (staccato, fermata, p, cresc).
  const SIGNS = {
    // St, stroke (mezrāb): an <artic> on the note, or a <dir> over a passage << … >>
    rast: { type: "St", head: "st.rast", fa: "مضراب راست", set: "" },
    chap: { type: "St", head: "st.chap", fa: "مضراب چپ", set: "" },
    unplucked: { type: "St", head: "st.nostroke", fa: "بدون مضراب", set: "" },
    // CS, compound stroke: an <artic>
    riz: { type: "CS", head: "cs.riz", fa: "ریز", set: "short | long" },
    dorrab: { type: "CS", head: "cs.dorrab", fa: "دراب", set: "inverted, 2 | 3 (finger of the last note), riz (played on into a riz: its sign over the riz's)" },
    // Tr, trill: a <trill>
    trill: { type: "Tr", head: "tr.trill", fa: "تریل", set: "lower (to the note below), koron | sori | flat | natural | koron-flat | sori-flat | third | fourth, single-string, riz | riz-short | riz-long | dorrab | dorrab-inverted" },
    // Aux, eshāreh figures: <ornam>, or <mordent> for the two-neighbour figures
    tekiyeh: { type: "Aux", head: "aux.type1", el: "ornam", accid: "accidupper", fa: "تکیه", set: "koron | sori | flat | natural | koron-flat | sori-flat, trill | riz | riz-short | riz-long | dorrab, third | fourth (the note a third or a fourth away)" },
    payin: { type: "Aux", head: "aux.type2", el: "ornam", accid: "accidlower", fa: "اشاره به پایین", set: "as tekiyeh" },
    "bala-payin": { type: "Aux", head: "aux.type3", el: "mordent", form: "upper", accid: "accidupper", fa: "اشاره به بالا و پایین", set: "as tekiyeh" },
    "payin-bala": { type: "Aux", head: "aux.type4", el: "mordent", form: "lower", accid: "accidlower", fa: "اشاره به پایین و بالا", set: "as tekiyeh" },
    zinat: { type: "Aux", head: "aux.unspecified", el: "ornam", accid: "accidupper", fa: "نت زینت", set: "as tekiyeh" },
    // Vib, vibrato: an <ornam>
    naleh: { type: "Vib", head: "vib.light", fa: "ناله", set: "up | down | both | one-sided" },
    malesh: { type: "Vib", head: "vib.strong", fa: "مالش", set: "up | down | both | one-sided" },
    vibrato: { type: "Vib", head: "vib.unspecified", fa: "ویبراسیون", set: "up | down | both | one-sided" },
    // Perf, finger and string: a <fing>. In English, as fingerings are written: f1 … f4, f0 the open string,
    // thumb; the string as a setting, s1 … s6 ([f2 s3]); a string alone only on a trill ([trill, s2]: the trill on
    // string 2, its number printed after the tr)
    f0: { type: "Perf", head: "perf.fing", facets: ["perf.f.0"], fa: "دست باز", set: "s1 … s6" },
    f1: { type: "Perf", head: "perf.fing", facets: ["perf.f.1"], fa: "انگشت ۱", set: "s1 … s6" },
    f2: { type: "Perf", head: "perf.fing", facets: ["perf.f.2"], fa: "انگشت ۲", set: "s1 … s6" },
    f3: { type: "Perf", head: "perf.fing", facets: ["perf.f.3"], fa: "انگشت ۳", set: "s1 … s6" },
    f4: { type: "Perf", head: "perf.fing", facets: ["perf.f.4"], fa: "انگشت ۴", set: "s1 … s6" },
    thumb: { type: "Perf", head: "perf.fing", facets: ["perf.f.thumb"], fa: "شست", set: "s1 … s6" },
    // Rep, repetition, after a phrase << … >>
    repeat: { type: "Rep", fa: "تکرار", set: "2–12 (times it sounds), higher | lower | same, a step 1–3, bracket | A–Z, \"printed\"" },
    // signs without a grammar value
    mark: { type: null, el: "ornam", set: "@glyph of the book" },
    glissando: { type: null, el: "gliss", set: "wavy" }, // a straight line to the next note, or a wavy one (Pirniakan)
    portamento: { type: null, el: "dir", text: "port.", fa: "پورتامنتو" },
    arpeggio: { type: null, el: "arpeg", fa: "زخمه" }, // a wavy line before a chord: its notes struck one after another from the lowest (the tar's zakhmeh) // the finger slides up about a half step and back (Tajvidi)
    // Western signs: plain MEI, no radif meaning
    staccato: { type: null, el: "artic", artic: "stacc", west: true },
    staccatissimo: { type: null, el: "artic", artic: "stacciss", west: true },
    accent: { type: null, el: "artic", artic: "acc", west: true },
    tenuto: { type: null, el: "artic", artic: "ten", west: true },
    marcato: { type: null, el: "artic", artic: "marc", west: true },
    "down-bow": { type: null, el: "artic", artic: "dnbow", west: true }, // a bowed instrument's ⊓ (violin, kamancheh)
    "up-bow": { type: null, el: "artic", artic: "upbow", west: true },     // and its V
    "pizz-left": { type: null, el: "artic", artic: "lhpizz", west: true }, // a + over the note: plucked with the left hand
    // the note itself: a cross for its head, a weak note of uncertain pitch (Massoudieh 1985's crossed small note);
    // a stem with no head (its stem and flag only); a slide up into the note from below (from about a fourth: the
    // scoop), and a slanted stroke after it, falling off it (the fall) or rising (the doit): MEI's own values, drawn
    // beside the head
    ghost: { type: null, el: "head", attr: ' head.shape="x"', west: true },
    scoop: { type: null, el: "artic", artic: "scoop", glyph: "U+E5D0", west: true, set: "wavy (a wavy line into the note, as Mehrani 2001 prints it)" },
    fall: { type: null, el: "artic", artic: "fall", glyph: "U+E5DA", west: true },
    doit: { type: null, el: "artic", artic: "doit", glyph: "U+E5D4", west: true },
    fermata: { type: null, el: "fermata", west: true },
    breath: { type: null, el: "breath", west: true },
    caesura: { type: null, el: "caesura", west: true }, // a // over the staff: a sudden stop, a short silence (Tajvidi 1991)
    turn: { type: null, el: "turn", west: true },
    tempo: { type: null, el: "tempo", west: true },
    cresc: { type: null, el: "hairpin", form: "cres", west: true },
    dim: { type: null, el: "hairpin", form: "dim", west: true },
    // jumps: a <repeatMark>. [segno] 𝄋 where the music is taken up again; [dal-segno] go back to it (D.S., or as the
    // book prints it, in quotes: Hedayat's second 𝄋, [dal-segno "𝄋"]); [fine] where it then ends ([fine "fine"] as printed)
    segno: { type: null, el: "repeatMark", func: "segno", west: true },
    "dal-segno": { type: null, el: "repeatMark", func: "dalSegno", west: true },
    fine: { type: null, el: "repeatMark", func: "fine", west: true },
  };
  for (const d of ["ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "sf", "sfz", "fp"]) SIGNS[d] = { type: null, el: "dynam", text: d, west: true };

  // A class for a printed word in the music: ["فرود" forud] tags the <dir> as type="radif-forud".
  // These are the sub-gusheh / structural kinds a transcriber writes in brackets; an untagged ["…"] stays a plain <dir>.
  const DIRCLASS = {
    forud: "forud", gusheh: "subgusheh", subgusheh: "subgusheh", variant: "variant",
    tahrir: "tahrir", eshareh: "eshareh", modulation: "modulation", ossia: "ossia",
    force: "force", verse: "verse", section: "section",
  };

  const ACC = { k: "koron", s: "sori", b: "f", "#": "s", n: "n" };            // in note names: Bk4, F#4
  const ACC_WORD = { koron: "koron", sori: "sori", flat: "f", natural: "n" };               // as a setting of a sign
  const NESTED_CS = { riz: ["c.riz"], "riz-short": ["c.riz", "c.riz.short"], "riz-long": ["c.riz", "c.riz.long"],
    dorrab: ["c.dorrab"], "dorrab-inverted": ["c.dorrab", "c.dorrab.inverted"] };
  const PARAMS = {
    CS: { inverted: "cs.dorrab.inverted", 2: "cs.dorrab.f2", 3: "cs.dorrab.f3", riz: "cs.dorrab.riz", short: "cs.riz.short", long: "cs.riz.long" },
    Tr: { "koron-flat": "tr.a.koron-flat", "sori-flat": "tr.a.sori-flat", third: "tr.t.interval3", fourth: "tr.t.interval4", "single-string": "tr.k.singlestring", lower: "tr.d.lower" },
    Aux: { "koron-flat": "aux.a.koron-flat", "sori-flat": "aux.a.sori-flat", trill: "aux.m.trill", third: "aux.t.interval3", fourth: "aux.t.interval4" },
    Vib: { up: "vib.d.up", down: "vib.d.down", both: "vib.d.both", "one-sided": "vib.d.onesided" },
    Perf: {},
  };
  for (const n of [1, 2, 3, 4, 5, 6]) PARAMS.Perf["s" + n] = "perf.s." + n;

  const DUR = { 1: 1, 2: 2, 4: 4, 8: 8, 16: 16, 32: 32, 64: 64 };
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  // a book that prints a word for a repetition played higher or lower, in a bracket of its own (Saba 1981: بیشتر, کمتر)
  const REPEAT_WORDS = { "Saba 1981": { higher: "بیشتر", lower: "کمتر" } };
  const slug = (s) => String(s).toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const isPersian = (s) => /[؀-ۿ]/.test(s);

  // ------------------------------------------------------------------ tokenizer
  function tokenize(line, ln) {
    const out = [];
    let i = 0;
    const push = (kind, text, col) => out.push({ kind, text, line: ln, col: col + 1, len: kind === "signs" || kind === "lyric" ? text.length + 2 : text.length });
    while (i < line.length) {
      const c = line[i];
      if (c === "%") break; // comment
      if (/\s/.test(c)) { i++; continue; }
      if (c === '"') {
        const j = line.indexOf('"', i + 1);
        if (j < 0) { push("error", "a lyric is opened with \" but never closed", i); break; }
        push("lyric", line.slice(i + 1, j), i); i = j + 1; continue;
      }
      // [1 [2 …: a first, second … ending, right after a barline (or at the start of a line); a ] on its own ends it with its measure
      const lastK = out.length ? out[out.length - 1].kind : "bar";
      const E = c === "[" && lastK === "bar" && line.slice(i).match(/^\[(\d)(?=\s|$)/);
      if (E) { push("ending", E[1], i); i += 2; continue; }
      if (c === "]" && out.length && (lastK === "bar" || /\s/.test(line[i - 1] || ""))) { push("endingclose", "]", i); i++; continue; } // a ] on its own
      if (c === "[") {
        let j = i + 1, inq = false;
        while (j < line.length && (line[j] !== "]" || inq)) { if (line[j] === '"') inq = !inq; j++; }
        if (j >= line.length) { push("error", "a sign is opened with [ but never closed", i); break; }
        push("signs", line.slice(i + 1, j), i); i = j + 1; continue;
      }
      if (line.startsWith("<<", i)) { push("spanopen", "<<", i); i += 2; continue; }
      if (line.startsWith(">>", i)) { push("spanclose", ">>", i); i += 2; continue; }
      if (line.startsWith("||", i)) { push("bar", "||", i); i += 2; continue; }
      if (line.startsWith("|:", i)) { push("bar", "|:", i); i += 2; continue; }
      if (line.startsWith(":|", i)) { push("bar", ":|", i); i += 2; continue; }
      if (line.startsWith("|.", i)) { push("bar", "|.", i); i += 2; continue; }
      if (line.startsWith(".|", i)) { push("error", "a dotted or dashed barline is written -|, not .|", i); i += 2; continue; }
      if (line.startsWith("-|", i) && (i === 0 || /\s/.test(line[i - 1]))) { push("bar", "-|", i); i += 2; continue; } // a dashed barline (after a space: C4- | is a tie)
      if (c === "|") { push("bar", "|", i); i++; continue; }
      const L = line.slice(i).match(/^\(([A-Z])\)/);
      if (L) { push("rptletter", L[1], i); i += 3; continue; }
      if (line.startsWith(".////.", i)) { push("rptsimile4", ".////.", i); i += 6; continue; }
      if (line.startsWith(".//.", i)) { push("rptsimile2", ".//.", i); i += 4; continue; }
      if (line.startsWith("./.", i)) { push("rptsimile", "./.", i); i += 3; continue; }
      if (c === "/" && (i + 1 >= line.length || /[\s|]/.test(line[i + 1]))) { push("rptslash", "/", i); i++; continue; }
      if (c === "(" || c === ")" || c === "{" || c === "}") { push(c, c, i); i++; continue; }
      if (c === "&") { push("voice", "&", i); i++; continue; } // the bar's second voice follows (| G4/8. A4/16 … & E3/2 |)
      let j = i;
      while (j < line.length && !/[\s"\[\](){}|%&]/.test(line[j]) && !line.startsWith("<<", j) && !line.startsWith(">>", j)) j++;
      if (j === i) { push("error", `"${c}" does not belong here${c === "]" ? " (a sign is written once in brackets: [riz+rast])" : ""}`, i); i++; continue; }
      const word = line.slice(i, j);
      if (line[j] === "{" && /^\d+(:\d+)?$/.test(word)) { push("tuplet", word, i); i = j + 1; continue; }
      // riz{ D5/2 D6/2 }: a riz between two notes (a two-note tremolo, the stems joined by tremolo beams): the two
      // alternate for the length of one of them
      if (line[j] === "{" && word === "riz") { push("ftrem", word, i); i = j + 1; continue; }
      // ~{ … } and ~~{ … }: every note of the group is a grace note (~~ slashed)
      if (line[j] === "{" && /^~~?$/.test(word)) { push("{", word + "{", i); i = j + 1; continue; }
      if (/^(\d+\/\d+|free|none)$/i.test(word)) { push("meter", word, i); i = j; continue; } // 6/4 (or free / none: free meter) after a barline: the meter from this measure on
      push("word", word, i); i = j;
    }
    return out;
  }

  // ------------------------------------------------------------------ converter
  // The alignment file (.align.json): the page image and its staves, each note's place on it, a recording and
  // each marked note's time in it. Notes are named by their ids (n1, n2 …: their order in the music file).
  //   { "format": "radif-alignment", "version": 1,
  //     "page": { "image": "scans/x.jpg", "images": ["scans/x.jpg", "scans/y.jpg"] (several pages, joined top to bottom), "staves": [[top, bottom, left, right, slope], …], "notes": { "n1": [x, y], … } },
  //     "recordings": [ { "url": "https://youtu.be/…", "performer": "Nur-Ali Borumand", "instrument": "tar", "date": "1960s",
  //                       "source": "The Mirza Abdollah Radif for Tar and Setar, Vol. 4 (Mahoor, 2006)", "notes": "…",
  //                       "marks": { "n1": 1.81, … } }, … ] }
  // performer, instrument, date, source and notes are optional (an older "label" is read as the performer).
  // A recording can also keep "range": [start, end] (seconds; at most 10 minutes) and "onsets": the times found in the
  // audio of that range by the editor's onset finder (more than the notes: ornaments are strokes too).
  // A recording is a YouTube or SoundCloud link; each has its own marks. Version 1 had one "recording" (youtube, marks).
  const ALIGN_KEYS = ["scan", "facs", "staves", "youtube", "sync"];
  // the file's JSON as the header fields the converter and the editor use (and back)
  function toAlign(a) {
    if (!a) return {};
    if (a.format !== "radif-alignment") { const o = {}; for (const k of ALIGN_KEYS) if (typeof a[k] === "string") o[k] = a[k]; if (Array.isArray(a.recs)) o.recs = a.recs; if (o.youtube && !o.recs) o.recs = [{ label: "", url: o.youtube, sync: o.sync || "" }]; return o; }
    const pg = a.page || {}, num = (v, d) => (+v).toFixed(d).replace(/\.?0+$/, "");
    const list = Array.isArray(a.recordings) ? a.recordings : a.recording ? [{ label: "", url: a.recording.youtube, marks: a.recording.marks }] : [];
    const recs = list.filter((r) => r && r.url).map((r) => ({ url: r.url, label: r.label || "",
      performer: r.performer || "", instrument: r.instrument || "", date: r.date || "", source: r.source || "", notes: r.notes || "",
      range: Array.isArray(r.range) && r.range.length === 2 ? r.range.map(Number) : null, onsets: Array.isArray(r.onsets) ? r.onsets.map(Number) : [],
      sync: Object.entries(r.marks || {}).sort((p, q) => p[1] - q[1]).map(([id, t]) => `${id}=${num(t, 2)}`).join(" ") }));
    return {
      scan: (Array.isArray(pg.images) && pg.images.length ? pg.images : [pg.image]).filter(Boolean).join(" "),
      staves: (pg.staves || []).map((v) => v.map((x, i) => (i < 4 ? Math.round(x) : (+x).toFixed(4))).join(",")).join(" "),
      facs: Object.entries(pg.notes || {}).map(([id, [x, y]]) => `${id}=${Math.round(x)},${Math.round(y)}`).join(" "),
      recs, youtube: recs[0] ? recs[0].url : "", sync: recs[0] ? recs[0].sync : "",
      detect: pg.detected && typeof pg.detected === "object" ? pg.detected : null, // what was found on the page, kept
      proof: a.proof && typeof a.proof === "object" ? a.proof : null, // proofreading: a model's reading, checked and approved
    };
  }
  function fromAlign(h) {
    const pairs = (v) => String(v || "").split(/\s+/).filter(Boolean).map((x) => x.split("=")).filter((x) => x.length === 2);
    const out = { format: "radif-alignment", version: 2 };
    if (h.scan || h.staves || h.facs) out.page = {
      image: String(h.scan || "").split(/\s+/).filter(Boolean)[0] || "",
      ...(String(h.scan || "").split(/\s+/).filter(Boolean).length > 1 ? { images: String(h.scan).split(/\s+/).filter(Boolean) } : {}),
      staves: String(h.staves || "").split(/\s+/).filter(Boolean).map((v) => v.split(",").map(Number)),
      notes: Object.fromEntries(pairs(h.facs).map(([id, xy]) => [id, xy.split(",").map(Number)])),
      ...(h.detect ? { detected: h.detect } : {}),
    };
    const recs = h.recs && h.recs.length ? h.recs : h.youtube ? [{ label: "", url: h.youtube, sync: h.sync }] : [];
    const opt = (r) => Object.fromEntries(["performer", "instrument", "date", "source", "notes"].filter((k) => r[k]).map((k) => [k, r[k]]));
    if (recs.length) out.recordings = recs.map((r) => Object.assign({ url: r.url }, r.label && !r.performer ? { performer: r.label } : {}, opt(r),
      { marks: Object.fromEntries(pairs(r.sync).map(([id, t]) => [id, +t])) },
      r.range ? { range: r.range.map((x) => +(+x).toFixed(2)) } : {}, r.onsets && r.onsets.length ? { onsets: r.onsets.map((x) => +(+x).toFixed(3)) } : {}));
    if (h.proof) out.proof = h.proof;
    return out;
  }
  // a music file that still holds alignment lines: the lines, taken out (for files written before the split)
  function splitAlign(text) {
    const align = {}, keep = [];
    let inHeader = true;
    for (const l of text.split("\n")) {
      const m = inHeader && l.match(/^\s*(scan|facs|staves|youtube|sync)\s*:\s*(.*?)\s*$/i);
      if (m) { align[m[1].toLowerCase()] = m[2]; continue; }
      if (inHeader && l.trim() && !/^\s*%/.test(l) && !/^\s*[a-z][a-z-]*\s*:/i.test(l)) inHeader = false;
      keep.push(l);
    }
    return { text: keep.join("\n"), align };
  }
  // the closest known name to a mistyped one (at most two letters off), for "unknown sign" messages
  function nearest(w, names) {
    const d = (a, b) => {
      const m = Array.from({ length: b.length + 1 }, (_, j) => j);
      for (let i = 1; i <= a.length; i++) { let prev = m[0]; m[0] = i; for (let j = 1; j <= b.length; j++) { const t = m[j]; m[j] = Math.min(m[j] + 1, m[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1)); prev = t; } }
      return m[b.length];
    };
    let best = "", bd = 3;
    for (const n of names) { const k = d(w.toLowerCase(), n); if (k < bd) { bd = k; best = n; } }
    return bd <= Math.min(2, Math.floor(w.length / 2)) ? best : "";
  }
  function convert(text, opts) {
    opts = opts || {};
    // a piano's grand staff: a system's lower staff on the next line, starting with + (clef: G F)
    if (!opts.staff && /^[ \t]*\+/m.test(text)) return grandStaff(text, opts);
    const errors = [], warnings = [];
    // each message keeps where it happens: the line, the column, and how many characters (the token) it is about
    const at = (t) => ({ line: t ? t.line : 0, col: t ? t.col : 0, len: t ? (t.len != null ? t.len : t.text ? t.text.length : 0) : 0 });
    const err = (t, msg) => errors.push(Object.assign(at(t), { msg }));
    const warn = (t, msg) => warnings.push(Object.assign(at(t), { msg }));

    // header
    const H = { heading: [], couplet: [] };
    const lines = text.split(/\r?\n/);
    const HL = {}; // where each header line is, for its messages: hdr("key") → its value; hdr("key", "Bk") → that word in it
    let first = 0;
    for (; first < lines.length; first++) {
      const l = lines[first].replace(/%.*/, "");
      if (!l.trim()) continue;
      const m = l.match(/^\s*([a-z][a-z-]*)\s*:\s*(.*?)\s*$/i);
      if (!m || /^[A-Ga-g][#bksn]?\d/.test(l.trim())) break;
      const key = m[1].toLowerCase();
      if (key === "heading" || key === "couplet") H[key].push(m[2]); else H[key] = m[2];
      HL[key] = { line: first + 1, text: l };
    }
    const hdr = (k, word) => {
      const h = HL[k];
      if (!h) return { line: 1, col: 1, len: 0 };
      const v = h.text.indexOf(":") + 1 + (h.text.slice(h.text.indexOf(":") + 1).match(/^\s*/)[0].length);
      const w = word ? h.text.indexOf(word, v) : -1;
      return w >= 0 ? { line: h.line, col: w + 1, len: word.length } : { line: h.line, col: v + 1, len: h.text.trimEnd().length - v };
    };
    // the alignment (the page image and a recording, tied to the notes) lives in its own file, beside the music;
    // given as opts.align (the same fields, as text), it is read as if it were in the header
    const ALIGN = toAlign(opts.align);
    for (const k of ALIGN_KEYS) if (ALIGN[k]) H[k] = ALIGN[k];
    const RECS = ALIGN.recs && ALIGN.recs.length ? ALIGN.recs : H.youtube ? [{ label: "", url: H.youtube, sync: H.sync || "" }] : [];
    const KNOWN = ["book", "school", "instrument", "title", "number", "page", "key", "time", "poem", "poet", "form", "lyrics",
      "gusheh", "dastgah", "avaz", "piece", "heading", "couplet", "scan", "ids", "clef", "youtube", "sync", "facs", "font", "staves", "order"];
    for (const k of Object.keys(H)) if (!KNOWN.includes(k)) warn(HL[k] ? { line: HL[k].line, col: 1, len: k.length } : null, `unknown header "${k}:" is ignored`);

    const ed = H.book ? DATA.editions[H.book] : null;
    if (H.book && !ed) err(hdr("book"), `book "${H.book}" is not in the dataset (${Object.keys(DATA.editions).length} editions, "Vaziri 1922")`);
    const sid = ed ? ed.sid : "x";
    const instrument = (H.instrument || (ed && ed.instrument) || "tar").toLowerCase();
    // clef: G (treble), or G8 (treble with an 8 below: it sounds an octave lower, as many tar books print it)
    // F: the bass clef. Two clefs (clef: G F) are a grand staff's, the upper staff's then the lower's (its lines start with +)
    let clefDis = "", octDown = 0, clefShape = "G", clefLine = "2";
    const clefs = (H.clef || "").trim().split(/\s+/).filter(Boolean);
    if (clefs.length > 2) err(hdr("clef"), `clef "${H.clef}": one clef, or two for a grand staff (clef: G F)`);
    if (clefs.length === 2 && !opts.staff) err(hdr("clef"), `two clefs are a grand staff's: write each system's lower staff on the next line, starting with +`);
    const clef = clefs[opts.staff === 2 ? 1 : 0] || (opts.staff === 2 ? "F" : "");
    if (clef) {
      if (/^G8$/i.test(clef)) { clefDis = ' clef.dis="8" clef.dis.place="below"'; octDown = 1; }
      else if (/^F$/i.test(clef)) { clefShape = "F"; clefLine = "4"; }
      else if (!/^G$/i.test(clef)) err(hdr("clef", clef), `clef "${clef}": write G, G8 for the treble clef with an 8 below, or F for the bass clef`);
    }
    // clef values a clef: line understands (G treble, G8 treble octave-down, F bass): [shape, line, dis, octave-down]
    const clefInfo = (v) => /^G8$/i.test(v) ? ["G", "2", ' clef.dis="8" clef.dis.place="below"', 1]
      : /^G$/i.test(v) ? ["G", "2", "", 0] : /^F$/i.test(v) ? ["F", "4", "", 0] : null;
    let openOct = octDown; // the octave-down in force where the music begins, for the opening key signature
    const pre = (H.ids ? H.ids.trim() : "n") + (opts.staff === 2 ? "b" : "");
    const [lyrLang, lyrTranslit] = (H.lyrics || "fa-Latn").split(/\s+/);

    // key signature: in the header, and again on a line of its own between systems where the book changes it
    // (key: Bb4 Eb5 Ak4, from the next system on)
    const readKey = (value, where) => {
      const list = [];
      for (const k of (value || "").split(/[\s,]+/).filter(Boolean)) {
        const m = k.match(/^([A-Ga-g])([#bksn])(\d)?$/);
        if (!m) { err(where(k), `key "${k}": write a letter, an accidental (# b k s) and an octave: Bk4`); continue; }
        list.push({ pname: m[1].toLowerCase(), accid: ACC[m[2]], oct: m[3] || null });
      }
      return list;
    };
    const keyAccid = {}, keyList = readKey(H.key, (k) => hdr("key", k));
    // in a book that prints an accidental once (its edition's accid_holds), the accidental holds for that note, same
    // octave, to the next barline or the end of the system: write it where the page prints it, the notes after sound it
    const carried = {};
    const setKey = (list) => { for (const p of Object.keys(keyAccid)) delete keyAccid[p]; for (const k of list) keyAccid[k.pname] = k.accid; };
    setKey(keyList);
    let pendingKey = null; // a key change waiting for the next system
    let pendingClef = null; // a clef change waiting for the next system (clef: F on a line of its own); [shape, line]
    let pendingPage = null; // a page of the book starting with the next system (page: 13 on a line of its own)
    const keySigOf = (list, od = octDown) => list.length ? `<keySig>${list.map((k) => `<keyAccid pname="${k.pname}"${k.oct ? ` oct="${+k.oct - od}"` : ""} accid="${k.accid}"/>`).join("")}</keySig>` : "";
    // time: 4/4 (a meter), or free / none / nothing (free meter). The barlines are always the ones written with |: the
    // meter is drawn and checked (a measure that does not hold it is a warning), never used to move a barline.
    const readMeter = (v, where) => {
      v = (v || "").trim();
      if (!v || /^(free|none)$/i.test(v)) return null;
      const m = v.match(/^(\d+)\/(\d+)$/);
      if (m) return { count: +m[1], unit: +m[2] };
      err(where, `time "${v}": write a meter (3/4), or free (none) for free meter`); return null;
    };
    let meter = readMeter(H.time, hdr("time"));
    let pendingMeter; // a change of meter waiting for the next system (undefined: none)
    // body
    const measures = [];
    const tempos = []; // the metronome marks, in order: { id of the note, bpm in quarter notes }
    let cur = null, nid = 0, rid = 0, restN = 0, lastRest = null, lastDur = 4, lastNote = null, prevNote = null;
    const stack = []; // containers: {kind: beam|tuplet, items}
    const spans = []; // open << … >> spans
    let pendingSlur = 0, pendingLeft = null, openWord = null, glissFrom = null;
    const notesById = {}, measureOf = {}; // each note, and the measure it is in
    const timeline = []; // notes and rests in order, with their time: what a passage lasts (a ./. or .//. repeats its rests too)
    let ending = null, endingRun = 0; // the open [N ending: its number, and which one (two in a row each get their own)
    const symbolDefs = []; // extra unresolved glyphs declared by [?id]
    const strAlone = []; // [trill, s2]: strings written without a finger
    const voiceTie = [null, null]; // a tie waiting in the voice not being written: the first voice's while the second is, the second's (from the bar before) until its &
    let openSlurs = [], pendingTie = null, lastSpan = null, lastSpanTok = false, prevTok = null, lastGroup = null, keepRep = false, recentSpan = null;
    const declaredUnc = new Set(ed ? ed.unc : []), holds = !!(ed && ed.accid_holds);
    const newMeasure = () => {
      cur = { events: [], controls: [], right: null, left: pendingLeft, items: null, explicit: false, key: pendingKey, clef: pendingClef, keyOct: octDown, page: pendingPage, meter, meterChange: false };
      if (pendingMeter !== undefined) { meter = pendingMeter; cur.meter = meter; cur.meterChange = true; pendingMeter = undefined; }
      if (ending) { cur.ending = ending; cur.endingRun = endingRun; }
      cur.items = cur.events; pendingLeft = null; pendingKey = null; pendingClef = null; pendingPage = null; measures.push(cur);
    };
    const container = () => (stack.length ? stack[stack.length - 1].items : cur.layer2 || cur.events);
    const closeMeasure = (right, sb) => {
      if (!cur) return;
      if (stack.length) { err(stack[stack.length - 1].tok || null, "a beam or tuplet { … } is still open at a barline"); stack.length = 0; }
      if (right) { cur.right = right; cur.explicit = true; }
      cur.sb = sb;
      // two voices: the bar's time is the first voice's (the second is checked against it); each voice keeps its own tie
      if (cur.layer2) { cur.time2 = cur.time || 0; cur.time = cur.time1; voiceTie[1] = pendingTie ? { id: pendingTie, m: cur } : null; pendingTie = voiceTie[0]; voiceTie[0] = null; }
      else if (voiceTie[1]) { err(notesById[voiceTie[1].id] && notesById[voiceTie[1].id].tok, "this tie in the second voice (after &) has no second voice to go on to in the next bar"); voiceTie[1] = null; }
      for (const k of Object.keys(carried)) delete carried[k];
      cur = null;
    };

    function addSign(note, tok, isSpan) {
      for (const part of splitSigns(tok.text)) {
        if (!part) continue;
        if (part.startsWith('"')) { // a word printed in the music: ["rall."], ["II" below], a tagged ["فرود" forud], ["پنجه" gusheh below]
          const m = part.match(/^"([^"]*)"\s*(.*?)\s*$/);
          if (!m) { err(tok, `printed words go in quotes, then a class and/or below/above if you like: ["فرود" forud]`); continue; }
          let place = null, dtype = "";
          for (const w of (m[2] ? m[2].split(/\s+/) : [])) {
            if (w === "below" || w === "above") place = w;
            else if (DIRCLASS[w]) dtype = ` type="radif-${DIRCLASS[w]}"`;
            else { err(tok, `["…" ${w}]: after the words put a class (${Object.keys(DIRCLASS).join(", ")}) and/or below/above: ["فرود" forud]`); }
          }
          (cur || newMeasure(), cur).controls.push(`<dir${dtype} staff="1" startid="#${note.id}" place="${place || "above"}">${esc(m[1])}</dir>`);
          continue;
        }
        if (part.startsWith("?")) { unresolvedMark(note, part.slice(1), tok); continue; }
        let words = part.match(/"[^"]*"|\S+/g) || [];
        let name = words.shift(), glyph = null;
        if (name.includes("@")) [name, glyph] = name.split("@");
        const strOnly = /^s[1-6]$/.test(name); // a string without its finger: [s1] (During prints ①), [trill, s2]
        if (strOnly) words.unshift(name);
        let altsym = "";
        if (glyph) {
          const ref = ed && ed.conv.includes(glyph) ? `#conv.${sid}.${glyph}` : declaredUnc.has(glyph) ? `#unc.${sid}.${glyph}` : null;
          if (!ref) err(tok, `@${glyph}: this book has no glyph "${glyph}" (its glyphs: ${ed ? ed.conv.concat(ed.unc).join(", ") : "no book given"})`);
          else altsym = ` altsym="${ref}"`;
        }
        if (!name) { if (altsym) note.attrs += altsym; continue; } // [@glyph]: the note itself
        if (name === "repeat") {
          if (!isSpan) { err(tok, `a repetition belongs after a phrase: << … >>[${part}]`); continue; }
          if (isSpan.empty) { repeatAgain(words, tok); keepRep = true; continue; }
          let n = "";
          if (words.length && /^\d+$/.test(words[0])) n = words.shift();
          repeatSign(isSpan, n, words, tok); keepRep = true; continue;
        }
        // [8 below] / [8 above]: the note as printed, sounding an octave lower / higher (an 8 under or over it)
        if (name === "8") {
          // [8 below II] / [8 above I]: a book's II8 / I8 (Lashgari 2003): the octave only on the repeat / only the first
          // time. No @oct.ges then (the note sounds there on one pass only); the player reads the <octave>'s type
          const side = words[0], pass = words[1] || "";
          if ((side !== "below" && side !== "above") || words.length > 2 || (pass && pass !== "I" && pass !== "II")) { err(tok, `write [8 below] (an octave lower) or [8 above] (an octave higher); I or II after it when the book prints I8 or II8 (the first time only, the repeat only): [8 below II]`); continue; }
          if (pass) {
            if (!isSpan) { err(tok, `I8 / II8 stand under or over a phrase: << … >>[8 ${side} ${pass}]`); continue; }
            (cur || newMeasure(), cur).controls.push(`<octave xml:id="o8p${pass.length}-${isSpan.start}" type="radif-pass${pass.length}" staff="1" startid="#${isSpan.start}" endid="#${isSpan.end}" dis="8" dis.place="${side}" extender="true"/>`);
            continue;
          }
          if (isSpan) { // << … >>[8 below]: a passage under an 8va bassa (8va) line, every note of it at the octave it sounds
            const ids = Object.keys(notesById), a = ids.indexOf(isSpan.start), b = ids.indexOf(isSpan.end);
            for (const id of ids.slice(a, b + 1)) notesById[id].attrs = notesById[id].attrs.replace(/ oct="(\d+)"/, (m, o) => `${m} oct.ges="${+o + (side === "below" ? -1 : 1)}"`);
            (cur || newMeasure(), cur).controls.push(`<octave staff="1" startid="#${isSpan.start}" endid="#${isSpan.end}" dis="8" dis.place="${side}" extender="true"/>`);
            continue;
          }
          note.attrs = note.attrs.replace(/ oct="(\d+)"/, (m, o) => `${m} oct.ges="${+o + (side === "below" ? -1 : 1)}"`);
          (cur || newMeasure(), cur).controls.push(`<octave staff="1" startid="#${note.id}" endid="#${note.id}" dis="8" dis.place="${side}" extender="false"/>`);
          continue;
        }
        // [poem "…"]: a line of the poem printed under the music as one run (not under its notes syllable by syllable,
        // which is a lyric): after << … >> over the notes it stands under, or on the note it begins at
        if (name === "poem") {
          const txt = words.filter((x) => x.startsWith('"')).map((x) => x.slice(1, -1)).join(" ").trim();
          if (!txt || words.some((x) => !x.startsWith('"'))) { err(tok, `write the line as printed, in quotes: [poem "…"], over its notes << … >>[poem "…"]`); continue; }
          const at = isSpan ? ` startid="#${isSpan.start}" endid="#${isSpan.end}"` : ` startid="#${note.id}"`;
          const m = measureOf[isSpan ? isSpan.start : note.id] || cur || (newMeasure(), cur);
          m.controls.push(`<dir type="radif-poem" staff="1"${at} place="below" extender="false" xml:lang="${isPersian(txt) ? "fa" : lyrLang}">${esc(txt)}</dir>`);
          continue;
        }
        const S = strOnly ? { type: "Perf", head: "perf.fing" } : SIGNS[name];
        if (name.startsWith("[")) { err(tok, `write a sign in one pair of brackets: [${name.replace(/^\[+/, "")}]`); continue; }
        if (!S) { const near = nearest(name, Object.keys(SIGNS)); err(tok, near ? `unknown sign "${name}": ${near}?` : `unknown sign "${name}". Known: ${Object.keys(SIGNS).join(", ")}`); continue; }
        if (S.type === "Rep") { err(tok, "repeat belongs after a phrase: << … >>[repeat 3]"); continue; }
        const facets = (S.facets || []).slice(), attrs = [];
        let text = S.text, place = "", lform = "", metro = null, aglyph = S.glyph, atype = "";
        for (let w of words) {
          // a metronome mark, as printed: [tempo 4=72], a dotted quarter [tempo 4.=56]
          if (S.el === "tempo" && /=/.test(w)) {
            const m = w.match(/^(1|2|4|8|16)(\.{0,2})=(\d+(?:\.\d+)?)$/);
            if (!m) { err(tok, `tempo "${w}": write the note and the number as printed, with no spaces: 4=72, a dotted quarter 4.=56`); continue; }
            const unit = +m[1], dots = m[2].length, mm = +m[3];
            metro = { unit, dots, mm, bpm: Math.round(mm * (4 / unit) * (2 - Math.pow(0.5, dots)) * 100) / 100 };
            continue;
          }
          if (S.el === "gliss" && w === "wavy") { lform = ' lform="wavy"'; continue; }
          if (name === "scoop" && w === "wavy") { atype = ' type="radif-wavy"'; continue; } // the wavy slide into the note: Verovio places the scoop, fixSVG draws it wavy
          if (w.startsWith('"')) { text = w.slice(1, -1); continue; }
          if (w === "below" || w === "above") { place = ` place="${w}"`; continue; }
          if (S.type === "Tr" || S.type === "Aux") {
            if (ACC_WORD[w]) { attrs.push(`${S.type === "Tr" ? "accidupper" : S.accid}="${ACC_WORD[w]}"`); continue; }
            if (NESTED_CS[w]) { facets.push(...NESTED_CS[w].map((f) => (S.type === "Tr" ? "tr." : "aux.m.") + f.replace(/^c\./, S.type === "Tr" ? "c." : ""))); continue; }
          }
          const f = (PARAMS[S.type] || {})[w];
          if (f) { facets.push(f); continue; }
          err(tok, /^s[1-6]$/.test(w) && S.type === "Tr" ? `a string is its own sign: [${name}, ${w}]` : `"${w}" is not a setting of ${name}`);
        }
        // a trill to the note below (Hormozi's wave under the note): its accidental is the lower note's, printed under it
        if (S.type === "Tr" && facets.includes("tr.d.lower")) {
          for (let i = 0; i < attrs.length; i++) attrs[i] = attrs[i].replace(/^accidupper=/, "accidlower=");
          if (!place) place = ' place="below"';
        }
        for (const f of facets) if (!DATA.tokens.includes(f)) err(tok, `${name} cannot take that setting (#${f} is not in the grammar)`);
        const exclusive = [["cs.riz.short", "cs.riz.long"], ["cs.dorrab.f2", "cs.dorrab.f3"], ["vib.d.up", "vib.d.down", "vib.d.both", "vib.d.onesided"],
          ["perf.f.thumb", "perf.f.0", "perf.f.1", "perf.f.2", "perf.f.3", "perf.f.4"], ["perf.s.1", "perf.s.2", "perf.s.3", "perf.s.4", "perf.s.5", "perf.s.6"]];
        for (const g of exclusive) if (g.filter((x) => facets.includes(x)).length > 1) err(tok, `${g.filter((x) => facets.includes(x)).join(" and ")} exclude each other`);
        if (S.type === "Perf") {
          // the finger is printed as its number; a string is shown only with a finger, by a mark around it:
          // string 1 a half circle below, string 2 a whole circle, string 3 a half circle above (drawn by drawStrings)
          const fi = facets.find((f) => f.startsWith("perf.f.")), st = facets.find((f) => f.startsWith("perf.s."));
          if (st && !fi) strAlone.push({ note, tok, s: st.slice(7) });
          else if (st && +st.slice(7) > 3) warn(tok, `string ${st.slice(7)} has no mark in this notation (only 1–3: half circle below, circle, half circle above)`);
          if (!words.some((w) => w.startsWith('"'))) text = fi ? (fi === "perf.f.thumb" ? "+" : fi.slice(7)) : st ? st.slice(7) : ""; // the thumb as 9 of 12 books print it; the display draws each school's own
        }
        const cls = S.type ? ` class="${[S.head, ...facets].map((t) => "#" + t).join(" ")}"` : "";
        const a = attrs.length ? " " + attrs.join(" ") : "";
        if (S.type && S.type !== "Aux") {
          // two vibratos side by side on one note (a naleh then a malesh, Hedayat 2013) are both kept, and two finger
          // numbers stacked on one note (Tajvidi's 4 over 0: either finger) too
          if (note.types.has(S.type) && S.type !== "Vib" && S.type !== "Perf") err(tok, `this note already has a ${S.type} value: at most one per type`);
          note.types.add(S.type);
        }
        if (isSpan) {
          if (S.type === "Tr") { cur.controls.push(`<trill staff="1" startid="#${isSpan.start}" endid="#${isSpan.end}" extender="true"${cls}${a}${altsym}${place}/>`); continue; }
          if (S.el === "hairpin") { cur.controls.push(`<hairpin staff="1" startid="#${isSpan.start}" endid="#${isSpan.end}" form="${S.form}"${place}/>`); continue; }
          // a change of speed over a passage, its words as printed with a dashed line under it (rit.- - -, accel., rall.):
          // << … >>[tempo "rit."]; the player slows down (rit., rall. …) or speeds up (accel. …) across it
          if (S.el === "tempo") {
            if (metro) { err(tok, `a metronome mark stands on its note, not over a passage: [tempo 4=72]`); continue; }
            if (!text) { err(tok, `write the words as printed over the passage: << … >>[tempo "rit."]`); continue; }
            cur.controls.push(`<dir type="radif-tempo-change" staff="1" startid="#${isSpan.start}" endid="#${isSpan.end}"${place || ' place="below"'} extender="true"><rend fontstyle="italic">${esc(text)}</rend></dir>`);
            continue;
          }
          if (S.type !== "St") { err(tok, `only a stroke, a trill, a repeat, cresc/dim or a tempo's words can span a passage << … >>`); continue; }
          cur.controls.push(`<dir staff="1" startid="#${isSpan.start}" endid="#${isSpan.end}"${cls}${altsym} extender="true">${esc(text || "")}</dir>`);
          continue;
        }
        if (S.type === "St" || S.type === "CS") note.artics.push(`<artic${cls}${altsym}${place}/>`);
        else if (S.type === "Tr") cur.controls.push(`<trill xml:id="${note.id}-tr" staff="1" startid="#${note.id}"${cls}${a}${altsym}${place}/>`);
        else if (S.type === "Aux") cur.controls.push(`<${S.el} staff="1" startid="#${note.id}"${S.form ? ` form="${S.form}"` : ""}${cls}${a}${altsym}${place}/>`);
        else if (S.type === "Vib") cur.controls.push(`<ornam staff="1" startid="#${note.id}"${cls}${altsym}${place}/>`);
        else if (S.type === "Perf") cur.controls.push(`<fing xml:id="${note.id}-fing${(note.fings = (note.fings || 0) + 1) > 1 ? note.fings : ""}" staff="1" startid="#${note.id}"${cls}${altsym}${place}>${esc(text || "")}</fing>`);
        else if (S.el === "ornam") cur.controls.push(`<ornam staff="1" startid="#${note.id}"${altsym}${place || ' place="below"'}/>`);
        else if (S.el === "gliss") glissFrom = { id: note.id, altsym: altsym + lform, measure: cur, voice2: !!note.voice2 };
        else if (S.el === "arpeg") cur.controls.push(`<arpeg staff="1" plist="#${note.id}" startid="#${note.id}"/>`);
        else if (S.el === "dir") cur.controls.push(`<dir type="radif-${name}" staff="1" startid="#${note.id}"${place || ' place="above"'}><rend fontstyle="italic">${esc(S.text)}</rend></dir>`);
        else if (S.el === "artic") note.artics.push(`<artic artic="${S.artic}"${atype}${aglyph ? ` glyph.auth="smufl" glyph.num="${aglyph}"` : ""}${place}/>`);
        else if (S.el === "head") { if (!note.attrs.includes(S.attr.trim().split("=")[0])) note.attrs += S.attr; }
        else if (S.el === "dynam") cur.controls.push(`<dynam staff="1" startid="#${note.id}"${place || ' place="below"'}>${esc(S.text)}</dynam>`);
        else if (S.el === "tempo") {
          // the words as printed, then the note and "= 56": the note and its dots as the music font's metronome glyphs
          // (SMuFL; text fonts have no half note), which Verovio draws in the music font;
          // midi.bpm is the speed in quarter notes, which the player follows from this note on
          const NOTE = { 1: "\uE1D2", 2: "\uE1D3", 4: "\uE1D5", 8: "\uE1D7", 16: "\uE1D9" };
          const mmText = metro ? `<rend glyph.auth="smufl" fontsize="50%">${NOTE[metro.unit]}${"\uE1E7".repeat(metro.dots)}</rend> = ${metro.mm}` : "";
          const mmAttrs = metro ? ` mm="${metro.mm}" mm.unit="${metro.unit}"${metro.dots ? ` mm.dots="${metro.dots}"` : ""} midi.bpm="${metro.bpm}"` : "";
          if (!text && !metro) err(tok, `tempo: give the words or the metronome mark as printed: [tempo "Lento"], [tempo 4.=56]`);
          cur.controls.push(`<tempo xml:id="${note.id}-tempo" staff="1" startid="#${note.id}"${place || ' place="above"'}${mmAttrs}>${[text && esc(text), mmText].filter(Boolean).join(" ")}</tempo>`);
          if (metro) tempos.push({ id: note.id, bpm: metro.bpm });
        }
        else if (S.el === "repeatMark") {
          // as printed: the sign's own glyph (segno 𝄋, D.S.) or its words; a 𝄋 in quotes is the segno glyph (a text font has none)
          const glyph = text === "𝄋" ? ' glyph.auth="smufl" glyph.num="U+E047"' : "";
          (cur || newMeasure(), cur).controls.push(`<repeatMark staff="1" startid="#${note.id}" func="${S.func}"${place || ' place="above"'}${glyph}>${glyph || !text ? "" : esc(text)}</repeatMark>`);
        }
        else if (S.el === "hairpin") err(tok, `${name} spans a passage: << … >>[${name}]`);
        else if (S.el) cur.controls.push(`<${S.el} staff="1" startid="#${note.id}"${place}/>`);
      }
    }
    // [a, b] or [a+b]: several signs on one note (riz+rast: two values, drawn together)
    function splitSigns(s) { return (s.match(/(?:"[^"]*"|[^,;+])+/g) || []).map((x) => x.trim()); }

    function unresolvedMark(note, spec, tok) {
      const words = spec.match(/"[^"]*"|\S+/g) || [];
      let id = words.shift() || `mark-${symbolDefs.length + 1}`, place = "below";
      const cands = [], reason = [];
      for (const w of words) {
        if (w.startsWith('"')) reason.push(w.slice(1, -1));
        else if (w === "above" || w === "below") place = w;
        else cands.push(w);
      }
      if (!declaredUnc.has(id)) {
        declaredUnc.add(id);
        symbolDefs.push(`<symbolDef xml:id="unc.${sid}.${esc(id)}"><symName>unresolved glyph</symName>` +
          `<symProp><propName type="local">status</propName><propValue>unresolved</propValue></symProp>` +
          (cands.length ? cands : ["x.unknown"]).map((c) => `<symProp><propName type="local">candidate_reading</propName><propValue>${esc(c)}</propValue></symProp>`).join("") +
          (reason.length ? `<symProp><propName type="local">reason</propName><propValue>${esc(reason.join(" "))}</propValue></symProp>` : "") + `</symbolDef>`);
      }
      cur.controls.push(`<dir staff="1" startid="#${note.id}" place="${place}"><symbol altsym="#unc.${sid}.${esc(id)}"/></dir>`);
    }

    // A repetition: one <dir> over the phrase (its meaning) + the marks the edition prints.
    //   box     << … >>[x3]          frame, count beside it (default)
    //   slash   << … >> / /           a / per repetition (a <beatRpt>); without << >> the phrase is a reading
    //   simile  << … >> ./.           Vaziri's ./. (an <mRpt>)
    //           << … | … >> .//.      the last two measures again (an <mRpt2>): the sign stands on the barline
    //                                 between two empty measures, and .//. writes both
    //   bracket << … >>[bracket] /    |-| under the phrase and under the /
    //   letter  << … >>[A] … (A)      A under the phrase, (A) where it comes back, no sign
    const reps = [], labels = {};
    let openRep = null;
    function repeatSign(span, n, words, tok, mark) {
      const facets = ["rep.repeat"];
      if (n) { if (+n < 2 || +n > 12) err(tok, `x${n}: a repeat sounds 2 to 12 times`); else facets.push("rep.n." + n); }
      let printed = n || "", label = null;
      for (const w of words) {
        if (["higher", "lower", "same"].includes(w)) facets.push("rep.p." + w);
        else if (/^[123]$/.test(w)) facets.push("rep.d." + w);
        else if (w === "bracket") mark = "bracket";
        else if (/^[A-Z]$/.test(w)) { label = w; mark = "letter"; }
        else if (w.startsWith('"')) printed = w.slice(1, -1);
        else err(tok, `"${w}" is not a setting of repeat (a count 2–12 first, then higher, lower, same, a step 1–3, bracket, a letter A–Z, or the printed "text")`);
      }
      if ((facets.includes("rep.p.higher") || facets.includes("rep.p.lower")) && !facets.some((f) => f.startsWith("rep.d."))) facets.push("rep.d.1");
      rid++;
      const r = { id: "r" + rid, span, facets, printed, mark: mark || "box", label, signs: 0, n: n ? +n : null, cert: "", tok };
      r.toString = () => {
        const fs = r.facets.slice();
        const nn = r.n || (r.signs ? Math.min(12, r.signs + 1) : null);
        if (nn && !fs.some((f) => f.startsWith("rep.n."))) fs.push("rep.n." + nn);
        fs.push("rep.mark." + r.mark);
        const text = r.mark === "letter" ? (r.first ? r.label : "") : r.mark === "box" ? r.printed : "";
        return `<dir xml:id="${r.id}" staff="1" startid="#${r.span.from || r.span.start}" endid="#${r.span.endRest || r.span.end}" class="${fs.map((t) => "#" + t).join(" ")}"${r.unmarked ? ' type="radif-unmarked"' : ""}${r.mark === "letter" ? ` place="below" label="${r.label}"` : ""}>${esc(text)}</dir>`;
      };
      cur.controls.push(r);
      reps.push(r);
      if (label) { if (labels[label]) err(tok, `phrase ${label} is already marked`); labels[label] = r; r.first = true; }
      openRep = r; lastRepeat = r; lastRepNid = nid;
      return r;
    }
    // << >>[repeat lower] right after a repeat: its phrase once more, in a bracket (or box) of its own, moved from the
    // repetition before by its own step (Saba's chain of brackets: ./., then بیشتر a note higher, کمتر a note lower …)
    let lastRepeat = null, lastRepNid = -1;
    function repeatAgain(words, tok) {
      if (!cur) newMeasure();
      let r = lastRepeat;
      // << >>[repeat bracket] (no step, no words) is no sign of its own: it marks the phrase before it as repeated, the
      // signs after it in brackets
      const own = words.some((w) => ["higher", "lower", "same"].includes(w) || w.startsWith('"'));
      if (!own && r && lastRepNid === nid && r.mark !== "letter") { if (r.mark !== "bracket") { r.mark = "bracket"; r.unmarked = true; } return; }
      if (!r || lastRepNid !== nid || r.mark === "letter") {
        // none just before: it marks the phrase before it as repeated (the last beam group, else the last measure, else
        // the last note), as a ./. alone does; the book draws no bracket under that phrase, only under the signs after
        const prevBar = measures.length > 1 && !(cur && cur.events.length) ? measures[measures.length - 2] : null;
        const span = lastGroup || (prevBar && prevBar.first ? { start: prevBar.first, end: prevBar.last, bars: [prevBar] } : lastNote ? { start: lastNote.id, end: lastNote.id } : null);
        if (!span) { err(tok, "an empty << >>[repeat …] repeats the phrase before it, but there is none"); return; }
        warn(tok, `the source does not mark which notes repeat; read as ${span.start}–${span.end}. Mark it with << … >> if you know.`);
        r = repeatSign(span, "", words.filter((w) => w === "bracket" || w.startsWith('"') || /^[A-Z]$/.test(w)), tok);
        r.unmarked = true;
        return;
      }
      let p = "same", d = 1, printed = "";
      for (const w of words) {
        if (["higher", "lower", "same"].includes(w)) p = w;
        else if (/^[123]$/.test(w)) d = +w;
        else if (w === "bracket") continue;
        else if (w.startsWith('"')) printed = w.slice(1, -1);
        else err(tok, `"${w}" is not a setting of a phrase played again (higher, lower, same, a step 1–3, or the printed "text")`);
      }
      r.signs++;
      if (r.n && r.signs > r.n - 1) warn(tok, `x${r.n} sounds ${r.n} times, but ${r.signs} signs follow`);
      const word = printed || (REPEAT_WORDS[H.book] || {})[p] || "./.";
      const cls = p === "same" ? "" : ` class="#rep.p.${p} #rep.d.${d}"`;
      // a word takes the room of a half note on the line (drawn only: a repeat sign takes no time of its own)
      container().push(`<space xml:id="${r.id}s${r.signs}" dur="${word === "./." ? 4 : 2}" type="radif-repeat-sign" corresp="#${r.id}"${cls} label="${esc(word)}"/>`);
      cur.time = (cur.time || 0) + spanTime(r.span);
      lastRepNid = nid;
    }
    function spanTime(span) {
      // a bar repeat (./., .//.) lasts as long as the bars it repeats, a rest that ends them included
      if (span.bars && span.bars.every((b) => b && b.time != null)) return span.bars.reduce((a, b) => a + (b.time1 != null ? Math.max(b.time1, b.time) : b.time), 0);
      let t = 0, on = false;
      for (const it of timeline) { if (it.id === (span.from || span.start)) on = true; if (on && !it.voice2) t += it.t || 0; if (it.id === span.end) break; } // a second voice (&) adds no time; a rest inside the passage does
      return t;
    }
    // a / or ./. after a phrase
    function repeatMark(tok, kind) {
      if (!cur) newMeasure();
      let r = openRep;
      if (r && r.mark === "letter") { err(tok, `phrase ${r.label} comes back as (${r.label}), not with a sign`); return; }
      if (!r) {
        let span = recentSpan; // << … >> just before, perhaps across a barline
        if (!span) {
          // nothing marks the phrase: the last beam group, else the last measure (./.) or two (.//.), else the last note
          const prevBar = measures.length > 1 && !cur.events.length ? measures[measures.length - 2] : null;
          const prev2 = measures.length > 2 && !cur.events.length ? measures[measures.length - 3] : null;
          if (kind === "simile4") {
            const prev4 = measures.length > 4 && !cur.events.length ? measures[measures.length - 5] : null;
            if (!(prev4 && prev4.first && prevBar.last)) { err(tok, ".////. repeats the four measures before it, but there are not four"); return; }
            span = { start: prev4.first, end: prevBar.last, bars: measures.slice(-5, -1) };
          } else if (kind === "simile2") {
            if (!(prev2 && prev2.first && prevBar.last)) { err(tok, ".//. repeats the two measures before it, but there are not two"); return; }
            span = { start: prev2.first, end: prevBar.last, bars: [prev2, prevBar] };
          } else if (kind === "simile" && prevBar && prevBar.first && !(lastGroup && prevTok && prevTok.kind === "}")) span = { start: prevBar.first, end: prevBar.last, bars: [prevBar] };
          else
          span = lastGroup && prevTok && prevTok.kind === "}" ? lastGroup
            : kind === "simile" && prevBar && prevBar.first ? { start: prevBar.first, end: prevBar.last, bars: [prevBar] }
            : lastNote ? { start: lastNote.id, end: lastNote.id } : null;
          if (!span) { err(tok, `${tok.text} repeats the phrase before it, but there is none`); return; }
          // a measure repeat names its measures; only a / after loose notes leaves the phrase unknown
          const byBar = (kind === "simile4" || kind === "simile2" || kind === "simile") && measures.some((m) => m.first === span.start) && measures.some((m) => m.last === span.end);
          if (!byBar) warn(tok, `${tok.text}: the source does not mark which notes repeat; read as ${span.start}–${span.end}. Mark it with << … >> if you know.`);
          r = repeatSign(span, "", [], tok, kind === "simile2" || kind === "simile4" ? "simile" : kind);
        } else r = repeatSign(span, "", [], tok, kind === "simile2" || kind === "simile4" ? "simile" : kind);
      }
      if (r.mark === "box") r.mark = kind === "simile2" || kind === "simile4" ? "simile" : kind;
      // the books print a bracket's sign as ./. (Maroufi, Lashgari, Shahnazi …) or as /: both are written as printed,
      // and both stand inside the line (a free-meter phrase), so ./. here is drawn as the in-line sign, not a measure repeat
      if (r.mark === "bracket" && kind === "simile") kind = "slash";
      if (r.mark === "bracket" && (kind === "simile2" || kind === "simile4")) warn(tok, `a bracket's sign is ./. or /, not ${tok.text}`);
      r.signs++;
      if (r.n && r.signs > r.n - 1) warn(tok, `x${r.n} sounds ${r.n} times, but ${r.signs} signs follow`);
      // ./. is an <mRpt>; a / is a <space label="/"> (MEI 5.1's <beatRpt> does not validate), drawn as a slash
      if (kind === "simile2" || kind === "simile4") {
        // Verovio draws <mRpt2> as two bars in one measure, with its own barline under the sign: the measure alone holds both
        // bars; .////. (Vohdani's four bars again) is a <multiRpt num="4">, drawn with SMuFL's four-bar sign (fixSVG)
        if (cur.events.length || stack.length) err(tok, `${tok.text} stands alone between barlines: | ${tok.text} |`);
        cur.events.push(kind === "simile4" ? `<multiRpt xml:id="${r.id}s${r.signs}" num="4" type="radif-repeat-sign" corresp="#${r.id}"/>`
          : `<mRpt2 xml:id="${r.id}s${r.signs}" type="radif-repeat-sign" corresp="#${r.id}"/>`);
        cur.time = (cur.time || 0) + spanTime(r.span);
        cur.rpt2 = tok; cur.rpt2n = cur.events.length; cur.rptBars = kind === "simile4" ? 4 : 2;
        keepRep = true;
        return;
      }
      container().push(kind === "simile" ? `<mRpt xml:id="${r.id}s${r.signs}" type="radif-repeat-sign" corresp="#${r.id}"/>`
        : `<space xml:id="${r.id}s${r.signs}" dur="4" type="radif-repeat-sign" corresp="#${r.id}" label="${tok.text === "./." ? "./." : "/"}"/>`);
      cur.time = (cur.time || 0) + spanTime(r.span);
      lastRepeat = r; lastRepNid = nid;
      keepRep = true;
    }
    // (A): phrase A comes back here
    function repeatLetter(tok, L) {
      if (!cur) newMeasure();
      let r = labels[L];
      if (!r) { err(tok, `(${L}): no phrase is marked ${L}; write << … >>[${L}] first`); return; }
      if (r.signs) { r = repeatSign(r.span, "", [], tok, "letter"); r.label = L; }
      r.signs = 1; r.n = 2;
      container().push(`<space xml:id="${r.id}s1" dur="4" type="radif-repeat-sign" corresp="#${r.id}"/>`);
      cur.time = (cur.time || 0) + spanTime(r.span);
    }

    function lyric(note, tok) {
      if (!note) { err(tok, "a lyric must follow a note"); return; }
      // "" : no syllable, the held line (an extender, "a_") stops before this note, as the book prints it
      if (tok.text === "") { note.verses.push(`<verse n="1"><syl/></verse>`); if (openWord) openWord[0] = null; return; }
      const verses = tok.text.split("|");
      verses.forEach((raw, vi) => {
        if (!raw) return;
        let t = raw, cls = "";
        if (t.startsWith("+")) { cls = ' class="#lyric.inserted"'; t = t.slice(1); }
        else if (t.startsWith("*")) { cls = ' class="#lyric.repeated"'; t = t.slice(1); }
        let cont = false, con = "";
        while (/[-=_]$/.test(t)) {
          const c = t.slice(-1); t = t.slice(0, -1);
          if (c === "-") { cont = true; con = con || "d"; }
          if (c === "=") cont = true;
          if (c === "_") con = "u";
        }
        // "_" alone: no syllable, a line from this note to the next syllable (the book's line starting under a later
        // note); Verovio draws no line from an empty syllable, so it holds an invisible word joiner
        if (!t && con === "u") t = "\u2060";
        const key = vi;
        const started = openWord && openWord[key];
        const wp = started ? (cont ? "m" : "t") : (cont ? "i" : "s");
        openWord = openWord || {};
        openWord[key] = cont ? { tok } : null;
        const lang = isPersian(t) ? "fa" : lyrLang;
        const tr = lang.endsWith("-Latn") && lyrTranslit ? ` translit="${esc(lyrTranslit)}"` : "";
        note.verses.push(`<verse n="${vi + 1}" xml:lang="${lang}"${tr}><syl wordpos="${wp}"${con ? ` con="${con}"` : ""}${cls}>${esc(t)}</syl></verse>`);
      });
    }

    for (let li = first; li < lines.length; li++) {
      const km = lines[li].replace(/%.*/, "").match(/^(\s*key\s*:\s*)(.*?)\s*$/i);
      if (km) { // a key change: from the next system on (before any music, it is the opening key)
        const where = (k) => ({ line: li + 1, col: lines[li].indexOf(k, km[1].length) + 1, len: k.length });
        if (cur) err({ line: li + 1, col: 1, len: 3 }, "a key: line stands between systems; inside a system, write the change right after its barline: | [key: Bb4 Ek5] …");
        const list = readKey(km[2], where);
        if (!measures.length) { keyList.length = 0; keyList.push(...list); } else pendingKey = list;
        setKey(list);
        continue;
      }
      const tm = lines[li].replace(/%.*/, "").match(/^(\s*time\s*:\s*)(.*?)\s*$/i);
      if (tm) { // a change of meter: from the next system on (before any music, it is the opening meter)
        if (cur) err({ line: li + 1, col: 1, len: 4 }, "a change of meter comes between systems: put time: on a line of its own");
        const v = readMeter(tm[2], { line: li + 1, col: tm[1].length + 1, len: Math.max(1, tm[2].length) });
        if (!measures.length) meter = v; else pendingMeter = v;
        continue;
      }
      const pm = lines[li].replace(/%.*/, "").match(/^\s*page\s*:\s*(.*?)\s*$/i);
      if (pm) { // the book's next page starts with the next system
        if (cur) err({ line: li + 1, col: 1, len: 4 }, "a new page comes between systems: put page: on a line of its own");
        if (!pm[1]) err({ line: li + 1, col: 1, len: 5 }, "page: needs the page number as printed (page: 13)");
        pendingPage = pm[1];
        continue;
      }
      const clm = lines[li].replace(/%.*/, "").match(/^(\s*clef\s*:\s*)(.*?)\s*$/i);
      if (clm) { // a clef change from the next system on (like a key: line); inside a system it is [clef: F] after a barline
        const where = { line: li + 1, col: clm[1].length + 1, len: Math.max(1, clm[2].length) };
        if (cur) err({ line: li + 1, col: 1, len: 4 }, "a clef change stands between systems; inside a system, write it right after a barline: | [clef: F] …");
        else if (clefs.length === 2) err(where, "on a grand staff write the clef inside the music per staff: | [clef: F] …");
        else {
          const v = clm[2].trim();
          const cl = clefInfo(v);  // [shape, line, dis, octave-down]
          if (!cl) err(where, `clef "${v}": between systems, clef: G (treble), G8 (treble, octave down) or F (bass)`);
          else if (!measures.length) { clefShape = cl[0]; clefLine = cl[1]; clefDis = cl[2]; octDown = cl[3]; openOct = cl[3]; } // before any music: the opening clef
          else { pendingClef = cl; octDown = cl[3]; }  // from the next system on; the notes after here shift by the new clef's octave
        }
        continue;
      }
      const toks = tokenize(lines[li], li + 1);
      if (!toks.length) continue;
      for (const tok of toks) {
        if (tok.kind === "error") { err(tok, tok.text); continue; }
        if (!cur && !["bar"].includes(tok.kind)) newMeasure();
        if (cur && !cur.at && tok.kind !== "bar" && tok.line) cur.at = tok; // where the measure begins in the text, for its messages
        switch (tok.kind) {
          case "meter": { // a time signature printed at the start of this measure: the meter from here on (the barlines stay as written)
            if (cur.events.length) { err(tok, `a time signature goes right after a barline: | ${tok.text} …`); break; }
            const v = readMeter(tok.text, tok);
            meter = v; cur.meter = v; cur.meterChange = measures.length > 1;
            break;
          }
          case "bar": {
            if (tok.text === "|:") { if (cur && cur.events.length) closeMeasure("single"); pendingLeft = "rptstart"; ending = null; break; }
            if (!cur) { // a barline alone at the start of a line (|| on a line of its own): the bar the line before ended takes it
              const pm = measures[measures.length - 1];
              if (pm && (!pm.explicit || pm.right === "single") && tok.text !== "|") { pm.right = { "||": "dbl", ":|": "rptend", "|.": "end", "-|": "dashed" }[tok.text]; pm.explicit = true; }
              break;
            }
            if (cur.rpt2 && cur.events.length > cur.rpt2n) err(cur.rpt2, `${cur.rpt2.text} stands alone between barlines (| ${cur.rpt2.text} |)`);
            closeMeasure({ "|": "single", "||": "dbl", ":|": "rptend", "|.": "end", "-|": "dashed" }[tok.text]);
            if (tok.text !== "|" && tok.text !== "-|") ending = null; // an ending runs to the :| (or ||, |.) that closes it
            break;
          }
          case "ending": {
            if (cur.events.length) { err(tok, `an ending starts right after a barline: | [${tok.text} …`); break; }
            ending = +tok.text; endingRun++; cur.ending = ending; cur.endingRun = endingRun; cur.endingTok = tok;
            break;
          }
          case "endingclose": {
            if (!ending) { warn(tok, "] closes no ending ([1, [2 …)"); break; }
            ending = null;
            if (cur && !cur.events.length) { delete cur.ending; delete cur.endingRun; }
            break;
          }
          case "voice": { // & : the rest of the bar is its second voice, from the bar's beginning
            if (cur.layer2) { err(tok, "a bar has two voices at most: one & in a bar"); break; }
            if (stack.length) { err(stack[stack.length - 1].tok || tok, "a beam or tuplet { … } is still open at &"); stack.length = 0; }
            if (!cur.events.length) { err(tok, "& begins a bar's second voice, after its first: | G4/8. A4/16 … & E3/2 |"); break; }
            cur.layer2 = []; cur.time1 = cur.time || 0; cur.time = 0; cur.voiceTok = tok;
            voiceTie[0] = pendingTie; pendingTie = voiceTie[1] ? voiceTie[1].id : null; voiceTie[1] = null;
            break;
          }
          case "(":
            if (prevTok && prevTok.kind === ")" && prevTok.line === tok.line && prevTok.col === tok.col - 1 && lastNote) openSlurs.push({ start: lastNote.id, tok, m: cur });
            else pendingSlur++;
            break;
          case ")": closeSlur(tok); break;
          case "{": case "tuplet": case "ftrem": {
            const c = { kind: tok.kind === "{" ? "beam" : tok.kind === "ftrem" ? "ftrem" : "tuplet", items: [], tok, grace: tok.kind === "{" && tok.text !== "{" ? tok.text.slice(0, -1) : "" };
            if (tok.kind === "tuplet") { const [a, b] = tok.text.split(":"); c.num = +a; c.numbase = b ? +b : (+a === 3 ? 2 : +a === 6 ? 4 : +a === 5 ? 4 : 2); }
            container().push(c); stack.push(c); break;
          }
          case "}": {
            if (!stack.length) { err(tok, "} closes nothing"); break; }
            const c = stack.pop(), ids = [];
            if (c.kind === "ftrem") { // two notes (or chords) of one written length, nothing else
              const ns = c.items.filter((it) => typeof it !== "string");
              const len = (n) => (n.attrs.match(/ dur="(\d+)"/) || [])[1] + "." + ((n.attrs.match(/ dots="(\d)"/) || [])[1] || 0);
              if (ns.length !== 2 || ns.some((n) => n.kind || n.rest || !n.attrs || / grace=/.test(n.attrs)) || len(ns[0]) !== len(ns[1]))
                err(c.tok, "riz{ … } holds two notes of one length, the two the riz goes between: riz{D5/2 D6/2}");
            }
            const walk = (items) => items.forEach((it) => (it.items ? walk(it.items) : it.id && ids.push(it.id)));
            walk(c.items);
            if (ids.length) lastGroup = { start: ids[0], end: ids[ids.length - 1] };
            break;
          }
          case "rptslash": repeatMark(tok, "slash"); break;
          case "rptsimile": repeatMark(tok, "simile"); break;
          case "rptsimile2": repeatMark(tok, "simile2"); break;
          case "rptsimile4": repeatMark(tok, "simile4"); break;
          case "rptletter": repeatLetter(tok, tok.text); recentSpan = null; break;
          case "spanopen": spans.push({ startIndex: nid + 1, tok }); break;
          case "spanclose": {
            const sp = spans.pop();
            if (!sp) { err(tok, ">> closes no << phrase"); break; }
            sp.start = pre + sp.startIndex; sp.end = lastNote ? lastNote.id : null;
            sp.empty = nid + 1 === sp.startIndex; // << >> with no note: the phrase of the repeat before it, played again
            // a phrase that ends with a rest (… r/8 >>): a repeat takes the rest in (its bracket runs under it, it sounds again)
            sp.endRest = lastRest ? lastRest.id : null;
            lastSpan = sp; lastSpanTok = true; recentSpan = sp; continue;
          }
          case "signs": {
            // a key change printed inside a system, right after a barline: | [key: Bb4 Ek5] … (the key from this bar on;
            // [key:] alone: no key). Between systems it is a key: line of its own
            // a clef printed inside the music, before the note it stands by: | [clef: G] … (G, or F the bass clef). It is
            // only drawn: the notes are written by their own pitch whatever the clef. One at the start of a system is
            // drawn where the books print it, at the end of the system before (Verovio then begins this one with it)
            if (/^\s*clef\s*:/i.test(tok.text)) {
              const v = tok.text.replace(/^\s*clef\s*:/i, "").trim();
              const cl = /^G$/i.test(v) ? ["G", "2"] : /^F$/i.test(v) ? ["F", "4"] : null;
              if (!cl) { err(tok, `clef "${v}": inside the music, [clef: G] (treble) or [clef: F] (bass)`); continue; }
              const el = `<clef shape="${cl[0]}" line="${cl[1]}"/>`;
              const prev = measures[measures.length - (cur && !cur.events.length ? 2 : 1)];
              if (cur && cur.events.length) container().push(el);
              else if (prev) prev.events.push(el);
              else err(tok, "the clef the music begins with is a header: clef: G (or clef: G F for a piano)");
              continue;
            }
            if (/^\s*key\s*:/i.test(tok.text)) {
              if (cur.events.length) { err(tok, "a key change goes right after a barline: | [key: Bb4 Ek5] …"); continue; }
              const list = readKey(tok.text.replace(/^\s*key\s*:/i, ""), () => tok);
              cur.key = list; setKey(list);
              continue;
            }
            if (lastSpanTok && lastSpan) { addSign(notesById[lastSpan.end], tok, lastSpan); lastSpanTok = false; if (keepRep) { keepRep = false; prevTok = tok; continue; } openRep = null; continue; }
            if (lastRest) { // over a rest: a tempo, words, a dynamic; a sign of the note itself (riz, chap…) has no note here
              const r = lastRest, n0 = r.artics.length, c0 = cur.controls.length;
              addSign(r, tok, null);
              if (r.artics.length > n0 || r.attrs) { err(tok, "this sign belongs on a note, not on a rest; a tempo, words or a dynamic can stand over a rest"); r.artics.length = n0; r.attrs = ""; }
              for (const c of cur.controls.slice(c0)) if (/^<(ornam|trill|mordent|turn|fing|octave)\b/.test(c)) err(tok, "this sign belongs on a note, not on a rest");
              break;
            }
            if (!lastNote) { err(tok, "a sign must follow a note"); break; }
            addSign(lastNote, tok, null); break;
          }
          case "lyric": lyric(lastNote, tok); break;
          case "word": noteOrRest(tok); recentSpan = null; break;
        }
        if (!keepRep && tok.kind !== "bar") openRep = null;
        keepRep = false;
        lastSpanTok = false;
        prevTok = tok;
      }
      if (cur) closeMeasure(null, true); else if (measures.length) measures[measures.length - 1].sb = true;
    }
    if (spans.length) err(spans[0].tok, "a << phrase is never closed with >>");
    if (voiceTie[1] && notesById[voiceTie[1].id]) err(notesById[voiceTie[1].id].tok, "this tie in the second voice (after &) has no second voice to go on to in the next bar");
    for (const L in labels) if (!labels[L].signs) warn(labels[L].tok, `phrase ${L} is marked but never comes back as (${L})`);
    if (openSlurs.length) err(openSlurs[0].tok, "a slur ( is never closed");
    if (openWord) for (const k in openWord) if (openWord[k]) err(openWord[k].tok, "this word is not finished: its last syllable must not end with - or =");

    // ---------------------------------------------------------------- notes
    function noteOrRest(tok) {
      let w = tok.text;
      // x/8: time that passes with nothing printed (a second voice that begins inside its bar: & x/4 E3/2)
      let m = w.match(/^x(\d+)?(?:\/(\d+))?(\.*)$/);
      if (m) {
        const d = +(m[2] || m[1] || lastDur);
        if (!DUR[d]) { err(tok, `duration ${d} is not 1, 2, 4, 8, 16, 32 or 64`); return; }
        lastDur = d;
        container().push(`<space dur="${d}"${m[3] ? ` dots="${m[3].length}"` : ""}/>`);
        lastRest = null;
        addTime(d, m[3].length, false);
        return;
      }
      m = w.match(/^r(\d+)?(?:\/(\d+))?(\.*)$/);
      if (m) {
        const d = +(m[2] || m[1] || lastDur);
        if (!DUR[d]) { err(tok, `duration ${d} is not 1, 2, 4, 8, 16, 32 or 64`); return; }
        lastDur = d;
        const id = "rest" + ++restN; // an id, so that a tempo, words or a dynamic printed over a rest can stand on it
        container().push(`<rest xml:id="${id}" dur="${d}"${m[3] ? ` dots="${m[3].length}"` : ""}/>`);
        lastRest = { id, attrs: "", artics: [], verses: [], types: new Set() };
        for (const sp of spans) if (sp.startIndex === nid + 1 && !sp.from) sp.from = id; // << r/4 …: the phrase starts with its rest
        timeline.push({ id, voice2: !!cur.layer2, t: addTime(d, m[3].length, false) });
        return;
      }
      // a chord: its notes joined by +, from the lowest (D3+A3/4); signs go on the chord
      const cm = w.match(/^([\^~]*)((?:[A-Ga-g][#bksn]?\d\+)+)([A-Ga-g][#bksn]?\d.*)$/);
      let chordPitches = null;
      if (cm) { chordPitches = cm[2].split("+").filter(Boolean); w = cm[1] + cm[3]; }
      m = w.match(/^(\^)?(~~?)?([A-Ga-g])([#bksn])?(\d)(?:\/(\d+))?(\.*)(-)?$/);
      if (!m || (chordPitches && chordPitches.some((q) => !/^[A-Ga-g][#bksn]?\d$/.test(q)))) { err(tok, `"${tok.text}" is not a note. Notes are written G4, Bk4/8, ~G4/8, ~~G4/8, F#4/16., a chord D3+A3/4, a rest r/4`); return; }
      const [, cue, ownGrace, letter, acc, oct, dur, dots, tie] = m;
      const inGrace = stack.slice().reverse().find((c) => c.grace);
      const grace = ownGrace || (inGrace ? inGrace.grace : "");
      // in a grace group a note without a duration takes the one before it in the group
      const d = +(dur || (!ownGrace && inGrace && inGrace.lastDur) || lastDur);
      if (!DUR[d]) { err(tok, `duration ${d} is not 1, 2, 4, 8, 16, 32 or 64`); return; }
      if (!grace) lastDur = d; else if (!ownGrace && inGrace) inGrace.lastDur = d;
      nid++;
      const pname = letter.toLowerCase();
      const id = pre + nid;
      // with an 8 below the clef the notes are written as printed and encoded at the octave they sound (MEI, Verovio)
      let attrs = ` pname="${pname}" oct="${+oct - octDown}" dur="${d}"`;
      if (dots) attrs += ` dots="${dots.length}"`;
      // ~ a grace note as printed without a slash; ~~ with a slash through its stem (Western: an acciaccatura)
      if (grace) attrs += grace === "~~" ? ` grace="unacc"` : ` grace="unknown"`;
      if (cue) attrs += ` cue="true"`;
      const note = { id, attrs, artics: [], verses: [], types: new Set(), accid: null, tok, voice2: !!cur.layer2 };
      if (acc) { note.accid = ACC[acc]; if (holds && !chordPitches) carried[pname + oct] = ACC[acc]; }
      else if (holds && carried[pname + oct]) note.attrs += ` accid.ges="${carried[pname + oct]}"`;
      else if (keyAccid[pname]) note.attrs += ` accid.ges="${keyAccid[pname]}"`;
      if (chordPitches) note.chord = chordPitches.map((q) => { const [, L, A, O] = q.match(/^([A-Ga-g])([#bksn])?(\d)$/); const pn = L.toLowerCase();
        return { pname: pn, oct: String(+O - octDown), accid: A ? ACC[A] : null, ges: !A && keyAccid[pn] ? keyAccid[pn] : null }; });
      container().push(note);
      notesById[id] = note; measureOf[id] = cur; timeline.push(note);
      prevNote = lastNote; lastNote = note; lastRest = null;
      // to the next note of its own voice: not the second voice (&) after it, which sounds from the bar's beginning
      if (glissFrom && glissFrom.voice2 === note.voice2) { glissFrom.measure.controls.push(`<gliss xml:id="${glissFrom.id}-gliss" staff="1" startid="#${glissFrom.id}" endid="#${id}"${glissFrom.altsym}/>`); glissFrom = null; }
      while (pendingSlur > 0) { openSlurs.push({ start: id, tok, m: cur }); pendingSlur--; }
      if (pendingTie) { cur.controls.push(`<tie staff="1" startid="#${pendingTie}" endid="#${id}"/>`); pendingTie = null; }
      if (tie) pendingTie = id;
      if (!grace) note.t = addTime(d, dots ? dots.length : 0, true);
      cur.first = cur.first || id; cur.last = id;
    }
    function closeSlur(tok) {
      const s = openSlurs.pop();
      if (!s) { err(tok, "a slur ) closes without a ( before it"); return; }
      (s.m || cur).controls.push(`<slur staff="1" startid="#${s.start}" endid="#${lastNote.id}"/>`); // in the measure it starts in: Verovio draws a slur across systems only from there
    }
    function addTime(d, dots, isNote) {
      let v = 1 / d, add = v;
      for (let i = 0; i < dots; i++) { add /= 2; v += add; }
      for (const c of stack) if (c.kind === "tuplet") v *= c.numbase / c.num; else if (c.kind === "ftrem") v /= 2; // riz{A/2 B/2}: a half in all
      cur.time = (cur.time || 0) + v;
      return v;
    }

    // ---------------------------------------------------------------- measure checks
    measures.forEach((m, i) => { // the first and last measure may be short (an upbeat, an ending)
      const M = m.meter, edge = i === 0 || i === measures.length - 1;
      const bars = m.rpt2 ? m.rptBars || 2 : 1; // a .//. measure stands for two bars, a .////. one for four
      if (M && m.time && Math.abs(m.time - bars * M.count / M.unit) > 1e-6 && !edge)
        warn(m.at || null, `measure ${i + 1} holds ${+(m.time * M.unit).toFixed(3)} beats, not ${bars * M.count} (time: ${M.count}/${M.unit}): its barlines are kept as written`);
      const u = M ? M.unit : 4;
      if (m.layer2 && Math.abs((m.time2 || 0) - (m.time || 0)) > 1e-6)
        warn(m.voiceTok || m.at || null, `the second voice (after &) of measure ${i + 1} holds ${+((m.time2 || 0) * u).toFixed(3)} beats, the first ${+((m.time || 0) * u).toFixed(3)}`);
    });

    // ---------------------------------------------------------------- write MEI
    // a tuplet beams its notes; inside a beam ({ 3{A B C} D. }) it is part of that beam, not a beam of its own
    function writeItems(items, ind, inBeam = false) {
      return items.map((it) => {
        if (typeof it === "string") return ind + it;
        if (it.kind === "ftrem") return `${ind}<fTrem unitdur="32">\n${writeItems(it.items, ind + "  ", true)}\n${ind}</fTrem>`;
        if (it.kind === "beam" || it.kind === "tuplet") {
          if (it.kind === "beam") return `${ind}<beam>\n${writeItems(it.items, ind + "  ", true)}\n${ind}</beam>`;
          if (inBeam) return `${ind}<tuplet num="${it.num}" numbase="${it.numbase}">\n${writeItems(it.items, ind + "  ", true)}\n${ind}</tuplet>`;
          return `${ind}<tuplet num="${it.num}" numbase="${it.numbase}">\n${ind}  <beam>\n${writeItems(it.items, ind + "    ", true)}\n${ind}  </beam>\n${ind}</tuplet>`;
        }
        const n = it;
        if (n.chord) { // <chord> with the written notes, lowest first, and the signs on the chord
          const nt = (q, k) => `<note xml:id="${n.id}-${k}" pname="${q.pname}" oct="${q.oct}"${q.ges ? ` accid.ges="${q.ges}"` : ""}${q.accid ? `><accid accid="${q.accid}"/></note>` : "/>"}`;
          const top = { pname: (n.attrs.match(/pname="(\w)"/) || [])[1], oct: (n.attrs.match(/ oct="(\d)"/) || [])[1], accid: n.accid, ges: (n.attrs.match(/accid.ges="(\w+)"/) || [])[1] };
          const cattrs = n.attrs.replace(/ pname="\w"/, "").replace(/ oct="\d"/, "").replace(/ accid.ges="\w+"/, "");
          const notes = [...n.chord, top].map(nt).join("");
          return `${ind}<chord xml:id="${n.id}"${cattrs}>${notes}${[...n.artics, ...n.verses].join("")}</chord>`;
        }
        let attrs = n.attrs;
        const kids = [];
        if (n.accid) kids.push(`<accid accid="${n.accid}"/>`);
        kids.push(...n.artics, ...n.verses);
        return kids.length ? `${ind}<note xml:id="${n.id}"${attrs}>${kids.join("")}</note>` : `${ind}<note xml:id="${n.id}"${attrs}/>`;
      }).join("\n");
    }
    // cresc or dim over one note (<< G4/2 >>[cresc]): Verovio draws no hairpin from a note to itself, so it runs to
    // the next note or rest of its voice (over the note's length, as the books print it); after the last note of the
    // piece, to the end of its bar
    {
      const flat = (items, out) => {
        for (const it of items) {
          if (typeof it === "string") { const m = it.match(/^<\w+ xml:id="([^"]+)"/); if (m) out.push(m[1]); }
          else if (it.kind === "beam" || it.kind === "tuplet" || it.kind === "ftrem") flat(it.items, out);
          else out.push(it.id);
        }
        return out;
      };
      const voices = [[], []];
      for (const m of measures) { flat(m.events, voices[0]); if (m.layer2) flat(m.layer2, voices[1]); }
      for (const m of measures) m.controls = m.controls.map((c) => {
        const h = typeof c === "string" && c.match(/^<hairpin [^>]*startid="#([^"]+)" endid="#\1"/);
        if (!h) return c;
        const v = voices.find((x) => x.includes(h[1])) || [], next = v[v.indexOf(h[1]) + 1];
        if (next) return c.replace(`endid="#${h[1]}"`, `endid="#${next}"`);
        return m.meter ? c.replace(`endid="#${h[1]}"`, `tstamp2="0m+${m.meter.count + 1}"`) : c;
      });
    }
    const mParts0 = measures.map((m, i) => {
      const a = [`n="${i + 1}"`];
      if (!m.meter) a.push('metcon="false"');
      if (m.left) a.push(`left="${m.left}"`);
      if (m.right && m.right !== "single") a.push(`right="${m.right}"`);
      else if (!m.explicit && !m.meter) a.push('right="invis"');
      const pb = m.page ? `<pb n="${esc(m.page)}"/>\n` : "";
      const sig = m.meterChange ? (m.meter ? `<meterSig count="${m.meter.count}" unit="${m.meter.unit}"/>` : `<meterSig visible="false"/>`) : "";  // free from here: Verovio has no form="invis" (it drew 4/4)
      const keySigXml = m.key ? keySigOf(m.key, m.keyOct) || "<keySig sig=\"0\"/>" : "";
      // a clef change from this system on: a staffDef in the scoreDef (the key, if it changes here too, goes inside it).
      // the clef carries its own octave displacement (G8's "8 below"); the notes in its system were encoded with the
      // matching octave-down, so each section reads at its written pitch, G and G8 switching freely
      const clefChg = m.clef ? `<staffGrp><staffDef n="1" lines="5" clef.shape="${m.clef[0]}" clef.line="${m.clef[1]}"${m.clef[2] || ""}>${keySigXml}</staffDef></staffGrp>` : "";
      const change = pb + ((m.key && !m.clef) || sig || clefChg ? `<scoreDef>${m.clef ? "" : keySigXml}${sig}${clefChg}</scoreDef>\n` : "");
      // a bar with two voices (&): the second is layer 2 (Verovio turns the first's stems up, the second's down)
      const second = m.layer2 ? `\n    <layer n="2">\n${writeItems(m.layer2, "      ")}\n    </layer>` : "";
      const body = change + `<measure ${a.join(" ")}>\n  <staff n="1">\n    <layer n="1">\n${writeItems(m.events, "      ")}\n    </layer>${second}\n  </staff>\n${m.controls.map((c) => "  " + c).join("\n")}\n</measure>`;
      return body + (m.sb && i < measures.length - 1 ? "\n<sb/>" : "");
    });
    // [1 … :| [2 …: the measures of each ending inside <ending n>
    const mParts = [];
    for (let i = 0; i < measures.length; i++) {
      const m = measures[i];
      if (!m.ending) { mParts.push(mParts0[i]); continue; }
      let j = i; while (j + 1 < measures.length && measures[j + 1].endingRun === m.endingRun) j++;
      mParts.push(`<ending xml:id="ending${m.endingRun}" n="${m.ending}" label="${m.ending}.">\n${mParts0.slice(i, j + 1).join("\n")}\n</ending>`);
      i = j;
    }

    const ps = slug(H.poem || "").split("-").slice(0, 3).join("-");
    const poemId = H.poem ? `poem.${slug(H.poet || "anon") || "anon"}${ps ? "." + ps : ""}` : null;
    const poemWork = H.poem ? `<work xml:id="${poemId}" type="poem"><title xml:lang="${isPersian(H.poem) ? "fa" : lyrLang}">${esc(H.poem)}</title>` +
      (H.poet ? `<lyricist><persName>${esc(H.poet)}</persName></lyricist>` : "") +
      (H.form ? `<notesStmt><annot type="form">${esc(H.form)}</annot></notesStmt>` : "") + `</work>` : "";

    // modes: declare an unknown dastgāh or āvāz in the file's own vocabulary
    let taxonomy = DATA.taxonomy;
    const modeRef = (name, kind) => {
      const s = slug(name), id = "mode." + s;
      if (DATA.modes[id]) {
        if (DATA.modes[id].kind !== kind) err(hdr(kind), `${name} is a${DATA.modes[id].kind === "avaz" ? "n āvāz" : " dastgāh"}, not a${kind === "avaz" ? "n āvāz" : " dastgāh"}`);
        return id;
      }
      warn(hdr(kind), `${kind} "${name}" is not in the vocabulary yet; it is declared in this file`);
      taxonomy = taxonomy.replace(/(<taxonomy xml:id="radif-modes">[\s\S]*?)(\n\s*<\/taxonomy>)/, `$1\n        <category xml:id="${id}" type="${kind}"><label>${esc(name)}</label></category>$2`);
      return id;
    };
    let open = "", close = "";
    const decls = poemId ? ` decls="#${poemId}"` : "";
    const num = H.number ? ` n="${esc(H.number.replace(/[۰-۹]/g, (c) => "۰۱۲۳۴۵۶۷۸۹".indexOf(c)))}"` : "";
    if (H.dastgah) { open += `<mdiv type="dastgah" class="#${modeRef(H.dastgah, "dastgah")}">\n`; close = "</mdiv>\n" + close; }
    if (H.avaz) { open += `<mdiv type="avaz" class="#${modeRef(H.avaz, "avaz")}">\n`; close = "</mdiv>\n" + close; }
    if (H.gusheh) {
      if (!H.dastgah && !H.avaz) err(hdr("gusheh"), "a gusheh belongs to a dastgāh or āvāz: add dastgah: or avaz:");
      open += `<mdiv type="gusheh"${num} label="${esc(H.gusheh)}"${decls}>\n`; close = "</mdiv>\n" + close;
    } else {
      open += `<mdiv type="piece"${num}${H.piece ? ` label="${esc(H.piece)}"` : ""}${decls}>\n`; close = "</mdiv>\n" + close;
    }

    // Latin-script headings at the left, Persian at the right, as the books print them
    const side = (fa) => H.heading.filter((h) => isPersian(h) === fa);
    const headings = [[side(false), "left", lyrLang], [side(true), "right", "fa"]].filter(([l]) => l.length)
      .map(([l, al, lang]) => `<rend halign="${al}" valign="top" xml:lang="${lang}">${l.map(esc).join("<lb/>")}</rend>`).join("");
    const keySig = keySigOf(keyList, openOct);
    const meter0 = measures.length ? measures[0].meter : meter; // the opening meter (later changes are scoreDefs in the measures)
    const meterSig = meter0 ? `<meterSig count="${meter0.count}" unit="${meter0.unit}"/>` : "";
    const title = H.title || [H.book, H.number ? "no. " + H.number : "", H.gusheh || H.piece || ""].filter(Boolean).join(", ") || "RadifText";
    // the page image and a recording, linked note by note: facs: n1=512,330 … (a notehead on the image, in its
    // pixels) and sync: n1=12.4 … (the note's time in the recording, in seconds). Only these anchors are stored; the
    // editor draws the notes between them by interpolation. They become MEI <zone>s (note @facs) and <when>s (note @when).
    const pairs = (v) => (v || "").split(/\s+/).filter(Boolean).map((x) => x.split("=")).filter((x) => x.length === 2 && x[0] && x[1]);
    const facsAnchors = pairs(H.facs).map(([id, xy]) => [id, xy.split(",").map(Number)]).filter(([, xy]) => xy.length === 2 && xy.every(Number.isFinite));
    const syncAnchors = pairs(H.sync).map(([id, t]) => [id, +t]).filter(([, t]) => Number.isFinite(t) && t >= 0);
    if ((H.facs || H.sync) && (facsAnchors.length + syncAnchors.length) === 0) warn(hdr(H.facs ? "facs" : "sync"), "facs: / sync: hold no anchors (write n1=512,330 or n1=12.4)");
    if (H.facs && !H.scan) warn(hdr("facs"), "facs: points into a page image: add scan:");
    if (H.sync && !H.youtube) warn(hdr("sync"), "sync: times a recording: add youtube:");
    const zones = facsAnchors.map(([id, [x, y]]) => `<zone xml:id="z.${esc(id)}" ulx="${Math.round(x - 14)}" uly="${Math.round(y - 14)}" lrx="${Math.round(x + 14)}" lry="${Math.round(y + 14)}"/>`).join("");
    // the notation the piece prefers to be shown in (font: during, western …): a school's profile and font. It is
    // written as scoreDef @music.name (the music font) and opens the editor in that notation; the book's own school
    // is the default.
    const fontKey = (H.font || "").trim().toLowerCase();
    if (fontKey && !(DATA.profiles || {})[fontKey]) err(hdr("font"), `font "${H.font}": write one of ${Object.keys(DATA.profiles || {}).join(", ")}`);
    const prefSchool = fontKey && (DATA.profiles || {})[fontKey] ? fontKey : (H.school || (ed && ed.school) || "").toLowerCase();
    const prefFont = prefSchool && (DATA.profiles || {})[prefSchool] ? DATA.profiles[prefSchool].font : "";
    // several page images are one surface, joined top to bottom in this order (the zones' coordinates are on the whole)
    const facs = H.scan ? `<facsimile><surface xml:id="scan.1">${String(H.scan).split(/\s+/).filter(Boolean).map((u) => `<graphic target="${esc(/^data:/.test(u) ? "embedded image" : u)}"/>`).join("")}${zones}</surface></facsimile>\n` : "";
    const hms = (t) => { const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), sec = (t % 60).toFixed(2).padStart(5, "0"); return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${sec}`; };
    // one <recording> for each performance; the notes point to the times in the first
    const recSync = (r) => pairs(r.sync).map(([id, t]) => [id, +t]).filter(([, t]) => Number.isFinite(t) && t >= 0);
    const srcType = (u) => (/soundcloud\.com/i.test(u) ? "soundcloud" : /youtu\.?be/i.test(u) ? "youtube" : "audio");
    const recLabel = (r) => [r.performer || r.label, r.instrument, r.date, r.source].filter(Boolean).join(", ");
    const perf = RECS.length ? `<performance>${RECS.map((r, i) => `<recording${recLabel(r) ? ` label="${esc(recLabel(r))}"` : ""}><avFile target="${esc(r.url)}" type="${srcType(r.url)}"/>${recSync(r).map(([id, t]) => `<when xml:id="w${i ? i + 1 : ""}.${esc(id)}" absolute="${hms(t)}"/>`).join("")}</recording>`).join("")}</performance>\n` : "";
    const syncFirst = RECS.length ? recSync(RECS[0]) : [];
    const pb = H.page || H.scan ? `<pb${H.page ? ` n="${esc(H.page)}"` : ""}${H.scan ? ' facs="#scan.1"' : ""}/>\n` : "";

    const mei = `<?xml version="1.0" encoding="UTF-8"?>
<mei xmlns="http://www.music-encoding.org/ns/mei" meiversion="5.1">
<meiHead>
  <fileDesc>
    <titleStmt><title>${esc(title)}</title><respStmt><resp>Written in RadifText and converted to MEI by radiftext.js</resp><name>RadifText</name></respStmt></titleStmt>
    <pubStmt><unpub/></pubStmt>
  </fileDesc>
  <encodingDesc>
    ${taxonomy}
  </encodingDesc>
  ${ed || poemWork ? `<workList>\n    ${ed ? ed.work : ""}\n    ${poemWork}\n  </workList>` : ""}
  ${ed ? `<manifestationList>\n    ${ed.manifestation}\n  </manifestationList>` : ""}
</meiHead>
<music>
${facs}${perf}<body>
${open}<score>
<scoreDef${prefFont ? ` music.name="${esc(prefFont)}"` : ""}>
${ed || symbolDefs.length ? `<symbolTable>\n${ed ? ed.conventions : ""}\n${symbolDefs.join("\n")}\n</symbolTable>` : ""}
${headings ? `<pgHead func="first">${headings}</pgHead>` : ""}
<staffGrp><staffDef n="1" lines="5" clef.shape="${clefShape}" clef.line="${clefLine}"${clefDis} label="${esc(instrument)}">${keySig}${meterSig}</staffDef></staffGrp>
</scoreDef>
<section>
${pb}${mParts.join("\n")}
</section>
${H.couplet.length ? `<div type="lyrics" xml:lang="${isPersian(H.couplet[0]) ? "fa" : lyrLang}">\n${H.couplet.map((c) => `  <lg type="beyt">${c.split(/\s+\/\s+/).map((l) => `<l>${esc(l)}</l>`).join("")}</lg>`).join("\n")}\n</div>` : ""}
</score>
${close}</body>
</music>
</mei>
`;
    const positions = {};
    for (const id in notesById) positions[id] = { line: notesById[id].tok.line, col: notesById[id].tok.col, len: notesById[id].tok.text.length };
    // each anchored note points to its zone and its time
    let meiOut = mei;
    const link = (id, attr) => { const at = `<note xml:id="${id}"`; if (meiOut.includes(at)) meiOut = meiOut.replace(at, at + attr); else warn({ line: 1, col: 1 }, `${id} in facs:/sync: is not a note of this piece`); };
    if (H.scan) for (const [id] of facsAnchors) link(id, ` facs="#z.${id}"`);
    for (const [id] of syncFirst) link(id, ` when="#w.${id}"`);
    const bars = measures.map((m) => ({ time: m.time || 0, sb: !!m.sb }));
    return { mei: meiOut, errors, warnings, positions, school: prefSchool, header: H, tempos, tempo: tempos[0] || null, bars };
  }

  // A grand staff (piano): each system's upper staff on its line, its lower staff on the next line starting with +.
  // Both are converted on their own (the lower with the second clef, its ids ending in b), then the lower staff of
  // every bar goes into the same bar of the upper as <staff n="2">, with its signs; the two staves of a system must
  // have the same bars, each lasting as long as the other's.
  function grandStaff(text, opts) {
    const lines = text.split(/\r?\n/);
    const low = (l) => /^[ \t]*\+/.test(l);
    const meta = (l) => { const t = l.replace(/%.*/, "").trim(); return !t || (/^[a-z][a-z-]*\s*:/i.test(t) && !/^[A-Ga-g][#bksn]?\d/.test(t)); };
    const upText = lines.map((l) => (low(l) ? "" : l)).join("\n");
    const lowText = lines.map((l) => (low(l) ? l.replace("+", " ") : meta(l) ? l : "")).join("\n");
    const up = convert(upText, Object.assign({}, opts, { staff: 1 })), lo = convert(lowText, Object.assign({}, opts, { staff: 2 }));
    const seen = new Set(), errors = [], warnings = [];
    const add = (list, out) => { for (const e of list) { const k = `${e.line}:${e.col}:${e.msg}`; if (!seen.has(k)) { seen.add(k); out.push(e); } } };
    add(up.errors, errors); add(lo.errors, errors); add(up.warnings, warnings); add(lo.warnings, warnings);
    // the systems: each music line and the + line under it
    const sys = [];
    lines.forEach((l, i) => {
      if (meta(l)) return;
      if (low(l)) { const s = sys[sys.length - 1]; if (!s || s.low != null) errors.push({ line: i + 1, col: 1, len: 1, msg: "a + line is the lower staff of the system on the line above it: one + line under each system" }); else s.low = i; }
      else sys.push({ up: i, low: null });
    });
    for (const s of sys) if (s.low == null) errors.push({ line: s.up + 1, col: 1, len: 1, msg: "a grand staff: this system has no lower staff (the next line, starting with +)" });
    // the bars of each system, in both staves
    const per = (bars) => { const out = [[]]; for (const b of bars) { out[out.length - 1].push(b); if (b.sb) out.push([]); } return out.filter((x) => x.length); };
    const A = per(up.bars || []), B = per(lo.bars || []);
    sys.forEach((s, k) => {
      if (s.low == null || !A[k] || !B[k]) return;
      if (A[k].length !== B[k].length) errors.push({ line: s.low + 1, col: 1, len: lines[s.low].length, msg: `the lower staff has ${B[k].length} bar${B[k].length === 1 ? "" : "s"}, the upper ${A[k].length}: a system's two staves have the same bars` });
      else A[k].forEach((b, j) => { if (Math.abs(b.time - B[k][j].time) > 1e-6) errors.push({ line: s.low + 1, col: 1, len: lines[s.low].length, msg: `bar ${j + 1} of this system lasts ${+B[k][j].time.toFixed(3)} in the lower staff and ${+b.time.toFixed(3)} in the upper (in whole notes): the two staves of a bar last alike` }); });
    });
    // the lower staff's bars, into the upper's
    const lowBars = [];
    lo.mei.replace(/<measure [^>]*>\n([\s\S]*?)\n<\/measure>/g, (m, body) => {
      const st = body.match(/^ {2}<staff n="1">[\s\S]*?\n {2}<\/staff>/m);
      const ren = (x) => x.replace(/(xml:id="|#)r(\d+)/g, "$1rb$2");
      lowBars.push({ staff: ren(st ? st[0] : "").replace('<staff n="1">', '<staff n="2">'), controls: ren(body.replace(st ? st[0] : "", "")).replace(/ staff="1"/g, ' staff="2"').replace(/^\n+|\n+$/g, "") });
      return m;
    });
    let k = 0;
    let mei = up.mei.replace(/(<measure [^>]*>\n {2}<staff n="1">[\s\S]*?\n {2}<\/staff>)/g, (m) => { const b = lowBars[k++]; return b ? `${m}\n${b.staff}${b.controls ? "\n" + b.controls : ""}` : m; });
    // the key's accidentals stand two octaves lower on the bass staff (Bb4 on the treble's middle line, Bb2 on the bass's
    // second): a key change between systems names each staff's own
    // the key's accidentals on the lower staff: at the places the clef in force gives them (Verovio's own, for each
    // clef), so they stay right when the lower staff changes clef ([clef: G]); the upper staff keeps the printed octaves
    const down2 = (k) => k.replace(/(<keyAccid [^>]*?) oct="\d+"/g, "$1");
    const lowDef = down2((lo.mei.match(/<staffDef n="1"[\s\S]*?<\/staffDef>/) || [""])[0].replace('n="1"', 'n="2"').replace(/ label="[^"]*"/, ""));
    mei = mei.replace(/<staffGrp>(<staffDef n="1"[\s\S]*?<\/staffDef>)<\/staffGrp>/, (m, d) => {
      const label = (d.match(/ label="([^"]*)"/) || [])[1] || "";
      return `<staffGrp symbol="brace" bar.thru="true"${label ? ` label="${label}"` : ""}>${d.replace(/ label="[^"]*"/, "")}${lowDef}</staffGrp>`;
    });
    mei = mei.replace(/<scoreDef>(<keySig>[\s\S]*?<\/keySig>)([\s\S]*?)<\/scoreDef>/g, (m, ks, rest) => /oct="/.test(ks)
      ? `<scoreDef>${rest}<staffGrp><staffDef n="1">${ks}</staffDef><staffDef n="2">${down2(ks)}</staffDef></staffGrp></scoreDef>` : m);
    return Object.assign({}, up, { mei, errors, warnings, positions: Object.assign({}, up.positions, lo.positions), bars: up.bars, staves: 2 });
  }

  // ------------------------------------------------------------------ display copy for Verovio
  // A light version of render/prepare.py: draw each sign with the school's glyph. The meaning file is untouched.
  function display(mei, school) {
    const P = DATA.profiles[school] || DATA.profiles.consensus;
    const doc = new DOMParser().parseFromString(mei, "application/xml");
    const NS = "http://www.music-encoding.org/ns/mei";
    const toks = (el) => (el.getAttribute("class") || "").split(/\s+/).map((t) => t.replace(/^#/, "")).filter(Boolean);
    // a ghost note ([ghost], a weak note of indefinite pitch: Massoudieh 1985 prints it with a tiny head, a dot at the
    // end of its stem) is drawn with a small head (ghostHeads); the meaning stays head.shape="x" in the MEI
    for (const n of Array.from(doc.getElementsByTagNameNS(NS, "note")))
      if (n.getAttribute("head.shape") === "x") { n.removeAttribute("head.shape"); n.setAttribute("type", ((n.getAttribute("type") || "") + " radif-ghost").trim()); }
    // a dorrab played on into a riz ([dorrab riz]): drawn as the book prints it, the riz's sign next to the note and the
    // dorrab's over it (an extra riz mark in the drawn copy only; the meaning stays one dorrab)
    for (const a of Array.from(doc.getElementsByTagNameNS(NS, "artic"))) {
      if (!toks(a).includes("cs.dorrab.riz")) continue;
      const r = doc.createElementNS(NS, "artic");
      r.setAttribute("class", "#cs.riz");
      if (a.getAttribute("place")) r.setAttribute("place", a.getAttribute("place"));
      a.parentNode.insertBefore(r, a);
    }
    // A combined sign belongs to the lineage that prints it: only that school's profile has it, and there it is
    // drawn as one glyph only when the file declares the book's convention (conv.<edition>.<conv>);
    // otherwise, and in every other profile, the real signs it combines are drawn.
    const convIds = Array.from(doc.getElementsByTagNameNS(NS, "*")).map((e) => e.getAttribute("xml:id") || "").filter((i) => i.startsWith("conv."));
    const declared = new Set(convIds.map((i) => i.split(".").pop()));
    // The book's own forms (fonts/kit/spec.json "optional" and "book_forms_smufl", with "books"): used only
    // in its own lineage's profile, never in consensus or another school's
    // the edition: from its conventions, or (a book with none of its own, Pirniakan 2011) from its manifestation's id
    const edId = Array.from(doc.getElementsByTagNameNS(NS, "manifestation")).map((e) => e.getAttribute("xml:id") || "").find((i) => i.startsWith("ed."));
    const sid = convIds.length ? convIds[0].split(".")[1] : edId ? edId.slice(3) : null;
    const edSchool = sid ? (Object.values(DATA.editions).find((e) => e.sid === sid) || {}).school : null;
    const own = sid && P.school === edSchool ? (DATA.bookForms || []).filter((b) => b.books.includes(sid)) : [];
    // where the book prints a sign: under the note when its table says so (Pirniakan's tekiyeh circle)
    const bookBelow = [...(sid && P.school === edSchool ? ((Object.values(DATA.editions).find((e) => e.sid === sid) || {}).below || []) : []), ...(P.ornam_below || [])];  // and its school's eshārehs printed under the note (Massoudieh's payin circle)
    if (bookBelow.length) for (const el of Array.from(doc.getElementsByTagNameNS(NS, "*")))
      if (el.getAttribute("class") && !el.getAttribute("place") && toks(el).some((t) => bookBelow.includes(t))) el.setAttribute("place", "below");
    // a line of the poem keeps in the MEI the notes it stands under; drawn, it is its text alone (Verovio draws a dashed
    // line along a <dir> with an end, whatever @extender says)
    for (const d of Array.from(doc.getElementsByTagNameNS(NS, "dir"))) if (d.getAttribute("type") === "radif-poem") d.removeAttribute("endid");
    // numbers go under the staff: fingers and strings (and dorrāb's finger, below), unless written [… above]
    // (a book that prints them over the notes says so: Lashgari 2003); a book that prints them in Persian digits has them so (Vohdani 1997)
    const ED = sid ? Object.values(DATA.editions).find((e) => e.sid === sid) || {} : {};
    for (const f of Array.from(doc.getElementsByTagNameNS(NS, "fing"))) {
      if (!f.getAttribute("place")) f.setAttribute("place", ED.fingers === "above" ? "above" : "below");
      if (ED.digits === "persian" && /[0-9]/.test(f.textContent)) f.textContent = f.textContent.replace(/[0-9]/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[d]);
    }
    const VARIANTS = [...own, ...(P.variants || []).filter((v) => (!v.conv || declared.has(v.conv)) && v.scope !== "note")]
      .sort((a, b) => (b.named ? 1 : 0) - (a.named ? 1 : 0) || b.tokens.length - a.tokens.length); // a form the text names first; then most specific; the book's own before the school's
    // a book form "named" for one of the book's conventions (its second printed form of a sign) is used only where the
    // text names it: [unplucked@np-1] (altsym="#conv.<book>.np-1")
    const fits = (v, t, el) => v.tokens.every((x) => t.has(x)) && (!v.accidupper || !el || el.getAttribute("accidupper") === v.accidupper)
      && (!v.named || (!!el && el.getAttribute("altsym") === `#conv.${sid}.${v.named}`));
    const head = (el) => toks(el).find((t) => DATA.heads.includes(t));
    const variant = (el) => { const t = new Set(toks(el)); const v = VARIANTS.find((v) => fits(v, t, el)); return v && v.glyph; };
    // an accidental in the book's own form (Massoudieh 1997's dash koron), else the font's own
    const accG = (a) => { const t = { koron: "acc.koron", sori: "acc.sori" }[a]; const v = t && VARIANTS.find((v) => v.tokens.length === 1 && v.tokens[0] === t); return (v && v.glyph) || DATA.accidGlyph[a]; };
    const sym = (code, small) => { const s = doc.createElementNS(NS, "symbol"); s.setAttribute("glyph.auth", "smufl"); s.setAttribute("glyph.num", code); if (small) s.setAttribute("fontsize", "70%"); return s; };
    // one sign the book prints for several signs of one note (Talai's tekiyeh with chap; Hedayat's four dots for a riz
    // with a right stroke, its √ for a tekiyeh with them): the signs become one element, drawn with that glyph (an
    // eshāreh keeps its element, else the last sign named); the book's own forms, and its school's combined signs where
    // the file declares the convention
    const multi = [...own, ...(P.variants || []).filter((v) => !v.conv || declared.has(v.conv))]
      .filter((v) => v.tokens.filter((t) => DATA.heads.includes(t)).length > 1)
      .sort((a, b) => b.tokens.length - a.tokens.length);
    if (multi.length) {
      const signsOf = new Map();
      for (const el of Array.from(doc.getElementsByTagNameNS(NS, "*"))) {
        if (!el.getAttribute("class") || !head(el) || el.getAttribute("endid")) continue;
        const id = el.localName === "artic" ? el.parentNode && el.parentNode.getAttribute && el.parentNode.getAttribute("xml:id") : (el.getAttribute("startid") || "").replace(/^#/, "");
        if (id) (signsOf.get(id) || signsOf.set(id, []).get(id)).push(el);
      }
      for (const els of signsOf.values()) {
        if (els.length < 2) continue;
        for (const v of multi) {
          const heads = v.tokens.filter((t) => DATA.heads.includes(t));
          const pick = heads.map((h) => els.find((e) => head(e) === h));
          if (pick.some((e) => !e || !e.parentNode) || new Set(pick).size !== pick.length) continue;
          if (!v.tokens.every((t) => pick.some((e) => toks(e).includes(t)))) continue;
          // (a string's number is text: a stroke merged with it is drawn by the stroke's artic, over the note: Mehrani's chap on the fifth string)
          const keep = pick.find((e) => e.localName !== "artic" && e.localName !== "fing") || pick.find((e) => e.localName === "artic") || pick[pick.length - 1];
          keep.setAttribute("class", pick.map((e) => e.getAttribute("class")).join(" "));
          for (const e of pick) if (e !== keep) e.parentNode.removeChild(e);
          if (keep.localName === "artic") { keep.setAttribute("glyph.auth", "smufl"); keep.setAttribute("glyph.num", v.glyph); }
          else { while (keep.firstChild) keep.removeChild(keep.firstChild); keep.appendChild(sym(v.glyph)); }
          break;
        }
      }
    }
    // unplucked (bedun-e mezrāb, no stroke) is the note's own head, a slash as in guitar charts, not a sign over it; a lineage or a
    // book that prints its own unplucked sign (Hedayat, Mehrani 2001) keeps that sign
    // a short slash, one staff space tall (our fonts: SMuFL noteheadSlashVerticalEndsSmall, and an open one for half and whole notes)
    const slashHead = (n) => {
      const dur = n.getAttribute("dur") || (n.parentNode && n.parentNode.getAttribute && n.parentNode.getAttribute("dur")) || "4";
      n.setAttribute("head.auth", "smufl"); n.setAttribute("head.shape", ["1", "2", "breve", "long"].includes(dur) ? "#xF5EA" : "#xE105");
    };
    // Mehrani 2001 prints unplucked as a short foot at the end of the note's own stem (⌋): in its own profile the
    // foot is drawn on the stem (drawUnpluckedFeet), not as a sign over the note; a note without a stem keeps the sign
    if (own.some((b) => b.name === "radifBedunMezrabQolab")) {
      for (const a of Array.from(doc.getElementsByTagNameNS(NS, "artic"))) {
        const n = a.parentNode;
        if (head(a) !== "st.nostroke" || !n || ["1", "breve", "long"].includes(n.getAttribute("dur") || "")) continue;
        n.setAttribute("type", ((n.getAttribute("type") || "") + " radif-unplucked-foot").trim()); n.removeChild(a);
      }
    }
    // kandan (the left hand plucks), written [pizz-left]: a book that prints its own sign for it (Ghafouri 2004, Mehrani
    // 2001: a small horned loop) has it drawn in its own profile instead of the Western +
    const kandan = own.find((b) => b.tokens.includes("x.kandan"));
    if (kandan) for (const a of Array.from(doc.getElementsByTagNameNS(NS, "artic"))) {
      if (a.getAttribute("artic") !== "lhpizz") continue;
      a.removeAttribute("artic"); a.setAttribute("glyph.auth", "smufl"); a.setAttribute("glyph.num", kandan.glyph);
    }
    // (a breath is the comma the books print; Tajvidi 1991's // is its own sign, [caesura])
    // portamento, written [portamento]: a book that prints a mark of its own (Tajvidi 1991, During) has it instead of "port."
    const porta = own.find((b) => b.tokens.includes("x.portamento"));
    if (porta) for (const d of Array.from(doc.getElementsByTagNameNS(NS, "dir"))) {
      if (d.getAttribute("type") !== "radif-portamento") continue;
      while (d.firstChild) d.removeChild(d.firstChild);
      d.appendChild(sym(porta.glyph));
    }
    // a mark written unresolved ([?rz-ku …]) that the book's table names, with a form of its own here: drawn with it
    for (const s of Array.from(doc.getElementsByTagNameNS(NS, "symbol"))) {
      const m = (s.getAttribute("altsym") || "").match(/^#unc\.[^.]+\.(.+)$/);
      const f = m && own.find((b) => b.named === m[1]);
      if (!f) continue;
      s.removeAttribute("altsym"); s.setAttribute("glyph.auth", "smufl"); s.setAttribute("glyph.num", f.glyph);
    }
    const unpluckedHead = P.unplucked === "notehead" && !own.some((b) => b.tokens.includes("st.nostroke"));
    if (unpluckedHead) {
      for (const a of Array.from(doc.getElementsByTagNameNS(NS, "artic"))) {
        if (head(a) !== "st.nostroke") continue;
        slashHead(a.parentNode); a.parentNode.removeChild(a);
      }
      const notes = Array.from(doc.getElementsByTagNameNS(NS, "note"));
      for (const d of Array.from(doc.getElementsByTagNameNS(NS, "dir"))) {
        if (head(d) !== "st.nostroke" || !d.getAttribute("endid")) continue;
        const i = notes.findIndex((n) => "#" + n.getAttribute("xml:id") === d.getAttribute("startid"));
        const j = notes.findIndex((n) => "#" + n.getAttribute("xml:id") === d.getAttribute("endid"));
        if (i < 0 || j < i) continue;
        for (const n of notes.slice(i, j + 1)) slashHead(n);
        d.parentNode.removeChild(d);
      }
    }
    // a stroke always stands outside a compound stroke: Λ over T, whatever the order written. Verovio stacks a
    // note's <artic>s from the note outwards in document order, so riz and dorrāb go first.
    for (const n of Array.from(doc.getElementsByTagNameNS(NS, "note")).concat(Array.from(doc.getElementsByTagNameNS(NS, "chord")))) {
      const arts = Array.from(n.children).filter((c) => c.localName === "artic");
      if (arts.length < 2) continue;
      const rank = (a) => (toks(a).some((t) => t.startsWith("cs.")) ? 0 : toks(a).some((t) => t.startsWith("st.")) ? 1 : 2);
      const sorted = arts.slice().sort((x, y) => rank(x) - rank(y));
      if (sorted.some((x, i) => x !== arts[i])) { const after = arts[arts.length - 1].nextSibling; for (const x of sorted) n.insertBefore(x, after); }
    }
    // riz long is tremolo-legato (During 1995, sign index): the riz goes on into the next note, drawn as a dotted
    // arc from the note to the next one (or to the end of a slur that starts there), above or below as a slur goes
    // with the stems. Only the display draws the arc: the meaning stays cs.riz.long on the first note.
    {
      const seqNotes = Array.from(doc.getElementsByTagNameNS(NS, "note")).filter((n) => !n.getAttribute("grace") && !(n.parentNode && n.parentNode.localName === "chord"));
      const slurs = Array.from(doc.getElementsByTagNameNS(NS, "slur"));
      // a profile drawing riz as a Western stem tremolo (Western): slashes on the stem, three (riz short: two);
      // riz long puts them on every note it reaches, under a plain slur
      if (P.riz_as === "stem-tremolo") {
        for (const a of Array.from(doc.getElementsByTagNameNS(NS, "artic"))) {
          const T = toks(a), note = a.parentNode;
          if (!T.includes("cs.riz") || a.getAttribute("glyph.num") || !note || note.localName !== "note") continue;
          const mod = T.includes("cs.riz.short") ? "2slash" : "3slash", id = note.getAttribute("xml:id");
          const targets = [note];
          if (T.includes("cs.riz.long")) {
            const own = slurs.find((s) => s.getAttribute("startid") === "#" + id);
            const i = seqNotes.indexOf(note);
            const end = own ? seqNotes.findIndex((n) => "#" + n.getAttribute("xml:id") === own.getAttribute("endid")) : i + 1;
            if (end > i && seqNotes[end]) {
              targets.push(...seqNotes.slice(i + 1, end + 1));
              if (!own) {
                const s = doc.createElementNS(NS, "slur");
                s.setAttribute("staff", "1"); s.setAttribute("startid", "#" + id); s.setAttribute("endid", "#" + seqNotes[end].getAttribute("xml:id"));
                s.setAttribute("type", "riz-long");
                note.closest("measure").appendChild(s);
              }
            }
          }
          for (const n of targets) n.setAttribute("stem.mod", mod);
          note.removeChild(a);
        }
      }
      for (const a of Array.from(doc.getElementsByTagNameNS(NS, "artic"))) {
        const T = toks(a);
        if (!T.includes("cs.riz.long") || a.getAttribute("glyph.num")) continue;
        const note = a.parentNode, id = note.getAttribute("xml:id");
        const i = seqNotes.indexOf(note);
        const own = slurs.find((s) => s.getAttribute("startid") === "#" + id);
        const next = own ? null : seqNotes[i + 1];
        if (!own && !next) continue; // the last note: the sign is drawn as a glyph
        if (own) own.setAttribute("lform", "dotted");
        else {
          const s = doc.createElementNS(NS, "slur");
          s.setAttribute("staff", "1"); s.setAttribute("startid", "#" + id); s.setAttribute("endid", "#" + next.getAttribute("xml:id"));
          s.setAttribute("lform", "dotted"); s.setAttribute("type", "riz-long");
          note.closest("measure").appendChild(s);
        }
        note.removeChild(a);
      }
    }
    // a profile's own glyphs for koron and sori (Western: the quarter-tone flat and sharp)
    if (P.accid_glyphs) for (const tag of ["accid", "keyAccid"]) for (const el of Array.from(doc.getElementsByTagNameNS(NS, tag))) {
      const code = P.accid_glyphs[el.getAttribute("accid")];
      if (code && !el.getAttribute("glyph.num")) { el.setAttribute("glyph.auth", "smufl"); el.setAttribute("glyph.num", code); }
    }
    for (const a of doc.getElementsByTagNameNS(NS, "artic")) {
      const code = variant(a) || P.glyphs[head(a)];
      if (code && !a.getAttribute("glyph.num")) { a.setAttribute("glyph.auth", "smufl"); a.setAttribute("glyph.num", code); }
      // a dot or an accent, as printed and engraved, at the notehead (Verovio's own side: under a stem-up note); every other sign above, unless written below
      if (!a.getAttribute("place") && !["stacc", "stacciss", "acc", "ten", "marc"].includes(a.getAttribute("artic"))) a.setAttribute("place", toks(a).some((t) => (P.below || []).includes(t)) ? "below" : "above");
      // a setting printed as a numeral by its sign (dorrab 2 / 3: the finger of the last note), like a fingering
      const drawnAs = VARIANTS.find((v) => fits(v, new Set(toks(a)), a)); // a book's glyph that prints the numeral itself (Vohdani's 3 over its M)
      for (const t of toks(a)) {
        const fm = (P.facet_marks || {})[t];
        if (!fm || !fm.text || (drawnAs && drawnAs.tokens.includes(t))) continue;
        const note = a.parentNode, m = note && note.closest ? note.closest("measure") : null;
        if (!m) continue;
        const f = doc.createElementNS(NS, "fing");
        f.setAttribute("staff", "1"); f.setAttribute("startid", "#" + note.getAttribute("xml:id")); f.setAttribute("place", "below");
        f.textContent = fm.text;
        m.appendChild(f);
      }
    }
    const ACC_OF = { "U+E460": "koron", "U+E461": "sori" };
    const marksOf = (el) => toks(el).flatMap((t) => ((P.facet_marks || {})[t] || {}).glyphs || []).map((c) => ACC_OF[c] ? accG(ACC_OF[c]) : c);
    // A combination the font has no single glyph for is drawn as its parts, stacked one above the other
    // (Verovio stacks control events on a note in document order): the sign, then the technique it is
    // played with (riz, dorrab, trill), then each accidental of a koron-flat.
    const variantOf = (el) => { const t = new Set(toks(el)); return VARIANTS.find((v) => fits(v, t, el)); };
    const NESTED = { "tr.c.": "cs.", "aux.m.": "cs." };
    const partGlyph = (tokens) => {
      const t = new Set(tokens);
      const v = VARIANTS.find((v) => v.tokens.every((x) => t.has(x)) && v.tokens.length === tokens.length);
      return (v && v.glyph) || P.glyphs[tokens[0]] || (tokens[0] === "tr.trill" ? "U+E566" : null);
    };
    // a sign the profile writes as words (Western: malesh "vib.", naleh "VIB."): a <dir> over the note
    if (P.texts) for (const el of Array.from(doc.getElementsByTagNameNS(NS, "ornam"))) {
      const txt = P.texts[head(el)];
      if (!txt || el.childNodes.length) continue;
      const d = doc.createElementNS(NS, "dir");
      for (const at of ["staff", "startid", "class", "place"]) if (el.getAttribute(at)) d.setAttribute(at, el.getAttribute(at));
      if (!d.getAttribute("place")) d.setAttribute("place", "above");
      if (el.getAttribute("xml:id")) d.setAttribute("xml:id", el.getAttribute("xml:id"));
      const r = doc.createElementNS(NS, "rend");
      r.setAttribute("fontstyle", "italic");
      r.textContent = txt;
      d.appendChild(r);
      el.parentNode.replaceChild(d, el);
    }
    for (let el of Array.from([...doc.getElementsByTagNameNS(NS, "trill"), ...doc.getElementsByTagNameNS(NS, "ornam"), ...doc.getElementsByTagNameNS(NS, "mordent")])) {
      const tk = toks(el), v = variantOf(el), covered = new Set(v ? v.tokens : []);
      const stack = [];
      // the nested technique, unless the sign's own glyph already shows it
      const isCovered = (t) => covered.has(t) || [...covered].some((c) => c.startsWith(t + ".")); // riz.short covers riz
      const nested = tk.filter((t) => !isCovered(t) && /^(tr\.c|aux\.m)\./.test(t)).map((t) => t === "aux.m.trill" ? "tr.trill" : t.replace(/^tr\.c\.|^aux\.m\./, "cs."));
      if (nested.length) {
        const head = nested.find((t) => DATA.heads.includes(t)) || nested[0];
        const g = partGlyph([head, ...nested.filter((t) => t !== head)]);
        if (g) stack.push(g); else nested.length = 0;
      }
      // a real sign written with this one, when no combined sign shows it (the single-string dash with a trill)
      let nParts = 0;
      for (const [t, g] of Object.entries(P.part_glyphs || {})) if (tk.includes(t) && !isCovered(t)) { stack.push(g); nParts++; }
      if (marksOf(el).length) stack.push(marksOf(el)); // the accidentals of a koron-flat: one row, side by side
      // the riz / dorrab goes under its sign, next to the note (the T is always lowest); the accidentals above
      const under = nested.length ? [stack.shift()] : [];
      // a trill with riz under it, or with a real sign over it (the single-string dash, directly on the tr and
      // under its accidental): redrawn as an ornam so its parts stack in order
      if ((under.length || nParts) && el.localName === "trill") {
        // Verovio always sets a <trill> nearest the note; as an <ornam> it stacks in order, above its riz
        const o = doc.createElementNS(NS, "ornam");
        for (const at of ["staff", "startid", "class", "place"]) if (el.getAttribute(at)) o.setAttribute(at, el.getAttribute(at));
        o.appendChild(sym((v && v.glyph) || P.glyphs[head(el)] || "U+E566"));
        // charak-teri is written as a letter: its riz / dorrab follows it on the same line (D, then the riz)
        if (v && v.tokens.includes("tr.k.singlestring") && !nested.includes("cs.riz.long")) { o.appendChild(sym(under.pop())); o.setAttribute("xml:id", "auxrow-" + Math.random().toString(36).slice(2, 9) + "_" + (el.getAttribute("startid") || "").replace(/^#/, "")); }
        const acc = el.getAttribute("accidupper") || el.getAttribute("accidlower"); // a lower trill's accidental: under its tr
        if (acc && DATA.accidGlyph[acc] && !(v && v.accidupper === acc)) stack.splice(nParts, 0, [accG(acc)]); // above the tr (and above the single-string dash), as Verovio puts it
        if (!o.getAttribute("xml:id")) o.setAttribute("xml:id", "ctr-" + (el.getAttribute("startid") || "").replace(/^#/, "") + "--T" + Math.random().toString(36).slice(2, 9)); // T: the trill itself
        el.parentNode.replaceChild(o, el);
        el = o;
      }
      for (const g of under) {
        const o = doc.createElementNS(NS, "ornam");
        if (el.localName === "ornam" && /^ctr-/.test(el.getAttribute("xml:id") || "")) o.setAttribute("xml:id", "ctr-" + (el.getAttribute("startid") || "").replace(/^#/, "") + "--" + Math.random().toString(36).slice(2, 9));
        o.setAttribute("staff", el.getAttribute("staff") || "1"); o.setAttribute("startid", el.getAttribute("startid"));
        // a long riz is always written under the note, whatever sign it belongs to
        o.setAttribute("place", nested.includes("cs.riz.long") ? "below" : el.getAttribute("place") || "above");
        o.appendChild(sym(g));
        el.parentNode.insertBefore(o, el);
      }
      let at = el;
      stack.forEach((g) => {
        const o = doc.createElementNS(NS, "ornam");
        o.setAttribute("staff", el.getAttribute("staff") || "1"); o.setAttribute("startid", el.getAttribute("startid"));
        o.setAttribute("place", el.getAttribute("place") || "above");
        // over a school's own trill sign (not tr) the accidental keeps its height ("hi")
        const low = /^ctr-/.test(el.getAttribute("xml:id") || "") && el.firstChild && el.firstChild.getAttribute && el.firstChild.getAttribute("glyph.num") !== "U+E566";
        if (Array.isArray(g)) { o.setAttribute("xml:id", "kb-" + (el.getAttribute("startid") || "").replace(/^#/, "") + "--" + (low || nParts ? "hi" : "") + Math.random().toString(36).slice(2, 9)); for (const c of g) o.appendChild(sym(c, true)); }
        else {
          o.appendChild(sym(g));
          // a real sign stacked on a trill (the single-string dash) is centred on the note like the tr
          if (/^ctr-/.test(el.getAttribute("xml:id") || "")) o.setAttribute("xml:id", "ctr-" + (el.getAttribute("startid") || "").replace(/^#/, "") + "--" + Math.random().toString(36).slice(2, 9));
        }
        at.parentNode.insertBefore(o, at.nextSibling); at = o;
      });
    }
    // a value drawn with one glyph (variant or combined sign): a trill or mordent becomes an ornam
    for (const el of Array.from(doc.querySelectorAll ? [...doc.getElementsByTagNameNS(NS, "trill"), ...doc.getElementsByTagNameNS(NS, "mordent")] : [])) {
      const v = variant(el);
      // the school's own trill sign (Hedayat 1920's stroke, Massoudieh's wave) instead of tr; a trill over a passage keeps its line
      if (!v && !(el.localName === "trill" && P.glyphs["tr.trill"] && !el.getAttribute("endid"))) continue;
      const o = doc.createElementNS(NS, "ornam");
      for (const at of ["staff", "startid", "class", "accidupper", "accidlower", "place"]) if (el.getAttribute(at)) o.setAttribute(at, el.getAttribute(at));
      // a trill drawn with the school's own sign is centred on its note like Verovio's tr (spaceRows)
      if (el.localName === "trill") o.setAttribute("xml:id", "ctr-" + (el.getAttribute("startid") || "").replace(/^#/, "") + "--T" + Math.random().toString(36).slice(2, 9));
      el.parentNode.replaceChild(o, el);
    }
    for (const o of Array.from(doc.getElementsByTagNameNS(NS, "ornam"))) {
      const code = variant(o) || P.glyphs[head(o)];
      if (code && !o.childNodes.length) o.appendChild(sym(code));
      const vo = variantOf(o);
      for (const at of ["accidupper", "accidlower"]) {
        const v = o.getAttribute(at);
        if (v && vo && vo[at] === v) continue; // the sign's own glyph already shows it (chārak-teri: flat)
        if (!v || !DATA.accidGlyph[v]) continue;
        if (/^ctr-/.test(o.getAttribute("xml:id") || "") || /^aux\./.test(head(o) || "")) {
          // over a trill or an eshāreh the accidental is small and centred above the sign, as Verovio sets it over its tr
          const k = doc.createElementNS(NS, "ornam");
          k.setAttribute("staff", o.getAttribute("staff") || "1"); k.setAttribute("startid", o.getAttribute("startid"));
          k.setAttribute("place", o.getAttribute("place") || "above");
          k.setAttribute("xml:id", "kb-" + (o.getAttribute("startid") || "").replace(/^#/, "") + "--hi" + Math.random().toString(36).slice(2, 9)); // "hi": over a low sign, not lowered
          k.appendChild(sym(accG(v), true));
          o.parentNode.insertBefore(k, o.nextSibling);
        } else o.appendChild(sym(accG(v), true));
      }
    }
    for (const m of doc.getElementsByTagNameNS(NS, "mordent")) {
      const h = head(m);
      if (h && P.glyphs[h] && !m.getAttribute("glyph.num")) { m.setAttribute("glyph.auth", "smufl"); m.setAttribute("glyph.num", P.glyphs[h]); }
      // its accidental goes on top of it, small and centred (Verovio puts a lower one between the sign and the note)
      for (const at of ["accidupper", "accidlower"]) {
        const a = m.getAttribute(at);
        if (!a || !DATA.accidGlyph[a]) continue;
        m.removeAttribute(at);
        const k = doc.createElementNS(NS, "ornam");
        k.setAttribute("staff", m.getAttribute("staff") || "1"); k.setAttribute("startid", m.getAttribute("startid")); k.setAttribute("place", m.getAttribute("place") || "above");
        k.setAttribute("xml:id", "kb-" + (m.getAttribute("startid") || "").replace(/^#/, "") + "--hi" + Math.random().toString(36).slice(2, 9));
        k.appendChild(sym(accG(a), true));
        m.parentNode.insertBefore(k, m.nextSibling);
      }
    }
    // accidentals in the book's own form (the key signature too)
    for (const el of [...doc.getElementsByTagNameNS(NS, "accid"), ...doc.getElementsByTagNameNS(NS, "keyAccid")]) {
      const a = el.getAttribute("accid"), g = a && accG(a);
      if (g && g !== DATA.accidGlyph[a]) { el.setAttribute("glyph.auth", "smufl"); el.setAttribute("glyph.num", g); }
    }
    // the thumb and the strings as the school (or the book) writes them: + , △ , ش … and Hedayat's > for string 2.
    // A sign that replaces the printed finger is an <ornam> over the note; the <fing> is then dropped
    for (const f of Array.from(doc.getElementsByTagNameNS(NS, "fing"))) {
      const t = toks(f);
      if (!t.includes("perf.fing")) continue;
      const str = t.find((x) => /^perf\.s\./.test(x));
      // a trill on a string ([trill, s2]): the string's number after the tr (placed by spaceRows), in every notation
      if (str && !t.some((x) => /^perf\.f\./.test(x))) {
        const on = f.getAttribute("startid"), trilled = Array.from(doc.getElementsByTagNameNS(NS, "*")).some((e) => e !== f && e.getAttribute("startid") === on && toks(e).includes("tr.trill"));
        if (trilled) { f.setAttribute("xml:id", on.slice(1) + "-fing-trs"); f.setAttribute("place", "above"); f.removeAttribute("vo"); continue; }
      }
      const add = (code) => {
        const o = doc.createElementNS(NS, "ornam");
        for (const at of ["staff", "startid"]) o.setAttribute(at, f.getAttribute(at));
        o.setAttribute("place", f.getAttribute("place") || "above");
        o.appendChild(sym(code)); f.parentNode.insertBefore(o, f.nextSibling);
      };
      const thumb = t.includes("perf.f.thumb") && (variant(f) || P.glyphs["perf.f.thumb"]);
      const sg = str && (P.glyphs[str] || (VARIANTS.find((v) => v.tokens.length === 2 && v.tokens[1] === str) || {}).glyph);
      // its own sign (Hedayat's > for string 2), not drawStrings' circle or circled numeral: a string alone is the sign
      // alone; with a finger, the finger's number stays, without the string's circle
      if (sg) {
        add(sg);
        if (!t.some((x) => /^perf\.f\./.test(x))) { f.parentNode.removeChild(f); continue; }
        f.setAttribute("class", toks(f).filter((x) => x !== str).map((x) => "#" + x).join(" "));
      }
      if (thumb && !str) { add(thumb); f.parentNode.removeChild(f); continue; }
      // the open string as the book prints it (Vohdani 1997's circle), not the numeral 0
      const open = t.includes("perf.f.0") && !str && (VARIANTS.find((v) => v.tokens.includes("perf.f.0")) || {}).glyph;
      if (open) { add(open); f.parentNode.removeChild(f); }
    }
    // a stroke held over a passage (Vohdani 1997): under the staff, a dotted line along the passage, then the stroke under its last note
    for (const d of Array.from(doc.getElementsByTagNameNS(NS, "dir"))) {
      const h = head(d);
      if (!h || !/^st\./.test(h) || !d.getAttribute("endid") || d.textContent.trim()) continue;
      const code = variant(d) || P.glyphs[h];
      if (!code) continue;
      d.appendChild(sym(code));
      d.removeAttribute("extender"); // the dots are drawn by spaceRows
      d.setAttribute("place", "below");
      const id = (x) => (d.getAttribute(x) || "").replace(/^#/, "");
      d.setAttribute("xml:id", "sus-" + id("startid") + "--" + id("endid") + "--" + Math.random().toString(36).slice(2, 9));
    }
    // Several eshāreh on one note are a sequence (written order): drawn side by side, left to right, as one row
    const seqs = new Map();
    for (const el of Array.from(doc.querySelectorAll ? [...doc.getElementsByTagNameNS(NS, "ornam"), ...doc.getElementsByTagNameNS(NS, "mordent")] : [])) {
      if (!/^aux\./.test(head(el) || "")) continue;
      const k = el.getAttribute("startid");
      if (!seqs.has(k)) seqs.set(k, []);
      seqs.get(k).push(el);
    }
    for (const els of seqs.values()) {
      if (els.length < 2) continue;
      els.sort((a, b) => (a.compareDocumentPosition(b) & 4 ? -1 : 1));
      const row = doc.createElementNS(NS, "ornam");
      row.setAttribute("staff", els[0].getAttribute("staff") || "1"); row.setAttribute("startid", els[0].getAttribute("startid"));
      row.setAttribute("place", els[0].getAttribute("place") || "above");
      row.setAttribute("xml:id", "auxrow-" + Math.random().toString(36).slice(2, 9) + "_" + (row.getAttribute("startid") || "").replace(/^#/, ""));
      for (const el of els) {
        const code = el.getAttribute("glyph.num") || (variantOf(el) || {}).glyph || P.glyphs[head(el)];
        if (code) row.appendChild(sym(code));
        // an ornam's accidental is already a row above it; a mordent's is put above the sequence
        if (el.localName === "mordent") for (const at of ["accidupper", "accidlower"]) if (el.getAttribute(at) && DATA.accidGlyph[el.getAttribute(at)]) {
          const k = doc.createElementNS(NS, "ornam");
          k.setAttribute("staff", row.getAttribute("staff")); k.setAttribute("startid", row.getAttribute("startid")); k.setAttribute("place", row.getAttribute("place"));
          k.setAttribute("xml:id", "kb-" + (row.getAttribute("startid") || "").replace(/^#/, "") + "--hi" + Math.random().toString(36).slice(2, 9));
          k.appendChild(sym(accG(el.getAttribute(at)), true));
          els[els.length - 1].parentNode.insertBefore(k, els[els.length - 1].nextSibling);
        }
      }
      // each sign's accidental row (kb-) follows it: tie it to its place in the sequence, so spaceRows puts it over that sign
      const rid = row.getAttribute("xml:id").slice(7);
      els.forEach((el, i) => {
        for (let n = el.nextSibling; n; n = n.nextSibling) {
          if (n.nodeType !== 1) continue;
          if (!/^kb-/.test(n.getAttribute("xml:id") || "") || n.getAttribute("startid") !== el.getAttribute("startid")) break;
          n.setAttribute("xml:id", `kbs-${rid}~${i}--${Math.random().toString(36).slice(2, 9)}`);
        }
      });
      els[0].parentNode.insertBefore(row, els[0]);
      for (const el of els) el.parentNode.removeChild(el);
    }
    for (const o of doc.getElementsByTagNameNS(NS, "ornam"))
      if (!o.getAttribute("xml:id") && o.getAttribute("startid")) o.setAttribute("xml:id", "ctr-" + o.getAttribute("startid").replace(/^#/, "") + "--" + Math.random().toString(36).slice(2, 9));
    const byId = (id) => Array.from(doc.getElementsByTagNameNS(NS, "*")).find((n) => n.getAttribute("xml:id") === id);
    for (const k of ["mRpt", "mRpt2", "multiRpt"]) for (const m of doc.getElementsByTagNameNS(NS, k)) m.setAttribute("num.visible", "false");
    // a glissando between notes too close for Verovio to draw it (a sixteenth beamed to the next note): an unseen
    // grace note before the second note gives the line its room. Only here, in the drawn copy: playback reads the
    // converter's MEI, where the notes are as written
    for (const gl of Array.from(doc.getElementsByTagNameNS(NS, "gliss"))) {
      const a = byId((gl.getAttribute("startid") || "").slice(1)), b = byId((gl.getAttribute("endid") || "").slice(1));
      if (!a || !b) continue;
      // the next note, rest or chord in the layer, across beam groups ({… E5/16 [glissando wavy]} {(G5/16 …)})
      let layer = a.parentNode; while (layer && layer.localName !== "layer") layer = layer.parentNode;
      if (!layer) continue;
      const seq = Array.from(layer.getElementsByTagNameNS(NS, "*")).filter((x) => ["note", "chord", "rest"].includes(x.localName) && !(x.localName === "note" && x.parentNode.localName === "chord") && !String(x.getAttribute("xml:id") || "").includes("-glissroom"));  // grace notes too: a slide from one (Massoudieh's ghost notes)
      const ia = seq.indexOf(a.parentNode.localName === "chord" ? a.parentNode : a);
      if (ia < 0 || seq[ia + 1] !== (b.parentNode.localName === "chord" ? b.parentNode : b)) continue; // notes apart: Verovio has room
      const room = +(a.getAttribute("dur") || 4) >= 8 ? 2 : 1; // a short first note (eighth or less) leaves least room
      // the room goes before the group the second note begins (in it, the beam would reach back over the room)
      const firstIn = (g) => { for (const x of Array.from(g.getElementsByTagNameNS(NS, "*"))) if (["note", "chord", "rest"].includes(x.localName)) return x; return null; };
      let at = b.parentNode.localName === "chord" ? b.parentNode : b;
      while (at.parentNode && ["beam", "tuplet", "fTrem"].includes(at.parentNode.localName) && firstIn(at.parentNode) === (at.localName === "note" || at.localName === "chord" ? at : firstIn(at))) at = at.parentNode;
      for (let r = 0; r < room; r++) {
        const sp = doc.createElementNS(NS, "note");
        for (const at of ["pname", "oct"]) if (b.getAttribute(at)) sp.setAttribute(at, b.getAttribute(at));
        sp.setAttribute("dur", "32"); sp.setAttribute("grace", "unacc"); sp.setAttribute("visible", "false");
        sp.setAttribute("xml:id", b.getAttribute("xml:id") + "-glissroom" + r);
        at.parentNode.insertBefore(sp, at);
      }
    }
    // every finger number sits at one height, high enough for a string's half circle below it;
    // over another sign it already sits above that sign, so it is not lifted further
    const signed = new Set();
    for (const el of doc.getElementsByTagNameNS(NS, "*"))
      if (["ornam", "trill", "mordent", "dir", "dynam", "tempo", "fermata", "turn"].includes(el.localName) && (el.getAttribute("place") || "above") === "above") signed.add((el.getAttribute("startid") || "").slice(1));
    for (const a of doc.getElementsByTagNameNS(NS, "artic"))
      if (a.getAttribute("place") !== "below") signed.add(a.parentNode.getAttribute("xml:id"));
    for (const f of doc.getElementsByTagNameNS(NS, "fing"))
      if ((f.getAttribute("class") || "").includes("#perf.fing") && f.getAttribute("place") === "above" && !signed.has((f.getAttribute("startid") || "").slice(1))) f.setAttribute("vo", "4");
    // a / or ./. inside the line (after a bracket, or among the notes of a free-meter line) is drawn where it stands:
    // a <beatRpt> (Verovio's slash); a ./. keeps the printed sign, its dots too (type radif-simile, inlineSimile()).
    // A ./. alone between barlines stays a measure repeat. It keeps its link to the repeat (corresp), so a bracket can
    // be drawn under it
    const inline = Array.from(doc.getElementsByTagNameNS(NS, "space")).filter((x) => ["/", "./."].includes(x.getAttribute("label")))
      .concat(Array.from(doc.getElementsByTagNameNS(NS, "mRpt")).filter((x) => Array.from(x.parentNode.children).some((c) => c !== x && c.localName !== "mRpt")
        || Array.from(x.parentNode.children).filter((c) => c.localName === "mRpt").length > 1));
    for (const sp of inline) {
      const b = doc.createElementNS(NS, "beatRpt");
      b.setAttribute("xml:id", sp.getAttribute("xml:id"));
      if (sp.getAttribute("corresp")) b.setAttribute("corresp", sp.getAttribute("corresp"));
      if (sp.localName === "mRpt" || sp.getAttribute("label") === "./.") b.setAttribute("type", "radif-simile");
      sp.parentNode.replaceChild(b, sp);
    }
    // a repetition printed as a word in its own bracket (Saba's بیشتر, کمتر): the word under the staff where it stands,
    // its bracket drawn under it by bracketRepeat()
    for (const sp of Array.from(doc.getElementsByTagNameNS(NS, "space")).filter((x) => /radif-repeat-sign/.test(x.getAttribute("type") || "")
      && x.getAttribute("label") && !["/", "./."].includes(x.getAttribute("label")))) {
      const t = doc.createElementNS(NS, "dir");
      t.setAttribute("xml:id", sp.getAttribute("xml:id") + "-lab");
      t.setAttribute("staff", "1"); t.setAttribute("startid", "#" + sp.getAttribute("xml:id")); t.setAttribute("place", "below");
      t.setAttribute("type", "radif-repeat-word");
      t.textContent = sp.getAttribute("label");
      let m = sp; while (m && m.localName !== "measure") m = m.parentNode;
      if (m) m.appendChild(t);
    }
    for (const d of Array.from(doc.getElementsByTagNameNS(NS, "dir"))) {
      const c = d.getAttribute("class") || "";
      if (!c.includes("#rep.repeat")) continue;
      const mark = (c.match(/#rep\.mark\.(\w+)/) || [, "box"])[1];
      if (mark === "letter") {
        // drawn by frameRepeats(): a bracket and the circled letter under the phrase, the circled letter
        // in the staff where it comes back; a placeholder dir marks that place
        for (const sp of Array.from(doc.getElementsByTagNameNS(NS, "space")).filter((x) => x.getAttribute("corresp") === "#" + d.getAttribute("xml:id"))) {
          const t = doc.createElementNS(NS, "dir");
          t.setAttribute("xml:id", sp.getAttribute("xml:id") + "-lab");
          t.setAttribute("staff", "1"); t.setAttribute("startid", "#" + sp.getAttribute("xml:id")); t.setAttribute("place", "above");
          t.textContent = "\u00a0";
          d.parentNode.appendChild(t);
        }
        d.parentNode.removeChild(d);
        continue;
      }
      if (mark === "box") {
        // drawn as a box by frameRepeats(); room is left after the phrase for the count beside the box
        const end = byId((d.getAttribute("endid") || "").slice(1));
        if (end) {
          let at = end;
          while (at.parentNode && ["beam", "tuplet", "fTrem"].includes(at.parentNode.localName)) at = at.parentNode;
          const sp = doc.createElementNS(NS, "space");
          sp.setAttribute("dur", "4");
          at.parentNode.insertBefore(sp, at.nextSibling);
        }
      }
      d.parentNode.removeChild(d);
    }
    // every sign gets an id that names its note, so a click on it in the score finds its text
    let sgN = 0;
    for (const el of Array.from(doc.getElementsByTagNameNS(NS, "*")))
      if (el.getAttribute("startid") && !el.getAttribute("xml:id")) el.setAttribute("xml:id", "sg-" + el.getAttribute("startid").replace(/^#/, "") + "-" + ++sgN);
    return new XMLSerializer().serializeToString(doc);
  }

  // ------------------------------------------------------------------ repeat boxes on the engraved SVG
  // Verovio has no frame around notes, so after engraving, each repeated phrase gets a box drawn
  // around its notes (one per system it crosses) with the count above: the square notation of the paper.
  function frameRepeats(mei, container, order, drawnMei) {
    const doc = new DOMParser().parseFromString(mei, "application/xml");
    // the marks as drawn: a combined sign may be drawn as several parts with ids of their own
    const ddoc = drawnMei && drawnMei !== mei ? new DOMParser().parseFromString(drawnMei, "application/xml") : doc;
    const NS = "http://www.music-encoding.org/ns/mei";
    const SVGNS = "http://www.w3.org/2000/svg";
    // what is printed on a note besides the note itself (signs, fingerings, dots, words): the box takes it in too
    const KEEP = new Set(["ornam", "mordent", "trill", "turn", "fing", "dir", "dynam", "fermata", "harm", "artic"]);
    const marksOn = new Map();
    for (const el of ddoc.getElementsByTagNameNS(NS, "*")) {
      const sid = el.getAttribute("startid"), id = el.getAttribute("xml:id");
      if (!sid || !id || !KEEP.has(el.localName) || (el.getAttribute("class") || "").includes("#rep.")) continue;
      const k = sid.slice(1); if (!marksOn.has(k)) marksOn.set(k, []); marksOn.get(k).push(id);
    }
    const drawn = []; // boxes drawn so far: [ids, elements], so a box round a smaller box takes in its frame and number
    // a phrase may start with a rest (<< r/4 …): its box starts there, at the first note after it in the order
    const all = [...doc.getElementsByTagNameNS(NS, "*")], posOf = new Map(all.map((e, i) => [e.getAttribute("xml:id"), i]));
    const firstAt = (d) => {
      const sid = (d.getAttribute("startid") || "").slice(1), k = order.indexOf(sid);
      if (k >= 0 || !posOf.has(sid)) return { k, lead: [] };
      for (let i = posOf.get(sid) + 1; i < all.length; i++) { const j = order.indexOf(all[i].getAttribute("xml:id")); if (j >= 0) return { k: j, lead: [sid] }; }
      return { k: -1, lead: [] };
    };
    // and may end with one (… r/8 >>): its box ends there, after the last note before it
    const lastAt = (d) => {
      const eid = (d.getAttribute("endid") || "").slice(1), k = order.indexOf(eid);
      if (k >= 0 || !posOf.has(eid)) return { k, trail: [] };
      for (let i = posOf.get(eid) - 1; i >= 0; i--) { const j = order.indexOf(all[i].getAttribute("xml:id")); if (j >= 0) return { k: j, trail: [eid] }; }
      return { k: -1, trail: [] };
    };
    const reps = [...doc.getElementsByTagNameNS(NS, "dir")].filter((d) => (d.getAttribute("class") || "").includes("#rep.repeat"))
      .map((d) => ({ d, len: lastAt(d).k - firstAt(d).k }))
      .sort((x, y) => x.len - y.len).map((x) => x.d); // inner boxes first
    for (const d of reps) {
      const c = d.getAttribute("class") || "";
      const mark = (c.match(/#rep\.mark\.(\w+)/) || [, "box"])[1];
      if (mark === "bracket") { bracketRepeat(d, doc, container, order); continue; }
      // a repeat of any kind whose signs include words (Saba's ./. then بیشتر, کمتر): the chain of brackets
      if (signsOf(d, doc).some((s) => container.querySelector(`g[id="${s.getAttribute("xml:id")}-lab"]`))) { bracketRepeat(d, doc, container, order, false); continue; }
      if (mark === "letter") { letterRepeat(d, doc, container, order); continue; }
      if (mark !== "box") continue;
      const { k: a, lead } = firstAt(d), { k: b, trail } = lastAt(d);
      if (a < 0 || b < a) continue;
      const n = (c.match(/#rep\.n\.(\d+)/) || [])[1];
      const printed = (d.textContent || "").trim();
      const label = (printed || n || "") + (c.includes("rep.p.higher") ? " ↑" : c.includes("rep.p.lower") ? " ↓" : "");
      const groups = new Map();
      const ids = [...lead, ...order.slice(a, b + 1), ...trail], idSet = new Set(ids);
      // a sign drawn as music-font text measures as tall as the font's whole line: take the glyph's own height from
      // its size and baseline instead (a music glyph sits on or just above its baseline)
      const inkBox = (el) => {
        let bb; try { bb = el.getBBox(); } catch (e) { return null; }
        if (!bb || (!bb.width && !bb.height)) return null;
        const texts = el.tagName === "text" ? [el] : [...el.querySelectorAll("text")];
        if (!texts.length || el.querySelector("path, use, rect, polygon, ellipse")) return bb;
        let y1 = Infinity, y2 = -Infinity;
        for (const t of texts) {
          const fs = Math.max(0, ...[t, ...t.querySelectorAll("tspan")].map((x) => parseFloat(x.getAttribute("font-size")) || 0));
          const y = parseFloat(t.getAttribute("y"));
          if (!fs || isNaN(y)) return bb;
          y1 = Math.min(y1, y - 0.6 * fs); y2 = Math.max(y2, y + 0.15 * fs);
        }
        return { x: bb.x, y: Math.max(bb.y, y1), width: bb.width, height: Math.min(bb.y + bb.height, y2) - Math.max(bb.y, y1) };
      };
      const grow = (sys, el) => {
        const bb = inkBox(el);
        if (!bb) return;
        const box = groups.get(sys) || { x1: Infinity, y1: Infinity, x2: -Infinity, y2: -Infinity };
        box.x1 = Math.min(box.x1, bb.x); box.y1 = Math.min(box.y1, bb.y);
        box.x2 = Math.max(box.x2, bb.x + bb.width); box.y2 = Math.max(box.y2, bb.y + bb.height);
        groups.set(sys, box);
      };
      for (const id of ids) {
        const g = container.querySelector(`g[id="${id}"]`);
        if (!g) continue;
        const sys = g.closest("g.system") || g.parentNode;
        grow(sys, g);
        for (const m of marksOn.get(id) || []) { const mg = container.querySelector(`g[id="${m}"]`); if (mg && (mg.closest("g.system") || sys) === sys) grow(sys, mg); }
      }
      for (const [inner, els] of drawn) if (inner.every((x) => idSet.has(x))) for (const el of els) grow(el.closest("g.system") || el.parentNode, el);
      // and any sign drawn over the boxed notes that no id ties to them (a part of a combined sign, a string number)
      for (const [sys, bx] of [...groups]) {
        const x1 = bx.x1, x2 = bx.x2;
        for (const el of sys.querySelectorAll("g.ornam, g.mordent, g.trill, g.turn, g.fing, g.dir, g.artic, g.fermata, g.dynam, g.harm")) {
          if (el.closest("g.note") || /rep/.test(el.getAttribute("class") || "")) continue;
          const bb = inkBox(el); if (!bb) continue;
          const cx = bb.x + bb.width / 2;
          if (bb.width && cx > x1 && cx < x2) grow(sys, el);
        }
      }
      const mine = [];
      // a phrase over whole systems on one page: one box round them all, as the books print it (unless that box
      // would take in notes that are not repeated: then one box per system)
      if (groups.size > 1) {
        const inRun = new Set(order.slice(a, b + 1)), sys0 = [...groups.keys()], page = sys0[0].parentNode;
        if (sys0.every((x) => x.parentNode === page)) {
          const u = { x1: Infinity, y1: Infinity, x2: -Infinity, y2: -Infinity };
          for (const bx of groups.values()) { u.x1 = Math.min(u.x1, bx.x1); u.y1 = Math.min(u.y1, bx.y1); u.x2 = Math.max(u.x2, bx.x2); u.y2 = Math.max(u.y2, bx.y2); }
          const intruder = order.some((id) => {
            if (inRun.has(id)) return false;
            const g = container.querySelector(`g[id="${id}"]`);
            if (!g || !sys0.includes(g.closest("g.system"))) return false;
            const bb = g.getBBox(), cx = bb.x + bb.width / 2, cy = bb.y + bb.height / 2;
            return cx > u.x1 && cx < u.x2 && cy > u.y1 && cy < u.y2;
          });
          if (!intruder) { groups.clear(); groups.set(page, u); }
          else if (stepFrame(groups, page, ids, label, mine)) { drawn.push([ids, mine]); continue; }
        }
      }
      let first = true;
      for (const [sys, bx] of groups) {
        const pad = 90;
        const r = document.createElementNS(SVGNS, "rect");
        r.setAttribute("x", bx.x1 - pad); r.setAttribute("y", bx.y1 - pad);
        r.setAttribute("width", bx.x2 - bx.x1 + 2 * pad); r.setAttribute("height", bx.y2 - bx.y1 + 2 * pad);
        r.setAttribute("fill", "none"); r.setAttribute("stroke", "currentColor"); r.setAttribute("stroke-width", "18");
        r.setAttribute("class", "radif-repeat-box"); r.setAttribute("data-from", ids[0]); r.setAttribute("data-to", ids[ids.length - 1]);
        sys.appendChild(r); mine.push(r);
        if (first && label) {
          const t = document.createElementNS(SVGNS, "text");
          t.setAttribute("x", bx.x2 + pad + 50); t.setAttribute("y", bx.y1 - pad + 260); // beside the box, at its top right
          t.setAttribute("text-anchor", "start"); t.setAttribute("font-size", "360"); t.setAttribute("font-family", "Times, serif");
          t.setAttribute("font-weight", "bold"); t.textContent = label; t.setAttribute("class", "radif-repeat-n"); t.setAttribute("data-from", ids[0]); t.setAttribute("data-to", ids[ids.length - 1]);
          sys.appendChild(t); mine.push(t);
        }
        first = false;
      }
      drawn.push([ids, mine]);
    }
  }

  // A box over systems one under the other whose single rectangle would take in notes that are not repeated (the
  // phrase ends partway along its last system, notes follow it): one frame still, as the book prints it, each
  // system's part as wide as its own notes, the parts joined across the gap between the systems. Its number at the
  // top right of the first part. False when the parts do not meet (no common width): then a box per system.
  function stepFrame(groups, page, ids, label, mine) {
    const SVGNS = "http://www.w3.org/2000/svg", pad = 90;
    const parts = [...groups.values()].map((b) => ({ x1: b.x1 - pad, x2: b.x2 + pad, y1: b.y1 - pad, y2: b.y2 + pad })).sort((p, q) => p.y1 - q.y1);
    for (let i = 1; i < parts.length; i++) {
      const p = parts[i - 1], q = parts[i];
      if (Math.min(p.x2, q.x2) - Math.max(p.x1, q.x1) < 2 * pad) return false;
      const mid = (p.y2 + q.y1) / 2; p.y2 = mid; q.y1 = mid;
    }
    const pts = [];
    for (const p of parts) pts.push([p.x2, p.y1], [p.x2, p.y2]); // down the right side
    for (const p of [...parts].reverse()) pts.push([p.x1, p.y2], [p.x1, p.y1]); // up the left side
    const path = document.createElementNS(SVGNS, "path");
    path.setAttribute("d", "M" + pts.map(([x, y]) => `${Math.round(x)} ${Math.round(y)}`).join(" L") + " Z");
    path.setAttribute("fill", "none"); path.setAttribute("stroke", "currentColor"); path.setAttribute("stroke-width", "18");
    path.setAttribute("class", "radif-repeat-box"); path.setAttribute("data-from", ids[0]); path.setAttribute("data-to", ids[ids.length - 1]);
    page.appendChild(path); mine.push(path);
    if (label) {
      const t = document.createElementNS(SVGNS, "text"), p = parts[0];
      t.setAttribute("x", p.x2 + 50); t.setAttribute("y", p.y1 + 260);
      t.setAttribute("text-anchor", "start"); t.setAttribute("font-size", "360"); t.setAttribute("font-family", "Times, serif");
      t.setAttribute("font-weight", "bold"); t.textContent = label; t.setAttribute("class", "radif-repeat-n"); t.setAttribute("data-from", ids[0]); t.setAttribute("data-to", ids[ids.length - 1]);
      page.appendChild(t); mine.push(t);
    }
    return true;
  }

  // The repeat bracket of the books: a horizontal line under the notes whose ends turn off at about 135°,
  // the left end rising, the right end falling (\___\). Returns where it was drawn, per system.
  function drawBracket(ids, container) {
    const SVGNS = "http://www.w3.org/2000/svg";
    const groups = new Map();
    for (const id of ids) {
      const g = container.querySelector(`g[id="${id}"]`);
      if (!g) continue;
      const sys = g.closest("g.system") || g.parentNode;
      const staff = g.closest("g.staff");
      const bb = g.getBBox(), sb = staff ? staff.getBBox() : bb;
      const box = groups.get(sys) || { x1: Infinity, x2: -Infinity, y: -Infinity };
      box.x1 = Math.min(box.x1, bb.x); box.x2 = Math.max(box.x2, bb.x + bb.width);
      box.y = Math.max(box.y, sb.y + sb.height, bb.y + bb.height);
      groups.set(sys, box);
    }
    const out = [];
    for (const [sys, bx] of groups) {
      const y = bx.y + 120, x1 = bx.x1, x2 = bx.x2, d = 70;
      const p = document.createElementNS(SVGNS, "path");
      p.setAttribute("d", `M${x1 - d} ${y - d} L${x1} ${y} L${x2} ${y} L${x2 + d} ${y + d}`);
      p.setAttribute("fill", "none"); p.setAttribute("stroke", "currentColor"); p.setAttribute("stroke-width", "30");
      p.setAttribute("stroke-linejoin", "round"); p.setAttribute("class", "radif-repeat-bracket");
      sys.appendChild(p);
      out.push({ sys, x: (x1 + x2) / 2, y: y + d });
    }
    return out;
  }
  function circledLetter(sys, x, y, L) {
    const SVGNS = "http://www.w3.org/2000/svg";
    const c = document.createElementNS(SVGNS, "circle");
    c.setAttribute("cx", x); c.setAttribute("cy", y); c.setAttribute("r", 165);
    c.setAttribute("fill", "none"); c.setAttribute("stroke", "currentColor"); c.setAttribute("stroke-width", "16");
    const t = document.createElementNS(SVGNS, "text");
    t.setAttribute("x", x); t.setAttribute("y", y + 85); t.setAttribute("text-anchor", "middle");
    t.setAttribute("font-size", "250"); t.setAttribute("font-family", "Times, serif"); t.textContent = L;
    c.setAttribute("class", "radif-repeat-letter"); t.setAttribute("class", "radif-repeat-letter");
    sys.appendChild(c); sys.appendChild(t);
  }
  const phraseIds = (d, order) => {
    const sid = (d.getAttribute("startid") || "").slice(1), eid = (d.getAttribute("endid") || "").slice(1);
    let a = order.indexOf(sid), b = order.indexOf(eid), lead = [], trail = [];
    const all = Array.from(d.ownerDocument.getElementsByTagNameNS(d.namespaceURI, "*")), at = (id) => all.findIndex((e) => e.getAttribute("xml:id") === id);
    if (a < 0) { // a phrase that starts with a rest: from the rest, then the notes after it
      const i0 = at(sid);
      if (i0 >= 0) for (let i = i0 + 1; i < all.length; i++) { const j = order.indexOf(all[i].getAttribute("xml:id")); if (j >= 0) { a = j; lead = [sid]; break; } }
    }
    if (b < 0) { // a phrase that ends with a rest: the notes before it, then the rest
      const i1 = at(eid);
      if (i1 >= 0) for (let i = i1 - 1; i >= 0; i--) { const j = order.indexOf(all[i].getAttribute("xml:id")); if (j >= 0) { b = j; trail = [eid]; break; } }
    }
    return a < 0 || b < a ? [] : [...lead, ...order.slice(a, b + 1), ...trail];
  };
  const signsOf = (d, doc) => Array.from(doc.getElementsByTagNameNS(d.namespaceURI, "*")).filter((x) => x.getAttribute("corresp") === "#" + d.getAttribute("xml:id"));
  // bracket under the phrase and under each of its / signs
  function bracketRepeat(d, doc, container, order, phrase = true) {
    if (phrase && d.getAttribute("type") !== "radif-unmarked") drawBracket(phraseIds(d, order), container);
    const signs = signsOf(d, doc), lab = (s) => container.querySelector(`g[id="${s.getAttribute("xml:id")}-lab"]`);
    if (signs.some(lab)) return repeatChain(signs, lab, container);
    for (const s of signs) drawBracket([s.getAttribute("xml:id")], container);
  }
  // a chain of repetitions printed as words (Saba's ./. بیشتر کمتر …): each sign over a bracket as wide as its share of
  // the line, just under the staff, the brackets one after another; a word slanted up across the staff, as the book
  // prints them
  function repeatChain(signs, lab, container) {
    const SVGNS = "http://www.w3.org/2000/svg";
    const at = [];
    for (const s of signs) {
      const id = s.getAttribute("xml:id"), w = lab(s), g = w || container.querySelector(`g[id="${id}"]`);
      if (!g) continue;
      const bb = g.getBBox(), sys = g.closest("g.system"), measure = g.closest("g.measure");
      const lines = measure ? Array.from(measure.querySelectorAll("g.staff > path")) : [];
      if (!sys || lines.length < 5) continue;
      at.push({ x: bb.x + bb.width / 2, sys, top: lines[0].getBBox().y, bottom: lines[lines.length - 1].getBBox().y,
                word: w ? w.textContent.trim() : "" });
      if (w) w.parentNode.removeChild(w);
    }
    if (!at.length) return;
    const h = at[0].bottom - at[0].top;
    const gaps = at.slice(1).map((a, k) => a.sys === at[k].sys ? a.x - at[k].x : Infinity).filter(Number.isFinite);
    const slot = gaps.length ? Math.min(...gaps) : 1.6 * h;
    for (const a of at) {
      if (a.word) {
        const g = document.createElementNS(SVGNS, "g");
        g.setAttribute("class", "radif-repeat-word");
        const t = document.createElementNS(SVGNS, "text"), x = a.x - slot * 0.18, y = a.bottom - h * 0.25;
        t.setAttribute("x", x); t.setAttribute("y", y); t.setAttribute("text-anchor", "start");
        t.setAttribute("font-size", Math.round(h * 0.42)); t.setAttribute("font-family", "'Vazirmatn', 'Noto Naskh Arabic', serif");
        t.setAttribute("fill", "currentColor"); t.setAttribute("transform", `rotate(-30 ${x} ${y})`);
        t.textContent = a.word;
        g.appendChild(t); a.sys.appendChild(g);
      }
      // the site's own repeat bracket (drawBracket's shape, thickness and place under the staff), as wide as the sign's share
      const x1 = a.x - slot * 0.4, x2 = a.x + slot * 0.4, y = a.bottom + 120, d = 70;
      const p = document.createElementNS(SVGNS, "path");
      p.setAttribute("d", `M${x1 - d} ${y - d} L${x1} ${y} L${x2} ${y} L${x2 + d} ${y + d}`);
      p.setAttribute("fill", "none"); p.setAttribute("stroke", "currentColor"); p.setAttribute("stroke-width", "30");
      p.setAttribute("stroke-linejoin", "round"); p.setAttribute("class", "radif-repeat-bracket");
      a.sys.appendChild(p);
    }
  }
  // bracket + circled letter under the phrase; the circled letter in the staff where it comes back (Tajvidi 1991)
  function letterRepeat(d, doc, container, order) {
    const L = d.getAttribute("label");
    if (d.textContent.trim()) for (const at of drawBracket(phraseIds(d, order), container)) circledLetter(at.sys, at.x, at.y + 230, L);
    for (const s of signsOf(d, doc)) {
      const g = container.querySelector(`g[id="${s.getAttribute("xml:id")}-lab"]`);
      if (!g) continue;
      const sys = g.closest("g.system"), measure = g.closest("g.measure");
      const lines = measure ? Array.from(measure.querySelectorAll("g.staff > path")) : [];
      const bb = g.getBBox();
      let y = bb.y + 400;
      if (lines.length >= 5) { const a = lines[0].getBBox(), b = lines[lines.length - 1].getBBox(); y = (a.y + b.y) / 2; }
      g.parentNode.removeChild(g);
      circledLetter(sys, bb.x + 120, y, L);
    }
  }

  // the string around the finger number: 1 = half circle below, 2 = circle, 3 = half circle above
  // a slashed group of grace notes (~~{ … }): Verovio slashes a single grace note only; the group gets one slash
  // across its first stem, as printed
  function slashGraceGroups(doc, container) {
    const NS = "http://www.music-encoding.org/ns/mei", SVGNS = "http://www.w3.org/2000/svg";
    for (const b of doc.getElementsByTagNameNS(NS, "beam")) {
      const ns = Array.from(b.getElementsByTagNameNS(NS, "note"));
      if (ns.length < 2 || !ns.every((n) => n.getAttribute("grace") === "unacc")) continue;
      const g = container.querySelector(`g[id="${ns[0].getAttribute("xml:id")}"]`);
      const stem = g && g.querySelector("g.stem path");
      const m = stem && (stem.getAttribute("d") || "").match(/M\s*([\d.-]+)\s+([\d.-]+)\s*L\s*([\d.-]+)\s+([\d.-]+)/);
      if (!m || g.parentNode.querySelector(":scope > path.graceslash")) continue;
      const x = +m[1], y1 = +m[2], y2 = +m[4], len = Math.abs(y1 - y2), up = y2 < y1;
      const y = up ? y2 + len * 0.32 : y2 - len * 0.32, h = len * 0.22, w = len * 0.26;
      const path = document.createElementNS(SVGNS, "path");
      path.setAttribute("class", "graceslash");
      path.setAttribute("d", up ? `M${x - w} ${y + h} L${x + w} ${y - h}` : `M${x - w} ${y - h} L${x + w} ${y + h}`);
      path.setAttribute("stroke", "currentColor"); path.setAttribute("stroke-width", String(Math.max(12, +(stem.getAttribute("stroke-width") || 18))));
      g.parentNode.appendChild(path);
    }
  }
  function drawStrings(mei, container) {
    const doc = new DOMParser().parseFromString(mei, "application/xml");
    const SVGNS = "http://www.w3.org/2000/svg";
    try { slashGraceGroups(doc, container); } catch (e) { /* the slash is a drawing aid only */ }
    for (const f of doc.getElementsByTagNameNS("http://www.music-encoding.org/ns/mei", "fing")) {
      const s = +((f.getAttribute("class") || "").match(/#perf\.s\.(\d)/) || [])[1];
      if (!s) continue;
      const g = container.querySelector(`g[id="${f.getAttribute("xml:id")}"]`);
      if (!g) continue;
      if (!/#perf\.f\./.test(f.getAttribute("class") || "")) { // a string alone: its number in a circle, as During prints it (on a trill: the number after the tr)
        const t = Array.from(g.querySelectorAll("text, tspan")).reverse().find((x) => !x.children.length && /^\d$/.test(x.textContent.trim()));
        if (t && !/-fing-trs$/.test(g.id)) t.textContent = "①②③④⑤⑥"[s - 1];
        continue;
      }
      if (s > 3) continue;
      const bb = g.getBBox();
      const cx = bb.x + bb.width / 2, cy = bb.y + bb.height / 2, r = Math.max(bb.width, bb.height) / 2 + 10;
      const p = document.createElementNS(SVGNS, s === 2 ? "circle" : "path");
      if (s === 2) { p.setAttribute("cx", cx); p.setAttribute("cy", cy); p.setAttribute("r", r); }
      else p.setAttribute("d", `M${cx - r} ${cy} A${r} ${r} 0 0 ${s === 3 ? 1 : 0} ${cx + r} ${cy}`); // half of that circle
      p.setAttribute("fill", "none"); p.setAttribute("stroke", "currentColor"); p.setAttribute("stroke-width", "13");
      p.setAttribute("class", "radif-string");
      g.appendChild(p);
    }
  }

  // unplucked as Mehrani 2001 prints it (display() marks the note): a short foot at the end of the note's stem,
  // slanting away from it as the convention's ⌋ does (down and to the left of a stem down, up and right of a stem up)
  function drawUnpluckedFeet(mei, container) {
    const doc = new DOMParser().parseFromString(mei, "application/xml");
    const SVGNS = "http://www.w3.org/2000/svg";
    for (const n of Array.from(doc.getElementsByTagNameNS("http://www.music-encoding.org/ns/mei", "*"))) {
      if (!/\bradif-unplucked-foot\b/.test(n.getAttribute("type") || "")) continue;
      const g = container.querySelector(`g[id="${n.getAttribute("xml:id")}"]`);
      const stem = g && g.querySelector("g.stem path");
      const m = stem && (stem.getAttribute("d") || "").match(/M\s*([\d.-]+)\s+([\d.-]+)\s*L\s*([\d.-]+)\s+([\d.-]+)/);
      if (!m) continue;
      const x = +m[3], y1 = +m[2], y2 = +m[4], len = Math.abs(y2 - y1), up = y2 < y1;
      const w = len * 0.32, h = len * 0.24;
      const path = document.createElementNS(SVGNS, "path");
      path.setAttribute("class", "radif-unplucked-foot");
      path.setAttribute("d", up ? `M${x} ${y2} L${x + w} ${y2 - h}` : `M${x} ${y2} L${x - w} ${y2 + h}`);
      path.setAttribute("stroke", "currentColor"); path.setAttribute("stroke-linecap", "round");
      path.setAttribute("stroke-width", String(Math.max(18, 1.8 * +(stem.getAttribute("stroke-width") || 10))));
      g.appendChild(path);
    }
  }

  // Persian text in the engraved SVG: Verovio writes it in a left-to-right <text>, which puts the words of
  // "۱۰ – مثنوی مخالف" in the wrong order. Make such text right-to-left, keeping it anchored where Verovio put it.
  // a breath (,) stands after its note, between it and the next note, rest or barline, as the books print it
  // (Verovio draws it over its note)
  function placeBreaths(container) {
    const box = (g) => { try { const b = g.getBBox(); return b.width ? b : null; } catch (e) { return null; } };
    for (const b of container.querySelectorAll("svg g.breath, svg g.caesura")) {
      const sys = b.closest("g.system"), bb = box(b);
      if (!sys || !bb) continue;
      const cx = bb.x + bb.width / 2;
      const items = Array.from(sys.querySelectorAll("g.chord, g.note, g.rest, g.barLine"))
        .filter((g) => !(g.matches("g.note") && g.closest("g.chord"))).map((g) => ({ g, r: box(g) })).filter((x) => x.r);
      const notes = items.filter((x) => !x.g.matches("g.barLine"));
      if (!notes.length) continue;
      const own = notes.reduce((a, x) => (Math.abs(x.r.x + x.r.width / 2 - cx) < Math.abs(a.r.x + a.r.width / 2 - cx) ? x : a));
      const right = own.r.x + own.r.width;
      const next = items.filter((x) => x.r.x > right - 1).sort((p, q) => p.r.x - q.r.x)[0];
      const to = next ? (right + next.r.x) / 2 : right + bb.width;
      b.setAttribute("transform", `translate(${to - cx} 0) ${b.getAttribute("transform") || ""}`.trim());
    }
    // a scoop (a slide up into the note, [scoop]) stands left of its head (and of its accidental), its top end at the
    // middle of the head; a fall ([fall]) right of the head and its dots, falling off it, a doit ([doit]) rising (Verovio
    // draws them over the note)
    for (const a of container.querySelectorAll("svg g.artic")) {
      const u = a.querySelector("use"), href = (u && (u.getAttribute("xlink:href") || u.getAttribute("href"))) || "";
      const kind = /^#(E5D0|F600)/.test(href) ? "scoop" :  // F600: the wavy one ([scoop wavy])
        /^#E5DA/.test(href) ? "fall" : /^#E5D4/.test(href) ? "doit" : null;
      const note = kind && a.closest("g.note"), head = note && note.querySelector(".notehead");
      const hb = head && box(head), ab = box(a);
      if (!hb || !ab) continue;
      const acc = note.querySelector(".accid"), cb = acc && box(acc), dots = note.querySelector(".dots"), db = dots && box(dots);
      const gap = hb.width * 0.2, cy = hb.y + hb.height / 2;
      const dx = kind === "scoop" ? Math.min(hb.x, cb ? cb.x : hb.x) - gap - (ab.x + ab.width) : Math.max(hb.x + hb.width, db ? db.x + db.width : 0) + gap - ab.x;
      const dy = kind === "doit" ? cy - (ab.y + ab.height) : cy - ab.y;  // a doit rises from the middle of the head
      a.setAttribute("transform", `translate(${dx} ${dy}) ${a.getAttribute("transform") || ""}`.trim());
    }
  }
  function fixPersian(container) {
    const flip = { start: "end", end: "start" };
    for (const t of container.querySelectorAll("svg text")) {
      if (!/[\u0600-\u06FF]/.test(t.textContent) || t.getAttribute("direction") === "rtl") continue;
      t.setAttribute("direction", "rtl");
      for (const el of [t, ...t.querySelectorAll("tspan")]) {
        const a = el.getAttribute("text-anchor");
        if (a && flip[a]) el.setAttribute("text-anchor", flip[a]);
      }
      if (!t.getAttribute("text-anchor") && !t.querySelector("tspan[text-anchor]")) t.setAttribute("text-anchor", "end");
    }
  }

  // a little room between the figures of an eshāreh sequence drawn as one row
  // (and between the flat and the koron of a koron-flat)
  // a line of the poem ([poem "…"]) in a system that also has syllables under its notes goes under the syllables, as the
  // books print it (Verovio puts a <dir> below the staff above the lyrics); the systems after it move down to make room
  function poemsBelowLyrics(container) {
    const box = (g) => { try { const b = g.getBBox(); return b.width || b.height ? b : null; } catch (e) { return null; } };
    for (const svg of Array.from(container.querySelectorAll("svg")).filter((x) => !x.parentElement || !x.parentElement.closest("svg"))) {
      let shift = 0;
      for (const sys of svg.querySelectorAll("g.system")) {
        if (shift) sys.setAttribute("transform", `translate(0 ${shift}) ${sys.getAttribute("transform") || ""}`.trim());
        const poems = Array.from(sys.querySelectorAll("g.dir.radif-poem")), syls = Array.from(sys.querySelectorAll("g.verse")).map(box).filter(Boolean);
        if (!poems.length || !syls.length) continue;
        const before = box(sys); if (!before) continue;
        const low = Math.max(...syls.map((b) => b.y + b.height));
        let bottom = before.y + before.height;
        for (const p of poems) {
          const b = box(p); if (!b) continue;
          const dy = low + b.height * 0.35 - b.y;
          if (dy <= 0) continue;
          p.setAttribute("transform", `translate(0 ${dy}) ${p.getAttribute("transform") || ""}`.trim());
          bottom = Math.max(bottom, b.y + b.height + dy);
        }
        shift += Math.max(0, bottom - (before.y + before.height));
      }
      if (!shift) continue;
      const inner = svg.querySelector("svg[viewBox]") || svg, vb = (inner.getAttribute("viewBox") || "").split(/\s+/).map(Number);
      if (vb.length === 4 && vb[3]) {
        const k = (vb[3] + shift) / vb[3];
        inner.setAttribute("viewBox", `${vb[0]} ${vb[1]} ${vb[2]} ${vb[3] + shift}`);
        for (const el of new Set([svg, inner])) { const h = el.getAttribute("height"); if (h && parseFloat(h)) el.setAttribute("height", h.replace(/^[\d.]+/, (n) => String(+n * k))); }
      }
    }
  }
  function spaceRows(container) {
    try { poemsBelowLyrics(container); } catch (e) { console.warn(e); }
    // a held stroke (Vohdani 1997's ……V), under the staff: dots from the first note of the passage, the stroke under the last
    for (const g of container.querySelectorAll('g[id^="sus-"]')) {
      const [s, e] = g.id.slice(4).split("--");
      const hd = (id) => { const n = container.querySelector(`g[id="${id}"]`); const h = n && n.querySelector(".notehead use, .notehead"); return h && h.getBBox(); };
      const a = hd(s), b = hd(e), text = g.querySelector("text");
      if (!a || !b || !text) continue;
      for (const r of g.querySelectorAll("rect")) r.remove();
      const fsEl = g.querySelector("tspan[font-size]");
      const fs = (fsEl && parseFloat(fsEl.getAttribute("font-size"))) || 720;
      const sp = fs / 4, y = +text.getAttribute("y") - sp * 0.45, x2 = b.x + b.width / 2;
      text.setAttribute("x", String(x2)); text.setAttribute("text-anchor", "middle");
      for (let x = a.x + a.width / 2; x < x2 - sp * 0.9; x += sp * 0.5) {
        const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.setAttribute("cx", String(x)); c.setAttribute("cy", String(y)); c.setAttribute("r", String(sp * 0.07));
        g.appendChild(c);
      }
    }
    for (const g of container.querySelectorAll('g[id^="auxrow-"]')) {
      Array.from(g.querySelectorAll("tspan.symbol")).forEach((t, i) => { if (i) t.setAttribute("dx", "60"); });
      // the whole row centred on its note
      const note = container.querySelector(`g[id="${g.id.split("_")[1]}"]`);
      const head = note && note.querySelector(".notehead use, .notehead"), text = g.querySelector("text");
      if (head && text) { const h = head.getBBox(); text.setAttribute("x", String(h.x + h.width / 2)); text.setAttribute("text-anchor", "middle"); }
    }
    // the accidentals over a trill (koron-flat, or the accidental of a trill with riz under it): drawn
    // like Verovio's own accidental over a trill: small, close together and centred over the note
    // (Verovio ignores the size on <symbol>, so it is set here on the rendered text)
    // a trill the display redrew as an ornam (and its riz under it): centred on the note like Verovio's trill
    for (const g of container.querySelectorAll('g[id^="ctr-"]')) {
      const note = container.querySelector(`g[id="${g.id.slice(4).split("--")[0]}"]`);
      const head = note && note.querySelector(".notehead use, .notehead"), text = g.querySelector("text");
      if (!head || !text) continue;
      const h = head.getBBox();
      text.setAttribute("x", String(h.x + h.width / 2));
      text.setAttribute("text-anchor", "middle");
    }
    // a trill on a string ([trill, s2]): the number just after the tr, on its baseline
    for (const g of container.querySelectorAll('g[id$="-fing-trs"]')) {
      const nid = g.id.slice(0, -9), text = g.querySelector("text");
      const tr = container.querySelector(`g[id="${nid}-tr"]`) || container.querySelector(`g[id^="ctr-${nid}--T"]`) || container.querySelector(`g[id^="auxrow-"][id$="_${nid}"]`);
      if (!text || !tr) continue;
      const b = tr.getBBox(); // the tr (with its accidental over it), its parts' transforms included
      if (!b.width) continue;
      for (const sp of text.querySelectorAll("tspan")) { sp.removeAttribute("x"); sp.removeAttribute("y"); }
      text.setAttribute("text-anchor", "start");
      text.setAttribute("x", String(b.x + b.width + 40));
      const tt = tr.querySelector("text"); // a sign drawn as text: its baseline (its box takes the font's whole height)
      text.setAttribute("y", tt && tt.getAttribute("y") ? tt.getAttribute("y") : String(b.y + b.height));
    }
    for (const g of container.querySelectorAll('g[id^="kb-"]')) {
      const noteId = g.id.slice(3).split("--")[0];
      const note = noteId && container.querySelector(`g[id="${noteId}"]`);
      const head = note && note.querySelector(".notehead use, .notehead");
      const text = g.querySelector("text");
      if (!head || !text) continue;
      const h = head.getBBox();
      text.setAttribute("x", String(h.x + h.width / 2));
      text.setAttribute("text-anchor", "middle");
      for (const t of g.querySelectorAll("tspan[font-size]")) {
        const fs = parseFloat(t.getAttribute("font-size")) || 0;
        if (fs) t.setAttribute("font-size", Math.round(fs * 0.6) + "px");
        if (fs && !g.dataset.lowered && /--hi/.test(g.id)) { text.setAttribute("y", String(parseFloat(text.getAttribute("y")) - fs * 0.1)); g.dataset.lowered = "1"; } // over a low sign (a wave): a little air
        if (fs && !g.dataset.lowered && !/--hi/.test(g.id)) { text.setAttribute("y", String(parseFloat(text.getAttribute("y")) + fs * 0.12)); g.dataset.lowered = "1"; } // a smaller sign hangs less low: close the gap
      }
      Array.from(g.querySelectorAll("tspan.symbol")).forEach((t, i) => { if (i) t.setAttribute("dx", "10"); });
    }
    placeSeqAccidentals(container);
  }

  // the accidentals of a sequence of eshāreh: each small and centred over its own sign, all at one height
  function placeSeqAccidentals(container) {
    const rows = {};
    for (const g of container.querySelectorAll('g[id^="kbs-"]')) {
      const [rid, i] = g.id.slice(4).split("--")[0].split("~");
      (rows[rid] = rows[rid] || []).push({ g, i: +i });
    }
    for (const [rid, list] of Object.entries(rows)) {
      const row = container.querySelector(`g[id="auxrow-${rid}"] text`);
      const syms = row ? row.querySelectorAll("tspan.symbol") : [];
      if (!row) continue;
      let y = -Infinity;
      for (const { g, i } of list) {
        const text = g.querySelector("text");
        if (!text) continue;
        let e;
        try { const ts = syms[i] && (syms[i].querySelector("tspan") || syms[i]); e = ts.getExtentOfChar(0); } catch (err) { continue; }
        text.setAttribute("x", String(e.x + e.width / 2)); text.setAttribute("text-anchor", "middle");
        let fs = 0;
        for (const t of g.querySelectorAll("tspan[font-size]")) { fs = parseFloat(t.getAttribute("font-size")) || 0; if (fs) t.setAttribute("font-size", Math.round(fs * 0.6) + "px"); }
        y = Math.max(y, parseFloat(text.getAttribute("y")) - fs * 0.1);
      }
      for (const { g } of list) { const t = g.querySelector("text"); if (t && isFinite(y)) t.setAttribute("y", String(y)); }
    }
  }

  // what Verovio is given: the MEI without the notes on unresolved glyphs (symName, symProp), which it does not read
  // and warns about on every drawing; the MEI written out keeps them
  const forVerovio = (mei) => String(mei).replace(/<symName>[\s\S]*?<\/symName>|<symProp>[\s\S]*?<\/symProp>/g, "");
  // Verovio 6.2 numbers the measure repeats whatever @num.visible says (2, 3… over a run of ./., a 2 over <mRpt2>);
  // the books print the sign alone. Only inside the sign's own group, so no other digit goes.
  // .////. (<multiRpt num="4">): SMuFL's four-bar sign (repeat4Bars, Leipzig's), not Verovio's two-bar sign with a 4
  const REPEAT4 = 'M1234 242l-362 -484h-146l362 484h146zM992 242l-362 -484h-146l362 484h146zM750 242l-362 -484h-146l362 484h146zM508 242l-362 -484h-146l362 484h146zM52 118c0 13 4 25 13 34s19 14 32 15c14 0 26 -4 35 -12s14 -19 15 -33c0 -13 -4 -25 -13 -34s-19 -14 -32 -15 c-14 0 -26 4 -35 12s-14 19 -15 33zM1087 -121c0 13 4 25 13 34s19 14 32 15c14 0 26 -4 35 -12s14 -19 15 -33c0 -13 -4 -25 -13 -34s-19 -14 -32 -15c-14 0 -26 4 -35 12s-14 19 -15 33z';
  const fourBars = (svg) => {
    if (!/class="multiRpt/.test(svg)) return svg;
    let sfx = null;
    svg = svg.replace(/(<g\b[^>]*class="multiRpt\b[^"]*"[^>]*>)((?:(?!<\/g>)[\s\S])*?)<\/g>/g, (m, open, body) => {
      body = body.replace(/<use\b[^>]*#E08[0-9A-F]-[^>]*>(?:<\/use>)?/g, "").replace(/<path\b[^>]*\/>/g, "")
        .replace(/xlink:href="#E501-([\w-]+)" transform="translate\(([\d.-]+), ([\d.-]+)\) scale\(([\d.]+), ([\d.]+)\)"/,
          (u, x, tx, ty, sx, sy) => { sfx = x; return `xlink:href="#E502-${x}" transform="translate(${(+tx - (1234 - 750) / 2 * +sx).toFixed(0)}, ${ty}) scale(${sx}, ${sy})"`; });
      return open + body + "</g>";
    });
    if (sfx && !svg.includes(`id="E502-${sfx}"`)) svg = svg.replace(new RegExp(`(<g id="E501-${sfx}">)`), `<g id="E502-${sfx}"><path transform="scale(1,-1)" d="${REPEAT4}" /></g>$1`);
    return svg;
  };
  // a book's I8 / II8 (<octave type="radif-pass1|2">): the I or II before the 8, as printed
  const passMarks = (svg) => !/radif-pass\d/.test(svg) ? svg : svg.replace(/(<g\b[^>]*class="octave[^"]*radif-pass(\d)[^"]*"[^>]*>\s*)(<use\b[^>]*transform="translate\(([\d.-]+), ([\d.-]+)\) scale\(([\d.]+), [\d.]+\)"[^>]*>)/g,
    (m, open, n, use, x, y, sc) => `${open}<text x="${(+x - 40 * +sc).toFixed(0)}" y="${y}" font-family="Times, 'Times New Roman', serif" font-size="${(500 * +sc).toFixed(0)}px" text-anchor="end">${n === "2" ? "II" : "I"}</text>${use}`);
  // [scoop wavy] (<artic artic="scoop" type="radif-wavy">): placed by Verovio as the scoop it is, beside the head, then drawn
  // with our fonts' wavy slide (radifScoopMowj, U+F600: its outline here, as Verovio puts only the glyphs it uses in the SVG)
  const WAVY = 'M1 0 35 1 34 11V28L35 35L36 41L38 47L39 48H40L43 49H52L59 48L67 47L76 45L85 42L95 40L105 37L114 35L124 34H134L143 35L153 38L161 43L168 51L173 59L176 68L178 78L179 88V117L178 127V144L179 151L180 157L182 163L183 164H184L187 165H196L203 164L211 163L220 161L229 158L239 156L249 153L258 151L268 150H278L287 151L297 154L305 159L312 167L317 175L320 184L322 194L323 204V233L322 243V260L323 267L324 273L326 279L327 280H328L331 281H340L347 280L355 279L364 277L373 274L382 307L372 310L363 312L353 314L343 315H334L324 314L315 311L306 306L299 299L294 290L291 281L289 271L288 262V242L289 232V205L288 198L287 193L286 189L285 187L283 185L280 184H271L264 185L256 187L238 191L228 194L219 196L209 198L199 199H190L180 198L171 195L162 190L155 183L150 174L147 165L145 155L144 146V126L145 116V89L144 82L143 77L142 73L141 71L139 69L136 68H127L120 69L112 71L94 75L84 78L75 80L65 82L55 83H46L36 82L27 79L18 74L11 67L6 58L3 49L1 39L0 30V10Z';
  const wavyScoops = (svg) => {
    if (!/class="artic[^"]*radif-wavy/.test(svg)) return svg;
    let sfx = null;
    svg = svg.replace(/(<g\b[^>]*class="artic[^"]*radif-wavy[^"]*"[^>]*>(?:(?!<\/g>)[\s\S])*?)#E5D0-([\w-]+)/g, (m, pre, x) => { sfx = x; return `${pre}#F600-${x}`; });
    if (sfx && !svg.includes(`id="F600-${sfx}"`)) svg = svg.replace(new RegExp(`(<g id="E5D0-${sfx}">)`), `<g id="F600-${sfx}"><path transform="scale(1,-1)" d="${WAVY}" /></g>$1`);
    return svg;
  };
  // a ./. inside the line (<beatRpt type="radif-simile">): SMuFL's repeat1Bar (Leipzig's) for Verovio's plain slash
  const REPEAT1 = 'M508 242l-362 -484h-146l362 484h146zM52 118c0 13 4 25 13 34s19 14 32 15c14 0 26 -4 35 -12s14 -19 15 -33c0 -13 -4 -25 -13 -34s-19 -14 -32 -15c-14 0 -26 4 -35 12s-14 19 -15 33zM361 -121c0 13 4 25 13 34s19 14 32 15c14 0 26 -4 35 -12s14 -19 15 -33 c0 -13 -4 -25 -13 -34s-19 -14 -32 -15c-14 0 -26 4 -35 12s-14 19 -15 33z';
  const inlineSimile = (svg) => {
    if (!/class="beatRpt radif-simile/.test(svg)) return svg;
    let sfx = null;
    svg = svg.replace(/(<g\b[^>]*class="beatRpt radif-simile[^"]*"[^>]*>(?:(?!<\/g>)[\s\S])*?)xlink:href="#E50[0-9A-F]-([\w-]+)"/g, (m, head, x) => { sfx = x; return `${head}xlink:href="#E500-${x}"`; });
    if (sfx && !svg.includes(`id="E500-${sfx}"`)) svg = svg.replace(/(<defs>)/, `$1<g id="E500-${sfx}"><path transform="scale(1,-1)" d="${REPEAT1}" /></g>`);
    return svg;
  };
  // a ghost note's head (<note type="radif-ghost">) at half its size, kept against its stem like the book's dot
  const ghostHeads = (svg) => {
    if (!/class="note[^"]*radif-ghost/.test(svg)) return svg;
    return svg.replace(/(<g\b[^>]*class="note[^"]*radif-ghost[^"]*"[^>]*>)([\s\S]*?)(<\/g>\s*<\/g>|<g\b[^>]*class="(?:note|chord|rest|beam)\b)/g, (all, open, body, tail) => {
      const st = body.match(/class="stem"[^>]*>\s*<path d="M(-?[\d.]+) /);
      body = body.replace(/(<g class="notehead">\s*<use\b[^>]*transform="translate\()(-?[\d.]+), (-?[\d.]+)\) scale\(([\d.]+), ([\d.]+)\)/, (u, pre, x, y, sx, sy) => {
        const k = 0.5, w = 295 * +sx, nx = st && +st[1] > +x + w / 2 ? +x + w * (1 - k) : +x;  // stem on the right: keep the right edge
        return `${pre}${nx.toFixed(0)}, ${y}) scale(${(+sx * k).toFixed(3)}, ${(+sy * k).toFixed(3)})`;
      });
      return open + body + tail;
    });
  };
  const fixSVG = (svg) => ghostHeads(inlineSimile(wavyScoops(passMarks(fourBars(svg)))))
    .replace(/<g class="mRptNum">(?:(?!<\/g>)[\s\S])*<\/g>/g, "")
    .replace(/(<g\b[^>]*class="mRpt2\b[^"]*"[^>]*>(?:(?!<\/g>)[\s\S])*?)<use\b[^>]*#E08[0-9A-F]-[^>]*>(?:<\/use>)?/g, "$1");
  return { fixSVG, convert, toAlign, fromAlign, splitAlign, ALIGN_KEYS, display, frameRepeats, forVerovio, drawStrings, drawUnpluckedFeet, fixPersian, placeBreaths, spaceRows, SIGNS, PARAMS, NESTED_CS };
});

// ------------------------------------------------------------------ command line
if (typeof module === "object" && require.main === module) {
  const fs = require("fs");
  const file = process.argv[2];
  if (!file) { console.error("usage: node radiftext.js page.rt > page.mei"); process.exit(2); }
  const alignFile = file.replace(/\.rt$/, ".align.json");
  const align = fs.existsSync(alignFile) ? JSON.parse(fs.readFileSync(alignFile, "utf8")) : null;
  const r = module.exports.convert(fs.readFileSync(file, "utf8"), { align });
  for (const w of r.warnings) console.error(`${file}:${w.line}:${w.col}: warning: ${w.msg}`);
  for (const e of r.errors) console.error(`${file}:${e.line}:${e.col}: error: ${e.msg}`);
  process.stdout.write(r.mei);
  process.exit(r.errors.length ? 1 : 0);
}
