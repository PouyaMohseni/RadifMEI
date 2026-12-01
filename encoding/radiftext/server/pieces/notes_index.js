// The notes of pieces, without their text: for each piece (a JSON list of RadifText strings on stdin) a list of
// [letter, accidental, octave, dur, dots, grace, page, system, bar] (system: the printed line on its page, from 1; bar:
// the measure's n), or null when the text does not convert. What search and compare get of a piece one may not open.
const path = require("path"), fs = require("fs");
const RT = require(process.env.RADIFTEXT || [path.join(__dirname, "../radiftext.js"), path.join(__dirname, "../../radiftext.js")].find((p) => fs.existsSync(p)));
const ACC = { f: "flat", s: "sharp", n: "natural", koron: "koron", sori: "sori", ff: "double-flat", ss: "double-sharp", x: "double-sharp" };
const attr = (tag, k) => { const m = tag.match(new RegExp("\\s" + k.replace(".", "\\.") + '="([^"]*)"')); return m ? m[1] : ""; };

function index(rt) {
  let r;
  try { r = RT.convert(rt); } catch (e) { return null; }
  if (!r.mei || (r.errors || []).length) return null;
  // each line of the text: its page and its system on that page
  const lines = rt.split(/\r?\n/), where = [];
  let inHead = true, page = (rt.match(/^page:\s*(\S+)/m) || [])[1] || "", sys = 0;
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
    if (!l.startsWith("+")) sys += 1; // a grand staff's lower staff (+) is the same system as the line above
    where.push([page, sys]);
  }
  const lineOf = new Map(Object.entries(r.positions).map(([id, p]) => [id, p.line]));
  const out = [];
  let bar = "", second = false, lower = false;
  // the melody: a bar's second voice (& in the text, layer 2) is left out, and a grand staff's lower staff (staff 2)
  const re = /<measure\b[^>]*>|<staff\b[^>]*>|<layer\b[^>]*>|<note\b[^>]*?\/?>(?:\s*<accid\b[^>]*\/>)?/g;
  for (const m of r.mei.matchAll(re)) {
    const tag = m[0];
    if (tag.startsWith("<measure")) { bar = attr(tag, "n"); continue; }
    if (tag.startsWith("<staff")) { lower = attr(tag, "n") !== "1"; continue; }
    if (lower) continue;
    if (tag.startsWith("<layer")) { second = attr(tag, "n") !== "1"; continue; }
    if (second) continue;
    const id = attr(tag, "xml:id"), ln = lineOf.get(id);
    if (!ln) continue;
    const w = where[ln - 1] || ["", 0];
    const acc = attr(tag, "accid") || attr(tag, "accid.ges") || ((tag.match(/<accid\b[^>]*\saccid(?:\.ges)?="([^"]*)"/) || [])[1] || "");
    out.push([attr(tag, "pname").toUpperCase(), ACC[acc] || "", +attr(tag, "oct"), +attr(tag, "dur") || 0, +attr(tag, "dots") || 0,
      attr(tag, "grace") ? 1 : 0, w[0], w[1], bar]);
  }
  return out;
}

let s = "";
process.stdin.on("data", (d) => (s += d));
process.stdin.on("end", () => process.stdout.write(JSON.stringify(JSON.parse(s).map(index))));
