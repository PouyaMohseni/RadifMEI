/* RadifMusicXML: a radif MEI (as radiftext.js writes it) as MusicXML 4.0, for music21, MuseScore, Finale, Sibelius,
   Dorico and every program that reads MusicXML.

   toMusicXML(mei, opts)   the MusicXML text. opts.signs: radiftext.js's SIGNS (each sign's name from its class).

   koron and sori stay themselves: <alter> -0.5 / +0.5 with MusicXML's own <accidental>koron</accidental> and
   <accidental>sori</accidental>; the key signature is written note by note (a non-traditional key), at the octaves the
   book prints. A sign with a MusicXML equivalent becomes it (trill, mordent, fermata, staccato, accent, fingering,
   glissando, tremolo …); every other radif sign is an <other-technical> carrying its name (music21 keeps that name
   as the mark's displayText; it drops an <other-ornament>'s)
   (tekiyeh, dorrab, chap, riz …), so nothing is dropped. A grand staff (clef: G F) is one part on two staves. Repeat
   boxes are brackets with their count; free meter is <senza-misura/>; barlines and endings as printed.

   Command line:  node musicxml.js piece.rt > piece.musicxml   (or a .mei)
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.RadifMusicXML = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // ------------------------------------------------------------------ a small XML reader (the MEI is ours: well formed)
  const ENT = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };
  const unent = (s) => s.replace(/&(#x[0-9a-f]+|#\d+|\w+);/gi, (m, e) => e[0] === "#" ? String.fromCodePoint(e[1] === "x" || e[1] === "X" ? parseInt(e.slice(2), 16) : +e.slice(1)) : ENT[e] || m);
  function parse(xml) {
    const rootEl = { n: "#root", a: {}, c: [], t: "" };
    const stack = [rootEl];
    const re = /<!--[\s\S]*?-->|<\?[\s\S]*?\?>|<!\[CDATA\[([\s\S]*?)\]\]>|<(\/?)([\w:.-]+)((?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|'[^']*'))*)\s*(\/?)>|([^<]+)/g;
    let m;
    while ((m = re.exec(xml))) {
      const top = stack[stack.length - 1];
      if (m[1] != null) { top.c.push({ n: "#text", t: m[1] }); continue; }
      if (m[6] != null) { if (m[6].trim() || top.c.length) top.c.push({ n: "#text", t: unent(m[6]) }); continue; }
      if (!m[3]) continue;
      if (m[2]) { stack.pop(); continue; }
      const el = { n: m[3].replace(/^mei:/, ""), a: {}, c: [], p: top };
      m[4].replace(/([\w:.-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g, (x, k, v1, v2) => { el.a[k] = unent(v1 != null ? v1 : v2); });
      top.c.push(el);
      if (!m[5]) stack.push(el);
    }
    return rootEl;
  }
  const kids = (el, name) => el.c.filter((c) => c.n === name);
  const kid = (el, name) => el.c.find((c) => c.n === name);
  const text = (el) => (el.n === "#text" ? el.t : el.c.map(text).join(""));
  function find(el, name, out) { out = out || []; for (const c of el.c || []) { if (c.n === name) out.push(c); if (c.c) find(c, name, out); } return out; }
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const toks = (el) => (el.a.class || "").split(/\s+/).filter(Boolean).map((t) => t.replace(/^#/, ""));

  // ------------------------------------------------------------------ pitch and time
  const ALTER = { s: 1, f: -1, ss: 2, x: 2, ff: -2, n: 0, koron: -0.5, sori: 0.5, kf: -1.5, sf: -0.5 };
  const ACCIDENTAL = { s: "sharp", f: "flat", ss: "double-sharp", x: "double-sharp", ff: "flat-flat", n: "natural", koron: "koron", sori: "sori", kf: "koron", sf: "sori" };
  const TYPE = { long: "long", breve: "breve", 1: "whole", 2: "half", 4: "quarter", 8: "eighth", 16: "16th", 32: "32nd", 64: "64th", 128: "128th", 256: "256th" };
  const DIV = 3840; // divisions of a quarter note: every dotted value down to the 256th, triplets, quintuplets, sextuplets
  const durOf = (d, dots, ratio) => {
    let v = d === "long" ? 16 : d === "breve" ? 8 : 4 / (+d || 4), add = v;
    for (let i = 0; i < (+dots || 0); i++) { add /= 2; v += add; }
    return Math.round(v * DIV * ratio);
  };

  function toMusicXML(mei, opts) {
    opts = opts || {};
    const doc = parse(mei);
    const music = find(doc, "music")[0];
    if (!music) throw new Error("not an MEI file: no <music>");
    // a sign's name from its class (the reverse of radiftext.js's SIGNS: aux.type1 → tekiyeh)
    const NAME = {};
    for (const [name, S] of Object.entries(opts.signs || {})) if (S && S.head && !NAME[S.head]) NAME[S.head] = name;
    const signNames = (el) => toks(el).map((t) => NAME[t] || null).filter(Boolean);

    const title = text(find(doc, "titleStmt")[0] ? kid(find(doc, "titleStmt")[0], "title") || { n: "#text", t: "" } : { n: "#text", t: "" }).trim();
    const score = find(music, "score")[0];
    const sd0 = kid(score, "scoreDef");
    const defs = find(sd0, "staffDef");
    const nStaves = Math.max(1, defs.length);
    const grp = find(sd0, "staffGrp")[0] || { a: {} };
    const instrument = (grp.a.label || (defs[0] && defs[0].a.label) || "").trim();

    // every element by its id, and the control events (children of a measure that are not its staves)
    const byId = {};
    (function index(el) { for (const c of el.c || []) { if (c.a && c.a["xml:id"]) byId[c.a["xml:id"]] = c; if (c.c) index(c); } })(score);
    const ref = (v) => (v || "").replace(/^#/, "");

    // the measures in order, with what stands before each: a key or meter change, a system or page break, an ending
    const measures = [];
    let pend = { sb: false, pb: false, def: null };
    (function walk(el, ending) {
      for (const c of el.c) {
        if (c.n === "measure") { measures.push({ el: c, ending, ...pend }); pend = { sb: false, pb: false, def: null }; }
        else if (c.n === "sb") pend.sb = true;
        else if (c.n === "pb") pend.pb = true;
        else if (c.n === "scoreDef") pend.def = c;
        else if (c.n === "ending") walk(c, c);
        else if (c.n === "section") walk(c, ending);
      }
    })(find(score, "section")[0], null);

    // every control event of the piece by the note it starts on and ends on (slurs run across barlines)
    const startsAtAll = {}, endsAtAll = {};
    for (const M of measures) for (const c of M.el.c) {
      if (!c.a || c.n === "staff") continue;
      const s = ref(c.a.startid), e = ref(c.a.endid);
      if (s) (startsAtAll[s] = startsAtAll[s] || []).push(c);
      if (e) (endsAtAll[e] = endsAtAll[e] || []).push(c);
    }

    // ---------------------------------------------------------------- attributes: clef, key, time
    const clefXml = (sd, num) => {
      if (!sd || !sd.a["clef.shape"]) return "";
      const oc = sd.a["clef.dis"] ? `<clef-octave-change>${sd.a["clef.dis.place"] === "above" ? "" : "-"}${Math.round(+sd.a["clef.dis"] / 7)}</clef-octave-change>` : "";
      return `<clef${num ? ` number="${num}"` : ""}><sign>${sd.a["clef.shape"]}</sign><line>${sd.a["clef.line"] || 2}</line>${oc}</clef>`;
    };
    const keyXml = (ks, num) => {
      if (!ks) return "";
      const acc = kids(ks, "keyAccid");
      if (!acc.length) return `<key${num ? ` number="${num}"` : ""}><fifths>${+ks.a.sig || 0}</fifths></key>`;
      const steps = acc.map((k) => `<key-step>${k.a.pname.toUpperCase()}</key-step><key-alter>${ALTER[k.a.accid] != null ? ALTER[k.a.accid] : 0}</key-alter>${/koron|sori|kf|sf/.test(k.a.accid) ? "" : `<key-accidental>${ACCIDENTAL[k.a.accid] || "natural"}</key-accidental>`}`).join("");
      // (koron and sori in a key: the alter alone, -0.5 / +0.5; music21 refuses a <key-accidental>koron</key-accidental>)
      const octs = acc.map((k, i) => (k.a.oct ? `<key-octave number="${i + 1}">${k.a.oct}</key-octave>` : "")).join("");
      return `<key${num ? ` number="${num}"` : ""}>${steps}${octs}</key>`;
    };
    const timeXml = (ms) => {
      // no meter at all, or a free/invisible one: mark the music unmeasured, so readers (MuseScore) do not expect
      // each bar to fill a 4/4 measure and flag the free bars as corrupt
      if (!ms || ms.a.visible === "false" || !ms.a.count) return `<time print-object="no"><senza-misura/></time>`;
      return `<time><beats>${ms.a.count}</beats><beat-type>${ms.a.unit}</beat-type></time>`;
    };

    // ---------------------------------------------------------------- the part
    const parts = [];
    let meterLen = null; // a measure's length in divisions, when there is a meter (for a measure rest or a ./.)
    const firstMeter = find(sd0, "meterSig")[0];
    if (firstMeter && firstMeter.a.count) meterLen = Math.round(+firstMeter.a.count * 4 / +firstMeter.a.unit * DIV);
    const openSlurs = {}; // the slur's id → its number
    let slurNo = 0;
    const brackets = {}; // a repeat box's bracket number (MusicXML numbers overlapping brackets 1 to 6)
    let bracketN = 0;
    let prevLen = 0;

    measures.forEach((M, mi) => {
      const m = M.el, out = [];
      // the controls of this measure, by the note they start on and the note they end on
      const ctrl = m.c.filter((c) => c.n !== "staff" && c.n !== "#text");
      const startsAt = {}, endsAt = {};
      for (const c of ctrl) {
        const s = ref(c.a.startid), e = ref(c.a.endid);
        if (s) (startsAt[s] = startsAt[s] || []).push(c);
        if (e) (endsAt[e] = endsAt[e] || []).push(c);
      }
      // controls of earlier measures that end in this one (a slur, a tie, a bracket across a barline)
      for (const pm of measures.slice(0, mi)) for (const c of pm.el.c) {
        const e = ref(c.a && c.a.endid);
        if (e && findIn(m, e)) (endsAt[e] = endsAt[e] || []).push(c);
      }

      // attributes at the top of the measure
      const attrs = [];
      if (mi === 0) {
        attrs.push(`<divisions>${DIV}</divisions>`);
        if (nStaves > 1) {
          defs.forEach((d, i) => attrs.push(keyXml(kid(d, "keySig") || find(sd0, "keySig")[0], i + 1)));
          attrs.push(timeXml(firstMeter));
          attrs.push(`<staves>${nStaves}</staves>`);
          defs.forEach((d, i) => attrs.push(clefXml(d, i + 1)));
        } else {
          attrs.push(keyXml(kid(defs[0] || { c: [] }, "keySig") || find(sd0, "keySig")[0]));
          attrs.push(timeXml(firstMeter));
          attrs.push(clefXml(defs[0]));
        }
      } else if (M.def) {
        const sds = find(M.def, "staffDef");
        if (sds.length) sds.forEach((d) => { const ks = kid(d, "keySig"); if (ks) attrs.push(keyXml(ks, nStaves > 1 ? +d.a.n : 0)); });
        else { const ks = kid(M.def, "keySig"); if (ks) attrs.push(keyXml(ks)); }
        const ms = find(M.def, "meterSig")[0];
        if (ms) { attrs.push(timeXml(ms)); meterLen = ms.a.count && ms.a.visible !== "false" ? Math.round(+ms.a.count * 4 / +ms.a.unit * DIV) : null; }
      }
      const mrpt = find(m, "mRpt").length || find(m, "mRpt2").length || find(m, "multiRpt").length;
      if (mrpt) attrs.push(`<measure-style><measure-repeat type="start">1</measure-repeat></measure-style>`);
      const attrXml = attrs.filter(Boolean).join("");

      const print = M.pb && mi ? `<print new-page="yes"/>` : M.sb && mi ? `<print new-system="yes"/>` : "";
      if (print) out.push(print);
      // the left barline: a repeat's start, an ending's start
      const left = [];
      if (m.a.left === "rptstart") left.push(`<bar-style>heavy-light</bar-style><repeat direction="forward"/>`);
      const endFirst = M.ending && (mi === 0 || measures[mi - 1].ending !== M.ending);
      const endLast = M.ending && (mi === measures.length - 1 || measures[mi + 1].ending !== M.ending);
      if (endFirst) left.push(`<ending number="${esc(M.ending.a.n || "1")}" type="start">${esc(M.ending.a.label || M.ending.a.n || "")}</ending>`);
      if (left.length) out.push(`<barline location="left">${left.join("")}</barline>`);
      if (attrXml) out.push(`<attributes>${attrXml}</attributes>`);

      // the voices: each staff's layers, one after another (a <backup> to the measure's start between them)
      let pos = 0, longest = 0;
      const voices = [];
      for (const st of kids(m, "staff")) for (const ly of kids(st, "layer")) {
        if (ly.a.type === "radif-gesture" || ly.a.visible === "false") continue;
        voices.push({ staff: +st.a.n || 1, layer: +ly.a.n || 1, el: ly });
      }
      voices.forEach((v, vi) => {
        if (vi && pos) { out.push(`<backup><duration>${pos}</duration></backup>`); pos = 0; }
        const voiceNo = (v.staff - 1) * 4 + v.layer;
        const staffTag = nStaves > 1 ? `<staff>${v.staff}</staff>` : "";
        const lead = [];
        // the leaves of the layer, in order, with their beam and tuplet places
        const leaves = [];
        (function walk(el, ratio, tup) {
          for (const c of el.c) {
            if (c.n === "beam") {
              const start = leaves.length;
              walk(c, ratio, tup);
              const inBeam = leaves.slice(start).filter((l) => !l.grace && (l.el.n === "note" || l.el.n === "chord") && +(l.el.a.dur || 4) >= 8);
              if (inBeam.length > 1) inBeam.forEach((l, i) => { l.beam = i === 0 ? "begin" : i === inBeam.length - 1 ? "end" : "continue"; });
            } else if (c.n === "tuplet") {
              const start = leaves.length, num = +c.a.num || 3, base = +c.a.numbase || 2;
              walk(c, ratio * base / num, { num, base });
              const ts = leaves.slice(start).filter((l) => !l.grace);
              if (ts.length) { ts[0].tupStart = true; ts[ts.length - 1].tupStop = true; }
            } else if (c.n === "graceGrp") walk(c, ratio, tup);
            else if (c.n === "bTrem" || c.n === "fTrem") {
              const start = leaves.length;
              // a two-note tremolo: each note written at the whole length, sounding half of it (MusicXML's 2:1)
              if (c.n === "fTrem") walk(c, ratio / 2, { num: 2 * (tup ? tup.num : 1), base: tup ? tup.base : 1 });
              else walk(c, ratio, tup);
              const unit = +c.a.unitdur || 32, strokes = Math.max(1, Math.round(Math.log2(unit / 4)));
              const ns = leaves.slice(start);
              if (c.n === "bTrem") ns.forEach((l) => { l.trem = `<tremolo type="single">${Math.min(8, strokes)}</tremolo>`; });
              else if (ns.length === 2) { ns[0].trem = `<tremolo type="start">${Math.min(8, strokes)}</tremolo>`; ns[1].trem = `<tremolo type="stop">${Math.min(8, strokes)}</tremolo>`; }
            } else if (c.n === "clef") leaves.push({ el: c, clef: true });
            else if (["note", "rest", "chord", "space", "mRest", "mSpace", "mRpt", "mRpt2", "multiRpt"].includes(c.n)) {
              leaves.push({ el: c, ratio, tup, grace: c.n === "note" && !!c.a.grace });
            }
          }
        })(v.el, 1, null);

        for (const L of leaves) {
          const el = L.el;
          if (L.clef) { // a clef inside the music
            out.push(`<attributes><clef${nStaves > 1 ? ` number="${v.staff}"` : ""}><sign>${el.a.shape}</sign><line>${el.a.line || 2}</line></clef></attributes>`);
            continue;
          }
          if (el.n === "space" || el.n === "mSpace") {
            const d = el.n === "mSpace" ? (meterLen || 0) : durOf(el.a.dur, el.a.dots, L.ratio);
            if (el.a.type === "radif-repeat-sign") out.push(direction(`<words>${esc(el.a.label || "./.")}</words>`, "above", staffTag));
            if (d) { out.push(`<forward><duration>${d}</duration>${nStaves > 1 ? "" : ""}<voice>${voiceNo}</voice>${staffTag}</forward>`); pos += d; }
            continue;
          }
          if (el.n === "mRpt" || el.n === "mRpt2" || el.n === "multiRpt") {
            const d = meterLen || prevLen;
            if (d) { out.push(`<note><rest measure="yes"/><duration>${d}</duration><voice>${voiceNo}</voice>${staffTag}</note>`); pos += d; }
            continue;
          }
          if (el.n === "mRest") {
            const d = meterLen || 0;
            out.push(`<note><rest measure="yes"/><duration>${d}</duration><voice>${voiceNo}</voice>${staffTag}</note>`); pos += d;
            continue;
          }
          const id = el.a["xml:id"];
          // directions starting on this note (words, tempo, dynamics, wedges, brackets, octave lines) go before it
          for (const c of startsAt[id] || []) { const d = directionOf(c, staffTag); if (d) out.push(d); }
          const notes = el.n === "chord" ? kids(el, "note") : [el];
          const dur = L.grace ? 0 : durOf(el.a.dur, el.a.dots, L.ratio);
          notes.forEach((n, ni) => {
            const x = [];
            if (L.grace) x.push(n.a.grace === "unacc" ? `<grace slash="yes"/>` : `<grace/>`);
            if (ni) x.push("<chord/>");
            if (el.n === "rest") x.push("<rest/>");
            else {
              const w = kid(n, "accid");
              const written = (w && w.a.accid) || n.a.accid || null;
              const a = written || (w && w.a["accid.ges"]) || n.a["accid.ges"] || null;
              const alter = a && ALTER[a] ? `<alter>${ALTER[a]}</alter>` : "";
              x.push(`<pitch><step>${n.a.pname.toUpperCase()}</step>${alter}<octave>${n.a["oct.ges"] || n.a.oct}</octave></pitch>`);
            }
            if (!L.grace) x.push(`<duration>${dur}</duration>`);
            // ties: a <tie> control from this note, and to it
            const tieStart = (startsAt[n.a["xml:id"] || id] || []).some((c) => c.n === "tie") || /^[im]$/.test(n.a.tie || "");
            const tieStop = (endsAt[n.a["xml:id"] || id] || []).some((c) => c.n === "tie") || /^[mt]$/.test(n.a.tie || "");
            if (tieStop) x.push(`<tie type="stop"/>`);
            if (tieStart) x.push(`<tie type="start"/>`);
            x.push(`<voice>${voiceNo}</voice>`);
            if (TYPE[el.a.dur || "4"]) x.push(`<type>${TYPE[el.a.dur || "4"]}</type>`);
            for (let i = 0; i < (+el.a.dots || 0); i++) x.push("<dot/>");
            if (el.n !== "rest") {
              const w = kid(n, "accid");
              const written = (w && w.a.accid) || n.a.accid || null;
              if (written && ACCIDENTAL[written]) x.push(`<accidental>${ACCIDENTAL[written]}</accidental>`);
            }
            if (L.tup) x.push(`<time-modification><actual-notes>${L.tup.num}</actual-notes><normal-notes>${L.tup.base}</normal-notes></time-modification>`);
            if (el.a["stem.dir"] && !ni) x.push(`<stem>${el.a["stem.dir"]}</stem>`);
            if (n.a["head.shape"] === "x") x.push(`<notehead>x</notehead>`);
            x.push(staffTag);
            if (L.beam && !ni) x.push(`<beam number="1">${L.beam}</beam>`);
            // notations: only on the chord's first note
            if (!ni) {
              const nt = notations(el, L, id, tieStart, tieStop);
              if (nt) x.push(nt);
              for (const vs of kids(el, "verse").concat(el.n === "chord" ? [] : [])) {
                const syl = kid(vs, "syl");
                if (!syl) continue;
                const wp = { i: "begin", m: "middle", t: "end", s: "single" }[syl.a.wordpos] || "single";
                const t = text(syl).replace(/⁠/g, "");
                x.push(`<lyric number="${vs.a.n || 1}"><syllabic>${wp}</syllabic><text>${esc(t)}</text>${syl.a.con === "u" ? "<extend/>" : ""}</lyric>`);
              }
            } else if (tieStart || tieStop) x.push(`<notations>${tieStop ? `<tied type="stop"/>` : ""}${tieStart ? `<tied type="start"/>` : ""}</notations>`);
            out.push(`<note>${x.join("")}</note>`);
          });
          pos += dur;
          // brackets, wedges and octave lines that end on this note stop after it
          for (const c of endsAt[id] || []) { const d = stopOf(c, staffTag); if (d) out.push(d); }
        }
        longest = Math.max(longest, pos);
      });
      // wedges that run to the end of the measure (tstamp2)
      for (const c of ctrl) if (c.n === "hairpin" && c.a.tstamp2 && !c.a.endid) out.push(direction(`<wedge type="stop"/>`, c.a.place || "below", ""));
      if (pos < longest) { out.push(`<forward><duration>${longest - pos}</duration></forward>`); pos = longest; }
      prevLen = longest || prevLen;

      // the right barline
      const right = [];
      const style = { dbl: "light-light", end: "light-heavy", rptend: "light-heavy", rptboth: "heavy-heavy", invis: "none", dashed: "dashed", dotted: "dotted", heavy: "heavy" }[m.a.right];
      if (style) right.push(`<bar-style>${style}</bar-style>`);
      if (endLast) right.push(`<ending number="${esc(M.ending.a.n || "1")}" type="${m.a.right === "rptend" ? "stop" : "discontinue"}"/>`);
      if (m.a.right === "rptend" || m.a.right === "rptboth") right.push(`<repeat direction="backward"/>`);
      if (right.length) out.push(`<barline location="right">${right.join("")}</barline>`);
      if (mrpt) out.push(`<attributes><measure-style><measure-repeat type="stop"/></measure-style></attributes>`);
      parts.push(`<measure number="${mi + 1}"${m.a.metcon === "false" ? ' implicit="no"' : ""}>${out.join("")}</measure>`);
    });

    function findIn(el, id) { return find(el, "note").some((n) => n.a["xml:id"] === id) || find(el, "chord").some((n) => n.a["xml:id"] === id) || find(el, "rest").some((n) => n.a["xml:id"] === id); }
    function direction(type, place, staffTag, sound) {
      return `<direction${place ? ` placement="${place === "below" ? "below" : "above"}"` : ""}><direction-type>${type}</direction-type>${staffTag || ""}${sound || ""}</direction>`;
    }
    // a control event that is a direction (before its note)
    function directionOf(c, staffTag) {
      const n = c.n, place = c.a.place, T = toks(c);
      if (n === "dir") {
        const words = text(c).trim();
        if (T.includes("rep.repeat")) {
          const label = /^\d+$/.test(words) ? `×${words}` : words || "repeat";
          if (ref(c.a.endid) && ref(c.a.endid) !== ref(c.a.startid)) return direction(`<bracket type="start" number="${bracketNo(c)}" line-end="down" line-type="solid"/>`, "below", staffTag) + direction(`<words>${esc(label)}</words>`, "below", staffTag);
          return direction(`<words>${esc(label)}</words>`, "below", staffTag);
        }
        return words ? direction(`<words>${esc(words)}</words>`, place || "above", staffTag) : "";
      }
      if (n === "tempo") {
        const words = text(c).trim(), bpm = c.a["midi.bpm"];
        return direction(`<words>${esc(words || "")}</words>`, place || "above", staffTag, bpm ? `<sound tempo="${+bpm}"/>` : "");
      }
      if (n === "dynam") {
        const t = text(c).trim();
        const std = ["p", "pp", "ppp", "f", "ff", "fff", "mp", "mf", "sf", "sfz", "fp", "fz", "rf", "sfp"];
        return direction(std.includes(t) ? `<dynamics><${t}/></dynamics>` : `<words>${esc(t)}</words>`, place || "below", staffTag);
      }
      if (n === "hairpin") return direction(`<wedge type="${c.a.form === "dim" || c.a.form === "decres" ? "diminuendo" : "crescendo"}"/>`, place || "below", staffTag);
      if (n === "octave") {
        const up = c.a["dis.place"] === "above";
        return direction(`<octave-shift type="${up ? "down" : "up"}" size="8"/>`, up ? "above" : "below", staffTag);
      }
      return "";
    }
    function bracketNo(c) { const id = c.a["xml:id"] || JSON.stringify(c.a); if (!brackets[id]) brackets[id] = (bracketN++ % 6) + 1; return brackets[id]; }
    function stopOf(c, staffTag) {
      if (c.n === "dir" && toks(c).includes("rep.repeat") && ref(c.a.endid) !== ref(c.a.startid)) return direction(`<bracket type="stop" number="${bracketNo(c)}" line-end="down"/>`, "below", staffTag);
      if (c.n === "hairpin" && ref(c.a.endid) !== ref(c.a.startid)) return direction(`<wedge type="stop"/>`, c.a.place || "below", staffTag);
      if (c.n === "octave") return direction(`<octave-shift type="stop" size="8"/>`, "", staffTag);
      return "";
    }
    // the notations of a note: slurs, ties, glissandi, ornaments, technical marks, articulations, fermata, arpeggio
    function notations(el, L, id, tieStart, tieStop) {
      const N = [], orn = [], tech = [], art = [];
      if (tieStop) N.push(`<tied type="stop"/>`);
      if (tieStart) N.push(`<tied type="start"/>`);
      if (L.tupStart) N.push(`<tuplet type="start" bracket="yes"/>`);
      if (L.tupStop) N.push(`<tuplet type="stop"/>`);
      if (L.trem) orn.push(L.trem);
      const ownSigns = [];
      // signs written on the note itself (<artic>)
      for (const a of kids(el, "artic").concat(el.n === "chord" ? [] : [])) {
        for (const v of (a.a.artic || "").split(/\s+/).filter(Boolean)) {
          const map = { stacc: "<staccato/>", acc: "<accent/>", ten: "<tenuto/>", marc: "<strong-accent/>", stacciss: "<staccatissimo/>", spicc: "<spiccato/>" };
          if (map[v]) art.push(map[v]);
          else if (v === "dnbow") tech.push("<down-bow/>"); else if (v === "upbow") tech.push("<up-bow/>");
          else if (v === "snap") tech.push("<snap-pizzicato/>"); else if (v === "harm") tech.push("<harmonic/>");
        }
        ownSigns.push(...signNames(a));
      }
      for (const nm of ownSigns) tech.push(`<other-technical>${esc(nm)}</other-technical>`);
      // control events on the note
      for (const c of (id && startsAtAll[id]) || []) {
        const T = toks(c), names = signNames(c);
        switch (c.n) {
          case "slur": { const k = (openSlurs[c.a["xml:id"] || id + "s"] = (slurNo++ % 6) + 1); N.push(`<slur type="start" number="${k}"${c.a.curvedir ? ` placement="${c.a.curvedir === "above" ? "above" : "below"}"` : ""}/>`); break; }
          case "trill": orn.push(`<trill-mark/>`); if (ref(c.a.endid) && ref(c.a.endid) !== id) orn.push(`<wavy-line type="start"/>`); names.filter((x) => x !== "trill").forEach((x) => tech.push(`<other-technical>${esc(x)}</other-technical>`)); break;
          case "mordent": orn.push(c.a.form === "upper" ? `<inverted-mordent/>` : `<mordent/>`); names.filter((x) => !/mordent/.test(x)).forEach((x) => tech.push(`<other-technical>${esc(x)}</other-technical>`)); break;
          case "turn": orn.push(c.a.form === "lower" ? `<inverted-turn/>` : `<turn/>`); break;
          case "ornam": (names.length ? names : [c.a.altsym ? "unresolved " + c.a.altsym.split(".").pop() : "ornament"]).forEach((x) => tech.push(`<other-technical>${esc(x + (c.a.accidupper ? ` (${c.a.accidupper})` : c.a.accidlower ? ` (${c.a.accidlower})` : ""))}</other-technical>`)); break;
          case "fermata": N.push(`<fermata${c.a.form === "inv" || c.a.place === "below" ? ' type="inverted"' : ""}/>`); break;
          case "breath": art.push(`<breath-mark/>`); break;
          case "caesura": art.push(`<caesura/>`); break;
          case "arpeg": N.push(`<arpeggiate/>`); break;
          case "gliss": N.push(`<glissando type="start" line-type="${/wavy/.test(c.a.lform || "") ? "wavy" : "solid"}"/>`); break;
          case "fing": {
            const t = text(c).trim();
            if (/^s?[1-6]$/.test(t) && /^s/.test(t)) tech.push(`<string>${t.slice(1)}</string>`);
            else if (t) tech.push(`<fingering${c.a.place ? ` placement="${c.a.place}"` : ""}>${esc(t)}</fingering>`);
            names.forEach((x) => tech.push(`<other-technical>${esc(x)}</other-technical>`));
            break;
          }
          case "dir": case "tempo": case "dynam": case "hairpin": case "octave": case "tie": break;
          default: names.forEach((x) => tech.push(`<other-technical>${esc(x)}</other-technical>`));
        }
      }
      for (const c of (id && endsAtAll[id]) || []) {
        if (c.n === "slur") { const k = openSlurs[c.a["xml:id"] || ref(c.a.startid) + "s"] || 1; N.push(`<slur type="stop" number="${k}"/>`); }
        if (c.n === "gliss") N.push(`<glissando type="stop"/>`);
        if (c.n === "trill" && ref(c.a.startid) !== id) orn.push(`<wavy-line type="stop"/>`);
      }
      if (orn.length) N.push(`<ornaments>${orn.join("")}</ornaments>`);
      if (tech.length) N.push(`<technical>${tech.join("")}</technical>`);
      if (art.length) N.push(`<articulations>${art.join("")}</articulations>`);
      return N.length ? `<notations>${N.join("")}</notations>` : "";
    }
    const partName = instrument || "Radif";
    return `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise version="4.0">
${title ? `<work><work-title>${esc(title)}</work-title></work>\n` : ""}<identification><encoding><software>radiftext.js (RadifText → MEI → MusicXML)</software></encoding></identification>
<part-list><score-part id="P1"><part-name>${esc(partName)}</part-name></score-part></part-list>
<part id="P1">
${parts.join("\n")}
</part>
</score-partwise>
`;
  }

  return { toMusicXML, parse };
});

// ------------------------------------------------------------------ command line
if (typeof require !== "undefined" && typeof module === "object" && require.main === module) {
  const fs = require("fs"), path = require("path");
  const file = process.argv[2];
  if (!file) { console.error("node musicxml.js piece.rt > piece.musicxml   (or piece.mei)"); process.exit(2); }
  const RT = require(path.join(__dirname, "radiftext.js"));
  let mei = fs.readFileSync(file, "utf8");
  if (!/^\s*<\?xml|<mei\b/.test(mei)) {
    const al = file.replace(/\.rt$/, ".align.json");
    const r = RT.convert(mei, { align: fs.existsSync(al) ? fs.readFileSync(al, "utf8") : undefined });
    if (r.errors.length) { for (const e of r.errors) console.error(`${file}:${e.line}:${e.col}: error: ${e.msg}`); process.exit(1); }
    mei = r.mei;
  }
  process.stdout.write(module.exports.toMusicXML(mei, { signs: RT.SIGNS }));
}
