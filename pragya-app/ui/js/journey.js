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
    { id: "journey", icon: "🗺️", t: L2("Journey", "यात्रा"), go: () => P.go("journey") },
    { id: "practice", icon: "🎮", t: L2("Practice", "अभ्यास"), go: () => P.go("practice") },
    { id: "progress", icon: "🏆", t: L2("My stars", "मेरे स्टार"), go: () => P.go("progress") },
    { id: "ask", icon: "🙋", t: L2("Ask Didi", "दीदी से पूछो"), go: () => P.askNow() },
  ];
  const HERE = { home: "home", notes: "journey", level: "journey", livetasks: "journey", journey: "journey", practice: "practice", progress: "progress" };
  P.drawRail = function () {
    const q = S.params || {}, menu = { games: q.play == null, typing: !q.go, prompts: !q.unit && !q.task, vocab: true, project: true }[S.screen]; // a list to choose from, not the activity itself
    const at = S.student ? (menu ? "practice" : HERE[S.screen] || "") : "";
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
  const gamesOf = (lv) => [...new Set(lv.lessons.flatMap((l) => (l.steps || []).filter((x) => x.kind === "game").map((x) => x.game)))];
  const gameDone = (k) => !!(S.student && localStorage.getItem(`pragati.best.${S.student.id}.${k}`));
  P.stageStats = function () {
    const { stages, clsLv } = P.coursePath();
    return {
      clsLv,
      list: stages.filter((s) => s.lv.id !== "L9").map((s) => {
        const lv = s.lv, n = lv.lessons.length, dn = lv.lessons.filter((l) => done(l.id)).length;
        const games = gamesOf(lv), gN = games.length, gDn = games.filter(gameDone).length;
        const chTopics = s.chapters.flatMap((h) => h.lessons || []);
        const chN = chTopics.length, chDn = chTopics.filter((l) => done(typeof l === "string" ? l : l.id)).length;
        const total = n + gN + chN, totalDone = dn + gDn + chDn;
        return { s, lv, n, dn, games, gN, gDn, chN, chDn, total, totalDone, complete: total > 0 && totalDone === total };
      }),
    };
  };

  /** Clean zig-zag map of Day 1 + Stages 1-10 (with Lessons, Games & NCERT). Shared by Home and Journey. */
  P.zigzagMap = function () {
    const { clsLv, list: stageStats } = P.stageStats();
    const tasks = S.liveTasks || [], ltDone = tasks.filter((m) => m.done).length;
    const tourDone = !!(S.summary && S.summary.tour_done);
    const clsTag = clsLv ? tx(L2(`Class ${clsLv.cls}`, `कक्षा ${clsLv.cls}`)) + P.syllabusTag(clsLv.cls, "tag") : "";
    const firstOpen = stageStats.findIndex((x) => !x.complete);
    const at = firstOpen >= 0 ? firstOpen : Math.max(0, stageStats.length - 1);
    const stops = [];
    const day1Done = tourDone && ltDone > 0;
    const day1Pct = ((tourDone ? 1 : 0) + (ltDone > 0 ? 1 : 0)) * 50;
    stops.push(`<button class="stone day1 ${day1Done ? "done" : at === 0 ? "next" : "open"}" id="jpDay1" style="--c:#D97706;--p:${day1Pct}">
      <span class="ring"><span>☀️</span></span>${day1Done ? '<span class="medal-tick">✓</span>' : ""}
      <span class="t">${esc(tx(L2("Start (Day 1)", "शुरुआत (दिन 1)")))}</span><span class="n">${esc(tx(L2(`${tourDone ? "✓" : "0/1"} Tour · ${ltDone ? "✓" : "0/1"} Task`, `${tourDone ? "✓" : "0/1"} सैर · ${ltDone ? "✓" : "0/1"} टास्क`)))}</span></button>`);
    let atStop = 0;
    stageStats.forEach(({ s, lv, n, dn, gN, gDn, chN, chDn, total, totalDone, complete }, i) => {
      const open = P.levelOpen(lv.id);
      const st = complete ? "done" : i === at ? "next" : open ? "open" : "locked";
      if (i === at) atStop = stops.length;
      const parts = [tx(L2(`${dn}/${n} lessons`, `${dn}/${n} पाठ`))];
      if (gN) parts.push(tx(L2(`${gDn}/${gN} games`, `${gDn}/${gN} खेल`)));
      if (chN) parts.push(`${chDn}/${chN} ${clsLv && clsLv.cls >= 9 ? "NCERT" : tx(L2("Class", "कक्षा"))}`);
      stops.push(`<button class="stone ${st}" data-lv="${lv.id}" style="--c:${lv.color};--p:${total ? Math.round((100 * totalDone) / total) : 0}" ${i === at ? 'aria-current="step"' : ""}>
        <span class="ring"><span>${lv.icon}</span></span>${complete ? '<span class="medal-tick">✓</span>' : ""}${open ? "" : '<span class="lock" aria-hidden="true">🔒</span>'}
        ${i === at ? `<span class="here" aria-hidden="true">${esc(S.student.avatar)}</span>` : ""}
        ${gN || s.chapters.length ? `<span class="gm">${gN ? `🎮${gDn}/${gN}` : ""}${gN && s.chapters.length ? " · " : ""}${s.chapters.length ? "🎒" : ""}</span>` : ""}
        <span class="t">${esc(tx(L2(`Stage ${i + 1}`, `चरण ${i + 1}`)))}: ${esc(tx(lv.title))}</span>
        <span class="n">${esc(parts.join(" · "))}</span></button>`);
    });
    const legend = `<div class="j-legend"><span><i class="lg-j"></i>${esc(tx(L2("Laptop skills + Games + NCERT + English (tap any stage to open)", "लैपटॉप कौशल + खेल + NCERT + अंग्रेज़ी (खोलने के लिए चरण दबाओ)")))}</span></div>`;
    return {
      html: `${legend}<div class="journey jmix" id="journey"><svg class="trail" aria-hidden="true"><path class="t-all"/><path class="t-done"/></svg>${stops.join("")}</div>`,
      atStop, tourDone, ltDone, clsLv,
    };
  };
  P.bindZigzagMap = function (info) {
    if (P.$("#journey")) layout(P.$("#journey"), info.atStop);
    P.bindStones();
    if (P.$("#jpDay1")) P.$("#jpDay1").onclick = () => P.go(info.tourDone ? "livetasks" : "firstday", { scene: 0 });
  };

  /** Clean grid of Class N (NCERT) chapters. Shared by Home and Journey's Class tab. */
  P.classChaptersHtml = function () {
    const clsLv = P.classLevel && P.classLevel();
    if (!clsLv || !(clsLv.chapters || []).length) return "";
    return `<div class="j-cls-grid">${clsLv.chapters.map((h, idx) => {
      const tp = h.lessons || [], hd = tp.filter((l) => done(typeof l === "string" ? l : l.id)).length, allDone = hd === tp.length && tp.length;
      const pct = tp.length ? Math.round((100 * hd) / tp.length) : 0;
      const open = P.chapterOpen ? P.chapterOpen(clsLv, idx) : true;
      return `<button class="j-unit ${allDone ? "done" : !open ? "locked" : hd ? "active" : ""}" data-cls-ch="${esc(h.id)}" data-cls-open="${open ? "1" : "0"}">
        <div class="j-unit-top"><span class="ic">${open ? (h.icon || "📘") : "🔒"}</span><b>${idx + 1}. ${esc(tx(h.title))}</b></div>
        <div class="syl-bar" aria-hidden="true"><i style="width:${pct}%;background:${clsLv.color}"></i></div>
        <div class="j-unit-meta"><span>${hd}/${tp.length} ${esc(tx(L2("topics", "विषय")))}</span><span class="tag ${allDone ? "ok" : ""}">${esc(tx(!open ? L2("Locked", "लॉक") : allDone ? L2("Done", "पूरा") : hd ? L2("Continue", "आगे सीखो") : L2("Open", "खोलो")))}</span></div>
      </button>`;
    }).join("")}</div>`;
  };
  P.bindClassChapters = function () {
    const clsLv = P.classLevel && P.classLevel();
    if (!clsLv) return;
    app().querySelectorAll("[data-cls-ch]").forEach((b) => b.onclick = () => {
      if (b.dataset.clsOpen === "0") {
        b.classList.remove("shake"); void b.offsetWidth; b.classList.add("shake");
        P.sound && P.sound("bad");
        return P.say(L2("Finish the previous chapter first.", "पहले पिछला अध्याय पूरा करो।"));
      }
      P.sound("tap");
      P.go("level", { id: clsLv.id, chapter: b.dataset.clsCh });
    });
  };

  P.screens.journey = async function (announce, params = {}) {
    if (!S.student) return P.go("profiles");
    if (!S.liveTasks && P.api.live_tasks) S.liveTasks = await P.api.live_tasks(S.student.id).catch(() => []);
    const all = P.allLessons(), d = all.filter((l) => done(l.id)).length, next = P.findLesson(P.nextLessonId());
    const { stages, clsLv } = P.coursePath();
    const topics = (h) => (h.lessons || []).filter((l) => !l.test);
    const clsTopics = clsLv ? clsLv.lessons.filter((l) => !l.test) : [], clsDone = clsTopics.filter((l) => done(l.id)).length;
    const tasks = S.liveTasks || [], ltDone = tasks.filter((m) => m.done).length;
    const tab = params.tab === "tasks" ? "tasks" : (params.tab === "class" && clsLv) ? "class" : "all";
    const tourDone = !!(S.summary && S.summary.tour_done);
    const at = stages.findIndex((s) => s.lv.id === next.level.id);
    const clsName = clsLv ? tx(L2(`Class ${clsLv.cls}`, `कक्षा ${clsLv.cls}`)) : "";
    const clsTag = clsLv ? clsName + P.syllabusTag(clsLv.cls, "tag") : "";
    const tabs = [
      { id: "all", label: L2("🗺️ Step-by-step", "🗺️ चरण दर चरण") },
      ...(clsLv ? [{ id: "class", label: L2(`🎒 ${clsTag} (${clsDone}/${clsTopics.length})`, `🎒 ${clsTag} (${clsDone}/${clsTopics.length})`) }] : []),
      { id: "tasks", label: L2(`🎯 Live tasks (${ltDone}/${tasks.length || 8})`, `🎯 लाइव टास्क (${ltDone}/${tasks.length || 8})`) },
    ];
    const startBanner = !tourDone
      ? { icon: "☀️", title: L2("Start here: Day 1 laptop tour", "यहाँ से शुरू करो: पहला दिन लैपटॉप सैर"), sub: L2("Click, type your name and save a file.", "क्लिक करना, अपना नाम लिखना और फ़ाइल सेव करना।"), go: () => P.go("firstday", { scene: 0 }) }
      : ltDone === 0
      ? { icon: "🎯", title: L2("Next: your first live task", "अगला: पहला लाइव टास्क"), sub: L2(`Practise on real Windows with ${DIDI.en}.`, `${DIDI.hi} के साथ असली Windows पर अभ्यास।`), go: () => P.go("livetasks") }
      : { icon: next.icon, title: L2(`Next for you: ${next.title.en}`, `तुम्हारे लिए अगला: ${next.title.hi}`), sub: L2(`Stage ${at + 1} · ${next.level.title.en}`, `चरण ${at + 1} · ${next.level.title.hi}`), go: () => P.startNext() };

    const zz = P.zigzagMap();
    const tasksGrid = `<div class="lt-grid">${tasks.map((m) => `<div class="lt-card ${m.done ? "done" : ""}">
      <div class="lt-card-top">
        <span class="lt-card-ic" aria-hidden="true">${m.done ? "✅" : "🎯"}</span>
        <div class="lt-card-txt"><b>${esc(tx(m.title))}</b><small>${esc(tx(m.goal))}</small></div>
      </div>
      <div class="lt-card-foot">
        <span class="tag ${m.done ? "ok" : ""}">${esc(tx(m.done ? L2("Completed", "पूरा हुआ") : L2("Live Windows Task", "असली Windows काम")))}</span>
        <button class="btn small ${m.done ? "ghost" : ""}" data-go-lt="${esc(m.id)}">▶ ${esc(tx(L2("Open", "खोलो")))}</button>
      </div>
    </div>`).join("")}</div>`;

    const classGrid = P.classChaptersHtml();

    const body = tab === "tasks" ? tasksGrid : tab === "class" ? classGrid : zz.html;
    app().innerHTML = `<div class="page-h"><div><h1>🗺️ ${esc(tx(L2("My journey", "मेरी यात्रा")))}</h1>
        <p class="lead">${esc(tx(clsLv
          ? L2(`Laptop skills & ${clsTag} in one structured path. Daily track: Warm-up + 2 Journey sessions + 1 Class topic + 10 min Typing.`, `लैपटॉप कौशल और ${clsTag} एक व्यवस्थित रास्ते पर। रोज़ का ट्रैक: वार्म-अप + 2 यात्रा पाठ + 1 कक्षा विषय + 10 मिनट टाइपिंग।`)
          : L2("Laptop skills, one stage at a time. Daily track: Warm-up + 2 Journey sessions + 10 min Typing.", "लैपटॉप कौशल, एक-एक चरण। रोज़ का ट्रैक: वार्म-अप + 2 यात्रा पाठ + 10 मिनट टाइपिंग।")))}</p>
        <div class="jp-sum"><span>💻 ${d}/${all.length} ${esc(tx(L2("lessons", "पाठ")))}</span>${clsLv ? `<span>🎒 ${clsDone}/${clsTopics.length} ${esc(tx(L2("class topics", "कक्षा विषय")))}</span>` : ""}<span>🎯 ${ltDone}/${tasks.length || 8} ${esc(tx(L2("live tasks", "लाइव टास्क")))}</span></div></div></div>
      <div class="j-guide">
        <div class="row" style="gap:12px"><span style="font-size:32px">${startBanner.icon}</span><div><b>${esc(tx(startBanner.title))}</b><small>${esc(tx(startBanner.sub))}</small></div></div>
        <button class="btn small" id="jStartFirst" data-next>▶ ${esc(tx(L2("Start", "शुरू करो")))}</button>
      </div>
      <div class="row play-tabs" role="tablist" style="margin-bottom:12px">${tabs.map((tb) => `<button class="chip ${tb.id === tab ? "on" : ""}" data-jtab="${tb.id}">${esc(tx(tb.label))}</button>`).join("")}</div>
      ${body}`;

    app().querySelectorAll("[data-jtab]").forEach((b) => b.onclick = () => { P.sound("tap"); P.go("journey", { tab: b.dataset.jtab }); });
    P.$("#jStartFirst").onclick = startBanner.go;
    P.bindZigzagMap(zz);
    P.bindClassChapters();
    app().querySelectorAll("[data-go-lt]").forEach((b) => b.onclick = () => P.go("livetasks"));
    S.hook = P.hubHook;
    P.setChips([]);
    if (announce && !params.tab) P.say(clsLv
      ? L2(`This is your journey. Laptop skills and your Class ${clsLv.cls} syllabus are on one path, stage by stage.`, `यह तुम्हारी यात्रा है। लैपटॉप कौशल और कक्षा ${clsLv.cls} का सिलेबस एक ही रास्ते पर हैं, चरण दर चरण।`)
      : L2("This is your journey, stage by stage.", "यह तुम्हारी यात्रा है, चरण दर चरण।"));
  };

  P.screens.practice = function (announce) {
    if (!S.student) return P.go("profiles");
    const first = P.screens.firstday && S.summary && S.summary.ok && !(S.summary.badges || []).some((b) => b.badge_id === "first_words");
    const list = [
      { id: "tLive", icon: "🎯", c: "#0E7490", t: L2("Live Tasks", "लाइव टास्क"), d: L2("Real tasks on Windows with pointer guide", "असली Windows पर चमकते गोले के साथ काम"), go: () => P.go("livetasks") },
      P.findLevel && P.findLevel("L9") && { id: "tEng", icon: "🗣️", c: "#6D28D9", t: L2("English Speaking", "अंग्रेज़ी बोलना"), d: L2("Speak and practise English daily", "रोज़ अंग्रेज़ी बोलने का अभ्यास"), go: () => P.go("level", { id: "L9" }) },
      { id: "tGames", icon: "🎈", c: "#DB2777", t: L2("Playground", "खेल का मैदान"), d: L2("Mouse, keyboard and thinking games", "माउस, कीबोर्ड और सोचने के खेल"), go: P.playGames },
      P.typingOpen && P.typingOpen() && { id: "tType", icon: "⌨️", c: "#0E7490", t: L2("Typing Skills", "टाइपिंग कौशल"), d: L2("10 minutes a day", "रोज़ 10 मिनट"), go: () => P.go("typing", {}) },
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
