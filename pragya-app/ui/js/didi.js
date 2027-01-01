/* Computer Didi: the daily journey from the AI Didi concept note and first-day script.
   - firstday: the 15-minute first day (welcome, safe promise, touchpad, open a page, type your name, save, goodbye)
   - the daily session on home: greeting -> warm-up -> new skill -> mini-win -> goal for tomorrow
   - warmup, games (playground with personal bests), goodbye (tomorrow's goal + English word), survey (confidence)
   - help when stuck (a gentle ladder of hints), badges, the win clap, an on-screen keyboard that lights the next key
   Everything here is added around the lessons; the lessons and the order they unlock in are unchanged. */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc;
  const L2 = (en, hi) => ({ en, hi });
  const tx = (m) => P.tx(m);
  const app = () => P.$("#app");
  const name = () => (S.student ? S.student.name : "");
  const today = () => new Date().toISOString().slice(0, 10);

  /* ---------------------------------------------------------------- badges */
  const BADGES = {
    first_words: { icon: "🔤", t: L2("First words", "पहले शब्द") },
    first_lesson: { icon: "📘", t: L2("First lesson", "पहला पाठ") },
    first_real: { icon: "🖥️", t: L2("Real laptop task", "असली लैपटॉप पर काम") },
    streak_3: { icon: "🔥", t: L2("3 days in a row", "लगातार 3 दिन") },
    streak_7: { icon: "🌟", t: L2("7 days in a row", "लगातार 7 दिन") },
    typing_10: { icon: "⌨️", t: L2("10 words a minute", "10 शब्द प्रति मिनट") },
    typing_20: { icon: "🚀", t: L2("20 words a minute", "20 शब्द प्रति मिनट") },
    sharp_90: { icon: "🎯", t: L2("90% correct typing", "90% सही टाइपिंग") },
    no_help: { icon: "💪", t: L2("Did it all by myself", "सब खुद किया") },
    brave: { icon: "🦁", t: L2("Tried again and won", "फिर कोशिश की और जीता") },
    typing_week: { icon: "📅", t: L2("5 days of 10-minute typing", "5 दिन 10 मिनट टाइपिंग") },
    prompt_pro: { icon: "🤖", t: L2("Prompt pro: 3 great prompts", "प्रॉम्प्ट प्रो: 3 बढ़िया प्रॉम्प्ट") },
    capstone: { icon: "🏆", t: L2("Built and presented my project", "प्रोजेक्ट बनाया और दिखाया") },
  };
  P.BADGES = BADGES;
  const queue = [];
  let showing = false;
  /** Give a badge; the celebration shows only the first time. */
  P.award = async function (id) {
    if (!S.student || !BADGES[id]) return false;
    const r = await P.api.award_badge(S.student.id, id).catch(() => null);
    if (!r || !r.new) return false;
    queue.push(id); if (!showing) nextBadge();
    return true;
  };
  function nextBadge() {
    const id = queue.shift(); if (!id) { showing = false; return; }
    showing = true;
    const b = BADGES[id], ov = P.$("#overlay");
    ov.innerHTML = `<div class="overlay badge-ov"><div class="sheet badge-sheet" style="--c:#F59E0B"><div class="rays"></div>
      <div class="medal"><span>${b.icon}</span></div><h1>${esc(tx(L2("New badge!", "नया बैज!")))}</h1>
      <p class="lead">${esc(tx(b.t))}</p><button class="btn big" id="badgeOk">🎉 ${esc(tx(L2("Yay!", "वाह!")))}</button></div></div>`;
    P.clap();
    const close = () => { ov.innerHTML = ""; setTimeout(nextBadge, 300); };
    P.$("#badgeOk").onclick = close;
    P.say(L2(`Wow ${name()}! A new badge: ${b.t.en}!`, `वाह ${name()}! नया बैज मिला: ${b.t.hi}!`), { remember: false });
  }
  /** Badges that come from the summary (streaks, typing). Safe to call often. */
  P.checkBadges = async function (sum) {
    sum = sum || S.summary; if (!sum || !sum.ok) return;
    if (sum.streak >= 3) await P.award("streak_3");
    if (sum.streak >= 7) await P.award("streak_7");
    const best = Math.max(0, ...(sum.wpm || []).map((r) => r.value));
    if (best >= 10) await P.award("typing_10");
    if (best >= 20) await P.award("typing_20");
    if ((sum.accuracy || []).some((r) => r.value >= 90)) await P.award("sharp_90");
  };

  /* ---------------------------------------------------------------- the win clap */
  P.clap = function () {
    const c = document.createElement("div"); c.className = "clap"; c.textContent = "👏";
    document.body.appendChild(c); setTimeout(() => c.remove(), 1600);
    P.sound("star"); P.mood("clap", 2200); P.confetti();
  };

  /* ---------------------------------------------------------------- on-screen keyboard */
  const ROWS = ["1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"];
  P.kbd = function () {
    return `<div class="kb" aria-hidden="true">${ROWS.map((r, i) => `<div class="kb-row" style="--o:${i * 14}px">${i === 3 ? '<span class="kb-key wide" data-k="shift">⇧ Shift</span>' : ""}${[...r].map((c) => `<span class="kb-key" data-k="${c}">${c.toUpperCase()}</span>`).join("")}${i === 3 ? '<span class="kb-key wide" data-k="back">⌫</span>' : ""}</div>`).join("")}
      <div class="kb-row"><span class="kb-key space" data-k=" ">${esc(tx(L2("space", "स्पेस")))}</span><span class="kb-key wide" data-k="enter">Enter ↵</span></div></div>`;
  };
  /** Light the key for character `ch` (and Shift for a capital). `ch` null: nothing lit. */
  P.kbdNext = function (root, ch, wrong) {
    if (!root) return;
    root.querySelectorAll(".kb-key.next").forEach((k) => k.classList.remove("next"));
    root.querySelectorAll(".kb-key.oops").forEach((k) => k.classList.remove("oops"));
    if (wrong) { const b = root.querySelector('[data-k="back"]'); if (b) b.classList.add("oops", "next"); return; }
    if (ch == null) return;
    const k = root.querySelector(`[data-k="${CSS.escape(ch === "\n" ? "enter" : ch.toLowerCase())}"]`);
    if (k) k.classList.add("next");
    if (/[A-Z]/.test(ch)) { const sh = root.querySelector('[data-k="shift"]'); if (sh) sh.classList.add("next"); }
  };

  /** A hand that moves to `target` and taps it: didi shows where, the child still does it. */
  P.demoHand = function (target) {
    if (!target || !target.getBoundingClientRect) return;
    const r = target.getBoundingClientRect(); if (!r.width) return;
    target.scrollIntoView({ block: "center", behavior: "smooth" });
    const h = document.createElement("div"); h.className = "demo-hand"; h.textContent = "👆";
    h.style.left = window.innerWidth / 2 + "px"; h.style.top = window.innerHeight * 0.7 + "px";
    document.body.appendChild(h);
    setTimeout(() => { const q = target.getBoundingClientRect(); h.style.left = q.left + q.width / 2 + "px"; h.style.top = q.top + q.height / 2 + "px"; }, 450);
    setTimeout(() => h.classList.add("tap"), 1500);
    setTimeout(() => { h.classList.remove("tap"); void h.offsetWidth; h.classList.add("tap"); }, 2200);
    setTimeout(() => h.remove(), 3200);
  };

  /* ---------------------------------------------------------------- help when stuck
     The concept note: hints only when the child is stuck for a while; "try first" before doing it together;
     tell the teacher when a child is stuck for long. Activity (a tap, a key, moving the arrow) resets the wait. */
  const LADDER = [12, 25, 40, 75]; // seconds stuck (in total) before each level of help
  P.helpLadder = function (o) {
    if (!S.student) return () => {};
    if (S.stopHelp) S.stopHelp();
    let level = 0, last = Date.now(), lx = null, ly = null, gone = false;
    const sid = S.student.id, t0 = Date.now();
    const act = (e) => {
      if (e && e.type === "mousemove") { // small hand tremors are not "doing something"
        if (lx != null && Math.abs(e.clientX - lx) + Math.abs(e.clientY - ly) < 40) return;
        lx = e.clientX; ly = e.clientY;
      }
      last = Date.now(); // (the "together" button stays: moving the mouse to it must not hide it)
    };
    const evs = ["pointerdown", "keydown", "input", "mousemove"];
    evs.forEach((ev) => document.addEventListener(ev, act, true));
    const target = () => (o.target && o.target()) || o.body.querySelector("[data-target], .hot, .target, .kb-key.next, button:not([disabled]):not(.ghost)");
    const glow = (demo) => { const t = target(); if (t) { t.classList.remove("help-glow"); void t.offsetWidth; t.classList.add("help-glow"); setTimeout(() => t.classList.remove("help-glow"), 6000); if (demo) P.demoHand(t); } };
    let togetherBtn = null;
    function hideTogether() { if (togetherBtn) { togetherBtn.remove(); togetherBtn = null; } }
    const log = (kind) => P.api.log_help(sid, o.lessonId || null, o.step || 0, kind, level, Math.round((Date.now() - t0) / 1000)).catch(() => {});
    const steps = [
      () => { // 1: a gentle nudge
        log("nudge");
        P.say(o.nudge || L2("No hurry. Take your time. If you are stuck, tap me and ask.", "कोई जल्दी नहीं है, आराम से करो। अटक गए तो मुझे दबाकर पूछ लो।"), { remember: false });
      },
      () => { // 2: show where, and say it more simply
        log("hint"); glow(true); if (o.onHint) o.onHint();
        const st = o.say || {};
        P.say(st.simple || st.hint || L2("Look, the glowing one. Try it there.", "देखो, जो चमक रहा है, वहाँ कोशिश करो।"), { remember: false });
      },
      () => { // 3: "will you try first?" and an offer to do it together
        log("offer"); glow();
        if (!togetherBtn && o.together) {
          togetherBtn = document.createElement("button");
          togetherBtn.className = "btn ok together"; togetherBtn.textContent = "🤝 " + tx(L2("Let's do it together", "साथ में करते हैं"));
          togetherBtn.onclick = () => { log("together"); if (o.run) o.run.helped = true; hideTogether(); last = Date.now(); glow(true); o.together(); };
          (o.body.querySelector(".stage") || o.body).appendChild(togetherBtn);
        }
        P.say(L2("This one is a little hard. Will you try once more? Or we can do it together.", "यह थोड़ा मुश्किल है। एक बार और कोशिश करोगे? या हम साथ में कर सकते हैं।"), { remember: false });
      },
      () => { // 4: tell the teacher (the concept note's human mentor)
        log("mentor");
        P.say(L2("It's okay, this is hard the first time. Call your teacher, they will help you.", "कोई बात नहीं, पहली बार में सबको थोड़ा समय लगता है। अपने टीचर को बुला लो, वो मदद करेंगे।"), { remember: false });
        if (!o.body.querySelector(".mentor-note")) {
          const n = document.createElement("div"); n.className = "banner mentor-note";
          n.textContent = "🙋 " + tx(L2("Ask your teacher for help", "टीचर से मदद माँगो"));
          o.body.prepend(n);
        }
      },
    ];
    const timer = setInterval(() => {
      if (gone) return;
      if (!document.body.contains(o.body)) return stop();
      // Window minimised or behind another app: the child is not stuck here, so the wait does not count.
      if (document.hidden) { last = Date.now(); return; }
      const speaking = P.$("#mascot").classList.contains("speaking");
      const gap = (LADDER[level] || 99) - (LADDER[level - 1] || 0);
      if (speaking || S.busy) { last = Math.max(last, Date.now() - 1000 * gap + 3000); return; } // never talk over didi
      if (level < LADDER.length && Date.now() - last >= gap * 1000) {
        if (o.run && level >= 1) o.run.helped = true; // "no hurry" is not help; a hint and more is
        steps[level](); level++; last = Date.now();
      }
    }, 1000);
    function stop() { if (gone) return; gone = true; clearInterval(timer); evs.forEach((ev) => document.removeEventListener(ev, act, true)); hideTogether(); }
    S.stopHelp = stop;
    return stop;
  };

  /* ---------------------------------------------------------------- confidence survey (start, week 4, week 8) */
  const QS = [
    { k: "laptop", q: L2("I can use a laptop.", "मुझे लैपटॉप चलाना आता है।") },
    { k: "typing", q: L2("I can type on the keyboard.", "मुझे कीबोर्ड से लिखना आता है।") },
    { k: "try", q: L2("I am not afraid to try new things on the laptop.", "लैपटॉप पर नई चीज़ आज़माने से मुझे डर नहीं लगता।") },
  ];
  const FACES = [[1, "😟", L2("Not yet", "अभी नहीं"), ["nahi", "नहीं", "no", "not yet"]], [2, "😐", L2("A little", "थोड़ा"), ["thoda", "थोड़ा", "little"]], [3, "😀", L2("Yes!", "हाँ!"), ["haan", "हाँ", "हां", "yes"]]];
  /** Which survey is due now ("start" is asked on the first day). */
  P.surveyDue = function (sum) {
    if (!sum || !sum.ok || !sum.created_at) return null;
    const age = (Date.now() - new Date(sum.created_at).getTime()) / 864e5, done = sum.surveys || [];
    if (age >= 56 && !done.includes("week8")) return "week8";
    if (age >= 28 && age < 56 && !done.includes("week4")) return "week4";
    if (age < 21 && !done.includes("start")) return "start"; // children who began before the survey existed
    return null;
  };
  P.screens.survey = function (announce, params) {
    const wave = params.wave || "start", i = params.i || 0, answers = params.answers || {}, q = QS[i];
    const then = params.then || ["home", {}];
    if (!q) {
      P.api.save_survey(S.student.id, wave, answers);
      P.clap();
      return P.say(L2("Thank you for telling me!", "मुझे बताने के लिए धन्यवाद!")).then(() => P.go(then[0], then[1]));
    }
    app().innerHTML = `<div class="survey-card">
      <div class="survey-top"><span class="survey-n">${esc(tx(L2(`Question ${i + 1} of ${QS.length}`, `सवाल ${i + 1} / ${QS.length}`)))}</span>
        <div class="dots" aria-hidden="true">${QS.map((_, k) => `<i class="${k < i ? "done" : k === i ? "on" : ""}"></i>`).join("")}</div>
        <button class="btn ghost small" id="svLater">${esc(tx(L2("Later", "बाद में")))}</button></div>
      <p class="muted survey-hint">${esc(tx(L2("Tell me how you feel. There is no wrong answer.", "बताओ तुम्हें कैसा लगता है। कोई जवाब गलत नहीं है।")))}</p>
      <p class="say-big">${esc(tx(q.q))}</p>
      <div class="faces big-faces">${FACES.map(([v, f, l]) => `<button data-v="${v}"><span>${f}</span><small>${esc(tx(l))}</small></button>`).join("")}</div></div>`;
    P.$("#svLater").onclick = () => { P.sound("tap"); P.stopTalking(); P.go(then[0], then[1]); };
    const pick = (v) => { P.sound("pop"); P.go("survey", { wave, i: i + 1, answers: Object.assign({}, answers, { [q.k]: v }), then }); };
    app().querySelectorAll("[data-v]").forEach((b) => b.onclick = () => pick(+b.dataset.v));
    const opts = FACES.map(([v, , l, words]) => ({ id: String(v), words: [l.en, l.hi, ...words] }));
    S.hook = async (t) => { const id = P.matchOption(t, opts); if (id) { pick(+id); return true; } return false; };
    S.expect = opts.flatMap((o) => o.words);
    if (announce) P.say(L2(`${q.q.en} Tap a face: not yet, a little, or yes.`, `${q.q.hi} एक चेहरा दबाओ: अभी नहीं, थोड़ा, या हाँ।`)).then(() => S.screen === "survey" && P.converse(7));
  };

  /* ---------------------------------------------------------------- the first day (Day-1 script) */
  const DAY1 = 7; // scenes: welcome, survey, touchpad, click, type name, save, goodbye
  P.screens.firstday = function (announce, params) {
    const sc = params.scene || 0, s = S.student;
    if (!s) return P.go("profiles");
    const bar = `<div class="day1-bar"><span>☀️ ${esc(tx(L2("My first day", "मेरा पहला दिन")))}</span><div class="track"><i style="width:${Math.round((100 * sc) / (DAY1 - 1))}%"></i></div>${sc < DAY1 - 1 ? `<button class="btn ghost small" id="day1Skip" style="min-height:32px;padding:2px 10px;font-size:13px">⏭️ ${esc(tx(L2("Skip", "छोड़ो")))}</button>` : ""}</div>`;
    const next = () => P.go("firstday", { scene: sc + 1 });
    const stage = (inner) => {
      app().innerHTML = `${bar}<div class="stage day1">${inner}</div>`;
      const sk = P.$("#day1Skip");
      if (sk) sk.onclick = () => { P.stopTalking(); next(); };
      return P.$(".day1");
    };
    P.setChips([{ icon: "➡️", label: L2("Next", "आगे"), cmd: "next" }]);

    if (sc === 0) { // Scene 1: welcome, by name, and the safe promise
      const box = stage(`<div class="didi-hello"><div class="didi-big" aria-hidden="true">👩🏽‍🏫</div>
        <h1>${esc(tx(L2(`Namaste, ${s.name}!`, `नमस्ते, ${s.name}!`)))}</h1>
        <p class="lead">${esc(tx(L2(`I am ${DIDI.en}. From today we will learn the computer together.`, `मैं हूँ ${DIDI.hi}। आज से हम दोनों साथ में कंप्यूटर सीखेंगे।`)))}</p>
        <div class="promise">🛡️ ${esc(tx(L2("Whatever you press, the laptop will not break. Don't worry at all.", "तुम कुछ भी दबाओ, लैपटॉप खराब नहीं होगा। बिल्कुल बेफ़िक्र रहो।")))}</div>
        <button class="btn big pulse" id="go" data-next data-yes>▶ ${esc(tx(L2("Let's start", "चलो शुरू करें")))}</button></div>`);
      P.$("#go").onclick = next;
      P.helpLadder({ body: box, lessonId: "day1", step: 0, nudge: L2("You can just speak, typing is not needed. Say: start.", "तुम बस बोल सकते हो, टाइप करना ज़रूरी नहीं है। बोलो: शुरू करो।") });
      S.pendingYes = next; S.expect = ["shuru", "शुरू", "start", "haan", "हाँ", "chalo", "चलो"];
      S.hook = async (t) => { if (/shuru|शुरू|start|chalo|चलो|haan|हाँ|हां|yes/i.test(t)) { next(); return true; } return false; };
      if (announce) P.say(L2(`Namaste ${s.name}! I am ${DIDI.en}. From today, we will learn the computer together. ${s.name}, what a lovely name! First thing: whatever you press, the laptop will not break. Don't worry at all.`,
        `नमस्ते ${s.name}! मैं हूँ ${DIDI.hi}। आज से हम दोनों साथ में कंप्यूटर सीखेंगे। वाह ${s.name}, बहुत अच्छा नाम है! पहली बात: तुम कुछ भी दबाओ, लैपटॉप खराब नहीं होगा। बिल्कुल बेफ़िक्र रहो।`)).then(() => S.screen === "firstday" && P.converse(6));
      return;
    }
    if (sc === 1) { // three quick faces, so we can see confidence grow (concept note: before-and-after survey)
      return P.go("survey", { wave: "start", then: ["firstday", { scene: 2 }] });
    }
    if (sc === 2) { // Scene 2: meet the laptop, move the arrow with the touchpad
      const box = stage(`<div class="pic">${P.pic("laptop", { highlight: "touchpad" })}</div>
        <p class="say-big">${esc(tx(L2("Put one finger on the touchpad and move it gently.", "टचपैड पर एक उंगली रखो और हल्के से घुमाओ।")))}</p>
        <div class="move-meter"><i id="mv"></i></div><div class="finger-demo hidden" id="demo">👆</div>`);
      let dist = 0, lx = null, ly = null, won = false;
      const win = () => { if (won) return; won = true; document.removeEventListener("mousemove", mv); P.clap();
        P.say(L2("Shabaash! You did your first task.", "शाबाश! तुमने अपना पहला काम कर लिया।")).then(next); };
      const mv = (e) => { if (lx != null) dist += Math.abs(e.clientX - lx) + Math.abs(e.clientY - ly); lx = e.clientX; ly = e.clientY;
        const m = P.$("#mv"); if (m) m.style.width = Math.min(100, dist / 12) + "%"; if (dist > 1200) win(); };
      document.addEventListener("mousemove", mv);
      P.helpLadder({ body: box, lessonId: "day1", step: 2, target: () => box.querySelector(".hot"), onHint: () => P.$("#demo").classList.remove("hidden"),
        together: () => { P.$("#demo").classList.remove("hidden"); P.say(L2("Watch my finger. Now you: slide one finger on the touchpad.", "मेरी उंगली देखो। अब तुम: टचपैड पर एक उंगली सरकाओ।")); },
        say: { simple: L2("The touchpad is the flat square below the keys. Slide one finger on it.", "टचपैड बटनों के नीचे वाला चिकना चौकोर है। उस पर एक उंगली सरकाओ।") } });
      if (announce) P.say(L2("Let us get to know the laptop. Do you see the screen? This is the laptop's face. Below it is the keyboard, and this is the touchpad. It is your finger's mouse. Put one finger on the touchpad and move it gently. A small arrow will move on the screen.",
        "चलो, लैपटॉप को जान लेते हैं। स्क्रीन दिख रही है? यह है लैपटॉप का चेहरा। नीचे कीबोर्ड है, और यह टचपैड, यह तुम्हारी उंगली का माउस है। अब टचपैड पर एक उंगली रखो और हल्के से घुमाओ। स्क्रीन पर एक छोटा तीर चलता दिखेगा।"));
      return;
    }
    if (sc === 3) { // Scene 3: click the big button -> a page opens
      const box = stage(`<p class="say-big">${esc(tx(L2("Take the arrow to the big button and press the touchpad once.", "तीर को बड़े बटन पर ले जाओ और टचपैड को एक बार दबाओ।")))}</p>
        <div class="center" style="margin:40px 0"><button class="btn huge" id="startBtn" data-target>▶ ${esc(tx(L2("Start", "शुरू करें")))}</button></div>`);
      P.$("#startBtn").onclick = () => { P.sound("ok"); P.clap(); P.say(L2("See? You opened a page.", "देखा? तुमने एक पेज खोल लिया।")).then(next); };
      P.helpLadder({ body: box, lessonId: "day1", step: 3, target: () => P.$("#startBtn"),
        together: () => { P.$("#startBtn").classList.add("help-glow"); P.say(L2("Move the arrow onto the glowing button. Now press the touchpad once.", "तीर को चमकते बटन पर रखो। अब टचपैड को एक बार दबाओ।")); },
        say: { simple: L2("The big blue button says Start. Put the arrow on it and press once.", "बड़े नीले बटन पर शुरू करें लिखा है। तीर उस पर रखो और एक बार दबाओ।") } });
      if (announce) P.say(L2("Now take the arrow to the big button that says Start, and press the touchpad once.", "अब तीर को उस बड़े बटन पर ले जाओ जिस पर 'शुरू करें' लिखा है, और टचपैड को एक बार दबाओ।"));
      return;
    }
    if (sc === 4 || sc === 5) { // Scenes 4-5: a simple page: type your name, then Save
      const saving = sc === 5;
      const box = stage(`<div class="notepad"><div class="np-bar"><button class="np-save ${saving ? "glowing" : ""}" id="npSave" ${saving ? "data-target" : "disabled"}>💾 ${esc(tx(L2("Save", "सेव")))}</button><span class="np-title">${esc(tx(L2("My page", "मेरा पेज")))}</span></div>
        <input class="np-text" id="npText" autocomplete="off" spellcheck="false" ${saving ? "readonly" : ""} value="${saving ? esc(s.name) : ""}" aria-label="${esc(tx(L2("Your name", "तुम्हारा नाम")))}"></div>
        ${saving ? "" : `<p class="lead center">${esc(tx(L2("Type:", "टाइप करो:")))} <b class="np-goal">${esc(s.name)}</b></p>${P.kbd()}`}`);
      if (!saving) {
        const inp = P.$("#npText"), want = s.name;
        const paint = () => {
          const v = inp.value, ok = want.toLowerCase().startsWith(v.toLowerCase());
          P.kbdNext(box, ok ? want[v.length] || "\n" : null, !ok);
          if (ok && v.length >= want.length) {
            inp.blur(); P.kbdNext(box, null); P.clap(); P.award("first_words");
            P.say(L2("Wow! Look, your name is on the screen. You did this yourself!", "वाह! यह देखो, स्क्रीन पर तुम्हारा नाम लिखा है। यह तुमने खुद किया!")).then(next);
            inp.removeEventListener("input", paint);
          }
        };
        inp.addEventListener("input", paint); paint(); setTimeout(() => inp.focus(), 80);
        P.helpLadder({ body: box, lessonId: "day1", step: 4, target: () => box.querySelector(".kb-key.next"),
          together: () => { const k = box.querySelector(".kb-key.next"); P.say(L2(`Find the glowing key: ${k ? k.textContent : ""}. Press it once.`, `चमकता बटन ढूँढो: ${k ? k.textContent : ""}। उसे एक बार दबाओ।`)); },
          say: { simple: L2("Look at the glowing key on the picture. Find the same key on your keyboard.", "तस्वीर में चमकता बटन देखो। वही बटन अपने कीबोर्ड पर ढूँढो।") } });
        if (announce) P.say(L2("Now let us write your name on it. Find the letters of your name on the keyboard. Start with the first letter, slowly. There is no hurry.", "अब इसमें तुम्हारा नाम लिखेंगे। कीबोर्ड पर अपने नाम के अक्षर ढूँढो। पहले अक्षर से शुरू करो, आराम से। जल्दी नहीं है।"));
      } else {
        P.$("#npSave").onclick = async () => {
          await P.api.save_note(s.id, "Mera Naam", s.name);
          P.clap(); P.say(L2("Done! Your first page will always be here.", "हो गया! अब तुम्हारा पहला पेज हमेशा यहाँ रहेगा।")).then(next);
        };
        P.helpLadder({ body: box, lessonId: "day1", step: 5, target: () => P.$("#npSave"),
          together: () => P.say(L2("The Save button is at the top left, with a small disk. Put the arrow on it and press.", "सेव बटन ऊपर बाईं तरफ़ है, छोटी डिस्क वाला। तीर उस पर रखो और दबाओ।")),
          say: { simple: L2("Top left. The button with the disk picture.", "ऊपर बाईं ओर। डिस्क वाली तस्वीर का बटन।") } });
        if (announce) P.say(L2("Let us keep this page safe, so we can find it tomorrow too. Press Save at the top left.", "अब इस पेज को संभाल कर रखते हैं, ताकि कल भी मिले। ऊपर बाईं तरफ़ 'सेव' दबाओ।"));
      }
      return;
    }
    // Scene 6: goodbye, with a progress bar and a goal for tomorrow
    const goal = L2("Complete your first Live Task on the laptop.", "लैपटॉप पर अपना पहला लाइव टास्क पूरा करो।");
    P.api.record(s.id, "day1:tour", true, 3, { source: "day1" }).catch(() => {});
    P.api.close_day(s.id, 0, tx(goal)).catch(() => {});
    stage(`<div class="center"><div class="didi-big" aria-hidden="true">🌙</div><h1>${esc(tx(L2("What a great first day!", "कितना अच्छा पहला दिन!")))}</h1>
      <ul class="won-list">${[L2("Used the laptop", "लैपटॉप चलाया"), L2("Clicked", "क्लिक किया"), L2("Typed your name", "नाम लिखा"), L2("Saved it", "सेव किया")].map((x, i) => `<li style="--i:${i}">✅ ${esc(tx(x))}</li>`).join("")}</ul>
      <div class="card goal-card">🎯 <b>${esc(tx(L2("Next Day 1 step", "पहला दिन: अगला कदम")))}:</b> ${esc(tx(goal))}</div>
      <div class="row" style="justify-content:center;margin-top:20px"><button class="btn big" id="more" data-next>🎯 ${esc(tx(L2("Go to Live Task", "लाइव टास्क पर चलो")))}</button>
      <button class="btn ghost" id="bye">🏠 ${esc(tx(L2("Home", "होम")))}</button></div></div>`);
    P.clap();
    const fresh = !Object.values(S.progress || {}).some((p) => p.status === "done");
    P.$("#more").onclick = () => P.go(s.experience === "little" && fresh ? "placement" : "livetasks");
    P.$("#bye").onclick = () => P.go("home");
    if (announce) P.say(L2(`Today you used the laptop, clicked, typed your name and even saved it. Very good! Tomorrow we will learn a few more keys. See you tomorrow, ${s.name}!`,
      `आज तुमने लैपटॉप चलाया, क्लिक किया, नाम लिखा और सेव भी किया। बहुत अच्छा! कल हम कुछ और नए अक्षर सीखेंगे। कल मिलते हैं, ${s.name}!`));
  };

  /* ---------------------------------------------------------------- warm-up: 2-4 minutes, from games already learnt */
  function gameSteps(onlyDone) {
    const prog = S.progress || {}, out = [], seen = new Set();
    for (const l of P.allLessons()) {
      const done = prog[l.id] && prog[l.id].status === "done";
      if (onlyDone === "all" ? false : onlyDone ? !done : !P.lessonOpen(l.id)) continue;
      l.steps.forEach((st, i) => { if (st.kind === "game" && P.games[st.game] && !seen.has(l.id + st.game)) { seen.add(l.id + st.game); out.push({ lesson: l, step: st, i }); } });
    }
    return out;
  }
  const dayNo = () => Math.floor((Date.now() - new Date().getTimezoneOffset() * 6e4) / 864e5); // changes at local midnight
  const hash = (t) => { let h = 7; for (const c of String(t)) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };
  const ageDays = (iso) => Math.floor((Date.now() - new Date(iso).getTime()) / 864e5);
  /** What the child finished and when, and where they made mistakes (from the learner summary). */
  function history(sum) {
    const lastDone = {}, mistakes = {};
    for (const a of (sum && sum.attempts) || []) {
      if (a.passed && !(a.lesson_id in lastDone)) lastDone[a.lesson_id] = a.created_at;
      try { const d = JSON.parse(a.detail || "{}"); if (d.placed) continue; mistakes[a.lesson_id] = Math.max(mistakes[a.lesson_id] || 0, d.mistakes || 0); } catch (e) {}
    }
    return { lastDone, mistakes };
  }
  /** Spaced practice: a game from a lesson finished 1, 3, 7 or 14 days ago; else one with mistakes. A different one each day. */
  function pickWarmup(sum) {
    const games = gameSteps(true); if (!games.length) return null;
    const { lastDone, mistakes } = history(sum), seed = dayNo() + hash(S.student && S.student.id);
    const rich = (g) => (g.step.game === "balloons" ? 1 : 0); // balloons only when nothing richer is learnt
    const due = games.filter((g) => lastDone[g.lesson.id] && [1, 3, 7, 14].includes(ageDays(lastDone[g.lesson.id])));
    if (due.length) return due.slice().sort((a, b) => rich(a) - rich(b))[seed % due.length];
    const ranked = games.slice().sort((a, b) => rich(a) - rich(b) || (mistakes[b.lesson.id] || 0) - (mistakes[a.lesson.id] || 0));
    return ranked[seed % Math.min(ranked.length, 4)];
  }
  /** Recall round: questions from finished lessons, due ones and ones with mistakes first; new ones each day. */
  function recallQs(sum, n) {
    const prog = S.progress || {}, { lastDone, mistakes } = history(sum), pool = [];
    for (const l of P.myLessons()) { // the child's class computer lessons too
      if (!(prog[l.id] && prog[l.id].status === "done")) continue;
      l.steps.forEach((st, i) => { if (st.kind === "quiz" && (st.options || st.hotspots)) pool.push({ lesson: l, step: st, i }); });
    }
    const d = dayNo(), score = (q) => {
      const age = lastDone[q.lesson.id] ? ageDays(lastDone[q.lesson.id]) : 99;
      return ([1, 3, 7, 14].includes(age) ? 0 : 2) - Math.min(2, mistakes[q.lesson.id] || 0) + ((hash(q.lesson.id + q.i) + d) % 97) / 97;
    };
    const out = [], used = new Set();
    for (const q of pool.sort((a, b) => score(a) - score(b))) { if (used.has(q.lesson.id)) continue; used.add(q.lesson.id); out.push(q); if (out.length >= n) break; }
    return out;
  }
  /** Typing round: a real-life sentence for the child's class, a new one each day. */
  function typingLines() {
    const s = S.student, who = s.name.replace(/^./, (c) => c.toUpperCase()), cls = parseInt(s.cls, 10) || 6;
    const easy = ["I go to school every day.", "My school bag is blue.", "I like to read books.", "The sun is very hot today.", "I help my mother at home.",
      "We play cricket after school.", "I can type on a laptop.", "My friend sits next to me.", "I drink milk in the morning.", "The cat is under the table."];
    const mid = ["I am learning computer and English skills.", "Practice makes us confident every day.", "Please save the file before you close it.",
      "I made a folder for my homework.", "The internet helps us find answers.", "Never share your password with anyone.", "I can open Paint and draw a tree.",
      "Wi-Fi connects the laptop to the internet.", "A good email starts with a greeting.", "My teacher checked my work today."];
    const pro = ["Could you please help me with this task?", "I would like to apply for this course.", "Please find my resume attached to this email.",
      "I will complete the work before Friday.", "Thank you for your time and guidance.", "Strong passwords use letters, numbers and symbols.",
      "I searched online and checked two websites.", "May I know the last date to submit the form?", "I am confident about using a computer.", "Fake messages often ask you to hurry."];
    const bank = cls <= 6 ? easy.concat(mid.slice(0, 4)) : cls <= 8 ? mid.concat(easy.slice(0, 3)) : pro.concat(mid.slice(3));
    const i = (dayNo() + hash(s.id)) % bank.length;
    return [`My name is ${who}.`, bank[i]];
  }
  P.warmupDue = () => !(S.summary || {}).warmup_done && gameSteps(true).length > 0;

  /* Warm-up, about 3 minutes, a new mix every day: 1) remember (questions from earlier lessons), 2) hands (a game, a little
     harder each streak day), 3) typing a real-life sentence once typing is learnt. Then straight on to the day's lesson. */
  P.screens.warmup = function (announce) {
    const s = S.student; if (!s) return P.go("profiles");
    const sum = S.summary || {}, prog = S.progress || {};
    const typingOk = P.allLessons().some((l) => l.steps.some((st) => st.kind === "typing") && prog[l.id] && prog[l.id].status === "done");
    const pick = pickWarmup(sum), qs = P.quizStep ? recallQs(sum, (sum.streak || 0) >= 3 ? 3 : 2) : [];
    const nextId = (S.params && S.params.thenLesson) || P.nextLessonId(), nl = P.findLesson(nextId);
    const rounds = [];
    if (qs.length) rounds.push({ k: "recall", icon: "🧠", t: L2("Remember", "याद करो") });
    rounds.push({ k: "game", icon: "🎮", t: L2("Hands", "हाथ चलाओ") });
    if (typingOk) rounds.push({ k: "type", icon: "⌨️", t: L2("Type", "टाइप करो") });
    const LIMIT = 60 * (rounds.length + 1);
    app().innerHTML = `<div class="play-top"><button class="back" data-back>← ${esc(P.L("home"))}</button><h1>🔥 ${esc(tx(L2("Warm-up", "वार्म-अप")))}</h1>
      <div class="wu-rounds" id="wuR" ${rounds.length < 2 ? "hidden" : ""}></div><div class="timer" id="tm"></div></div>
      <div class="stage"><p class="say-big" id="sayBig"></p><div id="body"></div></div>`;
    P.$("[data-back]").onclick = () => P.go("home");
    const body = P.$("#body"), t0 = Date.now(), alive = () => document.body.contains(body);
    let over = false, r = -1, right = 0, asked = 0;
    const dots = () => { P.$("#wuR").innerHTML = rounds.map((x, k) => `<span class="${k < r ? "done" : k === r ? "now" : ""}">${k < r ? "✓" : x.icon} ${esc(tx(x.t))}</span>`).join(""); };
    const finish = () => {
      if (over || !alive()) return; over = true; clearInterval(tick); r = rounds.length; dots();
      const secs = Math.round((Date.now() - t0) / 1000), game = pick ? pick.step.game : "balloons";
      P.api.start_warmup(s.id, game);
      P.api.log_skill(s.id, "game:" + game, "seconds", secs, pick ? pick.lesson.id : null);
      if (asked) P.api.log_skill(s.id, "recall", "right", right, null);
      P.clap(); P.$("#sayBig").textContent = "";
      body.innerHTML = `<div class="center"><h2>🔥 ${esc(tx(L2("Warm-up done!", "वार्म-अप पूरा!")))}</h2>
        ${asked ? `<p class="lead">🧠 ${esc(tx(L2(`You remembered ${right} of ${asked}`, `${asked} में से ${right} याद रहे`)))}</p>` : ""}
        ${nl ? `<button class="btn big pulse" id="toLesson" data-next>${nl.icon} ${esc(tx(L2("Now something new:", "अब कुछ नया:")))} ${esc(tx(nl.title))} →</button>` : ""}
        <button class="btn ghost" id="toHome">🏠 ${esc(P.L("home"))}</button></div>`;
      if (nl) P.$("#toLesson").onclick = () => { S.run = null; P.go("lesson", { id: nextId }); };
      P.$("#toHome").onclick = () => P.go("home");
      P.api.learner_summary(s.id).then((x) => { S.summary = x; P.checkBadges(x); });
      const mem = asked && right === asked ? L2(" You remembered everything!", " तुम्हें सब याद था!") : asked ? L2(" We will practise the rest again.", " बाकी हम फिर से दोहराएँगे।") : L2("", "");
      P.say(L2(`Warm-up done!${mem.en} Now let us learn something new.`, `वार्म-अप हो गया!${mem.hi} अब कुछ नया सीखते हैं।`));
    };
    const tick = setInterval(() => {
      if (!alive()) return clearInterval(tick);
      const left = Math.max(0, LIMIT - Math.round((Date.now() - t0) / 1000)), tm = P.$("#tm");
      if (tm) tm.textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
      if (!left) finish();
    }, 1000);
    const next = () => { if (over || !alive()) return; r++; dots(); if (r >= rounds.length) return finish(); ({ recall, game, type })[rounds[r].k](); };
    function recall(q = 0) {
      if (q >= qs.length) return next();
      const item = qs[q], run = { mistakes: 0 }, step = item.step;
      asked++; P.$("#sayBig").textContent = tx(step.say || L2("Do you remember?", "याद है?"));
      let done = false;
      P.quizStep(body, step, { lesson: item.lesson, run, idx: q, announce: false,
        unlock: () => { if (done) return; done = true; if (!run.mistakes) right++; setTimeout(() => !over && alive() && recall(q + 1), 1400); } });
      const intro = q === 0 ? L2(`Warm-up time, ${s.name}! Round one: do you remember this?`, `वार्म-अप का समय, ${s.name}! पहला राउंड: क्या तुम्हें यह याद है?`) : null;
      if (step.say) P.say(intro && P.joinLines ? P.joinLines(intro, step.say) : step.say).then(() => S.hook && !over && alive() && P.converse && P.converse(7));
    }
    function game() {
      const base = pick ? pick.step : { kind: "game", game: "balloons", count: 8, say: L2("Pop the balloons!", "गुब्बारे फोड़ो!") };
      // A little more each streak day; the number she says ("Open 6 gifts") must change with it.
      const count = base.count + Math.min(6, sum.streak || 0);
      const said = (m) => m && { en: (m.en || "").replace(/\d+/, count), hi: (m.hi || "").replace(/\d+/, count) };
      const st = typeof base.count === "number" ? Object.assign({}, base, { count, say: said(base.say), simple: said(base.simple) }) : base;
      P.$("#sayBig").textContent = tx(st.say || L2("Let's play!", "चलो खेलते हैं!"));
      body.innerHTML = "";
      P.games[st.game](body, st, () => { P.confetti(); setTimeout(next, 900); });
      P.helpLadder({ body, lessonId: "warmup", step: 1, say: st, together: () => P.say(st.simple || st.say) });
      P.say(L2(`Now your hands. ${tx(st.say) || ""}`, `अब हाथ चलाओ। ${tx(st.say) || ""}`));
    }
    function type() {
      const run = { detail: {}, mistakes: 0 };
      const step = { kind: "typing", lines: typingLines(), say: L2("Last round: type these lines. Your name first!", "आख़िरी राउंड: ये लाइनें टाइप करो। पहले अपना नाम!") };
      P.$("#sayBig").textContent = tx(step.say); body.innerHTML = "";
      P.typingStep(body, step, { run, announce: true, lesson: { id: "warmup" }, idx: 2, unlock: () => setTimeout(next, 600) });
    }
    next(); // each round speaks its own instructions, so nothing waits for Didi to finish talking
  };

  /* ---------------------------------------------------------------- playground: every game you have opened */
  const GROUP = { balloons: "mouse", gifts: "mouse", drag: "mouse", rightclick: "mouse", scroll: "mouse", hover: "mouse", keyfind: "keys", specialkeys: "keys", match: "think", sort: "think", order: "think" };
  const GNAME = { mouse: L2("Mouse games", "माउस के खेल"), keys: L2("Keyboard games", "कीबोर्ड के खेल"), think: L2("Thinking games", "सोचने वाले खेल") };
  const GAME = { balloons: L2("Balloons", "गुब्बारे"), gifts: L2("Gifts", "गिफ़्ट"), drag: L2("Drag", "ड्रैग"), rightclick: L2("Right-click", "राइट-क्लिक"),
    scroll: L2("Scroll", "स्क्रॉल"), hover: L2("Hover", "होवर"), keyfind: L2("Find the key", "बटन ढूँढो"), specialkeys: L2("Special keys", "खास बटन"),
    match: L2("Match", "जोड़ी मिलाओ"), sort: L2("Sort", "छाँटो"), order: L2("In order", "सही क्रम"),
    build: L2("Build sentences", "वाक्य बनाओ") };
  P.gameName = (k) => GAME[k] || L2(k, k);
  const bestKey = (k) => `pragati.best.${S.student.id}.${k}`;
  /** Games are the reward: they open each day after today's main learning or Live Task. */
  P.gamesOpen = () => {
    const plan = S.summary && P.buildDailyTarget ? P.buildDailyTarget() : null;
    return !!plan && plan.steps.every((x) => x.done); // the whole day, 10 minutes of typing included
  };
  P.screens.games = function (announce, params) {
    const s = S.student; if (!s) return P.go("profiles");
    const stageOk = params && params.stage && (() => {
      const lv = P.findLevel && P.findLevel(params.stage);
      const p = S.progress || {};
      return !!(lv && lv.lessons.every((l) => p[l.id] && p[l.id].status === "done"));
    })();
    if (!P.gamesOpen() && !stageOk) {
      app().innerHTML = `<div class="stage center"><p class="say-big">🔒🎮</p>
        <h1>${esc(tx(L2("Games open after today's lesson", "आज का पाठ पूरा करो, फिर खेल खुलेंगे")))}</h1>
        <p class="muted">${esc(tx(L2("Learn one new thing first. Then all the games are yours for the rest of the day.", "पहले एक नई चीज़ सीखो। फिर पूरे दिन सारे खेल तुम्हारे।")))}</p>
        <div class="row center"><button class="btn big pulse" id="toLesson">▶ ${esc(tx(L2("Today's lesson", "आज का पाठ")))}</button>
        <button class="btn ghost" id="toHome">🏠 ${esc(tx(L2("Home", "होम")))}</button></div></div>`;
      P.$("#toLesson").onclick = () => { S.run = null; P.go("lesson", { id: P.nextLessonId() }); };
      P.$("#toHome").onclick = () => P.go("home");
      // A lesson finished a moment ago may not be counted yet: look once more, and open the games if it is.
      P.refreshStats().then(() => { if (P.gamesOpen() && S.screen === "games") P.go("games", params); else if (announce) P.say(L2("Games open after today's lesson. Let's learn one new thing first!", "खेल आज का पाठ पूरा करने के बाद खुलेंगे। चलो, पहले एक नई चीज़ सीखते हैं!")); });
      return;
    }
    const all = gameSteps("all"); // every game is open for every child
    const playsKey = `pragati.plays.${s.id}`, plays = (() => { try { return JSON.parse(localStorage.getItem(playsKey) || "{}"); } catch (e) { return {}; } })();
    if (params && params.play != null) {
      const g = typeof params.play === "string" && isNaN(params.play) ? all.find((x) => x.game === params.play) : all[params.play];
      if (!g) return P.go("games");
      app().innerHTML = `<div class="play-top"><button class="back" data-back>← ${esc(tx(L2("All games", "सारे खेल")))}</button><h1>${g.lesson.icon} ${esc(tx(g.lesson.title))}</h1><div class="timer" id="tm">0:00</div></div>
        <div class="stage"><p class="say-big">${esc(tx(g.step.say || L2("Let's play!", "चलो खेलते हैं!")))}</p><div id="body"></div></div>`;
      P.$("[data-back]").onclick = () => P.go("games");
      const body = P.$("#body"), t0 = Date.now(), k = bestKey(g.lesson.id + "." + g.step.game);
      const tick = setInterval(() => { if (!document.body.contains(body)) return clearInterval(tick); const t = Math.round((Date.now() - t0) / 1000); const tm = P.$("#tm"); if (tm) tm.textContent = `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; }, 1000);
      P.games[g.step.game](body, g.step, (res) => {
        clearInterval(tick);
        const secs = Math.round((Date.now() - t0) / 1000), best = +localStorage.getItem(k) || 0, record = !best || secs < best;
        if (record) localStorage.setItem(k, secs);
        plays[g.lesson.id + "." + g.step.game] = (plays[g.lesson.id + "." + g.step.game] || 0) + 1; localStorage.setItem(playsKey, JSON.stringify(plays));
        P.api.log_skill(s.id, "game:" + g.step.game, "seconds", secs, g.lesson.id);
        P.clap();
        body.innerHTML = `<div class="center"><h2>${record ? "🏆 " + esc(tx(L2("New personal best!", "नया अपना रिकॉर्ड!"))) : "🎉 " + esc(tx(L2("Well played!", "बढ़िया खेले!")))}</h2>
          <p class="lead">⏱️ ${secs} ${esc(tx(L2("seconds", "सेकंड")))}${best && !record ? ` · ${esc(tx(L2("your best", "तुम्हारा रिकॉर्ड")))} ${best}` : ""}</p>
          <div class="row" style="justify-content:center"><button class="btn big" id="again" data-next>🔁 ${esc(tx(L2("Play again", "फिर से खेलो")))}</button><button class="btn ghost" id="back2">🎈 ${esc(tx(L2("Other games", "दूसरे खेल")))}</button></div></div>`;
        P.$("#again").onclick = () => P.go("games", { play: params.play });
        P.$("#back2").onclick = () => P.go("games");
        P.say(record ? L2(`New record! ${secs} seconds. Can you beat it?`, `नया रिकॉर्ड! ${secs} सेकंड। क्या तुम इसे तोड़ सकते हो?`) : L2("Well played! Try once more to beat your best.", "बढ़िया खेले! अपना रिकॉर्ड तोड़ने के लिए एक बार और खेलो।"));
      });
      if (announce && g.step.say) P.say(g.step.say);
      return;
    }
    const groups = {}, prog = S.progress || {};
    all.forEach((g, i) => (groups[GROUP[g.step.game] || "think"] = groups[GROUP[g.step.game] || "think"] || []).push([g, i]));
    const key = (g) => g.lesson.id + "." + g.step.game;
    // Today's challenge: the same game for the whole day, one the child has played least.
    const dayN = Math.floor(Date.now() / 864e5), least = all.map((g, i) => [plays[key(g)] || 0, (i * 7 + dayN) % all.length, i]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const ch = least.length ? least[0][2] : -1, played = Object.values(plays).reduce((a, b) => a + b, 0);
    const records = all.filter((g) => +localStorage.getItem(bestKey(key(g)))).length;
    const ICON = { mouse: "🖱️", keys: "⌨️", think: "🧠" };
    app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button>
      <div class="play-hero"><div><h1 style="margin:0">🎈 ${esc(tx(L2("Playground", "खेल का मैदान")))}</h1>
        <p class="lead" style="margin:4px 0 0">${esc(tx(L2("Every game is open. Beat your own best time!", "सारे खेल खुले हैं। अपना ही रिकॉर्ड तोड़ो!")))}</p></div>
        <div class="play-stats"><div><b>${played}</b><span>${esc(tx(L2("games played", "खेल खेले")))}</span></div><div><b>${records}/${all.length}</b><span>${esc(tx(L2("records set", "रिकॉर्ड बने")))}</span></div></div></div>
      ${ch >= 0 ? `<button class="challenge" data-g="${ch}"><span class="ic">${all[ch].lesson.icon}</span><span class="tx"><span class="k">⭐ ${esc(tx(L2("Today's challenge", "आज की चुनौती")))}</span>
        <span class="t">${esc(tx(all[ch].lesson.title))}</span></span><span class="go">▶ ${esc(tx(L2("Play", "खेलो")))}</span></button>` : ""}
      <div class="row play-tabs" role="tablist"><button class="chip on" data-f="">${esc(tx(L2("All", "सब")))}</button>${Object.keys(GNAME).filter((k) => groups[k]).map((k) => `<button class="chip" data-f="${k}">${ICON[k]} ${esc(tx(GNAME[k]))}</button>`).join("")}</div>
      ${Object.keys(GNAME).filter((k) => groups[k]).map((k) => `<section data-grp="${k}"><h2 class="sec">${ICON[k]} ${esc(tx(GNAME[k]))}</h2><div class="grid g3">${groups[k].map(([g, i], n) => {
        const best = +localStorage.getItem(bestKey(key(g))) || 0, times = plays[key(g)] || 0, learnt = prog[g.lesson.id] && prog[g.lesson.id].status === "done";
        return `<button class="tile gtile g-${k}" data-g="${i}" style="--i:${n}"><span class="ic">${g.lesson.icon}</span><span class="t">${esc(tx(g.lesson.title))}</span>
          ${GAME[g.step.game] ? `<span class="d">🎮 ${esc(tx(GAME[g.step.game]))}</span>` : ""}
          <span class="gmeta">${best ? `<span class="tag ok">🏆 ${best}s</span>` : `<span class="tag">${esc(tx(L2("No record yet", "अभी रिकॉर्ड नहीं")))}</span>`}${times ? `<span class="tag">▶ ${times}×</span>` : ""}${learnt ? "" : `<span class="tag new">✨ ${esc(tx(L2("New", "नया")))}</span>`}</span></button>`; }).join("")}</div></section>`).join("")}`;
    P.$("[data-back]").onclick = () => P.go("home");
    app().querySelectorAll("[data-g]").forEach((b) => b.onclick = () => P.go("games", { play: +b.dataset.g }));
    app().querySelectorAll("[data-f]").forEach((b) => b.onclick = () => {
      app().querySelectorAll("[data-f]").forEach((x) => x.classList.toggle("on", x === b));
      app().querySelectorAll("[data-grp]").forEach((sec) => (sec.hidden = !!b.dataset.f && sec.dataset.grp !== b.dataset.f));
    });
    const tab = app().querySelector("[data-f]:not([data-f=''])"); if (tab) tab.onclick(); // one kind of game at a time; "All" is one tap away
    const opts = all.map((g, i) => ({ id: String(i), words: [tx(g.lesson.title).toLowerCase(), ...(GAME[g.step.game] ? [GAME[g.step.game].en.toLowerCase(), GAME[g.step.game].hi] : [])] }));
    if (ch >= 0) opts.unshift({ id: String(ch), words: ["challenge", "chunauti", "चुनौती", "aaj ki chunauti", "आज की चुनौती"] });
    S.hook = async (t) => { const id = P.matchOption(t, opts); if (id != null) { P.go("games", { play: +id }); return true; } return false; };
    S.expect = opts.flatMap((o) => o.words).slice(0, 30);
    if (announce) P.say(ch >= 0 ? L2(`This is your playground. Every game is open. Today's challenge is ${all[ch].lesson.title.en}. Tap a game, or say its name.`, `यह तुम्हारा खेल का मैदान है। सारे खेल खुले हैं। आज की चुनौती है ${all[ch].lesson.title.hi}। कोई खेल दबाओ, या उसका नाम बोलो।`)
      : L2("This is your playground. Pick any game.", "यह तुम्हारा खेल का मैदान है। कोई भी खेल चुनो।"));
  };

  /* ---------------------------------------------------------------- goodbye: today's wins, lock tomorrow's target */
  const WORDS = { L0: ["laptop", "screen", "keyboard"], L1: ["mouse", "click", "drag"], L2: ["type", "letter", "space"], L3: ["window", "close", "open"],
    L4: ["file", "folder", "save"], L5: ["paint", "calculator", "notepad"], L6: ["internet", "search", "website"], L7: ["email", "letter", "form"], L8: ["battery", "sound", "restart"] };
  const tomorrowIso = (todayStr) => {
    const base = todayStr ? new Date(todayStr + "T12:00:00Z") : new Date();
    base.setUTCDate(base.getUTCDate() + 1);
    return base.toISOString().slice(0, 10);
  };
  /** Three structured target presets for tomorrow so students can lock a clear plan. */
  P.tomorrowOptions = function () {
    const prog = S.progress || {};
    const nextCore = P.findLesson(P.nextLessonId());
    const clsLv = P.classLevel && P.classLevel();
    const nextCls = clsLv ? clsLv.lessons.find((l) => !(prog[l.id] && prog[l.id].status === "done") && !l.test) : null;
    const tasks = S.liveTasks || [];
    const cd = P.course(); const cn = (cd.days[1] || [])[0] || cd.today; const courseNext = (cn && cn.lesson) || nextCore;
    const enLv = P.findLevel && P.findLevel("L9");
    const nextEn = enLv ? enLv.lessons.find((l) => !(prog[l.id] && prog[l.id].status === "done")) : null;

    const opts = [];
    opts.push({
      id: "balanced",
      icon: "🎯",
      title: L2("Balanced Target (Recommended)", "संतुलित लक्ष्य (सुझाया गया)"),
      sub: L2("1 laptop skill + 1 hands-on practice (20 min)", "1 लैपटॉप पाठ + 1 अभ्यास (20 मिनट)"),
      items: [
        { kind: "warmup", id: "warmup", title: L2("Quick Warm-up", "छोटा वार्म-अप"), minutes: 3 },
        { kind: "lesson", id: courseNext.id, title: courseNext.title, minutes: 10 },
        { kind: "typing", id: "typing", title: L2("Typing Skills (10 min)", "टाइपिंग कौशल (10 मिनट)"), minutes: 10 },
      ],
    });
    if (clsLv && nextCls) {
      opts.push({
        id: "school",
        icon: "🎒",
        title: L2(`Class ${clsLv.cls} Syllabus Target`, `कक्षा ${clsLv.cls} सिलेबस लक्ष्य`),
        sub: L2("1 class topic + 1 skill practice (25 min)", "1 कक्षा का विषय + 1 अभ्यास (25 मिनट)"),
        items: [
          { kind: "warmup", id: "warmup", title: L2("Quick Warm-up", "छोटा वार्म-अप"), minutes: 3 },
          { kind: "lesson", id: nextCls.id, title: nextCls.title, minutes: 12 },
          { kind: "typing", id: "typing", title: L2("Typing Skills (10 min)", "टाइपिंग कौशल (10 मिनट)"), minutes: 10 },
        ],
      });
    }
    if (nextEn || (P.promptsOpen && P.promptsOpen())) {
      opts.push({
        id: "practice",
        icon: "🗣️",
        title: L2("English & AI Target", "अंग्रेज़ी और AI लक्ष्य"),
        sub: L2("English speaking or AI coach + Typing (20 min)", "अंग्रेज़ी बोलना या AI कोच + टाइपिंग (20 मिनट)"),
        items: [
          { kind: "warmup", id: "warmup", title: L2("Quick Warm-up", "छोटा वार्म-अप"), minutes: 3 },
          nextEn
            ? { kind: "lesson", id: nextEn.id, title: nextEn.title, minutes: 10 }
            : { kind: "coach", id: "coach", title: L2("AI Coach (1 unit)", "AI कोच (1 पाठ)"), minutes: 10 },
          { kind: "typing", id: "typing", title: L2("Typing Skills (10 min)", "टाइपिंग कौशल (10 मिनट)"), minutes: 10 },
        ],
      });
    }
    return opts;
  };

  /** Popup or inline picker to lock tomorrow's structured target from anywhere. */
  P.openLockTomorrow = function () {
    const s = S.student; if (!s) return;
    const sum = S.summary || {};
    const tom = tomorrowIso(sum.today);
    const opts = P.tomorrowOptions();
    const curId = (sum.tomorrow_locked && sum.tomorrow_locked.plan && sum.tomorrow_locked.plan.id) || opts[0].id;
    let chosen = opts.find((o) => o.id === curId) || opts[0];
    const ov = P.$("#overlay");
    const draw = () => {
      ov.innerHTML = `<div class="overlay" id="ovl"><div class="sheet" style="max-width:740px">
        <div class="row" style="justify-content:space-between"><h1>🔒 ${esc(tx(L2("Lock Tomorrow's Target", "कल का लक्ष्य लॉक करो")))}</h1>
        <button class="btn ghost small" id="ovClose">✖</button></div>
        <p class="lead">${esc(tx(L2(`Pick what you want to complete tomorrow. When you open ${DIDI.en} tomorrow, this target will be ready for you.`, "चुनो कि कल तुम क्या पूरा करोगे। कल ऐप खोलते ही यही लक्ष्य तुम्हारे लिए तैयार मिलेगा।")))}</p>
        <div class="lock-opts">${opts.map((o) => `<button class="tile lock-opt ${o.id === chosen.id ? "picked" : ""}" data-opt="${o.id}">
          <div class="row" style="width:100%"><span class="ic" style="font-size:30px">${o.icon}</span><div style="flex:1"><div class="t">${esc(tx(o.title))}</div><div class="d">${esc(tx(o.sub))}</div></div></div>
          <ul class="lock-items">${o.items.map((it) => `<li>• ${esc(tx(it.title))} <small>(${it.minutes} ${esc(tx(L2("min", "मि.")))})</small></li>`).join("")}</ul>
        </button>`).join("")}</div>
        <div class="row" style="justify-content:flex-end;margin-top:16px">
          <button class="btn ghost" id="ovCancel">${esc(P.L("back"))}</button>
          <button class="btn ok" id="ovLock">🔒 ${esc(tx(L2("Lock for Tomorrow", "कल के लिए लॉक करो")))}</button>
        </div></div></div>`;
      ov.querySelectorAll("[data-opt]").forEach((b) => b.onclick = () => {
        P.sound("tap");
        chosen = opts.find((o) => o.id === b.dataset.opt) || chosen;
        draw();
      });
      const close = () => (ov.innerHTML = "");
      P.$("#ovClose").onclick = close;
      P.$("#ovCancel").onclick = close;
      P.$("#ovl").onclick = (e) => { if (e.target.id === "ovl") close(); };
      P.$("#ovLock").onclick = async () => {
        const res = await P.api.lock_tomorrow_target(s.id, tom, { id: chosen.id, title: chosen.title, items: chosen.items });
        const summaryText = chosen.items.filter((x) => x.kind !== "warmup").map((x) => tx(x.title)).join(" + ");
        await P.api.close_day(s.id, sum.lessons_today || 0, summaryText).catch(() => {});
        S.summary = await P.api.learner_summary(s.id).catch(() => S.summary);
        close();
        P.clap();
        P.toast(`🔒 ${esc(tx(L2("Tomorrow's target locked!", "कल का लक्ष्य लॉक हो गया!")))}`);
        P.say(L2(`Great! Tomorrow's target is locked: ${chosen.title.en}.`, `शाबाश! कल का लक्ष्य लॉक हो गया: ${chosen.title.hi}।`), { remember: false });
        if (S.screen === "home" || S.screen === "goodbye") P.render(false);
        void res;
      };
    };
    draw();
    P.say(L2("Choose and lock your target for tomorrow.", "कल के लिए अपना लक्ष्य चुनो और लॉक करो।"), { remember: false });
  };

  P.screens.goodbye = async function (announce) {
    const s = S.student; if (!s) return P.go("profiles");
    if (!S.liveTasks && P.api.live_tasks) S.liveTasks = await P.api.live_tasks(s.id).catch(() => []);
    const sum = (S.summary = await P.api.learner_summary(s.id)) || {};
    const nl = P.findLesson(P.nextLessonId());
    const opts = P.tomorrowOptions();
    const lockedPlan = (sum.tomorrow_locked && sum.tomorrow_locked.plan) || null;
    const goal = lockedPlan && lockedPlan.items ? { en: lockedPlan.items.map((x) => x.title.en || x.title).join(" + "), hi: lockedPlan.items.map((x) => x.title.hi || x.title).join(" + ") }
      : nl ? L2(`Learn "${nl.title.en}"`, `"${nl.title.hi}" सीखना`) : L2("Play your favourite game", "अपना पसंदीदा खेल खेलो");
    const lv = nl ? nl.level.id : "L0", list = WORDS[lv] || WORDS.L0, word = list[new Date().getDate() % list.length];
    const starsToday = (sum.attempts || []).filter((a) => a.passed && String(a.created_at).slice(0, 10) === sum.today).reduce((x, a) => x + (a.stars || 0), 0);
    await P.api.close_day(s.id, sum.lessons_today || 0, tx(goal)).catch(() => {});
    app().innerHTML = `<div class="center" style="max-width:860px;margin:0 auto"><div class="didi-big" aria-hidden="true">🌙</div>
      <h1>${esc(tx(L2(`Well done today, ${s.name}!`, `आज बहुत अच्छा किया, ${s.name}!`)))}</h1>
      <div class="grid g3"><div class="card center"><div class="stars" style="font-size:40px">📘</div><h2>${sum.lessons_today || 0}</h2>${esc(tx(L2("lessons today", "आज के पाठ")))}</div>
        <div class="card center"><div class="stars" style="font-size:40px">⭐</div><h2>${starsToday}</h2>${esc(tx(L2("stars today", "आज के स्टार")))}</div>
        <div class="card center"><div class="stars" style="font-size:40px">🔥</div><h2>${sum.streak || 0}</h2>${esc(tx(L2("days in a row", "दिन लगातार")))}</div></div>
      <div class="card word-card"><small>${esc(tx(L2("Today's English word", "आज का अंग्रेज़ी शब्द")))}</small><div class="word">${esc(word)}</div>
        <button class="btn ghost" id="hear">🔊 ${esc(tx(L2("Hear it", "सुनो")))}</button>${S.caps.stt.available ? `<button class="btn" id="sayIt">🎤 ${esc(tx(L2("Say it", "बोलो")))}</button>` : ""}<p id="wordRes" class="lead"></p></div>
      <div class="card goal-card">
        <div>${lockedPlan ? "🔒" : "🎯"} <b>${esc(tx(lockedPlan ? L2("Locked for tomorrow", "कल के लिए लॉक लक्ष्य") : L2("Tomorrow's suggested target", "कल का सुझाया लक्ष्य")))}:</b> ${esc(tx(goal))}</div>
        <button class="btn small ${lockedPlan ? "ghost" : "ok"}" id="lockTom" style="margin-top:10px">🔒 ${esc(tx(lockedPlan ? L2("Change locked target", "लॉक लक्ष्य बदलो") : L2("Choose & Lock Tomorrow's Target", "कल का लक्ष्य चुनो और लॉक करो")))}</button>
      </div>
      <div class="row" style="justify-content:center;margin-top:18px"><button class="btn big" id="more">▶ ${esc(tx(L2("Learn a bit more", "थोड़ा और सीखूँ")))}</button>
      <button class="btn ghost" id="bye" data-next>👋 ${esc(tx(L2("See you tomorrow", "कल मिलते हैं")))}</button></div></div>`;
    const hear = () => window.PragyaVoice.say(word, "en");
    P.$("#hear").onclick = hear;
    P.$("#lockTom").onclick = () => P.openLockTomorrow();
    const sayBtn = P.$("#sayIt");
    if (sayBtn) sayBtn.onclick = async () => {
      const prev = S.lang; S.lang = "en";
      const r = await P.listen({ raw: true, seconds: 4, expect: [word] }); S.lang = prev;
      const ok = r && r.text && r.text.toLowerCase().includes(word);
      P.$("#wordRes").textContent = ok ? `✅ “${r.text}”` : r && r.text ? `🔁 “${r.text}”` : "";
      if (ok) { P.clap(); P.say(L2(`Perfect! You said ${word} in English.`, `बहुत बढ़िया! तुमने अंग्रेज़ी में बोला: ${word}।`)); }
      else P.say(L2(`Almost! Listen and say it again: ${word}.`, `लगभग! सुनो और फिर से बोलो: ${word}।`)).then(hear);
    };
    P.$("#more").onclick = () => P.go("home");
    P.$("#bye").onclick = () => P.go("profiles");
    P.checkBadges(sum);
    void opts;
    if (announce) P.say(L2(`Well done today, ${s.name}! Today's English word is ${word}. Lock your target for tomorrow before you leave!`,
      `आज बहुत अच्छा किया, ${s.name}! आज का अंग्रेज़ी शब्द है: ${word}। जाने से पहले कल का लक्ष्य लॉक करना मत भूलना!`)).then(() => P.$("#hear") && hear());
  };

  /* ---------------------------------------------------------------- Live Tasks page (explained clearly for students & teachers) */
  P.screens.livetasks = async function (announce) {
    const s = S.student; if (!s) return P.go("profiles");
    const list = (S.liveTasks = P.api.live_tasks ? await P.api.live_tasks(s.id).catch(() => []) : []);
    const doneCount = list.filter((m) => m.done).length;
    const isWinApp = !P.api.local && S.caps && S.caps.os === "windows" && S.caps.agent;
    app().innerHTML = `<button class="back" data-back>← ${esc(P.L("home"))}</button>
      <div class="page-h"><div><h1>🎯 ${esc(tx(L2("Live Tasks on Your Laptop", "लैपटॉप पर लाइव टास्क")))}</h1>
        <p class="lead">${esc(tx(L2(`${doneCount} of ${list.length} real-laptop tasks completed.`, `${list.length} में से ${doneCount} असली लैपटॉप काम पूरे।`)))}</p></div></div>
      <div class="card lt-how">
        <h2>👆 ${esc(tx(L2("How Live Tasks work", "लाइव टास्क कैसे काम करता है?")))}</h2>
        <div class="grid g3 lt-steps">
          <div><b>1. 🪟 ${esc(tx(L2("Didi moves to the corner", "दीदी कोने में जाएगी")))}</b><small>${esc(tx(L2("So you can see the real Windows screen.", "ताकि तुम्हें असली Windows स्क्रीन दिखे।")))}</small></div>
          <div><b>2. 🟡 ${esc(tx(L2("Follow the glowing ring", "चमकता गोला देखो")))}</b><small>${esc(tx(L2("An arrow points directly at the real button to click.", "तीर सीधे असली बटन पर इशारा करेगा।")))}</small></div>
          <div><b>3. ✅ ${esc(tx(L2("Auto-checked!", "खुद जाँच होगी!")))}</b><small>${esc(tx(L2("As soon as you finish, Didi celebrates and logs it.", "काम होते ही दीदी शाबाशी देगी और रिकॉर्ड करेगी।")))}</small></div>
        </div>
      </div>
      <div class="lt-grid">${list.map((m) => `<div class="lt-card ${m.done ? "done" : ""}">
        <div class="lt-card-top">
          <span class="lt-card-ic" aria-hidden="true">${m.done ? "✅" : "🎯"}</span>
          <div class="lt-card-txt"><b>${esc(tx(m.title))}</b><small>${esc(tx(m.goal))}</small></div>
        </div>
        <div class="lt-card-foot">
          <span class="tag ${m.done ? "ok" : ""}">${esc(tx(m.done ? L2("Completed", "पूरा हुआ") : L2("Real Windows task", "असली Windows काम")))}</span>
          <button class="btn small ${m.done ? "ghost" : ""}" data-lt="${esc(m.id)}">▶ ${esc(tx(m.done ? L2("Practise again", "फिर करो") : L2("Start", "शुरू करो")))}</button>
        </div>
      </div>`).join("")}</div>`;
    P.$("[data-back]").onclick = () => P.go("home");
    app().querySelectorAll("[data-lt]").forEach((b) => b.onclick = async () => {
      const id = b.dataset.lt;
      P.sound("tap");
      if (isWinApp && P.api.start_live_task) {
        const r = await P.api.start_live_task(id);
        if (r && r.ok) return;
      }
      // Practice fallback when running in browser-only preview
      await P.api.record(s.id, "mission:" + id, true, 3, { source: "live_task_sim" });
      S.progress = await P.api.progress(s.id);
      S.summary = await P.api.learner_summary(s.id);
      P.clap();
      P.say(L2(`Practice mode: on the school laptop, ${DIDI.en} guides you on real Windows! Marked done here.`, `अभ्यास मोड: स्कूल के लैपटॉप पर ${DIDI.hi} असली Windows पर सिखाती है! यहाँ पूरा मार्क किया गया।`));
      P.go("livetasks");
    });
    if (announce) P.say(L2(`In a Live Task, ${DIDI.en} points at real buttons on your laptop with a glowing ring and checks your work automatically. Tap Start on any task!`,
      `लाइव टास्क में ${DIDI.hi} चमकते गोले से तुम्हारे लैपटॉप के असली बटन दिखाती है और काम खुद जाँचती है। किसी भी टास्क पर शुरू करो दबाओ!`));
  };

  /* ---------------------------------------------------------------- the course: the same simple day, every day
     Every day (after Day 1): 2 lessons of the laptop journey + 1 topic of the child's own class syllabus
     + 10 minutes of typing (+ the warm-up game when there is one). The journey lessons come first, so the class
     topic can use what they just learnt. A class topic waits until the child has the skills it needs (Classes 5-8:
     files after "Files and folders", internet topics after "Internet"); until then the next class topic that needs
     nothing new comes, or a third journey lesson. English Speaking takes the journey's place once it is done.
     Today's plan is made from what was done BEFORE today, so it does not change while the child works through it. */
  const CLASS_NEEDS = [[/^k\d+_(work|word|slides|sheet|files)/, "L4"], [/^k\d+_(web|net|network|proto|service|html|page|forms|css|cyber)/, "L6"]];
  const DAY_JOURNEY = 2, DAY_CLASS = 1;
  P.course = function (days = 4, fresh = false) {
    const prog = S.progress || {}, sum = S.summary || {};
    const journey = P.allLessons().filter((l) => l.level.id !== "L9"), english = P.allLessons().filter((l) => l.level.id === "L9");
    const clsLv = P.classLevel && P.classLevel();
    const cls = clsLv ? clsLv.lessons.map((l) => Object.assign({ level: clsLv }, l)) : [];
    const doneNow = new Set(Object.keys(prog).filter((id) => prog[id] && prog[id].status === "done"));
    const newToday = new Set(sum.new_today || []);
    // as it was this morning (fresh: from the very start, to lay out the whole path)
    const have = fresh ? new Set() : new Set([...doneNow].filter((id) => !newToday.has(id)));
    const levelDone = (id) => journey.filter((l) => l.level.id === id).every((l) => have.has(l.id));
    const need = (l) => (CLASS_NEEDS.find(([re]) => re.test(l.id)) || [0, null])[1];
    const ready = (l) => (+clsLv.cls || 0) >= 9 || !need(l) || levelDone(need(l));
    // the next class topic the child is ready for: units stay in order, a unit that needs new skills waits
    const nextClass = () => {
      let waiting = null; // a unit whose next topic needs skills the child does not have yet
      for (const l of cls) {
        const unit = l.id.replace(/_[^_]+$/, "");
        if (have.has(l.id) || unit === waiting) continue;
        if (ready(l)) return l;
        waiting = unit;
      }
      return null;
    };
    const nextLearn = () => journey.find((l) => !have.has(l.id)) || english.find((l) => !have.has(l.id));
    const item = (l) => ({ lesson: l, track: l.level && l.level.cls ? "class" : l.level.id === "L9" ? "english" : "journey", done: doneNow.has(l.id) });
    const out = [];
    for (let d = 0; d < days; d++) {
      const day = [];
      for (let i = 0; i < DAY_JOURNEY; i++) { const l = nextLearn(); if (l) { day.push(item(l)); have.add(l.id); } }
      for (let i = 0; i < DAY_CLASS; i++) {
        const c = nextClass() || nextLearn(); // not ready for a class topic yet: one more journey lesson
        if (c) { day.push(item(c)); have.add(c.id); }
      }
      if (!day.length) break;
      out.push(day);
    }
    const today = out[0] || [];
    return { days: out, today: today.find((x) => !x.done) || today[0] || null, next: out.slice(1).flat(), clsLv };
  };
  /** The whole course as one path: each journey stage with the class chapters the daily plan teaches next to it
      (2 journey lessons + 1 class topic a day, a chapter waiting for the skills it needs). Same order as the days. */
  P.coursePath = function () {
    const levels = S.content.curriculum.levels, c = P.course(500, true), clsLv = c.clsLv;
    const stages = levels.map((lv) => ({ lv, chapters: [] })), seen = new Set();
    let at = 0;
    c.days.flat().forEach((x) => {
      if (x.track !== "class") { const i = levels.findIndex((lv) => lv.id === x.lesson.level.id); if (i >= 0) at = i; return; }
      const ch = clsLv && (clsLv.chapters || []).find((h) => h.id === x.lesson.chapter);
      if (ch && !seen.has(ch.id)) { seen.add(ch.id); stages[at].chapters.push(ch); }
    });
    if (clsLv) {
      const rest = (clsLv.chapters || []).filter((h) => !seen.has(h.id));
      // Spread remaining NCERT chapters across stages that don't have one yet, instead of piling all on Stage 10.
      const empty = stages.filter((s) => s.chapters.length === 0 && s.lv.id !== "L9");
      let ei = 0;
      rest.forEach((h, idx) => {
        if (ei < empty.length) empty[ei++].chapters.push(h);
        else stages[idx % stages.length].chapters.push(h);
      });
    }
    return { stages, clsLv };
  };
  const TRACK = { journey: L2("Laptop journey", "लैपटॉप यात्रा"), english: L2("English", "अंग्रेज़ी"),
    get class() { const lv = P.classLevel && P.classLevel(); return P.syllabusTag ? P.syllabusTag(lv && lv.cls, "short") : L2("My class", "मेरी कक्षा"); } };
  P.courseDay = () => { const sum = S.summary || {}; return (sum.study_days || 0) + (sum.studied_today ? 0 : 1) || 1; };

  /* ---------------------------------------------------------------- structured daily target (Day 1 -> Day 2+ -> Locked) */
  P.buildDailyTarget = function () {
    const sum = S.summary || {}, prog = S.progress || {};
    const all = P.allLessons();
    const doneCore = all.filter((l) => prog[l.id] && prog[l.id].status === "done").length;
    const tasks = S.liveTasks || [];
    const missionsDone = new Set(sum.missions_done || []);
    const nextTask = tasks.find((m) => !missionsDone.has(m.id)) || tasks[0] || { id: "open_notepad", title: L2("Open Notepad yourself", "नोटपैड खुद खोलो") };
    const nextCore = P.findLesson(P.nextLessonId());
    const clsLv = P.classLevel && P.classLevel();
    const nextCls = clsLv ? clsLv.lessons.find((l) => !(prog[l.id] && prog[l.id].status === "done") && !l.test) : null;
    const goal = ((sum.typing || {}).goal_min) || 10;
    const tmin = Math.round(sum.typing_today_min || 0);
    const today = sum.today || new Date().toISOString().slice(0, 10);
    const typingStep = { icon: "⌨️", t: L2("Typing (10 min)", "टाइपिंग (10 मिनट)"), sub: L2(`${Math.min(tmin, 10)}/10 min`, `${Math.min(tmin, 10)}/10 मिनट`),
      pct: Math.min(1, tmin / 10), done: tmin >= 10, go: () => P.go("typing", {}), kind: "typing", left: 10 - tmin };
    const doneToday = (id) => (sum.attempts || []).some((a) => a.passed && a.lesson_id === id && String(a.created_at).slice(0, 10) === today);

    const resolveAction = (item) => {
      if (item.kind === "tour") return () => P.go("firstday", { scene: 0 });
      if (item.kind === "warmup") return () => P.go("warmup");
      if (item.kind === "mission") return () => P.go("livetasks");
      if (item.kind === "typing") return () => P.go("typing", {});
      if (item.kind === "coach") return () => P.go("prompts", {});
      return () => { S.run = null; P.go("lesson", { id: item.id || nextCore.id }); };
    };

    // 1) Student locked a target yesterday for today
    if (sum.locked_target && Array.isArray(sum.locked_target.items) && sum.locked_target.items.length) {
      const steps = sum.locked_target.items.map((it) => {
        const isDone = it.kind === "warmup" ? (!!sum.warmup_done || !gameSteps(true).length)
          : it.kind === "mission" ? (missionsDone.has(it.id) || (sum.missions_today || 0) > 0)
          : it.kind === "typing" ? tmin >= (it.minutes || 10)
          : it.kind === "coach" ? (sum.coach_today || 0) > 0
          : it.kind === "tour" ? !!sum.tour_done
          : (doneToday(it.id) || (prog[it.id] && prog[it.id].status === "done"));
        const icon = { warmup: "🔥", mission: "🎯", typing: "⌨️", coach: "🤖", tour: "☀️", lesson: "📘" }[it.kind] || "📘";
        const sub = it.kind === "typing" ? L2(`${Math.min(tmin, it.minutes || 10)}/${it.minutes || 10} min`, `${Math.min(tmin, it.minutes || 10)}/${it.minutes || 10} मिनट`)
          : it.minutes ? L2(`${it.minutes} min`, `${it.minutes} मिनट`) : null;
        return { icon, t: it.title, sub, done: isDone, go: resolveAction(it), kind: it.kind, id: it.id, left: it.kind === "typing" ? (it.minutes || 10) - tmin : 0 };
      });
      return { mode: "locked", title: L2("Today's Locked Target", "आज का लॉक लक्ष्य"), steps };
    }

    // 2) Day 1: two clear steps, the app tour and one Live Task. Day 1 stays until both are done,
    //    so a child who finishes the tour is not thrown straight into a new plan.
    const missionDone = (sum.missions_done || []).length > 0;
    const day1Today = (sum.missions_today || 0) > 0 || doneToday("day1:tour") || doneToday("guide:desktop_tour");
    // Finished Day 1 today? Today stays Day 1 (all ticked, games as the reward); Day 2 starts tomorrow.
    if (doneCore === 0 && (!(sum.tour_done && missionDone) || day1Today)) {
      const c1 = P.course(2);
      return {
        upcoming: c1.days.slice(0, 2),
        mode: "day1",
        title: L2("Day 1", "दिन 1"),
        steps: [
          { icon: "☀️", t: L2("App & Laptop Tour", "ऐप और लैपटॉप की सैर"), sub: L2("~8 min", "~8 मिनट"), done: !!sum.tour_done, go: () => P.go("firstday", { scene: 0 }), kind: "tour" },
          { icon: "🎯", t: L2("First Live Task", "पहला लाइव टास्क"), sub: nextTask.title, done: missionDone, go: () => P.go("livetasks"), kind: "mission" },
          typingStep,
        ],
      };
    }

    // 3) Day 2+: Structured 3-Session Daily Target (Warm-up + Main Learning + Daily 10-min Typing)
    // After that the two take turns, one after the other (never by the date, so it does not jump around).
    const crs = P.course(3), todayItems = crs.days[0] || [];
    const steps = [];
    if (gameSteps(true).length > 0) {
      steps.push({ icon: "🔥", t: L2("Warm-up game", "वार्म-अप खेल"), sub: L2("3 min", "3 मिनट"), done: !!sum.warmup_done, go: () => P.go("warmup"), kind: "warmup" });
    }
    for (const it of todayItems) {
      const l = it.lesson;
      steps.push({ icon: l.icon || (it.track === "class" ? "🎒" : "📘"), t: l.title, sub: TRACK[it.track], done: it.done,
        go: () => { S.run = null; P.go("lesson", { id: l.id }); }, kind: "lesson", id: l.id, track: it.track });
    }
    if (!todayItems.length) steps.push({ icon: "🏆", t: L2("Practise anything you like", "जो चाहो उसका अभ्यास करो"), done: true, go: () => P.go("journey"), kind: "lesson" });
    steps.push(typingStep);
    const n = P.courseDay();
    return { mode: "daily", title: L2(`Day ${n}`, `दिन ${n}`), steps, upcoming: crs.days.slice(1, 3) };
  };

  /* ---------------------------------------------------------------- the daily session card on home */
  P.dayPlan = function (box) {
    const sum = S.summary || {};
    const plan = P.buildDailyTarget();
    const steps = plan.steps;
    const cur = steps.findIndex((x) => !x.done && x.go), n = steps.filter((x) => x.done).length, all = cur < 0;
    const due = P.surveyDue(sum);
    const gamesReady = P.gamesOpen();
    const tomLocked = sum.tomorrow_locked && sum.tomorrow_locked.plan;
    const dayN = plan.mode === "day1" ? 1 : P.courseDay();
    const up = (plan.upcoming || []).slice(0, 1); // just tomorrow: short enough to fit beside the big button
    box.innerHTML = `<div class="dayplan ${all ? "all-done" : ""}"><div class="dp-head"><b>${plan.mode === "locked" ? "🔒 " : "🎯 "}${esc(tx(plan.title))}</b>
        <span class="dp-count">${n}/${steps.length}</span>
      </div>
      <p class="dp-rule">${esc(tx(plan.mode === "day1" ? L2("Tour + 1 Live Task + 10 minutes of typing finish Day 1.", "सैर + 1 लाइव टास्क + 10 मिनट टाइपिंग = पहला दिन पूरा।") : L2("2 journey lessons + 1 class topic + 10 minutes of typing finish the day.", "2 यात्रा पाठ + 1 कक्षा विषय + 10 मिनट टाइपिंग = आज पूरा।")))}</p>
      <div class="dp-steps">${steps.map((x, i) => `<button class="dp-step ${x.done ? "done" : i === cur ? "now" : ""}" data-dp="${i}" ${x.go ? "" : "disabled"}>
        <span class="ic" ${x.pct != null && !x.done ? `style="--p:${Math.round(x.pct * 100)}%"` : ""}>${x.done ? "✓" : x.icon}</span><span class="nm">${esc(tx(x.t))}</span>${x.sub ? `<span class="sub">${esc(tx(x.sub))}</span>` : ""}</button>`).join("")}</div>
      ${up.length ? `<div class="dp-next"><span class="dp-next-h">${esc(tx(L2(`Tomorrow · Day ${dayN + 1}`, `कल · दिन ${dayN + 1}`)))}</span><ul class="dp-tmr">${up[0].map((u) => `<li class="tk-${u.track === "class" ? "c" : "j"}"><span class="dp-tmr-i" aria-hidden="true">${esc(u.lesson.icon || "📘")}</span><span class="dp-tmr-t">${esc(tx(u.lesson.title))}</span><small>${esc(tx(u.track === "class" ? L2("Class", "कक्षा") : u.track === "english" ? L2("English", "English") : L2("Journey", "यात्रा")))}</small></li>`).join("")}</ul></div>` : ""}
      <div class="dp-reward ${gamesReady ? "on" : ""}">
        <span>${gamesReady ? "🎮" : "🔒"}</span>
        <span>${esc(tx(gamesReady ? L2("Games Reward Unlocked!", "खेल इनाम खुल गया!") : L2("Finish today's lessons and typing to unlock games", "आज के पाठ और टाइपिंग पूरे करो, खेल खुलेंगे")))}</span>
        ${gamesReady ? `<button class="btn small ok" id="dpGames">${esc(tx(L2("Play", "खेलो")))}</button>` : ""}
      </div>
      <div class="dp-lock-box">
        ${tomLocked
          ? `<div class="dp-locked-pill">🔒 <span><b>${esc(tx(L2("Tomorrow locked", "कल का लक्ष्य लॉक")))}:</b> ${esc(tx(tomLocked.title))}</span> <button class="sf-link" id="dpLockBtn" type="button">${esc(tx(L2("Edit", "बदलो")))}</button></div>`
          : !all ? "" : `<button class="btn small ok pulse" id="dpLockBtn" style="width:100%">🔒 ${esc(tx(L2("Lock Tomorrow's Target", "कल का लक्ष्य लॉक करो")))}</button>`}
      </div>
      ${due ? `<button class="dp-survey" id="dpSurvey">💬 ${esc(tx(L2("3 quick questions for didi", "दीदी के 3 छोटे सवाल")))}</button>` : ""}
      </div>`;
    box.querySelectorAll("[data-dp]").forEach((b) => b.onclick = () => { const x = steps[+b.dataset.dp]; if (x.go) x.go(); });
    if (P.$("#dpGames")) P.$("#dpGames").onclick = () => P.playGames();
    if (P.$("#dpLockBtn")) P.$("#dpLockBtn").onclick = () => P.openLockTomorrow();
    if (due) P.$("#dpSurvey").onclick = () => P.go("survey", { wave: due });
  };
  /** True once a day for each child: then she welcomes them. After that, home says what is left for today (whatsLeft). */
  P.firstHomeToday = function () {
    const sum = S.summary || {}, key = S.student.id + ":" + (sum.today || new Date().toISOString().slice(0, 10));
    if (sum.greeted_today || S.greeted === key) return false;
    S.greeted = key;
    if (P.api.mark_greeted) Promise.resolve(P.api.mark_greeted(S.student.id)).catch(() => {});
    return true;
  };
  /* Back on the home page: a short line made from today's own plan, never the same words twice in a row.
     It always names the step that the big blue button starts. */
  const lineAt = {};
  const turn = (key, list) => list[(lineAt[key] = ((lineAt[key] ?? -1) + 1) % list.length)];
  P.whatsLeft = function (plan) {
    plan = plan || P.buildDailyTarget();
    const steps = plan.steps, left = steps.filter((x) => !x.done), n = steps.length - left.length, now = left[0];
    if (!now) return (S.summary || {}).tomorrow_locked
      ? turn("over", [L2(`All of today's work is done, ${name()}! Now it's time to play.`, `आज का सारा काम पूरा, ${name()}! अब खेलने का समय है।`),
        L2("Today's target is complete and tomorrow's is ready. Enjoy your games!", "आज का लक्ष्य पूरा और कल का भी तैयार। अब मज़े से खेल खेलो!")])
      : turn("lock", [L2(`Well done ${name()}, today's target is complete! Play a game, or lock tomorrow's target.`, `शाबाश ${name()}, आज का लक्ष्य पूरा! अब खेल खेलो, या कल का लक्ष्य लॉक करो।`),
        L2("Everything for today is done! What would you like to do tomorrow? Lock your target.", "आज का सब कुछ हो गया! कल क्या करना है? अपना लक्ष्य लॉक कर लो।")]);
    const mins = Math.ceil(now.left || 0), part = now.kind === "typing" && mins > 0;
    const what = part ? L2(`${mins} minutes of typing`, `${mins} मिनट की टाइपिंग`) : L2(`“${now.t.en}”`, `“${now.t.hi}”`);
    if (left.length === 1) return turn("last", [
      L2(`Only one step is left: ${what.en}. After that, your games open!`, `बस एक कदम बाकी है: ${what.hi}। उसके बाद खेल खुल जाएँगे!`),
      L2(`Almost there, ${name()}! Finish ${what.en} and today's target is complete.`, `मंज़िल बहुत पास है, ${name()}! ${what.hi} पूरी करते ही आज का लक्ष्य पूरा।`.replace("” पूरी करते", "” पूरा करते"))]);
    if (!n) return turn("start", [
      L2(`Today has ${left.length} small steps. Let's begin with ${what.en}. Tap the big blue button!`, `आज के ${left.length} छोटे कदम बाकी हैं। चलो ${what.hi} से शुरू करें। बड़ा नीला बटन दबाओ!`),
      L2(`Ready, ${name()}? The first step is ${what.en}.`, `तैयार हो, ${name()}? पहला कदम है ${what.hi}।`),
      L2(`${what.en} is waiting for you. Shall we start?`, `${what.hi} तुम्हारा इंतज़ार कर रहा है। शुरू करें?`.replace("टाइपिंग तुम्हारा इंतज़ार कर रहा", "टाइपिंग तुम्हारा इंतज़ार कर रही"))]);
    return turn("mid", [
      L2(`Great, ${n} of today's ${steps.length} steps ${n === 1 ? "is" : "are"} done! Next is ${what.en}.`, `बहुत बढ़िया, आज के ${steps.length} में से ${n} ${n === 1 ? "कदम पूरा" : "कदम पूरे"}! अब बारी है ${what.hi} की।`),
      L2(`${left.length} steps are left today, ${name()}. Let's do ${what.en} now.`, `आज के ${left.length} कदम बाकी हैं, ${name()}। चलो, अब ${what.hi} करते हैं।`),
      L2(`You are doing well! ${what.en} comes next. Tap the big blue button.`, `तुम्हारी मेहनत रंग ला रही है! अब ${what.hi}। बड़ा नीला बटन दबाओ।`)]);
  };
  /** Dynamic home greeting that adapts to Day 1, locked target, streak, and reward unlock. */
  P.welcomeBack = function (next) {
    const sum = S.summary || {};
    const plan = P.buildDailyTarget();
    const firstTodo = plan.steps.find((x) => !x.done);
    if (plan.mode === "day1") {
      return L2(`Welcome ${name()}! Today is Day 1. Let's finish your laptop tour and first Live Task. Tap the big blue button to start.`,
        `स्वागत है ${name()}! आज पहला दिन है। चलो लैपटॉप की सैर और पहला लाइव टास्क पूरा करें। शुरू करने के लिए बड़ा नीला बटन दबाओ।`);
    }
    if (plan.mode === "locked" && firstTodo) {
      return L2(`Welcome back ${name()}! Your locked target for today starts with ${tx(firstTodo.t)}. Tap the blue button!`,
        `फिर से स्वागत है ${name()}! आज का तुम्हारा लॉक किया हुआ लक्ष्य तैयार है: ${tx(firstTodo.t)}। बड़ा नीला बटन दबाओ!`);
    }
    const streak = (sum.streak || 0) >= 2 ? L2(` Awesome ${sum.streak}-day streak!`, ` वाह, लगातार ${sum.streak} दिन से सीख रहे हो!`) : L2("", "");
    const mine = (P.likesHello && P.likesHello()) || L2("", "");
    if (P.warmupDue() && firstTodo && firstTodo.kind === "warmup") {
      const then = (plan.steps.find((x) => !x.done && x.kind !== "warmup") || { t: next.title }).t; // today's next step, not tomorrow's lesson
      return L2(`Welcome back ${name()}!${mine.en}${streak.en} First, a quick 3-minute warm-up, then ${then.en}.`,
        `फिर से स्वागत है ${name()}!${mine.hi}${streak.hi} पहले 3 मिनट का छोटा वार्म-अप, फिर ${then.hi}।`);
    }
    if (P.gamesOpen()) return L2(`Welcome back ${name()}!${mine.en}${streak.en} Games are unlocked for you today! Finish your target and lock tomorrow's target.`,
      `फिर से स्वागत है ${name()}!${mine.hi}${streak.hi} आज के खेल खुल गए हैं! आज का लक्ष्य पूरा करके कल का लक्ष्य लॉक करना।`);
    return L2(`Welcome back ${name()}!${mine.en}${streak.en} Today's target has ${plan.steps.length} steps. Tap the big blue button to begin.`,
      `फिर से स्वागत है ${name()}!${mine.hi}${streak.hi} आज के लक्ष्य में ${plan.steps.length} आसान कदम हैं। शुरू करने के लिए बड़ा नीला बटन दबाओ।`);
  };
})();
