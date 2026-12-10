/* RadifPerform: plays a radif MEI the way its signs are performed.

   perform(mei, G, opts)   reads the MEI made by radiftext.js and returns timed events. G is encoding/gestures.json:
                           each grammar value (the @class tokens) has named gestures (Figure 5 of the paper by default).
                           Nothing here changes what a sign means; this is one reading of how it is played.
   gestureMei(mei, G, opts) the same MEI with the gestures written out in hidden layers (2 and 3, @visible="false",
                           @type="radif-gesture") of the same staff, so plain Verovio plays them and draws nothing new.
   Tar(ctx)                a synthesized tar: plucked-string model (Karplus-Strong, a course of two strings, the
                           plectrum's click) through a body filter; play(events) schedules it in Web Audio.
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.RadifPerform = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const XMLNS = "http://www.w3.org/XML/1998/namespace";
  const STEPS = "cdefgab";
  const SEMI = { c: 0, d: 2, e: 4, f: 5, g: 7, a: 9, b: 11 };

  // ------------------------------------------------------------------ pitch
  function accCents(a, T) {
    switch (a) {
      case "s": return 100; case "f": return -100; case "ss": case "x": return 200; case "ff": return -200;
      case "koron": return T.koron; case "sori": return T.sori; case "kf": return -100 + T.koron; case "sf": return -100 + T.sori;
      default: return 0;
    }
  }
  const absCents = (p, T) => ((+p.oct + 1) * 12 + SEMI[p.pname]) * 100 + accCents(p.accid, T);
  function stepFrom(p, k) {
    let i = STEPS.indexOf(p.pname) + k, oct = +p.oct;
    while (i < 0) { i += 7; oct--; }
    while (i > 6) { i -= 7; oct++; }
    return { pname: STEPS[i], oct };
  }

  // ------------------------------------------------------------------ reading the MEI
  function parse(mei) {
    const doc = typeof mei === "string" ? new DOMParser().parseFromString(mei, "application/xml") : mei;
    const NS = doc.documentElement.namespaceURI;
    const els = (el, name) => Array.from(el.getElementsByTagNameNS(NS, name));
    const idOf = (el) => el.getAttributeNS(XMLNS, "id") || el.getAttribute("xml:id") || "";
    const toks = (el) => (el.getAttribute("class") || "").split(/\s+/).filter(Boolean).map((t) => t.replace(/^#/, ""));
    const ref = (el, a) => (el.getAttribute(a) || "").replace(/^#/, "");
    return { doc, NS, els, idOf, toks, ref };
  }

  // the written sequence: every note and rest in order, with its beat position (quarter = 1)
  function sequence(P) {
    const { doc, els, idOf, toks, ref } = P;
    const key = {};
    for (const k of els(doc, "keyAccid")) key[k.getAttribute("pname")] = k.getAttribute("accid");
    const meter = els(doc, "meterSig")[0];
    const beatUnit = meter ? +meter.getAttribute("unit") || 4 : 4;
    const seq = [], byId = {}, measures = [];
    let beat = 0;
    for (const m of els(doc, "measure")) {
      const ms = { el: m, start: beat, items: [], controls: [] };
      const acc = {};
      // a layer's notes and rests, from its beat on: the first voice into the sequence; a written second voice (& in the
      // text, layer 2) beside it, from the measure's beginning, sounding with it (ms.voice2)
      let out = { items: ms.items, all: seq };
      const walk = (el, ratio) => {
        for (const c of Array.from(el.children)) {
          const n = c.localName;
          if (n === "beam" || n === "graceGrp") walk(c, ratio);
          else if (n === "tuplet") walk(c, ratio * (+c.getAttribute("numbase") || 2) / (+c.getAttribute("num") || 3));
          else if (n === "fTrem") { // a riz between two notes: the first sounds for both, alternating with the second
            const at = out.items.length;
            walk(c, ratio / 2);
            const [a, b] = out.items.slice(at);
            if (a && b && a.pname && b.pname) { a.ftremWith = { pname: b.pname, oct: b.oct, accid: b.accid }; a.beats += b.beats; b.beat = a.beat; b.beats = 0; b.ftremSkip = true; }
          } else if (n === "note" || n === "rest" || n === "space" || n === "mRest" || n === "chord") {
            const d = +c.getAttribute("dur") || 4;
            let v = 4 / d, add = v;
            for (let i = 0; i < (+c.getAttribute("dots") || 0); i++) { add /= 2; v += add; }
            v *= ratio;
            const grace = n === "note" && c.hasAttribute("grace");
            const it = { kind: n, el: c, id: idOf(c), beat, beats: grace ? 0 : v, measure: ms, grace };
            if (n === "space" && /radif-repeat-sign/.test(c.getAttribute("type") || "")) { it.kind = "repeat-sign"; it.beats = 0; }
            const pitchOf = (nn) => {
              const pname = nn.getAttribute("pname"), oct = nn.getAttribute("oct");
              const w = nn.getElementsByTagNameNS(P.NS, "accid")[0];
              let a = (w && w.getAttribute("accid")) || nn.getAttribute("accid");
              if (a) acc[pname + oct] = a;
              else a = acc[pname + oct] || nn.getAttribute("accid.ges") || key[pname] || null;
              return { pname, oct, accid: a === "n" ? null : a };
            };
            if (n === "chord") { // the top note carries the gesture; the others sound with its first stroke
              const ns = Array.from(c.children).filter((x) => x.localName === "note").map(pitchOf);
              it.kind = "note";
              Object.assign(it, ns[ns.length - 1], { chordWith: ns.slice(0, -1), classes: [], artic: [] });
            }
            if (n === "note" || n === "chord") {
              if (n === "note") Object.assign(it, pitchOf(c), { classes: [], artic: [] });
              for (const ar of Array.from(c.children).filter((x) => x.localName === "artic")) {
                it.classes.push(...toks(ar));
                if (ar.getAttribute("artic")) it.artic.push(...ar.getAttribute("artic").split(/\s+/));
              }
              byId[it.id] = it;
            }
            if (n === "mRest") it.beats = out.items.length ? 0 : (meter ? (+meter.getAttribute("count") || 4) * 4 / beatUnit : 4);
            if (out.voice) it.voice = out.voice;
            out.items.push(it); if (out.all) out.all.push(it);
            beat += it.beats;
          } else if (n === "mRpt" || n === "mRpt2" || n === "multiRpt") { const it = { kind: "repeat-sign", el: c, id: idOf(c), beat, beats: 0, measure: ms }; out.items.push(it); if (out.all) out.all.push(it); }
        }
      };
      const staff1 = els(m, "staff").find((s) => s.getAttribute("n") === "1" || !s.getAttribute("n"));
      const layers = staff1 ? Array.from(staff1.children).filter((c) => c.localName === "layer" && c.getAttribute("type") !== "radif-gesture") : [];
      if (layers[0]) walk(layers[0], 1);
      ms.end = beat;
      const second = layers.find((l, i) => i > 0 && l.getAttribute("n") === "2");
      if (second) { ms.voice2 = []; out = { items: ms.voice2, voice: 2 }; beat = ms.start; walk(second, 1); beat = ms.end; }
      // a grand staff's lower staff (staff 2, a piano's left hand): its voices sound beside the first, as a second voice does
      for (const st of els(m, "staff").filter((s) => s.getAttribute("n") && s.getAttribute("n") !== "1"))
        for (const l of Array.from(st.children).filter((c) => c.localName === "layer" && c.getAttribute("type") !== "radif-gesture")) {
          ms.voice2 = ms.voice2 || []; out = { items: ms.voice2, voice: 2 }; beat = ms.start; walk(l, 1); beat = ms.end;
        }
      for (const c of Array.from(m.children)) if (c.localName !== "staff") ms.controls.push(c);
      measures.push(ms);
    }
    return { seq, byId, key, measures, beatUnit };
  }

  // signs on each note: its own artic, and every control event that starts on it or spans it
  function attach(P, S) {
    const { toks, ref } = P;
    const order = {};
    S.seq.forEach((it, i) => { if (it.id) order[it.id] = i; });
    const repeats = [], dyn = {}, ties = {}, gliss = {}, hairpins = [];
    const v2 = {}; // the second voice's notes: their signs are theirs alone (no span)
    for (const ms of S.measures) for (const it of ms.voice2 || []) if (it.id) v2[it.id] = it;
    for (const ms of S.measures) for (const c of ms.controls) {
      const n = c.localName, start = ref(c, "startid"), end = ref(c, "endid"), T = toks(c);
      if (n === "dir" && T.includes("rep.repeat")) {
        // a repeat that begins or ends on the second voice (& …; a ./. over a bar of two voices ends on its low note):
        // from / to the first voice's first / last note of that measure, which the second voice sounds beside
        const inMain = (id, last) => {
          if (id in order || !v2[id]) return id;
          const its = v2[id].measure.items.filter((x) => x.id && x.id in order);
          return its.length ? its[last ? its.length - 1 : 0].id : id;
        };
        repeats.push({ el: c, start: inMain(start, false), end: inMain(end, true), T });
        continue;
      }
      if (n === "tie") { ties[start] = end; continue; }
      if (n === "gliss") { gliss[start] = end; continue; }
      if (n === "dynam") { dyn[start] = (c.textContent || "").trim(); continue; }
      if (n === "hairpin") { hairpins.push({ start, end, form: c.getAttribute("form") }); continue; }
      if (!(start in order)) { if (v2[start] && v2[start].kind === "note") (v2[start].controls = v2[start].controls || []).push({ name: n, T, el: c, span: false }); continue; }
      const span = end && end in order && order[end] > order[start] ? [order[start], order[end]] : [order[start], order[start]];
      for (let i = span[0]; i <= span[1]; i++) {
        const it = S.seq[i];
        if (it.kind !== "note") continue;
        (it.controls = it.controls || []).push({ name: n, T, el: c, span: span[0] !== span[1] });
      }
    }
    return { repeats, dyn, ties, gliss, hairpins, order };
  }

  // a repeat sounds n times; higher / lower moves repetition k by k·δ steps and takes the key's accidental
  function expandRepeats(S, A) {
    let seq = S.seq.filter((it) => it.kind !== "repeat-sign").map((it) => ({ ...it, src: it.id, shift: 0 }));
    const reps = A.repeats.map((r) => {
      const num = (p) => { const t = r.T.find((x) => x.startsWith(p)); return t ? +t.slice(p.length) : null; };
      const p = r.T.find((x) => x === "rep.p.higher" || x === "rep.p.lower");
      return { ...r, n: num("rep.n.") || 2, dir: p === "rep.p.higher" ? 1 : p === "rep.p.lower" ? -1 : 0, d: num("rep.d.") || 1, len: (A.order[r.end] || 0) - (A.order[r.start] || 0) };
    }).sort((a, b) => a.len - b.len);
    for (const r of reps) {
      const s = seq.findIndex((it) => it.src === r.start && !it.copy);
      let e = -1;
      seq.forEach((it, i) => { if (it.src === r.end) e = i; });
      if (s < 0 || e < s) continue;
      const phrase = seq.slice(s, e + 1), add = [];
      // a sign with its own step (Saba's << >>[repeat higher] after a repeat): repetition k moves from repetition k-1 by
      // that sign's step; a sign without one by the repeat's own
      const rid = r.el.getAttribute("xml:id"), signs = S.seq.filter((it) => it.kind === "repeat-sign" && it.el.getAttribute("corresp") === "#" + rid);
      const stepOf = (el) => { const c = (el && el.getAttribute("class")) || "", d = +((c.match(/#rep\.d\.(\d)/) || [])[1] || 1);
        return /#rep\.p\.higher/.test(c) ? d : /#rep\.p\.lower/.test(c) ? -d : null; };
      let at = 0;
      for (let k = 1; k < r.n; k++) {
        const own = stepOf(signs[k - 1] && signs[k - 1].el);
        at += own != null ? own : r.dir * r.d;
        for (const it of phrase) add.push({ ...it, copy: true, shift: it.shift + at });
      }
      seq.splice(e + 1, 0, ...add);
    }
    return dalSegno(S, seq, playMeasures(S, seq));
  }
  // [dal-segno] (a <repeatMark func="dalSegno">): after its note (or rest), back to the segno and on as written,
  // repeats not taken again (in endings only the last), to the note with [fine] or to the end; music written after
  // the D.S. (Hedayat's Naghmeh goes on over the page) follows
  function dalSegno(S, written, played) {
    const marks = {};
    for (const ms of S.measures) for (const c of ms.controls) {
      const f = c.localName === "repeatMark" && c.getAttribute("func");
      if (f && !marks[f]) marks[f] = (c.getAttribute("startid") || "").replace(/^#/, "");
    }
    if (!marks.dalSegno || !marks.segno) return played;
    const first = (id, from) => written.findIndex((it, i) => i >= (from || 0) && it.src === id && !it.copy);
    let s = first(marks.segno);
    const ds = written[first(marks.dalSegno)];
    if (s < 0 || !ds) return played;
    while (s > 0 && written[s - 1].grace) s--; // the segno note's grace notes go with it
    let cut = -1;
    played.forEach((it, i) => { if (it.src === ds.src) cut = i; });
    if (cut < 0) return played;
    const f = marks.fine ? first(marks.fine, s) : -1;
    const M = S.measures, endingOf = (m) => { const p = m && m.el.parentNode; return p && p.localName === "ending" ? +p.getAttribute("n") || 1 : 0; };
    const lastEnding = new Map(); // the endings of one |: … :| (measures in endings one after another): the last one's number
    for (let i = 0; i < M.length;) {
      if (!endingOf(M[i])) { i++; continue; }
      let j = i, top = 0;
      while (j < M.length && endingOf(M[j])) top = Math.max(top, endingOf(M[j++]));
      for (let k = i; k < j; k++) lastEnding.set(M[k], top);
      i = j;
    }
    const again = written.slice(s, f >= 0 ? f + 1 : written.length).filter((it) => !lastEnding.has(it.measure) || endingOf(it.measure) === lastEnding.get(it.measure));
    return played.slice(0, cut + 1).concat(again.map((it) => ({ ...it, copy: true })), played.slice(cut + 1));
  }
  // |: … :| plays twice; [1 … :| [2 …: the first ending the first time, the second the second time
  function playMeasures(S, seq) {
    const M = S.measures, right = (m) => m.el.getAttribute("right") || "", left = (m) => m.el.getAttribute("left") || "";
    if (!M.some((m) => /rptend|rptboth/.test(right(m)))) return seq;
    const endingOf = (m) => { const p = m.el.parentNode; return p && p.localName === "ending" ? +p.getAttribute("n") || 1 : 0; };
    // each item to the measure it sounds in (a copy made by a repeat sign sounds where the one before it does)
    const at = new Map(M.map((m, i) => [m, i])), by = M.map(() => []);
    let k = 0;
    for (const it of seq) { if (!it.copy && at.has(it.measure)) k = at.get(it.measure); by[k].push(it); }
    const order = [], done = new Set();
    let start = 0, pass = 1, i = 0, inEndings = false;
    while (i < M.length && order.length < 20 * M.length) {
      const m = M[i], e = endingOf(m);
      if (pass === 1 && /rptstart/.test(left(m))) start = i;
      if (e && pass > 1) inEndings = true;
      if (!e && inEndings) { pass = 1; inEndings = false; start = i; } // past the endings: on as written
      if (e && e !== pass) { i++; continue; } // not this time's ending
      order.push(i);
      const rpt = /rptend|rptboth/.test(right(m));
      if (rpt && !done.has(i)) { done.add(i); pass++; i = start; continue; }
      if (rpt) { pass = 1; inEndings = false; start = i + 1; }
      i++;
    }
    const seen = new Set(), out = [];
    for (const j of order) { const again = seen.has(j); seen.add(j); for (const it of by[j]) out.push(again ? { ...it, copy: true } : it); }
    return out;
  }

  // ------------------------------------------------------------------ gestures
  function settings(G, opts) {
    const presets = G.tuning.presets;
    const T = opts.tuning && typeof opts.tuning === "object" ? opts.tuning : presets[opts.tuning || G.tuning.default] || presets[G.tuning.default];
    return { T, bpm: opts.bpm || G.tempo.beats_per_minute, choices: opts.choices || {} };
  }
  function option(G, token, choices) {
    const g = G.gestures[token];
    if (!g) return null;
    const name = choices[token] && g.options[choices[token]] ? choices[token] : g.default;
    return { name, spec: g.options[name], facets: g.facets || {} };
  }
  // a part's length in seconds: in beats, in seconds, or a fraction of the note (noteSec); a list
  // [[max beats, value], …, [null, value]] picks the value by the note's length in beats
  const len = (part, beatSec, noteSec) => {
    let v = part.len;
    if (Array.isArray(v)) { const nb = (noteSec || 0) / beatSec; v = (v.find(([mx]) => mx == null || nb <= mx + 1e-6) || v[v.length - 1])[1]; }
    let d = part.unit === "sec" ? v : part.unit === "note" ? v * (noteSec || 0) : v * beatSec;
    if (part.max_sec != null) d = Math.min(d, part.max_sec);
    if (part.min_sec != null) d = Math.max(d, Math.min(part.min_sec, (noteSec || d) * 0.3));
    return d;
  };

  // pattern: parts in order, 'rest' takes what is left; fixed parts shrink when the note is short
  function applyPattern(seg, parts, ctx) {
    const fixed = parts.filter((p) => p.len !== "rest").reduce((s, p) => s + len(p, ctx.beatSec, seg.dur), 0);
    const hasRest = parts.some((p) => p.len === "rest");
    let f = 1;
    if (hasRest && fixed > seg.dur * 0.75) f = (seg.dur * 0.75) / fixed;
    if (!hasRest) f = seg.dur / fixed;
    const restLen = Math.max(0, seg.dur - fixed * f);
    let t = seg.t;
    return parts.map((p, i) => {
      const d = p.len === "rest" ? restLen : len(p, ctx.beatSec, seg.dur) * f;
      const pitch = ctx.pitchOf(p.pitch || "main", seg);
      const out = { ...seg, ...pitch, kind: "note", t, dur: d, part: i, vel: seg.vel * (p.vel != null ? p.vel : 1),
        pluck: p.stroke === "none" ? false : p.stroke === "note" ? seg.pluck : true,
        stroke: p.stroke === "rast" || p.stroke === "chap" ? p.stroke : p.stroke === "none" ? "none" : seg.stroke, main: (p.pitch || "main") === "main" };
      t += d;
      return out;
    });
  }
  // tremolo (riz): the first stroke, then strokes alternating at 'step' up to 'cover' of the note
  function applyTremolo(seg, tr, ctx) {
    const step = len({ len: tr.step, unit: tr.unit }, ctx.beatSec);
    const first = tr.first === "step" ? step : len({ len: tr.first, unit: tr.unit }, ctx.beatSec);
    const coverDur = (tr.cover ?? 1) * (tr.through_ties ? seg.dur : Math.min(seg.dur, seg.ownDur || seg.dur));
    const out = [];
    let t = seg.t, k = 0, stroke = seg.stroke === "chap" ? "chap" : "rast";
    const other = (s) => (s === "rast" ? "chap" : "rast");
    // a stroke sign only says which stroke the chain starts with: the riz keeps its full weight, and only a first
    // chap is lighter (riz with chap: chap, rast, chap …)
    const w = (k) => ((ctx.strokes || {})["st." + k] || {}).velocity || 1;
    const base = stroke === "chap" ? seg.vel * w("rast") / w("chap") : seg.vel;
    let d = Math.min(first, seg.dur);
    while (t < seg.t + coverDur - 1e-4) {
      // a hand is not a machine: a few milliseconds and a few percent of unevenness after the first stroke
      const jt = k ? (Math.random() - 0.5) * 0.008 : 0;
      out.push({ ...seg, t: t + jt, dur: d - jt, pluck: true, stroke, vel: base * (k ? (tr.later_vel ?? 1) * (0.8 + Math.random() * 0.12) : w(stroke) / w("rast")), kind: "riz" });
      t += d; k++; stroke = other(stroke); d = step;
      if (out.length > 400) break;
    }
    if (!out.length) return [seg];
    const lastEnd = seg.t + seg.dur;
    out[out.length - 1].dur = lastEnd - out[out.length - 1].t;
    // the chain's span, for a tar that plays riz from a recording
    for (const o of out) { o.rizFrom = out[0].t; o.rizTo = Math.min(lastEnd, seg.t + coverDur); o.rizStep = step; }
    return out;
  }
  // alternation (trill): main and the other note at 'step', the first note plucked (or all, with riz)
  function applyAlternate(seg, al, ctx) {
    const step = len({ len: al.step, unit: al.unit }, ctx.beatSec);
    const cover = (al.cover ?? 1) * seg.dur;
    let n = Math.max(3, Math.floor(cover / step));
    if (al.end === "main" && n % 2 === 0) n--;
    const d = Math.min(step, cover / n);
    const out = [];
    let stroke = seg.stroke === "chap" ? "chap" : "rast";
    for (let i = 0; i < n; i++) {
      const pitch = i % 2 ? ctx.pitchOf(al.with || "upper", seg) : {};
      const pl = i === 0 || al.pluck === "all";
      out.push({ ...seg, ...pitch, kind: "trill", other: ctx.pitchOf(al.with || "upper", seg), main: i % 2 === 0, t: seg.t + i * d, dur: d, pluck: pl ? seg.pluck !== false || i > 0 : false, stroke: pl ? stroke : "none", vel: seg.vel * (i ? 0.85 : 1), single: al.single || seg.single });
      if (al.pluck === "all") stroke = stroke === "rast" ? "chap" : "rast";
    }
    const last = out[out.length - 1];
    last.dur = seg.t + seg.dur - last.t;
    return out;
  }

  function realize(it, ctx, G, choices) {
    const C = it.classes.slice();
    const ctl = it.controls || [];
    const has = (p) => C.some((t) => t.startsWith(p));
    let seg = { t: it.t, dur: it.dur, ownDur: it.ownDur, pname: it.pname, oct: it.oct, accid: it.accid, vel: it.vel, stroke: it.stroke, pluck: it.stroke !== "none", src: it.src, copy: !!it.copy, main: true };
    let segs = [seg];
    const labels = [];
    if (it.ftremWith) { // riz{A B}: the two notes alternate at the riz's speed, every one struck
      const o = option(G, "cs.riz", choices); labels.push("riz:" + o.name);
      const tr = o.spec.tremolo;
      segs = applyAlternate(seg, { step: tr.step, unit: tr.unit, pluck: "all" }, { ...ctx, pitchOf: () => it.ftremWith });
    }
    const onMain = (fn) => {
      // apply to the longest main segment
      let bi = -1;
      segs.forEach((s, i) => { if (s.main !== false && (bi < 0 || s.dur > segs[bi].dur)) bi = i; });
      if (bi < 0) bi = 0;
      segs.splice(bi, 1, ...fn(segs[bi]));
    };
    const cs = (tokens, s) => {
      if (tokens.includes("cs.riz")) {
        const o = option(G, "cs.riz", choices); labels.push("riz:" + o.name);
        const tr = { ...o.spec.tremolo };
        for (const f of tokens) if (o.facets[f]) Object.assign(tr, o.facets[f]);
        return applyTremolo(s, tr, ctx);
      }
      if (tokens.includes("cs.dorrab")) {
        const o = option(G, "cs.dorrab", choices); labels.push("dorrab:" + o.name);
        let parts = o.spec.pattern;
        if (tokens.includes("cs.dorrab.inverted")) parts = o.facets["cs.dorrab.inverted"].pattern;
        // the quick strokes of a dorrāb are marked, so the tar plays them from other recordings; their weight
        // (light, light, strong) comes from each part's vel in gestures.json
        const out = applyPattern(s, parts, ctx).map((x, i) => ({ ...x, kind: "dorrab", quick: parts[i].len !== "rest" ? i + 1 : 0 }));
        // a dorrab played on into a riz ([dorrab riz]): its last note goes on as the riz's tremolo
        if (tokens.includes("cs.dorrab.riz") && out.length) {
          const r = option(G, "cs.riz", choices); labels.push("riz:" + r.name);
          out.splice(out.length - 1, 1, ...applyTremolo(out[out.length - 1], { ...r.spec.tremolo }, ctx));
        }
        return out;
      }
      return [s];
    };
    // Trill
    const tr = ctl.find((c) => c.T.includes("tr.trill"));
    const trill = (s, T, el) => {
      const o = option(G, "tr.trill", choices); labels.push("trill:" + o.name);
      const al = { ...o.spec.alternate };
      for (const f of T) if (o.facets[f]) Object.assign(al, o.facets[f]);
      if (T.includes("tr.c.riz")) { al.pluck = "all"; if (T.includes("tr.c.riz.short")) al.cover = 0.5; }
      const ctxT = { ...ctx, pitchOf: (w, ss) => ctx.pitchOf(w, ss, el) };
      if (T.includes("tr.c.dorrab")) {
        const d = cs(T.includes("tr.c.dorrab.inverted") ? ["cs.dorrab", "cs.dorrab.inverted"] : ["cs.dorrab"], s);
        const lastI = d.reduce((bi, x, i) => (x.dur > d[bi].dur ? i : bi), 0);
        d.splice(lastI, 1, ...applyAlternate({ ...d[lastI], pluck: false }, al, ctxT));
        return d;
      }
      return applyAlternate(s, al, ctxT);
    };
    // Aux figures, in written order; each ornam / mordent with an aux.* class
    const aux = ctl.filter((c) => c.T.some((t) => t.startsWith("aux.")));
    // the later figure is applied first, so the figures sound in written order
    for (const a of aux.slice().reverse()) {
      const head = a.T.find((t) => /^aux\.(type\d|unspecified)$/.test(t)) || "aux.unspecified";
      const o = option(G, head, choices); labels.push(head + ":" + o.name);
      // [tekiyeh third]: the auxiliary note a third away (a fourth: [… fourth]), not the next step
      const far = a.T.includes("aux.t.interval3") ? "2" : a.T.includes("aux.t.interval4") ? "3" : "";
      const ctxA = { ...ctx, pitchOf: (w, s) => ctx.pitchOf(far && (w === "upper" || w === "lower") ? w + far : w, s, a) };
      const m = a.T.filter((t) => t.startsWith("aux.m."));
      const f = G.gestures["aux.facets"];
      const repl = m.map((t) => f[t] && f[t].replace).filter(Boolean).pop();
      if (repl) { // the figure is played another way altogether (.> : with dorrāb's third note)
        onMain((s) => applyPattern(s, repl.pattern, ctxA));
        const nx = m.map((t) => f[t] && f[t].next_stroke).filter(Boolean).pop();
        if (nx) segs.nextStroke = nx;
        continue;
      }
      // with a stroke on the note (».): the stroke goes to the neighbour
      let parts = o.spec.pattern;
      const comb = G.gestures["aux.combined"] || {};
      const own = C.find((t) => t.startsWith("st."));
      if (own && comb[own] && comb[own].for.includes(head))
        parts = parts.map((p) => {
          // the stroke moves: each part takes its own stroke's weight instead of the written note's
          const stroke = (p.pitch || "main") === "main" ? comb[own].main_stroke : comb[own].neighbour_stroke;
          const w = (k) => (G.strokes["st." + k] || {}).velocity || 1;
          return { ...p, stroke, vel: (p.vel ?? 1) * w(stroke) / w(own.slice(3)) };
        });
      onMain((s) => applyPattern(s, parts, ctxA));
      if (m.length) {
        const main = m.map((t) => f[t] && f[t].main_with).filter(Boolean).pop();
        if (main) {
          const mt = main.split(" ");
          if (mt[0] === "tr.trill") onMain((s) => trill(s, ["tr.trill"], a));
          else onMain((s) => cs(mt, s));
        }
      }
    }
    if (tr) onMain((s) => trill(s, tr.T, tr));
    // compound stroke on the note itself
    if (has("cs.")) onMain((s) => cs(C, s));
    // vibrato, on every main segment
    const vib = ctl.find((c) => c.T.some((t) => t.startsWith("vib.")));
    if (vib) {
      const head = vib.T.find((t) => /^vib\.(light|strong|unspecified)$/.test(t)) || "vib.unspecified";
      const o = option(G, head, choices); labels.push(head + ":" + o.name);
      const f = G.gestures["vib.facets"];
      const dir = vib.T.find((t) => f[t]) || "none";
      for (const s of segs) if (s.main !== false) s.vib = { ...o.spec.vibrato, range: f[dir].range };
    }
    // single string, from the trill facet
    if (tr && tr.T.includes("tr.k.singlestring")) for (const s of segs) s.single = true;
    for (const s of segs) s.label = labels.join(" ");
    if (segs.nextStroke) segs[segs.length - 1].nextStroke = segs.nextStroke;
    return segs;
  }

  function perform(mei, G, opts = {}) {
    const P = parse(mei), S = sequence(P), A = attach(P, S);
    const { T, bpm, choices } = settings(G, opts);
    // @oct is already the sounding octave (a clef with an 8 below is written into it by the converter)
    const sd = P.els(P.doc, "staffDef")[0];
    const octShift = 0;
    // the book's metronome marks (<tempo midi.bpm>, on their notes): the speed changes there. bpm is the speed of
    // the first mark (the player's − / + scales every mark alike); with no marks it is the speed throughout
    const tempoAt = {};
    let firstMark = null;
    if (!opts.noTempoMarks) for (const tm of P.els(P.doc, "tempo")) {
      const b = parseFloat(tm.getAttribute("midi.bpm")), id = (tm.getAttribute("startid") || "").replace(/^#/, "");
      if (!(b > 0) || !id) continue;
      tempoAt[id] = b;
      if (firstMark == null) firstMark = b;
    }
    const scale = firstMark ? bpm / firstMark : 1;
    let beatSec = 60 / bpm;
    let seq = opts.expandRepeats === false ? S.seq.filter((it) => it.kind !== "repeat-sign").map((it) => ({ ...it, src: it.id, shift: 0 })) : expandRepeats(S, A);
    // octave lines (<octave>): the notes under one sound an octave lower (dis.place below) or higher (@oct is the note
    // as printed); a book's I8 / II8 (type radif-pass1 / radif-pass2) only the first time / only on the repeat
    const written = {};
    S.seq.forEach((it, i) => { if (it.id) written[it.id] = i; });
    const lines = P.els(P.doc, "octave").map((o) => ({ a: written[P.ref(o, "startid")], b: written[P.ref(o, "endid")],
      d: (o.getAttribute("dis.place") === "above" ? 1 : -1) * Math.max(1, Math.round((+o.getAttribute("dis") || 8) / 7)),
      pass: +(((o.getAttribute("type") || "").match(/radif-pass(\d)/) || [])[1] || 0) })).filter((l) => l.a != null && l.b != null);
    if (lines.length) seq = seq.map((it) => {
      const i = written[it.src || it.id];
      if (i == null) return it;
      let d = 0;
      for (const l of lines) if (i >= l.a && i <= l.b && (!l.pass || (l.pass === 2) === !!it.copy)) d += l.d;
      if (!d) return it;
      const up = (p) => ({ ...p, oct: String(+p.oct + d) });
      return { ...up(it), chordWith: it.chordWith && it.chordWith.map(up) };
    });
    // ties: one sounding note
    const tiedTo = new Set(Object.values(A.ties));
    // key and the measure's accidentals give the neighbours
    const keyAcc = (pname) => S.key[pname] || null;
    const pitchOf = (which, seg, ctl) => {
      if (which === "main") return {};
      const k = { upper: 1, lower: -1, upper2: 2, upper3: 3, lower2: -2, lower3: -3 }[which] || 0;
      const p = stepFrom(seg, k);
      let accid = keyAcc(p.pname);
      if (ctl && ctl.el) {
        const a = k > 0 ? ctl.el.getAttribute("accidupper") : ctl.el.getAttribute("accidlower");
        if (a) accid = a;
        if (ctl.T && ctl.T.some((t) => /\.a\.koron-flat$/.test(t))) accid = "kf";
        if (ctl.T && ctl.T.some((t) => /\.a\.sori-flat$/.test(t))) accid = "sf";
      }
      return { pname: p.pname, oct: p.oct, accid };
    };
    const ctx = { beatSec, pitchOf, strokes: G.strokes };
    const events = [];
    let t = 0, level = G.western.dynam.mf, forceStroke = null;
    const st = G.strokes;
    const free = !S.measures.length || S.measures.every((m) => m.el.getAttribute("metcon") === "false");
    let alt = "rast";
    // grace notes wait for the next note (or rest) and are played one after another just before it
    const graceLen = len(G.western.grace, beatSec);
    const order = [];
    let pend = [];
    for (const it of seq) {
      if (it.kind === "note" && it.grace) { pend.push(it); continue; }
      pend.forEach((g, k) => order.push({ ...g, graceBefore: pend.length - k }));
      pend = [];
      order.push(it);
    }
    order.push(...pend.map((g, k) => ({ ...g, graceBefore: pend.length - k })));
    // riz long (tremolo-legato): the chain does not stop at the next note (or at the end of a slur that starts on
    // the riz note); the right hand keeps its speed and alternation, only the left hand moves, so the next note gets
    // no new first stroke
    let rizCarry = null;
    const nextNoteSrc = (i) => { for (let k = i + 1; k < order.length; k++) if (order[k].kind === "note" && !order[k].grace && !tiedTo.has(order[k].src)) return order[k].src; return null; };
    const carryOn = (seg, c) => {
      const out = [];
      let tt = Math.max(c.next, seg.t), stroke = c.stroke;
      while (tt < seg.t + seg.dur - 1e-4 && out.length < 400) {
        out.push({ ...seg, t: tt, dur: c.step, pluck: true, stroke, vel: c.vel * (0.8 + Math.random() * 0.12), kind: "riz", main: true, rizStep: c.step });
        tt += c.step + (Math.random() - 0.5) * 0.008; stroke = stroke === "rast" ? "chap" : "rast";
      }
      if (!out.length) return { segs: [{ ...seg, pluck: false, stroke: "none", kind: "riz", main: true }], next: c.next, stroke };
      const last = out[out.length - 1]; last.dur = seg.t + seg.dur - last.t;
      for (const o of out) { o.rizFrom = seg.t; o.rizTo = seg.t + seg.dur; }
      return { segs: out, next: last.t + c.step, stroke };
    };
    // a change of speed over a passage (<< … >>[tempo "rit."]: a <dir type="radif-tempo-change">): gradually slower to its
    // end for rit., rall., allarg. …, faster for accel. …, from the speed at its start; other words change nothing
    const slow = {};
    for (const d of P.els(P.doc, "dir")) {
      if (d.getAttribute("type") !== "radif-tempo-change") continue;
      const a = written[P.ref(d, "startid")], b = written[P.ref(d, "endid")], w = (d.textContent || "").toLowerCase();
      const to = /rit|rall|allarg|calando|morendo|smorz|slent/.test(w) ? 1.5 : /accel|string|stretto|affrett|mosso/.test(w) ? 0.67 : 1;
      if (a == null || b == null || to === 1) continue;
      for (let i = a; i <= b; i++) { const id = S.seq[i] && S.seq[i].id; if (id) slow[id] = 1 + (to - 1) * (b > a ? (i - a) / (b - a) : 1); }
    }
    let baseBeat = beatSec;
    const plays = []; // each time a measure begins to sound: its time and speed, for its second voice
    let lastPlay = null;
    for (let i = 0; i < order.length; i++) {
      const it = order[i];
      if (tempoAt[it.src]) baseBeat = 60 / (tempoAt[it.src] * scale);
      beatSec = baseBeat * (slow[it.src] || 1); ctx.beatSec = beatSec;
      if (!it.grace && it.measure && Math.abs(it.beat - it.measure.start) < 1e-9 && (!lastPlay || lastPlay.m !== it.measure || it.beat <= lastPlay.beat)) {
        // a note tied over from the bar before has sounded already: the measure began that much earlier
        let held = 0;
        if (it.kind === "note" && tiedTo.has(it.src)) { let j = it.src; held = it.beats; while (A.ties[j] && S.byId[A.ties[j]]) { j = A.ties[j]; held += S.byId[j].beats; } }
        lastPlay = { m: it.measure, beat: it.beat, t: t - held * beatSec, beatSec, shift: it.shift || 0 }; plays.push(lastPlay);
      } else if (lastPlay && it.measure === lastPlay.m) lastPlay.beat = it.beat;
      if (it.kind === "note" && tiedTo.has(it.src)) continue;
      if (it.ftremSkip) continue; // the second note of a riz{A B}: played in the first's alternation
      if (it.kind !== "note") {
        alt = "rast";
        if (it.beats > 0) { events.push({ t, dur: it.beats * beatSec, damp: true, src: it.src }); t += it.beats * beatSec; }
        continue;
      }
      // pitch, moved by a repeat
      let pn = { pname: it.pname, oct: it.oct, accid: it.accid };
      if (it.shift) { const p = stepFrom(pn, it.shift); pn = { ...p, accid: keyAcc(p.pname) }; }
      // duration, through ties
      let beats = it.beats, j = it.src;
      while (A.ties[j] && S.byId[A.ties[j]]) { j = A.ties[j]; beats += S.byId[j].beats; }
      let dur = beats * beatSec;
      if (it.grace) dur = graceLen;
      const ctls = it.controls || [];
      if (ctls.some((c) => c.name === "fermata")) dur *= G.western.fermata.length;
      if (A.dyn[it.src] && G.western.dynam[A.dyn[it.src]]) level = G.western.dynam[A.dyn[it.src]];
      // stroke: the note's own, a stroke held over a passage, or the default by beat position
      const strokeTok = it.classes.find((c) => c.startsWith("st.")) || (ctls.find((c) => c.name === "dir" && c.T.some((x) => x.startsWith("st."))) || { T: [] }).T.find((x) => x.startsWith("st."));
      let stroke;
      if (forceStroke && !it.grace) { stroke = forceStroke; forceStroke = null; }
      else if (strokeTok) stroke = { "st.rast": "rast", "st.chap": "chap", "st.nostroke": "none" }[strokeTok];
      else if (it.grace) stroke = "none";
      else if (free) stroke = beats >= 1 ? "rast" : alt;
      else {
        const pos = it.beat - it.measure.start;
        stroke = Math.abs(pos - Math.round(pos)) < 1e-6 ? "rast" : "chap";
      }
      if (!it.grace) alt = stroke === "rast" ? "chap" : "rast";
      let vel = (stroke === "none" ? st["st.nostroke"].velocity : stroke === "chap" ? st["st.chap"].velocity : st["st.rast"].velocity) * level;
      for (const a of it.artic) if (G.western.artic[a] && G.western.artic[a].velocity) vel *= G.western.artic[a].velocity;
      const start = it.grace ? Math.max(0, t - it.graceBefore * graceLen) : t;
      let segs;
      if (rizCarry && !it.grace) {
        const r = carryOn({ ...it, ...pn, t: start, dur, vel, stroke: "none", src: it.src }, rizCarry);
        segs = r.segs;
        rizCarry = rizCarry.endSrc === it.src ? null : { ...rizCarry, next: r.next, stroke: r.stroke };
      } else segs = realize({ ...it, ...pn, t: start, dur: it.grace ? dur : dur, ownDur: it.beats * beatSec, vel, stroke, src: it.src }, ctx, G, choices);
      const rz = segs.filter((x) => x.kind === "riz" && x.pluck);
      if (!rizCarry && !it.grace && it.classes.includes("cs.riz.long") && rz.length) {
        const slur = ctls.find((c) => c.name === "slur" && (c.el.getAttribute("startid") || "").replace(/^#/, "") === it.src);
        const endSrc = slur ? (slur.el.getAttribute("endid") || "").replace(/^#/, "") : nextNoteSrc(i);
        const last = rz[rz.length - 1];
        if (endSrc && endSrc !== it.src) rizCarry = { endSrc, step: last.rizStep, next: last.t + last.rizStep, stroke: last.stroke === "rast" ? "chap" : "rast", vel: rz[0].vel };
      }
      let length = 1;
      for (const a of it.artic) if (G.western.artic[a] && G.western.artic[a].length) length = Math.min(length, G.western.artic[a].length);
      for (const s of segs) {
        s.cents = absCents(s, T) + octShift;
        if (length < 1 && s === segs[segs.length - 1]) s.stop = s.t + s.dur * length;
      }
      if (A.gliss[it.src] && S.byId[A.gliss[it.src]]) {
        const to = S.byId[A.gliss[it.src]];
        const last = segs[segs.length - 1];
        last.slide = { to: absCents(to, T) + octShift, from: last.t + last.dur * (1 - G.western.gliss.slide) };
      }
      if (it.chordWith && it.chordWith.length && segs.length) {
        const f = { ...segs[0] };
        // an arpeggio (the zakhmeh): the chord rolled from its lowest note up, the top note (with its gesture) last
        const roll = (it.controls || []).some((c) => c.name === "arpeg") ? Math.min(0.04, f.dur / (it.chordWith.length + 2)) : 0;
        it.chordWith.forEach((q, i) => { const e = { ...f, ...q, vib: null, slide: null, t: f.t + i * roll, dur: f.dur - i * roll }; e.cents = absCents(e, T) + octShift; segs.push(e); });
        if (roll) { const k = it.chordWith.length * roll; segs[0].t += k; segs[0].dur -= k; }
      }
      events.push(...segs);
      if (segs.length && segs[segs.length - 1].nextStroke) forceStroke = segs[segs.length - 1].nextStroke;
      if (!it.grace) t += dur;
    }
    // the second voice (& in the text): each of its notes from its own beat in the measure, each time the measure sounds;
    // held through its ties, with its own signs; struck as a stroke on the beat
    for (const pl of plays) for (const it of pl.m.voice2 || []) {
      if (it.kind !== "note" || it.grace || tiedTo.has(it.id)) continue;
      let beats = it.beats, j = it.id;
      while (A.ties[j] && S.byId[A.ties[j]]) { j = A.ties[j]; beats += S.byId[j].beats; }
      let pn = { pname: it.pname, oct: it.oct, accid: it.accid };
      if (pl.shift) { const p = stepFrom(pn, pl.shift); pn = { ...p, accid: keyAcc(p.pname) }; }
      const t0 = pl.t + (it.beat - pl.m.start) * pl.beatSec, dur = beats * pl.beatSec;
      const strokeTok = it.classes.find((c) => c.startsWith("st."));
      const stroke = strokeTok ? { "st.rast": "rast", "st.chap": "chap", "st.nostroke": "none" }[strokeTok] : "rast";
      const vel = (stroke === "none" ? st["st.nostroke"].velocity : stroke === "chap" ? st["st.chap"].velocity : st["st.rast"].velocity) * G.western.dynam.mf;
      const segs = realize({ ...it, ...pn, t: t0, dur, ownDur: it.beats * pl.beatSec, vel, stroke, src: it.id, copy: false }, { ...ctx, beatSec: pl.beatSec }, G, choices);
      if (it.chordWith && it.chordWith.length && segs.length) { const f = { ...segs[0] }; it.chordWith.forEach((q) => segs.push({ ...f, ...q, vib: null, slide: null })); }
      for (const s of segs) { s.cents = absCents(s, T) + octShift; s.voice = 2; }
      events.push(...segs);
    }
    events.sort((a, b) => a.t - b.t);
    return { events, duration: t, beatSec, tuning: T };
  }

  // ------------------------------------------------------------------ MEI with a hidden gesture staff
  const POW = [16, 8, 4, 2, 1, 0.5, 0.25, 0.125, 0.0625, 0.03125]; // beats of dur 1/4 … 128 (and breve)
  const DUR_OF = { 16: "long", 8: "breve", 4: "1", 2: "2", 1: "4", 0.5: "8", 0.25: "16", 0.125: "32", 0.0625: "64", 0.03125: "128" };
  const Q = 0.03125;
  const q = (b) => Math.round(b / Q) * Q;
  function pieces(b) { // a length in beats as a sum of plain durations
    const out = [];
    b = q(b);
    for (const p of POW) while (b >= p - 1e-9) { out.push(p); b -= p; }
    return out;
  }
  function dotted(b) { // the closest single (dotted) duration, for @dur.ges
    let best = null;
    for (const p of POW) for (const dots of [0, 1, 2, 3]) {
      const v = p * (2 - Math.pow(0.5, dots));
      if (!best || Math.abs(v - b) < Math.abs(best.v - b)) best = { v, dur: DUR_OF[p], dots };
    }
    return best;
  }
  // Verovio (6.x) plays this as written: @dur.ges moves the later notes and the spacing, hidden staves keep their
  // height, fTrem and <trill> are not played. So the performance goes in hidden layers 2 and 3 of the same staff:
  // the written note is kept, at @vel 1; patterns are plain notes, riz is a bTrem, and a trill is two bTrems, the
  // upper one a sixty-fourth later. A second layer turns Verovio's stems, so the written notes keep theirs (@stem.dir).
  function gestureMei(mei, G, opts = {}) {
    const P = parse(mei), { doc, NS, els } = P;
    const bpm = opts.bpm || G.tempo.beats_per_minute, beatSec = 60 / bpm;
    // one speed here: the hidden layers are written in beats, and Verovio follows the <tempo> marks itself
    const R = perform(doc, G, { ...opts, bpm, expandRepeats: false, noTempoMarks: true });
    const S = sequence(P);
    const toBeat = (sec) => sec / beatSec;
    const midiVel = (v) => Math.max(2, Math.min(127, Math.round(20 + 85 * (v || 0.8))));
    // @vel belongs to notes: a chord's goes on each of its notes
    const setVel = (el, v) => { for (const n of el.localName === "chord" ? Array.from(el.children).filter((x) => x.localName === "note") : [el]) n.setAttribute("vel", String(v)); };
    const bySrc = {};
    for (const e of R.events) if (!e.damp) (bySrc[e.src] = bySrc[e.src] || []).push(e);
    // runs per measure: [{layer, beat, beats, make(layer)}]
    const runs = new Map();
    const add = (ms, r) => { if (!runs.has(ms)) runs.set(ms, []); runs.get(ms).push(r); };
    const measureAt = (b) => S.measures.find((m) => b >= q(m.start) - 1e-9 && b < q(m.end) - 1e-9) || S.measures[S.measures.length - 1];
    for (const [src, segs] of Object.entries(bySrc)) {
      const it = S.byId[src];
      if (!it) continue;
      segs.sort((a, b) => a.t - b.t);
      const first = segs[0];
      const plain = segs.length === 1 && Math.abs(toBeat(first.t) - it.beat) < 0.02 && first.pname === it.pname && String(first.oct) === String(it.oct);
      if ((plain || it.grace) && !opts.all) { setVel(it.el, midiVel(first.vel)); continue; }
      setVel(it.el, 1);
      // group the segments into runs of one kind
      const groups = [];
      for (const sg of segs) {
        const g = groups[groups.length - 1];
        if (g && g.kind === sg.kind && (sg.kind === "riz" || sg.kind === "trill")) g.segs.push(sg);
        else groups.push({ kind: sg.kind, segs: [sg] });
      }
      for (const g of groups) {
        const b0 = q(toBeat(g.segs[0].t));
        const last = g.segs[g.segs.length - 1];
        const span = Math.max(Q, q(toBeat(last.t + last.dur)) - b0);
        const meta = { src, label: last.label || "", vel: midiVel(g.segs[0].vel) };
        const ms = measureAt(b0);
        if (g.kind === "riz") add(ms, { layer: 2, beat: b0, beats: span, el: (b) => trem(g.segs[0], b, meta) });
        else if (g.kind === "trill" && !opts.all) {
          const sixty4 = 0.0625;
          add(ms, { layer: 2, beat: b0, beats: span, el: (b) => trem(g.segs[0], b, meta) });
          if (span > sixty4 * 2) add(ms, { layer: 3, beat: b0 + sixty4, beats: span - sixty4, el: (b) => trem({ ...g.segs[0], ...g.segs[0].other }, b, meta) });
        } else for (const sg of g.segs) {
          const b = q(toBeat(sg.t)), d = Math.max(Q, q(toBeat(sg.dur)));
          add(measureAt(b), { layer: 2, beat: b, beats: d, el: (bb) => note(sg, bb, { ...meta, vel: midiVel(sg.pluck === false ? sg.vel * 0.7 : sg.vel) }) });
        }
      }
    }
    for (const it of Object.values(S.byId)) if (it.ftremSkip) setVel(it.el, 1); // sounds in the first note's riz
    const key = S.key;
    function noteEl(p, durStr, dots, meta) {
      const n = doc.createElementNS(NS, "note");
      n.setAttribute("pname", p.pname); n.setAttribute("oct", String(p.oct)); n.setAttribute("dur", durStr);
      if (dots) n.setAttribute("dots", String(dots));
      const a = p.accid === "kf" || p.accid === "sf" ? "f" : p.accid || null;
      if (a !== (key[p.pname] || null)) n.setAttribute("accid.ges", a || "n");
      else if (a) n.setAttribute("accid.ges", a);
      n.setAttribute("vel", String(meta.vel)); n.setAttribute("type", "radif-gesture"); n.setAttribute("corresp", "#" + meta.src);
      n.setAttribute("stem.len", "0"); // a hidden stem would push the signs below the written notes further down
      if (meta.label) n.setAttribute("label", meta.label);
      return n;
    }
    // a value as one (dotted) duration, or as several when no single one fits
    function values(b) {
      const d = dotted(b);
      return Math.abs(d.v - b) < 1e-6 ? [d] : pieces(b).map((p) => ({ v: p, dur: DUR_OF[p], dots: 0 }));
    }
    // a stroke that no single value fits is written as several notes tied together, so it sounds once
    function note(p, b, meta) {
      const v = values(b);
      return v.map((d, i) => { const n = noteEl(p, d.dur, d.dots, meta); if (v.length > 1) n.setAttribute("tie", i === 0 ? "i" : i === v.length - 1 ? "t" : "m"); return n; });
    }
    function trem(p, b, meta) {
      return values(b).map((d) => {
        const t = doc.createElementNS(NS, "bTrem");
        t.setAttribute("unitdur", "32");
        t.appendChild(noteEl(p, d.dur, d.dots, meta));
        return t;
      });
    }
    function spaces(layer, b) { for (const p of pieces(b)) { const s = doc.createElementNS(NS, "space"); s.setAttribute("dur", DUR_OF[p]); layer.appendChild(s); } }
    // the written notes keep the stems Verovio gives one layer: down from the middle line up (treble clef)
    const mid = 4 * 7 + STEPS.indexOf("b");
    const pos = (n) => +n.getAttribute("oct") * 7 + STEPS.indexOf(n.getAttribute("pname"));
    for (const [ms, list] of runs) {
      const staff = Array.from(ms.el.children).find((c) => c.localName === "staff");
      const l1 = staff && Array.from(staff.children).find((c) => c.localName === "layer");
      if (!l1) continue;
      // a written second voice (&) has its own layer: the hidden ones come after it, and Verovio's stems for two voices stay
      const written = Array.from(staff.children).filter((c) => c.localName === "layer" && c.getAttribute("type") !== "radif-gesture").length;
      if (written === 1) for (const n of Array.from(l1.getElementsByTagNameNS(NS, "note"))) {
        if (n.hasAttribute("stem.dir") || n.hasAttribute("grace") || n.closest && n.closest("beam")) continue;
        n.setAttribute("stem.dir", pos(n) >= mid ? "down" : "up");
      }
      if (written === 1) for (const bm of Array.from(l1.getElementsByTagNameNS(NS, "beam"))) {
        const ns = Array.from(bm.getElementsByTagNameNS(NS, "note")).filter((n) => !n.hasAttribute("grace"));
        if (!ns.length) continue;
        const far = ns.reduce((m, n) => (Math.abs(pos(n) - mid) > Math.abs(m) ? pos(n) - mid : m), 0);
        const dir = far >= 0 ? "down" : "up";
        for (const n of ns) if (!n.hasAttribute("stem.dir")) n.setAttribute("stem.dir", dir);
      }
      const end = q(ms.end);
      for (const L of [2, 3]) {
        const mine = list.filter((r) => r.layer === L).sort((a, b) => a.beat - b.beat);
        if (!mine.length) continue;
        const layer = doc.createElementNS(NS, "layer");
        layer.setAttribute("n", String(written + L - 1)); layer.setAttribute("visible", "false"); layer.setAttribute("type", "radif-gesture");
        let cur = q(ms.start);
        for (const r of mine) {
          if (r.beat < cur - 1e-9) continue;
          const b = Math.min(r.beats, end - r.beat);
          if (b < Q - 1e-9) continue;
          if (r.beat > cur) spaces(layer, r.beat - cur);
          for (const e of r.el(q(b))) layer.appendChild(e);
          cur = r.beat + q(b);
        }
        if (end > cur + 1e-9) spaces(layer, end - cur);
        staff.appendChild(layer);
      }
    }
    // with a hidden layer beside them Verovio draws the written notes as an upper voice, slurs over them; a slur keeps
    // the side a single voice gives it, away from the notes' stems
    const byXml = {};
    for (const el of els(doc, "note")) { const id = P.idOf(el); if (id) byXml[id] = el; }
    for (const ms of runs.keys()) for (const c of Array.from(ms.el.children)) {
      if ((c.localName !== "slur" && c.localName !== "phrase") || c.hasAttribute("curvedir")) continue;
      const dirs = ["startid", "endid"].map((k) => { const n = byXml[P.ref(c, k)]; return n && n.getAttribute("stem.dir"); });
      if (dirs[0] && dirs[0] === dirs[1]) c.setAttribute("curvedir", dirs[0] === "up" ? "below" : "above");
    }
    return new XMLSerializer().serializeToString(doc);
  }

  // ------------------------------------------------------------------ recorded tars: one set per folder
  // (samples/tar: Berklee BISA, CC BY; samples/persa: Persa.sf2). SAMPLES.list is the set in use.
  const SAMPLES = { list: null, base: null }, SETS = {};
  function loadSamples(base, ctx) {
    const set = SETS[base] || (SETS[base] = { list: null, loading: null });
    if (set.list) { SAMPLES.list = set.list; SAMPLES.base = base; return Promise.resolve(set.list); }
    if (!set.loading) set.loading = (async () => {
      const m = await (await fetch(base + "manifest.json")).json();
      const list = await Promise.all(m.samples.map(async (sm) => {
        const ab = await (await fetch(base + sm.file)).arrayBuffer();
        const buf = await new Promise((res, rej) => { const pr = ctx.decodeAudioData(ab, res, rej); if (pr && pr.then) pr.then(res, rej); });
        return { ...sm, buf };
      }));
      set.list = list;
      return list;
    })().catch((e) => { set.loading = null; throw e; });
    return set.loading.then((list) => { SAMPLES.list = list; SAMPLES.base = base; return list; });
  }
  // a set already loaded is put in use at once; false if it is not loaded yet
  const useSamples = (base) => { const set = SETS[base]; if (!set || !set.list) return false; SAMPLES.list = set.list; SAMPLES.base = base; return true; };
  const samplesReady = (base) => (base ? !!(SETS[base] && SETS[base].list) : !!SAMPLES.list);

  // ------------------------------------------------------------------ the tar
  // A plucked string (Karplus-Strong with a fractional all-pass), a course of two strings slightly apart,
  // the plectrum's click, and a body filter for the skin. Each pitch is computed once and kept.
  class Tar {
    constructor(ctx, out, opts = {}) {
      this.ctx = ctx;
      this.recorded = !!opts.recorded;
      this.cache = new Map();
      const c = ctx;
      const hp = c.createBiquadFilter(); hp.type = "highpass"; hp.frequency.value = 85;
      const body = c.createBiquadFilter(); body.type = "peaking"; body.frequency.value = 240; body.Q.value = 1.1; body.gain.value = 3;
      const skin = c.createBiquadFilter(); skin.type = "peaking"; skin.frequency.value = 1450; skin.Q.value = 1.3; skin.gain.value = 4.5;
      const bite = c.createBiquadFilter(); bite.type = "peaking"; bite.frequency.value = 3300; bite.Q.value = 1.6; bite.gain.value = 2.5;
      const lp = c.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 9500; lp.Q.value = 0.5;
      const comp = c.createDynamicsCompressor(); comp.threshold.value = -14; comp.ratio.value = 3; comp.attack.value = 0.004; comp.release.value = 0.2;
      this.master = c.createGain(); this.master.gain.value = 1.5;
      this.input = c.createGain();
      this.input.connect(hp); hp.connect(body); body.connect(skin); skin.connect(bite); bite.connect(lp);
      const verb = c.createConvolver(); verb.buffer = this.room(1.3);
      const wet = c.createGain(); wet.gain.value = 0.16;
      lp.connect(comp); lp.connect(verb); verb.connect(wet); wet.connect(comp);
      comp.connect(this.master); this.master.connect(out || c.destination);
      // recordings need no body filter: straight to the room and the compressor
      this.direct = c.createGain(); this.direct.gain.value = 0.55;
      this.direct.connect(comp); this.direct.connect(verb);
    }
    room(sec) {
      const c = this.ctx, n = Math.floor(c.sampleRate * sec), b = c.createBuffer(2, n, c.sampleRate);
      for (let ch = 0; ch < 2; ch++) { const d = b.getChannelData(ch); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 3.2) * (i < c.sampleRate * 0.01 ? i / (c.sampleRate * 0.01) : 1); }
      return b;
    }
    // one plucked note at an exact pitch (cents above MIDI 0 × 100)
    buffer(cents, pluck, single, variant = 0, dull = false) {
      const key = cents + (pluck ? "p" : "l") + (single ? "s" : "c") + variant + (dull ? "d" : "");
      if (this.cache.has(key)) return this.cache.get(key);
      const sr = this.ctx.sampleRate;
      const f0 = 440 * Math.pow(2, (cents / 100 - 69) / 12);
      const midi = cents / 100;
      const t60 = Math.max(1.2, Math.min(3.4, 3.2 - (midi - 52) * 0.05));
      const secs = Math.min(3.4, t60 + 0.3);
      const len = Math.floor(sr * secs);
      const out = new Float32Array(len);
      const strings = single ? [0] : [-1.4, 1.6];
      for (const det of strings) {
        const f = f0 * Math.pow(2, det / 1200);
        const N = sr / f, S = 0.38;
        const Ni = Math.max(2, Math.floor(N - S - 0.15));
        const D = N - S - Ni, C = (1 - D) / (1 + D);
        // the loss filter also damps the fundamental a little; that is given back so it dies away in t60
        const w = 2 * Math.PI * f / sr, H = Math.sqrt(1 - 2 * S * (1 - S) * (1 - Math.cos(w)));
        const g = Math.min(0.99995, Math.pow(0.001, 1 / (f * t60)) / H);
        const line = new Float32Array(Ni);
        // excitation: noise, softened (left hand) or bright (plectrum), shaped by where the string is struck
        const a = pluck ? (dull ? 0.34 : 0.18) : 0.75;
        let lpPrev = 0;
        const raw = new Float32Array(Ni);
        for (let i = 0; i < Ni; i++) { lpPrev = (1 - a) * (Math.random() * 2 - 1) + a * lpPrev; raw[i] = lpPrev; }
        const P = Math.max(1, Math.round((0.12 + variant * 0.012) * Ni)); // each variant is struck at a slightly different point
        let mean = 0;
        for (let i = 0; i < Ni; i++) { line[i] = raw[i] - (i >= P ? raw[i - P] : 0); mean += line[i]; }
        mean /= Ni;
        for (let i = 0; i < Ni; i++) line[i] -= mean;
        let idx = 0, prev = 0, apX = 0, apY = 0;
        const amp = pluck ? 1 : 0.55;
        for (let n = 0; n < len; n++) {
          const x = line[idx];
          const lpOut = g * ((1 - S) * x + S * prev);
          prev = x;
          const y = C * lpOut + apX - C * apY;
          apX = lpOut; apY = y;
          line[idx] = y;
          idx = idx + 1 === Ni ? 0 : idx + 1;
          out[n] += x * amp / strings.length;
        }
      }
      if (pluck) { // the plectrum's click (softer on the way up)
        const cl = Math.floor(sr * 0.004);
        let p = 0;
        for (let i = 0; i < cl; i++) { const w = Math.random() * 2 - 1; out[i] += (w - p) * (dull ? 0.2 : 0.35) * (1 - i / cl); p = w; }
      }
      let peak = 0;
      for (let i = 0; i < Math.min(len, sr * 0.2); i++) peak = Math.max(peak, Math.abs(out[i]));
      const k = peak > 0 ? 0.9 / peak : 1;
      for (let i = 0; i < len; i++) out[i] *= k;
      // a short fade at the end
      const fade = Math.floor(sr * 0.05);
      for (let i = 0; i < fade; i++) out[len - 1 - i] *= i / fade;
      const b = this.ctx.createBuffer(1, len, sr);
      b.copyToChannel ? b.copyToChannel(out, 0) : b.getChannelData(0).set(out);
      this.cache.set(key, b);
      return b;
    }
    // stop what sounds, at time 'at', over 'tau' seconds
    choke(at, tau) {
      for (const v of this.voices || []) {
        v.gain.gain.cancelScheduledValues(at);
        v.gain.gain.setTargetAtTime(0, at, tau);
        try { v.src.stop(at + tau * 8); } catch (e) {}
      }
      this.voices = [];
    }
    // the pitch curve of a note, in cents from 'base': a tiny rise at a hard pluck, vibrato, a slide
    curveOf(e, base, dur, pluck, v) {
      const N = Math.max(2, Math.ceil(dur * 100) + 1), curve = new Float32Array(N);
      let moving = false;
      for (let i = 0; i < N; i++) {
        const tt = (i / (N - 1)) * dur;
        let d = base;
        if (pluck && !this.recorded) d += 6 * v * Math.exp(-tt / 0.05);
        if (e.vib) {
          const ramp = Math.min(1, Math.max(0, (tt - e.vib.delay) / 0.15)), sn = Math.sin(2 * Math.PI * e.vib.rate * tt);
          const [lo, hi] = e.vib.range;
          d += ramp * e.vib.depth * (lo + (hi - lo) * (sn + 1) / 2);
        }
        if (e.slide && e.t + tt >= e.slide.from) {
          const k = Math.min(1, (e.t + tt - e.slide.from) / Math.max(0.01, e.t + dur - e.slide.from));
          d += (e.slide.to - e.cents) * k * k;
        }
        curve[i] = d;
        if (Math.abs(d) > 0.01) moving = true;
      }
      return moving ? curve : null;
    }
    // a recorded note: the nearest sample of its kind, retuned to the exact pitch (koron and sori included)
    sampled(e, when) {
      const c = this.ctx;
      // every stroke is struck on its own (riz and dorrāb are written out in gestures.json); only single plucks are used
      const kind = "pluck";
      // a set with recorded riz (Persa) plays riz from the recording: one riz recording from the chain's first
      // stroke to its end (from the middle of it when playback starts inside the chain)
      const rizPool = e.kind === "riz" && e.rizFrom != null ? SAMPLES.list.filter((x) => x.kind === "riz") : [];
      if (rizPool.length) { this.rizRecorded(e, when, rizPool); return; }
      let pool = SAMPLES.list.filter((x) => x.kind === kind);
      if (!pool.length) pool = SAMPLES.list;
      const byDist = pool.slice().sort((a, b) => Math.abs(a.cents - e.cents) - Math.abs(b.cents - e.cents));
      // always the nearest recording: a farther one, retuned by several semitones, brings its own ringing strings at
      // wrong pitches (D5's chap strokes came from Gb5, four semitones down, and sounded metallic). Quick and chap
      // strokes are told apart by tone instead: a little duller, and started a few ms into the pluck
      const sm = byDist[0];
      const altI = e.quick || (e.kind === "riz" && e.stroke === "chap" ? 1 : 0);
      const pluck = e.pluck !== false;
      // the same pitch struck again rings a moment under the new stroke instead of being cut off
      const again = this.voices && this.voices.length && this.voices[0].cents === Math.round(e.cents);
      // riz, chosen by ear on the comparison page (/riz/: 45 ms in; 90 ms a stroke; 2026-10-29): the stroke before rings on a moment
      // under the new one, and each stroke after the first starts about 45 ms into the recording, past the pick's
      // attack (the string is already moving), faded in over 4 ms
      const rizAgain = e.kind === "riz" && again;
      if (!(this.voices && this.voices.length && Math.abs(this.voices[0].when - when) < 1e-3)) this.choke(when, rizAgain ? 0.06 : again && pluck ? 0.04 : pluck ? 0.015 : 0.008);
      const src = c.createBufferSource(); src.buffer = sm.buf;
      const gain = c.createGain();
      const v = Math.max(0.05, Math.min(1.4, e.vel || 0.8));
      let level = pluck ? Math.pow(v, 1.3) : 0.5 * Math.pow(Math.max(v, 0.3), 1.1);
      if (pluck && e.stroke === "chap") level *= 0.86;
      const dur = Math.max(0.03, e.dur);
      if (rizAgain) { gain.gain.setValueAtTime(0, when); gain.gain.linearRampToValueAtTime(level, when + 0.004); }
      else if (pluck) gain.gain.setValueAtTime(level, when);
      else { gain.gain.setValueAtTime(0, when); gain.gain.linearRampToValueAtTime(level, when + 0.012); } // left hand: no pluck
      const curve = this.curveOf(e, e.cents - sm.cents, dur, pluck, v);
      if (curve) { try { src.detune.setValueCurveAtTime(curve, when, dur); } catch (err) { src.detune.value = e.cents - sm.cents; } }
      else src.detune.value = e.cents - sm.cents;
      if (rizAgain && !curve) src.detune.value += (Math.random() - 0.5) * 6; // no two strokes exactly alike
      if (pluck && (altI || e.stroke === "chap")) {
        const dull = c.createBiquadFilter(); dull.type = "lowpass"; dull.frequency.value = 3800; dull.Q.value = 0.5;
        src.connect(dull); dull.connect(gain);
      } else src.connect(gain);
      gain.connect(this.direct);
      src.start(when, rizAgain ? 0.045 + Math.random() * 0.004 : pluck ? (altI ? 0.002 * altI : 0) : 0.035);
      if (e.stop) gain.gain.setTargetAtTime(0, when + (e.stop - e.t), 0.02);
      (this.voices = this.voices || []).push({ src, gain, when, cents: Math.round(e.cents) });
      src.onended = () => { try { src.disconnect(); gain.disconnect(); } catch (err) {} };
    }
    rizRecorded(e, when, pool) {
      const c = this.ctx;
      if (this.rizUntil && this.rizKey === e.rizFrom && when < this.rizUntil - 1e-3) return; // the recording is already sounding
      const sm = pool.slice().sort((a, b) => Math.abs(a.cents - e.cents) - Math.abs(b.cents - e.cents))[0];
      const into = Math.max(0, e.t - e.rizFrom), dur = Math.max(0.05, e.rizTo - e.t);
      this.rizKey = e.rizFrom; this.rizUntil = when + dur;
      if (this.voices && this.voices.length) this.choke(when, 0.015);
      const src = c.createBufferSource(); src.buffer = sm.buf; src.detune.value = e.cents - sm.cents;
      const gain = c.createGain(), v = Math.max(0.05, Math.min(1.4, e.vel || 0.8));
      gain.gain.setValueAtTime(0, when); gain.gain.linearRampToValueAtTime(Math.pow(v, 1.3), when + (into ? 0.01 : 0.002));
      gain.gain.setTargetAtTime(0, when + dur, 0.06); // at the end of the riz the hand stops the string
      src.connect(gain); gain.connect(this.direct);
      src.start(when, into); src.stop(when + dur + 0.6);
      (this.voices = this.voices || []).push({ src, gain, when, cents: Math.round(e.cents) });
      src.onended = () => { try { src.disconnect(); gain.disconnect(); } catch (err) {} };
    }
    note(e, when) {
      const c = this.ctx;
      if (e.damp) { this.choke(when, 0.03); return; }
      if (this.recorded && SAMPLES.list) { this.sampled(e, when); return; }
      const rounded = Math.round(e.cents);
      const pluck = e.pluck !== false;
      // strokes take turns among four versions of the string, and the left stroke is a little duller
      this.rr = ((this.rr || 0) + 1) % 4;
      const buf = this.buffer(rounded, pluck, !!e.single, pluck ? this.rr : 0, e.stroke === "chap");
      // a new note stops the one sounding, except notes struck together (a chord)
      // the same string struck again (riz) keeps ringing a moment under the new stroke
      const again = this.voices && this.voices.length && this.voices[0].cents === rounded;
      if (!(this.voices && this.voices.length && Math.abs(this.voices[0].when - when) < 1e-3)) this.choke(when, again && pluck ? 0.03 : pluck ? 0.012 : 0.006);
      const src = c.createBufferSource(); src.buffer = buf;
      const gain = c.createGain();
      const v = Math.max(0.05, Math.min(1.4, e.vel || 0.8));
      const level = (pluck ? Math.pow(v, 1.4) * (again && e.kind === "riz" ? 0.85 : 1) : 0.5 * Math.pow(Math.max(v, 0.3), 1.2)) * 0.6;
      gain.gain.setValueAtTime(level, when);
      // pitch: a tiny rise at a hard pluck, vibrato, a slide to the next note
      const dur = Math.max(0.03, e.dur);
      const N = Math.max(2, Math.ceil(dur * 100) + 1);
      const curve = new Float32Array(N);
      let moving = false;
      for (let i = 0; i < N; i++) {
        const tt = (i / (N - 1)) * dur;
        let d = 0;
        if (pluck) d += 6 * v * Math.exp(-tt / 0.05);
        if (e.vib) {
          const ramp = Math.min(1, Math.max(0, (tt - e.vib.delay) / 0.15));
          const s = Math.sin(2 * Math.PI * e.vib.rate * tt);
          const [lo, hi] = e.vib.range;
          d += ramp * e.vib.depth * (lo + (hi - lo) * (s + 1) / 2);
        }
        if (e.slide && e.t + tt >= e.slide.from) {
          const k = Math.min(1, (e.t + tt - e.slide.from) / Math.max(0.01, e.t + dur - e.slide.from));
          d += (e.slide.to - e.cents) * k * k;
        }
        curve[i] = d + (e.cents - rounded);
        if (Math.abs(curve[i]) > 0.01) moving = true;
      }
      if (moving) { try { src.detune.setValueCurveAtTime(curve, when, dur); } catch (err) { src.detune.value = e.cents - rounded; } }
      src.connect(gain); gain.connect(this.input);
      src.start(when);
      if (e.stop) { gain.gain.setTargetAtTime(0, when + (e.stop - e.t), 0.02); }
      (this.voices = this.voices || []).push({ src, gain, when, cents: rounded });
      src.onended = () => { try { src.disconnect(); gain.disconnect(); } catch (err) {} };
    }
  }

  // plays the events from 'from' to 'to' (seconds); onNote(src) as each note begins, onEnd(natural) at the end.
  // opts.cache keeps the computed strings between plays, so a replay starts at once.
  function player(ctx, events, opts = {}) {
    const tar = new Tar(ctx, opts.out, { recorded: opts.recorded });
    if (opts.cache) tar.cache = opts.cache;
    const from = opts.from || 0;
    const to = opts.to ?? Infinity;
    const list = events.filter((e) => e.t >= from - 1e-6 && e.t < to - 1e-6);
    const t0 = ctx.currentTime + 0.1 - from;
    let i = 0, stopped = false, raf = null, cur = null;
    if (!(tar.recorded && SAMPLES.list)) for (const e of list.slice(0, 40)) if (!e.damp) for (let v = 0; v < (e.pluck !== false ? 4 : 1); v++) tar.buffer(Math.round(e.cents), e.pluck !== false, !!e.single, v, e.stroke === "chap");
    const end = Math.min(to, list.reduce((m, e) => Math.max(m, e.t + e.dur), from));
    const tail = isFinite(to) ? 0.05 : 0.6;
    // the timer schedules ahead and notices the end (animation frames stop when the window is hidden)
    const tick = () => {
      if (stopped) return;
      const now = ctx.currentTime - t0, horizon = now + 0.35;
      while (i < list.length && list[i].t <= horizon) { tar.note(list[i], t0 + list[i].t); i++; }
      if (now > end + tail) stop(true);
    };
    const timer = setInterval(tick, 40);
    tick();
    if (isFinite(to)) tar.choke(t0 + to, 0.04);
    const frame = () => {
      if (stopped) return;
      const now = ctx.currentTime - t0;
      let k = -1;
      for (let j = 0; j < list.length && list[j].t <= now; j++) if (!list[j].damp) k = j;
      const src = k >= 0 && now < list[k].t + list[k].dur + 0.05 ? list[k].src : null;
      if (src !== cur) { cur = src; opts.onNote && opts.onNote(src, now); }
      raf = requestAnimationFrame(frame);
    };
    if (typeof requestAnimationFrame !== "undefined") raf = requestAnimationFrame(frame);
    function stop(natural) {
      if (stopped) return;
      stopped = true;
      clearInterval(timer);
      if (raf) cancelAnimationFrame(raf);
      tar.master.gain.setTargetAtTime(0, ctx.currentTime, 0.02);
      setTimeout(() => { try { tar.master.disconnect(); } catch (e) {} }, 300);
      opts.onNote && opts.onNote(null);
      opts.onEnd && opts.onEnd(!!natural);
    }
    return { stop: () => stop(false), tar, now: () => ctx.currentTime - t0 };
  }

  // the notes in the order they are played, repeats written out: [{src (the written note's id), shift (scale steps,
  // for a repeat higher or lower), copy}], and the key; for Compare and Search
  function playedOrder(mei) {
    const P = parse(mei), S = sequence(P), A = attach(P, S);
    return { seq: expandRepeats(S, A).filter((it) => it.kind === "note").map((it) => ({ src: it.src, shift: it.shift || 0, copy: !!it.copy })), key: S.key };
  }
  // ------------------------------------------------------------------ MIDI file
  // The piece as played (perform's events: ornaments and repeats written out) as a standard MIDI file. koron and sori
  // sound as they do in the player: each note on a channel of its own bend (the usual ±2 semitones), so notes with
  // different bends that sound together never share a channel; a slide bends to its note. One beat is one second at
  // the tempo played (a tempo of 60), so the file keeps the player's timing exactly.
  const GM = { piano: 0, santur: 15, tar: 104, setar: 104, violin: 40, kamancheh: 110, ney: 73, voice: 52, tombak: 116, oud: 24, barbat: 24 };
  function toMidi(result, opts = {}) {
    const PPQ = 960, TICKS = PPQ; // a beat is a second
    const tick = (sec) => Math.max(0, Math.round(sec * TICKS));
    const chans = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15].map((c) => ({ c, free: 0, bend: 8192 }));
    const bendOf = (semis) => Math.max(0, Math.min(16383, Math.round(8192 + semis / 2 * 8192)));
    const ev = []; // [tick, order, bytes]
    for (const e of (result.events || []).filter((x) => x.cents != null && x.dur > 0).sort((a, b) => a.t - b.t)) {
      const m = e.cents / 100, key = Math.max(0, Math.min(127, Math.round(m))), b = bendOf(m - key);
      const t0 = tick(e.t), t1 = Math.max(t0 + 1, tick(e.t + e.dur));
      // a channel free at this time, with this bend if one is
      const free = chans.filter((c) => c.free <= t0);
      const ch = free.find((c) => c.bend === b) || free.sort((x, y) => x.free - y.free)[0] || chans.slice().sort((x, y) => x.free - y.free)[0];
      if (ch.bend !== b) { ev.push([t0, 1, [0xe0 | ch.c, b & 0x7f, b >> 7]]); ch.bend = b; }
      const vel = Math.max(1, Math.min(127, Math.round((e.vel > 1.5 ? e.vel / 127 : e.vel || 0.7) * 100)));
      ev.push([t0, 2, [0x90 | ch.c, key, vel]]);
      if (e.slide && e.slide.to != null) { // a slide: the bend moves to the note it reaches, in steps
        const from = Math.max(t0, tick(e.slide.from)), to = (e.slide.to / 100) - key, steps = 8;
        for (let i = 1; i <= steps; i++) { const bb = bendOf(Math.max(-2, Math.min(2, (m - key) + ((to - (m - key)) * i) / steps))); ev.push([from + Math.round((t1 - from) * i / steps) - 1, 1, [0xe0 | ch.c, bb & 0x7f, bb >> 7]]); ch.bend = bb; }
      }
      ev.push([t1, 0, [0x80 | ch.c, key, 0]]);
      ch.free = t1;
    }
    ev.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const prog = GM[(opts.instrument || "").toLowerCase()] ?? 104;
    const head = [[0, 0, [0xff, 0x51, 0x03, 0x0f, 0x42, 0x40]]]; // tempo 60: a beat is 1,000,000 µs
    if (opts.title) { const t = Array.from(new TextEncoder().encode(String(opts.title).slice(0, 120))); head.push([0, 0, [0xff, 0x03, t.length, ...t]]); }
    for (const c of chans) head.push([0, 0, [0xc0 | c.c, prog]], [0, 0, [0xe0 | c.c, 0, 64]]);
    const all = head.concat(ev);
    const vlq = (n) => { const out = [n & 0x7f]; while ((n >>= 7)) out.unshift((n & 0x7f) | 0x80); return out; };
    const track = [];
    let last = 0;
    for (const [t, , bytes] of all) { track.push(...vlq(Math.max(0, t - last)), ...bytes); last = Math.max(last, t); }
    track.push(0, 0xff, 0x2f, 0x00);
    const u32 = (n) => [(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255];
    return new Uint8Array([0x4d, 0x54, 0x68, 0x64, ...u32(6), 0, 0, 0, 1, PPQ >> 8, PPQ & 255, 0x4d, 0x54, 0x72, 0x6b, ...u32(track.length), ...track]);
  }

  // playedMei(mei, G, opts): the score with a staff under it that prints what is played (every note, the signs written
  // out: a riz as a tremolo, a trill or dorrab as its notes), so the written and the played can be read side by side.
  // The played staff is the last; it copies the first staff's clef and key, and is labelled "as played".
  function playedMei(mei, G, opts = {}) {
    const P = parse(gestureMei(mei, G, { ...opts, all: true })), { doc, NS, els } = P;
    const defs = els(doc, "staffDef");
    if (!defs.length) return mei;
    const n = String(Math.max(...defs.map((d) => +d.getAttribute("n") || 1)) + 1);
    const first = defs.find((d) => (d.getAttribute("n") || "1") === "1") || defs[0];
    const def = first.cloneNode(true);
    def.setAttribute("n", n); def.setAttribute("label", "as played");
    for (const k of Array.from(def.getElementsByTagNameNS(NS, "label"))) k.parentNode.removeChild(k);
    const grp = first.parentNode;
    if (grp.parentNode && grp.parentNode.localName === "staffGrp") grp.parentNode.appendChild(def);
    else if (grp.getAttribute("symbol")) { // a braced grand staff: the played staff goes after the brace
      const outer = doc.createElementNS(NS, "staffGrp");
      grp.parentNode.insertBefore(outer, grp); outer.appendChild(grp); outer.appendChild(def);
    } else grp.appendChild(def);
    for (const m of els(doc, "measure")) {
      const staves = Array.from(m.children).filter((c) => c.localName === "staff");
      const st = doc.createElementNS(NS, "staff"); st.setAttribute("n", n);
      let k = 0;
      for (const s of staves) for (const l of Array.from(s.children).filter((c) => c.localName === "layer" && c.getAttribute("type") === "radif-gesture")) {
        s.removeChild(l);
        if ((s.getAttribute("n") || "1") !== "1") continue;
        l.removeAttribute("visible"); l.setAttribute("n", String(++k)); st.appendChild(l);
      }
      if (!k) { const l = doc.createElementNS(NS, "layer"); l.setAttribute("n", "1"); l.appendChild(doc.createElementNS(NS, "mSpace")); st.appendChild(l); }
      const last = staves[staves.length - 1];
      if (last && last.nextSibling) m.insertBefore(st, last.nextSibling); else m.appendChild(st);
    }
    return new XMLSerializer().serializeToString(doc);
  }

  return { perform, gestureMei, playedMei, Tar, player, absCents, loadSamples, useSamples, samplesReady, playedOrder, toMidi };
});
