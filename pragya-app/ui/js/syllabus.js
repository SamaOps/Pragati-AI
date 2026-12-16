/* Computer studies for Classes 5-12 (content/syllabus.json), matched to the class the student told us.
   The same cards are Didi's answers and the class lessons. Same matching rules as pragya/syllabus.py
   (tests check that both agree). Works in the browser and in node; no internet needed. */
"use strict";
(function (root) {
  const QA = root.PragyaQA || (typeof require === "function" ? require("./qa.js") : null);
  /** The words of a text, folded (qa.js), with one spelling for words written both ways (रैम and RAM) and for
      English plurals (bytes and byte). */
  const PLURAL = /(?<=^[a-z]{3})(?<!s)s$|(?<=[a-z]{4})(?<!s)(?<!^http)s$/;
  const split = (s, same) => QA.fold(s).split(" ").filter(Boolean).map((w) => (same && same.has(w) ? same.get(w) : w).replace(PLURAL, ""));
  const sentences = (t) => t.trim().split(/(?<=[.!?।])\s+/);
  const fix = (x) => Math.round(x * 1e6) / 1e6;
  /** The pieces of a topic that can answer a question on their own. */
  function chunksOf(k) {
    const en = sentences(k.say.en), hi = sentences(k.say.hi);
    return (en.length === hi.length ? en.map((s, i) => ({ en: s, hi: hi[i] })) : [k.say]).concat(k.points, [k.right, k.example]);
  }
  function build(data) {
    const cards = [], same = new Map(Object.entries(data.same || {}).map(([a, b]) => [QA.fold(a).trim(), QA.fold(b).trim()]));
    for (const c of data.classes) for (const u of c.units) for (const k of u.cards) {
      const ask = k.ask.map((a) => split(a, same));
      const name = new Set(split(k.title.en + " " + k.title.hi, same).concat(...ask));
      cards.push({ cls: c.cls, unit: u.id, card: k, ask, name });
    }
    return { data, cards, same, df: null, avg: 1, stop: new Set((data.stop || []).map((w) => split(w, same)).filter((x) => x.length === 1).map((x) => x[0])), levels: {} };
  }
  function index(m) { // built when the first question needs it
    m.df = new Map();
    for (const c of m.cards) {
      c.chunks = chunksOf(c.card).map((x) => [x, new Set(split(x.en + " " + x.hi, m.same))]); c.tf = new Map();
      for (const w of [...c.name, ...c.name, ...c.chunks.flatMap((x) => [...x[1]])]) c.tf.set(w, (c.tf.get(w) || 0) + 1);
      for (const w of c.tf.keys()) m.df.set(w, (m.df.get(w) || 0) + 1);
      c.len = [...c.tf.values()].reduce((a, b) => a + b, 0);
    }
    m.avg = m.cards.reduce((a, c) => a + c.len, 0) / Math.max(1, m.cards.length);
  }
  const counts = (m, w) => !m.stop.has(w) && !(/^\p{Nd}+$/u.test(w) && w.length <= 2);
  /** Retrieval for questions no topic answers directly; see search() in pragya/syllabus.py. */
  function search(m, question, cls, n = 3) {
    const words = [...new Set(split(question, m.same))].filter((w) => counts(m, w)), all = m.cards.length;
    if (!words.length || !all) return [];
    if (!m.df) index(m);
    const idf = new Map(words.map((w) => { const d = m.df.get(w) || 0; return [w, Math.log(1 + (all - d + 0.5) / (d + 0.5))]; }));
    const sum = (ws) => ws.reduce((a, w) => a + idf.get(w), 0), whole = sum(words), found = [];
    m.cards.forEach((c, order) => {
      const hit = words.filter((w) => c.tf.has(w));
      if (!hit.some((w) => c.name.has(w))) return;
      let score = hit.reduce((a, w) => a + idf.get(w) * c.tf.get(w) * 2.2 / (c.tf.get(w) + 1.2 * (0.25 + 0.75 * c.len / m.avg)), 0);
      const far = cls ? c.cls - cls : 0;
      score *= cls && far === 0 ? 1.6 : far > 0 ? 1 - 0.06 * far : 1 + 0.03 * far;
      found.push({ score: fix(score), order, c, cover: sum(hit) / whole });
    });
    found.sort((a, b) => b.score - a.score || a.order - b.order);
    return found.slice(0, n).map(({ c, cover }) => {
      const rank = c.chunks.map((x, i) => [fix(sum(words.filter((w) => x[1].has(w)))), i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
      return { card: c.card, cls: c.cls, unit: c.unit, own: !!cls && c.cls === cls, cover: fix(cover), best: rank.slice(0, 3).filter((r) => r[0] > 0).map((r) => c.chunks[r[1]][0]),
        hits: words.filter((w) => c.chunks[rank[0][1]][1].has(w)).length, named: words.filter((w) => c.name.has(w)).length, asked: words };
    });
  }
  /** An answer in the notes' own words, only when one sentence clearly fits the question. Else null. */
  function fromNotes(m, question, cls) {
    const f = search(m, question, cls, 1)[0];
    if (!f || f.cover < 0.7 || f.hits < 2) return null;
    return noteOf(f, f.best[0]);
  }
  /** A question that names a topic of the student's own class and something in it; see specific() in pragya/syllabus.py. */
  function specific(m, question, cls, topic, loose, laptop) {
    if (!cls) return null;
    const need = laptop && /\bhow (?:do|can|to|should)\b|\bkaise\b|कैसे/.test(question.toLowerCase()) ? 3 : 2;
    const found = search(m, question, cls, 6).filter((f) => f.own && f.cover >= 0.99 && f.named >= need);
    if (!found.length) {
      const one = loose ? search(m, question, cls, 1).find((x) => x.own && x.cover >= 0.5 && x.hits >= 2) : null;
      return one ? noteOf(one, one.best[0]) : null;
    }
    const f = found.find((x) => topic && topic.card === x.card) || found[0];
    return noteOf(f, told(f.card, f.asked, m.same));
  }
  /** What a topic says about the asked words: its explanation, or the key points that mention them. */
  function told(k, asked, same) {
    const has = (t) => { const ws = new Set(split(t.en + " " + t.hi, same)); return asked.filter((w) => ws.has(w)); };
    const inSay = has(k.say), picked = []; let left = asked.filter((w) => !inSay.includes(w));
    for (const p of k.points.slice().sort((a, b) => new Set(has(b)).size - new Set(has(a)).size)) {
      const got = has(p).filter((w) => left.includes(w));
      if (got.length && picked.length < 3) { picked.push(p); left = left.filter((w) => !got.includes(w)); }
    }
    if (!picked.length) return k.say;
    picked.sort((a, b) => k.points.indexOf(a) - k.points.indexOf(b));
    const seen = picked.flatMap(has);
    if (inSay.length && !inSay.every((w) => seen.includes(w))) picked.unshift(askedSentence(k.say, asked.filter((w) => inSay.includes(w)), same));
    return { en: picked.map((p) => p.en).join(" "), hi: picked.map((p) => p.hi).join(" ") };
  }
  function noteOf(f, text) {
    const k = f.card;
    return { text, source: "syllabus", id: "syl:" + k.id, cls: f.cls, alts: [], show: { lesson: k.id }, simple: k.simple, example: k.example };
  }
  function match(m, question, cls) {
    const words = split(question, m.same), content = new Set();
    words.forEach((w, i) => { if (counts(m, w)) content.add(i); });
    if (!content.size) return null;
    let best = null, bestScore = -Infinity;
    for (const c of m.cards) {
      if (!words.some((w) => c.name.has(w))) continue;
      const hit = new Set(); let phrase = 0, longest = 0;
      for (const ask of c.ask) for (let i = 0; i + ask.length <= words.length; i++) {
        if (!ask.every((w, j) => words[i + j] === w)) continue;
        let got = 0;
        for (let j = i; j < i + ask.length; j++) if (content.has(j)) { hit.add(j); got++; }
        phrase = Math.max(phrase, got); longest = Math.max(longest, ask.length);
      }
      if (!hit.size) continue;
      const cover = hit.size / content.size;
      if (cover < 0.6 && !(phrase >= 2 && cover >= 0.4)) continue;
      const own = !!cls && c.cls === cls;
      const score = Math.round((10 * cover + phrase + 0.1 * longest + (own ? 3 : 0) - (cls ? 0.5 * Math.abs(c.cls - cls) : 0)) * 1e6) / 1e6;
      if (score > bestScore) { bestScore = score; best = { card: c.card, cls: c.cls, unit: c.unit, own, full: hit.size === content.size, phrase, asked: [...hit].sort((a, b) => a - b).map((i) => words[i]) }; }
    }
    return best;
  }
  /** The one sentence (in both languages) that has the most of the asked words; the first one if none has. */
  function askedSentence(say, asked, same) {
    const en = sentences(say.en), hi = sentences(say.hi); let best = 0, top = 0;
    if (en.length === hi.length) en.forEach((s, i) => {
      const words = new Set(split(s + " " + hi[i], same)), n = asked.filter((w) => words.has(w)).length;
      if (n > top) { best = i; top = n; }
    });
    return { en: en[best], hi: hi[best] };
  }
  function answer(b, m, cls) {
    const k = m.card; let text = told(k, m.asked || [], b.same);
    if (cls && m.cls > cls) {
      const one = askedSentence(text, m.asked || [], b.same);
      text = { en: `You will study this in Class ${m.cls}. For now: ${one.en}`, hi: `यह तुम कक्षा ${m.cls} में पढ़ोगे। अभी इतना जान लो: ${one.hi}` };
    }
    return { text, source: "syllabus", id: "syl:" + k.id, cls: m.cls, alts: [], show: { lesson: k.id }, simple: k.simple, example: k.example };
  }
  const L2 = (en, hi) => ({ en, hi });
  const mix = (t) => { let h = 7; for (const c of t) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };
  const quizStep = (k, q) => ({ kind: "quiz", say: q.say, options: q.options.map((o, i) => ({ id: "o" + i, icon: "", label: o })), answer: "o" + q.answer, hint: k.simple, hint2: k.right, simple: k.simple, example: k.example, topic: k.title });
  /** One topic as a lesson: explain, look closer, what people get wrong, two questions, try it yourself. */
  function topicSteps(k) {
    const pair = [{ id: "right", icon: "", label: k.right }, { id: "wrong", icon: "", label: k.wrong }];
    return [
      { kind: "talk", title: k.title, icon: k.icon, say: k.say, simple: k.simple, example: k.example, goal: k.goal, card: k.id },
      { kind: "points", say: L2("Let's look closer. Tap each point to open it.", "अब थोड़ा और गहराई से देखते हैं। हर बात पर दबाकर उसे खोलो।"), title: k.title, icon: k.icon, points: k.points, code: k.code || null, simple: k.simple, example: k.example },
      { kind: "quiz", say: L2("Which one is correct?", "इनमें से सही बात कौन सी है?"), options: mix(k.id) % 2 ? pair : pair.reverse(), answer: "right", hint: k.simple, hint2: k.right, simple: k.simple, example: k.example, long: true },
      ...k.quiz.map((q) => quizStep(k, q)),
      { kind: "tryit", say: k.try, title: k.title, icon: "🛠️", code: k.code || null, simple: k.simple, example: k.example },
    ];
  }
  /** The end of a chapter: match each topic with its meaning, then one question from each topic. */
  function testSteps(u) {
    const few = u.cards.filter((k) => k.simple.en.length <= 95).slice(0, 4), steps = [];
    if (few.length >= 3) steps.push({ kind: "game", game: "pairs", say: L2("Match each topic with its meaning.", "हर विषय को उसके मतलब से मिलाओ।"), long: true, pairs: few.map((k) => ({ icon: k.icon, label: k.title, means: k.simple })) });
    return steps.concat(u.cards.length < 5 ? u.cards.flatMap((k) => k.quiz.map((q) => quizStep(k, q))) : u.cards.map((k, i) => quizStep(k, k.quiz[(mix(k.id) + i) % k.quiz.length])));
  }
  /** One class as a level (the same shape as a level in curriculum.json): every topic is a lesson, every chapter ends
      with a test. `parts` and `chapters` are for the class page and the notes. */
  function level(m, cls) {
    cls = parseInt(cls, 10);
    if (cls in m.levels) return m.levels[cls];
    const c = m.data.classes.find((x) => x.cls === cls);
    if (!c) return (m.levels[cls] = null);
    const lessons = [], chapters = c.units.map((u, n) => {
      const ids = u.cards.map((k) => k.id), test = u.id + "_test";
      u.cards.forEach((k) => lessons.push({ id: k.id, icon: k.icon, title: k.title, about: k.goal, chapter: u.id, get steps() { return topicSteps(k); } }));
      lessons.push({ id: test, icon: "🏁", title: L2("Chapter test: " + u.title.en, "अध्याय की जाँच: " + u.title.hi), about: L2("Match and answer, one question from every topic", "मिलाओ और बताओ, हर विषय से एक सवाल"), chapter: u.id, test: true, get steps() { return testSteps(u); } });
      return { id: u.id, n: n + 1, part: u.part, icon: u.icon, title: u.title, cards: u.cards, lessons: ids, test };
    });
    return (m.levels[cls] = { id: "K" + cls, cls, icon: c.icon, color: c.color, title: c.title, follows: c.follows, parts: c.parts, chapters, lessons });
  }
  /** "I am in class 9", "main 9 class mein hoon", "मैं नौवीं में पढ़ता हूँ" -> 9 (5 to 12), else null. */
  const NUM = { 5: "5 5th five fifth paanch panch paanchvi panchvi पाँच पांच पाँचवीं पांचवीं पाँचवी पांचवी ५", 6: "6 6th six sixth chhe chhathi chhati छह छः छठी छठवीं ६", 7: "7 7th seven seventh saat saatvi satvi सात सातवीं सातवी ७",
    8: "8 8th eight eighth aath aathvi athvi आठ आठवीं आठवी ८", 9: "9 9th nine ninth nau nauvi navi नौ नौवीं नौवी नवीं ९", 10: "10 10th ten tenth das dasvi dasvin दस दसवीं दसवी १०",
    11: "11 11th eleven eleventh gyarah gyarahvi ग्यारह ग्यारहवीं ग्यारहवी ११", 12: "12 12th twelve twelfth barah barahvi बारह बारहवीं बारहवी १२" };
  const word = {}; for (const [n, ws] of Object.entries(NUM)) for (const w of ws.split(" ")) word[w.normalize("NFD").replace(/\u093C/g, "")] = +n;
  const norm = (t) => String(t).toLowerCase().replace(/([0-9०-९]+)\s*(?:वीं|वी|vi|vin|th)(?![\p{L}\p{M}])/gu, "$1");
  function classIn(text) {
    const w = QA.clean(norm(text)).trim().split(" "), isC = (x) => /^(class|kaksha|klaas|std|standard|grade|कक्षा|क्लास)$/.test(x);
    const at = w.findIndex(isC);
    for (let i = 0; i < w.length; i++) if (isC(w[i])) for (const x of [w[i + 1], w[i - 1]]) if (x in word) return word[x];
    if (at < 0) for (const x of w) if (/(th|vi|vin|वीं|वी|ठी)$/.test(x) && x in word) return word[x];
    if (at < 0 && /(?:मैं|main|mai)\s+([0-9०-९]+)\s*(?:वीं|वी|vi|th)/iu.test(text)) { const n = RegExp.$1; if (n in word) return word[n]; }
    return null;
  }
  function saysClass(text) {
    const t = QA.clean(norm(text));
    const me = /(^ mein| i am| i m| im| i study| i read| my class is| main| mai| hum| meri| मैं| हम| मेरी| मै) /u.test(t) && / (in|is|study|read|hun|hoon|hu|hai|hain|padhta|padhti|padhte|padhati|हूं|हूँ|हु|है|हैं|पढता|पढती|पढते) /u.test(t);
    const change = / (change|badlo|badal|बदलो|बदल|बदलना) /u.test(t);
    if (!me && !change) return null;
    if (/ (kya|what|how|kaise|kyun|why|क्या|कैसे|क्यों) /u.test(t)) return null; // a question, not "I am in class 9"
    return classIn(text);
  }
  /** "my class computer", "meri class ka syllabus", "class 8 computer" -> the class to open (0: the student's own). */
  function wantsClass(text) {
    const t = QA.clean(norm(text));
    if (/ (syllabus|silebas|सिलेबस|पाठ्यक्रम) /u.test(t)) return classIn(text) || 0;
    if (/ (my class|meri class|meri kaksha|मेरी कक्षा|मेरी क्लास) /u.test(t) && / (computer|lesson|lessons|path|paath|कंप्यूटर|पाठ|kholo|open|खोलो) /u.test(t)) return 0;
    const n = classIn(text);
    return n && / (computer|lesson|lessons|कंप्यूटर|पाठ|kholo|open|खोलो) /u.test(t) ? n : null;
  }
  const API = { build, match, search, fromNotes, specific, answer, level, classIn, saysClass, wantsClass };
  if (typeof module === "object" && module.exports) module.exports = API; else root.PragyaSyllabus = API;
})(typeof window !== "undefined" ? window : globalThis);
