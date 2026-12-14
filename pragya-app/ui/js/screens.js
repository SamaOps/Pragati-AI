/* Screens: waking up, who are you, first-time setup (by voice), home learning map, level, progress, teacher. */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc, tx = P.tx;
  const L2 = (en, hi) => ({ en, hi });
  const app = () => P.$("#app");
  const AVATARS = ["🦁", "🐯", "🐼", "🦊", "🐘", "🦚", "🐬", "🦋", "🌻", "🚀", "⚽", "🎨"];
  const MASCOT = `<span class="face-holder" data-pragya-face></span>`;

  async function continueAfterSetup() {
    const list = await P.api.students(); // the school decides whose profiles this laptop shows
    S.students = list;
    P.go(list.length ? "profiles" : "hello");
  }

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
    app().innerHTML = `<div class="wake"><div><div class="m">${MASCOT}</div><h1>${esc(tx(L2("Computer Didi is waking up…", "कंप्यूटर दीदी जाग रही है…")))}</h1><div class="bar"><i id="wb"></i></div>
      <p class="lead" id="wt">${esc(tx(L2("Getting ready…", "तैयार हो रही हूँ…")))}</p></div></div>`;
    const bar = P.$("#wb");
    // Lessons, voice and commands work right away; the AI helper (only for free questions) keeps loading in the background.
    for (let i = 1; i <= 4; i++) { bar.style.width = i * 25 + "%"; await P.sleep(220); }
    if (S.caps.ai.installed && !S.caps.ai.ready) {
      const poll = setInterval(async () => { const st = await P.api.status(); if (st.ai_ready) { S.caps.ai.ready = true; clearInterval(poll); } }, 3000);
    }
    const list = await P.api.students();
    S.students = list;
    if (!S.caps.school_setup_done && !S.caps.school_setup_deferred) return P.go("schoolSetup");
    P.go(list.length ? "profiles" : "hello");
  };

  /* ---------------------------------------------------------------- school registration: adult setup before student profiles */
  P.screens.schoolSetup = function (announce, params) {
    params = params || {};
    const change = !!params.change;
    const current = S.caps.school_details || null;
    let schools = [];
    let selected = null;
    let device = null;
    let loading = false;
    let saving = false;
    let source = "";
    const T = (en, hi) => tx(L2(en, hi));
    app().innerHTML = `<div class="sf">
      <header class="sf-head">
        <span class="sf-ic" aria-hidden="true">🏫</span>
        <div><h1>${esc(change ? T("Change school", "स्कूल बदलें") : T("Register this laptop", "लैपटॉप रजिस्टर करें"))}</h1>
        <p>${esc(change && current ? `${T("Now", "अभी")}: ${current.name}` : T("For the teacher or installer", "शिक्षक या इंस्टॉलर के लिए"))}</p></div>
      </header>

      <section class="sf-sec">
        <h2><span class="n">1</span>${esc(T("School", "स्कूल"))}</h2>
        <div id="pick">
          <input class="sf-inp" id="schoolSearch" type="search" autocomplete="off" role="combobox" aria-expanded="false" aria-controls="schoolList"
            aria-label="${esc(T("Search school", "स्कूल खोजें"))}" placeholder="${esc(T("School name, UDISE, city or district", "स्कूल का नाम, UDISE, शहर या ज़िला"))}">
          <div id="schoolList" class="sf-list hidden" role="listbox"></div>
          <p class="sf-hint" id="schoolHint" aria-live="polite">${esc(T("Loading schools…", "स्कूल आ रहे हैं…"))}</p>
        </div>
        <div id="picked" class="hidden"></div>
      </section>

      <section class="sf-sec hidden" id="devSec">
        <h2><span class="n">2</span>${esc(T("This laptop", "यह लैपटॉप"))}<button class="sf-link" id="redetect" type="button">↻ ${esc(T("Detect again", "फिर पहचानें"))}</button></h2>
        <div id="deviceFields" class="sf-grid"></div>
      </section>

      <p class="sf-err hidden" id="schoolErr" role="alert"></p>

      <footer class="sf-foot">
        <label class="sf-check hidden" id="confirmRow"><input id="schoolConfirm" type="checkbox"> ${esc(T("I have checked these details", "मैंने जानकारी जाँच ली है"))}</label>
        <details class="sf-share hidden" id="shareNote"><summary>${esc(T("What is shared?", "क्या भेजा जाता है?"))}</summary>
          <p>${esc(S.caps.sync_names
            ? T("When online: school details; this laptop's serial, MAC and model; each child's name, avatar, class and language; how often they learn and their lesson progress. Never voice or recordings.", "इंटरनेट मिलने पर: स्कूल की जानकारी; लैपटॉप का सीरियल, MAC और मॉडल; हर बच्चे का नाम, अवतार, कक्षा और भाषा; कितनी बार पढ़ा और पाठों की प्रगति। आवाज़ या रिकॉर्डिंग कभी नहीं।")
            : T("When online: school details; this laptop's serial, MAC and model; each child's avatar, class and language (no name); how often they learn and their lesson progress. Never voice or recordings.", "इंटरनेट मिलने पर: स्कूल की जानकारी; लैपटॉप का सीरियल, MAC और मॉडल; हर बच्चे का अवतार, कक्षा और भाषा (नाम नहीं); कितनी बार पढ़ा और पाठों की प्रगति। आवाज़ या रिकॉर्डिंग कभी नहीं।"))}</p></details>
        <div class="sf-btns">
          ${params.returnToTeacher
            ? `<button class="btn ghost" id="schoolBack" type="button">${esc(T("Back", "वापस"))}</button>`
            : `<button class="btn ghost" id="schoolOffline" type="button">${esc(T("Later", "बाद में"))}</button>`}
          <button class="btn ok" id="schoolContinue" type="button" disabled>${esc(change ? T("Change school", "स्कूल बदलें") : T("Save", "सेव करें"))}</button>
        </div>
      </footer>
    </div>`;
    const search = P.$("#schoolSearch");
    const list = P.$("#schoolList");
    const hint = P.$("#schoolHint");
    const confirm = P.$("#schoolConfirm");
    const continueButton = P.$("#schoolContinue");
    const errBox = P.$("#schoolErr");
    const show = (el, on) => el.classList.toggle("hidden", !on);
    const err = (text) => { errBox.textContent = text || ""; show(errBox, !!text); };
    const cell = (label, value, note) => !value ? "" : `<div class="sf-f"><span>${esc(label)}</span><b>${esc(value)}</b>${note ? `<i>${esc(note)}</i>` : ""}</div>`;
    const where = (s) => [s.city && s.city !== s.district ? s.city : "", s.district, s.state].filter(Boolean).join(", ");

    const updateContinueState = () => {
      continueButton.disabled = !selected || !confirm.checked || loading || saving || (change && current && selected.udise === current.udise);
    };
    const setHint = () => {
      hint.className = "sf-hint";
      if (loading) { hint.textContent = T("Loading schools…", "स्कूल आ रहे हैं…"); return; }
      if (!schools.length) {
        hint.className = "sf-hint warn";
        hint.innerHTML = `${esc(T("No school list. Connect to the internet and", "स्कूल सूची नहीं मिली। इंटरनेट जोड़कर"))} <button class="sf-link" id="schoolRetry" type="button">${esc(T("try again", "फिर कोशिश करें"))}</button>`;
      } else if (source !== "online") {
        hint.className = "sf-hint warn";
        hint.innerHTML = `${esc(T(`Offline list (${schools.length} schools). School missing?`, `ऑफलाइन सूची (${schools.length} स्कूल)। स्कूल नहीं मिला?`))} <button class="sf-link" id="schoolRetry" type="button">${esc(T("Reload", "फिर लाएँ"))}</button>`;
      } else {
        hint.textContent = T(`${schools.length} schools`, `${schools.length} स्कूल`);
      }
      const retry = P.$("#schoolRetry");
      if (retry) retry.onclick = () => loadSchools(true);
    };
    const showPicked = () => {
      const box = P.$("#picked");
      show(P.$("#pick"), !selected);
      show(box, !!selected);
      [P.$("#devSec"), P.$("#confirmRow"), P.$("#shareNote")].forEach((el) => show(el, !!selected));
      if (!selected) { box.innerHTML = ""; return; }
      const s = selected;
      box.innerHTML = `<div class="sf-school">
          <div><b>${esc(s.name)}</b><span>${esc(where(s))}</span></div>
          <button class="sf-link" id="repick" type="button">${esc(T("Change", "बदलें"))}</button>
        </div>
        <div class="sf-grid">
          ${cell("UDISE", s.udise, s.udise_fixed ? T("leading 0 added", "शुरू का 0 जोड़ा") : "")}
          ${cell(T("Partner", "संस्था"), s.partner_name)}
          ${cell(T("Type", "प्रकार"), s.school_type)}
          ${cell(T("District code", "ज़िला कोड"), s.district_code)}
          ${cell(T("Pincode", "पिनकोड"), s.zipcode)}
          ${cell(T("Sama ID", "Sama ID"), s.school_id)}
        </div>`;
      P.$("#repick").onclick = () => { selected = null; confirm.checked = false; search.value = ""; showPicked(); updateContinueState(); search.focus(); renderList(); };
    };
    const showDevice = () => {
      const box = P.$("#deviceFields");
      if (!device) { box.innerHTML = `<p class="sf-hint">${esc(T("Reading laptop details…", "लैपटॉप की जानकारी पढ़ रहे हैं…"))}</p>`; return; }
      const missing = !device.serial_number && !device.mac_address;
      box.innerHTML = cell(T("Serial no.", "सीरियल नं."), device.serial_number)
        + cell("MAC", device.mac_address)
        + cell(T("Model", "मॉडल"), [device.manufacturer, device.model].filter(Boolean).join(" "))
        + cell("RAM", device.ram_gb ? `${device.ram_gb} GB` : "")
        + cell(T("Laptop ID", "लैपटॉप ID"), device.laptop_id)
        + (missing ? `<p class="sf-hint warn">${esc(T("Serial and MAC not found; the laptop ID will be used.", "सीरियल और MAC नहीं मिले; लैपटॉप ID इस्तेमाल होगी।"))}</p>` : "");
    };
    const matches = () => {
      const words = search.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
      if (!words.length) return [];
      return schools.filter((s) => {
        const hay = [s.name, s.udise, s.city, s.district, s.state, s.partner_name, s.school_id].join(" ").toLocaleLowerCase();
        return words.every((w) => hay.includes(w));
      });
    };
    const choose = (s) => {
      selected = s;
      confirm.checked = false;
      err("");
      show(list, false);
      search.setAttribute("aria-expanded", "false");
      showPicked();
      updateContinueState();
      if (!device) loadDevice(false);
    };
    const renderList = () => {
      const shown = matches();
      list.replaceChildren();
      const open = !!search.value.trim();
      show(list, open);
      search.setAttribute("aria-expanded", String(open));
      if (!open) return;
      if (!shown.length) {
        const p = document.createElement("p");
        p.className = "sf-hint";
        p.textContent = T("No match. Try fewer letters or the UDISE code.", "कुछ नहीं मिला। कम अक्षर या UDISE कोड लिखें।");
        list.append(p);
        return;
      }
      for (const s of shown.slice(0, 8)) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "sf-opt";
        b.setAttribute("role", "option");
        b.innerHTML = `<b>${esc(s.name)}</b><span>${esc([where(s), s.udise].filter(Boolean).join(" · "))}</span>`;
        b.onclick = () => choose(s);
        list.append(b);
      }
      if (shown.length > 8) {
        const more = document.createElement("p");
        more.className = "sf-hint";
        more.textContent = T(`+${shown.length - 8} more, keep typing`, `+${shown.length - 8} और, और लिखें`);
        list.append(more);
      }
    };
    const loadSchools = async (online) => {
      if (loading || saving) return;
      loading = true;
      setHint();
      updateContinueState();
      try {
        const r = await P.api.get_schools(online !== false);
        schools = r && Array.isArray(r.schools) ? r.schools.filter((s) => s && s.name && s.udise) : [];
        source = (r && r.source) || "";
      } catch (e) {
        schools = [];
        source = "";
      } finally {
        loading = false;
      }
      if (selected) selected = schools.find((s) => s.udise === selected.udise) || null;
      if (!selected && !change && S.caps.school_udise) selected = schools.find((s) => s.udise === S.caps.school_udise) || null;
      setHint();
      showPicked();
      renderList();
      updateContinueState();
      if (selected && !device) loadDevice(false);
    };
    const loadDevice = async (again) => {
      const btn = P.$("#redetect");
      btn.disabled = true;
      if (again) { device = null; showDevice(); }
      try { device = await P.api.get_device(!!again); } catch (e) { device = null; }
      btn.disabled = false;
      showDevice();
    };

    search.addEventListener("input", renderList);
    search.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { const first = matches()[0]; if (first) { e.preventDefault(); choose(first); } }
      if (e.key === "ArrowDown") { const b = list.querySelector(".sf-opt"); if (b) { e.preventDefault(); b.focus(); } }
      if (e.key === "Escape") { search.value = ""; renderList(); }
    });
    list.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      e.preventDefault();
      const opts = [...list.querySelectorAll(".sf-opt")];
      const i = opts.indexOf(document.activeElement) + (e.key === "ArrowDown" ? 1 : -1);
      if (i < 0) search.focus(); else if (opts[i]) opts[i].focus();
    });
    confirm.addEventListener("change", updateContinueState);
    P.$("#redetect").onclick = () => loadDevice(true);
    if (P.$("#schoolBack")) P.$("#schoolBack").onclick = () => P.go("teacher", { view: "dash" });
    if (P.$("#schoolOffline")) P.$("#schoolOffline").onclick = async () => {
      const result = await P.api.defer_school_setup();
      if (!result || !result.ok) { err(T("Could not save. Please try again.", "सेव नहीं हुआ। फिर कोशिश करें।")); return; }
      S.caps.school_setup_deferred = true;
      await continueAfterSetup();
    };
    continueButton.onclick = async () => {
      if (!selected || !confirm.checked || saving) return;
      saving = true;
      err("");
      updateContinueState();
      try {
        const result = await P.api.save_school_setup({ udise: selected.udise, change });
        if (!result || !result.ok) { err((result && result.error) || T("Could not save. Please try again.", "सेव नहीं हुआ। फिर कोशिश करें।")); return; }
        Object.assign(S.caps, { school: result.school, school_udise: result.udise, school_details: result.details || null,
                                school_setup_done: true, school_setup_deferred: false });
        S.students = null; // profiles now come from this school
        P.sound("ok");
        if (params.returnToTeacher) P.go("teacher", { view: "dash" });
        else await continueAfterSetup();
      } catch (e) {
        err(T("Could not save. Please try again.", "सेव नहीं हुआ। फिर कोशिश करें।"));
      } finally {
        saving = false;
        updateContinueState();
      }
    };
    if (announce) P.say(L2("Teacher, please choose this laptop's school.", "शिक्षक जी, इस लैपटॉप का स्कूल चुनें।"));
    showDevice();
    loadSchools(true);
    search.focus();
  };

  /* ---------------------------------------------------------------- first hello: pick language (works for a child who cannot read) */
  P.screens.hello = function (announce) {
    app().innerHTML = `<div class="center" style="max-width:900px;margin:0 auto"><div class="wake" style="min-height:auto;padding:20px 0"><div class="m" style="width:130px;height:130px">${MASCOT}</div></div>
      <h1>नमस्ते! Hello! 👋</h1><p class="lead">मैं कंप्यूटर दीदी हूँ। I am Computer Didi.<br>${esc("आप कौन सी भाषा में सीखना चाहोगे? Which language do you want?")}</p><div id="ch" style="margin-top:20px"></div></div>`;
    choose(P.$("#ch"), [
      { id: "hi", icon: "🇮🇳", label: L2("हिंदी", "हिंदी"), d: L2("Hindi", "Hindi"), words: ["hindi", "हिंदी", "hindi mein"] },
      { id: "en", icon: "🔤", label: L2("English", "English"), d: L2("अंग्रेज़ी", "अंग्रेज़ी"), words: ["english", "इंग्लिश", "angrezi"] },
    ], (id) => { P.setLang(id, false, true); P.go("onboard", { step: 0, data: { lang: id } }); });
    if (announce) P.say(L2("Hello! I am Computer Didi, your laptop friend. Tap Hindi or English. You can also tap me and say it.", "नमस्ते! मैं कंप्यूटर दीदी हूँ, तुम्हारी लैपटॉप दोस्त। हिंदी या English पर दबाओ। तुम मुझे दबाकर बोल भी सकते हो।"));
  };

  /* ---------------------------------------------------------------- profiles: who is learning today? */
  P.screens.profiles = async function (announce) {
    if (S.sessionId) { P.api.end_session(S.sessionId); S.sessionId = null; }
    S.student = null; S.progress = null; P.$("#me").classList.add("hidden");
    const list = S.students || (await P.api.students());
    app().innerHTML = `<div class="profile-header">
      <div><h1>👋 ${esc(tx(L2("Who is learning today?", "आज कौन सीख रहा है?")))}</h1>
      <p class="lead">${esc(tx(L2("Tap your picture, or tap Computer Didi and say your name.", "अपनी तस्वीर दबाओ, या कंप्यूटर दीदी को दबाकर अपना नाम बोलो।")))}</p></div>
      <button class="btn ghost profile-teacher" id="teach">🧑‍🏫 ${esc(tx(L2("Teacher", "शिक्षक")))}</button>
      </div>
      <div class="grid g4" id="pl">${list.map((s) => `<button class="tile center" data-s="${esc(s.id)}"><span class="ic">${esc(s.avatar)}</span><span class="t">${esc(s.name)}</span><span class="d">${esc(tx(L2("Class", "कक्षा")))} ${s.cls || "-"}</span></button>`).join("")}
      <button class="tile center" id="newMe" style="border-style:dashed"><span class="ic">➕</span><span class="t">${esc(tx(L2("I am new", "मैं नया हूँ")))}</span></button></div>`;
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
      <p class="lead">${esc(tx(canHear ? L2("Tap the round blue Computer Didi at the bottom, then say: Hello Didi!", "नीचे गोल नीली कंप्यूटर दीदी को दबाओ, फिर बोलो: नमस्ते दीदी!") : L2("Tap the round blue Computer Didi at the bottom, then type: hello, and press Enter.", "नीचे गोल नीली कंप्यूटर दीदी को दबाओ, फिर लिखो: hello, और Enter दबाओ।")))}</p>
      <p class="lead" id="tst">⏳</p></div>
      <div class="row" style="justify-content:center;margin-top:22px"><button class="btn ghost" id="skip" data-next>${esc(tx(L2("Skip", "छोड़ो")))} →</button></div></div>`;
    // New to laptops: the first-day script with didi. "Yes, I can": the "I already know this" check.
    const after = () => P.go(s.experience === "yes" ? "placement" : P.screens.firstday ? "firstday" : s.experience === "little" ? "placement" : "home");
    const done = () => { S.hook = null; P.sound("ok"); P.confetti(); P.$("#tst").textContent = "✅"; P.say(L2("I heard you! Great. Now let us start learning.", "मैंने सुन लिया! बहुत बढ़िया। अब सीखना शुरू करते हैं।")).then(after); };
    S.hook = async () => { done(); return true; };
    P.$("#skip").onclick = after;
    P.$("#mascot").classList.add("pulse");
    if (announce) P.say(L2(`Welcome ${s.name}! I am so happy. Let us practise talking. Tap me, the round blue face at the bottom, and say Hello Didi.`, `स्वागत है ${s.name}! मुझे बहुत खुशी है। चलो बात करना सीखते हैं। नीचे मुझे, गोल नीले चेहरे को, दबाओ और बोलो नमस्ते दीदी।`));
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
    // A stage that opened since the map was last shown gets an unlock animation (once).
    const openNow = levels.filter((lv) => P.levelOpen(lv.id)).map((lv) => lv.id);
    const seenKey = "pragati.open." + S.student.id, seen = JSON.parse(localStorage.getItem(seenKey) || "null");
    const justOpened = seen ? openNow.find((id) => !seen.includes(id)) : null;
    localStorage.setItem(seenKey, JSON.stringify(openNow));
    // Warm-up first, every day (until done or skipped): the big button takes the child there.
    const warmFirst = !firstTime && P.warmupDue && P.warmupDue() && !S.skipWarm;
    app().innerHTML = `<div class="hero">
        <div class="hero-text"><div class="sky" aria-hidden="true">${sky}</div><h1>${esc(tx(hello))}</h1>
          <p class="lead">${esc(tx(L2("What do you want to do today?", "आज क्या करना चाहोगे?")))}</p></div>
        <div class="goal" style="--p:${Math.round((100 * today) / GOAL)}" title="${esc(tx(L2("Today's goal", "आज का लक्ष्य")))}">
          <div class="goal-ring"><span>${today >= GOAL ? "🏅" : `${today}/${GOAL}`}</span></div>
          <div><b>${esc(tx(L2("Today's goal", "आज का लक्ष्य")))}</b><small>${esc(tx(today >= GOAL ? L2("Done! Super!", "पूरा! बहुत बढ़िया!") : L2(`${GOAL} lessons`, `${GOAL} पाठ`)))}</small></div>
        </div>
      </div>
      <div id="dayPlan"></div>
      ${warmFirst ? `<div class="warm-first" id="warmFirst"><span class="wf-ic" aria-hidden="true">🔥</span>
        <span class="wf-t"><b>${esc(tx(L2("First, a 2-minute warm-up", "पहले 2 मिनट का वार्म-अप")))}</b>
        <small>${esc(tx(L2("Remember yesterday, then learn something new", "कल का याद करो, फिर नया सीखो")))}</small></span>
        <button class="btn" id="wfGo">▶ ${esc(tx(L2("Start warm-up", "वार्म-अप शुरू")))}</button>
        <button class="btn ghost small" id="wfSkip">${esc(tx(L2("Skip today", "आज छोड़ो")))}</button></div>` : ""}
      <button class="continue" id="cont" data-next><span class="ic">${next.icon}</span><span class="ct"><span class="k">${esc(tx(firstTime ? L2("Start here", "यहाँ से शुरू करो") : L2("Continue learning", "आगे सीखो")))} · ${esc(tx(next.level.title))}</span><span class="t">${esc(tx(next.title))}</span></span><span class="go" aria-hidden="true">▶</span></button>
      <div class="grid g3 quick">
        <button class="tile" id="tGames"><span class="ic">🎈</span><span class="t">${esc(tx(L2("Playground", "खेल का मैदान")))}</span></button>
        <button class="tile" id="tAsk"><span class="ic">🙋</span><span class="t">${esc(tx(L2("Ask Computer Didi", "कंप्यूटर दीदी से सवाल पूछो")))}</span></button>
        <button class="tile" id="tProg"><span class="ic">🏆</span><span class="t">${esc(tx(L2("My stars and badges", "मेरे स्टार और बैज")))}</span></button>
        ${P.screens.firstday && S.summary && S.summary.ok && !(S.summary.badges || []).some((b) => b.badge_id === "first_words") ? `<button class="tile" id="tDay1"><span class="ic">☀️</span><span class="t">${esc(tx(L2("My first day with didi", "दीदी के साथ मेरा पहला दिन")))}</span></button>` : ""}
        ${P.typingOpen && P.typingOpen() ? `<button class="tile" id="tType"><span class="ic">⌨️</span><span class="t">${esc(tx(L2("Typing gym", "टाइपिंग जिम")))}</span></button>` : ""}
        ${P.promptsOpen && P.promptsOpen() ? `<button class="tile" id="tAI"><span class="ic">🤖</span><span class="t">${esc(tx(L2("AI coach", "AI कोच")))}</span></button>` : ""}
        ${P.projectOpen && P.projectOpen() ? `<button class="tile" id="tProj"><span class="ic">🏗️</span><span class="t">${esc(tx(L2("My project", "मेरा प्रोजेक्ट")))}</span></button>` : ""}
        ${P.screens.vocab ? `<button class="tile" id="tVocab"><span class="ic">📚</span><span class="t">${esc(tx(L2("Vocabulary builder", "शब्द भंडार")))}</span></button>` : ""}
        ${P.screens.goodbye ? `<button class="tile" id="tBye"><span class="ic">🌙</span><span class="t">${esc(tx(L2("Done for today", "आज के लिए बस")))}</span></button>` : ""}
      </div>
      <h2>🗺️ ${esc(tx(L2("My learning journey", "मेरी सीखने की यात्रा")))} <small class="muted">${doneCount}/${all.length} ${esc(tx(L2("lessons done", "पाठ पूरे")))}</small></h2>
      <div class="journey" id="journey"><svg class="trail" aria-hidden="true"><path class="t-all"/><path class="t-done"/></svg>
      ${levels.map((lv, i) => { const n = lv.lessons.length, d = lv.lessons.filter((l) => prog[l.id] && prog[l.id].status === "done").length;
        const open = P.levelOpen(lv.id), fresh = open && justOpened === lv.id;
        const st = d === n ? "done" : i === nextLv ? "next" : open ? "open" : "locked";
        return `<button class="stone ${st}${fresh ? " unlocking" : ""}" data-lv="${lv.id}" style="--c:${lv.color};--p:${Math.round((100 * d) / n)};--i:${i}" ${open ? "" : `aria-label="${esc(tx(lv.title))} 🔒"`}>
          <span class="ring"><span>${lv.icon}</span></span>${d === n ? '<span class="medal-tick">✓</span>' : ""}${open ? "" : '<span class="lock" aria-hidden="true">🔒</span>'}
          ${i === nextLv ? `<span class="here" aria-hidden="true">${esc(S.student.avatar)}</span>` : ""}
          <span class="n">${esc(tx(L2("Step", "चरण")))} ${i + 1} · ${d}/${n}</span><span class="t">${esc(tx(lv.title))}</span></button>`; }).join("")}</div>`;
    layoutJourney(nextLv);
    if (P.dayPlan) P.dayPlan(P.$("#dayPlan"));
    if (P.$("#tBye")) P.$("#tBye").onclick = () => P.go("goodbye");
    if (P.$("#tDay1")) P.$("#tDay1").onclick = () => P.go("firstday", { scene: 0 });
    if (P.$("#tType")) P.$("#tType").onclick = () => P.go("typing", {});
    if (P.$("#tAI")) P.$("#tAI").onclick = () => P.go("prompts", {});
    if (P.$("#tProj")) P.$("#tProj").onclick = () => P.go("project", {});
    if (P.$("#tVocab")) P.$("#tVocab").onclick = () => P.go("vocab", {});
    if (P.checkBadges) P.checkBadges();
    const startNext = () => (warmFirst ? P.go("warmup", { thenLesson: nextId }) : P.go("lesson", { id: nextId }));
    P.$("#cont").onclick = startNext;
    if (warmFirst) {
      P.$("#wfGo").onclick = () => P.go("warmup", { thenLesson: nextId });
      P.$("#wfSkip").onclick = () => { S.skipWarm = true; P.go("home"); };
    }
    const games = () => (P.screens.games ? P.go("games") : P.levelOpen("L1") ? P.go("level", { id: "L1" }) : P.sayLocked());
    P.$("#tGames").onclick = games;
    P.$("#tAsk").onclick = async () => {
      if (!(S.caps && S.caps.stt.available)) { P.openAsk(true); return P.say(L2("Ask me anything about the laptop. Type it here.", "लैपटॉप के बारे में कुछ भी पूछो। यहाँ लिख दो।")); }
      await P.say(L2("Ask me anything about the laptop. I am listening.", "लैपटॉप के बारे में कुछ भी पूछो। मैं सुन रही हूँ।"));
      P.listen({ seconds: 9 });
    };
    P.$("#tProg").onclick = () => P.go("progress");
    app().querySelectorAll("[data-lv]").forEach((b) => b.onclick = () => {
      if (P.levelOpen(b.dataset.lv)) return P.go("level", { id: b.dataset.lv });
      b.classList.remove("shake"); void b.offsetWidth; b.classList.add("shake"); P.sayLocked();
    });
    if (justOpened) setTimeout(() => { P.sound("star"); P.confetti(); P.say(L2("A new stage is open!", "नया चरण खुल गया!"), { remember: false }); }, 900);
    // Voice on home: "start", "games", a level name, or anything else (handled as a command or question).
    S.hook = async (text) => {
      const opts = [{ id: "_go", words: ["start", "shuru", "शुरू", "continue", "aage", "आगे", "padhai", "learn", "seekh"] }, { id: "_games", words: ["game", "khel", "खेल"] },
        { id: "_warm", words: ["warm", "warm up", "वार्म"] }, { id: "_bye", words: ["bye", "बाय", "bas", "बस", "kal milte"] },
        { id: "_type", words: ["typing", "टाइपिंग", "type"] }, { id: "_ai", words: ["ai", "prompt", "प्रॉम्प्ट", "एआई"] }, { id: "_proj", words: ["project", "प्रोजेक्ट"] },
        { id: "_vocab", words: ["vocab", "vocabulary", "word", "words", "shabd", "शब्द", "शब्द भंडार"] }]
        .concat(levels.map((lv) => ({ id: lv.id, words: [lv.title.en, lv.title.hi, ...(lv.voice || [])] })));
      const id = P.matchOption(text, opts);
      if (id === "_go") { startNext(); return true; }
      if (id === "_games") { games(); return true; }
      if (id === "_warm" && P.screens.warmup) { P.go("warmup"); return true; }
      if (id === "_bye" && P.screens.goodbye) { P.go("goodbye"); return true; }
      if (id === "_type" && P.typingOpen && P.typingOpen()) { P.go("typing", {}); return true; }
      if (id === "_ai" && P.promptsOpen && P.promptsOpen()) { P.go("prompts", {}); return true; }
      if (id === "_proj" && P.projectOpen && P.projectOpen()) { P.go("project", {}); return true; }
      if (id === "_vocab" && P.screens.vocab) { P.go("vocab", {}); return true; }
      if (id) { P.levelOpen(id) ? P.go("level", { id }) : P.sayLocked(); return true; }
      return false;
    };
    P.setChips([{ icon: "▶️", label: firstTime ? L2("Start", "शुरू करो") : L2("Continue", "आगे सीखो"), fn: startNext }, { icon: "🎈", label: L2("Games", "खेल"), cmd: "games" }]);
    if (announce) P.say(firstTime
      ? L2(`Hi ${S.student.name}! We will start from the very beginning: meeting your laptop. Tap the big blue button, or tap me and say start.`, `नमस्ते ${S.student.name}! हम बिल्कुल शुरू से शुरू करेंगे: अपने लैपटॉप से मिलना। बड़ा नीला बटन दबाओ, या मुझे दबाकर बोलो शुरू करो।`)
      : P.welcomeBack ? P.welcomeBack(next) : L2(`Welcome back ${S.student.name}! What do you want to do today? You can continue with ${next.title.en}, play games, or ask me a question.`, `फिर से स्वागत है ${S.student.name}! आज क्या करना चाहोगे? तुम ${next.title.hi} आगे सीख सकते हो, खेल खेल सकते हो, या मुझसे सवाल पूछ सकते हो।`));
  };

  /* ---------------------------------------------------------------- one level: its lessons */
  P.screens.level = function (announce, params) {
    const lv = S.content.curriculum.levels.find((l) => l.id === params.id);
    if (!lv) return P.go("home");
    if (S.progress && !P.levelOpen(lv.id)) { P.sayLocked(); return P.go("home"); }
    S.levelId = lv.id; S.lessonTitle = "";
    document.documentElement.style.setProperty("--lv", lv.color);
    const prog = S.progress || {}, nextId = P.nextLessonId();
    app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button>
      <div class="lesson-head"><div class="badge" style="background:${lv.color}">${lv.icon}</div><h1 style="margin:0">${esc(tx(lv.title))}</h1></div>
      ${lv.about ? `<p class="lv-about">${esc(tx(lv.about))}</p>` : ""}
      <div class="lesson-path" style="margin-top:18px">${lv.lessons.map((l, i) => { const p = prog[l.id], done = p && p.status === "done", open = P.lessonOpen(l.id);
        const st = lv.stages && l.stage && l.stage !== (lv.lessons[i - 1] || {}).stage ? lv.stages.find((s) => s.id === l.stage) : null;
        const stDone = st ? lv.lessons.filter((x) => x.stage === st.id && prog[x.id] && prog[x.id].status === "done").length : 0, stAll = st ? lv.lessons.filter((x) => x.stage === st.id).length : 0;
        return `${st ? `<div class="stage-h"><span class="stage-n">${esc(st.icon || "")}</span><div><b>${esc(tx(st.title))}</b><small>${esc(tx(st.about))}</small></div><span class="stage-c">${stDone}/${stAll}</span></div>` : ""}<button class="tile lp ${done ? "done" : open ? "open" : "locked"}" data-l="${l.id}" style="--i:${i}" ${l.id === nextId ? 'aria-pressed="true"' : ""}><span class="ic">${open ? l.icon : "🔒"}</span><span class="t">${i + 1}. ${esc(tx(l.title))}</span>${l.about ? `<span class="sub">${esc(tx(l.about))}</span>` : ""}<span class="d">${done ? `<span class="stars">${"★".repeat(p.stars)}<span class="off">${"★".repeat(3 - p.stars)}</span></span>` : l.id === nextId ? `<span class="tag">${esc(tx(L2("Next for you", "तुम्हारे लिए अगला")))}</span>` : open ? "" : `<span class="d-lock">${esc(tx(L2("Finish the one before", "पहले वाला पूरा करो")))}</span>`}</span></button>`; }).join("")}</div>`;
    P.$("[data-back]").onclick = () => P.go("home");
    app().querySelectorAll("[data-l]").forEach((b) => b.onclick = () => {
      if (!P.lessonOpen(b.dataset.l)) { b.classList.remove("shake"); void b.offsetWidth; b.classList.add("shake"); return P.sayLocked(); }
      S.run = null; P.go("lesson", { id: b.dataset.l });
    });
    const opts = lv.lessons.map((l, i) => ({ id: l.id, words: [l.title.en, l.title.hi, ...(["first", "second", "third", "fourth", "fifth"][i] ? [["first", "second", "third", "fourth", "fifth"][i], ["pehla", "doosra", "teesra", "chautha", "paanchva"][i]] : [])] }));
    S.hook = async (t) => { const id = P.matchOption(t, opts); if (id) { if (!P.lessonOpen(id)) { P.sayLocked(); return true; } S.run = null; P.go("lesson", { id }); return true; } return false; };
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
    P.api.learner_summary(S.student.id).then((sum) => {
      S.summary = sum;
      const rows = (sum.attempts || []).slice().reverse(), streak = sum.streak || 0;
      const b2 = rows.filter((a) => a.lesson_id === "l7_intro").map((a) => { try { return JSON.parse(a.detail || "{}"); } catch (e) { return {}; } }).filter((x) => x.fluency);
      const box = (t, x) => `<div class="card center"><b>${esc(tx(t))}</b><div style="font-size:20px;margin-top:6px">${esc(tx(L2("Fluency", "प्रवाह")))} ${"★".repeat(x.fluency)}<br>${esc(tx(L2("Grammar", "व्याकरण")))} ${"★".repeat(x.grammar)}</div></div>`;
      const extra = document.createElement("div");
      extra.innerHTML = `<div class="grid g2" style="margin-top:18px"><div class="card center"><div class="stars" style="font-size:44px">🔥</div><h2>${streak}</h2>${esc(tx(L2("day streak", "दिन लगातार")))}</div>
        ${b2.length ? `<div class="grid g2">${box(L2("First introduction", "पहला परिचय"), b2[0])}${box(L2("Latest", "सबसे नया"), b2[b2.length - 1])}</div>` : `<div class="card center lead">🎙️ ${esc(tx(L2("Do 'Introduce yourself' to see your speaking score here.", "यहाँ अपना बोलने का स्कोर देखने के लिए 'अपना परिचय दो' करो।")))}</div>`}</div>`;
      if (P.BADGES) {
        const have = new Set((sum.badges || []).map((b) => b.badge_id)), wpm = sum.wpm || [];
        const top = Math.max(P.typingTarget ? P.typingTarget() : 10, ...wpm.map((r) => r.value));
        extra.innerHTML += `<h2 style="margin-top:22px">${esc(tx(L2("Didi's badges", "दीदी के बैज")))}</h2>
          <div class="grid g4">${Object.entries(P.BADGES).map(([id, b]) => `<div class="tile center ${have.has(id) ? "" : "dim"}"><span class="ic">${have.has(id) ? b.icon : "🔒"}</span><span class="t">${esc(tx(b.t))}</span></div>`).join("")}</div>
          <h2 style="margin-top:22px">⌨️ ${esc(tx(L2("My typing speed", "मेरी टाइपिंग स्पीड")))} <small class="muted">🎯 ${P.typingTarget ? P.typingTarget() : ""} ${esc(tx(L2("words/min", "शब्द/मिनट")))}</small></h2>
          ${wpm.length ? `<div class="card wpm-chart">${wpm.map((r) => `<div class="bar" style="--h:${Math.round((100 * r.value) / top)}%" title="${String(r.created_at).slice(0, 10)}"><b>${Math.round(r.value)}</b></div>`).join("")}</div>`
            : `<div class="card center lead">⌨️ ${esc(tx(L2("Do a typing lesson or warm-up to see your speed grow here.", "टाइपिंग पाठ या वार्म-अप करो, यहाँ तुम्हारी स्पीड बढ़ती दिखेगी।")))}</div>`}`;
      }
      if (S.screen === "progress") app().appendChild(extra);
    }).catch(() => {});
    if (announce) P.say(L2(`You have ${stars} stars and ${earned} badges. Finish all lessons in a step to win its badge.`, `तुम्हारे पास ${stars} स्टार और ${earned} बैज हैं। किसी चरण के सारे पाठ पूरे करो, तो उसका बैज मिलेगा।`));
  };

  /* ---------------------------------------------------------------- teacher (PIN) */
  P.screens.teacher = function (announce, params) {
    if (params.view === "dash") return teacherDash();
    if (params.view === "week" && P.weeklyReview) return P.weeklyReview();
    if (params.view === "setpin") return pinPad(L2("Choose a new 6-digit PIN", "नया 6 अंकों का PIN चुनो"), async (pin) => {
      const r = await P.api.teacher_set_pin(pin);
      if (!r.ok) P.say(L2("Use 6 digits.", "6 अंक लिखो।"));
      else if (params.next === "schoolChange") P.go("schoolSetup", { returnToTeacher: true, change: true });
      else P.go("teacher", { view: "dash" });
    });
    pinPad(L2("Teacher PIN", "शिक्षक PIN"), async (pin, reset) => {
      const r = await P.api.teacher_login(pin);
      if (r.ok && !r.must_change && params.next === "schoolChange") P.go("schoolSetup", { returnToTeacher: true, change: true });
      else if (r.ok) P.go("teacher", { view: r.must_change ? "setpin" : "dash", next: params.next });
      else { reset(); P.sound("bad"); P.say(r.locked ? L2("Too many tries. Wait one minute.", "बहुत कोशिशें। एक मिनट रुको।") : L2("Wrong PIN.", "गलत PIN।")); }
    });
    if (announce) P.say(params.next === "schoolChange"
      ? L2("To change this laptop's school, enter the teacher PIN.", "इस लैपटॉप का स्कूल बदलने के लिए शिक्षक PIN लिखें।")
      : L2("Teachers only. Enter your PIN.", "केवल शिक्षक के लिए। अपना PIN लिखो।"));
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
  /* Footer for the Sama team: laptop id, version, and four dots. Green = working, amber = starting or
     waiting, grey = off. V voice (Swara), L listening, A offline AI, S sync. Hover a dot for details. */
  function teamLine(ov) {
    const c = S.caps, v = window.PragyaVoice && PragyaVoice.engine ? PragyaVoice.engine() : "failed";
    const dot = (id, letter, state, title) => `<span class="td ${state}" id="${id}" title="${esc(title)}">${letter}</span>`;
    const ai = c.ai && c.ai.installed ? (c.ai.ready ? "on" : "wait") : "off";
    return `<div class="team-line"><span class="tl-id">${esc(ov.laptop_id || "")}</span><span class="tl-ver">${esc(c.version_label || c.version || "")}</span>
      <span class="tl-dots">${dot("tdV", "V", v === "ok" ? "on" : v === "loading" ? "wait" : "off", `Voice: ${v === "ok" ? "Swara" : v === "loading" ? "Swara starting" : "Swara not working, backup voice"}`)}
      ${dot("tdL", "L", c.stt && c.stt.available ? "on" : "off", `Listening: ${c.stt && c.stt.available ? "on" : "off"}`)}
      ${dot("tdA", "A", ai, `Offline AI: ${ai === "on" ? "ready" : ai === "wait" ? "starting" : "not installed (answer bank only)"}`)}
      ${dot("tdS", "S", "wait", "Sync: checking")}</span></div>`;
  }
  async function teamSync() {
    const el = P.$("#tdS");
    if (!el || !P.api.sync_status) return;
    const st = await P.api.sync_status().catch(() => null);
    if (!st || st.ok === false) return;
    const when = st.last_synced_at ? String(st.last_synced_at).slice(0, 16).replace("T", " ") : "never";
    el.className = "td " + (!st.configured ? "off" : st.last_error || !st.last_synced_at ? "wait" : "on");
    el.title = !st.configured ? "Sync: not set up" : `Sync: last ${when} · waiting ${st.pending}${st.last_error ? " · offline, will retry" : ""}`;
  }
  async function teacherDash() {
    const ov = await P.api.teacher_overview();
    const T = (en, hi) => esc(tx(L2(en, hi)));
    const rows = ov.students || [];
    const total = rows[0] ? rows[0].lessons_total : 0;
    const lessonsDone = rows.reduce((n, r) => n + r.lessons_done, 0);
    const active = rows.filter((r) => r.flag !== "inactive").length;
    const lessonName = (id) => { const l = P.findLesson && P.findLesson(id); return l ? tx(l.title) : id; };
    const today = new Date().toISOString().slice(0, 10);
    const yday = new Date(Date.now() - 864e5).toISOString().slice(0, 10);
    const when = (d) => (d === today ? tx(L2("Today", "आज")) : d === yday ? tx(L2("Yesterday", "कल")) : d);
    const status = (f) => !f ? `<span class="td-pill ok">${T("Active", "सक्रिय")}</span>`
      : f === "inactive" ? `<span class="td-pill off">${T("Away 7+ days", "7 दिन से नहीं आया")}</span>`
      : `<span class="td-pill warn" title="${esc(lessonName(f.split(":")[1]))}">${T("Stuck", "अटका")}: ${esc(lessonName(f.split(":")[1]))}</span>`;
    const d = S.caps.school_details || {};
    const school = S.caps.school_setup_done ? (d.name || S.caps.school || "") : "";
    const stat = (icon, n, label) => `<div class="td-stat"><span class="i">${icon}</span><b>${n}</b><span>${label}</span></div>`;
    app().innerHTML = `<div class="tdash">
      <header class="td-head">
        <div><h1>${T("Teacher dashboard", "शिक्षक डैशबोर्ड")}</h1>
          <p class="td-sub">${school ? `🏫 ${esc(school)}` : `⚠ ${T("Laptop not registered to a school", "लैपटॉप किसी स्कूल में रजिस्टर नहीं है")}`}</p></div>
        <div class="row">${P.weeklyReview ? `<button class="td-btn" id="week">📅 ${T("Weekly review", "साप्ताहिक समीक्षा")}</button>` : ""}
        <button class="td-btn ghost" id="out">✕ ${T("Close", "बंद करो")}</button></div>
      </header>
      <section class="td-stats">
        ${stat("👧", rows.length, T("Students", "छात्र"))}
        ${stat("✅", active, T("Active this week", "इस हफ़्ते सक्रिय"))}
        ${stat("🕒", ov.sessions, T("Sessions", "सत्र"))}
        ${stat("📘", lessonsDone, T("Lessons done", "पूरे हुए पाठ"))}
      </section>
      <section class="td-card">
        <div class="td-card-h"><h2>${T("Students", "छात्र")}</h2><span class="td-muted">${T("Tap a student to see their lessons", "पाठ देखने के लिए छात्र पर दबाएँ")}</span>
          <button class="td-btn" id="csv">⬇ ${T("Export CSV", "CSV निकालें")}</button></div>
        <div id="csvOut"></div>
        ${rows.length ? `<table class="td-table"><thead><tr><th>${T("Student", "छात्र")}</th><th>${T("Class", "कक्षा")}</th><th>${T("Progress", "प्रगति")}</th><th>⭐</th><th>${T("Last active", "आखिरी बार")}</th><th>${T("Status", "स्थिति")}</th></tr></thead>
          <tbody>${rows.map((r) => `<tr class="click" data-h="${esc(r.id)}" data-n="${esc(r.name)}">
            <td><span class="td-av">${esc(r.avatar || "🙂")}</span>${esc(r.name)}</td>
            <td>${r.cls || "–"}</td>
            <td><div class="td-prog"><i style="width:${total ? Math.round(100 * r.lessons_done / total) : 0}%"></i></div><small>${r.lessons_done}/${r.lessons_total}</small></td>
            <td>${r.stars}</td><td>${esc(when(r.last_active))}</td><td>${status(r.flag)}</td></tr>`).join("")}</tbody></table>`
          : `<p class="td-empty">${T("No students yet. Children appear here after they make a profile.", "अभी कोई छात्र नहीं। प्रोफ़ाइल बनाने के बाद बच्चे यहाँ दिखेंगे।")}</p>`}
        <div id="hist"></div>
      </section>
      <section class="td-grid2">
        <div class="td-card">
          <div class="td-card-h"><h2>🏫 ${T("School", "स्कूल")}</h2></div>
          ${school ? `<p class="td-school"><b>${esc(school)}</b><br><span class="td-muted">UDISE ${esc(d.udise || S.caps.school_udise || "")}${[d.partner_name, d.district, d.state].filter(Boolean).map((x) => " · " + esc(x)).join("")}</span></p>
            <div class="td-actions"><button class="td-btn ghost" id="changeSchool">${T("Change school", "स्कूल बदलें")}</button><button class="td-btn ghost" id="schoolHist">${T("History", "इतिहास")}</button></div>`
          : `<p class="td-muted">${T("This laptop is not registered to a school yet.", "यह लैपटॉप अभी किसी स्कूल में रजिस्टर नहीं है।")}</p><div class="td-actions"><button class="td-btn" id="registerSchool">${T("Register school", "स्कूल रजिस्टर करें")}</button></div>`}
          <div id="schoolHistOut"></div>
        </div>
        <div class="td-card">
          <div class="td-card-h"><h2>⚙️ ${T("Laptop settings", "लैपटॉप सेटिंग")}</h2></div>
          ${S.caps.wake_word_allowed === false ? "" : `<label class="td-switch"><input type="checkbox" id="wake" ${S.caps.wake_word ? "checked" : ""}><i></i><span>${T("Listen for “Computer Didi” (uses more battery)", "“कंप्यूटर दीदी” नाम सुनती रहे (ज़्यादा बैटरी)")}</span></label>`}
          ${S.caps.os === "windows" ? `<label class="td-switch"><input type="checkbox" id="auto" ${S.caps.autostart ? "checked" : ""}><i></i><span>${T("Start with Windows", "Windows के साथ शुरू हो")}</span></label>` : ""}
          <div class="td-actions"><button class="td-btn ghost" id="newPin">🔑 ${T("Change PIN", "PIN बदलें")}</button></div>
        </div>
      </section>
      <footer class="td-foot">${teamLine(ov)}</footer></div>`;
    P.$("#out").onclick = () => { P.api.teacher_logout && P.api.teacher_logout(); P.go("profiles"); };
    if (P.$("#week")) P.$("#week").onclick = () => P.go("teacher", { view: "week" });
    P.$("#newPin").onclick = () => P.go("teacher", { view: "setpin" });
    if (P.$("#registerSchool")) P.$("#registerSchool").onclick = () => P.go("schoolSetup", { returnToTeacher: true });
    if (P.$("#changeSchool")) P.$("#changeSchool").onclick = () => P.go("schoolSetup", { returnToTeacher: true, change: true });
    if (P.$("#schoolHist")) P.$("#schoolHist").onclick = async () => {
      const rows = await P.api.teacher_school_history();
      P.$("#schoolHistOut").innerHTML = `<table class="td-table small"><thead><tr><th>${esc(tx(L2("School", "स्कूल")))}</th><th>UDISE</th><th>${esc(tx(L2("From", "से")))}</th><th>${esc(tx(L2("Until", "तक")))}</th><th>${esc(tx(L2("By", "किसने")))}</th></tr></thead><tbody>${(rows || []).map((r) => `<tr><td>${esc(r.name)}</td><td>${esc(r.udise)}</td><td>${esc(String(r.assigned_at || "").slice(0, 10))}</td><td>${esc(r.ended_at ? String(r.ended_at).slice(0, 10) : tx(L2("now", "अभी")))}</td><td>${esc(r.assigned_by)}</td></tr>`).join("") || `<tr><td colspan="5">—</td></tr>`}</tbody></table>`;
    };
    if (P.$("#wake")) P.$("#wake").onchange = async (e) => { S.caps.wake_word = e.target.checked; await P.api.teacher_settings({ wake_word: e.target.checked }); };
    if (P.$("#auto")) P.$("#auto").onchange = async (e) => { S.caps.autostart = e.target.checked; await P.api.teacher_settings({ autostart: e.target.checked }); };
    teamSync();
    if (window.PragyaVoice) { PragyaVoice.stop(); PragyaVoice.setCaption(tx(L2("Teacher dashboard", "शिक्षक डैशबोर्ड"))); }
    P.$("#csv").onclick = async () => {
      const r = await P.api.export_csv();
      P.$("#csvOut").innerHTML = r.path ? `<p class="td-note">✅ ${esc(r.path)}</p>` : r.csv ? `<textarea class="td-csv" readonly>${esc(r.csv)}</textarea>` : "";
    };
    app().querySelectorAll("[data-h]").forEach((tr) => tr.onclick = async () => {
      const rows = await P.api.teacher_history(tr.dataset.h);
      const name = (P.findLesson ? (id) => { const l = P.findLesson(id); return l ? tx(l.title) : id; } : (id) => id);
      P.$("#hist").innerHTML = `<div class="td-hist"><div class="td-card-h"><h3>📜 ${esc(tr.dataset.n)}</h3><button class="td-btn ghost" id="histClose">✕</button></div><table class="td-table small"><thead><tr><th>${esc(tx(L2("When", "कब")))}</th><th>${esc(tx(L2("Lesson", "पाठ")))}</th><th>${esc(tx(L2("Result", "नतीजा")))}</th><th>⭐</th></tr></thead><tbody>${rows.slice(-40).reverse().map((a) => `<tr><td>${esc(String(a.created_at).slice(0, 16).replace("T", " "))}</td><td>${esc(name(a.lesson_id))}</td><td>${a.passed ? "✅" : "…"}</td><td>${"★".repeat(a.stars || 0)}</td></tr>`).join("") || "<tr><td colspan=\"4\">–</td></tr>"}</tbody></table></div>`;
      P.$("#histClose").onclick = () => (P.$("#hist").innerHTML = "");
      P.$("#hist").scrollIntoView({ behavior: "smooth" });
    });
    P.setChips([]);
  }
})();
