// Writes examples/ornaments-as-played.rt: each sign as a book writes it, a rest, then the notes the
// player actually plays for it (perform.js with gestures.json, default readings, at ♩ = 83), quantized
// to sixty-fourths. Plucked notes carry their stroke and a dynamic for their weight; notes the left
// hand sounds without a stroke are written unplucked.
//
//   npm i @xmldom/xmldom   (once, anywhere on NODE_PATH)
//   node tools/ornament_sheet.js > examples/ornaments-as-played.rt
const path = require("path");
const fs = require("fs");
const { DOMParser, XMLSerializer } = require("@xmldom/xmldom");
global.DOMParser = DOMParser; global.XMLSerializer = XMLSerializer;
const proto = new DOMParser().parseFromString("<a/>", "text/xml").documentElement.constructor.prototype;
if (!("children" in proto)) Object.defineProperty(proto, "children", { get() { return Array.from(this.childNodes).filter((n) => n.nodeType === 1); } });
Math.random = () => 0.5; // riz has a little human unevenness; the sheet shows its average

const HERE = path.join(__dirname, "..");
const RT = require(path.join(HERE, "radiftext.js"));
const P = require(path.join(HERE, "perform.js"));
const G = JSON.parse(fs.readFileSync(path.join(HERE, "..", "gestures.json"), "utf8"));
const BPM = 83, beatSec = 60 / BPM; // at ♩ = 83 a 90 ms riz stroke is a thirty-second

// [written, label, books] — single signs, and the combinations the books print (symbol_convention in the dataset)
const SECTIONS = [
  ["Strokes", [
    ["A4/4 [rast]", "rast", "Vaziri, During, Talai"],
    ["A4/4 [chap]", "chap", "Vaziri, Hedayat, During, Talai"],
    ["A4/4 [unplucked]", "unplucked", "Hedayat"],
  ]],
  ["Riz and dorrab", [
    ["A4/4 [riz]", "riz", "Vaziri, Hedayat, During, Talai"],
    ["A4/4 [riz, chap]", "riz, chap", "grammar"],
    ["A4/4 [rast, riz]", "rast, riz", "Hedayat, Mehrani, Fereydouni"],
    ["A4/4 [riz short]", "riz short", "Hedayat"],
    ["A4/4 [riz long]", "riz long", "During"],
    ["A4/4 [dorrab]", "dorrab", "During, Talai"],
    ["A4/8 [dorrab]", "dorrab", "During, Talai"],
    ["A4/16 [dorrab]", "dorrab", "During, Talai"],
    ["A4/4 [dorrab inverted]", "dorrab inverted", "grammar"],
  ]],
  ["Trills", [
    ["A4/4 [trill]", "trill", "Vaziri, Hedayat, During, Massoudieh"],
    ["A4/4 [trill koron]", "trill koron", "grammar"],
    ["A4/4 [trill sori]", "trill sori", "grammar"],
    ["A4/4 [trill flat]", "trill flat", "grammar"],
    ["A4/4 [trill koron-flat]", "trill koron-flat", "grammar"],
    ["A4/4 [trill third]", "trill third", "grammar"],
    ["A4/4 [trill fourth]", "trill fourth", "grammar"],
    ["A4/4 [trill single-string]", "trill single-string", "grammar"],
    ["A4/4 [trill flat single-string]", "trill flat single-string", "Vaziri"],
    ["A4/4 [trill riz]", "trill riz", "During"],
    ["A4/4 [trill flat single-string riz]", "trill flat single-string riz", "Vaziri"],
  ]],
  ["Eshāreh", [
    ["A4/4 [tekiyeh]", "tekiyeh", "Vaziri, During, Talai"],
    ["A4/8 [tekiyeh]", "tekiyeh", "Vaziri, During, Talai"],
    ["A4/4 [tekiyeh koron]", "tekiyeh koron", "grammar"],
    ["A4/4 [tekiyeh sori]", "tekiyeh sori", "grammar"],
    ["A4/4 [tekiyeh flat]", "tekiyeh flat", "grammar"],
    ["A4/4 [tekiyeh koron-flat]", "tekiyeh koron-flat", "grammar"],
    ["A4/4 [tekiyeh, rast, riz]", "tekiyeh, rast, riz", "Hedayat"],
    ["A4/8 [tekiyeh, chap]", "tekiyeh, chap", "Talai"],
    ["A4/4 [payin]", "payin", "Talai"],
    ["A4/8 [payin]", "payin", "Talai"],
    ["A4/4 [payin koron]", "payin koron", "grammar"],
    ["A4/4 [payin dorrab]", "payin dorrab", "Talai"],
    ["A4/4 [bala-payin]", "bala-payin", "Hedayat, During, Talai"],
    ["A4/4 [payin-bala]", "payin-bala", "During, Talai"],
    ["A4/4 [zinat]", "zinat", "grammar"],
  ]],
  ["Vibrato", [
    ["A4/4 [naleh]", "naleh", "Vaziri, Hedayat, Massoudieh"],
    ["A4/4 [malesh]", "malesh", "Vaziri, Hedayat, Massoudieh"],
    ["A4/4 [vibrato]", "vibrato", "grammar"],
  ]],
];

