/* Typing Skills: a typing course that also teaches English (content/typing.json).
   Keys -> new words -> phrases -> sentences -> power words -> paragraphs -> real work. Every lesson is short (1 to 4
   minutes), ends with stars, and shows the Hindi meaning of what is typed.
   - A word is met three times: with its picture and meaning, in a sentence, and then typed from memory.
   - Phrases and sentences are typed by seeing, then some of them by listening.
   - Beside the course: a one-minute speed race, words to remember, the word book, tricky keys, lines from the lessons.
   All lessons are open; "Start" takes the child to the next one. The clock (10 minutes a day) runs only while typing. */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc;
  const L2 = (en, hi) => ({ en, hi });
  const tx = (m) => P.tx(m), T = (en, hi) => esc(tx({ en, hi }));
  const app = () => P.$("#app");
  const store = (k, v) => { const key = `pragati.${k}.${S.student.id}`; try { if (v === undefined) return JSON.parse(localStorage.getItem(key) || "null"); localStorage.setItem(key, JSON.stringify(v)); } catch (e) {} return null; };
  const GOAL = 10; // minutes of typing a day
  P.typingOpen = () => true; // open for every child from day one

  let DATA = null;
  async function load() {
    if (DATA) return DATA;
    const r = await fetch("content/typing.json", { cache: "no-store" }); if (!r.ok) throw new Error("typing.json");
    const d = await r.json();
    d.all = d.stages.flatMap((st) => st.lessons.map((l) => Object.assign(l, { stage: st })));
    d.words = d.all.filter((l) => l.stage.kind === "words").flatMap((l) => l.words.map((w) => ({ icon: w[0], en: w[1], hi: w[2], sen: w[3], senHi: w[4], lesson: l })));
    return (DATA = d);
  }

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
  const DRILL_WORDS = "the and you are was for this that with have from they will one all were when your can said there use each which she how their time has look two more write go see number way could people than first water been call who oil its now find long down day did get come made may part over new sound take only little work know place year live back give most very after thing our just name good sentence man think say great where help through much before line right too mean old any same tell boy follow came want show also around form three small set put end does another well large must big even such because turn here why ask went men read need land different home us move try kind hand picture again change off play spell air away animal house point page letter mother answer found study still learn should world high every near add food between own below country plant last school father keep tree never start city earth eye light thought head under story saw left few while along might close something seem next hard open example begin life always those both paper together got group often run important until children side feet car mile night walk white sea began grow took river four carry state once book hear stop without second later miss idea enough eat face watch far really almost let above girl sometimes mountain cut young talk soon list song being leave family quick zoo jump box fix quiz jam zip vex".split(" ");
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

  /* ---------------------------------------------------------------- the keyboard: a colour for every finger */
  const KEYS = ["1234567890-=", "qwertyuiop", "asdfghjkl;'", "zxcvbnm,./"];
  const SHIFTED = { "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0", _: "-", "+": "=", ":": ";", '"': "'", "<": ",", ">": ".", "?": "/" };
  const FINGER = {}; // key -> finger: 0..3 the left hand from the little finger, 4 the thumbs, 5..8 the right hand to the little finger
  ["1qaz", "2wsx", "3edc", "45rtfgvb", " ", "67yuhjnm", "8ik,", "9ol.", "0-=p;'/"].forEach((ks, f) => [...ks].forEach((k) => (FINGER[k] = f)));
  const FNAME = [L2("left little finger", "बाएँ हाथ की छोटी उंगली"), L2("left ring finger", "बाएँ हाथ की अनामिका (छोटी के पास वाली)"), L2("left middle finger", "बाएँ हाथ की बीच की उंगली"), L2("left pointing finger", "बाएँ हाथ की पहली उंगली"),
    L2("thumb", "अंगूठा"), L2("right pointing finger", "दाएँ हाथ की पहली उंगली"), L2("right middle finger", "दाएँ हाथ की बीच की उंगली"), L2("right ring finger", "दाएँ हाथ की अनामिका (छोटी के पास वाली)"), L2("right little finger", "दाएँ हाथ की छोटी उंगली")];
  const keyOf = (ch) => (ch === "\n" ? { k: "enter", f: 8 } : SHIFTED[ch] ? { k: SHIFTED[ch], f: FINGER[SHIFTED[ch]], shift: true } : { k: ch.toLowerCase(), f: FINGER[ch.toLowerCase()], shift: /[A-Z]/.test(ch) });
  function keyboard() {
    const key = (c) => `<span class="kb-key f${FINGER[c]}${c === "f" || c === "j" ? " bump" : ""}" data-k="${esc(c)}">${esc(c.toUpperCase())}</span>`;
    const hand = (fs) => `<div class="ty-hand">${fs.map((f) => `<i class="f${f}" data-f="${f}"></i>`).join("")}</div>`;
    return `<div class="ty-kb"><div class="ty-hands">${hand([0, 1, 2, 3])}</div><div class="kb ty" aria-hidden="true">
      <div class="kb-row">${[...KEYS[0]].map(key).join("")}<span class="kb-key wide" data-k="back">⌫</span></div>
      <div class="kb-row" style="--o:18px">${[...KEYS[1]].map(key).join("")}</div>
      <div class="kb-row" style="--o:30px">${[...KEYS[2]].map(key).join("")}<span class="kb-key wide" data-k="enter">Enter ↵</span></div>
      <div class="kb-row"><span class="kb-key wide f0" data-k="shiftL">⇧ Shift</span>${[...KEYS[3]].map(key).join("")}<span class="kb-key wide f8" data-k="shiftR">⇧ Shift</span></div>
      <div class="kb-row"><span class="kb-key space f4" data-k=" ">${T("space", "स्पेस")}</span></div></div><div class="ty-hands">${hand([5, 6, 7, 8])}</div></div>`;
  }
  /** Light the next key, its finger, and Shift on the other hand. */
  function light(root, ch, wrong) {
    root.querySelectorAll(".kb-key.next,.kb-key.oops,.ty-hand i.on").forEach((k) => k.classList.remove("next", "oops", "on"));
    const tip = P.$("#tyF", root), on = (k, c = "next") => { const el = root.querySelector(`[data-k="${CSS.escape(k)}"]`); if (el) el.classList.add(c); return el; };
    if (wrong) { const b = on("back", "oops"); if (b) b.classList.add("next"); if (tip) tip.innerHTML = `⌫ ${T("Press Backspace to erase the red letter", "लाल अक्षर मिटाने के लिए Backspace दबाओ")}`; return; }
    if (ch == null) { if (tip) tip.textContent = ""; return; }
    const { k, f, shift } = keyOf(ch); on(k);
    const fi = root.querySelector(`.ty-hand i[data-f="${f}"]`); if (fi) fi.classList.add("on");
    if (shift) on(f <= 3 ? "shiftR" : "shiftL");
    if (tip && f != null) tip.innerHTML = `<b class="f${f}">${ch === " " ? T("space", "स्पेस") : ch === "\n" ? "Enter" : esc(ch)}</b> ${shift ? T("hold Shift + ", "Shift दबाकर रखो + ") : ""}${esc(tx(FNAME[f]))}`;
  }

  /* ---------------------------------------------------------------- the words of a lesson, line by line
     An item: {t: what to type, hi: its meaning, icon, mode, word, round}. mode: "copy" (see it, type it), "recall"
     (from its meaning, from memory), "listen" (Didi says it). */
  const R = {
    keys: L2("New keys", "नए बटन"), small: L2("Little words", "छोटे शब्द"), use: L2("Use them", "अब लिखो"),
    meet: L2("1. Meet the word", "1. शब्द से मिलो"), sen: L2("2. In a sentence", "2. वाक्य में"), mem: L2("3. From memory", "3. याद से लिखो"),
    see: L2("1. See and type", "1. देखो और लिखो"), hear: L2("2. Listen and type", "2. सुनो और लिखो"), para: L2("Type it line by line", "एक-एक लाइन लिखो"),
  };
  const shuffle = (a) => { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = (Math.random() * (i + 1)) | 0; [a[i], a[j]] = [a[j], a[i]]; } return a; };
  const typable = (s) => /^[\x20-\x7e]+$/.test(s || "");
  /** {name}, {place}... are the child's own words. A line whose word is missing (or is not in English letters) is left out. */
  function mine(t, w) {
    let ok = true;
    const f = t.replace(/\{(\w+)\}/g, (m, k) => { const v = k === "name" ? (typable(w.name) ? w.name : "Asha") : w[k]; if (!v) ok = false; return v || ""; });
    return ok ? f : null;
  }
  const muted = () => !!(window.PragyaVoice && window.PragyaVoice.isMuted());
  function itemsOf(l, w) {
    const k = l.stage.kind;
    if (k === "keys") return [...l.rows.map((t) => ({ t, round: R.keys })), ...l.words.map(([t, hi]) => ({ t, hi, word: t, round: R.small })), ...l.lines.map(([t, hi]) => ({ t, hi, round: R.use }))];
    if (k === "words") {
      const ws = l.words.map(([icon, t, hi, sen, senHi]) => ({ icon, t, hi, sen, senHi }));
      return [...ws.map((x) => ({ t: x.t, hi: x.hi, icon: x.icon, word: x.t, big: true, round: R.meet })), ...ws.map((x) => ({ t: x.sen, hi: x.senHi, icon: x.icon, mark: x.t, round: R.sen })),
        ...shuffle(ws).map((x) => ({ t: x.t, hi: x.hi, icon: x.icon, word: x.t, big: true, mode: "recall", round: R.mem }))];
    }
    const ls = l.lines.map(([t, hi]) => { const a = mine(t, w), b = mine(hi, w); return a && b && typable(a) && { t: a, hi: b }; }).filter(Boolean);
    if (k === "paras") return ls.map((x, i) => ({ ...x, para: i, round: R.para }));
    return [...ls.map((x) => ({ ...x, round: R.see })), ...shuffle(ls).slice(0, 3).map((x) => ({ ...x, mode: "listen", round: R.hear }))];
  }
  function drillItems(keys) {
    return keys.flatMap((k) => { const ws = shuffle(DRILL_WORDS.filter((x) => x.includes(k)));
      return [`${k}${k} ${k}${k} ${k}a ${k}e ${k}o`, ws.slice(0, 4).join(" "), ws.slice(4, 8).join(" ")].filter(Boolean).map((t) => ({ t, round: L2(`The key ${k.toUpperCase()}`, `बटन ${k.toUpperCase()}`) })); });
  }

  /* ---------------------------------------------------------------- where the child is */
  const starsOf = (n) => `<span class="ty-stars">${[1, 2, 3].map((i) => `<i class="${i <= n ? "on" : ""}">★</i>`).join("")}</span>`;
  const isDone = (c, l) => !!(c.lessons[l.id] && c.lessons[l.id].s);
  /** The next lesson: the first not done from where the child starts; when those are all done, the ones before it. */
  function nextLesson(d, c, after) {
    const from = Math.max(0, d.all.findIndex((l) => l.stage.id === c.start)), at = after ? d.all.findIndex((l) => l.id === after) + 1 : 0;
    return d.all.slice(Math.max(from, at)).find((l) => !isDone(c, l)) || d.all.slice(from).find((l) => !isDone(c, l)) || d.all.find((l) => !isDone(c, l)) || null;
  }
  const startFor = (wpm, acc) => (acc < 80 || wpm < 8 ? "home" : wpm < 18 ? "words" : wpm < 26 ? "phrases" : wpm < 34 ? "sentences" : "power");
  async function course(s) {
    let c = Object.assign({ lessons: {}, words: {}, start: "" }, (P.api.typing_course && (await P.api.typing_course(s.id).catch(() => null))) || {});
    const old = +store("gym") || 1; // the level reached in the old Typing Skills: nobody starts again from F and J
    if (!c.start && !Object.keys(c.lessons).length && old >= 2) { const start = ["", "", "words", "phrases", "sentences", "paras", "paras"][Math.min(old, 6)]; c = Object.assign(c, await saveCourse(s, { start }), { start }); }
    return c;
  }
  const saveCourse = async (s, d) => { try { return (await P.api.save_typing_course(s.id, d)) || {}; } catch (e) { return {}; } };
  async function stats(s) {
    const sum = (S.summary = await P.api.learner_summary(s.id)), t = Object.assign({ best_wpm: null, recent: [], tricky_keys: [], days: 0, today_min: 0 }, (sum && sum.typing) || {});
    t.today_min = Math.max(t.today_min || 0, (sum && sum.typing_today_min) || 0); // the whole day, however many short lessons
    return t;
  }

  /* ================================================================ the front page */
  async function hub(s, announce, params) {
    const [d, c, st] = [await load(), await course(s), await stats(s)];
    const min = Math.floor(st.today_min + 0.05), done = min >= GOAL, fresh = !Object.keys(c.lessons).length && !c.start;
    const next = nextLesson(d, c), stars = Object.entries(c.lessons).filter(([id]) => d.all.some((l) => l.id === id)).reduce((a, [, x]) => a + x.s, 0), known = Object.keys(c.words).length;
    let open = params.stage || (next || d.all[0]).stage.id;
    const target = P.typingTarget ? P.typingTarget() : 10;
    const tile = (id, ic, t, sub, off) => `<button class="ty-x" id="${id}" ${off ? "disabled" : ""}><span class="ic">${ic}</span><span><b>${esc(tx(t))}</b><small>${esc(tx(sub))}</small></span></button>`;
    app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button>
      <section class="ty-hero">
        <div class="ring-box">${P.ring(min / GOAL, `<b>${min}</b><small>/ ${GOAL} ${T("min", "मिनट")}</small>`, 96)}</div>
        <div class="ty-hero-t"><h1>${T("Typing Skills", "टाइपिंग कौशल")}</h1>
          <p>${fresh ? T("Learn to type fast, and learn new English words on the way.", "तेज़ टाइप करना सीखो, और साथ में अंग्रेज़ी के नए शब्द भी।")
            : next ? `${T("Next:", "अगला:")} <b>${next.stage.icon} ${esc(tx(next.stage.t))} · ${esc(tx(next.t))}</b>` : T("You finished the whole course! Play any lesson again for three stars.", "तुमने पूरा कोर्स कर लिया! तीन स्टार के लिए कोई भी पाठ फिर से करो।")}</p>
          <div class="row"><button class="btn big" id="go" data-next>▶ ${fresh ? T("Start from the first lesson", "पहले पाठ से शुरू करो") : next ? T("Start", "शुरू करो") : T("Speed race", "स्पीड रेस")}</button>
            ${fresh ? `<button class="btn ghost" id="place">⚡ ${T("Find my level (1 min)", "मेरा स्तर जाँचो (1 मिनट)")}</button>` : ""}</div></div>
        <dl class="ty-nums"><div><dt>${T("Best speed", "सबसे तेज़")}</dt><dd>${st.best_wpm != null ? Math.round(st.best_wpm) : "–"}<small> / ${target} 🎯</small></dd></div>
          <div><dt>${T("Words learnt", "सीखे शब्द")}</dt><dd>${known}</dd></div><div><dt>${T("Stars", "स्टार")}</dt><dd>${stars}<small> / ${d.all.length * 3}</small></dd></div></dl>
      </section>
      <div class="split ty-split"><nav class="side" aria-label="${T("Levels", "स्तर")}">${d.stages.map((x, i) => { const n = x.lessons.filter((l) => isDone(c, l)).length, full = n === x.lessons.length;
          return `<button class="side-i ${full ? "full" : ""}" data-st="${x.id}"><span class="sn">${full ? "✓" : i + 1}</span><span class="cn"><b>${esc(tx(x.t))}</b></span><small>${n}/${x.lessons.length}</small></button>`; }).join("")}</nav>
        <div><section class="pane" id="pane"></section>
      <h2 class="sec">${T("More practice", "और अभ्यास")}</h2>
      <div class="ty-more">${tile("xRace", "🏁", L2("Speed race", "स्पीड रेस"), c.lessons.race ? L2(`1 minute · your best ${c.lessons.race.wpm}`, `1 मिनट · तुम्हारा सबसे अच्छा ${c.lessons.race.wpm}`) : L2("1 minute against your target", "1 मिनट, अपने लक्ष्य के साथ दौड़"))}
        ${tile("xRev", "🧠", L2("Remember words", "शब्द याद करो"), known >= 4 ? L2("Type them from memory", "याद से लिखो") : L2("Opens after your first 4 words", "पहले 4 शब्द सीखने पर खुलेगा"), known < 4)}
        ${tile("xBook", "📖", L2("My word book", "मेरी शब्द किताब"), L2(`${known} words with meaning`, `${known} शब्द, मतलब के साथ`), !known)}
        ${st.tricky_keys.length ? tile("xKeys", "🎯", L2("My tricky keys", "मेरे मुश्किल बटन"), L2(st.tricky_keys.slice(0, 4).join("  ").toUpperCase(), st.tricky_keys.slice(0, 4).join("  ").toUpperCase())) : ""}
        ${lessonLines().length >= 4 ? tile("xLes", "📘", L2("From my lessons", "मेरे पाठों से"), L2("Lines you have studied", "जो तुमने पढ़ा है")) : ""}
        ${tile("xMy", "✍️", L2("Change my words", "मेरे शब्द बदलो"), L2("Your village, school, dream", "तुम्हारा गाँव, स्कूल, सपना"))}</div></div></div>`;
    const go = (p) => P.go("typing", Object.assign({ go: true }, p));
    const pane = () => {
      const x = d.stages.find((y) => y.id === open);
      app().querySelectorAll("[data-st]").forEach((b) => (b.dataset.st === open ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current")));
      P.$("#pane").innerHTML = `<div class="ty-pane-h"><span class="ic">${x.icon}</span><div><h2>${esc(tx(x.t))}</h2><p>${esc(tx(x.d))}</p></div></div>
        <div class="ty-les">${x.lessons.map((l) => { const r = c.lessons[l.id];
          return `<button class="ty-l ${r ? "done" : ""} ${next && l.id === next.id ? "now" : ""}" data-l="${l.id}">${l.keys ? `<span class="ty-caps">${(l.keys.length > 4 ? ["1", "2", "3"] : [...l.keys]).map((k) => `<kbd>${esc(k.toUpperCase())}</kbd>`).join("")}</span>` : `<span class="ic">${l.icon}</span>`}
            <b>${esc(tx(l.t))}</b>${r ? starsOf(r.s) : `<small>${next && l.id === next.id ? T("Next", "अगला") : x.kind === "words" ? T(`${l.words.length} new words`, `${l.words.length} नए शब्द`) : x.kind === "keys" ? T("New keys", "नए बटन") : T(`${l.lines.length} lines`, `${l.lines.length} लाइनें`)}</small>`}</button>`; }).join("")}</div>`;
      P.$("#pane").querySelectorAll("[data-l]").forEach((b) => (b.onclick = () => { P.sound("tap"); go({ l: b.dataset.l }); }));
    };
    pane();
    app().querySelectorAll("[data-st]").forEach((b) => (b.onclick = () => { P.sound("tap"); open = b.dataset.st; pane(); }));
    const begin = () => go(next ? { l: next.id } : { race: true });
    P.$("[data-back]").onclick = () => P.go("home");
    P.$("#go").onclick = begin;
    if (P.$("#place")) P.$("#place").onclick = () => go({ race: true, place: true });
    P.$("#xRace").onclick = () => go({ race: true }); P.$("#xRev").onclick = () => go({ review: true }); P.$("#xBook").onclick = () => go({ book: true });
    if (P.$("#xKeys")) P.$("#xKeys").onclick = () => go({ keys: st.tricky_keys });
    if (P.$("#xLes")) P.$("#xLes").onclick = () => go({ mine: true });
    P.$("#xMy").onclick = () => myWordsForm(() => P.go("typing", {}));
    const opts = [{ id: "race", words: ["race", "रेस", "speed", "स्पीड"] }, { id: "go", words: ["start", "shuru", "शुरू", "haan", "हाँ", "continue", "jari", "जारी", "chalo", "चलो", "next", "अगला"] }];
    S.hook = async (t) => { const id = P.matchOption(t, opts); if (id) id === "race" ? go({ race: true }) : begin(); return !!id; };
    S.expect = opts.flatMap((o) => o.words);
    if (!announce) return;
    P.say(fresh ? L2("Welcome to Typing Skills! We start with two keys and go up to real letters. You will also learn new English words. Say start.", "टाइपिंग कौशल में स्वागत है! हम दो बटनों से शुरू करेंगे और असली चिट्ठी तक पहुँचेंगे। साथ में अंग्रेज़ी के नए शब्द भी सीखेंगे। 'शुरू' बोलो।")
      : done ? L2(`Today's ${GOAL} minutes are done. Well done! You can still practise more.`, `आज के ${GOAL} मिनट पूरे हो गए। बहुत बढ़िया! चाहो तो और अभ्यास करो।`)
      : next ? L2(`Your next lesson is ${next.t.en}. ${GOAL - min} minutes left for today. Say start.`, `तुम्हारा अगला पाठ है ${next.t.hi}। आज के ${GOAL - min} मिनट बाकी हैं। 'शुरू' बोलो।`)
      : L2("You finished the whole typing course! Shall we race?", "तुमने पूरा टाइपिंग कोर्स कर लिया! चलो रेस करें?"));
  }

  /* ================================================================ the word book */
  async function book(s) {
    const d = await load(), c = await course(s), small = d.all.filter((l) => l.stage.kind === "keys").flatMap((l) => l.words.map(([en, hi]) => ({ icon: "🔤", en, hi })));
    const list = [...d.words, ...small].filter((w, i, a) => c.words[w.en] && a.findIndex((x) => x.en === w.en) === i);
    app().innerHTML = `<button class="back" data-back>← ${T("Typing Skills", "टाइपिंग कौशल")}</button><h1>📖 ${T("My word book", "मेरी शब्द किताब")}</h1>
      <p class="lead">${T(`${list.length} words you have typed. Tap a word to hear it.`, `${list.length} शब्द जो तुमने लिखे हैं। सुनने के लिए शब्द दबाओ।`)}</p>
      <div class="ty-book">${list.map((w, i) => `<button data-i="${i}"><span class="ic">${w.icon}</span><span><b>${esc(w.en)}</b><small>${esc(w.hi)}</small></span>${c.words[w.en] >= 3 ? `<em title="${T("You know it well", "अच्छे से याद है")}">✓</em>` : ""}</button>`).join("")}</div>`;
    P.$("[data-back]").onclick = () => P.go("typing", {});
    app().querySelectorAll("[data-i]").forEach((b) => (b.onclick = () => sayWord(list[+b.dataset.i])));
    P.say(L2("These are your words. Tap one to hear it.", "ये तुम्हारे शब्द हैं। सुनने के लिए किसी को दबाओ।"));
  }
  const sayWord = (w) => P.say(L2(`${w.en}.${w.sen ? " " + w.sen : ""}`, `«${w.en}»। मतलब, ${w.hi}।${w.sen ? ` «${w.sen}»` : ""}`), { remember: false });

  /* ================================================================ typing: one engine for every kind of practice */
  async function play(s, params, announce) {
    const d = await load(), c = await course(s), before = await stats(s);
    const own = Object.assign({}, await P.api.my_words(s.id).catch(() => ({})), { name: s.name });
    const lesson = params.l && d.all.find((l) => l.id === params.l), race = !!params.race;
    if (params.l && !lesson) return P.go("typing", {});
    if (lesson && lesson.id === "s1" && !own.place && !store("wordsAsked")) { store("wordsAsked", true); return myWordsForm(() => P.go("typing", params)); }
    let items, title, icon, level;
    if (lesson) { items = itemsOf(lesson, own); title = lesson.t; icon = lesson.icon || lesson.stage.icon; level = lesson.id; }
    else if (race) { const pool = shuffle(DRILL_WORDS.filter((w) => w.length > 1 && w.length < 8)), n = 5; items = Array.from({ length: 40 }, (_, i) => ({ t: pool.slice(i * n, i * n + n).join(" "), round: L2("Type as much as you can in 1 minute", "1 मिनट में जितना हो सके लिखो") })).filter((x) => x.t); title = params.place ? L2("Find my level", "मेरा स्तर") : L2("Speed race", "स्पीड रेस"); icon = "🏁"; level = "race"; }
    else if (params.review) { const known = shuffle(d.words.concat(d.all.filter((l) => l.stage.kind === "keys").flatMap((l) => l.words.map(([en, hi]) => ({ icon: "🔤", en, hi }))))).filter((w, i, a) => c.words[w.en] && a.findIndex((x) => x.en === w.en) === i).sort((a, b) => c.words[a.en] - c.words[b.en]);
      items = known.slice(0, 10).map((w) => ({ t: w.en, hi: w.hi, icon: w.icon, word: w.en, big: true, mode: "recall", round: L2("From memory", "याद से लिखो") })); title = L2("Remember words", "शब्द याद करो"); icon = "🧠"; level = "review"; }
    else if (params.keys && params.keys.length) { items = drillItems(params.keys.filter((k) => /^[a-z]$/.test(k)).slice(0, 4)); title = L2("My tricky keys", "मेरे मुश्किल बटन"); icon = "🎯"; level = "drill"; }
    else { items = shuffle(lessonLines()).slice(0, 8).map((t) => ({ t, round: R.see })); title = L2("From my lessons", "मेरे पाठों से"); icon = "📘"; level = "lessons"; }
    if (!items.length) return P.go("typing", {});

    const isPara = lesson && lesson.stage.kind === "paras", RACE = 60, goalW = P.typingTarget ? P.typingTarget() : 10;
    const target = race && c.lessons.race ? Math.min(goalW, c.lessons.race.wpm + 2) : goalW; // in a race Didi is a little faster than the child's best race: hard, but it can be won
    const kbOff = store("kbOff") && !(lesson && lesson.stage.kind === "keys");
    app().innerHTML = `<div class="ty-bar"><button class="back" data-back aria-label="${T("Back", "वापस")}">←</button><b class="ty-title">${icon} ${esc(tx(title))}</b>
        <div class="ty-prog" role="progressbar"><i id="tyP"></i></div>
        <span class="ty-stat"><b id="sW">–</b> ${T("words/min", "शब्द/मिनट")}</span><span class="ty-stat"><b id="sA">–</b> ${T("correct", "सही")}</span>
        ${race ? `<span class="ty-stat clock">⏱ <b id="tm">${RACE}</b></span>` : `<span class="ty-stat" title="${T("The clock runs only while you type", "घड़ी सिर्फ़ टाइप करते समय चलती है")}">⏱ <b id="tm"></b></span>`}</div>
      <div class="stage ty-stage" id="tyS">
        <div class="ty-round" id="rd"></div>${race ? `<div class="ty-track"><div><span id="tyMe">${esc(s.avatar || "🙂")}</span></div><div><span id="tyPace">${(P.$(".brand-mark") || {}).innerHTML || "👩"}</span></div><em>🏁</em></div><p class="ty-track-k">${esc(s.name)} · ${T(`Didi runs at ${target} words/min`, `दीदी ${target} शब्द/मिनट पर दौड़ती है`)}</p>` : ""}
        <div class="ty-cue" id="cue"></div>
        <div class="ty-target ${isPara ? "para" : ""} ${lesson && lesson.letter ? "letter" : ""}" id="tg"></div>
        <input id="ty" class="ty-in" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="${T("Type here", "यहाँ टाइप करो")}">
        <p class="ty-mean" id="mean"></p>
        <div class="ty-foot"><span id="tyF"></span><span class="spacer"></span><button class="ty-b" id="hear" hidden>🔊 ${T("Hear it", "सुनो")}</button><button class="ty-b" id="show" hidden>👁 ${T("Show it", "दिखाओ")}</button>
          ${lesson && lesson.stage.kind === "keys" ? "" : `<button class="ty-b" id="kbT">⌨️ ${kbOff ? T("Show keyboard", "कीबोर्ड दिखाओ") : T("Hide keyboard", "कीबोर्ड छिपाओ")}</button>`}</div>
        <div id="kbBox">${kbOff ? "" : keyboard()}</div>
      </div>`;
    const body = P.$("#tyS"), inp = P.$("#ty"), tg = P.$("#tg");
    let k = -1, it = null, prev = "", t0 = 0, tEnd = 0, slips = 0, miss = 0, shown = false, active = 0, lastKey = 0, over = false, saved = false, combo = 0, bestCombo = 0, raceT0 = 0, lock = false, ahead = "";
    const res = [], tricky = {}, words = {}, startedAt = new Date().toISOString();
    const tot = () => { const chars = res.reduce((a, r) => a + r.chars, 0), errors = res.reduce((a, r) => a + r.errors, 0), secs = res.reduce((a, r) => a + r.secs, 0);
      return { chars, errors, secs, wpm: secs ? Math.min(150, (chars - errors) / 5 / (secs / 60)) : 0, acc: chars ? (100 * (chars - errors)) / chars : 0 }; };
    const hidden = () => (it.mode === "recall" || it.mode === "listen") && !shown;

    function speak() {
      if (race || !it) return;
      if (it.mode === "recall") P.say(L2("Which word is this?", `${it.hi}। अंग्रेज़ी में लिखो।`), { remember: false });
      else if (it.mode === "listen") P.say(L2(it.t, `«${it.t}»`), { remember: false, caption: L2("Listen, then type what you hear 👂", "सुनो, फिर जो सुना वो लिखो 👂") });
      else if (it.word) P.say(L2(`${it.t}.`, `«${it.t}»। मतलब, ${it.hi}।`), { remember: false });
      else if (it.hi) P.say(L2(it.t, `«${it.t}»`), { remember: false });
    }
    P.typingAgain = () => { if (over || !it || !document.body.contains(inp) || race || !it.hi) return false; speak(); return true; };

    function next(first) {
      k++; if (k >= items.length) return finish();
      const old = it; it = items[k]; prev = ""; t0 = tEnd = 0; slips = miss = 0; lock = false;
      shown = it.mode === "listen" && muted(); // no voice: it cannot be heard, so it is shown
      inp.value = ""; inp.maxLength = it.t.length + 12; // room for letters typed while the line changes; more than the line is cut below
      if (!old || tx(old.round) !== tx(it.round)) { const r = P.$("#rd"); r.textContent = tx(it.round); r.classList.remove("in"); void r.offsetWidth; r.classList.add("in"); }
      const card = P.$("#cue"); card.className = "ty-cue" + (it.big ? " big" : ""); card.innerHTML = it.icon ? `<span>${it.icon}</span>` : it.mode === "listen" ? "<span>👂</span>" : "";
      P.$("#mean").textContent = it.hi || ""; P.$("#hear").hidden = race || !it.hi || it.mode === "recall"; P.$("#show").hidden = !hidden();
      if (!race) P.$("#tyP").style.width = (100 * k) / items.length + "%";
      paint();
      if (!first) speak();
    }
    /* What is typed is written over the line itself: green when right, red when wrong. */
    function line(t, v) {
      const hide = hidden(), mk = it.mark ? t.toLowerCase().indexOf(it.mark.toLowerCase()) : -1; // the new word stands out in its sentence
      let i = 0; // letters are kept together word by word, so a line never breaks inside a word
      return t.split(/( )/).filter(Boolean).map((w) => { const h = [...w].map((ch) => { const at = i++, typed = at < v.length, ok = typed && v[at] === ch;
        const cls = [typed ? (ok ? "g" : "r") : at === v.length ? "c" : "", mk >= 0 && at >= mk && at < mk + it.mark.length ? "m" : ""].join(" ");
        const see = typed ? (ok ? ch : v[at] === " " ? "␣" : v[at]) : hide && ch !== " " && !(at === v.length && miss >= 2) ? "_" : ch;
        return `<span class="${cls}">${see === " " ? "&nbsp;" : esc(see)}</span>`; }).join(""); return w === " " ? h + "<wbr>" : `<span class="w">${h}</span>`; }).join("");
    }
    function paint() {
      const v = inp.value;
      tg.innerHTML = isPara ? items.map((x, i) => (i === k ? `<span class="now">${line(x.t, v)}</span>` : `<span class="${i < k ? "past" : "later"}">${esc(x.t)}</span>`)).join(lesson.letter ? "" : " ") : line(it.t, v);
      const good = it.t.startsWith(v);
      light(body, hidden() && miss < 2 && good ? null : good ? (v.length < it.t.length ? it.t[v.length] : "\n") : null, !good);
    }
    function lineDone(left) { // `left`: letters still wrong when the child moved on
      const v = inp.value, n = v.length, secs = n > 1 ? (((tEnd || Date.now()) - t0) / 1000) * (n / (n - 1)) : 0.6; // the first key has no time before it
      const recall = it.mode === "recall", errors = Math.min(n, recall ? left : Math.max(slips, left));
      res.push({ chars: n, errors, secs: Math.max(secs, n * 0.05), slips });
      if (it.word) words[it.word] = recall ? (shown || miss >= 2 || slips > 1 ? -1 : 1) : words[it.word] || 0;
      combo = slips || left ? 0 : combo + 1; bestCombo = Math.max(bestCombo, combo);
      const t = tot(); P.$("#sW").textContent = Math.round(t.wpm); P.$("#sA").textContent = Math.round(t.acc) + "%";
      if (errors) S.combo = 0; P.sound(errors ? "pop" : "ok"); // "ok" also counts the lines right in a row
      lock = true; tg.classList.add("won"); // a short moment to see the whole word
      setTimeout(() => { if (!document.body.contains(inp)) return; tg.classList.remove("won"); next(); const a = ahead.trimStart(); ahead = ""; if (a && !over && it.t.startsWith(a) && a !== it.t) { inp.value = a; inp.dispatchEvent(new Event("input")); } }, race ? 0 : it.big ? 420 : 200);
    }
    inp.addEventListener("input", () => {
      if (lock && !over && inp.value.length > prev.length) ahead += inp.value.slice(prev.length); // a fast child is already on the next line
      if (over || lock) { inp.value = prev; return; }
      if (!prev && inp.value === " " && it.t[0] !== " ") { inp.value = ""; return; } // a space between two lines is a good habit, not a mistake
      if (inp.value.length > it.t.length) inp.value = inp.value.slice(0, it.t.length);
      const now = Date.now(), v = inp.value; if (!t0 && v) t0 = now; if (race && !raceT0) raceT0 = now;
      lastKey = tEnd = now;
      if (v.length > prev.length) { // only the first wrong letter counts, not the ones after it
        const at = prev.length;
        if (it.t.startsWith(prev) && v[at] !== it.t[at]) {
          slips++; miss++; const ch = it.t[at].toLowerCase(); if (ch !== " " && it.mode !== "recall") tricky[ch] = (tricky[ch] || 0) + 1;
          P.sound("pop"); if (miss === 2 && hidden()) P.$("#mean").textContent = `${it.hi}  ·  ${tx(L2("Hint: the next letter is shown", "इशारा: अगला अक्षर दिख रहा है"))}`;
        } else if (it.t.startsWith(v)) miss = 0;
      }
      prev = v; paint();
      if (v === it.t) lineDone(0);
    });
    inp.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" || over || lock) return; e.preventDefault();
      const v = inp.value; if (v.length < it.t.length) return;
      lineDone([...it.t].filter((ch, i) => v[i] !== ch).length); // the end of the line with a red letter in it: move on, it is counted
    });
    inp.addEventListener("paste", (e) => e.preventDefault()); // typed, not pasted: the speed must be real
    inp.addEventListener("blur", () => tg.classList.add("off")); inp.addEventListener("focus", () => tg.classList.remove("off"));
    tg.onclick = () => inp.focus();
    const keepFocus = (e) => { // a tap somewhere else must not make the keyboard "stop working"
      if (!document.body.contains(inp)) return document.removeEventListener("keydown", keepFocus, true);
      const a = document.activeElement; if (over || e.ctrlKey || e.altKey || e.key.length !== 1 || (a && a !== inp && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))) return;
      if (a !== inp && !(e.key === " " && a && a.tagName === "BUTTON")) inp.focus();
    };
    document.addEventListener("keydown", keepFocus, true);
    P.$("#hear").onclick = () => { speak(); inp.focus(); };
    P.$("#show").onclick = () => { shown = true; P.$("#show").hidden = true; paint(); inp.focus(); };
    if (P.$("#kbT")) P.$("#kbT").onclick = () => { const off = !!P.$("#kbBox").firstElementChild; store("kbOff", off); P.$("#kbBox").innerHTML = off ? "" : keyboard(); P.$("#kbT").textContent = "⌨️ " + tx(off ? L2("Show keyboard", "कीबोर्ड दिखाओ") : L2("Hide keyboard", "कीबोर्ड छिपाओ")); paint(); inp.focus(); };

    const mm = (n) => `${Math.floor(n / 60)}:${String(Math.floor(n % 60)).padStart(2, "0")}`, day0 = Math.round((before.today_min || 0) * 60);
    let told = day0 >= GOAL * 60;
    const clock = () => {
      if (race) {
        const el = raceT0 ? Math.min(RACE, (Date.now() - raceT0) / 1000) : 0, chars = res.reduce((a, r) => a + r.chars - r.errors, 0) + (it ? [...inp.value].filter((ch, i) => ch === it.t[i]).length : 0);
        P.$("#tm").textContent = Math.ceil(RACE - el); P.$("#tyP").style.width = (100 * el) / RACE + "%";
        P.$("#tyMe").style.left = Math.min(100, (100 * chars) / (target * 5)) + "%"; P.$("#tyPace").style.left = (100 * el) / RACE + "%";
        if (el >= RACE) finish();
      } else P.$("#tm").textContent = `${mm(day0 + active)} / ${GOAL}:00`;
    };
    let beat = 0;
    const tick = setInterval(() => {
      if (!document.body.contains(inp)) { clearInterval(tick); if (!over) save(); return; } // left by voice or the Home button: the minutes are kept
      if (over) return clearInterval(tick);
      if (++beat % 5 === 0 && lastKey && Date.now() - lastKey < 10000) active++;
      clock();
      if (!told && day0 + active >= GOAL * 60) { told = true; P.toast && P.toast(`🏅 ${T(`Today's ${GOAL} minutes are done!`, `आज के ${GOAL} मिनट पूरे!`)}`, "combo"); }
    }, 200);

    async function save() {
      if (saved || !res.length) return null; saved = true;
      const t = tot(), secs = Math.max(Math.round(active), Math.round(t.secs));
      return P.api.save_typing_session(s.id, { source: "gym", level, started_at: startedAt, active_seconds: secs, type_seconds: Math.max(1, Math.round(t.secs)), lines: res.length, chars: t.chars, errors: t.errors, best_wpm: Math.round(t.wpm), tricky_keys: tricky }).catch(() => null);
    }
    async function finish() {
      if (over) return; over = true; clearInterval(tick); if (S.stopHelp) { S.stopHelp(); S.stopHelp = null; }
      if (race && it && t0 && inp.value.length > 1) { const v = inp.value, bad = [...v].filter((ch, i) => ch !== it.t[i]).length; res.push({ chars: v.length, errors: Math.min(v.length, Math.max(slips, bad)), secs: Math.max(1, (Date.now() - t0) / 1000), slips }); }
      P.$("#tyP").style.width = "100%";
      if (isPara && lesson.q) await question();
      if (document.body.contains(inp) || document.body.contains(body)) end(); else save();
    }
    /* A paragraph ends with one question about it: typing with understanding. */
    let right = null;
    function question() {
      return new Promise((ok) => {
        body.innerHTML = `<div class="ty-q"><p class="ty-read">${items.map((x) => esc(x.t)).join(lesson.letter ? "<br>" : " ")}</p>
          <ul class="ty-new">${lesson.words.map(([e, h]) => `<li><b>${esc(e)}</b> ${esc(h)}</li>`).join("")}</ul><h2>${esc(tx(lesson.q))}</h2>
          <div class="ty-opts">${lesson.opts.map((o, i) => `<button class="qopt" data-o="${i}">${esc(o.en)}${S.lang === "hi" && o.hi !== o.en ? `<small>${esc(o.hi)}</small>` : ""}</button>`).join("")}</div></div>`;
        lesson.words.forEach(([e]) => (words[e] = words[e] || 0));
        const pick = (i) => { const b = body.querySelector(`[data-o="${i}"]`); if (!b || b.disabled) return;
          if (right === null) right = i === lesson.a;
          if (i === lesson.a) { b.classList.add("ok"); body.querySelectorAll("[data-o]").forEach((x) => (x.disabled = true)); P.sound("ok"); S.hook = null; P.say(L2("Correct!", "सही जवाब!"), { remember: false }); setTimeout(ok, 1300); }
          else { b.classList.add("bad"); b.disabled = true; P.sound("bad"); P.say(L2("Read it once more and try again.", "एक बार फिर पढ़ो और कोशिश करो।"), { remember: false }); } };
        body.querySelectorAll("[data-o]").forEach((b) => (b.onclick = () => pick(+b.dataset.o)));
        S.hook = async (t) => { const id = P.matchOption(t, lesson.opts.map((o, i) => ({ id: String(i), words: [o.en, o.hi] }))); if (id == null) return false; pick(+id); return true; };
        P.say(lesson.q);
      });
    }
    async function end() {
      const t = tot(), w = Math.round(t.wpm), a = Math.round(t.acc);
      await save();
      const got = Object.keys(words).filter((x) => !c.words[x]), forgot = Object.values(words).filter((x) => x < 0).length;
      const stars = a >= 95 && !forgot && right !== false ? 3 : a >= 85 ? 2 : 1, redo = lesson && a < 80;
      const start = params.place ? startFor(w, a) : "";
      const c2 = Object.assign(c, await saveCourse(s, Object.assign({ words }, lesson || race ? { lesson: level, stars, wpm: w, accuracy: a } : {}, start ? { start } : {})));
      if (!document.body.contains(body)) return; // the child has already gone somewhere else
      const st = await stats(s), today = Math.floor(st.today_min + 0.05), goalNow = today >= GOAL && day0 < GOAL * 60, best = before.best_wpm != null && w > before.best_wpm && t.chars >= 60;
      const nx = nextLesson(d, c2, lesson && lesson.id), stageDone = lesson && lesson.stage.lessons.every((l) => isDone(c2, l)) && !(params.again);
      const keys = Object.entries(tricky).filter(([x, n]) => n >= 2 && /^[a-z]$/.test(x)).sort((x, y) => y[1] - x[1]).slice(0, 4).map((x) => x[0]);
      const beat = race && w >= target, info = d.words.reduce((m, x) => ((m[x.en] = x), m), {}), hiOf = (x) => (info[x] && info[x].hi) || (lesson && (lesson.words.find((y) => y[0] === x) || [])[1]) || "";
      const head = params.place ? L2(`Your level: ${d.stages.find((x) => x.id === start).t.en}`, `तुम्हारा स्तर: ${d.stages.find((x) => x.id === start).t.hi}`)
        : goalNow ? L2(`Today's ${GOAL} minutes are done!`, `आज के ${GOAL} मिनट पूरे!`) : race ? (beat ? L2("You won the race!", "तुम रेस जीत गए!") : L2("Good race! Didi was a little faster.", "अच्छी दौड़! दीदी थोड़ी आगे रही।"))
        : redo ? L2("Slow and correct comes first", "पहले धीरे और सही") : stageDone ? L2(`${lesson.stage.t.en}: all lessons done!`, `${lesson.stage.t.hi}: सारे पाठ पूरे!`) : best ? L2("Your fastest ever!", "अब तक की सबसे तेज़!") : L2("Lesson done!", "पाठ पूरा!");
      body.className = "stage ty-end";
      body.innerHTML = `${lesson ? `<div class="ty-big">${starsOf(stars)}</div>` : `<div class="ty-ic">${params.place ? "🧭" : race ? (beat ? "🏆" : "🏁") : icon}</div>`}<h2>${esc(tx(head))}</h2>
        <p class="ty-res"><span><b>${w}</b> ${T("words/min", "शब्द/मिनट")}</span><span><b>${a}%</b> ${T("correct", "सही")}</span>${bestCombo >= 3 ? `<span><b>${bestCombo}</b> ${T("perfect in a row", "लगातार बिल्कुल सही")}</span>` : ""}<span><b>${today}/${GOAL}</b> ${T("min today", "मिनट आज")}</span></p>
        ${got.length ? `<h3>${T(`${got.length} new words learnt`, `${got.length} नए शब्द सीखे`)}</h3><ul class="ty-new">${got.map((x) => `<li><b>${esc(x)}</b> ${esc(hiOf(x))}</li>`).join("")}</ul>` : ""}
        ${lesson && stars < 3 ? `<p class="ty-tip2">${a < 95 ? T("For 3 stars: 95% correct. Go slowly and look at the screen.", "3 स्टार के लिए: 95% सही। धीरे चलो और स्क्रीन देखो।") : forgot ? T("For 3 stars: type every word from memory.", "3 स्टार के लिए: हर शब्द याद से लिखो।") : T("For 3 stars: answer the question the first time.", "3 स्टार के लिए: सवाल का जवाब पहली बार में सही दो।")}</p>` : ""}
        <div class="row center"><button class="btn big" id="n1" data-next>${redo || !(nx || race) ? `🔁 ${T("Once more", "एक बार फिर")}` : race && !params.place ? `🏁 ${T("Race again", "फिर से रेस")}` : `▶ ${T("Next", "अगला")}: ${esc(tx(nx.t))}`}</button>
          ${lesson && !redo ? `<button class="btn ghost" id="n2">🔁 ${T("Once more", "एक बार फिर")}</button>` : ""}${keys.length ? `<button class="btn ghost" id="n3">🎯 ${T("Practise", "अभ्यास")} ${esc(keys.join(" ").toUpperCase())}</button>` : ""}
          <button class="btn ghost" id="n4">⌨️ ${T("All lessons", "सारे पाठ")}</button></div>`;
      const again = () => P.go("typing", Object.assign({}, params, { again: true })), on = () => (redo || !(nx || race) || (race && !params.place) ? again() : P.go("typing", { go: true, l: nx.id }));
      P.$("#n1").onclick = on; if (P.$("#n2")) P.$("#n2").onclick = again; if (P.$("#n3")) P.$("#n3").onclick = () => P.go("typing", { go: true, keys }); P.$("#n4").onclick = () => P.go("typing", lesson ? { stage: (nx || lesson).stage.id } : {});
      const opts = [{ id: "a", words: ["again", "फिर", "phir", "dobara", "दोबारा"] }, { id: "n", words: ["next", "aage", "आगे", "अगला", "haan", "हाँ", "yes", "chalo", "चलो"] }];
      S.hook = async (x) => { const id = P.matchOption(x, opts); if (id) id === "a" ? again() : on(); return !!id; }; S.expect = opts.flatMap((o) => o.words);
      if (P.clap && (goalNow || stageDone || beat || (stars === 3 && lesson))) P.clap();
      if ((st.days || 0) >= 5 && P.award) P.award("typing_week");
      if (P.checkBadges) P.checkBadges(S.summary);
      const nums = L2(` ${w} words a minute, ${a} percent correct.`, ` ${w} शब्द प्रति मिनट, ${a} प्रतिशत सही।`), nw = got.length ? L2(` You learnt ${got.length} new words.`, ` तुमने ${got.length} नए शब्द सीखे।`) : L2("", "");
      P.say(L2(head.en.replace(/([^.!?])$/, "$1.") + nums.en + nw.en, head.hi.replace(/([^।!?])$/, "$1।") + nums.hi + nw.hi));
    }
    P.$("[data-back]").onclick = async () => { over = true; clearInterval(tick); await save(); P.go("typing", lesson ? { stage: lesson.stage.id } : {}); };
    const intro = race ? L2(params.place ? "Type the words you see for one minute. The clock starts with your first key." : "Ready? The clock starts with your first key. Run ahead of Didi!", params.place ? "एक मिनट तक जो शब्द दिखें वो टाइप करो। पहला बटन दबाते ही घड़ी चलेगी।" : "तैयार? पहला बटन दबाते ही घड़ी चलेगी। दीदी से आगे निकलो!")
      : lesson && lesson.stage.kind === "keys" ? L2(`New keys: ${tx(lesson.t)}. Keep your fingers on the middle row and press the glowing key.`, `नए बटन: ${lesson.t.hi}। उंगलियाँ बीच की लाइन पर रखो और चमकता बटन दबाओ।`)
      : params.review ? L2("Look at the meaning and type the English word from memory.", "मतलब देखो और अंग्रेज़ी शब्द याद से लिखो।")
      : lesson && lesson.stage.kind === "words" ? L2(`Six new words about ${title.en}.`, `${title.hi} के छह नए शब्द।`) : null;
    next(true); clock(); setTimeout(() => inp.focus(), 80);
    P.helpLadder && P.helpLadder({ body, lessonId: "gym", step: 0, target: () => body.querySelector(".kb-key.next") });
    if (announce && intro) { const at = k; P.say(intro, { remember: false }).then((all) => { if (all && !over && k === at && !inp.value && document.body.contains(inp)) speak(); }); } else if (announce) speak();
  }

  P.screens.typing = async function (announce, params) {
    const s = S.student; if (!s) return P.go("profiles");
    P.typingAgain = null; params = params || {};
    if (!params.go) return hub(s, announce, params);
    return params.book ? book(s) : play(s, params, announce);
  };
})();
