/* Screens: waking up, who are you, first-time setup (by voice), home learning map, level, progress, teacher. */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc, tx = P.tx;
  const L2 = (en, hi) => ({ en, hi });
  const app = () => P.$("#app");
  const AVATARS = ["🦁", "🐯", "🐼", "🦊", "🐘", "🦚", "🐬", "🦋", "🌻", "🚀", "⚽", "🎨"];
  const MASCOT = `<span class="face-holder" data-pragya-face></span>`;

  /** Ask a question with big buttons; the child can tap or say the answer. Resolves with the chosen id. */
  function choose(container, options, onPick) {
    container.innerHTML = `<div class="grid ${options.length > 3 ? "g4" : options.length === 3 ? "g3" : "g2"}">${options.map((o) => `<button class="tile center" data-c="${esc(o.id)}"><span class="ic">${o.icon}</span><span class="t">${esc(tx(o.label))}</span>${o.d ? `<span class="d">${esc(tx(o.d))}</span>` : ""}</button>`).join("")}</div>`;
    const pick = (id) => { P.sound("tap"); S.hook = null; onPick(id); };
    container.querySelectorAll("[data-c]").forEach((b) => b.addEventListener("click", () => pick(b.dataset.c)));
    S.hook = async (text) => { const id = P.matchOption(text, options.map((o) => ({ id: o.id, words: [o.label.en, o.label.hi, ...(o.words || [])] }))); if (id) { pick(id); return true; } return false; };
    P.setChips(options.slice(0, 4).map((o) => ({ icon: o.icon, label: o.label, fn: () => pick(o.id) })));
  }

  /* ---------------------------------------------------------------- wake */
  P.screens.wake = async function () {
    app().innerHTML = `<div class="wake"><div><div class="m">${MASCOT}</div><h1>${esc(tx(L2("Pragati is waking up…", "प्रगति जाग रही है…")))}</h1><div class="bar"><i id="wb"></i></div>
      <p class="lead" id="wt">${esc(tx(L2("Getting ready…", "तैयार हो रही हूँ…")))}</p></div></div>`;
    const bar = P.$("#wb");
    // Lessons, voice and commands work right away; the AI helper (only for free questions) keeps loading in the background.
    for (let i = 1; i <= 4; i++) { bar.style.width = i * 25 + "%"; await P.sleep(220); }
    if (S.caps.ai.installed && !S.caps.ai.ready) {
      const poll = setInterval(async () => { const st = await P.api.status(); if (st.ai_ready) { S.caps.ai.ready = true; clearInterval(poll); } }, 3000);
    }
    const list = await P.api.students();
    S.students = list;
    P.go(list.length ? "profiles" : "hello");
  };

  /* ---------------------------------------------------------------- first hello: pick language (works for a child who cannot read) */
  P.screens.hello = function (announce) {
    app().innerHTML = `<div class="center" style="max-width:900px;margin:0 auto"><div class="wake" style="min-height:auto;padding:20px 0"><div class="m" style="width:130px;height:130px">${MASCOT}</div></div>
      <h1>नमस्ते! Hello! 👋</h1><p class="lead">मैं प्रगति हूँ। I am Pragya.<br>${esc("आप कौन सी भाषा में सीखना चाहोगे? Which language do you want?")}</p><div id="ch" style="margin-top:20px"></div></div>`;
    choose(P.$("#ch"), [
      { id: "hi", icon: "🇮🇳", label: L2("हिंदी", "हिंदी"), d: L2("Hindi", "Hindi"), words: ["hindi", "हिंदी", "hindi mein"] },
      { id: "en", icon: "🔤", label: L2("English", "English"), d: L2("अंग्रेज़ी", "अंग्रेज़ी"), words: ["english", "इंग्लिश", "angrezi"] },
    ], (id) => { P.setLang(id, false, true); P.go("onboard", { step: 0, data: { lang: id } }); });
    if (announce) P.say(L2("Hello! I am Pragati, your laptop friend. Tap Hindi or English. You can also tap me and say it.", "नमस्ते! मैं प्रगति हूँ, तुम्हारी लैपटॉप दोस्त। हिंदी या English पर दबाओ। तुम मुझे दबाकर बोल भी सकते हो।"));
  };

  /* ---------------------------------------------------------------- profiles: who is learning today? */
  P.screens.profiles = async function (announce) {
    if (S.sessionId) { P.api.end_session(S.sessionId); S.sessionId = null; }
    S.student = null; S.progress = null; P.$("#me").classList.add("hidden");
    const list = S.students || (await P.api.students());
    app().innerHTML = `<h1>👋 ${esc(tx(L2("Who is learning today?", "आज कौन सीख रहा है?")))}</h1>
      <p class="lead">${esc(tx(L2("Tap your picture, or tap Pragati and say your name.", "अपनी तस्वीर दबाओ, या प्रगति को दबाकर अपना नाम बोलो।")))}</p>
      <div class="grid g4" id="pl">${list.map((s) => `<button class="tile center" data-s="${esc(s.id)}"><span class="ic">${esc(s.avatar)}</span><span class="t">${esc(s.name)}</span><span class="d">${esc(tx(L2("Class", "कक्षा")))} ${s.cls || "-"}</span></button>`).join("")}
      <button class="tile center" id="newMe" style="border-style:dashed"><span class="ic">➕</span><span class="t">${esc(tx(L2("I am new", "मैं नया हूँ")))}</span></button></div>
      <div class="row" style="justify-content:flex-end;margin-top:28px"><button class="btn ghost" id="teach">🧑‍🏫 ${esc(tx(L2("Teacher", "शिक्षक")))}</button></div>`;
    const pickStudent = (s) => login(s);
    app().querySelectorAll("[data-s]").forEach((b) => b.onclick = () => pickStudent(list.find((s) => s.id === b.dataset.s)));
    P.$("#newMe").onclick = () => P.go("onboard", { step: 0, data: { lang: S.lang } });
    P.$("#teach").onclick = () => P.go("teacher");
    S.hook = async (text) => {
      const opt = list.map((s) => ({ id: s.id, words: [s.name, s.name.split(" ")[0]] })).concat([{ id: "_new", words: ["new", "naya", "नया", "i am new"] }]);
      const id = P.matchOption(text, opt);
      if (id === "_new") { P.$("#newMe").click(); return true; }
      if (id) { pickStudent(list.find((s) => s.id === id)); return true; }
      return false;
    };
    P.setChips([{ icon: "➕", label: L2("I am new", "मैं नया हूँ"), fn: () => P.$("#newMe").click() }]);
    if (announce) P.say(L2("Who is learning today? Tap your picture. If you are new, tap I am new.", "आज कौन सीख रहा है? अपनी तस्वीर दबाओ। अगर तुम नए हो, तो मैं नया हूँ दबाओ।"));
  };

  async function login(s, isNew) {
    S.student = s; P.setLang(s.lang || S.lang, false, true);
    S.sessionId = await P.api.start_session(s.id);
    S.progress = await P.api.progress(s.id);
    if (S.caps.wake_word) P.api.set_wake(true, S.lang);
    P.go(isNew ? "tutorial" : "home");
  }

  /* ---------------------------------------------------------------- onboarding: a conversation, one question at a time */
  const ASK = [
    { key: "name", q: L2("What is your name? Say it, or type it with the letters.", "तुम्हारा नाम क्या है? बोलो, या अक्षरों से लिखो।") },
    { key: "cls", q: L2("Which class are you in?", "तुम कौन सी कक्षा में हो?") },
    { key: "avatar", q: L2("Pick a picture for yourself.", "अपने लिए एक तस्वीर चुनो।") },
    { key: "experience", q: L2("Have you used a laptop before?", "क्या तुमने पहले लैपटॉप चलाया है?") },
  ];
  P.screens.onboard = function (announce, params) {
    const step = params.step || 0, data = params.data || {}, ask = ASK[step];
    const nextStep = (patch) => P.go("onboard", { step: step + 1, data: Object.assign({}, data, patch) });
    if (!ask) return finishOnboard(data);
    app().innerHTML = `<button class="back" data-back>← ${esc(P.L("back"))}</button>
      <div class="dots" style="margin-bottom:12px">${ASK.map((_, k) => `<i class="${k < step ? "done" : k === step ? "on" : ""}"></i>`).join("")}</div>
      <p class="say-big">${esc(tx(ask.q).replace(/\{name\}/g, data.name || ""))}</p><div id="ob"></div>`;
    P.$("[data-back]").onclick = () => (step === 0 ? P.go(S.students && S.students.length ? "profiles" : "hello") : P.go("onboard", { step: step - 1, data }));
    const box = P.$("#ob");
    if (ask.key === "name") nameStep(box, data, nextStep);
    else if (ask.key === "cls") {
      const nums = S.content.intents.numbers || {};
      choose(box, [5, 6, 7, 8, 9, 10, 11, 12].map((n) => ({ id: String(n), icon: `<b style="font-size:46px">${n}</b>`, label: L2(`Class ${n}`, `कक्षा ${n}`), words: nums[n] || [String(n)] })), (id) => nextStep({ cls: +id }));
    } else if (ask.key === "avatar") {
      box.innerHTML = `<div class="grid g4">${AVATARS.map((a) => `<button class="tile center" data-a="${a}"><span class="ic" style="font-size:64px">${a}</span></button>`).join("")}</div>`;
      box.querySelectorAll("[data-a]").forEach((b) => b.onclick = () => { P.sound("pop"); nextStep({ avatar: b.dataset.a }); });
    } else if (ask.key === "experience") {
      choose(box, [
        { id: "never", icon: "🌱", label: L2("Never", "कभी नहीं"), words: ["no", "nahi", "नहीं", "never", "kabhi nahi"] },
        { id: "little", icon: "🙂", label: L2("A little", "थोड़ा सा"), words: ["little", "thoda", "थोड़ा"] },
        { id: "yes", icon: "😎", label: L2("Yes, I can", "हाँ, आता है"), words: ["yes", "haan", "हाँ", "aata hai"] },
      ], (id) => nextStep({ experience: id }));
    }
    if (announce) P.say(ask.q);
  };

  function nameStep(box, data, nextStep) {
    const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");
    box.innerHTML = `<input class="inp" id="nm" maxlength="30" autocomplete="off" value="${esc(data.name || "")}" placeholder="${esc(tx(L2("Your name", "तुम्हारा नाम")))}" style="font-size:34px;font-weight:800">
      <div class="abc">${letters.map((c) => `<button data-k="${c}">${c}</button>`).join("")}<button class="wide" data-k=" ">␣ ${esc(tx(L2("space", "जगह")))}</button><button class="wide" data-k="BK">⌫ ${esc(tx(L2("erase", "मिटाओ")))}</button></div>
      <div class="row" style="justify-content:center;margin-top:20px"><button class="btn big" id="nmOk" data-yes>✔ ${esc(tx(L2("That is my name", "यह मेरा नाम है")))}</button></div>`;
    const inp = P.$("#nm", box);
    box.querySelectorAll("[data-k]").forEach((b) => b.onclick = () => {
      P.sound("tap"); const k = b.dataset.k;
      inp.value = k === "BK" ? inp.value.slice(0, -1) : (inp.value + (inp.value && !inp.value.endsWith(" ") ? k.toLowerCase() : k)).slice(0, 30);
    });
    const ok = () => {
      const v = inp.value.replace(/\s+/g, " ").trim();
      if (!v) return P.say(L2("Please tell me your name first.", "पहले मुझे अपना नाम बताओ।"));
      const nice = v.replace(/(^|\s)\S/g, (c) => c.toUpperCase());
      nextStep({ name: nice });
    };
    P.$("#nmOk", box).onclick = ok;
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") ok(); });
    // Voice: "my name is Riya" / "mera naam Riya hai" / just "Riya".
    S.hook = async (text) => {
      if (P.matchIntent(text)) return false; // "yes", "help", "back"… are commands, not names
      const m = text.replace(/^(my name is|i am|mera naam|मेरा नाम|naam)\s+/i, "").replace(/\s+(hai|है)$/i, "").trim();
      if (!m || m.split(" ").length > 3) return false;
      inp.value = m.replace(/(^|\s)\S/g, (c) => c.toUpperCase());
      P.say(L2(`Is your name ${inp.value}? Tap the green tick, or say yes.`, `क्या तुम्हारा नाम ${inp.value} है? हरा निशान दबाओ, या हाँ बोलो।`));
      return true;
    };
    P.setChips([{ icon: "✔", label: L2("That is my name", "यह मेरा नाम है"), fn: ok }]);
    setTimeout(() => inp.focus(), 50);
  }

  let creating = false;
  async function finishOnboard(data) {
    if (creating) return;
    creating = true;
    app().innerHTML = `<div class="wake"><div class="spin"></div></div>`;
    try {
      const s = await P.api.create_student({ name: data.name, cls: data.cls, lang: data.lang || S.lang, avatar: data.avatar || "🦁", experience: data.experience || "never" });
      S.students = null;
      P.confetti(); P.sound("star");
      await login(s, true);
    } catch (e) { P.go("onboard", { step: 0, data }); } finally { creating = false; }
  }

  /* ---------------------------------------------------------------- tiny first tutorial: how to talk to Pragati */
  P.screens.tutorial = function (announce) {
    const s = S.student, canHear = S.caps.stt.available;
    app().innerHTML = `<div class="center" style="max-width:860px;margin:0 auto"><div class="stars" style="font-size:70px">${esc(s.avatar)}</div>
      <h1>${esc(tx(L2(`Welcome, ${s.name}!`, `स्वागत है, ${s.name}!`)))}</h1>
      <div class="card" style="margin-top:14px"><h2>👇 ${esc(tx(L2("How to talk to me", "मुझसे कैसे बात करें")))}</h2>
      <p class="lead">${esc(tx(canHear ? L2("Tap the round blue Pragati at the bottom, then say: Hello Pragati!", "नीचे गोल नीली प्रगति को दबाओ, फिर बोलो: नमस्ते प्रगति!") : L2("Tap the round blue Pragati at the bottom, then type: hello, and press Enter.", "नीचे गोल नीली प्रगति को दबाओ, फिर लिखो: hello, और Enter दबाओ।")))}</p>
      <p class="lead" id="tst">⏳</p></div>
      <div class="row" style="justify-content:center;margin-top:22px"><button class="btn ghost" id="skip" data-next>${esc(tx(L2("Skip", "छोड़ो")))} →</button></div></div>`;
    const after = () => P.go(s.experience && s.experience !== "never" ? "placement" : "home");
    const done = () => { S.hook = null; P.sound("ok"); P.confetti(); P.$("#tst").textContent = "✅"; P.say(L2("I heard you! Great. Now let us start learning.", "मैंने सुन लिया! बहुत बढ़िया। अब सीखना शुरू करते हैं।")).then(after); };
    S.hook = async () => { done(); return true; };
    P.$("#skip").onclick = after;
    P.$("#mascot").classList.add("pulse");
    if (announce) P.say(L2(`Welcome ${s.name}! I am so happy. Let us practise talking. Tap me, the round blue face at the bottom, and say Hello Pragya.`, `स्वागत है ${s.name}! मुझे बहुत खुशी है। चलो बात करना सीखते हैं। नीचे मुझे, गोल नीले चेहरे को, दबाओ और बोलो नमस्ते प्रगति।`));
  };

  /* ---------------------------------------------------------------- placement: "I already know some of this"
     Short hands-on checks, one per level. The first one she cannot do is where her lessons begin;
     every lesson before it is marked done (1 star, "placed"), and she can still open any of them. */
  const PLACE = [
    { level: "L1", kind: "dbl", say: L2("Double-click this box: two quick clicks.", "इस डिब्बे पर डबल-क्लिक करो: दो बार जल्दी-जल्दी दबाओ।") },
    { level: "L1", kind: "right", say: L2("Now right-click this box.", "अब इस डिब्बे पर राइट-क्लिक करो।") },
    { level: "L2", kind: "type", say: L2("Type the word: school, then press Enter.", "यह शब्द टाइप करो: school, फिर Enter दबाओ।"), word: "school" },
    { level: "L3", kind: "pick", say: L2("Which button closes a window?", "कौन सा बटन विंडो बंद करता है?"), opts: ["—", "☐", "✕"], right: 2 },
    { level: "L4", kind: "pick", say: L2("Which keys save your work?", "कौन से बटन से काम सेव होता है?"), opts: ["Ctrl + S", "Ctrl + P", "Alt + F4"], right: 0 },
    { level: "L5", kind: "pick", say: L2("Which app is for drawing?", "चित्र बनाने के लिए कौन सा ऐप है?"), opts: ["Calculator", "Paint", "Notepad"], right: 1 },
    { level: "L6", kind: "pick", say: L2("Where do you type a website name?", "वेबसाइट का नाम कहाँ लिखते हैं?"), opts: [L2("Top bar of the browser", "ब्राउज़र की ऊपर वाली पट्टी"), L2("On the desktop", "डेस्कटॉप पर"), L2("In Paint", "Paint में")], right: 0 },
    { level: "L7", kind: "pick", say: L2("Someone online asks for your password. What do you do?", "कोई ऑनलाइन तुम्हारा पासवर्ड माँगे तो क्या करोगे?"), opts: [L2("Tell them", "बता दूँगा"), L2("Never tell, tell a teacher", "नहीं बताऊँगा, टीचर को बताऊँगा")], right: 1 },
  ];
  P.screens.placement = function (announce, params) {
    const i = (params && params.i) || 0, item = PLACE[i], levels = S.content.curriculum.levels;
    const finish = async (stopLevel) => {
      S.hook = null;
      const upto = stopLevel ? levels.findIndex((lv) => lv.id === stopLevel) : levels.length;
      const skip = levels.slice(0, Math.max(0, upto));
      for (const lv of skip) for (const l of lv.lessons) await P.api.record(S.student.id, l.id, true, 1, { placed: true });
      S.progress = await P.api.progress(S.student.id);
      const start = levels[upto];
      P.confetti();
      await P.say(skip.length <= 1
        ? L2("Good. We will start from the beginning, it will be quick for you.", "ठीक है। हम शुरू से करेंगे, तुम्हारे लिए जल्दी हो जाएगा।")
        : start ? L2(`Very good! You already know a lot. We start at: ${start.title.en}.`, `बहुत बढ़िया! तुम्हें काफ़ी आता है। हम यहाँ से शुरू करेंगे: ${start.title.hi}।`)
                : L2("Wow, you know it all! Pick any lesson you like.", "वाह, तुम्हें सब आता है! जो पाठ चाहो, चुन लो।"));
      P.go("home");
    };
    if (!item) return finish(null);
    let tries = 0, over = false;
    const pass = () => { if (over) return; over = true; P.sound("ok"); P.go("placement", { i: i + 1 }); };
    const fail = () => { if (over) return; if (++tries < 2) { P.sound("bad"); P.say(L2("Try once more.", "एक बार और कोशिश करो।")); return; } over = true; finish(item.level); };
    app().innerHTML = `<div class="center" style="max-width:860px;margin:0 auto">
      <div class="dots" style="margin-bottom:12px">${PLACE.map((_, k) => `<i class="${k < i ? "done" : k === i ? "on" : ""}"></i>`).join("")}</div>
      <h2>${esc(tx(L2("Let me see what you already know", "देखते हैं तुम्हें क्या-क्या आता है")))}</h2>
      <p class="say-big">${esc(tx(item.say))}</p><div id="pl" style="margin-top:18px"></div>
      <div class="row" style="justify-content:center;margin-top:22px"><button class="btn ghost" id="plStop">${esc(tx(L2("I don't know this yet", "यह अभी नहीं आता")))}</button></div></div>`;
    const box = P.$("#pl");
    P.$("#plStop").onclick = () => { over = true; finish(item.level); };
    if (item.kind === "dbl" || item.kind === "right") {
      box.innerHTML = `<button class="tile center" id="plT" style="width:260px;height:160px;margin:0 auto"><span class="ic">${item.kind === "dbl" ? "📦" : "🎁"}</span></button>`;
      const t = P.$("#plT", box);
      if (item.kind === "dbl") { t.ondblclick = pass; t.onclick = () => setTimeout(() => { if (!over) P.say(L2("Faster: two clicks quickly.", "और जल्दी: दो बार तेज़ी से।")); }, 450); }
      else { t.oncontextmenu = (e) => { e.preventDefault(); pass(); }; t.onclick = fail; }
    } else if (item.kind === "type") {
      box.innerHTML = `<input class="inp" id="plI" autocomplete="off" style="font-size:34px;max-width:420px;margin:0 auto;display:block">`;
      const inp = P.$("#plI", box); setTimeout(() => inp.focus(), 50);
      inp.addEventListener("keydown", (e) => { if (e.key !== "Enter") return; inp.value.trim().toLowerCase() === item.word ? pass() : (inp.value = "", fail()); });
    } else {
      choose(box, item.opts.map((o, k) => ({ id: String(k), icon: ["🅰️", "🅱️", "🆎"][k] || "▫️", label: typeof o === "string" ? L2(o, o) : o })), (id) => (+id === item.right ? pass() : fail()));
    }
    if (announce !== false) P.say(item.say);
  };

  /* ---------------------------------------------------------------- home: "What do you want to do today?" */
  /* ---------------------------------------------------------------- the winding journey on home */
  function layoutJourney(nextLv) {
    const box = P.$("#journey"); if (!box) return;
    const stones = [...box.querySelectorAll(".stone")];
    const cols = box.clientWidth < 700 ? 2 : 4;
    box.style.setProperty("--cols", cols);
    stones.forEach((el, i) => { const r = Math.floor(i / cols); let c = i % cols; if (r % 2) c = cols - 1 - c; el.style.gridRow = r + 1; el.style.gridColumn = c + 1; el.style.marginTop = c % 2 ? "54px" : "0"; });
    requestAnimationFrame(() => {
      const o = box.getBoundingClientRect();
      const pts = stones.map((el) => { const r = el.querySelector(".ring").getBoundingClientRect(); return [r.left - o.left + r.width / 2, r.top - o.top + r.height / 2]; });
      const path = (n) => pts.slice(0, n).reduce((d, p, i, a) => {
        if (!i) return `M${p[0]},${p[1]}`;
        const q = a[i - 1], dx = p[0] - q[0], dy = p[1] - q[1];
        if (Math.abs(dy) > Math.abs(dx)) { const out = q[0] > o.width / 2 ? 110 : -110; return d + ` C${q[0] + out},${q[1]} ${p[0] + out},${p[1]} ${p[0]},${p[1]}`; }
        return d + ` C${q[0] + dx / 2},${q[1] + 30} ${p[0] - dx / 2},${p[1] - 30} ${p[0]},${p[1]}`;
      }, "");
      const svg = box.querySelector(".trail"); svg.setAttribute("viewBox", `0 0 ${o.width} ${o.height}`);
      svg.querySelector(".t-all").setAttribute("d", path(pts.length));
      const done = svg.querySelector(".t-done"); done.setAttribute("d", path(Math.max(1, nextLv + 1)));
      try { const L = done.getTotalLength(); done.style.setProperty("--len", L); } catch (e) {}
    });
    if (!box.dataset.ro) { box.dataset.ro = 1; let w = box.clientWidth; new ResizeObserver(() => { if (box.isConnected && Math.abs(box.clientWidth - w) > 20) { w = box.clientWidth; layoutJourney(nextLv); } }).observe(box); }
  }

  P.screens.home = async function (announce) {
    if (!S.student) return P.go("profiles");
    P.$("#mascot").classList.remove("pulse");
    S.levelId = null; S.lessonTitle = ""; S.run = null;
    const prog = S.progress || (S.progress = await P.api.progress(S.student.id));
    const all = P.allLessons(), nextId = P.nextLessonId(), next = P.findLesson(nextId);
    const doneCount = all.filter((l) => prog[l.id] && prog[l.id].status === "done").length;
    const stars = Object.values(prog).reduce((a, p) => a + (p.status === "done" ? p.stars : 0), 0);
    const firstTime = doneCount === 0;
    const levels = S.content.curriculum.levels;
    await P.refreshStats();
    const h = new Date().getHours();
    const hello = h < 12 ? L2(`Good morning, ${S.student.name}!`, `सुप्रभात, ${S.student.name}!`) : h < 17 ? L2(`Good afternoon, ${S.student.name}!`, `नमस्ते, ${S.student.name}!`) : L2(`Good evening, ${S.student.name}!`, `शुभ संध्या, ${S.student.name}!`);
    const sky = h < 12 ? "🌅" : h < 17 ? "☀️" : "🌙";
    const GOAL = 2, today = Math.min(S.todayCount || 0, GOAL);
    const nextLv = levels.findIndex((lv) => lv.id === next.level.id);
    app().innerHTML = `<div class="hero">
        <div class="hero-text"><div class="sky" aria-hidden="true">${sky}</div><h1>${esc(tx(hello))}</h1>
          <p class="lead">${esc(tx(L2("What do you want to do today?", "आज क्या करना चाहोगे?")))}</p></div>
        <div class="goal" style="--p:${Math.round((100 * today) / GOAL)}" title="${esc(tx(L2("Today's goal", "आज का लक्ष्य")))}">
          <div class="goal-ring"><span>${today >= GOAL ? "🏅" : `${today}/${GOAL}`}</span></div>
          <div><b>${esc(tx(L2("Today's goal", "आज का लक्ष्य")))}</b><small>${esc(tx(today >= GOAL ? L2("Done! Super!", "पूरा! बहुत बढ़िया!") : L2(`${GOAL} lessons`, `${GOAL} पाठ`)))}</small></div>
        </div>
      </div>
      <button class="continue" id="cont" data-next><span class="ic">${next.icon}</span><span class="ct"><span class="k">${esc(tx(firstTime ? L2("Start here", "यहाँ से शुरू करो") : L2("Continue learning", "आगे सीखो")))} · ${esc(tx(next.level.title))}</span><span class="t">${esc(tx(next.title))}</span></span><span class="go" aria-hidden="true">▶</span></button>
      <div class="grid g3 quick">
        <button class="tile" id="tGames"><span class="ic">🎈</span><span class="t">${esc(tx(L2("Play mouse games", "माउस के खेल खेलो")))}</span></button>
        <button class="tile" id="tAsk"><span class="ic">🙋</span><span class="t">${esc(tx(L2("Ask Pragati a question", "प्रगति से सवाल पूछो")))}</span></button>
        <button class="tile" id="tProg"><span class="ic">🏆</span><span class="t">${esc(tx(L2("My stars and badges", "मेरे स्टार और बैज")))}</span></button>
      </div>
      <h2>🗺️ ${esc(tx(L2("My learning journey", "मेरी सीखने की यात्रा")))} <small class="muted">${doneCount}/${all.length} ${esc(tx(L2("lessons done", "पाठ पूरे")))}</small></h2>
      <div class="journey" id="journey"><svg class="trail" aria-hidden="true"><path class="t-all"/><path class="t-done"/></svg>
      ${levels.map((lv, i) => { const n = lv.lessons.length, d = lv.lessons.filter((l) => prog[l.id] && prog[l.id].status === "done").length;
        const st = d === n ? "done" : i === nextLv ? "next" : i < nextLv ? "open" : "later";
        return `<button class="stone ${st}" data-lv="${lv.id}" style="--c:${lv.color};--p:${Math.round((100 * d) / n)};--i:${i}">
          <span class="ring"><span>${lv.icon}</span></span>${d === n ? '<span class="medal-tick">✓</span>' : ""}
          ${i === nextLv ? `<span class="here" aria-hidden="true">${esc(S.student.avatar)}</span>` : ""}
          <span class="n">${esc(tx(L2("Step", "चरण")))} ${i + 1} · ${d}/${n}</span><span class="t">${esc(tx(lv.title))}</span></button>`; }).join("")}</div>`;
    layoutJourney(nextLv);
    const startNext = () => P.go("lesson", { id: nextId });
    P.$("#cont").onclick = startNext;
    P.$("#tGames").onclick = () => P.go("level", { id: "L1" });
    P.$("#tAsk").onclick = async () => {
      if (!(S.caps && S.caps.stt.available)) { P.openAsk(true); return P.say(L2("Ask me anything about the laptop. Type it here.", "लैपटॉप के बारे में कुछ भी पूछो। यहाँ लिख दो।")); }
      await P.say(L2("Ask me anything about the laptop. I am listening.", "लैपटॉप के बारे में कुछ भी पूछो। मैं सुन रही हूँ।"));
      P.listen({ seconds: 9 });
    };
    P.$("#tProg").onclick = () => P.go("progress");
    app().querySelectorAll("[data-lv]").forEach((b) => b.onclick = () => P.go("level", { id: b.dataset.lv }));
    // Voice on home: "start", "games", a level name, or anything else (handled as a command or question).
    S.hook = async (text) => {
      const opts = [{ id: "_go", words: ["start", "shuru", "शुरू", "continue", "aage", "आगे", "padhai", "learn", "seekh"] }, { id: "_games", words: ["game", "khel", "खेल"] }]
        .concat(levels.map((lv) => ({ id: lv.id, words: [lv.title.en, lv.title.hi, ...(lv.voice || [])] })));
      const id = P.matchOption(text, opts);
      if (id === "_go") { startNext(); return true; }
      if (id === "_games") { P.go("level", { id: "L1" }); return true; }
      if (id) { P.go("level", { id }); return true; }
      return false;
    };
    P.setChips([{ icon: "▶️", label: firstTime ? L2("Start", "शुरू करो") : L2("Continue", "आगे सीखो"), fn: startNext }, { icon: "🎈", label: L2("Games", "खेल"), cmd: "games" }]);
    if (announce) P.say(firstTime
      ? L2(`Hi ${S.student.name}! We will start from the very beginning: meeting your laptop. Tap the big blue button, or tap me and say start.`, `नमस्ते ${S.student.name}! हम बिल्कुल शुरू से शुरू करेंगे: अपने लैपटॉप से मिलना। बड़ा नीला बटन दबाओ, या मुझे दबाकर बोलो शुरू करो।`)
      : L2(`Welcome back ${S.student.name}! What do you want to do today? You can continue with ${next.title.en}, play games, or ask me a question.`, `फिर से स्वागत है ${S.student.name}! आज क्या करना चाहोगे? तुम ${next.title.hi} आगे सीख सकते हो, खेल खेल सकते हो, या मुझसे सवाल पूछ सकते हो।`));
  };

  /* ---------------------------------------------------------------- one level: its lessons */
  P.screens.level = function (announce, params) {
    const lv = S.content.curriculum.levels.find((l) => l.id === params.id);
    if (!lv) return P.go("home");
    S.levelId = lv.id; S.lessonTitle = "";
    document.documentElement.style.setProperty("--lv", lv.color);
    const prog = S.progress || {}, nextId = P.nextLessonId();
    app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button>
      <div class="lesson-head"><div class="badge" style="background:${lv.color}">${lv.icon}</div><h1 style="margin:0">${esc(tx(lv.title))}</h1></div>
      <div class="grid g3" style="margin-top:18px">${lv.lessons.map((l, i) => { const p = prog[l.id], done = p && p.status === "done";
        return `<button class="tile" data-l="${l.id}" ${l.id === nextId ? 'aria-pressed="true"' : ""}><span class="ic">${l.icon}</span><span class="t">${i + 1}. ${esc(tx(l.title))}</span><span class="d">${done ? `<span class="stars">${"★".repeat(p.stars)}<span class="off">${"★".repeat(3 - p.stars)}</span></span>` : l.id === nextId ? `<span class="tag">${esc(tx(L2("Next for you", "तुम्हारे लिए अगला")))}</span>` : ""}</span></button>`; }).join("")}</div>`;
    P.$("[data-back]").onclick = () => P.go("home");
    app().querySelectorAll("[data-l]").forEach((b) => b.onclick = () => { S.run = null; P.go("lesson", { id: b.dataset.l }); });
    const opts = lv.lessons.map((l, i) => ({ id: l.id, words: [l.title.en, l.title.hi, ...(["first", "second", "third", "fourth", "fifth"][i] ? [["first", "second", "third", "fourth", "fifth"][i], ["pehla", "doosra", "teesra", "chautha", "paanchva"][i]] : [])] }));
    S.hook = async (t) => { const id = P.matchOption(t, opts); if (id) { S.run = null; P.go("lesson", { id }); return true; } return false; };
    P.setChips([{ icon: "🏠", label: L2("Home", "होम"), cmd: "home" }]);
    if (announce) P.say(L2(`${lv.title.en}. Pick a lesson. The glowing one is next for you.`, `${lv.title.hi}। एक पाठ चुनो। चमकने वाला पाठ तुम्हारे लिए अगला है।`));
  };

  /* ---------------------------------------------------------------- progress and badges */
  P.screens.progress = function (announce) {
    const prog = S.progress || {}, levels = S.content.curriculum.levels;
    const stars = Object.values(prog).reduce((a, p) => a + (p.status === "done" ? p.stars : 0), 0);
    const badges = levels.map((lv) => ({ lv, got: lv.lessons.every((l) => prog[l.id] && prog[l.id].status === "done") }));
    const earned = badges.filter((b) => b.got).length;
    app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button><h1>🏆 ${esc(tx(L2("My stars and badges", "मेरे स्टार और बैज")))}</h1>
      <div class="grid g2"><div class="card center"><div class="stars" style="font-size:56px">⭐</div><h2>${stars}</h2>${esc(tx(L2("stars", "स्टार")))}</div>
      <div class="card center"><div class="stars" style="font-size:56px">🏅</div><h2>${earned} / ${levels.length}</h2>${esc(tx(L2("badges", "बैज")))}</div></div>
      <h2 style="margin-top:22px">${esc(tx(L2("Badges", "बैज")))}</h2>
      <div class="grid g4">${badges.map(({ lv, got }) => `<div class="tile center" style="${got ? `border-color:${lv.color}` : "opacity:.45;filter:grayscale(1)"}"><span class="ic">${got ? lv.icon : "🔒"}</span><span class="t">${esc(tx(lv.title))}</span></div>`).join("")}</div>`;
    P.$("[data-back]").onclick = () => P.go("home");
    // F4: streak, and first vs latest "Introduce yourself" score side by side.
    P.api.teacher_history(S.student.id).then((rows) => {
      const days = new Set(rows.map((a) => String(a.created_at).slice(0, 10)));
      let streak = 0; const d = new Date();
      if (!days.has(d.toISOString().slice(0, 10))) d.setDate(d.getDate() - 1);
      while (days.has(d.toISOString().slice(0, 10))) { streak++; d.setDate(d.getDate() - 1); }
      const b2 = rows.filter((a) => a.lesson_id === "l7_intro").map((a) => { try { return JSON.parse(a.detail || "{}"); } catch (e) { return {}; } }).filter((x) => x.fluency);
      const box = (t, x) => `<div class="card center"><b>${esc(tx(t))}</b><div style="font-size:20px;margin-top:6px">${esc(tx(L2("Fluency", "प्रवाह")))} ${"★".repeat(x.fluency)}<br>${esc(tx(L2("Grammar", "व्याकरण")))} ${"★".repeat(x.grammar)}</div></div>`;
      const extra = document.createElement("div");
      extra.innerHTML = `<div class="grid g2" style="margin-top:18px"><div class="card center"><div class="stars" style="font-size:44px">🔥</div><h2>${streak}</h2>${esc(tx(L2("day streak", "दिन लगातार")))}</div>
        ${b2.length ? `<div class="grid g2">${box(L2("First introduction", "पहला परिचय"), b2[0])}${box(L2("Latest", "सबसे नया"), b2[b2.length - 1])}</div>` : `<div class="card center lead">🎙️ ${esc(tx(L2("Do 'Introduce yourself' to see your speaking score here.", "यहाँ अपना बोलने का स्कोर देखने के लिए 'अपना परिचय दो' करो।")))}</div>`}</div>`;
      if (S.screen === "progress") app().appendChild(extra);
    });
    if (announce) P.say(L2(`You have ${stars} stars and ${earned} badges. Finish all lessons in a step to win its badge.`, `तुम्हारे पास ${stars} स्टार और ${earned} बैज हैं। किसी चरण के सारे पाठ पूरे करो, तो उसका बैज मिलेगा।`));
  };

  /* ---------------------------------------------------------------- teacher (PIN) */
  P.screens.teacher = function (announce, params) {
    if (params.view === "dash") return teacherDash();
    if (params.view === "setpin") return pinPad(L2("Choose a new 6-digit PIN", "नया 6 अंकों का PIN चुनो"), async (pin) => {
      const r = await P.api.teacher_set_pin(pin); if (r.ok) P.go("teacher", { view: "dash" }); else P.say(L2("Use 6 digits.", "6 अंक लिखो।"));
    });
    pinPad(L2("Teacher PIN", "शिक्षक PIN"), async (pin, reset) => {
      const r = await P.api.teacher_login(pin);
      if (r.ok) P.go("teacher", { view: r.must_change ? "setpin" : "dash" });
      else { reset(); P.sound("bad"); P.say(r.locked ? L2("Too many tries. Wait one minute.", "बहुत कोशिशें। एक मिनट रुको।") : L2("Wrong PIN.", "गलत PIN।")); }
    });
    if (announce) P.say(L2("Teachers only. Enter your PIN.", "केवल शिक्षक के लिए। अपना PIN लिखो।"));
  };
  function pinPad(title, onDone) {
    let pin = "";
    app().innerHTML = `<button class="back" data-back>← ${esc(P.L("back"))}</button><div class="center"><h1>🔒 ${esc(tx(title))}</h1><div class="pin-dots" id="pd"></div>
      <div class="pad">${[1, 2, 3, 4, 5, 6, 7, 8, 9, "⌫", 0, "✔"].map((k) => `<button data-p="${k}">${k}</button>`).join("")}</div></div>`;
    const draw = () => (P.$("#pd").innerHTML = Array.from({ length: 6 }, (_, i) => `<span class="${i < pin.length ? "f" : ""}"></span>`).join(""));
    const reset = () => { pin = ""; draw(); };
    const press = (k) => { P.sound("tap"); if (k === "⌫") pin = pin.slice(0, -1); else if (k === "✔") { if (pin.length === 6) onDone(pin, reset); } else if (pin.length < 6) pin += k; draw(); if (pin.length === 6 && k !== "✔") onDone(pin, reset); };
    app().querySelectorAll("[data-p]").forEach((b) => b.onclick = () => press(b.dataset.p));
    const onKey = (e) => { if (S.screen !== "teacher") return document.removeEventListener("keydown", onKey); if (/^\d$/.test(e.key)) press(e.key); if (e.key === "Backspace") press("⌫"); };
    document.addEventListener("keydown", onKey);
    P.$("[data-back]").onclick = () => P.go("profiles");
    draw();
  }
  /* Answers the offline AI gave to new questions: the teacher keeps (✓) or removes (✗) each one. */
  async function aiReview() {
    const items = (P.api.teacher_ai_answers ? await P.api.teacher_ai_answers() : []) || [];
    const box = P.$("#aiAns");
    if (!box || !items.length) return;
    const todo = items.filter((x) => x.status === "new").length;
    const mark = { ok: "✅", bad: "❌", new: "" };
    box.innerHTML = `<div class="card" style="margin-top:18px"><h2>🤖 ${esc(tx(L2("AI answers to check", "AI के जवाब (जाँचो)")))} ${todo ? `<span class="flag">${todo}</span>` : ""}</h2>
      <p class="lead">${esc(tx(L2("Pragati's AI answered these new questions. Keep good answers; remove wrong ones and she will say she doesn't know.", "इन नए सवालों का जवाब प्रगति के AI ने दिया। सही जवाब रखो; गलत हटाओ, फिर वह कहेगी कि उसे नहीं पता।")))}</p>
      <table><tbody>${items.slice(0, 60).map((x) => `<tr><td style="white-space:nowrap">${esc(x.t)}<br>×${x.asked}</td><td><b>${esc(x.q)}</b><br>${esc(x.a)}</td>
        <td style="white-space:nowrap">${mark[x.status]} <button class="btn ghost" data-ai="${esc(x.id)}" data-ok="1" title="keep">✓</button> <button class="btn ghost" data-ai="${esc(x.id)}" data-ok="0" title="remove">✗</button></td></tr>`).join("")}</tbody></table></div>`;
    box.querySelectorAll("[data-ai]").forEach((b) => b.onclick = async () => { await P.api.teacher_review_ai(b.dataset.ai, b.dataset.ok === "1"); P.sound("ok"); aiReview(); });
  }
  async function teacherDash() {
    const ov = await P.api.teacher_overview();
    const flag = (f) => (!f ? "" : f === "inactive" ? `<span class="flag">⚠ ${esc(tx(L2("not active 7 days", "7 दिन से नहीं आया")))}</span>` : `<span class="flag">⚠ ${esc(tx(L2("stuck on", "यहाँ अटका")))} ${esc(f.split(":")[1])}</span>`);
    app().innerHTML = `<div class="row" style="justify-content:space-between"><h1>🧑‍🏫 ${esc(tx(L2("Teacher dashboard", "शिक्षक डैशबोर्ड")))}</h1><button class="btn ghost" id="out">🚪 ${esc(tx(L2("Close", "बंद करो")))}</button></div>
      <div class="grid g4"><div class="card center"><h2>${ov.students.length}</h2>${esc(tx(L2("students", "छात्र")))}</div><div class="card center"><h2>${ov.sessions}</h2>${esc(tx(L2("sessions", "सत्र")))}</div>
      <div class="card center"><h2>${ov.rated_easy_pct == null ? "–" : ov.rated_easy_pct + "%"}</h2>${esc(tx(L2("said lessons were easy", "ने पाठ आसान बताए")))}</div><div class="card center"><h2>${ov.voice_commands}</h2>${esc(tx(L2("voice commands", "आवाज़ वाले आदेश")))}</div></div>
      <div class="card" style="margin-top:18px;overflow:auto"><table><thead><tr><th></th><th>${esc(tx(L2("Name", "नाम")))}</th><th>${esc(tx(L2("Class", "कक्षा")))}</th><th>${esc(tx(L2("Lessons", "पाठ")))}</th><th>⭐</th><th>${esc(tx(L2("Last active", "आखिरी बार")))}</th><th></th></tr></thead>
      <tbody>${ov.students.map((r) => `<tr class="click" data-h="${esc(r.id)}"><td>${esc(r.avatar)}</td><td>${esc(r.name)}</td><td class="num">${r.cls || "-"}</td><td class="num">${r.lessons_done}/${r.lessons_total}</td><td class="num">${r.stars}</td><td>${esc(r.last_active)}</td><td>${flag(r.flag)}</td></tr>`).join("") || `<tr><td colspan="7">${esc(tx(L2("No students yet.", "अभी कोई छात्र नहीं।")))}</td></tr>`}</tbody></table></div>
      <div id="hist"></div>
      <div id="aiAns"></div>
      <div class="card" style="margin-top:18px"><h2>⚙️ ${esc(tx(L2("Settings", "सेटिंग")))}</h2>
        <div class="row"><input class="inp" id="school" style="max-width:420px" placeholder="${esc(tx(L2("School name", "स्कूल का नाम")))}" value="${esc(S.caps.school || "")}"><button class="btn" id="saveSchool">💾</button></div>
        ${S.caps.wake_word_allowed === false ? "" : `<label class="row" style="margin-top:14px;font-size:20px"><input type="checkbox" id="wake" ${S.caps.wake_word ? "checked" : ""} style="width:28px;height:28px"> ${esc(tx(L2("Wake word: Pragati listens for its name (uses more battery)", "जागने वाला शब्द: प्रगति अपना नाम सुनती रहे (ज़्यादा बैटरी)")))}</label>`}
        ${S.caps.os === "windows" ? `<label class="row" style="margin-top:14px;font-size:20px"><input type="checkbox" id="auto" ${S.caps.autostart ? "checked" : ""} style="width:28px;height:28px"> ${esc(tx(L2("Start Pragati with Windows (desktop helper appears at login)", "Windows के साथ प्रगति शुरू हो (लॉगिन पर डेस्कटॉप सहायक दिखे)")))}</label>` : ""}
        <div class="row" style="margin-top:14px"><button class="btn" id="csv">⬇ ${esc(tx(L2("Export progress (CSV)", "प्रगति निकालो (CSV)")))}</button><button class="btn ghost" id="newPin">🔑 ${esc(tx(L2("Change PIN", "PIN बदलो")))}</button></div>
        <div id="csvOut"></div><p class="lead" style="margin-top:10px">Laptop: ${esc(ov.laptop_id)} · v${esc(S.caps.version)} · AI: ${S.caps.ai.installed ? (S.caps.ai.ready ? "ready" : "loading") : "not installed (FAQ only)"} · STT: ${S.caps.stt.available ? "on" : "off"}</p></div>`;
    P.$("#out").onclick = () => { P.api.teacher_logout && P.api.teacher_logout(); P.go("profiles"); };
    P.$("#newPin").onclick = () => P.go("teacher", { view: "setpin" });
    P.$("#saveSchool").onclick = async () => { await P.api.teacher_settings({ school: P.$("#school").value }); S.caps.school = P.$("#school").value; P.sound("ok"); };
    if (P.$("#wake")) P.$("#wake").onchange = async (e) => { S.caps.wake_word = e.target.checked; await P.api.teacher_settings({ wake_word: e.target.checked }); };
    if (P.$("#auto")) P.$("#auto").onchange = async (e) => { S.caps.autostart = e.target.checked; await P.api.teacher_settings({ autostart: e.target.checked }); };
    aiReview();
    P.$("#csv").onclick = async () => {
      const r = await P.api.export_csv();
      P.$("#csvOut").innerHTML = r.path ? `<p class="fb ok">✅ ${esc(r.path)}</p>` : r.csv ? `<textarea class="inp" readonly style="min-height:140px;font:14px Consolas,monospace">${esc(r.csv)}</textarea>` : "";
    };
    app().querySelectorAll("[data-h]").forEach((tr) => tr.onclick = async () => {
      const rows = await P.api.teacher_history(tr.dataset.h);
      const name = (P.findLesson ? (id) => { const l = P.findLesson(id); return l ? tx(l.title) : id; } : (id) => id);
      P.$("#hist").innerHTML = `<div class="card" style="margin-top:18px"><h2>📜 ${esc(tr.children[1].textContent)}</h2><table><tbody>${rows.slice(-40).reverse().map((a) => `<tr><td>${esc(String(a.created_at).slice(0, 16).replace("T", " "))}</td><td>${esc(name(a.lesson_id))}</td><td>${a.passed ? "✅" : "…"}</td><td>${"★".repeat(a.stars || 0)}</td></tr>`).join("") || "<tr><td>–</td></tr>"}</tbody></table></div>`;
      P.$("#hist").scrollIntoView({ behavior: "smooth" });
    });
    P.setChips([]);
  }
})();
