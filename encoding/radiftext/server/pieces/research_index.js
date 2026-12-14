// The notes of pieces with their signs, for the research API (research.py): what is computed from a piece on the
// server; none of it leaves the server as it is, only counts and shares made from it. For each RadifText on stdin (a
// JSON list) one object, or null when the text does not convert:
//   {notes: [[q, letter, accidental, octave, beats, grace, page, system, bar, [sign, ...], syllable, poem], ...], systems, timed}
// syllable: the sung one ("pā-" when its word goes on, "" none); poem: a line of the poem printed from this note ("" none)
// q: the pitch in quarter tones (24 to the octave, C0 = 0); beats: the written length in quarters (tuplets counted),
// 0 for a grace note; a sign is "radif:<name>" for a sign of the radif taxonomy (its RadifText name: riz, tekiyeh,
// rast, naleh, f2 ...), "western:<name>" for a mark of common notation (staccato, accent, fermata, mf ...), or
// "unexplained:<book>.<id>" for a book's sign no source explains.
// The melody only, as notes_index.js: the first staff's first layer.
const path = require("path"), fs = require("fs");
const { marks } = require("./note_marks.js");
const RT = require(process.env.RADIFTEXT || [path.join(__dirname, "../radiftext.js"), path.join(__dirname, "../../radiftext.js")].find((p) => fs.existsSync(p)));

const STEP = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
const ACC_Q = { f: -2, s: 2, n: 0, koron: -1, sori: 1, ff: -4, ss: 4, x: 4, "": 0 };
const ACC_NAME = { f: "flat", s: "sharp", n: "natural", koron: "koron", sori: "sori", ff: "double-flat", ss: "double-sharp", x: "double-sharp" };
// the taxonomy's heads (st.rast, cs.riz, aux.type1 ...) to their RadifText names
const HEAD = {};
for (const [name, s] of Object.entries(RT.SIGNS || {})) if (s && s.head && !(s.head in HEAD)) HEAD[s.head] = name;
// MEI's own articulations to the names RadifText gives them
const ARTIC = { acc: "accent", stacc: "staccato", stacciss: "staccatissimo", ten: "tenuto", marc: "marcato", dnbow: "down-bow",
  upbow: "up-bow", lhpizz: "pizz-left", snap: "snap", spicc: "spiccato", ten_stacc: "tenuto-staccato" };
const attr = (tag, k) => { const m = tag.match(new RegExp("\\s" + k.replace(".", "\\.") + '="([^"]*)"')); return m ? m[1] : ""; };

