/* Pragati's question matcher (works in the browser and in node). Same rules as pragya/qa.py:
   1. clean the question: lower case, keep letters, marks, digits and @;
   2. find ideas: every word or phrase in faq.json "syn" (longest first, each word used once);
   3. score every answer: rarer ideas count more; answers whose "need" ideas are missing are skipped;
   4. best answer wins; close runners-up are offered as "did you mean";
   5. but if the best answer rests only on "weak" ideas and the question has a word we don't know,
      no answer: the guess becomes "did you mean". */
"use strict";
(function (root) {
  function clean(s) { return " " + String(s).toLowerCase().normalize("NFD").replace(/\u093C/g, "").replace(/[^\p{L}\p{M}\p{N}@]+/gu, " ").trim() + " "; }
  // Sound-alike spelling for the school bank ("बाहरत की राज्दानी" = "भारत की राजधानी"). Same as fold() in pragya/qa.py.
  const FOLD = { "ख": "क", "घ": "ग", "छ": "च", "झ": "ज", "ठ": "ट", "ढ": "ड", "थ": "त", "ध": "द", "फ": "प", "भ": "ब",
    "ण": "न", "ष": "स", "श": "स", "ी": "ि", "ू": "ु", "ई": "इ", "ऊ": "उ", "ँ": "ं", "ृ": "ि", "ऋ": "रि",
    "ै": "े", "ौ": "ो", "ऐ": "ए", "औ": "ओ", "ह": "", "्": "" };
  const ROMAN_FOLD = [["chh", "ch"], ["aa", "a"], ["ee", "i"], ["oo", "u"], ["bh", "b"], ["dh", "d"], ["th", "t"],
    ["kh", "k"], ["gh", "g"], ["ph", "p"], ["sh", "s"], ["w", "v"], ["z", "j"]];
  function fold(text) {
    let s = [...clean(text).split("्ह").join("\x01")].map((ch) => (ch in FOLD ? FOLD[ch] : ch)).join("").split("\x01").join("ह"); // चिन्ह ≠ चीन
    for (const [a, b] of ROMAN_FOLD) s = s.split(a).join(b);
    return " " + s.split(" ").filter(Boolean).join(" ") + " ";
  }
  function foldKb(kb) {
    const syn = {};
    for (const [k, v] of Object.entries(kb.syn || {})) syn[k] = v.map((w) => fold(w).trim());
    return Object.assign({}, kb, { syn, stop: (kb.stop || []).map((w) => fold(w).trim()) });
  }
  function build(kb) {
    const phrases = [];
    for (const [idea, words] of Object.entries(kb.syn)) for (const w of words) { const c = clean(w).trim(); if (c) phrases.push([c, idea]); }
    phrases.sort((a, b) => b[0].length - a[0].length || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
    const df = {};
    for (const it of kb.items) for (const c of new Set(it.k.concat(it.need || []))) df[c] = (df[c] || 0) + 1;
    const weak = new Set(kb.weak || []), stop = new Set((kb.stop || []).map((w) => clean(w).trim()));
    return { kb, phrases, df, n: kb.items.length, weak, stop };
  }
  function scan(m, text) {
    let s = clean(text); const found = new Set();
    for (const [p, idea] of m.phrases) {
      const pad = " " + p + " ";
      if (s.includes(pad)) { found.add(idea); s = s.split(pad).join("  "); }
    }
    return { found, rest: s.split(" ").filter(Boolean) };
  }
  function ideas(m, text) { return scan(m, text).found; }
  const isDigits = (w) => /^\p{N}+$/u.test(w);
  function match(m, text) {
    const { found, rest } = scan(m, text), scored = [];
    m.kb.items.forEach((it, order) => {
      const all = [...new Set(it.k.concat(it.need || []))];
      if ((it.need || []).some((c) => !found.has(c))) return;
      const hit = all.filter((c) => found.has(c));
      if (!hit.length) return;
      const w = hit.reduce((a, c) => a + Math.log(1 + m.n / m.df[c]), 0);
      scored.push({ it, order, hit, size: all.length, score: w * (0.6 + 0.4 * (hit.length / all.length)) });
    });
    scored.sort((a, b) => b.score - a.score || a.size - b.size || a.order - b.order);
    const best = scored[0];
    if (!best || best.score < 1.0) return { found: [...found].sort(), item: null, alts: [] };
    const alts = scored.slice(1).filter((x) => x.score >= 0.8 * best.score).slice(0, 2).map((x) => x.it);
    const unknown = rest.filter((w) => !m.stop.has(w) && !isDigits(w) && [...w].length >= 3);
    if (unknown.length && best.hit.every((c) => m.weak.has(c))) return { found: [...found].sort(), item: null, alts: [best.it].concat(alts.slice(0, 1)), unknown };
    return { found: [...found].sort(), item: best.it, score: Math.round(best.score * 100) / 100, alts };
  }
  const QA = { clean, build, ideas, match, fold, foldKb };
  if (typeof module === "object" && module.exports) module.exports = QA; else root.PragyaQA = QA;
})(typeof window !== "undefined" ? window : globalThis);
