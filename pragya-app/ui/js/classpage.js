/* Computer studies by class: the chapters on home, the class page (units, chapters, topics) and the notes to read.
   Everything is built from the syllabus (js/syllabus.js), so a newer syllabus changes these pages by itself. */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc, tx = (t) => P.tx(t);
  const L2 = (en, hi) => ({ en, hi });
  const app = () => P.$("#app");
  const isDone = (id) => !!((S.progress || {})[id] && S.progress[id].status === "done");
  const topicsOf = (lv) => lv.lessons.filter((l) => !l.test);
  const nextOf = (lv) => lv.lessons.find((l) => !isDone(l.id)) || null;
  const bar = (d, n) => `<span class="cbar" role="img" aria-label="${d}/${n}"><i style="width:${Math.round((100 * d) / n)}%"></i></span>`;
  const doneIn = (ch) => ch.lessons.filter(isDone).length;
  P.chapterOpen = function (lv, idx) {
    if (!lv || idx <= 0) return true;
    const ch = lv.chapters[idx], prev = lv.chapters[idx - 1];
    if (ch && doneIn(ch) > 0) return true;
    return !prev || doneIn(prev) >= (prev.lessons || []).length;
  };
  const open = (id) => { P.sound("tap"); S.run = null; P.go("lesson", { id }); };
  /* What the class's topics are based on: "NCERT based" for Classes 9-12, "School syllabus based" for 5-8 (P.syllabusTag). */
  const source = (cls) => `<small class="src">${esc(tx(P.syllabusTag(cls)))}</small>`;
  const QUESTION = /(^|\s)(kya|kaise|kyu|kyun|kyon|kahan|what|how|why|where|when|which|difference|antar|क्या|कैसे|क्यों|कहाँ|कब|अंतर)(?=\s|$|\?)/iu;

  /* ---------------------------------------------------------------- home: the child's own class, chapter by chapter */
  P.classHome = function () {
    const mine = P.myClass(), lv = P.classLevel() || (mine ? null : P.classLevel(6));
    if (!lv) return "";
    const all = topicsOf(lv), d = all.filter((l) => isDone(l.id)).length, next = nextOf(lv);
    const go = mine && next ? `data-open="${next.id}"` : `data-k="${lv.id}"`;
    return `<section class="nowc" style="--c:${lv.color}"><button class="k" id="myClass" data-k="${lv.id}">${esc(tx(mine ? lv.title : L2("Computer syllabus", "कंप्यूटर सिलेबस")))}</button>${mine ? source(lv.cls) : ""}
      <span class="t">${esc(tx(mine && next ? next.title : mine ? L2("All topics done", "सारे विषय पूरे") : L2("Choose your class", "अपनी कक्षा चुनो")))}</span>
      ${bar(d, all.length)}
      <span class="f"><span>${esc(tx(L2(`${d} of ${all.length} topics`, `${all.length} में से ${d} विषय`)))}</span><button class="btn small mc-next" ${go}>${esc(tx(!mine || !next ? L2("Open", "खोलो") : d ? L2("Continue", "आगे सीखो") : L2("Open class", "कक्षा खोलो")))}</button></span></section>`;
  };
  P.bindClassHome = function () {
    const b = P.$("#myClass"); if (!b) return;
    b.onclick = () => P.go("level", { id: b.dataset.k });
    const n = P.$(".mc-next"); n.onclick = () => (n.dataset.open ? open(n.dataset.open) : b.onclick());
  };

  /* ---------------------------------------------------------------- the class page */
  /* Class 5 to 12: look at any class; "I am in Class N" changes the profile, and lessons and answers follow it. */
  function classStrip(cls) {
    const mine = P.myClass();
    return `<div class="class-strip" id="strip" role="group" aria-label="${esc(tx(L2("Choose a class", "कक्षा चुनो")))}" ${cls === mine ? "hidden" : ""}>${[5, 6, 7, 8, 9, 10, 11, 12].map((c) =>
      `<button data-cls="${c}" aria-pressed="${c === cls}">${esc(tx(L2("Class", "कक्षा")))} ${c}${c === mine ? ` ★` : ""}</button>`).join("")}
      ${cls !== mine ? `<button class="btn small" id="beMine">✔ ${esc(tx(L2(`I am in Class ${cls}`, `मैं कक्षा ${cls} में हूँ`)))}</button>` : ""}</div>`;
  }
  const bindStrip = () => {
    app().querySelectorAll("[data-cls]").forEach((b) => b.onclick = () => { P.sound("tap"); P.go("level", { id: "K" + b.dataset.cls }); });
    const more = P.$("#otherCls"); if (more) more.onclick = () => { P.sound("tap"); const s = P.$("#strip"); s.hidden = !s.hidden; more.setAttribute("aria-expanded", !s.hidden); };
    if (P.$("#beMine")) P.$("#beMine").onclick = () => P.setClass(+S.levelId.slice(1));
  };
  /* One stop on the chapter's path. Only the stop to do now is opened up: its aim and its button. */
  function stop(l, n, now, locked) {
    const p = (S.progress || {})[l.id], d = isDone(l.id), name = esc(tx(l.test ? L2("Chapter test", "अध्याय की जाँच") : l.title));
    const dot = `<span class="tn">${d ? "✓" : locked ? "🔒" : l.test ? "🏁" : n}</span>`;
    if (locked) return `<li class="stop locked">${dot}<button data-locked-t="${l.id}" title="${esc(tx(L2("Finish the previous topic first", "पहले पिछला विषय पूरा करो")))}"><b>${name}</b><span class="tag">${esc(tx(L2("Locked", "लॉक")))}</span></button></li>`;
    if (now) return `<li class="stop now">${dot}<div class="now-c"><div><b>${name}</b><p>${esc(tx(l.about))}</p></div><button class="btn" data-open="${l.id}" data-next>▶ ${esc(tx(L2("Start", "शुरू करो")))}</button></div></li>`;
    return `<li class="stop ${d ? "done" : ""}">${dot}<button data-open="${l.id}" title="${esc(tx(l.about))}"><b>${name}</b>${d ? `<span class="stars" role="img" aria-label="${p.stars}/3">${"★".repeat(p.stars)}<span class="off">${"★".repeat(3 - p.stars)}</span></span>` : ""}</button></li>`;
  }
  /* Chapters on the left, the chosen chapter's topics on the right: nothing to unfold, little to scroll. */
  P.classPage = function (announce, lv, params) {
    const all = topicsOf(lv), d = all.filter((l) => isDone(l.id)).length, next = nextOf(lv), mine = P.myClass() === lv.cls;
    const byId = Object.fromEntries(lv.lessons.map((l) => [l.id, l]));
    let show = lv.chapters.find((c) => c.id === (params.chapter || (next && next.chapter))) || lv.chapters[0];
    const single = !!(params.chapter && !params.all);
    const bind = (box) => {
      box.querySelectorAll("[data-open]").forEach((b) => b.onclick = () => open(b.dataset.open));
      box.querySelectorAll("[data-locked-t]").forEach((b) => b.onclick = () => {
        b.classList.remove("shake"); void b.offsetWidth; b.classList.add("shake");
        P.sound && P.sound("bad");
        P.say(L2("Finish the previous topic first.", "पहले पिछला विषय पूरा करो।"));
      });
      box.querySelectorAll("[data-notes]").forEach((b) => b.onclick = () => { P.sound("tap"); P.go("notes", { unit: b.dataset.notes, card: b.dataset.card }); });
    };
    const drawPane = (box) => {
      const list = show.lessons.map((id) => byId[id]).concat(byId[show.test]).filter(Boolean), left = list.find((l) => !isDone(l.id));
      const leftIdx = left ? list.indexOf(left) : list.length;
      box.innerHTML = `<header><span class="ci" aria-hidden="true">${show.icon}</span><div><h2>${esc(tx(show.title))}</h2></div>
          <button class="btn ghost small" data-notes="${show.id}">📖 ${esc(tx(L2("Read the notes", "नोट्स पढ़ो")))}</button></header>
        <ol class="path">${list.map((l, i) => stop(l, i + 1, l === left, !isDone(l.id) && i > leftIdx)).join("")}</ol>`;
      bind(box);
    };
    if (single) {
      app().innerHTML = `<div class="lesson-top"><button class="back" data-back>← ${esc(tx(L2("Back", "पीछे")))}</button>
          <div class="lesson-head"><div class="badge" style="background:${lv.color}">${show.icon || "📘"}</div><div><small class="muted">${esc(tx(lv.title))}</small><h1>${esc(tx(show.title))}</h1></div></div>
          <button class="btn ghost small" id="allChs">${esc(tx(L2("All chapters", "सभी अध्याय")))}</button></div>
        <section class="pane" id="pane" style="max-width:860px;margin:0 auto"></section>`;
      P.$("[data-back]").onclick = () => P.go("home");
      P.$("#allChs").onclick = () => P.go("level", { id: lv.id, all: 1 });
      drawPane(P.$("#pane"));
      P.setChips([]);
      if (announce && !params.quiet) P.say(L2(`${show.title.en}. Start with the glowing topic.`, `${show.title.hi}। चमकते हुए विषय से शुरू करो।`));
      return;
    }
    const item = (ch, idx) => { const n = doneIn(ch), full = n === ch.lessons.length, chOpen = P.chapterOpen(lv, idx);
      return `<button class="side-i ${full ? "full" : ""} ${chOpen ? "" : "locked"}" data-ch="${ch.id}" data-ch-idx="${idx}"><span class="sn">${full ? "✓" : chOpen ? ch.n : "🔒"}</span><span class="cn"><b>${esc(tx(ch.title))}</b></span>${n && !full ? `<small>${n}/${ch.lessons.length}</small>` : ""}</button>`; };
    // a unit's name is shown only where it says something the chapter names do not
    const units = lv.parts.some((p) => p.marks) || lv.parts.length < lv.chapters.length;
    app().innerHTML = `<button class="back to-home" data-back>← ${esc(P.L("home"))}</button>
      <div class="class-top"><div class="ch-t"><h1>${esc(tx(lv.title))} ${source(lv.cls)}</h1><div class="ch-p">${bar(d, all.length)}<span>${esc(tx(L2(`${d} of ${all.length} topics done`, `${all.length} में से ${d} विषय पूरे`)))}</span></div></div>
        <label class="find"><span aria-hidden="true">🔎</span><input id="findT" autocomplete="off" spellcheck="false" placeholder="${esc(tx(L2("Find a topic, like RAM", "विषय खोजो, जैसे RAM")))}" aria-label="${esc(tx(L2("Find a topic in any class", "किसी भी कक्षा का विषय खोजो")))}"></label>
        ${mine ? `<button class="btn ghost small" id="otherCls" aria-expanded="false" aria-controls="strip">${esc(tx(L2("Other classes", "दूसरी कक्षाएँ")))}</button>` : ""}</div>
      ${classStrip(lv.cls)}
      <div id="found" aria-live="polite"></div>
      <div class="split" id="parts"><nav class="side" aria-label="${esc(tx(L2("Chapters", "अध्याय")))}">${lv.parts.map((p) => { const own = lv.chapters.filter((c) => c.part === p.id); return own.length ? `${units ? `<h2>${esc(tx(p.title))}${p.marks ? `<em>${esc(tx(L2(`${p.marks} marks`, `${p.marks} अंक`)))}</em>` : ""}</h2>` : ""}${own.map((c) => item(c, lv.chapters.indexOf(c))).join("")}` : ""; }).join("")}
          </nav>
        <section class="pane" id="pane"></section></div>`;
    P.$("[data-back]").onclick = () => P.go("home");
    bindStrip();
    const pane = () => {
      app().querySelectorAll(".side-i").forEach((b) => b.toggleAttribute("aria-current", b.dataset.ch === show.id));
      drawPane(P.$("#pane"));
      const on = P.$(".side-i[aria-current]"), side = P.$(".side"); // the chosen chapter is always in sight in the list
      if (on && side.scrollHeight > side.clientHeight) side.scrollTop = on.offsetTop - side.offsetTop - side.clientHeight / 2;
    };
    pane();
    const pick = (id) => {
      show = lv.chapters.find((c) => c.id === id) || show; S.params = { ...S.params, chapter: show.id };
      pane();
      if (P.$(".side").offsetTop + 40 < P.$("#pane").offsetTop) P.$("#pane").scrollIntoView({ block: "nearest", behavior: "smooth" }); // one under the other on a narrow window
    };
    app().querySelectorAll(".side-i").forEach((b) => b.onclick = () => {
      if (b.classList.contains("locked")) {
        b.classList.remove("shake"); void b.offsetWidth; b.classList.add("shake");
        P.sound && P.sound("bad");
        return P.say(L2("Finish the previous chapter first.", "पहले पिछला अध्याय पूरा करो।"));
      }
      P.sound("tap"); pick(b.dataset.ch);
    });
    // Search: the same retrieval the answers use, over every class (this one first).
    P.$("#findT").addEventListener("input", (e) => {
      const q = e.target.value.trim(), box = P.$("#found"), low = q.toLowerCase();
      P.$("#parts").hidden = q.length > 1;
      if (q.length < 2) { box.innerHTML = ""; return; }
      const title = S.syllabus.cards.filter((c) => (c.card.title.en + " " + c.card.title.hi + " " + c.card.ask.join(" ")).toLowerCase().includes(low)).sort((a, b) => Math.abs(a.cls - lv.cls) - Math.abs(b.cls - lv.cls));
      const hits = [...new Map(title.concat(window.PragyaSyllabus.search(S.syllabus, q, lv.cls, 8)).map((c) => [c.card.id, c])).values()].slice(0, 10);
      box.innerHTML = hits.length ? hits.map((c) => `<button class="trow" data-open="${c.card.id}"><span class="tn">${c.cls}</span><span class="ti" aria-hidden="true">${c.card.icon}</span><span class="tt"><b>${esc(tx(c.card.title))}</b><small>${esc(tx(L2("Class", "कक्षा")))} ${c.cls} · ${esc(tx(c.card.goal))}</small></span><span class="ts"></span></button>`).join("")
        : `<p class="lead">${esc(tx(L2("No topic with that name. Try another word, or ask me.", "इस नाम का विषय नहीं मिला। दूसरा शब्द लिखो, या मुझसे पूछो।")))}</p>`;
      bind(box);
    });
    const opts = lv.chapters.map((c) => ({ id: "ch:" + c.id, words: [c.title.en, c.title.hi, "chapter " + c.n, "अध्याय " + c.n] })).concat(all.map((l) => ({ id: l.id, words: [l.title.en, l.title.hi] })));
    S.hook = async (t) => {
      if (QUESTION.test(t)) return false; // "RAM kya hai" is a question for didi, not "open RAM"
      const id = P.matchOption(t, opts);
      if (!id) return false;
      if (id.startsWith("ch:")) pick(id.slice(3)); else open(id);
      return true;
    };
    P.setChips([]);
    if (announce && !params.quiet && !params.chapter) P.say(next
      ? L2(`${lv.title.en}. There are ${lv.chapters.length} chapters. Next for you: ${next.title.en}.`, `${lv.title.hi}। इसमें ${lv.chapters.length} अध्याय हैं। तुम्हारे लिए अगला: ${next.title.hi}।`)
      : L2(`${lv.title.en}. You finished everything here. Well done! You can read the notes again.`, `${lv.title.hi}। तुमने यहाँ सब पूरा कर लिया। शाबाश! नोट्स फिर से पढ़ सकते हो।`));
  };

  /* ---------------------------------------------------------------- the notes: topics on the left, one topic to read on the right */
  P.screens.notes = function (announce, params) {
    const cls = +((/^k(\d+)_/.exec(params.unit || "") || [])[1] || 0), lv = P.classLevel(cls), at = lv ? lv.chapters.findIndex((c) => c.id === params.unit) : -1;
    if (at < 0) return P.go("home");
    const ch = lv.chapters[at], before = lv.chapters[at - 1], after = lv.chapters[at + 1], T = (en, hi) => esc(tx(L2(en, hi)));
    let i = Math.max(0, ch.cards.findIndex((k) => k.id === params.card));
    S.levelId = lv.id; S.lessonTitle = ch.title.en;
    document.documentElement.style.setProperty("--lv", lv.color);
    app().innerHTML = `<div class="lesson-top"><button class="back" data-back>← <span>${esc(tx(lv.title))}</span></button>
      <div class="lesson-head"><div class="badge">${ch.icon}</div><div><small class="muted">${T(`Class ${cls} · Chapter ${ch.n} · Notes`, `कक्षा ${cls} · अध्याय ${ch.n} · नोट्स`)}</small><h1>${esc(tx(ch.title))}</h1></div></div></div>
      <div class="split"><nav class="side" aria-label="${T("Topics", "विषय")}">${ch.cards.map((k, n) => `<button class="side-i" data-to="${n}"><span class="sn">${isDone(k.id) ? "✓" : n + 1}</span><span class="cn"><b>${esc(tx(k.title))}</b></span></button>`).join("")}
        <button class="side-i test" data-open="${ch.test}"><span class="sn">🏁</span><span class="cn"><b>${T("Chapter test", "अध्याय की जाँच")}</b></span></button></nav>
        <section class="pane" id="pane"></section></div>`;
    P.$("[data-back]").onclick = () => P.go("level", { id: lv.id, chapter: ch.id, quiet: true });
    const read = async (k, art) => {
      const turn = (S.reading = {});
      P.setExplain({ say: k.say, simple: k.simple, example: k.example, topic: k.title.en });
      const lines = [[art.querySelector(".nsay"), k.say], ...[...art.querySelectorAll("li")].map((li, n) => [li, k.points[n]])];
      for (const [el, t] of lines) { // the line being read is marked
        if (S.reading !== turn || S.screen !== "notes") break;
        el.classList.add("now"); await P.say(t, { remember: false }); el.classList.remove("now");
      }
    };
    const draw = () => {
      const k = ch.cards[i], last = i === ch.cards.length - 1, pane = P.$("#pane");
      app().querySelectorAll("[data-to]").forEach((b) => b.toggleAttribute("aria-current", +b.dataset.to === i));
      pane.innerHTML = `<article class="note" id="n_${k.id}"><header><span class="ni" aria-hidden="true">${k.icon}</span><div><h2>${i + 1}. ${esc(tx(k.title))}</h2><p class="aim">🎯 ${esc(tx(k.goal))}</p></div></header>
        <p class="nsay">${esc(tx(k.say))}</p>
        <h3>${T("Key points", "मुख्य बातें")}</h3><ul>${k.points.map((p) => `<li>${esc(tx(p))}</li>`).join("")}</ul>
        ${k.code ? `<pre class="topic-code">${esc(k.code)}</pre>` : ""}
        <div class="nboxes"><div class="nbox ex"><b>💬 ${T("Example", "उदाहरण")}</b>${esc(tx(k.example))}</div>
        <div class="nbox mis"><b>⚠️ ${T("Common mistake", "आम गलती")}</b><s>${esc(tx(k.wrong))}</s><span>✅ ${esc(tx(k.right))}</span></div>
        <div class="nbox try"><b>🛠️ ${T("Try it", "करके देखो")}</b>${esc(tx(k.try))}</div></div></article>
        <div class="nav flat">${i ? `<button class="btn ghost" data-go="${i - 1}">← ${T("Before", "पिछला")}</button>` : before ? `<button class="btn ghost" data-unit="${before.id}">← ${esc(tx(before.title))}</button>` : "<span></span>"}
          <button class="btn" data-open="${k.id}">▶ ${isDone(k.id) ? T("Practise again", "फिर से अभ्यास") : T("Learn and practise", "सीखो और अभ्यास करो")}</button>
          ${!last ? `<button class="btn ghost" data-go="${i + 1}" data-next>${T("Next topic", "अगला विषय")} →</button>` : after ? `<button class="btn ghost" data-unit="${after.id}" data-next>${esc(tx(after.title))} →</button>` : "<span></span>"}</div>`;
      pane.querySelectorAll("[data-go]").forEach((b) => b.onclick = () => to(+b.dataset.go));
      pane.querySelectorAll("[data-unit]").forEach((b) => b.onclick = () => P.go("notes", { unit: b.dataset.unit }));
      pane.querySelector("[data-open]").onclick = () => open(k.id);
      read(k, pane.querySelector(".note"));
    };
    const to = (n) => { P.sound("tap"); S.reading = null; P.stopTalking(); i = n; S.params = { ...S.params, card: ch.cards[i].id }; draw(); window.scrollTo(0, 0); };
    app().querySelectorAll("[data-to]").forEach((b) => b.onclick = () => to(+b.dataset.to));
    app().querySelector(".side .test").onclick = () => open(ch.test);
    draw();
    P.setChips([]);
  };
})();
