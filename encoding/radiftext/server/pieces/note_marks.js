// What a piece's MEI marks on each note: its signs by name (riz, tekiyeh, rast ... for the radif's taxonomy, staccato,
// trill, glissando ... for common notation), its sung syllable and the line of a poem printed from it. For
// notes_index.js (the notes of a piece one may not open, which search reads) and research_index.js.
//   marks(mei, SIGNS) -> Map(note id -> {signs: [name, ...], syl: "pā" ("pā-": the word goes on), poem: "…"})
const ARTIC = { acc: "accent", stacc: "staccato", stacciss: "staccatissimo", ten: "tenuto", marc: "marcato", dnbow: "down-bow",
  upbow: "up-bow", lhpizz: "pizz-left", snap: "snap", spicc: "spiccato", ten_stacc: "tenuto-staccato" };
const CTL = { gliss: "glissando", arpeg: "arpeggio", breath: "breath", caesura: "caesura", fermata: "fermata", turn: "turn",
  trill: "trill", mordent: "mordent", ornam: "ornament" };
const attr = (tag, k) => { const m = tag.match(new RegExp("\\s" + k.replace(".", "\\.") + '="([^"]*)"')); return m ? m[1] : ""; };
const unesc = (t) => t.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, "&");

function marks(mei, SIGNS) {
  const HEAD = {};
  for (const [name, s] of Object.entries(SIGNS || {})) if (s && s.head && !(s.head in HEAD)) HEAD[s.head] = name;
  const radif = (cls) => { const out = [];
    for (const tok of (cls || "").split(/\s+/)) { const name = HEAD[tok.replace(/^#/, "")]; if (name && !out.includes(name)) out.push(name); }
    return out; };
  const M = new Map(), at = (id) => { if (!M.has(id)) M.set(id, { signs: [], syl: "", poem: "" }); return M.get(id); };
  const add = (id, names) => { const x = at(id); for (const n of names) if (n && !x.signs.includes(n)) x.signs.push(n); };
  // a tremolo's class (riz written as a tremolo) on the notes inside it
  for (const t of mei.matchAll(/<([bf]Trem)\b([^>]*)>([\s\S]*?)<\/\1>/g)) {
    const rs = radif(attr("<x" + t[2] + ">", "class"));
    if (rs.length) for (const n of t[3].matchAll(/<note\b[^>]*\sxml:id="([^"]*)"/g)) add(n[1], rs);
  }
  for (const n of mei.matchAll(/<note\b([^>]*?)(?:\/>|>([\s\S]*?)<\/note>)/g)) {
    const tag = "<note" + n[1] + ">", id = attr(tag, "xml:id"), body = n[2] || "";
    if (!id) continue;
    add(id, radif(attr(tag, "class")));
    for (const a of body.matchAll(/<artic\b[^>]*>/g)) {
      const rs = radif(attr(a[0], "class"));
      add(id, rs.length ? rs : attr(a[0], "artic").split(/\s+/).filter(Boolean).map((x) => ARTIC[x] || x));
    }
    const v = body.match(/<verse\b[^>]*\sn="1"[^>]*>\s*<syl\b([^>]*)>([^<]*)<\/syl>/);
    if (v) { const t = unesc(v[2]).replace(/⁠/g, "").trim(), wp = attr("<syl" + v[1] + ">", "wordpos");
      if (t) at(id).syl = t + (wp === "i" || wp === "m" ? "-" : ""); }
  }
  for (const c of mei.matchAll(/<(ornam|trill|mordent|turn|fermata|dynam|gliss|arpeg|breath|caesura|dir)\b([^>]*?)(?:\/>|>([\s\S]*?)<\/\1>)/g)) {
    const [, el, attrs, body] = c, tag = "<" + el + attrs + ">", id = attr(tag, "startid").replace(/^#/, "");
    if (!id) continue;
    if (el === "dir") { if (attr(tag, "type") === "radif-poem") at(id).poem = unesc((body || "").replace(/<[^>]*>/g, "")).trim(); continue; }
    const rs = radif(attr(tag, "class"));
    if (rs.length) { add(id, rs); continue; }
    if ((attr(tag, "altsym") || (body || "").match(/altsym="([^"]*)"/)?.[1] || "").replace(/^#/, "").startsWith("unc.")) continue;
    if (el === "dynam") { add(id, [(body || "").replace(/<[^>]*>/g, "").trim() || "dynamic"]); continue; }
    add(id, [CTL[el] || el]);
  }
  for (const s of mei.matchAll(/<slur\b[^>]*\sstartid="#([^"]*)"/g)) add(s[1], ["slur"]);
  return M;
}

module.exports = { marks };
