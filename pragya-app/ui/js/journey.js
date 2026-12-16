/* The app's main places, always one tap away: the side rail, the journey map and the practice page.
   Lessons and games use the whole page, so the rail is only on the pages where a child chooses what to do. */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc, tx = (t) => P.tx(t);
  const L2 = (en, hi) => ({ en, hi });
  const app = () => P.$("#app");
  const done = (id) => !!((S.progress || {})[id] && S.progress[id].status === "done");

  /* ---------------------------------------------------------------- the rail */
  P.askNow = async function () {
    if (!(S.caps && S.caps.stt.available)) { P.openAsk(true); return P.say(L2("Ask me anything about the laptop. Type it here.", "लैपटॉप के बारे में कुछ भी पूछो। यहाँ लिख दो।")); }
    await P.say(L2("Ask me anything about the laptop. I am listening.", "लैपटॉप के बारे में कुछ भी पूछो। मैं सुन रही हूँ।"));
    P.listen({ seconds: 9 });
  };
  const PLACES = [
    { id: "home", icon: "🏠", t: L2("Home", "होम"), go: () => P.go("home") },
    { id: "class", icon: "🎒", t: L2("My class", "मेरी कक्षा"), show: () => !!P.classLevel(P.myClass() || 6), go: () => P.go("level", { id: "K" + (P.classLevel() ? P.myClass() : 6) }) },
    { id: "journey", icon: "🗺️", t: L2("Journey", "यात्रा"), go: () => P.go("journey") },
    { id: "practice", icon: "🎮", t: L2("Practice", "अभ्यास"), go: () => P.go("practice") },
    { id: "progress", icon: "🏆", t: L2("My stars", "मेरे स्टार"), go: () => P.go("progress") },
    { id: "ask", icon: "🙋", t: L2("Ask Didi", "दीदी से पूछो"), go: () => P.askNow() },
  ];
  const HERE = { home: "home", notes: "class", journey: "journey", practice: "practice", progress: "progress" };
  P.drawRail = function () {
    const q = S.params || {}, menu = { games: q.play == null, typing: !q.go, prompts: !q.unit && !q.task, vocab: true, project: true }[S.screen]; // a list to choose from, not the activity itself
    const at = S.student ? (menu ? "practice" : S.screen === "level" ? (/^K/.test((S.params || {}).id || "") ? "class" : "journey") : HERE[S.screen]) : "";
    const rail = P.$("#rail");
    document.body.classList.toggle("has-rail", !!at);
    if (!rail) return;
    if (!at) { rail.innerHTML = ""; return; }
    const list = PLACES.filter((x) => !x.show || x.show());
    rail.innerHTML = list.map((x) => `<button data-place="${x.id}" ${x.id === at ? 'aria-current="page"' : ""}><span class="i" aria-hidden="true">${x.icon}</span><span>${esc(tx(x.t))}</span></button>`).join("");
    rail.querySelectorAll("[data-place]").forEach((b) => b.onclick = () => { P.sound("tap"); list.find((x) => x.id === b.dataset.place).go(); });
  };

  /* ---------------------------------------------------------------- the journey: ten steps on one map */
  function layout(box, at) {
    const stones = [...box.querySelectorAll(".stone")], w = box.clientWidth, cols = w < 520 ? 2 : w < 760 ? 3 : 5;
    box.style.setProperty("--cols", cols);
    stones.forEach((el, i) => { const r = Math.floor(i / cols); let c = i % cols; if (r % 2) c = cols - 1 - c; el.style.gridRow = r + 1; el.style.gridColumn = c + 1; el.style.marginTop = c % 2 ? "22px" : "0"; });
    requestAnimationFrame(() => {
      const o = box.getBoundingClientRect();
      const pts = stones.map((el) => { const r = el.querySelector(".ring").getBoundingClientRect(); return [r.left - o.left + r.width / 2, r.top - o.top + r.height / 2]; });
      const path = (n) => pts.slice(0, n).reduce((d, p, i, a) => {
        if (!i) return `M${p[0]},${p[1]}`;
        const q = a[i - 1], dx = p[0] - q[0], dy = p[1] - q[1];
        if (Math.abs(dy) > Math.abs(dx)) { const out = q[0] > o.width / 2 ? 70 : -70; return d + ` C${q[0] + out},${q[1]} ${p[0] + out},${p[1]} ${p[0]},${p[1]}`; }
        return d + ` C${q[0] + dx / 2},${q[1] + 18} ${p[0] - dx / 2},${p[1] - 18} ${p[0]},${p[1]}`;
      }, "");
      const svg = box.querySelector(".trail"); svg.setAttribute("viewBox", `0 0 ${o.width} ${o.height}`);
      svg.querySelector(".t-all").setAttribute("d", path(pts.length));
      const line = svg.querySelector(".t-done"); line.setAttribute("d", path(Math.max(1, at + 1)));
      try { line.style.setProperty("--len", line.getTotalLength()); } catch (e) {}
    });
    if (!box.dataset.ro) { box.dataset.ro = 1; let was = w; new ResizeObserver(() => { if (box.isConnected && Math.abs(box.clientWidth - was) > 20) { was = box.clientWidth; layout(box, at); } }).observe(box); }
  }
  /** One step of the journey (a round stone). Used by the map and by the short strip on home. */
  P.stones = function (justOpened) {
    const levels = S.content.curriculum.levels, next = P.findLesson(P.nextLessonId()), at = levels.findIndex((lv) => lv.id === next.level.id);
    return { at, html: levels.map((lv, i) => {
      const n = lv.lessons.length, d = lv.lessons.filter((l) => done(l.id)).length, open = P.levelOpen(lv.id);
      const st = d === n ? "done" : i === at ? "next" : open ? "open" : "locked";
      return `<button class="stone ${st}${open && justOpened === lv.id ? " unlocking" : ""}" data-lv="${lv.id}" style="--c:${lv.color};--p:${Math.round((100 * d) / n)};--i:${i}" ${i === at ? 'aria-current="step"' : ""}>
        <span class="ring"><span>${lv.icon}</span></span>${d === n ? '<span class="medal-tick">✓</span>' : ""}${open ? "" : '<span class="lock" aria-hidden="true">🔒</span>'}
        ${i === at ? `<span class="here" aria-hidden="true">${esc(S.student.avatar)}</span>` : ""}
        <span class="t">${esc(tx(lv.title))}</span><span class="n">${d}/${n}</span></button>`; }).join("") };
  };
  P.bindStones = () => app().querySelectorAll("[data-lv]").forEach((b) => b.onclick = () => {
    if (P.levelOpen(b.dataset.lv)) return P.go("level", { id: b.dataset.lv });
    b.classList.remove("shake"); void b.offsetWidth; b.classList.add("shake"); P.sayLocked();
  });
  P.screens.journey = function (announce) {
    if (!S.student) return P.go("profiles");
    const all = P.allLessons(), d = all.filter((l) => done(l.id)).length, next = P.findLesson(P.nextLessonId()), s = P.stones();
    app().innerHTML = `<div class="page-h"><div><h1>${esc(tx(L2("My learning journey", "मेरी सीखने की यात्रा")))}</h1>
        <p class="lead">${esc(tx(L2(`${d} of ${all.length} lessons done. Tap any step.`, `${all.length} में से ${d} पाठ पूरे। किसी भी चरण को दबाओ।`)))}</p></div>
        <button class="btn" id="goNext" data-next>▶ ${esc(tx(next.title))}</button></div>
      <div class="journey" id="journey"><svg class="trail" aria-hidden="true"><path class="t-all"/><path class="t-done"/></svg>${s.html}</div>`;
    layout(P.$("#journey"), s.at);
    P.bindStones();
    P.$("#goNext").onclick = () => P.startNext();
    S.hook = P.hubHook;
    P.setChips([]);
    if (announce) P.say(L2(`This is your journey. You are at ${next.level.title.en}. Tap any step to open it.`, `यह तुम्हारी यात्रा है। तुम ${next.level.title.hi} पर हो। किसी भी चरण को दबाकर खोलो।`));
  };

  /* ---------------------------------------------------------------- practice: everything besides the lessons */
  P.screens.practice = function (announce) {
    if (!S.student) return P.go("profiles");
    const first = P.screens.firstday && S.summary && S.summary.ok && !(S.summary.badges || []).some((b) => b.badge_id === "first_words");
    const list = [
      { id: "tGames", icon: "🎈", c: "#DB2777", t: L2("Playground", "खेल का मैदान"), d: L2("Mouse, keyboard and thinking games", "माउस, कीबोर्ड और सोचने के खेल"), go: P.playGames },
      P.typingOpen && P.typingOpen() && { id: "tType", icon: "⌨️", c: "#0E7490", t: L2("Typing gym", "टाइपिंग जिम"), d: L2("15 minutes a day", "रोज़ 15 मिनट"), go: () => P.go("typing", {}) },
      P.promptsOpen && P.promptsOpen() && { id: "tAI", icon: "🤖", c: "#7C3AED", t: L2("AI coach", "AI कोच"), d: L2("Learn to ask AI the right way", "AI से सही तरीके से पूछना सीखो"), go: () => P.go("prompts", {}) },
      P.screens.vocab && { id: "tVocab", icon: "📚", c: "#B45309", t: L2("Vocabulary builder", "शब्द भंडार"), d: L2("New words with meanings", "नए शब्द और उनके मतलब"), go: () => P.go("vocab", {}) },
      P.projectOpen && P.projectOpen() && { id: "tProj", icon: "🏗️", c: "#15803D", t: L2("My project", "मेरा प्रोजेक्ट"), d: L2("Make something of your own", "अपना कुछ बनाओ"), go: () => P.go("project", {}) },
      { id: "tWarm", icon: "🔥", c: "#EA580C", t: L2("Warm-up", "वार्म-अप"), d: L2("Remember what you learnt", "जो सीखा है उसे याद करो"), go: () => P.go("warmup") },
      first && { id: "tDay1", icon: "☀️", c: "#CA8A04", t: L2("My first day with didi", "दीदी के साथ मेरा पहला दिन"), d: L2("Meet your laptop", "अपने लैपटॉप से मिलो"), go: () => P.go("firstday", { scene: 0 }) },
      P.screens.goodbye && { id: "tBye", icon: "🌙", c: "#4338CA", t: L2("Done for today", "आज के लिए बस"), d: L2("Set a goal for tomorrow", "कल का लक्ष्य तय करो"), go: () => P.go("goodbye") },
    ].filter((x) => x && (x.id !== "tWarm" || (P.screens.warmup && P.allLessons().some((l) => done(l.id)))));
    app().innerHTML = `<div class="page-h"><div><h1>${esc(tx(L2("Practice", "अभ्यास")))}</h1><p class="lead">${esc(tx(L2("Play, type, and try new things.", "खेलो, टाइप करो और नई चीज़ें आज़माओ।")))}</p></div></div>
      <div class="places">${list.map((x) => `<button class="place" id="${x.id}" style="--c:${x.c}"><span class="i" aria-hidden="true">${x.icon}</span><span><b>${esc(tx(x.t))}</b><small>${esc(tx(x.d))}</small></span></button>`).join("")}</div>`;
    list.forEach((x) => (P.$("#" + x.id).onclick = x.go));
    S.hook = P.hubHook;
    P.setChips([]);
    if (announce) P.say(L2("What do you want to practise? Games, typing, or new words?", "क्या अभ्यास करना चाहोगे? खेल, टाइपिंग, या नए शब्द?"));
  };
})();