// the radif signs a class names: the heads it points to (#cs.riz #cs.riz.long -> riz; settings are left out)
function radifSigns(cls) {
  const out = [];
  for (const tok of (cls || "").split(/\s+/)) {
    const t = tok.replace(/^#/, "");
    if (!t || t.startsWith("unc.")) continue;
    const name = HEAD[t];
    if (name && !out.includes("radif:" + name)) out.push("radif:" + name);
  }
  return out;
}

function index(rt) {
  let r;
  try { r = RT.convert(rt); } catch (e) { return null; }
  if (!r.mei || (r.errors || []).length) return null;
  const lines = rt.split(/\r?\n/), where = [];
  let inHead = true, page = (rt.match(/^page:\s*(\S+)/m) || [])[1] || "", sys = 0, systems = 0;
  const timed = /^time:\s*\S/m.test(rt);
  for (const raw of lines) {
    const l = raw.replace(/%.*/, "").trim();
    const kv = l.match(/^([a-z][a-z-]*)\s*:\s*(.*)$/i);
    if (kv && !/^[A-Ga-g][#bksn]?\d/.test(l)) {
      if (!inHead && kv[1].toLowerCase() === "page") { page = kv[2].trim(); sys = 0; }
      where.push(null);
      continue;
    }
    if (!l) { where.push(null); continue; }
    inHead = false;
    if (!l.startsWith("+")) { sys += 1; systems += 1; }
    where.push([page, sys]);
  }
  const lineOf = new Map(Object.entries(r.positions || {}).map(([id, p]) => [id, p.line]));
  const notes = [], byId = new Map();
  let bar = "", second = false, lower = false, cur = null;
  const tuplets = [];
  const ratio = () => tuplets.reduce((x, t) => x * t, 1);
  const tagRe = /<\/?([a-zA-Z]+)\b[^>]*?\/?>/g;
  let m;
  while ((m = tagRe.exec(r.mei))) {
    const tag = m[0], name = m[1], closing = tag.startsWith("</"), selfClose = tag.endsWith("/>");
    if (name === "measure" && !closing) { bar = attr(tag, "n"); continue; }
    if (name === "staff" && !closing) { lower = attr(tag, "n") !== "1"; continue; }
    if (name === "layer" && !closing) { second = attr(tag, "n") !== "1"; continue; }
    if (name === "tuplet") {
      if (closing) tuplets.pop();
      else if (!selfClose) { const num = +attr(tag, "num") || 1, base = +attr(tag, "numbase") || 1; tuplets.push(base / num); }
      continue;
    }
    if (name === "note") {
      if (closing) { cur = null; continue; }
      if (lower || second) { cur = null; continue; }
      const id = attr(tag, "xml:id"), ln = lineOf.get(id);
      const w = (ln && where[ln - 1]) || ["", 0];
      const L = attr(tag, "pname").toUpperCase(), oct = +attr(tag, "oct");
      const acc = attr(tag, "accid") || attr(tag, "accid.ges");
      const dur = +attr(tag, "dur") || 0, dots = +attr(tag, "dots") || 0, grace = attr(tag, "grace") ? 1 : 0;
      const beats = grace || !dur ? 0 : (4 / dur) * (2 - Math.pow(0.5, dots)) * ratio();
      const n = [0, L, acc, oct, +beats.toFixed(4), grace, w[0], w[1], bar, []];
      const signs = radifSigns(attr(tag, "class"));
      n[9].push(...signs);
      notes.push(n);
      if (id) byId.set(id, n);
      cur = selfClose ? null : n;
      continue;
    }
    if (cur && !closing) {
      if (name === "accid" && !cur[2]) cur[2] = attr(tag, "accid") || attr(tag, "accid.ges");
      if (name === "artic") {
        const rs = radifSigns(attr(tag, "class"));
        if (rs.length) cur[9].push(...rs);
        else for (const a of attr(tag, "artic").split(/\s+/).filter(Boolean)) cur[9].push("western:" + (ARTIC[a] || a));
      }
    }
  }
  // control events: on the note they start from
  const ctl = /<(ornam|trill|mordent|turn|fermata|dynam|gliss|arpeg|breath|caesura|dir|fing|octave)\b([^>]*?)(?:\/>|>([\s\S]*?)<\/\1>)/g;
  while ((m = ctl.exec(r.mei))) {
    const [, el, attrs, body] = m, tag = "<" + el + attrs + ">";
    const start = attr(tag, "startid").replace(/^#/, "");
    const n = byId.get(start);
    if (!n) continue;
    const rs = radifSigns(attr(tag, "class"));
    if (rs.length) { for (const s of rs) if (!n[9].includes(s)) n[9].push(s); continue; }
    const unc = (attr(tag, "altsym") || (body || "").match(/altsym="([^"]*)"/)?.[1] || "").replace(/^#/, "");
    if (unc.startsWith("unc.")) { n[9].push("unexplained:" + unc.slice(4)); continue; } // a book's sign no source explains
    if (el === "dir" || el === "fing" || el === "octave") continue; // titles, tempo words, unexplained signs, 8va lines
    if (el === "dynam") { const t = (body || "").replace(/<[^>]*>/g, "").trim(); n[9].push("western:" + (t || "dynamic")); continue; }
    const names = { gliss: "glissando", arpeg: "arpeggio", breath: "breath", caesura: "caesura", fermata: "fermata", turn: "turn",
      trill: "trill", mordent: "mordent", ornam: "ornament" };
    n[9].push("western:" + (names[el] || el));
  }
  const mk = marks(r.mei, RT.SIGNS);
  for (const [id, n] of byId) { const k = mk.get(id); n.push(k ? k.syl : "", k ? k.poem : ""); }
  for (const n of notes) {
    if (n.length < 12) n.push("", "");
    n[0] = (n[3] * 12 + (STEP[n[1]] ?? 0)) * 2 + (ACC_Q[n[2]] ?? 0);
    n[2] = ACC_NAME[n[2]] || "";
  }
  return { notes, systems, timed };
}

let s = "";
process.stdin.on("data", (d) => (s += d));
process.stdin.on("end", () => process.stdout.write(JSON.stringify(JSON.parse(s).map(index))));
