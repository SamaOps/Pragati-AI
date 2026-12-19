/* Stages 2 and 3 of the AI Didi concept note, and the weekly mentor review.
   - typing:  Stage 2, "Typing gym": 15 minutes a day, with words from the child's own life,
              in English and in Hindi (in English letters, and in Hindi script for laptops with a Hindi keyboard).
   - prompts: Stage 3, "AI coach": the prompt formula (who I am + what I want + what format).
              Didi coaches the child to improve their own prompt; she never writes it for them.
   - project: the capstone. The child builds a resume, a shop poster, a village web page or a product list,
              saves it as a real file, and presents it.
   - P.weeklyReview: the teacher's weekly look at every child (opened from the teacher dashboard). */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc;
  const L2 = (en, hi) => ({ en, hi });
  const tx = (m) => P.tx(m);
  const app = () => P.$("#app");
  const done = (id) => !!(S.progress && S.progress[id] && S.progress[id].status === "done");
  const store = (k, v) => { const key = `pragati.${k}.${S.student.id}`; if (v === undefined) { try { return JSON.parse(localStorage.getItem(key) || "null"); } catch (e) { return null; } } localStorage.setItem(key, JSON.stringify(v)); };

  /* ================================================================ Stage 2: typing gym */
  // Open for every child from day one (the school's choice): the levels suggest where to start.
  P.typingOpen = () => true;
  const GYM_MIN = 10; // daily 10 minutes of typing practice for every student
  const LEVELS = [
    { id: 1, t: L2("Home keys", "बीच की लाइन"), lines: () => ["asdf jkl", "sad dad", "all fall", "a lad asks", "jak fad lass", "add a salad", "dad has a flask"] },
    { id: 2, t: L2("My words", "मेरे शब्द"), lines: (w) => [w.name, w.place, w.likes, w.school, w.family, w.dream, "laptop", "school", "friend", "mother", "father", "teacher"].filter(Boolean) },
    { id: 3, t: L2("About me in English", "अंग्रेज़ी में मेरे बारे में"), lines: (w) => [`My name is ${w.name}.`, w.place && `I live in ${w.place}.`, w.likes && `I like ${w.likes}.`,
      w.school && `I study at ${w.school}.`, w.dream && `I want to be a ${w.dream}.`, w.family && `${w.family} is in my family.`, "I can use a laptop.", "I am learning to type.", "Today is a good day."].filter(Boolean) },
    { id: 4, t: L2("Work sentences", "काम के वाक्य"), lines: (w) => [`Dear Sir, my name is ${w.name}.`, "I want to apply for this job.", "Thank you for your time.", "Please find my resume attached.",
      "I will come to school tomorrow.", "I can type fast and correctly.", "Please call me at the office."] },
  ];
  // 5 and 6 go past single words: whole sentences and short paragraphs, and sentences from the child's own lessons.
  LEVELS.push(
    { id: 5, t: L2("Short paragraphs", "छोटे पैराग्राफ़"), lines: (w) => [
      `My name is ${w.name}. I am learning to use a laptop at school.`,
      "Every day I practise typing for ten minutes. My fingers are getting faster.",
      w.place && `I live in ${w.place}. It is a nice place with kind people.`,
      w.school && `I study at ${w.school}. My teachers help me learn new things.`,
      w.likes && `I like ${w.likes}. I want to learn more about it on the computer.`,
      w.dream && `When I grow up, I want to be a ${w.dream}. A computer will help me in my work.`,
      "A computer takes input, works on it and gives output. The keyboard and mouse give input.",
      "I save my work in a folder with a clear name. Then I can find it again tomorrow.",
      "The internet helps us learn, but we must stay safe. I never share my password with anyone.",
      "I sit straight and look at the screen while I type. I rest my eyes when they feel tired.",
    ].filter(Boolean) },
    { id: 6, t: L2("From my lessons", "मेरे पाठों से"), lines: (w) => { const ls = lessonLines(); return ls.length >= 4 ? ls : LEVELS[4].lines(w); } },
  );
  /** English sentences from the lessons the child did lately and the next one, so typing practises what they learn. */
  function lessonLines() {
    const prog = S.progress || {}, out = [];
    const mine = (P.myLessons ? P.myLessons() : P.allLessons()).filter((l) => prog[l.id] && prog[l.id].status === "done").slice(-8);
    const nxt = P.course && P.course().today; // today's next lesson (its English lines join the typing)
    [...mine, nxt && nxt.lesson].filter(Boolean).forEach((l) => [l.title, l.about, l.goal, l.say].forEach((m) => {
      const t = m && m.en; if (!t) return;
      t.split(/(?<=[.!?])\s+/).forEach((s) => { s = s.trim(); if (/^[A-Za-z0-9 ,.'?!()-]{18,110}$/.test(s)) out.push(/[.?!]$/.test(s) ? s : s + "."); });
    }));
    return [...new Set(out)].slice(0, 16);
  }
  const HINDI_SCRIPT = { id: 8, t: L2("Hindi script (Hindi keyboard)", "हिंदी लिपि (हिंदी कीबोर्ड)"), lines: (w) => [`मेरा नाम ${w.name} है।`, "मैं लैपटॉप सीख रहा हूँ।", "आज का दिन अच्छा है।", "कल मिलते हैं।", "मुझे पढ़ना पसंद है।"] };
  function myWordsForm(then) {
    const s = S.student;
    const F = [["place", L2("Your village or city", "तुम्हारा गाँव या शहर")], ["school", L2("Your school's name", "तुम्हारे स्कूल का नाम")],
      ["family", L2("One person in your family (name or 'my mother')", "परिवार का एक व्यक्ति (नाम या 'my mother')")],
      ["likes", L2("Something you like (cricket, drawing...)", "तुम्हें क्या पसंद है (cricket, drawing...)")], ["dream", L2("What do you want to become?", "तुम क्या बनना चाहते हो?")]];
    app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button><h1>✍️ ${esc(tx(L2("My words", "मेरे शब्द")))}</h1>
      <p class="lead">${esc(tx(L2("We will practise typing with words from your own life. Type in English letters. These stay only on this laptop.", "हम तुम्हारी अपनी ज़िंदगी के शब्दों से टाइपिंग सीखेंगे। अंग्रेज़ी अक्षरों में लिखो। ये सिर्फ़ इसी लैपटॉप पर रहेंगे।")))}</p>
      <div class="card words-form">${F.map(([k, l]) => `<label>${esc(tx(l))}<input class="inp" data-w="${k}" maxlength="40" autocomplete="off" spellcheck="false"></label>`).join("")}
      <p class="muted">🔒 ${esc(tx(L2("No phone number or address, please.", "फ़ोन नंबर या पता मत लिखना।")))}</p>
      <button class="btn big" id="wOk" data-next>✅ ${esc(tx(L2("Done", "हो गया")))}</button></div>`;
    P.$("[data-back]").onclick = () => P.go("home");
    app().querySelectorAll("[data-w]").forEach((i, k) => { if (k === 0) setTimeout(() => i.focus(), 80); });
    // what Didi already knows (hobby, dream from talking with her) is filled in, and an empty box never erases it
    P.api.my_words(s.id).then((old) => app().querySelectorAll("[data-w]").forEach((i) => { if (!i.value && old && old[i.dataset.w]) i.value = old[i.dataset.w]; })).catch(() => {});
    P.$("#wOk").onclick = async () => {
      const old = (await P.api.my_words(s.id).catch(() => ({}))) || {};
      const w = Object.assign({}, old); app().querySelectorAll("[data-w]").forEach((i) => { const v = i.value.replace(/\d{6,}/g, "").trim(); if (v) w[i.dataset.w] = v; });
      await P.api.set_my_words(s.id, w); if (P.refreshMyWords) P.refreshMyWords(); P.clap && P.clap(); then();
    };
    P.say(L2("Tell me a few words about you. Type them here. Your village, your school, what you like.", "मुझे अपने बारे में कुछ शब्द बताओ। यहाँ टाइप करो। तुम्हारा गाँव, स्कूल, और तुम्हें क्या पसंद है।"));
  }
  // Little words for a tricky-key drill: each one uses common keys, so a drill can be built for any key.
  const DRILL_WORDS = "the and you are was for this that with have from they will one all were when your can said there use each which she how their time has look two more write go see number way could people than first water been call who oil its now find long down day did get come made may part over new sound take only little work know place year live back give most very after thing our just name good sentence man think say great where help through much before line right too mean old any same tell boy follow came want show also around form three small set put end does another well large must big even such because turn here why ask went men read need land different home us move try kind hand picture again change off play spell air away animal house point page letter mother answer found study still learn should world high every near add food between own below country plant last school father keep tree never start city earth eye light thought head under story saw left few while along might close something seem next hard open example begin life always those both paper together got group often run important until children side feet car mile night walk white sea began grow took river four carry state once book hear stop without second later miss idea enough eat face watch far really almost let above girl sometimes mountain cut young talk soon list song being leave family quick zoo jump box fix quiz jam zip vex".split(" ");
  function drillLines(keys) {
    const out = [];
    keys.forEach((k) => {
      const ws = DRILL_WORDS.filter((w) => w.includes(k)).sort(() => Math.random() - 0.5).slice(0, 5);
      if (ws.length) out.push(ws.join(" "));
      out.push(`${k}${k} ${k}a ${k}e ${k}i ${k}o`.replace(/\s+$/, ""));
    });
    return out.length ? out : LEVELS[0].lines();
  }
  const ring = (pct, inner, size = 132) => { const r = 54, c = 2 * Math.PI * r, p = Math.max(0, Math.min(1, pct));
    return `<svg class="ring" viewBox="0 0 132 132" width="${size}" height="${size}" aria-hidden="true"><circle cx="66" cy="66" r="${r}" class="ring-bg"/>
      <circle cx="66" cy="66" r="${r}" class="ring-fg${p >= 1 ? " full" : ""}" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - p)}" transform="rotate(-90 66 66)"/></svg><div class="ring-in">${inner}</div>`; };
  const spark = (vals) => { if (vals.length < 2) return ""; const mx = Math.max(...vals, 1), w = 220, h = 54;
    const pts = vals.map((v, i) => `${Math.round((i * w) / (vals.length - 1))},${Math.round(h - 4 - (v / mx) * (h - 10))}`).join(" ");
    return `<svg class="spark" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><polyline points="${pts}"/>${pts.split(" ").slice(-1).map((p) => `<circle cx="${p.split(",")[0]}" cy="${p.split(",")[1]}" r="5"/>`).join("")}</svg>`; };
  const ICONS = ["🗓️", "🏠", "✍️", "🙋", "💼", "📝", "📘", "📘", "अ", "🎯"];
  const TOP = LEVELS.length; // the last level
  async function typingStats(s) {
    const sum = (S.summary = await P.api.learner_summary(s.id));
    return Object.assign({ goal_min: GYM_MIN, today_min: 0, today_sessions: 0, best_wpm: null, recent: [], tricky_keys: [], days: 0 }, (sum && sum.typing) || {});
  }

  P.screens.typing = async function (announce, params) {
    const s = S.student; if (!s) return P.go("profiles");
    const words = Object.assign({ name: s.name }, await P.api.my_words(s.id));
    if (!params.go && !words.place && !store("wordsAsked")) { store("wordsAsked", true); return myWordsForm(() => P.go("typing", {})); }
    const st = await typingStats(s);
    const level = Math.min(TOP, store("gym") || 1), target = P.typingTarget ? P.typingTarget() : 10;
    const todayMin = Math.round(st.today_min || 0), left = Math.max(0, GYM_MIN - todayMin), done = todayMin >= GYM_MIN;
    if (!params.go) { // ---- the gym's front page
      const lvls = LEVELS;
      const trend = st.today_wpm != null && st.last_day_wpm != null ? Math.round(st.today_wpm - st.last_day_wpm) : null;
      app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button>
        <div class="gym-hero">
          <div class="ring-box">${ring(todayMin / GYM_MIN, `<b>${todayMin}</b><small>/ ${GYM_MIN} ${esc(tx(L2("min", "मिनट")))}</small>`)}</div>
          <div class="gym-hero-main"><h1>⌨️ ${esc(tx(L2("Typing Skills", "टाइपिंग कौशल")))}</h1>
            <p class="lead" style="margin:0 0 12px">${esc(tx(done ? L2(`Today's ${GYM_MIN} minutes are done! You can still practise more.`, `आज के ${GYM_MIN} मिनट पूरे! चाहो तो और अभ्यास करो।`)
              : todayMin ? L2(`${left} more minutes to reach today's goal.`, `आज के लक्ष्य तक ${left} मिनट और।`) : L2(`Today's goal: ${GYM_MIN} minutes of typing.`, `आज का लक्ष्य: ${GYM_MIN} मिनट टाइपिंग।`)))}</p>
            <button class="btn big pulse" id="go" data-next>▶ ${esc(tx(todayMin && !done ? L2("Continue practice", "अभ्यास जारी रखो") : L2("Start practice", "अभ्यास शुरू करो")))} · ${ICONS[level]} ${esc(tx(LEVELS[level - 1].t))}</button></div>
        </div>
        <div class="gym-cards">
          <div class="gcard"><span class="k">⚡ ${esc(tx(L2("Best speed", "सबसे तेज़")))}</span><b>${st.best_wpm != null ? Math.round(st.best_wpm) : "–"}</b><span class="u">${esc(tx(L2("words/min", "शब्द/मिनट")))}</span></div>
          <div class="gcard"><span class="k">🎯 ${esc(tx(L2("Your target", "तुम्हारा लक्ष्य")))}</span><b>${target}</b><span class="u">${esc(tx(L2("words/min", "शब्द/मिनट")))}</span></div>
          <div class="gcard"><span class="k">📅 ${esc(tx(L2(`${GYM_MIN}-minute days`, `${GYM_MIN} मिनट वाले दिन`)))}</span><b>${st.days || 0}</b><span class="u">${esc(tx(L2("of 5 for the badge", "बैज के लिए 5 में से")))}</span></div>
          <div class="gcard wide"><span class="k">📈 ${esc(tx(L2("My last practices", "मेरे पिछले अभ्यास")))}</span>${st.recent.length >= 2 ? spark(st.recent.map((r) => r.wpm)) : `<span class="u">${esc(tx(L2("Your speed line appears after two practices.", "दो अभ्यास के बाद तुम्हारी स्पीड की लाइन दिखेगी।")))}</span>`}
            ${trend != null ? `<span class="trend ${trend >= 0 ? "up" : "down"}">${trend >= 0 ? "▲" : "▼"} ${Math.abs(trend)} ${esc(tx(L2("vs last day", "पिछले दिन से")))}</span>` : ""}</div>
        </div>
        ${st.tricky_keys.length ? `<div class="tricky"><span>🧩 ${esc(tx(L2("Keys to practise:", "इन बटनों का अभ्यास करो:")))}</span>${st.tricky_keys.map((k) => `<kbd>${esc(k === " " ? "space" : k.toUpperCase())}</kbd>`).join("")}
          <button class="btn ghost small" id="drill">🎯 ${esc(tx(L2("Practise these", "इनका अभ्यास")))}</button></div>` : ""}
        <h2 class="sec">${esc(tx(L2("Levels", "स्तर")))}</h2>
        <div class="lvl-path">${lvls.map((l) => { const state = l.id < level ? "done" : l.id === level ? "now" : "";
          return `<button class="lvl ${state}" data-lv="${l.id}"><span class="n">${l.id}</span><span class="ic">${ICONS[l.id]}</span><span class="t">${esc(tx(l.t))}</span>
            <span class="d">${state === "done" ? "✅ " + esc(tx(L2("Passed", "पास"))) : state === "now" ? "⭐ " + esc(tx(L2("Your level", "तुम्हारा स्तर"))) : esc(tx(L2("Try it", "आज़माओ")))}</span></button>`; }).join("")}</div>
        <button class="btn ghost" id="edit" style="margin-top:16px">✍️ ${esc(tx(L2("Change my words", "मेरे शब्द बदलो")))}</button>`;
      P.$("[data-back]").onclick = () => P.go("home");
      P.$("#edit").onclick = () => myWordsForm(() => P.go("typing", {}));
      P.$("#go").onclick = () => P.go("typing", { go: true, lv: 0 }); // today's mix: never only "asdf"
      if (P.$("#drill")) P.$("#drill").onclick = () => P.go("typing", { go: true, lv: 9, keys: st.tricky_keys });
      app().querySelectorAll("[data-lv]").forEach((b) => b.onclick = () => P.go("typing", { go: true, lv: +b.dataset.lv }));
      const opts = [{ id: String(level), words: ["start", "shuru", "शुरू", "haan", "हाँ", "continue", "jari", "जारी", "chalo", "चलो"] }];
      S.hook = async (t) => { const id = P.matchOption(t, opts); if (id) { P.go("typing", { go: true, lv: 0 }); return true; } return false; };
      S.expect = opts[0].words;
      if (announce) P.say(done ? L2(`You already typed ${todayMin} minutes today. Well done! You can practise more if you like.`, `आज तुमने ${todayMin} मिनट टाइप कर लिया। बहुत बढ़िया! चाहो तो और अभ्यास करो।`)
        : todayMin ? L2(`Welcome back! ${left} more minutes for today's goal. Say start, or tap the button.`, `फिर से स्वागत! आज के लक्ष्य के लिए ${left} मिनट और। 'शुरू' बोलो या बटन दबाओ।`)
        : L2(`Typing Skills! Ten minutes a day makes your fingers fast. Your level is ${LEVELS[level - 1].t.en}. Say start, or tap the button.`, `टाइपिंग कौशल! रोज़ दस मिनट से उंगलियाँ तेज़ होती हैं। तुम्हारा स्तर है ${LEVELS[level - 1].t.hi}। 'शुरू' बोलो या बटन दबाओ।`));
      return;
    }
    // ---- the practice session
    // Today's practice: the child's level, plus sentences from their lessons and, as they grow, paragraphs.
    const MIX = { id: 0, t: L2("Today's practice", "आज का अभ्यास"), lines: (w) => {
      const base = LEVELS[level - 1].lines(w), les = lessonLines(), para = LEVELS[4].lines(w);
      if (level <= 1) return [...base, ...LEVELS[1].lines(w).slice(0, 6)];
      if (level === 2) return [...base, ...les.filter((x) => x.length <= 45).slice(0, 4), ...LEVELS[2].lines(w).slice(0, 4)];
      if (level <= 3) return [...base, ...les.slice(0, 5), ...para.slice(0, 3)];
      return [...para, ...les.slice(0, 6), ...LEVELS[3].lines(w)];
    } };
    const drill = params.lv === 9 && (params.keys || []).length;
    const lv = drill ? { id: 9, t: L2("Tricky keys", "मुश्किल बटन"), lines: () => drillLines(params.keys) } : params.lv === 0 ? MIX : params.lv === 8 ? HINDI_SCRIPT : LEVELS[Math.max(1, Math.min(TOP, params.lv || level)) - 1];
    const pool = lv.lines(words);
    const left0 = done ? 300 : Math.max(60, Math.round((GYM_MIN - (st.today_min || 0)) * 60)); // goal done: 5 more minutes
    app().innerHTML = `<button class="back" data-back>← ${esc(tx(L2("Typing Skills", "टाइपिंग कौशल")))}</button>
      <div class="gym-top"><div class="ring-box sm">${ring(0, `<b id="tm">${Math.floor(left0 / 60)}:${String(left0 % 60).padStart(2, "0")}</b><small id="tmS">${esc(tx(L2("left", "बाकी")))}</small>`, 96)}</div>
        <div style="flex:1"><h1 style="margin:0">${ICONS[lv.id] || "🎯"} ${esc(tx(lv.t))}</h1><p class="muted" style="margin:0">${esc(tx(L2("The clock runs only while you type.", "घड़ी सिर्फ़ तब चलती है जब तुम टाइप करते हो।")))}</p></div>
        <div class="live"><div><b id="sW">–</b><span>${esc(tx(L2("words/min", "शब्द/मिनट")))}</span></div><div><b id="sA">–</b><span>${esc(tx(L2("correct", "सही")))}</span></div>
          <div><b id="sL">0</b><span>${esc(tx(L2("lines", "लाइन")))}</span></div><div class="combo" id="cb" hidden>🔥 <b id="sC">0</b></div></div></div>
      <div class="stage"><div class="target gym-line" id="tg"></div><div class="next-line" id="nx"></div>
      <input class="inp" id="ty" autocomplete="off" spellcheck="false" aria-label="${esc(tx(L2("Type here", "यहाँ टाइप करो")))}">
      ${P.kbd ? P.kbd() : ""}
      <div class="row" style="justify-content:center;margin-top:12px"><button class="btn ghost" id="stop">⏹ ${esc(tx(L2("Finish", "खत्म करो")))}</button></div></div>`;
    const body = P.$(".stage"), inp = P.$("#ty"), tg = P.$("#tg"), nx = P.$("#nx");
    let line = "", lineT0 = null, active = 0, lastKey = 0, over = false, k = 0, combo = 0, bestCombo = 0, typedSecs = 0;
    const results = [], tricky = {}, startedAt = new Date().toISOString();
    const order = pool.slice().sort(() => Math.random() - 0.5);
    const next = () => { line = order[k++ % order.length]; lineT0 = null; inp.value = ""; nx.textContent = order[k % order.length] || ""; paint(); };
    function paint() {
      const v = inp.value;
      tg.innerHTML = [...line].map((ch, i) => i < v.length ? `<span class="${v[i] === ch ? "g" : "r"}">${esc(ch)}</span>` : i === v.length ? `<span class="c">${esc(ch)}</span>` : esc(ch)).join("");
      if (P.kbdNext && lv.id !== 8) { const ok = line.startsWith(v); P.kbdNext(body, ok ? line[v.length] || "\n" : null, !ok); }
    }
    const lev = (a, b) => { const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]); for (let j = 1; j <= b.length; j++) d[0][j] = j; for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); return d[a.length][b.length]; };
    const tot = () => { const chars = results.reduce((x, r) => x + r.chars, 0), errors = results.reduce((x, r) => x + r.errors, 0), secs = results.reduce((x, r) => x + r.secs, 0);
      return { chars, errors, wpm: secs ? Math.min(150, (chars - errors) / 5 / (secs / 60)) : 0, acc: chars ? (100 * (chars - errors)) / chars : 0 }; };
    const finishLine = () => {
      const v = inp.value.trim(); if (v.length < line.length * 0.6) return;
      const errors = Math.min(v.length, lev(v, line)), secs = Math.max((Date.now() - (lineT0 || Date.now())) / 1000, 1.5);
      [...line].forEach((ch, i) => { if (v[i] !== ch && ch !== " ") tricky[ch.toLowerCase()] = (tricky[ch.toLowerCase()] || 0) + 1; });
      results.push({ chars: v.length, errors, secs }); typedSecs += secs;
      combo = errors === 0 ? combo + 1 : 0; bestCombo = Math.max(bestCombo, combo);
      const t = tot(); P.sound(errors === 0 ? "ok" : "pop");
      P.$("#sW").textContent = Math.round(t.wpm); P.$("#sA").textContent = Math.round(t.acc) + "%"; P.$("#sL").textContent = results.length;
      const cb = P.$("#cb"); cb.hidden = combo < 2; P.$("#sC").textContent = combo; if (combo >= 2) { cb.classList.remove("pop"); void cb.offsetWidth; cb.classList.add("pop"); }
      if (combo === 5 || combo === 10) P.say(L2(`${combo} perfect lines in a row!`, `लगातार ${combo} लाइन बिल्कुल सही!`), { remember: false });
      else if (errors > line.length / 4) P.say(L2("Slow down a little. Correct first, fast later.", "थोड़ा धीरे। पहले सही, फिर तेज़।"), { remember: false });
      else if (results.length % 6 === 0) P.say([L2("Great rhythm! Keep going.", "बढ़िया लय! ऐसे ही चलते रहो।"), L2("Look at the screen, not the keys.", "बटनों को नहीं, स्क्रीन को देखो।"), L2("Sit straight and keep your fingers on the middle row.", "सीधे बैठो और उंगलियाँ बीच की लाइन पर रखो।")][(results.length / 6) % 3 | 0], { remember: false });
      next();
    };
    inp.addEventListener("input", () => { const now = Date.now(); if (!lineT0 && inp.value) lineT0 = now; lastKey = now; paint(); if (inp.value === line) finishLine(); });
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") finishLine(); });
    inp.addEventListener("paste", (e) => e.preventDefault()); // typed, not pasted: the speed must be real
    const ringFg = app().querySelector(".gym-top .ring-fg"), C = 2 * Math.PI * 54;
    const tick = setInterval(() => {
      if (!document.body.contains(inp)) return clearInterval(tick);
      const typing = Date.now() - lastKey < 10000;
      if (typing) active++;
      const left = Math.max(0, left0 - active), tm = P.$("#tm"), tmS = P.$("#tmS");
      if (tm) tm.textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
      if (tmS) tmS.textContent = tx(typing || !lastKey ? L2("left", "बाकी") : L2("paused", "रुका"));
      if (ringFg) ringFg.setAttribute("stroke-dashoffset", C * (1 - active / left0));
      if (!left) end();
      else if (active === Math.round(left0 / 2) && left0 >= 420) P.say(L2("Halfway there! Shake your hands, take a deep breath, and keep going.", "आधा हो गया! हाथ हिलाओ, लंबी साँस लो, और चलते रहो।"), { remember: false });
    }, 1000);
    async function end() {
      if (over) return; over = true; clearInterval(tick); if (S.stopHelp) { S.stopHelp(); S.stopHelp = null; }
      const t = tot(), w = Math.round(t.wpm), a = Math.round(t.acc), secs = Math.round(active);
      if (!results.length) { // nothing typed: no praise, just a friendly way back in
        body.innerHTML = `<div class="center gym-end"><div class="big-ic">🙂</div><h2>${esc(tx(L2("You haven't typed a line yet", "तुमने अभी एक भी लाइन टाइप नहीं की")))}</h2>
          <p class="lead">${esc(tx(L2("Type one line and press Enter. Didi will count your speed.", "एक लाइन टाइप करो और Enter दबाओ। दीदी तुम्हारी स्पीड गिनेगी।")))}</p>
          <div class="row" style="justify-content:center"><button class="btn big" id="again" data-next>⌨️ ${esc(tx(L2("Let's try", "चलो कोशिश करें")))}</button><button class="btn ghost" id="back">← ${esc(tx(L2("Typing Skills", "टाइपिंग कौशल")))}</button></div></div>`;
        P.$("#again").onclick = () => P.go("typing", params); P.$("#back").onclick = () => P.go("typing", {});
        S.hook = async (x) => { if (P.matchOption(x, [{ id: "y", words: ["haan", "हाँ", "हां", "yes", "ok", "chalo", "चलो", "try", "कोशिश"] }])) { P.go("typing", params); return true; } return false; };
        return P.say(L2("You haven't typed anything yet. Shall we try one line together?", "तुमने अभी कुछ टाइप नहीं किया। चलो एक लाइन साथ में टाइप करें?"));
      }
      const before = await typingStats(s);
      const res = await P.api.save_typing_session(s.id, { source: "gym", level: String(lv.id), started_at: startedAt, active_seconds: Math.max(secs, Math.round(typedSecs)),
        lines: results.length, chars: t.chars, errors: t.errors, best_wpm: w, tricky_keys: tricky });
      const st2 = await typingStats(s), today = Math.round(st2.today_min || 0);
      const up = (lv.id === level || lv.id === 0) && level < TOP && results.length >= 8 && a >= 90 && w >= Math.max(5, Math.round(target * 0.6));
      if (up) store("gym", level + 1);
      const newBest = before.best_wpm != null && w > before.best_wpm && results.length >= 3;
      const goalNow = today >= GYM_MIN && (before.today_min || 0) < GYM_MIN;
      const keys = Object.entries(tricky).sort((x, y) => y[1] - x[1]).slice(0, 4).map((x) => x[0]);
      const few = results.length < 3;
      const [ic, head] = goalNow ? ["🏅", L2(`Today's ${GYM_MIN} minutes are done!`, `आज के ${GYM_MIN} मिनट पूरे!`)] : newBest ? ["🚀", L2("New record speed!", "नया स्पीड रिकॉर्ड!")]
        : up ? ["🔓", L2("Level passed!", "स्तर पास!")] : few ? ["🌱", L2("A good start", "अच्छी शुरुआत")] : a < 80 ? ["🐢", L2("Slow and correct wins", "धीरे और सही, यही जीत है")] : ["👍", L2("Good practice", "अच्छा अभ्यास")];
      body.innerHTML = `<div class="center gym-end"><div class="big-ic">${ic}</div><h2>${esc(tx(head))}</h2>
        <div class="gym-cards">
          <div class="gcard"><span class="k">⚡ ${esc(tx(L2("Speed", "स्पीड")))}</span><b>${w}</b><span class="u">${esc(tx(L2("words/min", "शब्द/मिनट")))}${before.best_wpm != null ? ` · ${esc(tx(L2("best", "सबसे अच्छा")))} ${Math.round(Math.max(before.best_wpm, w))}` : ""}</span></div>
          <div class="gcard"><span class="k">🎯 ${esc(tx(L2("Correct", "सही")))}</span><b>${a}%</b><span class="u">${t.errors} ${esc(tx(L2("mistakes", "गलतियाँ")))}</span></div>
          <div class="gcard"><span class="k">✅ ${esc(tx(L2("Lines", "लाइन")))}</span><b>${results.length}</b><span class="u">${bestCombo >= 2 ? `🔥 ${bestCombo} ${esc(tx(L2("perfect in a row", "लगातार सही")))}` : ""}</span></div>
          <div class="gcard"><div class="ring-box xs">${ring(today / GYM_MIN, `<b>${today}</b><small>/${GYM_MIN}</small>`, 76)}</div><span class="u">${esc(tx(today >= GYM_MIN ? L2("Today's goal done", "आज का लक्ष्य पूरा") : L2(`${GYM_MIN - today} min left today`, `आज ${GYM_MIN - today} मिनट बाकी`)))}</span></div>
        </div>
        ${keys.length ? `<div class="tricky"><span>🧩 ${esc(tx(L2("Tricky keys today:", "आज के मुश्किल बटन:")))}</span>${keys.map((x) => `<kbd>${esc(x.toUpperCase())}</kbd>`).join("")}</div>` : ""}
        ${up ? `<p class="lead">🔓 ${esc(tx(L2("Your next level: ", "तुम्हारा अगला स्तर: ")))}<b>${esc(tx(LEVELS[level].t))}</b></p>` : ""}
        <div class="row" style="justify-content:center">
          ${today >= GYM_MIN ? "" : `<button class="btn big" id="more" data-next>▶ ${esc(tx(L2("Keep going", "जारी रखो")))}</button>`}
          ${keys.length ? `<button class="btn ${today >= GYM_MIN ? "big" : "ghost"}" id="drill2">🎯 ${esc(tx(L2("Practise tricky keys", "मुश्किल बटनों का अभ्यास")))}</button>` : ""}
          <button class="btn ghost" id="hub">⌨️ ${esc(tx(L2("Typing Skills", "टाइपिंग कौशल")))}</button><button class="btn ghost" id="home">🏠 ${esc(P.L("home"))}</button></div></div>`;
      if (P.$("#more")) P.$("#more").onclick = () => P.go("typing", { go: true, lv: up ? level + 1 : lv.id, keys: params.keys });
      if (P.$("#drill2")) P.$("#drill2").onclick = () => P.go("typing", { go: true, lv: 9, keys });
      P.$("#hub").onclick = () => P.go("typing", {}); P.$("#home").onclick = () => P.go("home");
      if (P.clap && (goalNow || newBest || up)) P.clap();
      if ((st2.days || 0) >= 5 && P.award) P.award("typing_week");
      if (P.checkBadges) P.checkBadges(S.summary);
      const nums = L2(`${w} words a minute, ${a} percent correct.`, `${w} शब्द प्रति मिनट, ${a} प्रतिशत सही।`);
      const tail = today >= GYM_MIN ? L2(" See you tomorrow!", " कल फिर मिलते हैं!") : L2(` ${GYM_MIN - today} minutes left for today.`, ` आज के ${GYM_MIN - today} मिनट बाकी हैं।`);
      const msg = goalNow ? L2(`Ten minutes done today! ${nums.en}`, `आज के दस मिनट पूरे! ${nums.hi}`)
        : newBest ? L2(`A new record! ${nums.en}`, `नया रिकॉर्ड! ${nums.hi}`)
        : few ? L2(`You typed ${results.length} line${results.length > 1 ? "s" : ""}. Type a few more lines and your speed will be clearer.`, `तुमने ${results.length} लाइन टाइप की। कुछ लाइन और टाइप करो, तब स्पीड ठीक से पता चलेगी।`)
        : a < 80 ? L2(`${nums.en} Go a little slower and look at each letter.`, `${nums.hi} थोड़ा धीरे चलो और हर अक्षर देखो।`)
        : L2(`Well done! ${nums.en}`, `शाबाश! ${nums.hi}`);
      P.say(L2(msg.en + (goalNow ? "" : tail.en) + (up ? " A new level is ready for you!" : ""), msg.hi + (goalNow ? "" : tail.hi) + (up ? " तुम्हारे लिए नया स्तर तैयार है!" : "")));
      void res;
    }
    P.$("#stop").onclick = end;
    P.$("[data-back]").onclick = async () => { await end(); if (!results.length) P.go("typing", {}); };
    next(); setTimeout(() => inp.focus(), 80);
    P.helpLadder && P.helpLadder({ body, lessonId: "gym", step: lv.id, target: () => body.querySelector(".kb-key.next") });
    if (announce) P.say(drill ? L2("These lines use your tricky keys. Go slowly and get each one right.", "इन लाइनों में तुम्हारे मुश्किल बटन हैं। धीरे-धीरे, हर बटन सही दबाओ।")
      : L2("Type the line you see, then press Enter. Correct first, fast later.", "जो लाइन दिख रही है वो टाइप करो, फिर Enter दबाओ। पहले सही, फिर तेज़।"));
  };

  /* ================================================================ Stage 3: AI coach (prompting) */
  P.promptsOpen = () => true; // open for every child
  const TASKS = [
    { id: "job", icon: "💼", t: L2("A job application", "नौकरी के लिए आवेदन"), why: L2("You want to apply for a part-time job at a shop near your home.", "तुम घर के पास एक दुकान पर पार्ट-टाइम काम के लिए आवेदन करना चाहते हो।"),
      ex: "I am a class 9 student. Write a short job application for a shop helper job, in 5 lines, in simple English." },
    { id: "translate", icon: "🔁", t: L2("A translation", "अनुवाद"), why: L2("Your grandmother got an English message. You want it in Hindi.", "दादी को अंग्रेज़ी में एक संदेश आया है। तुम्हें वो हिंदी में चाहिए।"),
      ex: "I am a student helping my grandmother. Translate this message into simple Hindi in 2 lines: Your bill is due on Monday." },
    { id: "explain", icon: "💡", t: L2("A simple explanation", "आसान समझ"), why: L2("You did not understand how rain is made, from your science class.", "विज्ञान की क्लास में बारिश कैसे बनती है, यह समझ नहीं आया।"),
      ex: "I am a class 6 student. Explain how rain is made, in 4 simple points." },
    { id: "plan", icon: "🗓️", t: L2("A study plan", "पढ़ाई का प्लान"), why: L2("Exams are in two weeks and you want a plan.", "दो हफ़्ते में परीक्षा है और तुम्हें प्लान चाहिए।"),
      ex: "I am a class 8 student. Make a 7-day study plan for maths, in a table." },
  ];
  const PART = { who: ["🙋", L2("Who I am", "मैं कौन हूँ")], what: ["🎯", L2("What I want", "मुझे क्या चाहिए")], format: ["📄", L2("What format", "किस रूप में")] };
  P.promptBox = function (box, task, onComplete) {
    box.innerHTML = `<div class="formula">${Object.entries(PART).map(([k, [i, l]]) => `<span class="fp" data-part="${k}">${i} ${esc(tx(l))}</span>`).join('<b>+</b>')}</div>
      <textarea class="inp prompt-in" id="pin" spellcheck="true" placeholder="${esc(tx(L2("Write your prompt here...", "अपना प्रॉम्प्ट यहाँ लिखो...")))}"></textarea>
      <div class="row"><button class="btn" id="pchk">✔ ${esc(tx(L2("Check my prompt", "मेरा प्रॉम्प्ट जाँचो")))}</button>
      <button class="btn ok hidden" id="ptry">🤖 ${esc(tx(L2("Try it with AI", "AI से आज़माओ")))}</button>
      <button class="btn ghost" id="pex">👀 ${esc(tx(L2("Show an example", "एक उदाहरण दिखाओ")))}</button></div>
      <p class="lead" id="pcoach"></p><div class="card ai-answer hidden" id="pans"></div>`;
    const pin = P.$("#pin", box), coach = P.$("#pcoach", box);
    let tries = 0;
    P.$("#pex", box).onclick = () => { // an example for a DIFFERENT task, so the child still writes their own
      const other = TASKS.find((t) => t.id !== task.id);
      coach.innerHTML = `📝 ${esc(tx(L2("Example for another task:", "दूसरे काम का उदाहरण:")))} <i>${esc(other.ex)}</i>`;
      P.say(L2("Here is an example for a different task. Now write your own.", "यह दूसरे काम का उदाहरण है। अब अपना खुद का लिखो।"), { remember: false });
    };
    P.$("#pchk", box).onclick = async () => {
      tries++;
      const r = await P.api.check_prompt(S.student.id, pin.value);
      box.querySelectorAll("[data-part]").forEach((el) => el.classList.toggle("on", !!r.parts[el.dataset.part]));
      coach.textContent = (r.score === 3 ? "🌟 " : "💡 ") + tx(r.coach);
      P.say(r.coach, { remember: false });
      P.$("#ptry", box).classList.toggle("hidden", r.score < 3);
      if (r.score === 3) { P.clap && P.clap(); onComplete && onComplete(tries); }
    };
    P.$("#ptry", box).onclick = async () => {
      const ans = P.$("#pans", box); ans.classList.remove("hidden");
      ans.innerHTML = `⏳ ${esc(tx(L2("Didi's AI is thinking...", "दीदी का AI सोच रहा है...")))}`;
      const r = await P.api.try_prompt(S.student.id, pin.value, S.lang).catch(() => ({ text: null }));
      const txt = r && r.text ? (typeof r.text === "string" ? r.text : tx(r.text)) : null;
      ans.innerHTML = txt ? `<b>🤖 AI:</b><div class="ai-text">${esc(txt)}</div><p class="muted">${esc(tx(L2("Is this what you wanted? If not, change your prompt and try again. AI can make mistakes: always check.", "क्या यही चाहिए था? नहीं तो प्रॉम्प्ट बदलो और फिर आज़माओ। AI गलती कर सकता है: हमेशा जाँचो।")))}</p>`
        : `<p>${esc(tx(L2("The AI is not on this laptop yet, but your prompt is ready! Use it with your teacher on ChatGPT or Gemini when you have internet.", "इस लैपटॉप पर अभी AI नहीं है, पर तुम्हारा प्रॉम्प्ट तैयार है! इंटरनेट मिलने पर टीचर के साथ ChatGPT या Gemini पर इस्तेमाल करना।")))}</p>`;
      P.say(txt ? L2("Read the answer. Is it what you wanted? You can improve your prompt.", "जवाब पढ़ो। क्या यही चाहिए था? तुम प्रॉम्प्ट और अच्छा कर सकते हो।") : L2("Your prompt is ready to use.", "तुम्हारा प्रॉम्प्ट इस्तेमाल के लिए तैयार है।"), { remember: false });
    };
    setTimeout(() => pin.focus(), 80);
  };
  /* ---- AI coach course: every unit is Learn (cards) → Practise (hands-on) → Quiz. All units are open. */
  const Q = (q, opts, a, why) => ({ q, opts, a, why });
  const UNITS = [
    { id: "ai", icon: "🤖", t: L2("What is AI & Prompt?", "AI और प्रॉम्प्ट क्या है?"),
      learn: [
        { big: "🤖", t: L2("AI is a smart computer helper. You ask it a question, and it writes an answer for you.", "AI एक स्मार्ट कंप्यूटर सहायक है। तुम सवाल पूछते हो, और वह तुम्हारे लिए जवाब लिखता है।") },
        { big: "💬 ➜ 🤖", t: L2("Whatever you write or ask the AI is called a Prompt. Better prompt = better answer!", "तुम AI से जो भी लिखकर या बोलकर माँगते हो, उसे प्रॉम्प्ट कहते हैं। अच्छा प्रॉम्प्ट = अच्छा जवाब!"), en: "prompt" },
        { big: "🔍", t: L2("AI is fast, but sometimes it makes mistakes. Always read and check its answer.", "AI तेज़ है, पर कभी-कभी गलती कर सकता है। इसलिए जवाब हमेशा पढ़कर जाँचो।") },
        { big: "🔒", t: L2("Never tell AI your phone number, home address, or password.", "AI को अपना फ़ोन नंबर, घर का पता या पासवर्ड कभी मत बताओ।") },
      ],
      practise: { kind: "spot", say: L2("Is it safe to write this to an AI? Tap Safe or Not safe.", "क्या यह AI को लिखना सुरक्षित है? 'सुरक्षित' या 'सुरक्षित नहीं' दबाओ।"), items: [
        [L2("Explain how plants make food, in 3 points.", "पौधे भोजन कैसे बनाते हैं, 3 बिंदुओं में बताओ।"), true],
        [L2("My phone number is 98xxxxxx10.", "मेरा फ़ोन नंबर 98xxxxxx10 है।"), false],
        [L2("Write a short poem about rain.", "बारिश पर एक छोटी कविता लिखो।"), true],
        [L2("My password is pinky123.", "मेरा पासवर्ड pinky123 है।"), false],
        [L2("I live at house 14, near the temple, ...", "मैं मकान नंबर 14, मंदिर के पास रहता हूँ, ..."), false]] },
      quiz: [Q(L2("What is a prompt?", "प्रॉम्प्ट क्या है?"), [L2("What you ask the AI", "जो तुम AI से माँगते हो"), L2("A part of the mouse", "माउस का एक हिस्सा"), L2("A game", "एक खेल")], 0),
        Q(L2("Can AI give a wrong answer?", "क्या AI गलत जवाब दे सकता है?"), [L2("Yes, sometimes", "हाँ, कभी-कभी"), L2("No, never", "नहीं, कभी नहीं")], 0, L2("So we always check.", "इसलिए हम हमेशा जाँचते हैं।")),
        Q(L2("What is safe to tell an AI?", "AI को क्या बताना सुरक्षित है?"), [L2("My home address", "मेरे घर का पता"), L2("My class and what I want to learn", "मेरी कक्षा और मैं क्या सीखना चाहता हूँ"), L2("My password", "मेरा पासवर्ड")], 1)] },
    { id: "words", icon: "🔤", t: L2("English words for AI", "AI के लिए अंग्रेज़ी शब्द"),
      learn: [
        { big: "I am", t: L2("I am = मैं हूँ. Example: I am a student.", "I am = मैं हूँ। जैसे: I am a student."), en: "I am a student" },
        { big: "Write", t: L2("Write = लिखो. Example: Write a letter.", "Write = लिखो। जैसे: Write a letter."), en: "write" },
        { big: "Explain", t: L2("Explain = समझाओ. Example: Explain rain.", "Explain = समझाओ। जैसे: Explain rain."), en: "explain" },
        { big: "Translate", t: L2("Translate = अनुवाद करो. Example: Translate into Hindi.", "Translate = अनुवाद करो। जैसे: Translate into Hindi."), en: "translate" },
        { big: "Make", t: L2("Make = बनाओ. Example: Make a list.", "Make = बनाओ। जैसे: Make a list."), en: "make" },
        { big: "simple", t: L2("simple = आसान. points = बिंदु. lines = पंक्तियाँ.", "simple = आसान। points = बिंदु। lines = पंक्तियाँ।"), en: "simple" },
      ],
      practise: { kind: "match", say: L2("Match each English word with its Hindi meaning. Tap the English word, then its meaning.", "हर अंग्रेज़ी शब्द को उसके हिंदी मतलब से मिलाओ। पहले अंग्रेज़ी शब्द दबाओ, फिर उसका मतलब।"),
        items: [["Write", "लिखो"], ["Explain", "समझाओ"], ["Translate", "अनुवाद करो"], ["Make", "बनाओ"], ["simple", "आसान"], ["I am", "मैं हूँ"]], speak: ["write", "explain", "translate"] },
      quiz: [Q(L2('"Explain" means...', '"Explain" का मतलब...'), [L2("समझाओ", "समझाओ"), L2("खाओ", "खाओ"), L2("लिखो", "लिखो")], 0),
        Q(L2('"Make a list" means...', '"Make a list" का मतलब...'), [L2("सूची बनाओ", "सूची बनाओ"), L2("सूची पढ़ो", "सूची पढ़ो")], 0),
        Q(L2('How do you say "मैं छात्र हूँ"?', '"मैं छात्र हूँ" अंग्रेज़ी में कैसे कहेंगे?'), [L2("I am a student.", "I am a student."), L2("I is a student.", "I is a student."), L2("Me student.", "Me student.")], 0)] },
    { id: "sentence", icon: "🧩", t: L2("Make English sentences", "अंग्रेज़ी वाक्य बनाओ"),
      learn: [
        { big: "I am ...", t: L2("Start by saying who you are: I am a class 7 student.", "पहले बताओ तुम कौन हो: I am a class 7 student."), en: "I am a class seven student" },
        { big: "Please ...", t: L2("Then say what you want: Please explain how rain is made.", "फिर बताओ क्या चाहिए: Please explain how rain is made."), en: "please explain how rain is made" },
        { big: "in 5 lines", t: L2("Then say how: in 5 lines / in simple Hindi / in a table.", "फिर बताओ कैसे: in 5 lines / in simple Hindi / in a table।"), en: "in five lines" },
      ],
      practise: { kind: "build", say: L2("Tap the words in the right order to make the sentence.", "शब्दों को सही क्रम में दबाकर वाक्य बनाओ।"), items: (c) => [
        ["I", "am", "a", "class", String(c), "student."], ["Please", "explain", "how", "rain", "is", "made."], ["Write", "it", "in", "5", "lines."]] },
      quiz: [Q(L2("I ___ a student.", "I ___ a student."), [L2("am", "am"), L2("is", "is"), L2("are", "are")], 0),
        Q(L2("___ this message into Hindi.", "___ this message into Hindi."), [L2("Translate", "Translate"), L2("Eat", "Eat"), L2("Sleep", "Sleep")], 0),
        Q(L2("Explain it in 3 ___.", "Explain it in 3 ___."), [L2("points", "points"), L2("apples", "apples")], 0)] },
    { id: "formula", icon: "🧪", t: L2("The 3-part prompt", "3 हिस्सों वाला प्रॉम्प्ट"),
      learn: [
        { big: "🙋 + 🎯 + 📄", t: L2("A good prompt has 3 parts: who I am + what I want + what format.", "अच्छे प्रॉम्प्ट के 3 हिस्से: मैं कौन हूँ + मुझे क्या चाहिए + किस रूप में।") },
        { big: "🙋", t: L2("Who I am: I am a class 8 student.", "मैं कौन हूँ: I am a class 8 student."), en: "I am a class eight student" },
        { big: "🎯", t: L2("What I want: Explain the water cycle.", "मुझे क्या चाहिए: Explain the water cycle."), en: "explain the water cycle" },
        { big: "📄", t: L2("What format: in 4 simple points.", "किस रूप में: in 4 simple points."), en: "in four simple points" },
        { big: "❌ ➜ ✅", t: L2('"Rain?" is a weak prompt. "I am a class 6 student. Explain how rain is made, in 4 simple points." is strong.', '"Rain?" कमज़ोर प्रॉम्प्ट है। "I am a class 6 student. Explain how rain is made, in 4 simple points." मज़बूत है।') },
      ],
      practise: { kind: "sort", say: L2("Which part is this? Tap who, what or format.", "यह कौन-सा हिस्सा है? 'कौन', 'क्या' या 'रूप' दबाओ।"), items: [
        [L2("I am a class 9 student.", "मैं कक्षा 9 का छात्र हूँ।"), "who"],
        [L2("Write a job application for a shop.", "दुकान में काम के लिए अर्ज़ी लिखो।"), "what"],
        [L2("in 5 short lines", "5 छोटी लाइनों में"), "format"],
        [L2("I am a farmer's daughter.", "मैं एक किसान की बेटी हूँ।"), "who"],
        [L2("Make a study plan for maths.", "गणित की पढ़ाई का टाइम-टेबल बनाओ।"), "what"],
        [L2("in a table", "एक तालिका (टेबल) में"), "format"]] },
      quiz: [Q(L2("Which prompt is better?", "कौन-सा प्रॉम्प्ट बेहतर है?"), [L2('"Maths plan"', '"Maths plan"'), L2('"I am a class 8 student. Make a 7-day maths plan, in a table."', '"I am a class 8 student. Make a 7-day maths plan, in a table."')], 1),
        Q(L2('"Explain rain." What is missing?', '"Explain rain." इसमें क्या कमी है?'), [L2("Who I am and the format", "मैं कौन हूँ और रूप"), L2("Nothing", "कुछ नहीं")], 0),
        Q(L2('"in 3 points" is which part?', '"in 3 points" कौन-सा हिस्सा है?'), [L2("📄 Format", "📄 रूप"), L2("🙋 Who", "🙋 कौन"), L2("🎯 What", "🎯 क्या")], 0)] },
    { id: "write", icon: "✍️", t: L2("Write your own prompt", "अपना प्रॉम्प्ट खुद लिखो"), tasks: true },
    { id: "check", icon: "🔍", t: L2("Check the AI's answer", "AI का जवाब जाँचो"),
      learn: [
        { big: "🔍", t: L2("Read the AI's answer slowly. Does it answer your question?", "AI का जवाब धीरे से पढ़ो। क्या उसने तुम्हारे सवाल का जवाब दिया?") },
        { big: "📚", t: L2("Check facts in your book or ask your teacher.", "बातें अपनी किताब में देखो या टीचर से पूछो।") },
        { big: "🔁", t: L2("Not what you wanted? Change your prompt: add who you are or the format, and ask again.", "जो चाहिए था वो नहीं मिला? प्रॉम्प्ट बदलो: बताओ तुम कौन हो या किस रूप में चाहिए, और फिर पूछो।") },
      ],
      practise: { kind: "spot", yes: L2("Right", "सही"), no: L2("Wrong", "गलत"), say: L2("The AI said this. Is it right or wrong?", "AI ने यह कहा। क्या यह सही है या गलत?"), items: [
        [L2("The sun rises in the east.", "सूरज पूर्व दिशा में उगता है।"), true],
        [L2("2 + 2 = 5", "2 + 2 = 5"), false],
        [L2("Delhi is the capital of India.", "दिल्ली भारत की राजधानी है।"), true],
        [L2("Fish live on trees.", "मछलियाँ पेड़ों पर रहती हैं।"), false],
        [L2("Water boils at 100 °C.", "पानी 100 °C पर उबलता है।"), true]] },
      quiz: [Q(L2("The AI's answer is too long. What do you do?", "AI का जवाब बहुत लंबा है। क्या करोगे?"), [L2('Ask again: "in 3 short points"', 'फिर पूछो: "in 3 short points"'), L2("Give up", "छोड़ दो")], 0),
        Q(L2("How can you check a fact?", "किसी बात को कैसे जाँचोगे?"), [L2("Book or teacher", "किताब या टीचर"), L2("Just believe it", "बस मान लो")], 0),
        Q(L2("Did the AI write your homework for you?", "क्या AI को तुम्हारा होमवर्क लिखना चाहिए?"), [L2("No: AI helps me understand, I do my own work", "नहीं: AI समझने में मदद करता है, काम मैं खुद करता हूँ"), L2("Yes, copy it", "हाँ, कॉपी कर लो")], 0)] },
  ];
  const PASS = 67;
  const unitDone = (u) => u.tasks ? (store("prompts") || []).length > 0 : ((S.summary && S.summary.coach) || {})[u.id] >= PASS;
  const dots = (n, i) => `<div class="dots">${Array.from({ length: n }, (_, k) => `<i class="${k < i ? "done" : k === i ? "on" : ""}"></i>`).join("")}</div>`;
  /** Repeat-after-me: didi says an English word, the child says it, didi checks (English listening only). */
  async function sayBack(word, out) {
    if (!(S.caps && S.caps.stt && S.caps.stt.available)) { out.textContent = tx(L2("No microphone: say it out loud anyway!", "माइक नहीं है: फिर भी ज़ोर से बोलो!")); return; }
    out.textContent = "🎙️ " + tx(L2("Listening...", "सुन रही हूँ...")); P.setState && P.setState("listening");
    const r = await P.api.listen("en", null, 4, "auto", [word.toLowerCase()]).catch(() => null);
    P.setState && P.setState("idle");
    const heard = ((r && r.text) || "").toLowerCase().replace(/[^a-z ]/g, " ").trim();
    const w = word.toLowerCase().split(/\s+/), hit = w.filter((x) => heard.split(/\s+/).some((h) => h === x || (P.soundAlike ? P.soundAlike(h, x) : (x.length > 3 && P.fuzzyEq && P.fuzzyEq(h, x))))).length;
    const ok = w.length && hit / w.length >= 0.6;
    out.innerHTML = heard ? `${ok ? "✅" : "🔁"} ${esc(tx(L2("I heard:", "मैंने सुना:")))} <b>${esc(heard)}</b>` : "🔁 " + esc(tx(L2("I did not hear you. Try again.", "सुनाई नहीं दिया। फिर से बोलो।")));
    P.say(ok ? L2("Very good! Clear English.", "बहुत अच्छा! साफ़ अंग्रेज़ी।") : L2(`Listen and try again: ${word}`, `सुनो और फिर बोलो: ${word}`), { remember: false });
    return ok;
  }
  function speakEn(t) { P.say({ en: t }, { remember: false }); } // English voice, whatever the screen language

  function unitScreen(u, phase) {
    const s = S.student, wrap = `<button class="back" data-back>← ${esc(tx(L2("AI coach", "AI कोच")))}</button>
      <div class="lesson-head"><div class="badge">${u.icon}</div><div style="flex:1"><h1 style="margin:0">${esc(tx(u.t))}</h1>
      <div class="phases">${[["learn", "📖", L2("Learn", "सीखो")], ["practise", "✋", L2("Practise", "अभ्यास")], ["quiz", "🎯", L2("Quiz", "टेस्ट")]].map(([k, i, l], n, arr) =>
        `<span class="ph ${k === phase ? "on" : arr.findIndex((x) => x[0] === phase) > n ? "done" : ""}">${i} ${esc(tx(l))}</span>`).join("<b>›</b>")}</div></div></div>
      <div class="stage coach-stage" id="cs"></div>`;
    app().innerHTML = wrap;
    P.$("[data-back]").onclick = () => P.go("prompts");
    const box = P.$("#cs");
    if (phase === "learn") return learn(u, box);
    if (phase === "practise") return practise(u, box);
    return quiz(u, box);
  }
  function learn(u, box) {
    let i = 0;
    const show = () => {
      const c = u.learn[i], last = i === u.learn.length - 1;
      box.innerHTML = `${dots(u.learn.length, i)}<div class="lcard"><div class="lbig">${esc(c.big)}</div><p class="ltext">${esc(tx(c.t))}</p>
        ${c.en ? `<div class="row" style="justify-content:center"><button class="btn ghost" id="hear">🔊 ${esc(tx(L2("Hear the English", "अंग्रेज़ी सुनो")))}</button>
          ${S.caps && S.caps.stt && S.caps.stt.available ? `<button class="btn ghost" id="sayit">🎙️ ${esc(tx(L2("Now you say it", "अब तुम बोलो")))}</button>` : ""}</div><p class="muted center" id="heard"></p>` : ""}</div>
        <div class="row" style="justify-content:space-between"><button class="btn ghost" id="prev" ${i ? "" : "disabled"}>← ${esc(tx(L2("Back", "पीछे")))}</button>
        <button class="btn big" id="nxt" data-next>${last ? "✋ " + esc(tx(L2("Let's practise", "चलो अभ्यास करें"))) : esc(tx(L2("Next", "आगे"))) + " →"}</button></div>`;
      P.$("#prev").onclick = () => { i--; show(); };
      P.$("#nxt").onclick = () => { if (!last) { i++; return show(); } P.api.log_skill(S.student.id, "coach", "learn", 1, u.id); unitScreen(u, "practise"); };
      if (P.$("#hear")) P.$("#hear").onclick = () => speakEn(c.en);
      if (P.$("#sayit")) P.$("#sayit").onclick = () => sayBack(c.en, P.$("#heard"));
      S.expect = ["next", "aage", "आगे", "back", "peeche", "पीछे"];
      S.hook = async (t) => { const id = P.matchOption(t, [{ id: "n", words: ["next", "aage", "आगे", "samajh aaya", "समझ आया"] }, { id: "b", words: ["back", "peeche", "पीछे", "phir se", "फिर से"] }]);
        if (id === "n") { P.$("#nxt").click(); return true; } if (id === "b" && i) { i--; show(); return true; } return false; };
      P.say(c.t);
    };
    show();
  }
  function practise(u, box) {
    const p = u.practise, s = S.student;
    const doneBtn = (score) => { box.insertAdjacentHTML("beforeend", `<div class="center" style="margin-top:16px"><p class="lead">${score}</p><button class="btn big pulse" id="toQuiz" data-next>✅ ${esc(tx(L2("Take the quiz", "टेस्ट दो")))}</button></div>`);
      P.$("#toQuiz").onclick = () => unitScreen(u, "quiz"); P.clap && P.clap(); P.say(L2("Well practised! Now a small quiz.", "बढ़िया अभ्यास! अब एक छोटा टेस्ट।")); };
    P.say(p.say);
    if (p.kind === "spot") {
      let i = 0, right = 0;
      const yes = p.yes || L2("Safe", "सुरक्षित"), no = p.no || L2("Not safe", "सुरक्षित नहीं");
      const show = () => {
        if (i >= p.items.length) { box.innerHTML = `<div class="center"><div class="big-ic">🎯</div><h2>${right}/${p.items.length}</h2></div>`; return doneBtn(tx(L2(`${right} of ${p.items.length} right.`, `${p.items.length} में से ${right} सही।`))); }
        const [txt, ok] = p.items[i];
        box.innerHTML = `${dots(p.items.length, i)}<div class="spot-card">“${esc(tx(txt))}”</div><div class="row" style="justify-content:center"><button class="btn big ok" data-a="1">👍 ${esc(tx(yes))}</button><button class="btn big bad" data-a="0">👎 ${esc(tx(no))}</button></div><p class="lead center" id="fb"></p>`;
        const pick = (a) => { const good = a === ok; right += good ? 1 : 0; P.sound(good ? "ok" : "pop");
          P.$("#fb").innerHTML = good ? "✅ " + esc(tx(L2("Correct!", "सही!"))) : "❌ " + esc(tx(L2(`It is "${ok ? yes.en : no.en}".`, `यह "${ok ? yes.hi : no.hi}" है।`)));
          box.querySelectorAll("[data-a]").forEach((b) => (b.disabled = true)); setTimeout(() => { i++; show(); }, 1300); };
        box.querySelectorAll("[data-a]").forEach((b) => b.onclick = () => pick(b.dataset.a === "1"));
        S.expect = [yes.en.toLowerCase(), yes.hi, no.en.toLowerCase(), no.hi];
        S.hook = async (t) => { const id = P.matchOption(t, [{ id: "0", words: [no.en.toLowerCase(), no.hi, "nahi", "नहीं", "galat", "गलत"] }, { id: "1", words: [yes.en.toLowerCase(), yes.hi, "haan", "हाँ", "sahi", "सही"] }]); if (id) { pick(id === "1"); return true; } return false; };
      };
      return show();
    }
    if (p.kind === "match") {
      const pairs = p.items, left = pairs.map((x) => x[0]).sort(() => Math.random() - 0.5), right = pairs.map((x) => x[1]).sort(() => Math.random() - 0.5);
      let sel = null, got = 0, miss = 0;
      box.innerHTML = `<div class="match"><div>${left.map((w) => `<button class="mword en" data-l="${esc(w)}">${esc(w)}</button>`).join("")}</div><div>${right.map((w) => `<button class="mword" data-r="${esc(w)}">${esc(w)}</button>`).join("")}</div></div><p class="lead center" id="fb"></p>`;
      box.querySelectorAll("[data-l]").forEach((b) => b.onclick = () => { box.querySelectorAll("[data-l]").forEach((x) => x.classList.remove("sel")); b.classList.add("sel"); sel = b.dataset.l; speakEn(sel); });
      box.querySelectorAll("[data-r]").forEach((b) => b.onclick = () => {
        if (!sel) return P.say(L2("First tap an English word.", "पहले कोई अंग्रेज़ी शब्द दबाओ।"), { remember: false });
        const ok = pairs.some(([e, h]) => e === sel && h === b.dataset.r);
        if (ok) { const l = box.querySelector(`[data-l="${CSS.escape(sel)}"]`); l.classList.add("ok"); l.disabled = true; b.classList.add("ok"); b.disabled = true; got++; P.sound("ok"); sel = null;
          if (got === pairs.length) { if (p.speak && S.caps && S.caps.stt && S.caps.stt.available) return speakRound(); return doneBtn(tx(L2(`All matched with ${miss} mistakes.`, `सब मिल गए, ${miss} गलती के साथ।`))); } }
        else { miss++; b.classList.add("no"); setTimeout(() => b.classList.remove("no"), 500); P.sound("pop"); }
      });
      const speakRound = () => { let k = 0;
        const one = () => { if (k >= p.speak.length) return doneBtn(tx(L2("You matched and spoke the words!", "तुमने शब्द मिलाए और बोले भी!")));
          const w = p.speak[k]; box.innerHTML = `${dots(p.speak.length, k)}<div class="lcard"><div class="lbig">${esc(w)}</div><p class="ltext">${esc(tx(L2("Listen, then say it in English.", "सुनो, फिर अंग्रेज़ी में बोलो।")))}</p>
            <div class="row" style="justify-content:center"><button class="btn ghost" id="hear">🔊</button><button class="btn big" id="sayit" data-next>🎙️ ${esc(tx(L2("Say it", "बोलो")))}</button><button class="btn ghost" id="skip">${esc(tx(L2("Skip", "छोड़ो")))} →</button></div><p class="center lead" id="heard"></p></div>`;
          P.$("#hear").onclick = () => speakEn(w); P.$("#skip").onclick = () => { k++; one(); };
          P.$("#sayit").onclick = async () => { if (await sayBack(w, P.$("#heard"))) setTimeout(() => { k++; one(); }, 1200); };
          speakEn(w); };
        P.say(L2("Now say these words in English. Didi is listening.", "अब ये शब्द अंग्रेज़ी में बोलो। दीदी सुन रही है।")); one(); };
      return;
    }
    if (p.kind === "build") {
      const items = p.items(parseInt(s.cls, 10) || 7);
      let i = 0;
      const show = () => {
        if (i >= items.length) { box.innerHTML = `<div class="center"><div class="big-ic">🧩</div></div>`; return doneBtn(tx(L2("You built all the sentences!", "तुमने सारे वाक्य बना लिए!"))); }
        const want = items[i], chips = want.map((w, k) => [w, k]).sort(() => Math.random() - 0.5), got = [];
        box.innerHTML = `${dots(items.length, i)}<div class="built" id="built">&nbsp;</div><div class="chips">${chips.map(([w, k]) => `<button class="wchip" data-k="${k}">${esc(w)}</button>`).join("")}</div>
          <div class="row" style="justify-content:center"><button class="btn ghost" id="undo">↩ ${esc(tx(L2("Undo", "वापस")))}</button><button class="btn ghost" id="hear">🔊 ${esc(tx(L2("Hear it", "सुनो")))}</button></div><p class="lead center" id="fb"></p>`;
        const paint = () => (P.$("#built").innerHTML = got.length ? got.map((k) => `<span>${esc(want[k])}</span>`).join(" ") : "&nbsp;");
        box.querySelectorAll("[data-k]").forEach((b) => b.onclick = () => {
          const k = +b.dataset.k, need = got.length;
          if (want[k] !== want[need]) { b.classList.add("no"); setTimeout(() => b.classList.remove("no"), 500); P.sound("pop"); P.$("#fb").textContent = "💡 " + tx(L2(`Which word comes next after "${want[need - 1] || "..."}"?`, `"${want[need - 1] || "..."}" के बाद कौन-सा शब्द आएगा?`)); return; }
          got.push(k); b.disabled = true; b.classList.add("used"); paint(); P.sound("ok"); P.$("#fb").textContent = "";
          if (got.length === want.length) { P.$("#built").classList.add("ok"); speakEn(want.join(" ")); setTimeout(() => { i++; show(); }, 1800); }
        });
        P.$("#undo").onclick = () => { const k = got.pop(); if (k == null) return; const b = box.querySelector(`[data-k="${k}"]`); b.disabled = false; b.classList.remove("used"); paint(); };
        P.$("#hear").onclick = () => speakEn(want.join(" "));
      };
      return show();
    }
    if (p.kind === "sort") {
      let i = 0, right = 0;
      const show = () => {
        if (i >= p.items.length) { box.innerHTML = `<div class="center"><div class="big-ic">🧪</div><h2>${right}/${p.items.length}</h2></div>`; return doneBtn(tx(L2(`${right} of ${p.items.length} right.`, `${p.items.length} में से ${right} सही।`))); }
        const [txt, part] = p.items[i];
        box.innerHTML = `${dots(p.items.length, i)}<div class="spot-card">“${esc(tx(txt))}”</div><div class="formula big">${Object.entries(PART).map(([k, [ic, l]]) => `<button class="fp" data-p="${k}">${ic} ${esc(tx(l))}</button>`).join("")}</div><p class="lead center" id="fb"></p>`;
        const pick = (k) => { const ok = k === part; right += ok ? 1 : 0; P.sound(ok ? "ok" : "pop");
          box.querySelector(`[data-p="${part}"]`).classList.add("on");
          P.$("#fb").innerHTML = ok ? "✅ " + esc(tx(L2("Correct!", "सही!"))) : "❌ " + esc(tx(L2(`This is "${PART[part][1].en}".`, `यह "${PART[part][1].hi}" है।`)));
          box.querySelectorAll("[data-p]").forEach((b) => (b.disabled = true)); setTimeout(() => { i++; show(); }, 1400); };
        box.querySelectorAll("[data-p]").forEach((b) => b.onclick = () => pick(b.dataset.p));
        S.expect = ["who", "what", "format", "kaun", "kya", "roop"];
        S.hook = async (t) => { const id = P.matchOption(t, [{ id: "who", words: ["who", "kaun", "कौन"] }, { id: "what", words: ["what", "kya", "क्या"] }, { id: "format", words: ["format", "roop", "रूप"] }]); if (id) { pick(id); return true; } return false; };
      };
      return show();
    }
  }
  function quiz(u, box) {
    let i = 0, right = 0;
    const qs = u.quiz;
    const show = () => {
      if (i >= qs.length) {
        const pct = Math.round((100 * right) / qs.length), pass = pct >= PASS;
        P.api.log_skill(S.student.id, "coach", "quiz", pct, u.id);
        S.summary && ((S.summary.coach = S.summary.coach || {})[u.id] = Math.max(S.summary.coach[u.id] || 0, pct));
        const nx = UNITS[UNITS.indexOf(u) + 1];
        box.innerHTML = `<div class="center gym-end"><div class="ring-box">${ring(right / qs.length, `<b>${right}/${qs.length}</b><small>${pct}%</small>`)}</div>
          <h2>${pass ? "🌟 " + esc(tx(L2("Unit passed!", "यह भाग पास!"))) : "🔁 " + esc(tx(L2("Almost! Let's learn once more.", "बस थोड़ा और! चलो एक बार फिर सीखें।")))}</h2>
          <div class="row" style="justify-content:center">${pass && nx ? `<button class="btn big" id="nx" data-next>${nx.icon} ${esc(tx(L2("Next:", "अगला:")))} ${esc(tx(nx.t))} →</button>` : ""}
          ${pass ? "" : `<button class="btn big" id="re" data-next>📖 ${esc(tx(L2("Learn again", "फिर से सीखो")))}</button><button class="btn ghost" id="rq">🔁 ${esc(tx(L2("Quiz again", "फिर से टेस्ट")))}</button>`}
          <button class="btn ghost" id="hub">🤖 ${esc(tx(L2("All units", "सारे भाग")))}</button></div></div>`;
        if (P.$("#nx")) P.$("#nx").onclick = () => P.go("prompts", { unit: nx.id });
        if (P.$("#re")) P.$("#re").onclick = () => unitScreen(u, "learn");
        if (P.$("#rq")) P.$("#rq").onclick = () => unitScreen(u, "quiz");
        P.$("#hub").onclick = () => P.go("prompts");
        if (pass && P.clap) P.clap();
        return P.say(pass ? L2(`${right} out of ${qs.length}! You passed ${u.t.en}.`, `${qs.length} में से ${right}! तुमने '${u.t.hi}' पास कर लिया।`) : L2(`${right} out of ${qs.length}. Let's read the cards once more, then try again.`, `${qs.length} में से ${right}। चलो कार्ड एक बार फिर पढ़ें, फिर कोशिश करें।`));
      }
      const q = qs[i];
      box.innerHTML = `${dots(qs.length, i)}<h2 class="qq">${esc(tx(q.q))}</h2><div class="qopts">${q.opts.map((o, k) => `<button class="qopt" data-o="${k}"><span class="n">${"ABC"[k]}</span>${esc(tx(o))}</button>`).join("")}</div><p class="lead center" id="fb"></p>`;
      const pick = (k) => { const ok = k === q.a; right += ok ? 1 : 0; P.sound(ok ? "ok" : "pop");
        box.querySelectorAll("[data-o]").forEach((b) => { b.disabled = true; if (+b.dataset.o === q.a) b.classList.add("ok"); else if (+b.dataset.o === k) b.classList.add("no"); });
        P.$("#fb").innerHTML = (ok ? "✅ " + esc(tx(L2("Correct!", "सही!"))) : "❌ " + esc(tx(L2("The right answer is marked green.", "सही जवाब हरे रंग में है।")))) + (q.why ? " " + esc(tx(q.why)) : "");
        P.say(ok ? (q.why ? L2("Correct! " + q.why.en, "सही! " + q.why.hi) : L2("Correct!", "सही!")) : L2("Not this one. See the green answer.", "यह नहीं। हरा जवाब देखो।"), { remember: false });
        setTimeout(() => { i++; show(); }, 2000); };
      box.querySelectorAll("[data-o]").forEach((b) => b.onclick = () => pick(+b.dataset.o));
      const opts = q.opts.map((o, k) => ({ id: String(k), words: [["a", "b", "c"][k] + " ", ["pehla", "doosra", "teesra"][k], ["पहला", "दूसरा", "तीसरा"][k], tx(o).toLowerCase().slice(0, 30)] }));
      S.expect = opts.flatMap((o) => o.words.map((w) => w.trim()));
      S.hook = async (t) => { const id = P.matchOption(t, opts); if (id != null) { pick(+id); return true; } return false; };
      P.say(L2(`${q.q.en} ${q.opts.map((o, k) => `${"ABC"[k]}: ${o.en}`).join(". ")}`, `${q.q.hi} ${q.opts.map((o, k) => `${"ABC"[k]}: ${o.hi}`).join("। ")}`));
    };
    show();
  }
  function taskPicker(announce) {
    const doneTasks = store("prompts") || [];
    app().innerHTML = `<button class="back" data-back>← ${esc(tx(L2("AI coach", "AI कोच")))}</button><h1>✍️ ${esc(tx(L2("Write your own prompt", "अपना प्रॉम्प्ट खुद लिखो")))}</h1>
      <div class="formula big">${Object.values(PART).map(([i, l]) => `<span class="fp on">${i} ${esc(tx(l))}</span>`).join("<b>+</b>")}</div>
      <p class="muted">${esc(tx(L2("Didi will not write it for you. She will help you make your own prompt better.", "दीदी तुम्हारे लिए नहीं लिखेगी। वो तुम्हारा अपना प्रॉम्प्ट बेहतर बनाने में मदद करेगी।")))}</p>
      <div class="grid g2">${TASKS.map((t) => `<button class="tile" data-t="${t.id}"><span class="ic">${t.icon}</span><span class="t">${esc(tx(t.t))}</span><span class="d">${esc(tx(t.why))}</span>${doneTasks.includes(t.id) ? '<span class="tag ok">✅ ' + esc(tx(L2("Done", "पूरा"))) + "</span>" : ""}</button>`).join("")}</div>`;
    P.$("[data-back]").onclick = () => P.go("prompts");
    app().querySelectorAll("[data-t]").forEach((b) => b.onclick = () => P.go("prompts", { task: b.dataset.t }));
    if (announce) P.say(L2("Pick a task and write your own prompt. Use the three parts you learnt.", "एक काम चुनो और अपना प्रॉम्प्ट खुद लिखो। सीखे हुए तीन हिस्से इस्तेमाल करो।"));
  }
  P.screens.prompts = function (announce, params) {
    const s = S.student; if (!s) return P.go("profiles");
    const task = TASKS.find((t) => t.id === params.task);
    const unit = UNITS.find((u) => u.id === params.unit);
    if (unit) return unit.tasks ? taskPicker(announce) : unitScreen(unit, params.phase || "learn");
    if (!task) {
      const nDone = UNITS.filter(unitDone).length, first = UNITS.findIndex((u) => !unitDone(u));
      app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button>
        <div class="coach-hero"><div class="ring-box">${ring(nDone / UNITS.length, `<b>${nDone}/${UNITS.length}</b><small>${esc(tx(L2("units", "भाग")))}</small>`)}</div>
          <div style="flex:1"><h1 style="margin:0">🤖 ${esc(tx(L2("AI coach", "AI कोच")))}</h1>
          <p class="lead" style="margin:4px 0 10px">${esc(tx(L2("Learn how AI works, how to write strong prompts in English, and how to check AI's answers.", "जानो AI कैसे काम करता है, अंग्रेज़ी में अच्छा प्रॉम्प्ट कैसे लिखते हैं, और AI के जवाब की जाँच कैसे करते हैं।")))}</p>
          ${first >= 0 ? `<button class="btn big pulse" id="cont" data-next>▶ ${esc(tx(nDone ? L2("Continue:", "जारी रखो:") : L2("Start:", "शुरू करो:")))} ${UNITS[first].icon} ${esc(tx(UNITS[first].t))}</button>` : `<p class="lead">🏆 ${esc(tx(L2("All units passed! Now build your project.", "सारे भाग पास! अब अपना प्रोजेक्ट बनाओ।")))}</p>`}</div></div>
        <details class="card" ${nDone === 0 ? "open" : ""} style="margin-top:10px;padding:12px 16px;border:2px solid #C7D2FE;background:linear-gradient(135deg,#EEF2FF,#FFFBEB)">
          <summary style="cursor:pointer;font-weight:800;font-size:16px;list-style:none;display:flex;align-items:center;justify-content:space-between;gap:10px">
            <span>💡 ${esc(tx(L2("Before you start: How AI & Prompts work", "शुरू करने से पहले: AI और प्रॉम्प्ट कैसे काम करते हैं")))}</span>
            <span class="tag">${esc(tx(L2("Quick guide", "ज़रूरी जानकारी")))}</span>
          </summary>
          <div class="grid g3" style="margin-top:10px;gap:10px">
            <div class="card" style="padding:10px 12px"><b style="font-size:14px">🤖 ${esc(tx(L2("1. What is AI?", "1. AI क्या है?")))}</b><p class="muted" style="margin:4px 0 0;font-size:13.5px;line-height:1.35">${esc(tx(L2("A smart helper that explains topics, translates, and helps you practise.", "एक स्मार्ट सहायक जो कठिन विषय समझाता है, अनुवाद करता है और अभ्यास में मदद करता है।")))}</p></div>
            <div class="card" style="padding:10px 12px"><b style="font-size:14px">✍️ ${esc(tx(L2("2. What is a Prompt?", "2. प्रॉम्प्ट क्या है?")))}</b><p class="muted" style="margin:4px 0 0;font-size:13.5px;line-height:1.35">${esc(tx(L2("Your instruction: Who you are + What you want + Format.", "तुम्हारा निर्देश: मैं कौन हूँ + क्या चाहिए + किस रूप में।")))}</p></div>
            <div class="card" style="padding:10px 12px"><b style="font-size:14px">🔒 ${esc(tx(L2("3. Stay Safe & Check", "3. सुरक्षित रहो और जाँचो")))}</b><p class="muted" style="margin:4px 0 0;font-size:13.5px;line-height:1.35">${esc(tx(L2("Never share phone, address or password. Verify facts in your book.", "फ़ोन, पता या पासवर्ड न बताएं। जानकारी किताब से ज़रूर जाँचें।")))}</p></div>
          </div>
          <div class="row" style="margin-top:10px;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px">
            <span class="muted" style="font-size:14px"><b>${esc(tx(L2("Strong prompt example:", "अच्छे प्रॉम्प्ट का उदाहरण:")))}</b> ${esc(tx(L2("“I am a class 8 student. Explain photosynthesis in 3 simple points.”", "“मैं कक्षा 8 का छात्र हूँ। प्रकाश संश्लेषण को 3 आसान बिंदुओं में समझाओ।”")))}</span>
            <button class="btn ghost" id="hearEx" style="padding:6px 14px;font-size:14px">🔊 ${esc(tx(L2("Hear example", "उदाहरण सुनो")))}</button>
          </div>
        </details>
        <div class="unit-path">${UNITS.map((u, k) => { const d = unitDone(u), sc = ((S.summary && S.summary.coach) || {})[u.id];
          return `<button class="unit ${d ? "done" : k === first ? "now" : ""}" data-u="${u.id}" style="--i:${k}"><span class="n">${d ? "✓" : k + 1}</span><span class="ic">${u.icon}</span>
            <span class="t">${esc(tx(u.t))}</span><span class="d">${u.tasks ? `${(store("prompts") || []).length}/${TASKS.length} ${esc(tx(L2("tasks", "काम")))}` : d ? `🏆 ${sc}%` : sc != null ? `🔁 ${sc}%` : esc(tx(L2("Learn · Practise · Quiz", "सीखो · अभ्यास · टेस्ट")))}</span>
            ${k === first ? `<span class="tag">⭐ ${esc(tx(L2("Start here", "यहाँ से शुरू")))}</span>` : ""}</button>`; }).join("")}</div>
        <button class="continue" id="toProj" style="margin-top:14px"><span class="ic">🏗️</span><span class="ct"><span class="k">${esc(tx(L2("Then", "फिर")))}</span><span class="t">${esc(tx(L2("Build my project", "मेरा प्रोजेक्ट बनाओ")))}</span></span><span class="go">▶</span></button>`;
      if (P.$("#hearEx")) P.$("#hearEx").onclick = () => P.say(L2("I am a class eight student. Explain photosynthesis in three simple points.", "मैं कक्षा आठ का छात्र हूँ। प्रकाश संश्लेषण को तीन आसान बिंदुओं में समझाओ।"), { remember: false });
      P.$("[data-back]").onclick = () => P.go("home");
      app().querySelectorAll("[data-u]").forEach((b) => b.onclick = () => P.go("prompts", { unit: b.dataset.u }));
      if (P.$("#cont")) P.$("#cont").onclick = () => P.go("prompts", { unit: UNITS[first].id });
      P.$("#toProj").onclick = () => P.go("project");
      const opts = UNITS.map((u) => ({ id: u.id, words: [u.t.en.toLowerCase(), u.t.hi] }));
      if (first >= 0) opts.unshift({ id: UNITS[first].id, words: ["start", "shuru", "शुरू", "continue", "jari", "जारी", "chalo", "चलो"] });
      S.hook = async (t) => { const id = P.matchOption(t, opts); if (id) { P.go("prompts", { unit: id }); return true; } return false; };
      S.expect = opts.flatMap((o) => o.words).slice(0, 30);
      if (announce) P.say(first < 0 ? L2("You passed every unit of the AI coach! You can practise more or build your project.", "तुमने AI कोच के सारे भाग पास कर लिए! और अभ्यास करो या अपना प्रोजेक्ट बनाओ।")
        : L2(`Welcome to the AI coach! First we learn, then we practise, then a small quiz. Let's start with ${UNITS[first].t.en}. Say start, or tap it.`, `AI कोच में स्वागत है! पहले सीखेंगे, फिर अभ्यास, फिर छोटा टेस्ट। चलो '${UNITS[first].t.hi}' से शुरू करें। 'शुरू' बोलो या दबाओ।`));
      return;
    }
    app().innerHTML = `<button class="back" data-back>← ${esc(tx(L2("AI coach", "AI कोच")))}</button>
      <div class="lesson-head"><div class="badge">${task.icon}</div><h1 style="margin:0">${esc(tx(task.t))}</h1></div>
      <div class="stage"><p class="say-big">${esc(tx(task.why))}</p><div id="pbox"></div></div>`;
    P.$("[data-back]").onclick = () => P.go("prompts", { unit: "write" });
    P.promptBox(P.$("#pbox"), task, () => {
      const list = store("prompts") || []; if (!list.includes(task.id)) { list.push(task.id); store("prompts", list); P.api.log_skill(s.id, "coach", "quiz", 100, "write:" + task.id); }
      if (list.length >= 3 && P.award) P.award("prompt_pro");
    });
    P.helpLadder && P.helpLadder({ body: P.$(".stage"), lessonId: "prompt:" + task.id, step: 0, target: () => P.$("#pex") });
    if (announce) P.say(L2(`${task.why.en} Write a prompt for the AI. Remember: who you are, what you want, what format. Try first by yourself!`, `${task.why.hi} AI के लिए प्रॉम्प्ट लिखो। याद रखो: तुम कौन हो, क्या चाहिए, किस रूप में। पहले खुद कोशिश करो!`));
  };

  /* ================================================================ capstone project */
  P.projectOpen = () => true; // open for every child
  const PROJECTS = {
    resume: { icon: "📄", t: L2("My resume", "मेरा रिज़्यूमे"), fields: [["about", L2("About me (2 lines)", "मेरे बारे में (2 लाइन)"), 2], ["skills", L2("3 things I can do", "3 काम जो मैं कर सकता/सकती हूँ"), 3], ["learnt", L2("What I learnt on the laptop", "लैपटॉप पर मैंने क्या सीखा"), 2], ["goal", L2("My goal", "मेरा लक्ष्य"), 1]] },
    poster: { icon: "🪧", t: L2("A poster for a small shop", "छोटी दुकान का पोस्टर"), fields: [["shop", L2("Shop name", "दुकान का नाम"), 1], ["sells", L2("What it sells", "क्या बिकता है"), 2], ["offer", L2("Special offer", "खास ऑफ़र"), 1], ["slogan", L2("A short slogan", "एक छोटा नारा"), 1]] },
    village: { icon: "🌐", t: L2("A web page about my village or city", "मेरे गाँव/शहर का वेब पेज"), fields: [["place", L2("Name of the place", "जगह का नाम"), 1], ["about", L2("About it (3 lines)", "इसके बारे में (3 लाइन)"), 3], ["famous", L2("It is famous for", "यह किस लिए मशहूर है"), 2], ["fav", L2("My favourite spot there", "वहाँ मेरी पसंदीदा जगह"), 1]] },
    catalogue: { icon: "🛍️", t: L2("A product catalogue", "सामान की सूची (कैटलॉग)"), fields: [["shop", L2("Shop name", "दुकान का नाम"), 1], ["p1", L2("Product 1: name and price", "सामान 1: नाम और दाम"), 1], ["p2", L2("Product 2: name and price", "सामान 2: नाम और दाम"), 1], ["p3", L2("Product 3: name and price", "सामान 3: नाम और दाम"), 1], ["why", L2("Why buy from us?", "हमसे क्यों खरीदें?"), 2]] },
  };
  const page = (kind, v, name) => {
    const e = (x) => esc(x || "").replace(/\n/g, "<br>");
    const shell = (title, inner, color) => `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>${esc(title)}</title><style>body{font-family:'Segoe UI','Nirmala UI',sans-serif;margin:0;background:#fff7ec;color:#1f1b2d}.wrap{max-width:760px;margin:30px auto;background:#fff;border-radius:22px;padding:34px;box-shadow:0 10px 30px rgba(0,0,0,.08);border-top:12px solid ${color}}h1{margin:0 0 6px;color:${color}}h2{color:${color};margin:22px 0 6px;font-size:20px}p{font-size:18px;line-height:1.5}.foot{margin-top:26px;color:#888;font-size:14px}.big{font-size:44px;text-align:center}.offer{background:${color};color:#fff;border-radius:14px;padding:14px;text-align:center;font-size:24px;font-weight:700}.item{display:flex;justify-content:space-between;border-bottom:2px dashed #eee;padding:10px 0;font-size:20px}</style></head><body><div class="wrap">${inner}<p class="foot">Made by ${esc(name)} with AI Didi</p></div></body></html>`;
    if (kind === "resume") return shell(`${name} - Resume`, `<h1>${esc(name)}</h1><p>${e(v.about)}</p><h2>Skills</h2><p>${e(v.skills)}</p><h2>What I learnt</h2><p>${e(v.learnt)}</p><h2>My goal</h2><p>${e(v.goal)}</p>`, "#4F46E5");
    if (kind === "poster") return shell(v.shop, `<div class="big">🛒</div><h1 style="text-align:center;font-size:42px">${e(v.shop)}</h1><p style="text-align:center">${e(v.sells)}</p><div class="offer">${e(v.offer)}</div><p style="text-align:center;font-style:italic;font-size:22px">“${e(v.slogan)}”</p>`, "#E11D48");
    if (kind === "village") return shell(v.place, `<div class="big">🏞️</div><h1>${e(v.place)}</h1><p>${e(v.about)}</p><h2>Famous for</h2><p>${e(v.famous)}</p><h2>My favourite spot</h2><p>${e(v.fav)}</p>`, "#15803D");
    return shell(v.shop, `<h1>${e(v.shop)}</h1>${["p1", "p2", "p3"].map((k) => `<div class="item">🛍️ ${e(v[k])}</div>`).join("")}<h2>Why buy from us?</h2><p>${e(v.why)}</p>`, "#B45309");
  };
  P.screens.project = function (announce, params) {
    const s = S.student; if (!s) return P.go("profiles");
    if (!P.projectOpen()) { P.say(L2("Your project opens after the AI coach or Daily work skills.", "तुम्हारा प्रोजेक्ट AI कोच या 'रोज़ के काम' के बाद खुलेगा।")); return P.go("home"); }
    const kind = params.kind, proj = PROJECTS[kind], saved = store("project") || {};
    if (!proj) {
      app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button><h1>🏗️ ${esc(tx(L2("My capstone project", "मेरा बड़ा प्रोजेक्ट")))}</h1>
        <p class="lead">${esc(tx(L2("Build something real, save it, and show it to your class!", "कुछ असली बनाओ, सेव करो, और अपनी क्लास को दिखाओ!")))}</p>
        <div class="steps-row">${[["💡", L2("Plan with AI", "AI से प्लान")], ["✍️", L2("Write it yourself", "खुद लिखो")], ["💾", L2("Save", "सेव")], ["🎤", L2("Present", "दिखाओ और बताओ")]].map(([i, l], k) => `<span><b>${k + 1}</b> ${i} ${esc(tx(l))}</span>`).join("")}</div>
        <div class="grid g2">${Object.entries(PROJECTS).map(([k, p]) => `<button class="tile" data-k="${k}"><span class="ic">${p.icon}</span><span class="t">${esc(tx(p.t))}</span>${saved.kind === k ? `<span class="d">${saved.presented ? "🏆" : saved.file ? "💾" : "✍️"}</span>` : ""}</button>`).join("")}</div>`;
      P.$("[data-back]").onclick = () => P.go("home");
      app().querySelectorAll("[data-k]").forEach((b) => b.onclick = () => P.go("project", { kind: b.dataset.k, step: 0 }));
      if (announce) P.say(L2("Time for your big project! Pick one: a resume, a shop poster, a web page about your village, or a product catalogue.", "अब तुम्हारा बड़ा प्रोजेक्ट! एक चुनो: रिज़्यूमे, दुकान का पोस्टर, अपने गाँव का वेब पेज, या सामान की सूची।"));
      return;
    }
    const step = params.step || 0, vals = Object.assign({}, saved.kind === kind ? saved.vals : {}, params.vals || {});
    const head = `<button class="back" data-back>← ${esc(tx(L2("Projects", "प्रोजेक्ट")))}</button><div class="lesson-head"><div class="badge">${proj.icon}</div><div style="flex:1"><h1 style="margin:0">${esc(tx(proj.t))}</h1>
      <div class="dots">${[0, 1, 2, 3].map((k) => `<i class="${k < step ? "done" : k === step ? "on" : ""}"></i>`).join("")}</div></div></div>`;
    const goStep = (n, v) => P.go("project", { kind, step: n, vals: v || vals });
    if (step === 0) { // 1. plan with AI (a prompt for ideas, coached)
      app().innerHTML = `${head}<div class="stage"><p class="say-big">${esc(tx(L2("Step 1: ask the AI for ideas. Write a good prompt.", "कदम 1: AI से आइडिया माँगो। एक अच्छा प्रॉम्प्ट लिखो।")))}</p><div id="pbox"></div>
        <div class="row" style="justify-content:flex-end"><button class="btn" id="nx" data-next>${esc(tx(L2("Next: write it myself", "आगे: खुद लिखो")))} →</button></div></div>`;
      P.promptBox(P.$("#pbox"), { id: "project:" + kind }, null);
      P.$("#nx").onclick = () => goStep(1);
      P.$("[data-back]").onclick = () => P.go("project");
      if (announce) P.say(L2("First, plan with AI. Write a prompt asking for ideas for your project. Who you are, what you want, what format.", "पहले AI से प्लान बनाओ। अपने प्रोजेक्ट के आइडिया माँगने के लिए प्रॉम्प्ट लिखो। तुम कौन हो, क्या चाहिए, किस रूप में।"));
      return;
    }
    if (step === 1) { // 2. the child writes every part (didi does not do the work)
      app().innerHTML = `${head}<div class="stage"><p class="say-big">${esc(tx(L2("Step 2: write your project in your own words.", "कदम 2: अपना प्रोजेक्ट अपने शब्दों में लिखो।")))}</p>
        <div class="words-form">${proj.fields.map(([k, l, rows]) => `<label>${esc(tx(l))}${rows > 1 ? `<textarea class="inp" data-f="${k}" rows="${rows}" spellcheck="true">${esc(vals[k] || "")}</textarea>` : `<input class="inp" data-f="${k}" value="${esc(vals[k] || "")}" spellcheck="true">`}</label>`).join("")}</div>
        <p class="muted">🔒 ${esc(tx(L2("Do not write a phone number or home address.", "फ़ोन नंबर या घर का पता मत लिखना।")))}</p><p class="lead" id="miss"></p>
        <div class="row" style="justify-content:space-between"><button class="btn ghost" id="bk">← ${esc(P.L("back"))}</button><button class="btn" id="nx" data-next>${esc(tx(L2("Next: see and save", "आगे: देखो और सेव करो")))} →</button></div></div>`;
      const read = () => { const v = {}; app().querySelectorAll("[data-f]").forEach((i) => (v[i.dataset.f] = i.value.replace(/\b\d{10}\b/g, "").trim())); return v; };
      P.$("#bk").onclick = () => goStep(0, read());
      P.$("#nx").onclick = () => {
        const v = read(), empty = proj.fields.find(([k]) => (v[k] || "").length < 2);
        store("project", Object.assign({}, saved, { kind, vals: v }));
        if (empty) { P.$("#miss").textContent = "✍️ " + tx(L2(`Please fill: ${empty[1].en}`, `यह भरो: ${empty[1].hi}`)); return P.say(L2(`Almost! Please fill: ${empty[1].en}.`, `लगभग! यह भी भरो: ${empty[1].hi}।`)); }
        goStep(2, v);
      };
      P.$("[data-back]").onclick = () => { store("project", Object.assign({}, saved, { kind, vals: read() })); P.go("project"); };
      setTimeout(() => { const f = app().querySelector("[data-f]"); if (f) f.focus(); }, 80);
      if (announce) P.say(L2("Now you write it. Fill each box in your own words. You can use ideas from the AI, but write them yourself.", "अब तुम लिखो। हर डिब्बा अपने शब्दों में भरो। AI के आइडिया ले सकते हो, पर लिखना खुद है।"));
      return;
    }
    if (step === 2) { // 3. preview and save as a real file
      const html = page(kind, vals, s.name), fname = `Mera Project - ${proj.t.en.replace(/[^A-Za-z0-9 ]/g, "").slice(0, 28)}`;
      app().innerHTML = `${head}<div class="stage"><p class="say-big">${esc(tx(L2("Step 3: look at your project and save it.", "कदम 3: अपना प्रोजेक्ट देखो और सेव करो।")))}</p>
        <iframe class="proj-preview" sandbox="" title="preview"></iframe>
        <div class="row" style="justify-content:space-between;margin-top:12px"><button class="btn ghost" id="bk">✍️ ${esc(tx(L2("Change something", "कुछ बदलो")))}</button><button class="btn ok big" id="sv" data-next data-target>💾 ${esc(tx(L2("Save my project", "मेरा प्रोजेक्ट सेव करो")))}</button></div></div>`;
      P.$(".proj-preview").srcdoc = html;
      P.$("#bk").onclick = () => goStep(1);
      P.$("[data-back]").onclick = () => P.go("project");
      P.$("#sv").onclick = async () => {
        const r = await P.api.save_project(s.id, fname, html);
        if (!r || !r.ok) return P.say(L2("It did not save. Ask your teacher.", "सेव नहीं हुआ। टीचर से पूछो।"));
        store("project", { kind, vals, file: r.file, presented: saved.kind === kind && saved.presented });
        P.api.log_skill(s.id, "capstone", "built", 1, kind);
        P.clap && P.clap();
        await P.say(L2(`Saved as ${r.file}, in your own folder. You built a real project!`, `तुम्हारे फ़ोल्डर में ${r.file} नाम से सेव हो गया। तुमने एक असली प्रोजेक्ट बनाया!`));
        goStep(3);
      };
      if (announce) P.say(L2("Look, this is your project! If you like it, press Save.", "देखो, यह है तुम्हारा प्रोजेक्ट! अच्छा लगे तो सेव दबाओ।"));
      return;
    }
    // 4. present it: practise telling didi, then show the class
    const canHear = S.caps && S.caps.stt && S.caps.stt.available;
    app().innerHTML = `${head}<div class="stage center"><p class="say-big">${esc(tx(L2("Step 4: present your project. Tell what you made, and why.", "कदम 4: अपना प्रोजेक्ट दिखाओ। बताओ तुमने क्या बनाया और क्यों।")))}</p>
      <div class="card present-tips"><b>${esc(tx(L2("Say 3 things:", "3 बातें बोलो:")))}</b><ol><li>${esc(tx(L2("What I made", "मैंने क्या बनाया")))}</li><li>${esc(tx(L2("Who it is for", "यह किसके लिए है")))}</li><li>${esc(tx(L2("What I learnt", "मैंने क्या सीखा")))}</li></ol></div>
      ${canHear ? `<button class="btn big" id="talk" data-next>🎤 ${esc(tx(L2("Practise with didi", "दीदी के साथ अभ्यास")))}</button>` : ""}
      <button class="btn ok big" id="class">🙌 ${esc(tx(L2("I presented to my class", "मैंने क्लास को दिखाया")))}</button><p class="lead" id="pres"></p></div>`;
    P.$("[data-back]").onclick = () => P.go("project");
    const presented = async (how) => {
      store("project", Object.assign({}, store("project"), { presented: how }));
      P.api.log_skill(s.id, "capstone", "presented", 1, kind);
      if (P.award) await P.award("capstone");
    };
    if (P.$("#talk")) P.$("#talk").onclick = async () => {
      P.$("#pres").textContent = "🎤 …";
      const r = await P.listen({ raw: true, seconds: 30, mode: "b2" });
      const n = r && r.text ? r.text.split(/\s+/).filter(Boolean).length : 0;
      P.$("#pres").textContent = n ? `“${r.text}”` : "";
      if (n >= 10) { P.clap && P.clap(); await presented("didi"); P.say(L2("Wonderful presentation! Now show it to your class too.", "बहुत बढ़िया प्रस्तुति! अब अपनी क्लास को भी दिखाओ।")); }
      else P.say(L2("Good start! Say a little more: what you made, who it is for, and what you learnt.", "अच्छी शुरुआत! थोड़ा और बोलो: क्या बनाया, किसके लिए है, और क्या सीखा।"));
    };
    P.$("#class").onclick = async () => { P.clap && P.clap(); await presented("class"); P.say(L2("Well done! Your teacher will see it in the weekly review.", "शाबाश! तुम्हारे टीचर इसे साप्ताहिक समीक्षा में देखेंगे।")).then(() => P.go("home")); };
    if (announce) P.say(L2("Last step: present your project. Say what you made, who it is for, and what you learnt.", "आखिरी कदम: अपना प्रोजेक्ट दिखाओ। बताओ क्या बनाया, किसके लिए है, और क्या सीखा।"));
  };

  /* ================================================================ weekly mentor review (teacher) */
  P.weeklyReview = async function () {
    const r = await P.api.teacher_week(7);
    if (!r || !r.ok) return P.go("teacher", {});
    const T = (en, hi) => esc(tx(L2(en, hi)));
    const rows = r.students || [], lessonName = (id) => { const l = P.findLesson && P.findLesson(id); return l ? tx(l.title) : id; };
    const BN = P.BADGES || {};
    const away = rows.filter((x) => !x.last_active || Date.now() - new Date(x.last_active).getTime() > 7 * 864e5);
    const stuck = rows.filter((x) => x.stuck_on.length);
    const stars = rows.filter((x) => x.lessons_week >= 3 || x.badges_week.length).sort((a, b) => b.lessons_week - a.lessons_week).slice(0, 5);
    const conf = (c) => { const v = (w) => c[w] ? Object.values(c[w]).reduce((a, b) => a + b, 0) / Object.values(c[w]).length : null; const a = v("start"), b = v("week8") || v("week4"); return a == null ? "–" : b == null ? a.toFixed(1) : `${a.toFixed(1)} → ${b.toFixed(1)}`; };
    const last = r.last_review ? String(r.last_review.created_at).slice(0, 10) : null;
    app().innerHTML = `<div class="tdash"><header class="td-head"><div><h1>📅 ${T("Weekly review", "साप्ताहिक समीक्षा")}</h1>
        <p class="td-sub">${T("The last 7 days. Use it for your weekly check-in with the group.", "पिछले 7 दिन। समूह के साथ हफ़्ते की बैठक में इस्तेमाल करें।")} ${last ? `· ${T("Last review", "पिछली समीक्षा")}: ${last}` : ""}</p></div>
        <button class="td-btn ghost" id="bk">← ${T("Dashboard", "डैशबोर्ड")}</button></header>
      <section class="td-stats week-cards">
        <div class="td-card"><h2>🌟 ${T("Praise these children", "इनकी तारीफ़ करें")}</h2>${stars.map((x) => `<p>${esc(x.avatar || "🙂")} <b>${esc(x.name)}</b>: ${x.lessons_week} ${T("lessons", "पाठ")}${x.badges_week.length ? ` · ${x.badges_week.map((b) => (BN[b] ? BN[b].icon : "🏅")).join(" ")}` : ""}</p>`).join("") || `<p class="td-muted">–</p>`}</div>
        <div class="td-card"><h2>🙋 ${T("Sit with these children", "इनके साथ बैठें")}</h2>${stuck.map((x) => `<p><b>${esc(x.name)}</b>: ${x.stuck_on.map((l) => esc(lessonName(l))).join(", ")}</p>`).join("") || `<p class="td-muted">${T("Nobody was stuck for long.", "कोई ज़्यादा देर नहीं अटका।")}</p>`}</div>
        <div class="td-card"><h2>📞 ${T("Did not come this week", "इस हफ़्ते नहीं आए")}</h2>${away.map((x) => `<p>${esc(x.name)}</p>`).join("") || `<p class="td-muted">${T("Everyone came!", "सब आए!")}</p>`}</div>
      </section>
      <section class="td-card"><table class="td-table"><thead><tr><th>${T("Student", "छात्र")}</th><th>${T("Lessons", "पाठ")}</th><th>${T("On their own", "खुद से")}</th><th>⌨️ ${T("Typing min", "टाइपिंग मिनट")}</th><th>${T("Speed", "स्पीड")}</th><th>${T("Hints", "मदद")}</th><th>${T("Confidence (1-3)", "आत्मविश्वास (1-3)")}</th><th>${T("Project", "प्रोजेक्ट")}</th></tr></thead>
        <tbody>${rows.map((x) => `<tr><td><span class="td-av">${esc(x.avatar || "🙂")}</span>${esc(x.name)}</td><td>${x.lessons_week}</td><td>${x.lessons_alone}</td><td>${x.typing_min_week}</td>
          <td>${x.wpm_latest != null ? `${Math.round(x.wpm_first)} → <b>${Math.round(x.wpm_latest)}</b>` : "–"}</td><td>${x.hints_week}</td><td>${conf(x.confidence)}</td>
          <td>${x.capstone.includes("presented") ? "🏆" : x.capstone.includes("built") ? `💾 <button class="td-btn small" data-pres="${esc(x.id)}">${T("Presented", "दिखाया")}</button>` : "–"}</td></tr>`).join("")}</tbody></table></section>
      <section class="td-card"><h2>✅ ${T("Mark this week's review as done", "इस हफ़्ते की समीक्षा पूरी करें")}</h2>
        <textarea class="inp" id="note" rows="2" maxlength="500" placeholder="${T("Short note for the Sama team (no children's names, please)", "Sama टीम के लिए छोटा नोट (बच्चों के नाम नहीं)")}"></textarea>
        <button class="td-btn" id="done" style="margin-top:10px">✅ ${T("Review done", "समीक्षा पूरी")}</button><span id="doneMsg" class="td-muted"></span></section></div>`;
    P.$("#bk").onclick = () => P.go("teacher", { view: "dash" });
    app().querySelectorAll("[data-pres]").forEach((b) => b.onclick = async () => { await P.api.log_skill(b.dataset.pres, "capstone", "presented", 1, "teacher"); await P.api.award_badge(b.dataset.pres, "capstone"); b.outerHTML = "🏆"; });
    P.$("#done").onclick = async () => {
      const x = await P.api.teacher_mark_reviewed(P.$("#note").value, rows.length);
      P.$("#doneMsg").textContent = x && x.ok ? " ✓ " + tx(L2("Saved. Thank you!", "सेव हो गया। धन्यवाद!")) : "";
    };
  };
})();