const DUR = { 1: "64", 2: "32", 3: "32.", 4: "16", 6: "16.", 7: "16..", 8: "8", 12: "8.", 14: "8..", 16: "4", 24: "4.", 28: "4..", 32: "2", 48: "2.", 56: "2..", 64: "1" };
const SIZES = Object.keys(DUR).map(Number).sort((a, b) => b - a);
// a length in sixty-fourths as note values, tied where one value does not hold it
const pieces = (u) => { const out = []; while (u > 0) { const s = SIZES.find((x) => x <= u); out.push(s); u -= s; } return out; };
const ACC = { null: "", undefined: "", f: "b", s: "#", n: "n", koron: "k", sori: "s", kf: "b", k: "k" };
const pitch = (e) => e.pname.toUpperCase() + (ACC[e.accid] ?? "") + e.oct;
const STROKE_VEL = { rast: G.strokes["st.rast"].velocity, chap: G.strokes["st.chap"].velocity };
const DYN = Object.entries(G.western.dynam).filter(([k]) => ["pp", "p", "mp", "mf", "f", "ff"].includes(k));
const dynOf = (level) => DYN.reduce((b, d) => (Math.abs(d[1] - level) < Math.abs(b[1] - level) ? d : b))[0];

function realization(written) {
  const r = RT.convert("time: 4/4\n" + written);
  if (r.errors && r.errors.length) throw new Error(written + ": " + JSON.stringify(r.errors));
  const R = P.perform(r.mei || r, G, { bpm: BPM });
  const ev = R.events.filter((e) => !e.damp).sort((a, b) => a.t - b.t);
  const t0 = ev[0].t, g = (sec) => Math.round((sec - t0) / beatSec * 16);
  const total = g(ev[ev.length - 1].t + ev[ev.length - 1].dur);
  // onsets rounded to the sixty-fourth, so the errors do not add up; every note keeps at least a sixty-fourth
  const on = []; ev.forEach((e, i) => on.push(Math.max(g(e.t), i ? on[i - 1] + 1 : 0)));
  const u = on.map((o, i) => (i < on.length - 1 ? on[i + 1] : total) - o);
  return { ev, u, total, vib: ev.find((e) => e.vib) };
}

let level = "mf";
function line([written, label, books]) {
  const { ev, u, total, vib } = realization(written);
  const wsign = written.match(/\[(.*)\]/)[1];
  const wnote = written.split(" ")[0];
  const wu = { "/4": 16, "/8": 8, "/16": 4 }[wnote.slice(wnote.indexOf("/"))];
  const pad = (n) => pieces(n).map((x) => "r/" + DUR[x]).join(" ");
  const dyn0 = level !== "mf" ? ", mf" : ""; level = "mf";
  const out = [`${wnote} [${wsign}${dyn0}] "${label}"`, pad(64 - wu), "|"];
  const notes = [];
  let kfShown = false;
  ev.forEach((e, i) => {
    const plucked = e.pluck !== false && e.stroke !== "none";
    const signs = [];
    if (plucked) {
      signs.push(e.stroke === "chap" ? "chap" : "rast");
      const d = dynOf(e.vel / STROKE_VEL.rast); // the weight against an mf rast, chap's lighter weight included
      if (d !== level) { signs.push(d); level = d; }
    } else signs.push("unplucked");
    const ps = pieces(u[i]);
    ps.forEach((x, j) => {
      let s = (j ? "" : "") + pitch(e) + "/" + DUR[x] + (j < ps.length - 1 ? "-" : "");
      if (j === 0) s += ` [${signs.join(", ")}]`;
      if (j === 0 && e.accid === "kf" && !kfShown) { s += ' "koron-flat"'; kfShown = true; }
      if (j === 0 && vib) s += ` "±${vib.vib.depth}¢ ${vib.vib.rate}/s"`;
      notes.push({ s, short: x < 16 });
    });
  });
  // beam runs of notes shorter than a quarter
  let buf = [];
  const flush = () => { if (buf.length > 1) out.push("{" + buf.join(" ") + "}"); else if (buf.length) out.push(buf[0]); buf = []; };
  for (const n of notes) { if (n.short) buf.push(n.s); else { flush(); out.push(n.s); } }
  flush();
  if (64 - total > 0) out.push(pad(64 - total));
  out.push("||");
  return `% ${label} — books: ${books}\n${out.join(" ")}`;
}

const head = [
  "% Generated by tools/ornament_sheet.js from perform.js and gestures.json. Do not edit by hand.",
  "% Each line: the sign as written, rests, then what the player plays for it (default gestures, ♩ = 83,",
  "% rounded to sixty-fourths). Dynamics give each stroke's weight against an mf rast; played back, a chap",
  "% here sounds a little lighter than in the gesture, since the chap sign lightens it again.",
  "% Notes the left hand sounds without a stroke (hammered or pulled) are written unplucked (slash heads).",
  "% Single signs, and the combinations the books print (Vaziri, Hedayat, During, Talai, Massoudieh).",
  "title: Ornaments as played",
  "heading: Each sign as written, then as the player plays it (♩ = 83)",
  "time: 4/4",
  "lyrics: en",
  "",
];
const body = SECTIONS.map(([name, items]) => `% —— ${name} ——\n` + items.map(line).join("\n")).join("\n\n");
process.stdout.write(head.join("\n") + "\n" + body + "\n");
