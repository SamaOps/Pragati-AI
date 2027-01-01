/* Computer Didi's everyday conversation (content/chat.json). Same rules as pragya/chat.py (tests check
   that both agree). Used by the browser fallback; the laptop app answers from Python.
   1. clean like the answer bank (qa.js) and treat ँ as ं;  2. whole-word phrases, the longest wins;
   3. "dream"/"interest" also match a trigger plus an answer ("doctor banna hai");
   4. after didi asks something, the next reply within 90 s answers it;  5. over 14 words: not small talk;
   6. "my name is Ganesh": hello by name, remembered for that child, then the next question (class, hobbies). */
"use strict";
(function (root) {
  const FOLLOW_MS = 90000, STUCK_MS = 600000, STUCK_LIMIT = 3, MAX_WORDS = 14, INTRO_MAX_WORDS = 12;
  const NAME_WORD = /^[a-z\u0900-\u097f]{2,20}$/;
  const norm = (s) => " " + String(s || "").replace(/ँ/g, "ं").toLowerCase().normalize("NFD")
    .replace(/़/g, "").replace(/[^\p{L}\p{M}\p{N}@]+/gu, " ").trim() + " ";
  // A real question ("डायनासोर के कितने दाँत थे?") is never taken as just "an answer to didi's question" (same as chat.py)
  const QUESTION = /(?:^|\s)(?:kya|kyaa|kitne|kitna|kitni|kaise|kaisa|kyun|kyon|kyu|kaun|kab|kahan|kaha|konsa|kaunsa|क्या|कितने|कितना|कितनी|कैसे|कैसा|क्यों|क्यूं|कौन|कब|कहां|कौनसा|what|how|why|who|when|where|which)(?:\s|$)/;
  const prep = (list) => (list || []).map((w) => norm(w).trim()).filter(Boolean);
  const best = (t, phrases) => phrases.reduce((n, p) => (t.includes(" " + p + " ") ? Math.max(n, p.split(" ").length) : n), 0);

  function build(data, now) {
    const c = { data: data || {}, now: now || (() => Date.now()), turn: {}, asked: {}, stuck: {}, goal: 0 };
    c.moments = (c.data.moments || []).map((m) => Object.assign({}, m, { _when: prep(m.when) }));
    c.follow = {};
    for (const [k, f] of Object.entries(c.data.follow || {}))
      c.follow[k] = Object.assign({}, f, { _direct: prep(f.direct), answers: (f.answers || []).map((a) => Object.assign({}, a, { _when: prep(a.when) })) });
    const intro = c.data.intro || {};
    const byLen = (k) => [...new Set(prep(intro[k]))].sort((a, b) => b.split(" ").length - a.split(" ").length);
    c.sure = byLen("sure"); c.maybe = byLen("maybe");
    c.skip = new Set(prep(intro.skip)); c.end = new Set(prep(intro.end)); c.notNames = new Set(prep(intro.not_names));
    c.known = new Set();
    for (const m of c.moments) for (const p of m._when) if (!p.includes(" ")) c.known.add(p);
    for (const f of Object.values(c.follow)) for (const a of f.answers) for (const p of a._when) if (!p.includes(" ")) c.known.add(p);
    c.names = {}; c.facts = {};
    c.gk = c.data.get_to_know || null;
    c.refuse = c.gk ? [...new Set(prep(c.gk.refuse))].sort((a, b) => b.split(" ").length - a.split(" ").length) : [];
    return c;
  }

  // Same as find_name() in pragya/chat.py: "Hi, my name is Ganesh." -> "Ganesh".
  function findName(c, text) {
    const t = norm(text);
    if (!t.trim() || t.trim().split(" ").length > INTRO_MAX_WORDS) return "";
    for (const [sure, phrases] of [[true, c.sure], [false, c.maybe]]) {
      for (const p of phrases) {
        let at = t.indexOf(" " + p + " ");
        while (at >= 0) {
          let rest = t.slice(at + p.length + 2).split(" ").filter(Boolean);
          while (rest.length && c.skip.has(rest[0])) rest = rest.slice(1);
          if (rest.length && NAME_WORD.test(rest[0]) && !c.notNames.has(rest[0]) && !c.end.has(rest[0]) &&
              (sure || (!c.known.has(rest[0]) && (rest.length === 1 || c.end.has(rest[1]))))) {
            const w = rest[0];
            return /^[a-z]+$/.test(w) ? w[0].toUpperCase() + w.slice(1) : w;
          }
          at = t.indexOf(" " + p + " ", at + 1);
        }
      }
    }
    return "";
  }
  // Same as _bare_name() in pragya/chat.py: just "Ganesh" right after "what is your name?".
  const NAME_FILLER = new Set(["mera", "naam", "nam", "name", "my", "is", "मेरा", "नाम", "didi", "दीदी", "ji", "जी"]);
  function bareName(c, text, scope) {
    const asked = c.asked[scope];
    if (!asked || asked[0] !== "name" || c.now() - asked[1] > waitMs(c, "name")) return "";
    let t = norm(text); // "Sama Didi!" calls her; it is not a child called Sama
    const D = root.DIDI; if (D) for (const n of [D.en, D.hi].concat(D.heard, D.old)) t = t.split(" " + norm(n).trim() + " ").join(" ");
    const words = t.trim().split(" ").filter((w) => w && !c.skip.has(w) && !c.end.has(w) && !NAME_FILLER.has(w));
    if (words.length === 1 && NAME_WORD.test(words[0]) && !c.notNames.has(words[0]) && !c.known.has(words[0]))
      return /^[a-z]+$/.test(words[0]) ? words[0][0].toUpperCase() + words[0].slice(1) : words[0];
    return "";
  }
  const refused = (c, text, scope) => (c.asked[scope] || [""])[0] === "name" && best(norm(text), c.refuse) > 0;
  const factsFor = (c, scope) => (c.facts[scope.split(":")[0]] = c.facts[scope.split(":")[0]] || new Set());
  function nextQuestion(c, scope) {
    const facts = factsFor(c, scope), nxt = (c.gk.order || []).find((k) => !facts.has(k) && c.gk.ask && c.gk.ask[k]);
    if (!nxt) return ["done", pick(c, "gk:done", c.gk.done)];
    c.asked[scope] = [nxt, c.now()];
    return [nxt, pick(c, "gk:" + nxt, c.gk.ask[nxt])];
  }
  /** Hello, then the next thing didi wants to know (name, class, hobby, dream), one at a time. */
  function greet(c, scope, name, intro) {
    scope = scope || "default"; name = nameFor(c, scope) || String(name || "").trim();
    if (name) factsFor(c, scope).add("name");
    let hello;
    if (intro) {
      hello = name ? pick(c, "gk:hello_named", c.gk.hello_named) : pick(c, "gk:hello", c.gk.hello);
      if (name) c.turn["gk:hello"] = (c.turn["gk:hello"] || 0) + 1;
    } else {
      const again = name || c.turn["gk:hello"];
      hello = again ? pick(c, "gk:hello_again", c.gk.hello_again) : pick(c, "gk:hello", c.gk.hello);
    }
    const [key, ask] = nextQuestion(c, scope), line = {};
    for (const k of Object.keys(ask)) line[k] = hello[k] + " " + ask[k];
    return { text: fill(c, line, name), source: "chat", id: "get_to_know:" + key, mood: "happy", alts: [] };
  }
  const waitMs = (c, key) => (c.gk && (c.gk.order || []).includes(key) ? 60000 * (c.gk.follow_minutes || 5) : FOLLOW_MS);
  const nameFor = (c, scope) => c.names[String(scope || "default").split(":")[0]] || "";

  function match(c, text, scope) {
    const t = norm(text), words = t.trim().split(" ").filter(Boolean);
    if (!words.length || words.length > MAX_WORDS) return null;
    const cands = [], asked = c.asked[scope || "default"];
    if (asked && c.now() - asked[1] <= waitMs(c, asked[0]) && c.follow[asked[0]]) {
      const f = c.follow[asked[0]]; let ba = null, bn = 0;
      for (const a of f.answers) { const n = best(t, a._when); if (n > bn) { ba = a; bn = n; } }
      if (ba) cands.push([bn + 1, 0, "follow", [asked[0], ba]]);
      else if (f.else && words.length <= 8 && !(QUESTION.test(t) || String(text).includes("?"))) cands.push([0.5, 0, "follow", [asked[0], null]]); // a clear topic wins; a real question is not "an answer"
    }
    Object.entries(c.follow).forEach(([k, f], order) => {
      const trig = best(t, f._direct); if (!trig) return;
      let ba = null, bn = 0;
      for (const a of f.answers) { if (a.only_follow) continue; const n = best(t, a._when); if (n > bn) { ba = a; bn = n; } }
      if (ba) cands.push([trig + bn, 1 + order, "follow", [k, ba]]);
    });
    const hasNumber = /[0-9०-९]{3,}/.test(t);
    c.moments.forEach((m, order) => { if (m.with_number && !hasNumber) return; if (m.max_words && words.length > m.max_words) return; const n = best(t, m._when); if (n) cands.push([n, 100 + order, "moment", m]); });
    if (!cands.length) return null;
    cands.sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    return [cands[0][2], cands[0][3]];
  }

  function pick(c, key, say) {
    const n = c.turn[key] || 0; c.turn[key] = n + 1;
    const hi = (say && say.hi) || [""], en = (say && say.en) || [""];
    return { hi: hi[n % hi.length], en: en[n % en.length] };
  }

  function fill(c, text, name) {
    const goals = c.data.goals || [{ hi: "", en: "" }], goal = goals[c.goal % goals.length], out = {};
    let used = false;
    for (const [lang, s0] of Object.entries(text)) {
      let s = s0;
      if (s.includes("{goal}")) { s = s.replace("{goal}", goal[lang] || ""); used = true; }
      s = name ? s.split("{name}").join(name) : s.replace(/\s*,\s*\{name\}/g, "").split("{name}").join("");
      out[lang] = s.replace(/\s{2,}/g, " ").trim();
    }
    if (used) c.goal++;
    return out;
  }

  const add = (line, extra) => { const o = {}; for (const k of Object.keys(line)) o[k] = (line[k] + " " + ((extra && extra[k]) || "")).trim(); return o; };

  function reply(c, text, name, scope) {
    scope = scope || "default"; name = String(name || "").trim();
    const told = findName(c, text) || bareName(c, text, scope), mine = c.moments.find((m) => m.id === "my_name");
    const facts = factsFor(c, scope);
    if (!told && c.gk && refused(c, text, scope)) {
      facts.add("name");
      const line = pick(c, "gk:no_name", c.gk.no_name), ask = nextQuestion(c, scope)[1], out = {};
      for (const k of Object.keys(line)) out[k] = line[k] + " " + ask[k];
      return { text: out, source: "chat", id: "get_to_know:no_name", mood: "nod", alts: [] };
    }
    let hit;
    if (told && mine) { facts.add("name"); c.names[scope.split(":")[0]] = told; hit = ["moment", mine]; }
    else hit = match(c, text, scope);
    if (!hit) return null;
    name = told || nameFor(c, scope) || name;
    if (name) facts.add("name");
    delete c.asked[scope];
    let line, id, mood, mentor = false;
    if (hit[0] === "moment") {
      const m = hit[1], n = c.turn[m.id] || 0;
      line = pick(c, m.id, !name && m.say_noname ? m.say_noname : m.say);
      const ask = m.ask_each ? m.ask_each[n % m.ask_each.length] : m.ask;
      if (ask) c.asked[scope] = [ask, c.now()];
      mentor = !!m.mentor; id = m.id; mood = m.mood || "";
      if (m.tag === "stuck") {
        const now = c.now(), hist = (c.stuck[scope] || []).filter((x) => now - x <= STUCK_MS).concat([now]);
        c.stuck[scope] = hist;
        if (hist.length >= STUCK_LIMIT && c.data.stuck_mentor) { c.stuck[scope] = []; line = add(line, c.data.stuck_mentor); }
      }
    } else {
      const [key, a] = hit[1], f = c.follow[key];
      facts.add(key);
      if (!a) { line = pick(c, key + ":else", f.else); id = key + ":else"; mood = "happy"; }
      else {
        const idx = f.answers.indexOf(a);
        line = pick(c, key + ":" + idx, a.say); id = key + ":" + idx;
        mood = a.mood || (key === "dream" ? "clap" : "happy"); mentor = !!a.mentor;
      }
      if (f.then) c.asked[scope] = [f.then, c.now()];
      else if (c.gk && (c.gk.order || []).includes(key)) { const more = nextQuestion(c, scope)[1]; line = add(line, more); } // now, what shall we do?
    }
    if (mentor && c.data.mentor) line = add(line, c.data.mentor);
    return { text: fill(c, line, name), source: "chat", id, mood, alts: [] };
  }

  const answersQuestion = (c, text, scope) => !!(bareName(c, text, scope || "default") || refused(c, text, scope || "default"));
  const api = { build, match, reply, norm, findName, nameFor, greet, answersQuestion };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.PragyaChat = api;
})(typeof window !== "undefined" ? window : globalThis);
