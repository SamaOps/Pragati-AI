/* Interactive Vocabulary Course: Technical + Everyday Normal Words matched to student's registered class. */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc;
  const L2 = (en, hi) => ({ en, hi });
  const tx = (m) => P.tx(m);
  const app = () => P.$("#app");

  let cache = null;
  async function loadVocab() {
    if (cache) return cache;
    const r = await fetch("content/vocab.json", { cache: "no-store" });
    if (!r.ok) throw new Error("vocab.json");
    cache = await r.json();
    return cache;
  }

  function studentClass() {
    const c = Number(S.student && S.student.cls);
    return Number.isFinite(c) && c >= 1 && c <= 12 ? c : 6;
  }

  function defaultLevelForStudent() {
    const cls = studentClass();
    if (cls <= 5) return 1;
    if (cls <= 8) return 2;
    return 3;
  }

  function learnedKey() {
    return "pragati.vocab." + (S.student ? S.student.id : "guest");
  }
  function getLearned() {
    try { return new Set(JSON.parse(localStorage.getItem(learnedKey()) || "[]")); }
    catch { return new Set(); }
  }
  function markLearned(id) {
    const set = getLearned();
    set.add(id);
    localStorage.setItem(learnedKey(), JSON.stringify([...set]));
    return set;
  }

  P.screens.vocab = async function (announce, params = {}) {
    let data;
    try { data = await loadVocab(); }
    catch { return P.go("home"); }

    const cls = studentClass();
    const myLevel = defaultLevelForStudent();
    const levels = data.levels || [];
    const lv = Number(params.level || myLevel);
    const cat = params.cat || "all";
    const mode = params.mode || "learn";
    const words = (data.words || []).filter((w) => w.level === lv && (cat === "all" || w.cat === cat));
    if (!words.length) return P.go("vocab", { level: lv, cat: "all", mode: "learn" });

    let idx = Math.max(0, Math.min(Number(params.i || 0), words.length - 1));
    const learned = getLearned();
    const w = words[idx];
    const doneCount = words.filter((x) => learned.has(x.id)).length;
    const pct = Math.round((100 * doneCount) / words.length);

    const levelSelect = `<select id="vLevelSel" class="v-sel" aria-label="Class level">
      ${levels.map((l) => `<option value="${l.id}" ${l.id === lv ? "selected" : ""}>${esc(tx(l.title))}${l.id === myLevel ? " ★" : ""}</option>`).join("")}
    </select>`;

    const catTabs = [
      ["all", L2(`All (${words.length})`, `सभी (${words.length})`)],
      ["tech", L2("💻 Technical", "💻 कंप्यूटर शब्द")],
      ["daily", L2("💬 Everyday", "💬 रोज़मर्रा के शब्द")],
    ].map(([k, lbl]) =>
      `<button class="v-cat ${k === cat ? "on" : ""}" data-cat="${k}">${esc(tx(lbl))}</button>`
    ).join("");

    if (mode === "quiz") {
      renderQuiz(data, words, lv, cat, cls, levelSelect, catTabs);
      return;
    }

    app().innerHTML = `<div class="vocab-page">
      <div class="vocab-top">
        <button class="back" data-back>← ${esc(P.L("home"))}</button>
        <span class="v-cls-pill">🎓 ${esc(tx(L2(`Class ${cls}`, `कक्षा ${cls}`)))}</span>
        <div class="v-mode">
          <button class="v-m on" data-mode="learn">📖 ${esc(tx(L2("Learn", "सीखो")))}</button>
          <button class="v-m" data-mode="quiz">🧠 ${esc(tx(L2("Quick Quiz", "क्विज़")))}</button>
        </div>
      </div>

      <div class="v-bar-row">
        <div class="v-cats">${catTabs}</div>
        <div class="v-right-tools">
          ${levelSelect}
          <span class="v-prog-txt"><b>${doneCount}/${words.length}</b> ${esc(tx(L2("learned", "सीखे")))}</span>
        </div>
      </div>
      <div class="v-prog-track"><i style="width:${pct}%"></i></div>

      <div class="card v-card">
        <div class="v-card-head">
          <span class="v-badge ${w.cat}">${w.cat === "tech" ? "💻 " + esc(tx(L2("Technical", "तकनीकी"))) : "💬 " + esc(tx(L2("Everyday", "रोज़मर्रा")))}</span>
          <span class="muted">${idx + 1} / ${words.length} ${learned.has(w.id) ? "✅" : ""}</span>
        </div>

        <div class="v-hero">
          <span class="v-icon" aria-hidden="true">${esc(w.icon || "📘")}</span>
          <div>
            <div class="v-word">${esc(w.word)}</div>
            <div class="v-phonetic">🗣️ ${esc(w.phonetic)}</div>
          </div>
        </div>

        <div class="v-box">
          <div class="v-meaning"><b>${esc(tx(L2("Meaning:", "मतलब:")))}</b> ${esc(tx(w.meaning))}</div>
          <div class="v-example"><b>${esc(tx(L2("Example:", "उदाहरण:")))}</b> “${esc(tx(w.example))}”</div>
        </div>

        <div id="vExtra" class="v-extra hidden"></div>
        <div id="vSayRes" class="v-say-res"></div>

        <div class="v-actions">
          <button class="btn" id="vHear">🔊 ${esc(tx(L2("Listen", "सुनो")))}</button>
          <button class="btn ok" id="vSpeak">🎤 ${esc(tx(L2("Say it", "बोलकर देखो")))}</button>
          <button class="btn ghost" id="vMore">✨ ${esc(tx(L2("More examples", "और उदाहरण")))}</button>
          <button class="btn ghost" id="vGotIt">${learned.has(w.id) ? "✅ " + esc(tx(L2("Learned", "सीख लिया"))) : "✓ " + esc(tx(L2("Mark learned", "याद हो गया")))}</button>
        </div>
      </div>

      <div class="v-nav">
        <button class="btn ghost" id="vPrev" ${idx === 0 ? "disabled" : ""}>← ${esc(tx(L2("Previous", "पिछला")))}</button>
        <button class="btn" id="vNext">${idx === words.length - 1 ? esc(tx(L2("Start Quiz", "क्विज़"))) : esc(tx(L2("Next", "अगला")))} →</button>
      </div>
    </div>`;

    bindNav(lv, cat, mode);
    P.$("#vPrev").onclick = () => P.go("vocab", { level: lv, cat, mode: "learn", i: idx - 1 });
    P.$("#vNext").onclick = () => idx < words.length - 1
      ? P.go("vocab", { level: lv, cat, mode: "learn", i: idx + 1 })
      : P.go("vocab", { level: lv, cat, mode: "quiz" });

    const hearWord = () => P.say(
      L2(`${w.word}. ${w.meaning.en} Example: ${w.example.en}`,
        `${w.phonetic}। ${w.meaning.hi} उदाहरण: ${w.example.hi}`),
      { remember: false }
    );
    P.$("#vHear").onclick = hearWord;

    P.$("#vGotIt").onclick = () => {
      markLearned(w.id);
      P.sound("ok");
      if (idx < words.length - 1) P.go("vocab", { level: lv, cat, mode: "learn", i: idx + 1 });
      else { P.clap(); P.go("vocab", { level: lv, cat, mode: "quiz" }); }
    };

    P.$("#vSpeak").onclick = async () => {
      const resBox = P.$("#vSayRes");
      const prevLang = S.lang;
      S.lang = "en";
      resBox.textContent = "🎤 " + tx(L2(`Say: "${w.word}"`, `बोलो: "${w.word}"`));
      const r = await P.listen({ raw: true, seconds: 4, expect: [w.word] });
      S.lang = prevLang;
      const said = (r && r.text) ? String(r.text).trim() : "";
      const heardWords = said.toLowerCase().replace(/[^a-z ]/g, " ").trim().split(/\s+/).filter(Boolean);
      const ok = heardWords.some((h) => (P.soundAlike && P.soundAlike(h, w.word)) || h.includes(w.word.toLowerCase().slice(0, 4)));
      if (ok) {
        markLearned(w.id);
        P.clap();
        resBox.innerHTML = `<span class="good-txt">✅ “${esc(said)}” — ${esc(tx(L2("Great pronunciation!", "बहुत बढ़िया उच्चारण!")))}</span>`;
        P.say(L2(`Great! You said ${w.word} clearly.`, `शाबाश! तुमने ${w.phonetic} बहुत साफ बोला।`), { remember: false });
      } else {
        resBox.innerHTML = `<span>🔁 ${said ? `“${esc(said)}” — ` : ""}${esc(tx(L2("Listen once and try again!", "एक बार सुनो और फिर कोशिश करो!")))}</span>`;
        P.say(L2(`Listen and say: ${w.word}.`, `सुनो और बोलो: ${w.phonetic}।`), { remember: false });
      }
    };

    P.$("#vMore").onclick = async () => {
      const box = P.$("#vExtra");
      box.classList.remove("hidden");
      box.textContent = "✨ " + tx(L2("Thinking of another way to use this word...", "इस शब्द का एक और आसान उदाहरण सोच रही हूँ..."));
      const meaningText = tx(w.meaning);
      const q = S.lang === "hi"
        ? `Class ${cls} के छात्र के लिए "${w.word}" (${meaningText}) शब्द का एक नया छोटा उदाहरण वाक्य और आसान उपयोग बताओ।`
        : `Give one short, practical example sentence using "${w.word}" (${meaningText}) for a Class ${cls} student.`;
      const r = await P.api.ask(q, S.lang, "Vocabulary Builder").catch(() => null);
      const raw = r && r.text;
      const aiText = raw ? (typeof raw === "string" ? raw : tx(raw)) : "";
      const isGeneric = new RegExp(`नमस्ते! मैं (${DIDI.calls}|प्रगति) हूँ|namaste! i am (${DIDI.calls}|pragati)`, "i").test(aiText) || /पाठ शुरू करो|लैपटॉप के बारे में कुछ भी पूछो|मुझे पक्का नहीं पता|i am not sure/i.test(aiText);
      const mentionsWord = aiText.toLowerCase().includes(w.word.toLowerCase()) || (w.phonetic && aiText.includes(w.phonetic));
      const onTopic = Boolean(aiText && mentionsWord && !isGeneric);
      const tips = w.cat === "tech" ? [
        L2(`Try finding "${w.word}" on your laptop today. Example: ${w.example.en}`, `आज अपने लैपटॉप पर "${w.phonetic}" (${meaningText}) ढूँढकर देखो। जैसे: ${w.example.hi}`),
        L2(`Say it out loud: "I know what ${w.word} means!" — ${w.meaning.en}.`, `ज़ोर से बोलो: "I use ${w.word} on my laptop!" — यानी ${meaningText}।`),
      ] : [
        L2(`Use "${w.word}" in a sentence today: "Please show me the ${w.word.toLowerCase()}."`, `आज अपने दोस्त या टीचर के साथ "${w.phonetic}" शब्द बोलो: ${w.example.hi}`),
        L2(`Remember "${w.word}" means "${w.meaning.en}". Try writing it 2 times!`, `याद रखो "${w.phonetic}" का मतलब "${meaningText}" है। इसे 2 बार बोलकर अभ्यास करो!`),
      ];
      const tipIdx = (Number(box.dataset.tip || 0)) % tips.length;
      box.dataset.tip = String(tipIdx + 1);
      const finalObj = onTopic ? (typeof raw === "string" ? { en: raw, hi: raw } : raw) : tips[tipIdx];
      const finalText = tx(finalObj);
      box.innerHTML = `<b>✨ ${esc(tx(L2("Didi's extra example:", "दीदी का नया उदाहरण:")))}</b> ${esc(finalText)}`;
      P.say(finalObj, { remember: false });
    };

    if (announce) hearWord();
  };

  function renderQuiz(data, words, lv, cat, cls, levelSelect, catTabs) {
    const pool = words.length >= 4 ? words : (data.words || []).filter((x) => x.level === lv);
    const target = words[Math.floor(Math.random() * words.length)];
    const distractors = pool.filter((x) => x.id !== target.id).sort(() => Math.random() - 0.5).slice(0, 3);
    const choices = [target, ...distractors].sort(() => Math.random() - 0.5);

    app().innerHTML = `<div class="vocab-page">
      <div class="vocab-top">
        <button class="back" data-back>← ${esc(P.L("home"))}</button>
        <span class="v-cls-pill">🎓 ${esc(tx(L2(`Class ${cls}`, `कक्षा ${cls}`)))}</span>
        <div class="v-mode">
          <button class="v-m" data-mode="learn">📖 ${esc(tx(L2("Learn", "सीखो")))}</button>
          <button class="v-m on" data-mode="quiz">🧠 ${esc(tx(L2("Quick Quiz", "क्विज़")))}</button>
        </div>
      </div>
      <div class="v-bar-row">
        <div class="v-cats">${catTabs}</div>
        <div class="v-right-tools">${levelSelect}</div>
      </div>
      <div class="card v-card">
        <div class="v-card-head">
          <span class="v-badge ${target.cat}">🧠 ${esc(tx(L2("Guess the word", "सही शब्द चुनो")))}</span>
        </div>
        <p class="say-big" style="margin:10px 0 16px">${esc(tx(target.meaning))}</p>
        <div class="grid g2">
          ${choices.map((c) => `<button class="tile center v-choice" data-pick="${esc(c.id)}">
            <span class="ic">${esc(c.icon || "📘")}</span>
            <span class="t" style="font-size:19px">${esc(c.word)}</span>
            <small class="muted">${esc(c.phonetic)}</small>
          </button>`).join("")}
        </div>
        <div id="qMsg" class="v-say-res" style="margin-top:12px"></div>
      </div>
    </div>`;
    bindNav(lv, cat, "quiz");
    app().querySelectorAll("[data-pick]").forEach((b) => {
      b.onclick = () => {
        const picked = b.dataset.pick;
        if (picked === target.id) {
          b.classList.add("ok");
          markLearned(target.id);
          P.clap();
          P.$("#qMsg").innerHTML = `<span class="good-txt">✅ ${esc(tx(L2("Correct! Well done!", "सही जवाब! शाबाश!")))}</span>`;
          P.say(L2(`Correct! ${target.word}.`, `शाबाश! सही जवाब है ${target.phonetic}।`), { remember: false })
            .then(() => setTimeout(() => P.go("vocab", { level: lv, cat, mode: "quiz" }), 900));
        } else {
          b.classList.add("shake");
          P.sound("bad");
          P.$("#qMsg").innerHTML = `<span>🔁 ${esc(tx(L2("Try once more!", "कोई बात नहीं, एक बार और कोशिश करो!")))}</span>`;
          P.say(L2("No problem, try once more.", "कोई बात नहीं, एक बार और कोशिश करते हैं।"), { remember: false });
        }
      };
    });
    P.say(L2(`Which word means: ${target.meaning.en}`, `किस शब्द का मतलब है: ${target.meaning.hi}`), { remember: false });
  }

  function bindNav(lv, cat, mode) {
    P.$("[data-back]").onclick = () => P.go("home");
    const sel = P.$("#vLevelSel");
    if (sel) sel.onchange = () => P.go("vocab", { level: +sel.value, cat, mode });
    app().querySelectorAll("[data-cat]").forEach((b) => {
      b.onclick = () => P.go("vocab", { level: lv, cat: b.dataset.cat, mode });
    });
    app().querySelectorAll("[data-mode]").forEach((b) => {
      b.onclick = () => P.go("vocab", { level: lv, cat, mode: b.dataset.mode });
    });
  }
})();
