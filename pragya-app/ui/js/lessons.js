/* Lesson player: runs the steps of one lesson from content/curriculum.json. */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc;
  const L2 = (en, hi) => ({ en, hi });

  P.screens.lesson = function (announce, params) {
    const lesson = P.findLesson(params.id);
    if (!lesson) return P.go("home");
    if (S.progress && !P.lessonOpen(lesson.id)) { S.run = null; P.sayLocked(); return P.go("home"); }
    const lv = lesson.level;
    S.levelId = lv.id; S.lessonTitle = lesson.title.en;
    document.documentElement.style.setProperty("--lv", lv.color);
    const run = (S.run = S.run && S.run.id === lesson.id ? S.run : { id: lesson.id, i: 0, mistakes: 0, detail: {} });
    if (run.i >= lesson.steps.length) return finish(lesson, run);
    const step = lesson.steps[run.i];
    S.pendingYes = S.pendingNo = S.onDontKnow = S.expect = S.onMic = null; // a new step: old questions are over
    if (S.stopHelp) { S.stopHelp(); S.stopHelp = null; }
    P.setExplain({ say: step.say, simple: step.simple, example: step.example, topic: lesson.title.en });
    const app = P.$("#app");
    app.innerHTML = `<div class="lesson-top"><button class="back" data-back title="${esc(P.tx(lv.title))}">← <span>${esc(P.tx(lv.cls ? L2(`Class ${lv.cls}`, `कक्षा ${lv.cls}`) : lv.title))}</span></button>
      <div class="lesson-head"><div class="badge">${lesson.icon}</div><div style="flex:1"><h1 style="margin:0">${esc(P.tx(lesson.title))}</h1>
      <div class="track" role="progressbar" aria-valuemin="0" aria-valuemax="${lesson.steps.length}" aria-valuenow="${run.i}"><i style="width:${(100 * run.i) / lesson.steps.length}%"></i>
        <span class="runner" style="left:${(100 * run.i) / lesson.steps.length}%">${esc(S.student.avatar)}</span><span class="flag">🏁</span></div></div></div></div>
      <div class="stage"><p class="say-big" id="sayBig">${esc(P.tx(step.say).replace(/\{name\}/g, S.student.name))}</p><div id="body"></div></div>
      <div class="nav"><button class="btn ghost" id="prev" ${run.i === 0 ? "disabled" : ""}>← ${P.L("back")}</button>
      <button class="btn ghost small" id="skipStep" title="${esc(P.tx(L2("Already know this? Skip this step", "पहले से आता है? यह कदम छोड़ो")))}">⏭️ ${esc(P.tx(L2("Skip", "छोड़ो")))}</button>
      <button class="btn" id="next" data-next disabled>${P.L("next")} →</button></div>`;
    P.$("[data-back]").onclick = () => { P.stopTalking(); S.run = null; P.go("level", lesson.chapter ? { id: lv.id, chapter: lesson.chapter, quiet: true } : { id: lv.id }); };
    const stopAndClean = () => {
      P.stopTalking();
      if (S.busy && P.api.cancel_listen) P.api.cancel_listen();
    };
    const advance = () => { stopAndClean(); run.i++; P.render(true); };
    P.$("#prev").onclick = () => { stopAndClean(); run.i = Math.max(0, run.i - 1); P.render(true); };
    const nextBtn = P.$("#next");
    const skipBtn = P.$("#skipStep");
    const unlock = (auto) => {
      nextBtn.disabled = false;
      nextBtn.classList.add("pulse");
      if (skipBtn) skipBtn.classList.add("hidden");
      if (auto) setTimeout(() => { if (S.run === run && nextBtn.isConnected) advance(); }, window.PragyaVoice && window.PragyaVoice.isMuted() ? 350 : 1400);
    };
    nextBtn.onclick = advance;
    if (skipBtn) skipBtn.onclick = () => {
      P.sound("tap");
      run.detail = Object.assign({}, run.detail, { skipped: (run.detail.skipped || 0) + 1 });
      run.helped = true;
      advance();
    };
    const body = P.$("#body");
    const kinds = { talk, quiz, game, sim, real, typing, editor, speak, form, email, interview, points, tryit,
      board: (b, st, c) => (P.chalkStep ? P.chalkStep(b, st, c) : talk(b, st, c)) }; // chalk lesson at the blackboard (chalk.js)
    const UNDERSTAND = { icon: "🤔", label: L2("I didn't understand", "समझ नहीं आया"), cmd: "explain_simpler" };
    P.setChips([UNDERSTAND]);
    // Teaching steps ("talk", "points") are shown on Didi's blackboard (chalk.js), built from the same content;
    // the flow, Next/Skip, progress and saving are exactly the same. "Plain view" beside the footer's help buttons turns it off.
    const onBoard = P.chalkOn && P.chalkOn() && ((step.kind === "talk" && P.chalkTalk) || (step.kind === "points" && P.chalkPoints));
    if (onBoard) {
      P.setChips([UNDERSTAND, { icon: "📄", label: L2("Plain view", "सादा देखो"), fn: () => { P.setChalk(false); stopAndClean(); P.render(true); } }]);
      onBoard(body, step, { lesson, run, unlock, announce, idx: run.i });
    } else {
      (kinds[step.kind] || talk)(body, step, { lesson, run, unlock, announce, idx: run.i });
      if (P.chalkOn && (step.kind === "talk" || step.kind === "points")) {
        P.setChips([UNDERSTAND, { icon: "🧑‍🏫", label: L2("Blackboard", "ब्लैकबोर्ड पर देखो"), fn: () => { P.setChalk(true); stopAndClean(); P.render(true); } }]);
      }
    }
    // Hands-on steps: gentle help only when the child is stuck for a while (concept note's hint ladder).
    if (["game", "sim", "real", "typing"].includes(step.kind) && P.helpLadder)
      P.helpLadder({ body, run, lessonId: lesson.id, step: run.i, say: step, target: () => body.querySelector(".kb-key.next, .hot.lit, [data-target], .target"),
        together: () => P.say(step.simple || step.hint || step.say, { remember: false }) });
  };
  P.typingStep = (body, step, ctx) => typing(body, step, ctx);
  P.quizStep = (body, step, ctx) => quiz(body, step, ctx); // the warm-up's recall round
  /** A personal typing target (words a minute): by class to begin with, then a little above your best. */
  P.typingTarget = function () {
    const cls = parseInt(S.student && S.student.cls, 10) || 6, base = cls <= 6 ? 10 : cls <= 8 ? 15 : 20;
    const best = Math.max(0, ...((S.summary && S.summary.wpm) || []).map((r) => r.value));
    return best >= base ? Math.round(best) + 3 : base;
  };

  /* ---------------------------------------------------------------- step kinds */
  /* A grammar rule: the pattern, then examples (English, and its meaning); tap an example to hear it. */
  function ruleCard(r) {
    return `<div class="rule"><div class="rule-t">📘 ${esc(P.tx(r.title))}</div>${r.formula ? `<div class="formula">${esc(r.formula)}</div>` : ""}
      <div class="rule-ex">${r.examples.map((x, i) => `<button class="ex" data-ex="${i}"><span class="en">🔊 ${esc(x.en)}</span><span class="hi">${esc(x.hi)}</span></button>`).join("")}</div>
      ${r.tip ? `<div class="rule-tip">💡 ${esc(P.tx(r.tip))}</div>` : ""}</div>`;
  }
  function talkCard(step, lesson) {
    const hi = (step.say && step.say.hi) || "";
    const phrases = [...new Set([...hi.matchAll(/«([^»]+)»/g)].map((m) => m[1].trim()).filter(Boolean))].slice(0, 6);
    const exEn = step.example && step.example.en;
    if (!phrases.length && !step.simple && !exEn) {
      return `<div class="pic"><div class="big-ic">${esc((lesson && lesson.icon) || "📘")}</div></div>`;
    }
    const part = (icon, name, text) => `<div><h3><span aria-hidden="true">${icon}</span> ${esc(P.tx(name))}</h3><p>${esc(P.tx(text))}</p></div>`;
    return `<div class="rule-card">
      ${step.goal ? `<p class="aim">🎯 ${esc(P.tx(step.goal))}</p>` : ""}
      ${phrases.length ? `<div class="rule-ex">${phrases.map((p, i) => `<button class="ex" data-say="${i}"><span class="en">🔊 ${esc(p)}</span></button>`).join("")}</div>` : ""}
      ${step.simple || step.example ? `<div class="teach-parts">${step.simple ? part("✨", L2("In easy words", "आसान शब्दों में"), step.simple) : ""}${step.example ? part("💬", L2("Example", "उदाहरण"), step.example) : ""}</div>` : ""}
    </div>`;
  }
  /* Key points of a topic: tap to open each one, and didi reads it. The last one unlocks Next. */
  function points(body, step, ctx) {
    const last = step.points.length;
    body.innerHTML = `<div class="rule-card">${step.title ? `<div class="topic-h"><span aria-hidden="true">${esc(step.icon)}</span>${esc(P.tx(step.title))}</div>` : ""}
      ${step.code ? `<pre class="topic-code">${esc(step.code)}</pre>` : ""}
      <ol class="pts">${step.points.map((p, i) => `<li><button data-p="${i}" ${i ? "disabled" : ""}><span class="pn">${i + 1}</span><span class="pt">${esc(P.tx(p))}</span><span class="pw">${esc(P.tx(L2("Tap to open", "खोलने के लिए दबाओ")))}</span></button></li>`).join("")}</ol></div>`;
    const btns = [...body.querySelectorAll("[data-p]")];
    let seen = 0;
    const openOne = (i) => {
      btns[i].classList.add("open"); P.sound("pop");
      if (i === seen) { seen++; if (btns[seen]) btns[seen].disabled = false; }
      if (seen === last) ctx.unlock(false);
      S.explain = null; P.setExplain({ say: step.points[i], simple: step.simple, example: step.example, topic: step.title && step.title.en });
      return P.say(step.points[i], { remember: false });
    };
    btns.forEach((b, i) => b.addEventListener("click", () => openOne(i)));
    // "next" by voice opens the next point until all are open
    S.hook = async (t) => { if (seen < last && P.matchIntent(t) === "next") { openOne(seen); return true; } return false; };
    if (ctx.announce) P.say(step.say, { remember: false }).then(() => { if (!seen && S.run === ctx.run && ctx.run.i === ctx.idx && S.screen === "lesson") openOne(0); });
    setTimeout(() => ctx.unlock(false), 3000); // a child who has read enough can go on without waiting 12s
  }
  /* Something to do on the laptop or in the notebook; the child says when it is done. */
  function tryit(body, step, ctx) {
    body.innerHTML = `<div class="rule-card">${step.code ? `<pre class="topic-code">${esc(step.code)}</pre>` : `<div class="big-ic center">🛠️</div>`}
      <div class="row" style="justify-content:center"><button class="btn ok" data-yes id="didTry">✅ ${esc(P.tx(L2("I did it", "मैंने कर लिया")))}</button><button class="btn ghost" id="later">${esc(P.tx(L2("I will do it later", "बाद में करूँगा")))}</button></div></div>`;
    const end = (ok) => { ctx.run.detail = Object.assign({}, ctx.run.detail, { tried: ok }); if (ok) { P.sound("ok"); P.confetti(); } ctx.unlock(true); body.querySelectorAll("button").forEach((b) => (b.disabled = true)); };
    P.$("#didTry", body).onclick = () => end(true);
    P.$("#later", body).onclick = () => end(false);
    if (ctx.announce) P.say(step.say);
  }
  function talk(body, step, ctx) {
    if (step.rule) {
      body.innerHTML = ruleCard(step.rule);
      body.querySelectorAll("[data-ex]").forEach((b) => b.addEventListener("click", () => P.say({ en: step.rule.examples[+b.dataset.ex].en, hi: `«${step.rule.examples[+b.dataset.ex].en}»` }, { remember: false })));
    } else if (step.scene || step.pic) {
      body.innerHTML = `<div class="pic">${P.pic(step.scene || step.pic, { highlight: step.highlight })}</div>`;
    } else {
      body.innerHTML = talkCard(step, ctx.lesson);
      if (body.querySelector(".rule-card")) { // the idea big, with its picture; easy words and an example under it
        body.parentElement.classList.add("teach");
        body.parentElement.insertAdjacentHTML("afterbegin", `<span class="teach-ic" aria-hidden="true">${esc(step.icon || ctx.lesson.icon || "📘")}</span>`);
      }
      body.querySelectorAll("[data-say]").forEach((b) => b.addEventListener("click", () => {
        const t = b.textContent.replace(/^🔊\s*/, "").trim();
        P.say({ en: t, hi: `«${t}»` }, { remember: false });
      }));
    }
    if (!ctx.announce) return ctx.unlock(false);
    // Unlock Next right away so faster learners never lag waiting for Didi to finish talking.
    ctx.unlock(false);
    P.say(step.say).then(() => P.talkFollowUp(step, ctx));
  }
  /** After Didi has explained a step (plain or on the blackboard): every couple of steps (and before a task)
      she checks "समझ आया?"; otherwise she just listens for a few seconds, so "आगे", "समझ नहीं आया" or a
      question work without a tap. */
  P.talkFollowUp = function (step, ctx) {
    if (S.run !== ctx.run || ctx.run.i !== ctx.idx || S.screen !== "lesson") return; // child already moved on
    const nextKind = (ctx.lesson.steps[ctx.idx + 1] || {}).kind;
    if (step.simple && (nextKind !== "talk" || ctx.idx - (ctx.run.lastCheck ?? -9) >= 2)) {
      ctx.run.lastCheck = ctx.idx;
      P.checkUnderstood(() => { const b = P.$("[data-next]:not([disabled])"); if (b) b.click(); }, true);
    } else P.converse(5);
  };

  function quiz(body, step, ctx) {
    let wrong = 0;
    const right = () => { P.sound("ok"); P.mood && P.mood("clap", 1800); P.say(P.praise ? P.praise(wrong) : L2("Correct! Well done.", "सही जवाब! शाबाश।")); ctx.run.mistakes += Math.min(wrong, 2); S.hook = null; ctx.unlock(true); };
    const asLine = (x) => (typeof x === "string" ? { en: x, hi: x } : x);
    const easier = () => (wrong >= 2 && step.hint2) || step.hint || null;
    // never "wrong": first "almost, look again", then "let's do it together" with an easier hint
    const miss = () => { wrong++; P.sound("bad"); const h = easier(), g = P.gentle ? P.gentle(wrong) : L2("Not this one. Try again!", "यह नहीं। फिर से कोशिश करो!");
      P.say(h ? P.joinLines(g, asLine(h)) : g, { remember: false }).then(() => S.hook && P.converse(7)); };
    S.onDontKnow = () => { wrong = Math.max(wrong, 2); return P.say(step.hint2 || step.hint || step.simple || step.say, { remember: false }).then(() => S.hook && P.converse(7)); };
    if (step.hotspots) {
      body.innerHTML = `<div class="pic">${P.pic(step.pic || "laptop")}</div>`;
      body.querySelectorAll("[data-hot]").forEach((h) => h.addEventListener("click", () => {
        if (h.dataset.hot === step.answer) { h.classList.add("right"); right(); }
        else { h.classList.add("wrong"); setTimeout(() => h.classList.remove("wrong"), 700); miss();
          if (wrong >= 2) body.querySelector(`[data-hot="${step.answer}"]`).classList.add("lit"); }
      }));
    } else {
      body.innerHTML = `${step.scene ? `<div class="pic small">${P.pic(step.scene)}</div>` : ""}<div class="opts ${step.long ? "long" : ""}">${step.options.map((o) => `<button class="opt" data-o="${o.id}"><span class="ic">${o.icon || ""}</span><span>${esc(P.tx(o.label))}</span></button>`).join("")}</div>`;
      const pick = (id) => {
        const b = body.querySelector(`[data-o="${id}"]`);
        if (id === step.answer) { b.classList.add("right"); right(); }
        else { b.classList.remove("wrong"); void b.offsetWidth; b.classList.add("wrong"); miss(); }
      };
      body.querySelectorAll("[data-o]").forEach((b) => b.addEventListener("click", () => pick(b.dataset.o)));
      // Voice answers: "the second one", the option's words, or its label.
      const ord = [["1", "first", "pehla", "पहला", "one", "a"], ["2", "second", "doosra", "दूसरा", "two", "b"], ["3", "third", "teesra", "तीसरा", "three", "c"]];
      const opts = step.options.map((o, k) => ({ id: o.id, words: [o.label.en, o.label.hi, ...(o.voice || []), ...(ord[k] || [])] }));
      S.hook = async (text) => { const id = P.matchOption(text, opts); if (id) { pick(id); return true; } return false; };
      S.expect = opts.flatMap((o) => o.words).filter((w) => typeof w === "string" && w.length > 1); // heard first
    }
    if (ctx.announce) P.say(step.say).then(() => { if (S.hook && S.run === ctx.run && ctx.run.i === ctx.idx) P.converse(7); });
  }

  function game(body, step, ctx) {
    if (ctx.announce) P.say(step.say);
    P.games[step.game](body, step, (res) => { ctx.run.mistakes += res.mistakes || 0; P.confetti(); P.say(L2("You did it!", "तुमने कर दिखाया!")); ctx.unlock(true); });
  }

  function sim(body, step, ctx) {
    body.innerHTML = `<div class="banner">🧪 ${esc(P.tx(L2("Practice screen: nothing here can break.", "अभ्यास वाली स्क्रीन: यहाँ कुछ भी खराब नहीं होगा।")))}</div><div id="simbox"></div>`;
    P.sims[step.sim](P.$("#simbox", body), step, (res) => { ctx.run.mistakes += res.mistakes || 0; P.confetti(); ctx.unlock(true); });
  }

  /* Real laptop: Pragati becomes a small helper in the corner and checks the task by itself. */
  function real(body, step, ctx) {
    const local = !!P.api.local || S.caps.os !== "windows";
    body.innerHTML = `<div class="coach-box">
      ${local ? `<div class="banner">🧪 ${esc(P.tx(L2(`Practice mode: on the school laptop ${DIDI.en} checks this by itself. Here, press I did it.`, `अभ्यास मोड: स्कूल के लैपटॉप पर ${DIDI.hi} खुद जाँच करेगी। यहाँ, मैंने कर लिया दबाओ।`)))}</div>` : ""}
      <div class="coach-status"><span class="spin"></span><span id="cst">${esc(P.tx(L2("Waiting for you to do it…", "तुम्हारे करने का इंतज़ार है…")))}</span></div>
      <div class="row">${step.open ? `<button class="btn ghost" id="openIt">🪄 ${esc(P.tx(step.open === "folder" ? L2("Open my folder", "मेरा फ़ोल्डर खोलो") : L2("Open it for me", "मेरे लिए खोलो")))}</button>` : ""}
      <button class="btn ok" id="didIt" data-yes>✅ ${esc(P.tx(L2("I did it", "मैंने कर लिया")))}</button></div></div>`;
    let finished = false, timer = null;
    const success = async () => {
      if (finished) return; finished = true; clearInterval(timer);
      P.sound("ok"); P.confetti();
      P.$("#cst", body).textContent = "✅"; P.$(".spin", body)?.remove();
      await P.api.coach(false); document.body.classList.remove("coach"); S.coach = false;
      P.say(step.done || (P.praiseDone ? P.praiseDone() : L2("Well done!", "शाबाश!"))); ctx.unlock(true);
    };
    const check = async (byButton) => {
      if (finished) return;
      if (local) { if (byButton) success(); return; }
      const r = await P.api.check(S.student.id, step.check);
      if (r.ok) success();
      else if (byButton) { ctx.run.mistakes++; P.say(L2("Not yet. Listen again.", "अभी नहीं हुआ। फिर से सुनो।"), { remember: false }).then(() => P.say(step.say)); }
    };
    const openIt = async () => {
      if (step.open === "folder") await P.api.open_student_folder(S.student.id); else await P.api.open_app(step.open);
    };
    P.$("#didIt", body).onclick = () => check(true);
    if (step.open) P.$("#openIt", body).onclick = openIt;
    (async () => {
      if (!local) {
        // Already done (e.g. student repeats the lesson)? Skip straight to success.
        const pre = await P.api.check(S.student.id, step.check);
        if (pre.ok && step.check.type !== "app_closed") return success();
        document.body.classList.add("coach"); S.coach = true; await P.api.coach(true);
        if (step.open) await openIt();
        timer = setInterval(() => { if (!document.body.contains(body)) return clearInterval(timer); check(false); }, 1500);
      }
      if (ctx.announce) P.say(step.say);
    })();
  }

  function typing(body, step, ctx) {
    const lines = step.useName ? [S.student.name.replace(/^./, (c) => c.toUpperCase())] : step.lines;
    let li = 0, t0 = null, results = [];
    const tricky = {};
    const draw = () => {
      const target = lines[li];
      body.innerHTML = `<div class="dots" style="margin-bottom:10px">${lines.map((_, k) => `<i class="${k < li ? "done" : k === li ? "on" : ""}"></i>`).join("")}</div>
        <div class="target" id="tg"></div><input class="inp" id="ty" autocomplete="off" spellcheck="false">
        <p class="lead ty-tip">💡 ${esc(P.tx(L2("Capital letter: hold Shift. Mistake: Backspace. Finished: Enter.", "बड़ा अक्षर: Shift दबाकर रखो। गलती: Backspace। पूरा: Enter।")))}
        <span class="wpm-goal">🎯 ${esc(P.tx(L2("Your target", "तुम्हारा लक्ष्य")))}: ${P.typingTarget()} ${esc(P.tx(L2("words/min", "शब्द/मिनट")))}</span></p>${P.kbd ? P.kbd() : ""}`;
      const inp = P.$("#ty", body), tg = P.$("#tg", body);
      const chars = [...target];
      tg.innerHTML = chars.map((ch) => `<span>${esc(ch)}</span>`).join("");
      const spans = [...tg.children];
      let prevKey = undefined, prevOops = null;
      const paint = () => {
        const v = inp.value;
        if (!t0 && v) t0 = Date.now();
        for (let i = 0; i < spans.length; i++) {
          const cls = i < v.length ? (v[i] === chars[i] ? "g" : "r") : (i === v.length ? "c" : "");
          if (spans[i].className !== cls) spans[i].className = cls;
        }
        if (P.kbdNext) {
          const ok = target.startsWith(v), oops = !ok;
          const nextKey = ok ? (v.length < target.length ? target[v.length] : "\n") : null;
          if (nextKey !== prevKey || oops !== prevOops) {
            prevKey = nextKey; prevOops = oops;
            P.kbdNext(body, nextKey, oops);
          }
        }
      };
      inp.addEventListener("input", paint);
      inp.addEventListener("paste", (e) => e.preventDefault()); // typed, not pasted: the speed must be real
      inp.addEventListener("keydown", (e) => {
        if (e.key !== "Enter") return;
        const v = inp.value.trim();
        if (v.length < target.length * 0.6) return P.say(L2("Keep typing, you are not finished.", "टाइप करते रहो, अभी पूरा नहीं हुआ।"), { remember: false });
        const acc = Math.max(0, 1 - lev(v, target) / target.length);
        const secs = Math.max((Date.now() - (t0 || Date.now())) / 1000, 3);
        results.push({ acc, wpm: v.length / 5 / (secs / 60), secs, chars: v.length, errors: Math.min(v.length, lev(v, target)) });
        [...target].forEach((ch, i) => { if (v[i] !== ch && ch !== " ") tricky[ch.toLowerCase()] = (tricky[ch.toLowerCase()] || 0) + 1; });
        P.sound(acc > 0.9 ? "ok" : "pop"); li++; t0 = null;
        if (li < lines.length) { P.say(L2("Good! Next one.", "बढ़िया! अगला।"), { remember: false }); draw(); }
        else {
          const acc2 = results.reduce((a, r) => a + r.acc, 0) / results.length, wpm = results.reduce((a, r) => a + r.wpm, 0) / results.length;
          const goal = P.typingTarget(), best = Math.max(0, ...((S.summary && S.summary.wpm) || []).map((r) => r.value));
          ctx.run.detail = { accuracy: Math.round(acc2 * 100), wpm: Math.round(wpm) };
          P.api.save_typing_session && P.api.save_typing_session(S.student.id, { source: ctx.lesson.id === "warmup" ? "warmup" : "lesson", level: ctx.lesson.id,
            active_seconds: Math.round(results.reduce((x, r) => x + r.secs, 0)), lines: results.length, chars: results.reduce((x, r) => x + r.chars, 0),
            errors: results.reduce((x, r) => x + r.errors, 0), tricky_keys: tricky });
          if (best && wpm > best) setTimeout(() => P.say(L2("A new personal best speed!", "तुम्हारी अब तक की सबसे तेज़ स्पीड!"), { remember: false }), 2600);
          else if (wpm >= goal) setTimeout(() => P.say(L2("You reached your target!", "तुमने अपना लक्ष्य पा लिया!"), { remember: false }), 2600);
          ctx.run.mistakes += acc2 >= 0.95 ? 0 : acc2 >= 0.85 ? 1 : 3;
          body.innerHTML = `<div class="grid g2"><div class="card center"><div class="stars" style="font-size:54px">🎯</div><h2>${Math.round(acc2 * 100)}%</h2>${esc(P.tx(L2("correct", "सही")))}</div>
            <div class="card center"><div class="stars" style="font-size:54px">⚡</div><h2>${Math.round(wpm)}</h2>${esc(P.tx(L2("words per minute", "शब्द प्रति मिनट")))}</div></div>`;
          P.say(L2(`You typed ${Math.round(acc2 * 100)} percent correct.`, `तुमने ${Math.round(acc2 * 100)} प्रतिशत सही टाइप किया।`)); ctx.unlock(true);
        }
      });
      paint(); inp.focus();
    };
    draw();
    if (ctx.announce) P.say(step.say);
  }

  function editor(body, step, ctx) {
    body.innerHTML = `<textarea class="inp" id="ed" spellcheck="true" placeholder="Dear Teacher,"></textarea>
      <div class="row" style="margin-top:12px"><button class="btn" id="chk">✔ ${esc(P.tx(L2("Check my letter", "मेरी चिट्ठी जाँचो")))}</button></div><ul class="checks" id="res"></ul>`;
    P.$("#chk", body).onclick = () => {
      const t = P.$("#ed", body).value.trim(), low = t.toLowerCase(), words = t.split(/\s+/).filter(Boolean);
      const name = S.student.name.toLowerCase().split(" ")[0];
      const checks = [
        [/^(dear|respected)\b/.test(low), L2("Starts with Dear or Respected", "Dear या Respected से शुरू")],
        [/\b(leave|holiday|absent|chhutti)\b/.test(low), L2("Asks for leave", "छुट्टी माँगी")],
        [/\b(because|due to|as i|sick|fever|wedding|ill)\b/.test(low), L2("Gives a reason", "कारण बताया")],
        [/\b(thank|thanking|yours|regards)\b/.test(low), L2("Polite ending (Thank you / Yours)", "अच्छा अंत (Thank you / Yours)")],
        [low.includes(name), L2("Your name at the end", "आखिर में तुम्हारा नाम")],
        [words.length >= 20, L2("At least 20 words", "कम से कम 20 शब्द")],
      ];
      const got = checks.filter((c) => c[0]).length;
      P.$("#res", body).innerHTML = checks.map(([ok, l]) => `<li>${ok ? "✅" : "⬜"} ${esc(P.tx(l))}</li>`).join("");
      const miss = checks.find((c) => !c[0]);
      if (!miss) { P.sound("ok"); P.confetti(); P.say(L2("Your letter is complete. Very good!", "तुम्हारी चिट्ठी पूरी है। बहुत बढ़िया!")); ctx.unlock(true); }
      else { ctx.run.mistakes++; P.say(L2(`Good try. Add this: ${miss[1].en}.`, `अच्छी कोशिश। यह जोड़ो: ${miss[1].hi}।`)); }
      ctx.run.detail = { letter_checks: got };
    };
    if (ctx.announce) P.say(step.say);
  }

  /* A3: a mock job application form (BRD/FSD). Practice data only; nothing typed here is saved. */
  const ASHA = { name: "Asha Kumari", dob: "2008-03-15", phone: "9876543210", email: "asha.kumari@example.com", cls: "12", job: "Data entry operator", city: "Jaipur" };
  function form(body, step, ctx) {
    const F = [
      { id: "name", label: L2("Full name", "पूरा नाम"), req: true, type: "text",
        ok: (v) => /^[\p{L} .'-]{3,40}$/u.test(v) && v.trim().includes(" "), why: L2("Write the first name and the surname, only letters.", "पहला नाम और उपनाम लिखो, सिर्फ़ अक्षर।") },
      { id: "dob", label: L2("Date of birth", "जन्म तिथि"), req: true, type: "date",
        ok: (v) => { const y = +v.slice(0, 4); return !!v && y >= 1990 && y <= new Date().getFullYear() - 14; }, why: L2("Pick a real date. The person must be at least 14 years old.", "सही तारीख चुनो। व्यक्ति कम से कम 14 साल का होना चाहिए।") },
      { id: "phone", label: L2("Mobile number", "मोबाइल नंबर"), req: true, type: "tel",
        ok: (v) => /^[6-9]\d{9}$/.test(v.replace(/[\s-]/g, "")), why: L2("A mobile number has 10 digits and starts with 6, 7, 8 or 9.", "मोबाइल नंबर में 10 अंक होते हैं और यह 6, 7, 8 या 9 से शुरू होता है।") },
      { id: "email", label: L2("Email", "ईमेल"), req: false, type: "email",
        ok: (v) => !v || /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(v), why: L2("An email looks like name@example.com, with an @ and a dot.", "ईमेल ऐसा दिखता है: name@example.com, जिसमें @ और बिंदु होता है।") },
      { id: "cls", label: L2("Highest class passed", "पास की हुई सबसे ऊँची कक्षा"), req: true, type: "select", opts: ["", "8", "10", "12"],
        ok: (v) => !!v, why: L2("Choose a class from the list.", "सूची से कक्षा चुनो।") },
      { id: "job", label: L2("Job you want", "कौन सी नौकरी चाहिए"), req: true, type: "select", opts: ["", "Data entry operator", "Shop assistant", "Office helper", "Call centre"],
        ok: (v) => !!v, why: L2("Choose a job from the list.", "सूची से नौकरी चुनो।") },
      { id: "city", label: L2("City", "शहर"), req: false, type: "text", ok: () => true, why: L2("", "") },
      { id: "agree", label: L2("I confirm these details are correct", "मैं पुष्टि करता/करती हूँ कि जानकारी सही है"), req: true, type: "check",
        ok: (v) => v === true, why: L2("Tick the box to confirm.", "पुष्टि के लिए डिब्बे में टिक करो।") },
    ];
    const field = (f) => {
      const lab = `<label for="f_${f.id}" style="font-weight:800">${esc(P.tx(f.label))}${f.req ? ' <span style="color:#DC2626">*</span>' : ""}</label>`;
      if (f.type === "select") return `<div class="ff">${lab}<select class="inp" id="f_${f.id}">${f.opts.map((o) => `<option value="${esc(o)}">${o ? esc(o) : "—"}</option>`).join("")}</select><div class="fe" id="e_${f.id}"></div></div>`;
      if (f.type === "check") return `<div class="ff"><label style="display:flex;gap:12px;align-items:center;font-weight:800"><input type="checkbox" id="f_${f.id}" style="width:30px;height:30px"> ${esc(P.tx(f.label))} <span style="color:#DC2626">*</span></label><div class="fe" id="e_${f.id}"></div></div>`;
      return `<div class="ff">${lab}<input class="inp" id="f_${f.id}" type="${f.type}" autocomplete="off" spellcheck="false"><div class="fe" id="e_${f.id}"></div></div>`;
    };
    body.innerHTML = `<style>#jobForm{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:8px 14px}#jobForm h2,#jobForm>.btn,.ff:has([type=checkbox]){grid-column:1/-1;margin:0}.formgrid{display:grid;grid-template-columns:minmax(200px,1fr) 2.4fr;gap:14px;align-items:start}@media(max-width:760px){.formgrid{grid-template-columns:1fr}}.ff label{font-size:15px}.ff .inp{width:100%;min-height:40px;padding:5px 12px;font-size:16px}.fe{color:#B91C1C;font-weight:700;font-size:14px;line-height:1.3}.ff .inp.bad{border-color:#DC2626;background:#FEF2F2}.card-asha{background:#FEF3C7;border:3px dashed #F59E0B;border-radius:16px;padding:12px 16px;font-size:16px;line-height:1.65;overflow-wrap:anywhere}</style>
      <div class="formgrid"><div class="card-asha"><b>🪪 ${esc(P.tx(L2("Practice card: Asha", "अभ्यास कार्ड: आशा")))}</b><br>
        ${esc(P.tx(L2("Name", "नाम")))}: <b>${ASHA.name}</b><br>${esc(P.tx(L2("Born", "जन्म")))}: <b>15 March 2008</b><br>${esc(P.tx(L2("Mobile", "मोबाइल")))}: <b>${ASHA.phone}</b><br>
        Email: <b>${ASHA.email}</b><br>${esc(P.tx(L2("Passed", "पास")))}: <b>${esc(P.tx(L2("Class", "कक्षा")))} 12</b><br>${esc(P.tx(L2("Wants", "चाहिए")))}: <b>${ASHA.job}</b><br>${esc(P.tx(L2("City", "शहर")))}: <b>${ASHA.city}</b></div>
      <form id="jobForm" novalidate class="card"><h2 style="margin-top:0">📋 ${esc(P.tx(L2("Job application", "नौकरी का आवेदन")))}</h2>${F.map(field).join("")}
        <button class="btn" type="submit" style="width:100%">📨 Submit</button></form></div>`;
    let tries = 0;
    const val = (f) => { const el = P.$("#f_" + f.id, body); return f.type === "check" ? el.checked : el.value.trim(); };
    P.$("#jobForm", body).addEventListener("submit", (e) => {
      e.preventDefault(); tries++;
      let firstBad = null, bad = 0;
      for (const f of F) {
        const v = val(f), el = P.$("#f_" + f.id, body), msg = P.$("#e_" + f.id, body);
        const empty = f.type === "check" ? !v : !v;
        const wrong = (f.req && empty) || (!empty && !f.ok(v));
        el.classList.toggle("bad", wrong);
        msg.textContent = wrong ? (f.req && empty ? P.tx(L2("This is required.", "यह ज़रूरी है।")) + " " : "") + P.tx(f.why) : "";
        if (wrong) { bad++; if (!firstBad) firstBad = f; }
      }
      if (!firstBad) {
        ctx.run.detail = { form_tries: tries };
        ctx.run.mistakes += Math.min(tries - 1, 3);
        P.sound("ok"); P.confetti();
        body.querySelector("form").innerHTML = `<h2>✅ ${esc(P.tx(L2("Application sent!", "आवेदन भेज दिया!")))}</h2><p class="lead">${esc(P.tx(L2("Every required box was filled correctly.", "हर ज़रूरी खाना सही भरा गया।")))}</p>`;
        P.say(L2("All correct! The form is submitted. In real life, always check before you press Submit.", "सब सही! फ़ॉर्म जमा हो गया। असल में, Submit दबाने से पहले हमेशा जाँच लेना।"));
        ctx.unlock(true);
        return;
      }
      P.sound("bad");
      P.$("#f_" + firstBad.id, body).focus();
      P.say(L2(`${bad} box${bad > 1 ? "es need" : " needs"} fixing. First: ${firstBad.label.en}. ${firstBad.why.en}`, `${bad} खाने ठीक करने हैं। पहला: ${firstBad.label.hi}। ${firstBad.why.hi}`), { remember: false });
    });
    if (ctx.announce) P.say(step.say);
  }

  /* A4: write an email to a mock employer in an offline practice inbox. Rules decide pass/fail;
     the small model (if installed) only adds one tip. Nothing is sent anywhere. */
  function email(body, step, ctx) {
    const me = S.student.name.split(" ")[0];
    const MAILS = [
      { id: "hr", from: "Sharma Traders (HR)", addr: "hr@sharmatraders.example", subj: "Interview for Data Entry Operator", time: "10:15",
        text: L2(`Dear ${me},\n\nThank you for applying for the Data Entry Operator job. We would like to meet you for an interview on Monday at 11 AM at our office.\n\nPlease reply to confirm that you can come.\n\nRegards,\nNeha Sharma\nHR, Sharma Traders`,
                 `Dear ${me},\n\nThank you for applying for the Data Entry Operator job. We would like to meet you for an interview on Monday at 11 AM at our office.\n\nPlease reply to confirm that you can come.\n\nRegards,\nNeha Sharma\nHR, Sharma Traders`) },
      { id: "spam", from: "Lucky Winner!!!", addr: "prize@win-free.example", subj: "You won ₹10,00,000! Click now", time: "09:02", spam: true },
      { id: "school", from: "School Office", addr: "office@school.example", subj: "Holiday on Friday", time: "Yesterday",
        text: L2("Dear students, the school will be closed on Friday. Regards, School Office", "Dear students, the school will be closed on Friday. Regards, School Office") },
    ];
    body.innerHTML = `<style>.mail{display:grid;grid-template-columns:minmax(220px,320px) 1fr;gap:14px}.mlist button{display:block;width:100%;text-align:left;border:0;border-bottom:2px solid var(--line);background:#fff;padding:12px 14px;font-size:18px}
      .mlist button.unread b{color:var(--brand)}.mlist button.on{background:var(--brand-soft)}.mview{background:#fff;border:3px solid var(--line);border-radius:18px;padding:16px;min-height:300px;white-space:pre-wrap;font-size:19px;line-height:1.5}
      .mrow{display:flex;gap:10px;align-items:center;margin-bottom:10px}.mrow span{width:90px;font-weight:800}@media (max-width:760px){.mail{grid-template-columns:1fr}}</style>
      <div class="banner">📴 ${esc(P.tx(L2("Practice inbox: works offline, nothing is really sent.", "अभ्यास इनबॉक्स: बिना इंटरनेट के, कुछ भी सच में नहीं भेजा जाता।")))}</div>
      <div class="mail"><div class="card" style="padding:0;overflow:hidden"><div style="padding:12px 14px;font-weight:800">📥 Inbox</div>
        <div class="mlist">${MAILS.map((m) => `<button class="unread" data-m="${m.id}"><b>${esc(m.from)}</b><br><span>${esc(m.subj)}</span><br><small style="color:var(--muted)">${m.time}</small></button>`).join("")}</div></div>
        <div class="mview" id="mv">👈 ${esc(P.tx(L2("Click the email from Sharma Traders to open it.", "Sharma Traders वाले ईमेल पर क्लिक करके खोलो।")))}</div></div>`;
    const mv = P.$("#mv", body);
    let openedHr = false;
    body.querySelectorAll("[data-m]").forEach((b) => b.onclick = () => {
      body.querySelectorAll("[data-m]").forEach((x) => x.classList.remove("on")); b.classList.add("on"); b.classList.remove("unread");
      const m = MAILS.find((x) => x.id === b.dataset.m);
      if (m.spam) {
        ctx.run.mistakes++; P.sound("bad");
        mv.textContent = "⚠️ " + P.tx(L2("Careful! This is a fake prize email (spam). Never click links or send your details. Delete it and tell a teacher.", "सावधान! यह नकली इनाम वाला ईमेल (स्पैम) है। कभी लिंक पर क्लिक मत करो, अपनी जानकारी मत भेजो। इसे मिटाओ और टीचर को बताओ।"));
        P.say(L2("Careful! This is a fake prize email. Never click its links.", "सावधान! यह नकली इनाम वाला ईमेल है। इसके लिंक पर कभी क्लिक मत करो।"), { remember: false });
        return;
      }
      mv.innerHTML = `<div class="mrow"><span>From</span>${esc(m.from)} &lt;${esc(m.addr)}&gt;</div><div class="mrow"><span>Subject</span><b>${esc(m.subj)}</b></div><hr>${esc(P.tx(m.text))}
        ${m.id === "hr" ? `<div class="row" style="margin-top:14px;white-space:normal"><button class="btn" id="reply">↩️ ${esc(P.tx(L2("Write a reply", "जवाब लिखो")))}</button></div>` : ""}`;
      if (m.id === "hr") {
        if (!openedHr) { openedHr = true; P.say(L2("Read the email. They want you to confirm the interview. Click Write a reply.", "ईमेल पढ़ो। वे चाहते हैं कि तुम इंटरव्यू की पुष्टि करो। जवाब लिखो पर क्लिक करो।")); }
        P.$("#reply", mv).onclick = () => compose(m);
      }
    });
    function compose(m) {
      mv.style.whiteSpace = "normal";
      mv.innerHTML = `<div class="mrow"><span>To</span><input class="inp" value="${esc(m.addr)}" readonly style="min-height:48px;font-size:18px"></div>
        <div class="mrow"><span>Subject</span><input class="inp" id="es" autocomplete="off" style="min-height:48px;font-size:18px" placeholder="${esc(P.tx(L2("What is this email about?", "यह ईमेल किस बारे में है?")))}"></div>
        <textarea class="inp" id="eb" spellcheck="true" style="min-height:clamp(100px,19vh,240px);font-size:17px" placeholder="Dear Ms. Sharma,"></textarea>
        <div class="row" style="margin-top:12px"><button class="btn big" id="send">📨 Send</button></div><ul class="checks" id="ec"></ul><div id="tip"></div>`;
      P.say(L2("Write your reply. Add a subject, start with Dear Ms. Sharma, say thank you and that you will come on Monday, and end with Regards and your name.",
               "अपना जवाब लिखो। Subject लिखो, Dear Ms. Sharma से शुरू करो, धन्यवाद कहो और बताओ कि तुम सोमवार को आओगे, और आखिर में Regards और अपना नाम लिखो।"));
      P.$("#es", mv).focus();
      let tries = 0;
      P.$("#send", mv).onclick = async () => {
        tries++;
        const subj = P.$("#es", mv).value.trim(), text = P.$("#eb", mv).value.trim();
        const lines = text.split(/\n+/).map((x) => x.trim()).filter(Boolean), low = text.toLowerCase();
        const tail = lines.slice(-3).join(" ").toLowerCase();
        const bodyWords = text.split(/\s+/).filter(Boolean).length;
        const checks = [
          [subj.split(/\s+/).filter(Boolean).length >= 2 && !/^(hi|hello|hey|re:?)$/i.test(subj), L2("Subject: a few words, like Interview confirmation", "Subject: कुछ शब्द, जैसे Interview confirmation")],
          [/^(dear|respected|hello|good (morning|afternoon))\b/i.test(lines[0] || ""), L2("Greeting: start with Dear Ms. Sharma", "अभिवादन: Dear Ms. Sharma से शुरू करो")],
          [bodyWords >= 25 && /\bthank/.test(low) && /\b(interview|monday|come|attend|available|confirm)\b/.test(low), L2("Body: say thank you, and that you will come on Monday (25+ words)", "मुख्य भाग: धन्यवाद कहो, और कि तुम सोमवार को आओगे (25+ शब्द)")],
          [/\b(regards|sincerely|yours|thank you|thanks)\b/.test(tail) && tail.includes(me.toLowerCase()), L2(`Sign-off: Regards, then your name (${me})`, `अंत: Regards, फिर अपना नाम (${me})`)],
        ];
        const sms = /\b(u|ur|plz|pls|thx|tq|hii+)\b/i.test(text);
        P.$("#ec", mv).innerHTML = checks.map(([ok, l]) => `<li>${ok ? "✅" : "⬜"} ${esc(P.tx(l))}</li>`).join("") + (sms ? `<li>✏️ ${esc(P.tx(L2("Write full words: you, please, thanks (not u, plz, thx).", "पूरे शब्द लिखो: you, please, thanks (u, plz, thx नहीं)।")))}</li>` : "");
        const miss = checks.find((c) => !c[0]);
        if (miss) { ctx.run.mistakes++; P.sound("bad"); P.say(L2(`Almost! Fix this: ${miss[1].en}.`, `लगभग! इसे ठीक करो: ${miss[1].hi}।`)); return; }
        ctx.run.detail = { email_tries: tries, words: bodyWords };
        P.sound("ok"); P.confetti();
        P.say(L2("Your email is sent! It has a subject, a greeting, a clear message and a polite ending.", "तुम्हारा ईमेल चला गया! इसमें Subject, अभिवादन, साफ़ संदेश और अच्छा अंत है।"));
        P.$("#send", mv).disabled = true;
        ctx.unlock(false);
        const tip = await P.api.coach_tip("email", `Subject: ${subj}\n\n${text}`, S.lang); // optional, safety-checked
        if (tip && tip.text && mv.isConnected) P.$("#tip", mv).innerHTML = `<div class="fb">💡 ${esc(P.tx(tip.text))}</div>`;
      };
    }
    if (ctx.announce) P.say(step.say);
  }

  /* B3: mock interview. Three fixed questions, feedback after each, then one overall tip. */
  const QUESTIONS = [
    { q: "about", text: "Tell me about yourself.", hi: "अपने बारे में बताओ।" },
    { q: "why", text: "Why do you want this job?", hi: "तुम्हें यह नौकरी क्यों चाहिए?" },
    { q: "strength", text: "What are your strengths?", hi: "तुम्हारी खूबियाँ क्या हैं?" },
  ];
  function interview(body, step, ctx) {
    const canHear = S.caps && S.caps.stt.available;
    const results = [];
    let qi = 0;
    const ask = () => {
      const Q = QUESTIONS[qi];
      body.innerHTML = `<div class="dots" style="margin-bottom:10px">${QUESTIONS.map((_, k) => `<i class="${k < qi ? "done" : k === qi ? "on" : ""}"></i>`).join("")}</div>
        <div class="row" style="align-items:center;gap:18px"><div style="font-size:64px">🧑‍💼</div><div class="say-big" style="margin:0">“${esc(Q.text)}”<br><small class="lead">${esc(Q.hi)}</small></div></div>
        <div class="row" style="margin:16px 0"><button class="btn big" id="rec" style="background:#DC2626">🎤 ${esc(P.tx(L2("Tap and answer", "दबाओ और जवाब दो")))}</button></div>
        ${canHear ? "" : `<div class="banner">⌨️ ${esc(P.tx(L2("Speech engine not installed: type your answer.", "सुनने वाला इंजन नहीं है: अपना जवाब लिखो।")))}</div><textarea class="inp" id="typed" style="min-height:110px"></textarea><button class="btn" id="useTyped" style="margin-top:10px">✔ ${esc(P.tx(L2("Done", "हो गया")))}</button>`}
        <div id="out"></div>`;
      const done = (text, secs) => {
        const fb = speechFeedback(text, secs, Q.q);
        results.push(fb);
        P.$("#out", body).innerHTML = feedbackHtml(fb) + `<div class="row" style="margin-top:14px"><button class="btn ghost" id="again">🔁 ${esc(P.tx(L2("Try again", "फिर से")))}</button>
          <button class="btn big" id="nq" data-yes>${qi + 1 < QUESTIONS.length ? esc(P.tx(L2("Next question", "अगला सवाल"))) + " →" : "🏁 " + esc(P.tx(L2("Finish", "पूरा करो")))}</button></div>`;
        P.say(feedbackSay(fb));
        P.$("#again", body).onclick = () => { results.pop(); ask(); };
        P.$("#nq", body).onclick = () => { qi++; qi < QUESTIONS.length ? ask() : summary(); };
      };
      P.$("#rec", body).onclick = async () => {
        if (!canHear) { P.$("#typed", body).focus(); return; }
        const prev = S.lang; S.lang = "en"; const r = await P.listen({ raw: true, seconds: 45 }); S.lang = prev;
        if (r && r.text) { P.$("#you").textContent = `${P.L("you")}: “${r.text}”`; done(r.text, r.seconds || 0); }
      };
      if (!canHear) P.$("#useTyped", body).onclick = () => { const v = P.$("#typed", body).value.trim(); if (v) done(v, 0); };
      P.say(L2(`Question ${qi + 1}. ${Q.text}`, `सवाल ${qi + 1}। ${Q.text} मतलब, ${Q.hi}`));
    };
    const summary = () => {
      const avg = (k) => Math.round((results.reduce((a, r) => a + r[k], 0) / results.length) * 10) / 10;
      const fl = avg("fluency"), gr = avg("grammar");
      const tip = fl < gr ? L2("Overall tip: give longer answers. Use 3 sentences: who you are, what you can do, and why you want the job.", "कुल सलाह: लंबे जवाब दो। 3 वाक्य बोलो: तुम कौन हो, क्या कर सकते हो, और यह नौकरी क्यों चाहिए।")
        : gr < 4 ? L2("Overall tip: speak in short, simple sentences. Practise the better phrases shown after each answer.", "कुल सलाह: छोटे, आसान वाक्य बोलो। हर जवाब के बाद दिखाए गए बेहतर वाक्यों का अभ्यास करो।")
        : L2("Overall tip: great job! Smile, look at the interviewer, and speak with confidence.", "कुल सलाह: बहुत बढ़िया! मुस्कुराओ, इंटरव्यू लेने वाले की ओर देखो, और आत्मविश्वास से बोलो।");
      ctx.run.detail = { fluency: results.map((r) => r.fluency), grammar: results.map((r) => r.grammar) };
      ctx.run.mistakes += Math.max(0, Math.round(8 - fl - gr));
      body.innerHTML = `<div class="grid g2"><div class="card center"><b>${esc(P.tx(L2("Fluency", "प्रवाह")))}</b><h2>${fl} / 5</h2></div><div class="card center"><b>${esc(P.tx(L2("Grammar", "व्याकरण")))}</b><h2>${gr} / 5</h2></div></div>
        <div class="fb ok" style="margin-top:14px">🏆 ${esc(P.tx(tip))}</div>`;
      P.confetti(); P.sound("star"); P.say(tip); ctx.unlock(true);
    };
    body.innerHTML = `<div class="center"><div style="font-size:80px">🧑‍💼</div><button class="btn big pulse" id="startI" data-yes>▶ ${esc(P.tx(L2("Start the interview", "इंटरव्यू शुरू करो")))}</button></div>`;
    P.$("#startI", body).onclick = ask;
    if (ctx.announce) P.say(step.say);
  }

  /* Speaking (English): read aloud or introduce yourself. Uses offline speech recognition when installed. */
  function speak(body, step, ctx) {
    const canHear = S.caps && S.caps.stt.available;
    body.innerHTML = `${step.mode === "read" ? `<div class="words" id="w">${step.text.split(" ").map((w) => `<span>${esc(w)}</span>`).join(" ")}</div>` : `<div class="fb">🎙️ “Tell me about yourself.”</div>`}
      <div class="row" style="margin:16px 0"><button class="btn big" id="rec" style="background:#DC2626">🎤 ${esc(P.tx(L2("Tap and speak", "दबाओ और बोलो")))}</button></div>
      ${canHear ? "" : `<div class="banner">⌨️ ${esc(P.tx(L2("Speech engine not installed on this computer: type what you said instead.", "इस कंप्यूटर में सुनने वाला इंजन नहीं है: जो बोला वह टाइप करो।")))}</div><input class="inp" id="typed" autocomplete="off"><button class="btn" id="useTyped" style="margin-top:10px">✔ ${esc(P.tx(L2("Check", "जाँचो")))}</button>`}
      <div id="out"></div>`;
    let seconds = 0, tries = 0;
    const evaluate = (text) => {
      if (step.mode === "read") {
        tries++;
        const raw = step.text.split(" "), ref = norm(step.text), names = nameSlots(raw);
        const r = readCheck(ref, norm(text), names);
        P.$("#w", body).innerHTML = raw.map((w, i) => `<span class="${r.bad.has(i) ? "r" : r.soft.has(i) ? "o" : "g"}" data-i="${i}" title="🔊">${esc(w)}</span>`).join(" ");
        P.$("#w", body).querySelectorAll("span").forEach((sp) => sp.onclick = () => { const w = ref[+sp.dataset.i]; P.say({ en: w, hi: `«${w}»` }, { remember: false }); });
        const missed = [...r.bad].map((i) => ref[i]), q = missed.map((w) => `«${w}»`).join(", ");
        if (r.pass) {
          P.sound("ok"); P.confetti();
          P.say(!missed.length && !r.soft.size
            ? L2("Perfect! You read every word clearly.", "शाबाश! तुमने हर शब्द साफ़ पढ़ा।")
            : L2(`Very good! Almost perfect. Just say ${missed.concat([...r.soft].map((i) => ref[i])).join(", ")} a little more clearly.`,
              `बहुत अच्छा! लगभग सही। बस ${missed.concat([...r.soft].map((i) => ref[i])).map((w) => `«${w}»`).join(", ")} थोड़ा और साफ़ बोलना।`));
          ctx.unlock(true);
        } else if (tries === 1) {
          ctx.run.mistakes++;
          P.say(L2(`Good try! Listen and say after me: ${missed.join(", ")}. Now read the sentence again.`,
            `अच्छी कोशिश! सुनो और मेरे बाद बोलो: ${q}। अब पूरा वाक्य फिर से पढ़ो।`));
        } else if (tries === 2) {
          ctx.run.mistakes++;
          P.say(L2(`Read slowly, one word at a time: ${ref.join(" ... ")}. Tap a red word to hear it.`,
            `धीरे-धीरे, एक-एक शब्द पढ़ो: «${ref.join(" ... ")}»। लाल शब्द को दबाकर सुन भी सकते हो।`));
        } else {
          ctx.run.mistakes++;
          P.say(L2("You are getting better every time! Let us go on, and practise these words later.", "तुम हर बार बेहतर कर रहे हो! चलो आगे बढ़ते हैं, ये शब्द बाद में फिर अभ्यास करेंगे।"));
          ctx.unlock(false);
        }
      } else {
        const fb = speechFeedback(text, seconds, "about");
        P.$("#out", body).innerHTML = feedbackHtml(fb);
        P.say(feedbackSay(fb));
        ctx.run.detail = { fluency: fb.fluency, grammar: fb.grammar, wpm: fb.wpm || null, words: fb.words };
        ctx.run.mistakes += Math.max(0, 8 - fb.fluency - fb.grammar);
        ctx.unlock(true);
      }
    };
    const hear = async () => {
      if (!canHear) { P.$("#typed", body).focus(); return; }
      const prev = S.lang; // English practice: recognise English, with the sentence as spelling hints
      const read = step.mode === "read";
      S.lang = "en";
      let r;
      try { r = await P.listen({ raw: true, seconds: read ? Math.min(20, 6 + norm(step.text).length) : 30, mode: read ? "read" : "b2", expect: read ? [step.text] : [] }); }
      finally { S.lang = prev; }
      if (!r) return;
      if (!r.text) { P.say(L2("I could not hear you. Press the mic and read a little louder.", "मुझे सुनाई नहीं दिया। माइक दबाओ और थोड़ा ज़ोर से पढ़ो।")); return; }
      if (read && /[\u0900-\u097f]/.test(r.text)) { P.say(L2("Read the English words, please.", "यह वाक्य अंग्रेज़ी में पढ़ना है। ऊपर लिखे शब्द पढ़ो।")); return; }
      seconds = r.seconds || 0; P.$("#you").textContent = `${P.L("you")}: “${r.text}”`; evaluate(r.text);
    };
    P.$("#rec", body).onclick = hear;
    S.onMic = hear; // Didi's own mic button does the same thing on this step
    if (!canHear) P.$("#useTyped", body).onclick = () => { const v = P.$("#typed", body).value.trim(); if (v) evaluate(v); };
    if (ctx.announce) P.say(step.say);
  }


  /* ---------------------------------------------------------------- spoken English feedback (B2, B3)
     Rules only, so feedback is instant on a 4 GB laptop (BRD: under 10 seconds). */
  const PHRASES = {
    about: "I am a hardworking student, and I enjoy learning new computer skills.",
    why: "I want this job because I like working carefully on the computer, and I want to learn.",
    strength: "My strength is that I am punctual, and I learn new things quickly.",
  };
  const NEEDS = {
    about: [[/\b(name|i am|i'm)\b/i, L2("Say your name.", "अपना नाम बताओ।")], [/\b(class|school|study|studied|passed|college)\b/i, L2("Say which class or school you are in.", "बताओ तुम कौन सी कक्षा या स्कूल में हो।")]],
    why: [[/\b(because|so that|as i|since)\b/i, L2("Give a reason with the word because.", "because शब्द के साथ कारण बताओ।")]],
    strength: [[/\b(strength|strong|good at|i can|i am good|quick|punctual|hardworking|honest)\b/i, L2("Name one strength, like: I am punctual.", "एक खूबी बताओ, जैसे: I am punctual.")]],
  };
  const FILLERS = /\b(um+|uh+|hmm+|matlab|actually|basically|you know|like like)\b/gi;
  function speechFeedback(text, seconds, q) {
    const words = text.split(/\s+/).filter(Boolean), n = words.length;
    const fillers = (text.match(FILLERS) || []).length;
    const wpm = seconds > 2 ? Math.round(n / (seconds / 60)) : 0;
    let fluency = n < 8 ? 1 : n < 15 ? 2 : n < 25 ? 3 : n < 40 ? 4 : 5;
    if (fillers >= 3) fluency--;
    if (wpm && (wpm < 60 || wpm > 180)) fluency--;
    const fixes = grammarTips(text);
    let grammar = 5 - Math.min(4, fixes.length);
    if (n < 6) grammar = Math.min(grammar, 3);
    const missing = (NEEDS[q] || []).filter(([re]) => !re.test(text)).map(([, m]) => m);
    const pace = !wpm ? null : wpm < 60 ? L2("You spoke very slowly. Try a little faster.", "तुम बहुत धीरे बोले। थोड़ा तेज़ बोलो।") : wpm > 180 ? L2("You spoke very fast. Slow down a little.", "तुम बहुत तेज़ बोले। थोड़ा धीरे बोलो।") : L2("Your speed was good.", "तुम्हारी गति अच्छी थी।");
    return { words: n, wpm, fluency: Math.max(1, Math.min(5, fluency)), grammar: Math.max(1, grammar), fixes, missing, pace, phrase: PHRASES[q] || PHRASES.about, fillers };
  }
  const stars5 = (k) => `${"★".repeat(k)}<span class="off">${"★".repeat(5 - k)}</span>`;
  function feedbackHtml(fb) {
    return `<div class="grid g2" style="margin-top:12px"><div class="card center"><b>${esc(P.tx(L2("Fluency", "प्रवाह")))}</b><div class="stars" style="font-size:34px">${stars5(fb.fluency)}</div></div>
      <div class="card center"><b>${esc(P.tx(L2("Grammar", "व्याकरण")))}</b><div class="stars" style="font-size:34px">${stars5(fb.grammar)}</div></div></div>
      ${fb.fixes.map((f) => `<div class="fb warn">✏️ <s>${esc(f[0])}</s> → <b>${esc(f[1])}</b></div>`).join("")}
      ${fb.missing.map((m) => `<div class="fb warn">➕ ${esc(P.tx(m))}</div>`).join("")}
      ${fb.pace ? `<div class="fb">⏱️ ${esc(P.tx(fb.pace))}${fb.wpm ? ` (${fb.wpm} ${esc(P.tx(L2("words per minute", "शब्द प्रति मिनट")))})` : ""}</div>` : ""}
      <div class="fb ok">💬 ${esc(P.tx(L2("A better way to say it:", "इसे बेहतर ऐसे बोलो:")))} <b>“${esc(fb.phrase)}”</b></div>`;
  }
  function feedbackSay(fb) {
    const first = fb.fixes[0], miss = fb.missing[0];
    const en = [fb.fluency + fb.grammar >= 8 ? "Very good answer!" : "Good try!",
      first ? `Instead of ${first[0]}, say ${first[1]}.` : miss ? miss.en : fb.words < 15 ? "Next time, say a little more." : "Your English was clear.",
      `Try this: ${fb.phrase}`].join(" ");
    const hi = [fb.fluency + fb.grammar >= 8 ? "बहुत अच्छा जवाब!" : "अच्छी कोशिश!",
      first ? `${first[0]} की जगह ${first[1]} बोलो।` : miss ? miss.hi : fb.words < 15 ? "अगली बार थोड़ा और बोलो।" : "तुम्हारी अंग्रेज़ी साफ़ थी।",
      `ऐसे बोलकर देखो: ${fb.phrase}`].join(" ");
    return L2(en, hi);
  }

  /* ---------------------------------------------------------------- finish */
  async function finish(lesson, run) {
    const stars = run.mistakes <= 1 ? 3 : run.mistakes <= 4 ? 2 : 1;
    const lvDone = (prog) => lesson.level.lessons.every((l) => prog[l.id] && prog[l.id].status === "done");
    let newBadge = false, fresh = false;
    if (!run.saved) {
      run.saved = true; const before = lvDone(S.progress || {}); const had = S.progress && S.progress[lesson.id] && S.progress[lesson.id].status === "done" ? S.progress[lesson.id].stars : 0;
      await P.api.record(S.student.id, lesson.id, true, stars, Object.assign({ mistakes: run.mistakes, helped: !!run.helped }, run.detail)); S.progress = await P.api.progress(S.student.id);
      newBadge = !before && lvDone(S.progress); fresh = Math.max(0, stars - had);
    }
    const all = lesson.level.cls ? lesson.level.lessons : P.allLessons(), idx = all.findIndex((l) => l.id === lesson.id), next = all[idx + 1];
    P.$("#app").innerHTML = `<div class="done-wrap"><div class="stars big-stars" id="bigStars">${[0, 1, 2].map((k) => `<span class="${k < stars ? "on" : "off"}" style="--i:${k}">★</span>`).join("")}</div>
      <h1>🎉 ${esc(P.tx(L2("Lesson complete!", "पाठ पूरा हुआ!")))}</h1><p class="lead">${esc(P.tx(lesson.title))}</p>
      <div class="card" style="max-width:640px;margin:0 auto"><h2>${esc(P.tx(L2("Was it easy?", "क्या यह आसान था?")))}</h2>
      <div class="faces" id="faces">${[["😟", 1], ["😐", 2], ["😀", 3]].map(([f, v]) => `<button data-f="${v}">${f}</button>`).join("")}</div></div>
      <div class="row" style="justify-content:center;margin-top:24px"><button class="btn ghost" id="again">🔁 ${esc(P.tx(L2("Do it again", "फिर से करो")))}</button>
      ${next ? `<button class="btn big pulse" id="nextL" data-next>${next.icon} ${esc(P.tx(next.title))} →</button>` : ""}</div></div>`;
    P.confetti(); P.sound("star");
    P.$("#faces").querySelectorAll("button").forEach((b) => b.onclick = () => {
      if (window.PragyaVoice) window.PragyaVoice.stop();
      P.api.rate(S.student.id, lesson.id, +b.dataset.f);
      P.sound("ok");
      P.$("#faces").innerHTML = `<p class="lead">🙏 ${esc(P.tx(L2("Thank you!", "धन्यवाद!")))}</p>`;
      P.say(L2("Thank you!", "धन्यवाद!"), { remember: false });
    });
    P.$("#again").onclick = () => { if (window.PragyaVoice) window.PragyaVoice.stop(); S.run = null; P.go("lesson", { id: lesson.id }); };
    if (next) P.$("#nextL").onclick = () => { if (window.PragyaVoice) window.PragyaVoice.stop(); S.run = null; P.go("lesson", { id: next.id }); };
    P.mood("happy", 2500);
    setTimeout(() => { if (fresh) P.starBurst(P.$("#bigStars"), fresh); setTimeout(() => P.refreshStats(), 1300); }, 700);
    P.say(L2(`Lesson complete! You got ${stars} stars. If you liked it, tap the happy face!`, `पाठ पूरा हुआ! तुम्हें ${stars} स्टार मिले। अगर अच्छा लगा तो हँसते चेहरे पर दबाओ, या कोई चेहरा चुनो!`))
      .then(async () => {
        if (newBadge && S.screen === "lesson") P.badge(lesson.level);
        if (!P.award || !fresh && !newBadge && run.badged) return;
        run.badged = true; // the mini-win: badges for what the child just did
        await P.award("first_lesson");
        if (lesson.steps.some((st) => st.kind === "real")) await P.award("first_real");
        if (!run.helped && run.mistakes === 0) await P.award("no_help");
        if (run.mistakes >= 3) await P.award("brave");
        if (S.student) P.checkBadges(await P.api.learner_summary(S.student.id));
      });
    P.setChips([{ icon: "➡️", label: L2("Next lesson", "अगला पाठ"), cmd: "next" }]);
  }

  /* ---------------------------------------------------------------- helpers */
  function lev(a, b) { const m = a.length, n = b.length; const d = Array.from({ length: m + 1 }, (_, i) => [i, ...Array(n).fill(0)]); for (let j = 1; j <= n; j++) d[0][j] = j; for (let i = 1; i <= m; i++) for (let j = 1; j <= n; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); return d[m][n]; }
  function norm(s) { return s.toLowerCase().replace(/[^\p{L}\p{N}' ]/gu, " ").split(/\s+/).filter(Boolean); }
  /* Reading aloud is checked like a kind teacher would, not letter by letter:
     "6" is "six", "Ria" is "Riya", "willage" is "village" (Indian accents and recogniser spellings),
     a name may be the child's own name, and a missed "a" or "the" alone does not fail the reading. */
  const NUM = { 0: "zero", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve", "1st": "first", "2nd": "second", "3rd": "third" };
  const SMALL = new Set(["a", "an", "the", "is", "am", "are", "in", "on", "at", "to", "of", "and"]);
  const sound = (w) => (NUM[w] || w).replace(/'/g, "").replace(/ph/g, "f").replace(/w/g, "v").replace(/z/g, "j").replace(/th/g, "t")
    .replace(/ck/g, "k").replace(/ee|ea|ie/g, "i").replace(/oo|ou/g, "u").replace(/y/g, "i").replace(/h/g, "").replace(/(.)\1+/g, "$1");
  function lev(a, b) {
    const d = Array.from({ length: a.length + 1 }, (_, i) => [i]);
    for (let j = 1; j <= b.length; j++) d[0][j] = j;
    for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    return d[a.length][b.length];
  }
  function sameWord(a, b) {
    if (a === b) return true;
    const x = sound(a), y = sound(b);
    if (x === y) return true;
    const n = Math.max(x.length, y.length);
    return n >= 4 && lev(x, y) <= (n >= 7 ? 2 : 1);
  }
  /** Positions of names in the sentence (capitalised, not first, not "I"): any one word there is fine. */
  function nameSlots(raw) {
    const out = new Set();
    raw.forEach((w, i) => { const c = w.replace(/[^\p{L}]/gu, ""); if (i > 0 && c && c !== "I" && /^\p{Lu}/u.test(c) && !/[.!?]$/.test(raw[i - 1])) out.add(i); });
    return out;
  }
  /** {bad, soft, pass}: bad = words to practise, soft = small words missed (orange), pass = good enough. */
  function readCheck(ref, hyp, names) {
    hyp = hyp.flatMap((w) => (/^[a-z]\d+$/.test(w) ? [w.slice(1)] : [w])); // "A6" -> "6"
    const bad = alignBad(ref, hyp, names), soft = new Set();
    for (const i of [...bad]) if (SMALL.has(ref[i])) { bad.delete(i); soft.add(i); }
    const content = ref.filter((w, i) => !SMALL.has(w) && !names.has(i)).length || 1;
    const order = (set) => new Set([...set].sort((x, y) => x - y)); // practise words in sentence order
    return { bad: order(bad), soft: order(soft), pass: bad.size <= Math.floor(content / 6) && soft.size <= Math.max(1, Math.floor(ref.length / 5)) };
  }
  function alignBad(ref, hyp, names) {
    const m = ref.length, n = hyp.length, d = Array.from({ length: m + 1 }, (_, i) => [i, ...Array(n).fill(0)]);
    const cost = (i, j) => (names && names.has(i)) || sameWord(ref[i], hyp[j]) ? 0 : 1;
    for (let j = 1; j <= n; j++) d[0][j] = j;
    for (let i = 1; i <= m; i++) for (let j = 1; j <= n; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost(i - 1, j - 1));
    const bad = new Set(); let i = m, j = n;
    while (i > 0 || j > 0) {
      if (i > 0 && j > 0 && d[i][j] === d[i - 1][j - 1] + cost(i - 1, j - 1)) { if (cost(i - 1, j - 1)) bad.add(i - 1); i--; j--; }
      else if (i > 0 && d[i][j] === d[i - 1][j] + 1) { bad.add(i - 1); i--; } else j--;
    }
    return bad;
  }
  const RULES = [
    [/\bmyself ([a-z]+)/i, (m) => [m[0], `My name is ${m[1]}`]],
    [/\bi am study(ing)? in\b/i, (m) => [m[0], "I study in"]],
    [/\bwant become\b/i, (m) => [m[0], "want to become"]],
    [/\blike to playing\b/i, (m) => [m[0], "like to play"]],
    [/\bgood in\b/i, (m) => [m[0], "good at"]],
    [/\bi am belong(s)? to\b/i, (m) => [m[0], "I am from"]],
    [/\bmy hobby is ([a-z]+) /i, (m) => (/ing$/.test(m[1]) ? null : [m[0].trim(), `my hobby is ${m[1]}ing`])],
    [/\bi am having\b/i, (m) => [m[0], "I have"]],
    [/\bi am knowing\b/i, (m) => [m[0], "I know"]],
    [/\bdid (went|came|saw|did|ate|wrote)\b/i, (m) => [m[0], { went: "went", came: "came", saw: "saw", did: "did", ate: "ate", wrote: "wrote" }[m[1].toLowerCase()]]],
    [/\b(he|she|it) don't\b/i, (m) => [m[0], `${m[1]} doesn't`]],
    [/\bmore better\b/i, (m) => [m[0], "better"]],
    [/\bsince (\d+|two|three|four|five) (years|months)\b/i, (m) => [m[0], `for ${m[1]} ${m[2]}`]],
    [/\bdiscuss about\b/i, (m) => [m[0], "discuss"]],
    [/\bmy good name\b/i, (m) => [m[0], "my name"]],
    [/\bmy native (place )?is\b/i, (m) => [m[0], "my hometown is"]],
    [/\bi am (\d+|fifteen|sixteen|seventeen|eighteen) years\b(?! old)/i, (m) => [m[0], `${m[0]} old`]],
    [/\bi want to do job\b/i, (m) => [m[0], "I want to work"]],
  ];
  function grammarTips(t) { const out = []; for (const [re, f] of RULES) { const m = t.match(re); if (m) { const r = f(m); if (r && out.length < 4) out.push(r); } } return out; }
  P._test = { lev, alignBad, norm, grammarTips, speechFeedback };
})();
