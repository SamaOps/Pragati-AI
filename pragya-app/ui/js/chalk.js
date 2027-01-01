/* Chalk lessons: Didi explains at a blackboard. Each word is written as she says it (V.progress in voice.js tells
   where her voice is), small chalk drawings appear, and at "your turn" she stops and waits for the child's
   answer (tap or voice). What is taught is on the board only; the footer keeps the conversation ("समझ आया?",
   her answers, what the child can do), so nothing is shown twice. Everything is drawn live from the lesson's own words: it works offline, in
   Hindi and English, and weighs nothing next to a video.

   Every lesson's teaching steps use it by themselves (P.chalkTalk for "talk", P.chalkPoints for "points"),
   built from the content that is already there; quizzes, games and tasks keep their own screens. Nothing is
   stored: the lesson flow, progress and the database are the same as before. A child (or teacher) can switch
   to the plain view with the button in the footer; that choice is remembered on this laptop.

   An authored step { kind: "board", beats: [...] } (P.chalkStep). Each beat (all fields optional):
     say      { en, hi }            what Didi says (captions come with it)
     write    [line, ...]           lines to write while she speaks; a line is "text", {en,hi} or
                                    { t, c: "y|p|b|g|w", ring: "part to circle", good: true, big: true, speak }
     after    true                  write only after she has said it (an answer is never shown before it is said)
     doodle   "question|bulb|star|tick|arrow|smile|heart|shield"
     clear    true                  the duster wipes the board first
     look     true                  "stop and look": the last circled part pulses
     cheer    true                  confetti and a happy Didi
     pause    seconds               a short beat after the line
     ask      { options: [{ id, label, words }], answer, right: beat, hint: beat }   your turn
*/
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc, V = window.PragyaVoice;
  const L2 = (en, hi) => ({ en, hi });
  const tx = (t) => (t == null ? "" : typeof t === "string" ? t : P.tx(t));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const reduce = () => window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // (with the voice off her line is held too, but the board must go on, to be read)
  const paused = () => !!(V && V.isPaused && V.isPaused() && !V.isMuted());
  /** Wait while the child has paused Didi: the chalk waits with her voice. */
  const whilePaused = async (alive) => { while (paused() && alive()) await sleep(150); };

  const KEY = "pragya.chalk";
  P.chalkOn = () => { try { return localStorage.getItem(KEY) !== "off"; } catch (e) { return true; } };
  P.setChalk = (on) => { try { localStorage.setItem(KEY, on ? "on" : "off"); } catch (e) {} };

  const DOODLES = {
    question: '<path d="M30 34c0-14 30-14 30 2 0 12-15 12-15 26"/><path d="M45 78v2"/>',
    bulb: '<path d="M45 14c-16 0-26 12-26 25 0 10 7 15 10 22h32c3-7 10-12 10-22 0-13-10-25-26-25z"/><path d="M33 70h24M35 79h20"/><path d="M45 8V2M16 18l-5-4M74 18l5-4"/>',
    star: '<path d="M45 8l10 24 26 2-20 17 7 26-23-14-23 14 7-26L9 34l26-2z"/>',
    tick: '<path d="M14 48l20 20 42-46"/>',
    arrow: '<path d="M8 45h70M58 25l20 20-20 20"/>',
    smile: '<circle cx="45" cy="45" r="34"/><path d="M31 37v2M59 37v2M28 54c9 12 25 12 34 0"/>',
    heart: '<path d="M45 76C10 52 10 22 30 18c8-2 13 4 15 9 2-5 7-11 15-9 20 4 20 34-15 58z"/>',
    shield: '<path d="M45 8l30 10v22c0 20-13 34-30 42C28 74 15 60 15 40V18z"/><path d="M32 44l10 10 18-20"/>',
  };
  /** Text for the board: English words in a Hindi line («RAM») become tappable chalk words. */
  const chalkText = (t) => {
    const s = tx(t).replace(/\{name\}/g, (S.student && S.student.name) || ""), parts = s.split(/«([^»]+)»/);
    return parts.map((p, i) => (i % 2 ? `<span class="cb-word" data-w="${esc(p)}">${esc(p)}</span>` : esc(p))).join("");
  };
  /** A lesson's text as the sentences of the language on screen: one chalk line each. */
  P.chalkSentences = (msg) => tx(msg).split(/(?<=[।!?])\s+|(?<=\.)\s+(?=[A-Z\u0900-\u097F«"])/).map((x) => x.trim()).filter(Boolean);
  const LOOK = L2("Look at the board and listen 👆", "बोर्ड पर देखो और सुनो 👆");
  const IDLE = L2("Tap any line on the board to hear it again. Want to ask something? Tap me!", "बोर्ड की कोई भी लाइन दबाओ, मैं फिर से पढ़ूँगी। कुछ पूछना हो तो मुझे दबाओ!");
  const note = (m) => { const c = P.$("#cap"); if (c) c.textContent = tx(m); };

  /** The board itself: lines, chalk stick, doodles and a small Didi. Returns what a step needs to teach on it. */
  function makeBoard(body, o = {}) {
    const gen = (body._chalkGen = (body._chalkGen || 0) + 1);
    const screen = o.screen || S.screen;
    const alive = () => body.isConnected && body._chalkGen === gen && S.screen === screen;
    body.innerHTML = `<div class="chalk${o.pic ? " has-pic" : ""}${o.points ? " pts-on" : ""}">
      <div class="cb-board">
        <div class="cb-lines"></div>
        ${o.pic ? `<div class="cb-pic">${o.pic}</div>` : ""}
        <div class="cb-doodle" aria-hidden="true"></div>
        <span class="cb-stick" aria-hidden="true"></span>
        ${o.pic ? "" : `<div class="cb-didi" aria-hidden="true"><span class="face-holder" data-pragya-face></span></div>`}
        <div class="cb-tray" aria-hidden="true"><i></i><i class="p"></i></div>
      </div>
      <div class="cb-opts"></div>
    </div>`;
    const board = P.$(".cb-board", body), lines = P.$(".cb-lines", body), stick = P.$(".cb-stick", body);
    const doodleBox = P.$(".cb-doodle", body), opts = P.$(".cb-opts", body), didi = P.$(".cb-didi", body);
    // "Again" in the footer (or by voice) teaches this board again from its first line
    P.boardAgain = () => { if (!o.again || !alive()) return false; S.page = (S.page || 0) + 1; P.stopTalking(); o.again(); return true; };
    let busy = 0;

    /** true when she said it to the end; false when something else (a question, the mic) stopped her. */
    const say = async (msg, opt = {}) => {
      if (!msg || !alive()) return true;
      if (didi) didi.classList.add("talk");
      let ok = true;
      try { ok = await P.say(msg, { remember: false, caption: opt.onBoard ? LOOK : null, next: opt.next }); } finally { if (didi) didi.classList.remove("talk"); }
      await whilePaused(alive);
      return ok !== false;
    };
    // Tap a line (or an English word in it) and Didi says it again; not while she is still teaching it.
    lines.addEventListener("click", (e) => {
      if (busy) return;
      const w = e.target.closest(".cb-word");
      if (w) { say({ en: w.dataset.w, hi: `«${w.dataset.w}»` }, { onBoard: true }); return; }
      const ln = e.target.closest(".cb-line");
      if (ln && ln._speak) { ln.classList.add("hear"); say(ln._speak, { onBoard: true }).then(() => { ln.classList.remove("hear"); }); }
    });
    // A full board: the writing gets a little smaller, then the board scrolls. Nothing taught is ever wiped away.
    let size = 1;
    const setSize = (s) => { size = s; board.style.setProperty("--fs", s); };
    const fit = () => {
      while (size > 0.62 && lines.scrollHeight > lines.clientHeight + 2) setSize(Math.round((size - 0.04) * 100) / 100);
      lines.scrollTop = lines.scrollHeight;
    };
    const refit = () => { setSize(1); fit(); }; // more room now: write as big as fits
    /** A line, ready to be written: each word is its own piece, hidden until its turn. */
    const build = (ln) => {
      const v = typeof ln === "string" || (ln && (ln.en || ln.hi) && !ln.t) ? { t: ln } : ln;
      let html = chalkText(v.t);
      if (v.pre) html = `<span class="cb-pre">${esc(tx(v.pre))}</span> ` + html;
      const ring = v.ring && tx(v.ring);
      if (ring && html.includes(esc(ring))) html = html.replace(esc(ring), `<span class="cb-ring">${esc(ring)}</span>`);
      const el = document.createElement("div");
      el.className = `cb-line c-${v.c || "w"}${v.good ? " good" : ""}${v.big ? " big" : ""}${v.small ? " small" : ""}`;
      el.innerHTML = `<span class="cb-txt">${html}</span>`;
      if (v.speak !== false) {
        el._speak = v.speak || v.t; el.tabIndex = 0; el.setAttribute("role", "button");
        el.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); el.click(); } };
      }
      const words = [], walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), texts = [];
      while (walk.nextNode()) texts.push(walk.currentNode);
      for (const n of texts) {
        const said = !n.parentElement.closest(".cb-pre"), f = document.createDocumentFragment();
        for (const part of n.textContent.split(/(\s+)/)) {
          if (!part) continue;
          if (/^\s+$/.test(part)) { f.appendChild(document.createTextNode(part)); continue; }
          const s = document.createElement("span"); s.className = "cw"; s.textContent = part; f.appendChild(s);
          words.push({ s, el, said, len: part.length, fast: v.fast });
        }
        n.replaceWith(f);
      }
      if (words.length) words[words.length - 1].last = v;
      return words;
    };
    /** One word in chalk, with the stick running along it. */
    const show = (w) => {
      if (!w.el.isConnected) { lines.appendChild(w.el); fit(); }
      w.s.classList.add("on");
      if (!reduce()) {
        const ms = Math.max(110, Math.min(380, w.len * 42));
        w.s.animate([{ clipPath: "inset(-20% 100% -20% 0)" }, { clipPath: "inset(-20% -10% -20% 0)" }], { duration: ms, easing: "linear" });
        const b = board.getBoundingClientRect(), r = w.s.getBoundingClientRect();
        stick.style.transitionDuration = ms + "ms";
        stick.style.transform = `translate(${r.right - b.left - board.clientLeft}px,${r.bottom - b.top - board.clientTop - r.height * 0.25}px) rotate(-28deg)`;
        stick.classList.add("on");
      }
      if (w.last) {
        w.el.querySelectorAll(".cb-ring").forEach((x) => x.classList.add("on"));
        if (w.last.good) w.el.classList.add("under");
      }
    };
    /** Write lines. With `talk` (the promise of her saying these very words) each word waits for her voice;
        without it they are written at a hand's pace. */
    const write = async (list, talk) => {
      const words = [].concat(list || []).flatMap(build);
      const total = words.reduce((a, w) => a + (w.said ? w.len + 1 : 0), 0) || 1;
      let at = 0; for (const w of words) { w.at = at / total; if (w.said) at += w.len + 1; }
      let over = !talk, rush = false;
      // Her voice has ended: the last word or two follow at once. If it ended early (stopped, or no sound on this
      // laptop) the rest is written at a pace the child can read, never poured onto the board.
      if (talk) talk.then(() => { over = true; rush = words.length - k <= 3; });
      let k = 0;
      while (k < words.length && alive()) {
        if (paused()) { await sleep(80); continue; }
        if (!over) {
          const f = V.progress();
          if (f > 0) while (k < words.length && words[k].at <= f) show(words[k++]);
          await sleep(45);
        } else { // no voice to follow (or it is off, or was stopped): keep a pace the child can read
          const w = words[k++]; show(w);
          await sleep(reduce() ? 0 : rush ? 45 : talk ? 190 : w.fast ? 90 : 170);
        }
      }
      stick.classList.remove("on");
    };
    const doodle = (name) => {
      doodleBox.innerHTML = name && DOODLES[name] ? `<svg viewBox="0 0 90 90" class="dd dd-${name}">${DOODLES[name]}</svg>` : "";
    };
    const wipe = async () => {
      if (!lines.children.length) return;
      board.classList.add("wiping");
      await sleep(reduce() ? 0 : 600);
      lines.innerHTML = ""; doodle(null);
      board.classList.remove("wiping"); setSize(1);
    };
    const cheer = () => {
      P.confetti && P.confetti();
      if (didi) { window.PragyaMascot && window.PragyaMascot.mood(P.$(".face-holder", didi), "happy", 1800); didi.classList.add("hop"); setTimeout(() => didi.classList.remove("hop"), 900); }
    };
    /** Say and write together. opt.same: the lines are the very words she says, so each is written as it is said.
        Resolves to false when she was stopped before the end (then the lines are still written, silently). */
    const teach = async (msg, list, opt = {}) => {
      if (!alive()) return false;
      busy++; board.classList.add("busy");
      try {
        let ok = true;
        if (opt.after) { ok = await say(msg); await write(list); }
        else { const talk = say(msg, { onBoard: opt.same, next: opt.next }); await write(list, opt.same ? talk : null); ok = await talk; }
        return ok && alive();
      } finally { if (!--busy) board.classList.remove("busy"); }
    };
    return { board, lines, opts, didi, alive, say, write, refit, doodle, wipe, cheer, teach };
  }

  /** The board writes the topic's name itself, so the page heading does not repeat it: the goal takes its place. */
  const quietHead = (step) => {
    const h = P.$(".lesson-top h1"); if (!h || !step.title) return;
    if (h.textContent.trim() !== tx(step.title).trim()) return;
    if (step.goal) { h.className = "cb-goal"; h.textContent = `🎯 ${tx(step.goal)}`; h.title = tx(step.goal); } else h.classList.add("hidden");
  };

  /** What she says when the child taps Next: made ready while she still talks, so the next board starts at once. */
  const nextStep = (ctx) => { const s = ctx.lesson && ctx.lesson.steps[ctx.idx + 1]; return s && s.say ? [s.say] : []; };

  /** Pick a chalk drawing that fits the words. */
  const doodleFor = (step) => {
    const t = (tx(step.say) + " " + tx(step.title || "")).toLowerCase();
    if (/safe|password|otp|सुरक्ष|पासवर्ड|ख़तर|खतर/.test(t)) return "shield";
    if (/rule|नियम|याद रख|remember/.test(t)) return "star";
    if (/\?/.test(t)) return "question";
    return "bulb";
  };

  /* ------------------------------------------------ a "talk" step of any lesson, on the board */
  P.chalkTalk = function (body, step, ctx) {
    const stage = body.parentElement; if (stage) stage.classList.add("chalk-on");
    quietHead(step);
    const pic = step.scene || step.pic ? `<div class="pic">${P.pic(step.scene || step.pic, { highlight: step.highlight })}</div>` : "";
    const b = makeBoard(body, { pic, again: () => P.chalkTalk(body, step, Object.assign({}, ctx, { announce: true })) });
    S.lastSay = step.say;
    ctx.unlock(false); // a quick reader can go on at once, as before
    if (!ctx.announce) note(IDLE);
    (async () => {
      let on = ctx.announce; // she is teaching aloud; false once something stopped her: then the rest is only written
      const speakEx = (x) => ({ en: x.en, hi: `«${x.en}»` });
      const after = (step.rule ? (step.rule.examples || []).map(speakEx) : step.example ? [step.example] : []).concat(nextStep(ctx));
      const idea = P.chalkSentences(step.say).map((s) => ({ t: s, fast: !on }));
      if (!pic) b.doodle(doodleFor(step));
      if (step.title) await b.write({ t: step.title, c: "y", big: true, fast: true });
      if (!step.rule || on) on = on ? await b.teach(step.say, idea, { same: true, next: after }) : (await b.write(idea), false);
      if (!b.alive()) return;
      if (step.rule) { // a grammar rule: first the idea, then a clean board with the rule and its examples
        const r = step.rule;
        if (b.lines.children.length) { await sleep(500); await b.wipe(); b.doodle("star"); }
        await b.write([{ t: r.title, c: "y", fast: true }].concat(r.formula ? [{ t: r.formula, speak: false, fast: true }] : []));
        for (const x of r.examples || []) {
          const line = { t: x.en, pre: "🔊", c: "b", speak: speakEx(x), fast: true };
          if (on) on = await b.teach(line.speak, line, { same: true, next: after }); else await b.write(line);
        }
        if (r.tip) await b.write({ t: r.tip, pre: "💡", c: "p", small: true, fast: true });
      } else if (step.example) {
        const line = { t: step.example, pre: L2("Example:", "जैसे:"), c: "b", small: true, fast: true };
        if (on) on = await b.teach(step.example, line, { same: true, next: after }); else await b.write(line);
      }
      if (!b.alive() || !on) return;
      note(IDLE);
      if (P.talkFollowUp) P.talkFollowUp(step, ctx);
    })();
  };

  /* ------------------------------------------------ "key points" of a class topic, one at a time on the board */
  P.chalkPoints = function (body, step, ctx) {
    const stage = body.parentElement; if (stage) stage.classList.add("chalk-on");
    quietHead(step);
    const last = step.points.length;
    // code or a worked example stays pinned beside the writing, as it is (it is not lesson text: nothing in it is replaced)
    const pic = step.code ? `<pre class="cb-code" tabindex="0">${esc(step.code)}</pre>` : "";
    const b = makeBoard(body, { points: true, pic, again: () => P.chalkPoints(body, step, Object.assign({}, ctx, { announce: true })) });
    let seen = 0, busy = false;
    const drawBtn = () => {
      b.opts.innerHTML = seen < last ? `<button class="cb-next" id="cbNextPt">▶ ${esc(tx(L2(`Next point (${seen + 1}/${last})`, `अगली बात (${seen + 1}/${last})`)))}</button>` : "";
      const n = P.$("#cbNextPt", body); if (n) n.onclick = () => openNext();
    };
    const openNext = async () => {
      if (busy || seen >= last || !b.alive()) return;
      busy = true; b.opts.innerHTML = "";
      const i = seen++;
      P.sound("pop");
      S.explain = null; P.setExplain({ say: step.points[i], simple: step.simple, example: step.example, topic: step.title && step.title.en });
      const ok = await b.teach(step.points[i], { t: step.points[i], pre: `${i + 1}.`, c: ["w", "b"][i % 2] }, { same: true, next: i + 1 < last ? step.points[i + 1] : nextStep(ctx) });
      busy = false;
      if (!b.alive()) return;
      if (seen === last) { b.doodle("tick"); P.$(".chalk", body).classList.remove("pts-on"); b.refit(); ctx.unlock(false); S.hook = null; } else drawBtn();
      if (ok) note(seen === last ? IDLE : L2("Got it? Tap “Next point”, or say: next.", "समझ आया? “अगली बात” दबाओ, या बोलो: आगे।"));
    };
    // "next" by voice opens the next point, as before
    S.hook = async (t) => { if (b.alive() && seen < last && P.matchIntent(t) === "next") { openNext(); return true; } return false; };
    (async () => {
      if (!pic) b.doodle("bulb");
      if (step.title) await b.write({ t: step.title, c: "y", big: true, fast: true });
      const ok = ctx.announce ? await b.say(step.say, { next: step.points[0] }) : false; // "let's see the key points": talk, so it stays in the footer
      if (!b.alive() || seen) return;
      if (ok) openNext(); else drawBtn();
    })();
    setTimeout(() => ctx.unlock(false), 3000); // a child who has read enough can go on without waiting, as before
  };

  /* ------------------------------------------------ an authored chalk lesson (beats) */
  P.chalkStep = function (body, step, ctx) {
    const b = makeBoard(body, { screen: ctx.screen, again: () => P.chalkStep(body, step, ctx) });
    const play = async (beat) => {
      if (!b.alive()) return;
      if (beat.clear) await b.wipe();
      b.doodle(beat.doodle);
      await b.teach(beat.say, beat.write, { after: beat.after });
      if (beat.look) { const r = b.lines.querySelectorAll(".cb-ring.on"); if (r.length) r[r.length - 1].classList.add("look"); }
      if (beat.cheer) b.cheer();
      if (beat.pause) await sleep(beat.pause * 1000);
      await sleep(220);
    };
    // Your turn: the question in chalk, answer buttons under the board, and the mic listens too.
    const ask = (beat) => new Promise((done) => {
      const a = beat.ask; let wrong = 0, over = false;
      b.opts.innerHTML = a.options.map((o) => `<button class="cb-opt" data-o="${esc(o.id)}">${esc(tx(o.label))}</button>`).join("");
      const finish = async (id) => {
        if (over || !b.alive()) return;
        const btn = b.opts.querySelector(`[data-o="${id}"]`);
        if (id === a.answer) {
          over = true; S.hook = null; P.sound("ok"); if (btn) btn.classList.add("right");
          b.opts.querySelectorAll("button").forEach((x) => (x.disabled = true));
          await play(Object.assign({ cheer: true }, a.right || {}));
          b.opts.innerHTML = ""; done();
        } else {
          wrong++; P.sound("bad");
          if (btn) { btn.classList.remove("wrong"); void btn.offsetWidth; btn.classList.add("wrong"); }
          await play(a.hint && wrong < 2 ? a.hint : { say: L2("Almost! Look at the board again.", "लगभग! बोर्ड पर फिर से देखो।") });
          if (!over && b.alive()) P.converse(8);
        }
      };
      b.opts.querySelectorAll("[data-o]").forEach((x) => (x.onclick = () => finish(x.dataset.o)));
      S.hook = async (t) => { const id = P.matchOption(t, a.options.map((o) => ({ id: o.id, words: o.words || [tx(o.label)] }))); if (id) { finish(id); return true; } return false; };
      play({ say: beat.say, write: beat.write, doodle: beat.doodle || "question", clear: beat.clear }).then(() => { if (!over && b.alive()) P.converse(8); });
    });
    (async () => {
      if (!ctx.announce) ctx.unlock(false);
      for (const beat of step.beats || []) {
        if (!b.alive()) return;
        if (beat.ask) await ask(beat); else await play(beat);
      }
      if (b.alive()) ctx.unlock(false);
    })();
  };

})();
