/* Mouse and keyboard games. Each game: (el, step, done) and calls done({mistakes}) when finished. */
"use strict";
(function () {
  const P = window.Pragya, S = P.S;
  const praise = [{ en: "Great!", hi: "बहुत बढ़िया!" }, { en: "Well done!", hi: "शाबाश!" }, { en: "Super!", hi: "सुपर!" }, { en: "Yes!", hi: "हाँ, सही!" }];
  const cheer = () => P.say(praise[Math.floor(Math.random() * praise.length)], { remember: false });
  const counter = (n, total) => `<div class="row" style="justify-content:center;gap:2px;font-size:22px;font-weight:800;line-height:1.2;margin-bottom:8px">${"⭐".repeat(n)}<span style="opacity:.25">${"⭐".repeat(Math.max(total - n, 0))}</span></div>`;

  const G = (P.games = {});

  /* ---------- click: pop balloons that float up */
  G.balloons = function (el, step, done) {
    const total = step.count || 8; let popped = 0, misses = 0;
    el.innerHTML = `<div id="gcount">${counter(0, total)}</div>
      <div id="sky" data-fit style="position:relative;height:380px;border-radius:22px;background:linear-gradient(#DBEAFE,#F0F9FF);overflow:hidden;cursor:crosshair"></div>`;
    const sky = P.$("#sky", el); const colors = ["🎈", "🎈", "🎈"]; const hues = [0, 120, 200, 280, 40];
    sky.addEventListener("click", (e) => { if (e.target === sky) misses++; });
    function spawn() {
      if (popped >= total || !document.body.contains(sky)) return;
      const b = document.createElement("button");
      b.textContent = colors[0]; b.setAttribute("aria-label", "balloon");
      const x = 8 + Math.random() * 80, dur = 7 + Math.random() * 3;
      b.style.cssText = `position:absolute;left:${x}%;bottom:-90px;font-size:72px;background:none;border:0;filter:hue-rotate(${hues[Math.floor(Math.random() * 5)]}deg);transition:bottom ${dur}s linear`;
      sky.appendChild(b); requestAnimationFrame(() => requestAnimationFrame(() => (b.style.bottom = "calc(100% + 40px)")));
      b.addEventListener("click", (e) => {
        e.stopPropagation(); P.sound("pop"); popped++; b.textContent = "💥"; b.style.transition = "none";
        setTimeout(() => b.remove(), 250);
        P.$("#gcount", el).innerHTML = counter(popped, total);
        if (popped === total) { P.sound("ok"); done({ mistakes: misses > 6 ? 2 : misses > 2 ? 1 : 0 }); }
        else if (popped % 3 === 0) cheer();
      });
      setTimeout(() => b.remove(), dur * 1000 + 200);
    }
    for (let i = 0; i < 3; i++) setTimeout(spawn, i * 700);
    const iv = setInterval(() => { if (popped >= total || !document.body.contains(sky)) return clearInterval(iv); if (sky.children.length < 4) spawn(); }, 900);
  };

  /* ---------- double-click: open gift boxes */
  G.gifts = function (el, step, done) {
    const total = step.count || 4; let opened = 0, singles = 0;
    const prizes = ["🧸", "🚲", "📚", "🏏", "🎨", "⚽"];
    el.innerHTML = `<div id="gcount">${counter(0, total)}</div><div class="grid g4" style="margin-top:14px">${Array.from({ length: total }, (_, i) => `<button class="tile center" data-g="${i}" style="min-height:clamp(104px,21vh,190px)"><span class="ic" style="font-size:clamp(54px,11vh,96px)">🎁</span></button>`).join("")}</div>`;
    el.querySelectorAll("[data-g]").forEach((b) => {
      b.addEventListener("click", () => { if (b.dataset.open) return; singles++; b.animate([{ transform: "rotate(-6deg)" }, { transform: "rotate(6deg)" }, { transform: "none" }], 300); if (singles === 3) P.say({ en: "Click two times, quickly: click-click!", hi: "दो बार जल्दी-जल्दी क्लिक करो: क्लिक-क्लिक!" }, { remember: false }); });
      b.addEventListener("dblclick", () => {
        if (b.dataset.open) return; b.dataset.open = 1; opened++; P.sound("star");
        b.querySelector(".ic").textContent = prizes[opened % prizes.length]; b.setAttribute("aria-pressed", "true");
        P.$("#gcount", el).innerHTML = counter(opened, total);
        if (opened === total) { P.sound("ok"); done({ mistakes: singles > 10 ? 2 : singles > 5 ? 1 : 0 }); } else cheer();
      });
    });
  };

  /* ---------- drag and drop: fruits into the basket (pointer events: mouse and touchpad) */
  G.drag = function (el, step, done) {
    const fruits = ["🍎", "🍌", "🍇", "🥭", "🍊"].slice(0, step.count || 5); let inBasket = 0, drops = 0;
    el.innerHTML = `<div id="gcount">${counter(0, fruits.length)}</div>
      <div id="field" data-fit style="position:relative;height:380px;border-radius:22px;background:#F0FDF4;overflow:hidden;touch-action:none">
        <div id="basket" style="position:absolute;right:40px;bottom:8%;width:200px;height:56%;max-height:190px;border:4px dashed #15803D;border-radius:30px;display:grid;place-items:center;font-size:clamp(70px,14vh,110px);line-height:1">🧺</div>
        ${fruits.map((f, i) => `<div class="fruit" style="position:absolute;left:${30 + (i % 3) * 110}px;top:${6 + Math.floor(i / 3) * 47}%;font-size:clamp(54px,11vh,76px);line-height:1.2;cursor:grab;user-select:none">${f}</div>`).join("")}
      </div>`;
    const field = P.$("#field", el), basket = P.$("#basket", el);
    field.querySelectorAll(".fruit").forEach((f) => {
      let sx, sy, ox, oy, dragging = false;
      f.addEventListener("pointerdown", (e) => { dragging = true; f.setPointerCapture(e.pointerId); sx = e.clientX; sy = e.clientY; ox = f.offsetLeft; oy = f.offsetTop; f.style.cursor = "grabbing"; f.style.transform = "scale(1.15)"; });
      f.addEventListener("pointermove", (e) => { if (!dragging) return; f.style.left = ox + e.clientX - sx + "px"; f.style.top = oy + e.clientY - sy + "px"; });
      f.addEventListener("pointerup", () => {
        if (!dragging) return; dragging = false; drops++; f.style.transform = ""; f.style.cursor = "grab";
        const a = f.getBoundingClientRect(), b = basket.getBoundingClientRect();
        const cx = a.left + a.width / 2, cy = a.top + a.height / 2;
        if (cx > b.left && cx < b.right && cy > b.top && cy < b.bottom) {
          inBasket++; P.sound("pop"); f.remove(); P.$("#gcount", el).innerHTML = counter(inBasket, fruits.length);
          if (inBasket === fruits.length) { P.sound("ok"); done({ mistakes: drops - fruits.length > 5 ? 2 : drops - fruits.length > 2 ? 1 : 0 }); } else cheer();
        }
      });
    });
  };

  /* ---------- right-click: a magic menu */
  G.rightclick = function (el, step, done) {
    let lefts = 0;
    el.innerHTML = `<div data-fit style="position:relative;height:380px;display:grid;place-items:center">
      <div id="magic" style="width:240px;height:min(240px,90%);border-radius:30px;background:#CBD5E1;display:grid;place-items:center;font-size:90px;transition:background .3s">🪄</div>
      <div id="menu" class="hidden" style="position:absolute;background:#fff;border:2px solid var(--line);border-radius:14px;box-shadow:var(--shadow);padding:6px;min-width:200px"></div></div>`;
    const magic = P.$("#magic", el), menu = P.$("#menu", el);
    const colors = [["Red", "#F87171"], ["Green", "#4ADE80"], ["Blue", "#60A5FA"], ["Yellow", "#FACC15"]];
    menu.innerHTML = colors.map(([n, c]) => `<button data-c="${n}" style="display:flex;gap:10px;align-items:center;width:100%;border:0;background:none;padding:7px 14px;font-size:19px;font-weight:700;border-radius:10px"><span style="width:22px;height:22px;border-radius:6px;background:${c}"></span>${n}</button>`).join("");
    magic.addEventListener("click", () => { lefts++; P.say({ en: "That was a left click. Use the right button, or two fingers on the touchpad.", hi: "यह बायाँ क्लिक था। दायाँ बटन दबाओ, या टचपैड पर दो उंगलियों से टैप करो।" }, { remember: false }); });
    magic.addEventListener("contextmenu", (e) => {
      e.preventDefault(); P.sound("tap");
      const r = el.getBoundingClientRect(); menu.style.left = e.clientX - r.left + "px"; menu.classList.remove("hidden"); menu.style.top = Math.max(0, Math.min(e.clientY - r.top, menu.parentElement.clientHeight - menu.offsetHeight)) + "px"; // the whole menu stays in sight
      P.say({ en: "A menu opened! Now click Green.", hi: "मेन्यू खुल गया! अब Green पर क्लिक करो।" }, { remember: false });
    });
    menu.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
      const c = colors.find((x) => x[0] === b.dataset.c); magic.style.background = c[1]; menu.classList.add("hidden");
      if (c[0] === "Green") { P.sound("ok"); magic.textContent = "🌳"; done({ mistakes: lefts > 3 ? 1 : 0 }); }
      else P.say({ en: `That is ${c[0]}. Right-click again and choose Green.`, hi: `यह ${c[0]} है। फिर से राइट-क्लिक करो और Green चुनो।` }, { remember: false });
    }));
  };

  /* ---------- scroll: find the hidden star */
  G.scroll = function (el, step, done) {
    const things = ["🌳", "🏠", "🐄", "🌼", "🚌", "🐦", "🌻", "🏫", "🐐", "🌈", "🐟", "🚲"];
    el.innerHTML = `<div id="scr" data-fit style="height:380px;overflow-y:auto;border-radius:22px;background:#FEF9C3;padding:20px;border:3px solid var(--line)">
      ${things.map((t) => `<div style="font-size:64px;padding:24px 0;text-align:${Math.random() > 0.5 ? "left" : "right"}">${t}</div>`).join("")}
      <div style="text-align:center;padding:30px"><button id="star" style="font-size:110px;background:none;border:0">⭐</button></div></div>`;
    const sc = P.$("#scr", el); let told = false;
    sc.addEventListener("scroll", () => { if (!told && sc.scrollTop > 200) { told = true; P.say({ en: "Keep going down!", hi: "और नीचे जाओ!" }, { remember: false }); } });
    P.$("#star", el).addEventListener("click", () => { P.sound("ok"); done({ mistakes: 0 }); });
  };

  /* ---------- keyboard: find the letter */
  G.keyfind = function (el, step, done) {
    const pool = (step.pool || "ASDFGHJKLQWERTYUIOPZXCVBNM").split(""); const total = step.count || 8;
    let n = 0, wrong = 0, target = "";
    const rows = (/\d/.test(pool.join("")) ? ["1234567890"] : []).concat(["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]);
    el.innerHTML = `<div id="gcount">${counter(0, total)}</div>
      <div class="center"><div id="big" style="font-size:clamp(60px,13vh,150px);font-weight:900;color:var(--lv);line-height:1.1"></div></div>
      <div id="kb" style="display:grid;gap:6px;justify-items:center">${rows.map((r, i) => `<div style="display:flex;gap:8px;margin-left:${i * 26}px">${[...r].map((c) => `<span data-k="${c}" style="width:54px;height:clamp(32px,6.2vh,54px);border-radius:10px;border:2px solid var(--line);background:#fff;display:grid;place-items:center;font-weight:800;font-size:22px">${c}</span>`).join("")}</div>`).join("")}</div>`;
    const next = () => {
      target = pool[Math.floor(Math.random() * pool.length)];
      P.$("#big", el).textContent = target;
      el.querySelectorAll("[data-k]").forEach((k) => (k.style.background = "#fff"));
      if (wrong >= 2) { const k = el.querySelector(`[data-k="${target}"]`); if (k) k.style.background = "#FDE68A"; }
      P.say({ en: `Press ${target}`, hi: `${target} दबाओ` }, { remember: true });
    };
    const onKey = (e) => {
      if (!document.body.contains(el)) return document.removeEventListener("keydown", onKey);
      if (e.key.length !== 1) return;
      const k = e.key.toUpperCase();
      const cell = el.querySelector(`[data-k="${k}"]`);
      if (k === target) {
        n++; wrong = 0; P.sound("pop"); if (cell) cell.style.background = "#BBF7D0"; P.$("#gcount", el).innerHTML = counter(n, total);
        if (n === total) { document.removeEventListener("keydown", onKey); P.sound("ok"); done({ mistakes: 0 }); } else setTimeout(next, 450);
      } else { wrong++; P.sound("bad"); if (cell) cell.style.background = "#FECACA"; if (wrong === 2) next(); }
    };
    document.addEventListener("keydown", onKey); next();
  };

  /* ---------- special keys: Space, Enter, Backspace, Shift */
  G.specialkeys = function (el, step, done) {
    const tasks = [
      { key: " ", name: "Space", say: { en: "Press the long Space bar.", hi: "लंबा Space बटन दबाओ।" } },
      { key: "Enter", name: "Enter ↵", say: { en: "Press Enter.", hi: "Enter दबाओ।" } },
      { key: "Backspace", name: "⌫ Backspace", say: { en: "Press Backspace. It is at the top right.", hi: "Backspace दबाओ। यह ऊपर दाईं ओर है।" } },
      { key: "A", shift: true, name: "Shift + a", say: { en: "Hold Shift and press A, to make a capital A.", hi: "Shift दबाकर रखो और A दबाओ, बड़ा A बनेगा।" } },
    ];
    let i = 0, wrong = 0;
    const show = () => {
      el.innerHTML = `${counter(i, tasks.length)}<div class="center" style="margin:10px 0 18px"><div style="display:inline-block;padding:clamp(8px,2.4vh,30px) 48px;border-radius:20px;background:#fff;border:3px solid var(--lv);font-size:clamp(34px,6.5vh,64px);line-height:1.2;font-weight:900;box-shadow:0 5px 0 var(--line)">${tasks[i].name}</div></div><div class="pic">${P.pic("keyboard")}</div>`;
      P.say(tasks[i].say);
    };
    const onKey = (e) => {
      if (!document.body.contains(el)) return document.removeEventListener("keydown", onKey);
      if (["Shift", "Control", "Alt"].includes(e.key)) return;
      e.preventDefault();
      const t = tasks[i];
      const ok = t.shift ? e.key === "A" : e.key === t.key;
      if (ok) { i++; P.sound("pop"); if (i === tasks.length) { document.removeEventListener("keydown", onKey); P.sound("ok"); el.innerHTML = counter(i, tasks.length); done({ mistakes: wrong > 4 ? 1 : 0 }); } else show(); }
      else { wrong++; P.sound("bad"); if (t.shift && e.key === "a") P.say({ en: "That is a small a. Hold Shift first, then press A.", hi: "यह छोटा a है। पहले Shift दबाकर रखो, फिर A दबाओ।" }, { remember: false }); }
    };
    document.addEventListener("keydown", onKey); show();
  };

  /* ---------- shared bits for the games below: shuffle, and Hindi or English text */
  const shuffle = (a) => { const b = a.slice(); for (let i = b.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [b[i], b[j]] = [b[j], b[i]]; } return b; };
  const T = (x) => P.esc(P.tx(x));

  /* ---------- match: flip two cards that belong together (a picture and its name) */
  G.match = function (el, step, done) {
    const pairs = step.pairs; let found = 0, tries = 0, open = [], busy = false;
    const cards = shuffle(pairs.flatMap((p, i) => [{ k: i, face: p.icon, big: [...p.icon].length <= 2 }, { k: i, face: T(p.label) }]));
    el.innerHTML = `<div id="gcount">${counter(0, pairs.length)}</div>
      <div class="mgrid" style="--n:${Math.min(4, Math.ceil(cards.length / 2))}">${cards.map((c, i) => `<button class="mcard" data-i="${i}" aria-label="card ${i + 1}">
        <span class="mback">❓</span><span class="mface ${c.big ? "big" : ""}">${c.face}</span></button>`).join("")}</div>`;
    const btns = [...el.querySelectorAll(".mcard")];
    btns.forEach((b) => b.addEventListener("click", () => {
      if (busy || b.classList.contains("flip")) return;
      P.sound("tap"); b.classList.add("flip"); open.push(b);
      if (open.length < 2) return;
      tries++; busy = true;
      const [a, c] = open, same = cards[a.dataset.i].k === cards[c.dataset.i].k;
      setTimeout(() => {
        if (same) {
          a.classList.add("got"); c.classList.add("got"); found++; P.sound("pop");
          P.$("#gcount", el).innerHTML = counter(found, pairs.length);
          const p = pairs[cards[a.dataset.i].k];
          if (found === pairs.length) { P.sound("ok"); done({ mistakes: tries - pairs.length > 6 ? 2 : tries - pairs.length > 3 ? 1 : 0 }); }
          else P.say(p.say || L(p.label), { remember: false });
        } else { a.classList.remove("flip"); c.classList.remove("flip"); P.sound("bad"); }
        open = []; busy = false;
      }, same ? 350 : 900);
    }));
  };
  /* ---------- pairs: tap a name, then its meaning (the end of every chapter of the class syllabus) */
  G.pairs = function (el, step, done) {
    const pairs = step.pairs; let left = pairs.length, wrong = 0, picked = null;
    el.innerHTML = `<div id="gcount">${counter(0, pairs.length)}</div><div class="pairs"><div>${shuffle(pairs.map((p, i) => ({ p, i }))).map(({ p, i }) => `<button class="pname" data-i="${i}"><span aria-hidden="true">${p.icon}</span>${T(p.label)}</button>`).join("")}</div>
      <div>${shuffle(pairs.map((p, i) => ({ p, i }))).map(({ p, i }) => `<button class="pmean" data-i="${i}">${T(p.means)}</button>`).join("")}</div></div>`;
    const names = [...el.querySelectorAll(".pname")];
    names.forEach((b) => b.addEventListener("click", () => { P.sound("tap"); picked = b; names.forEach((x) => x.classList.toggle("picked", x === b)); P.say(pairs[b.dataset.i].label, { remember: false }); }));
    el.querySelectorAll(".pmean").forEach((m) => m.addEventListener("click", () => {
      if (!picked) return P.say({ en: "First tap a name, then its meaning.", hi: "पहले नाम दबाओ, फिर उसका मतलब।" }, { remember: false });
      if (m.dataset.i === picked.dataset.i) {
        [m, picked].forEach((x) => { x.classList.remove("picked"); x.classList.add("got"); x.disabled = true; }); picked = null; left--; P.sound("pop");
        P.$("#gcount", el).innerHTML = counter(pairs.length - left, pairs.length);
        if (!left) { P.sound("ok"); done({ mistakes: wrong > 3 ? 2 : wrong > 1 ? 1 : 0 }); }
      } else {
        wrong++; P.sound("bad"); m.classList.remove("shake"); void m.offsetWidth; m.classList.add("shake");
        if (wrong % 2 === 0) { const h = el.querySelector(`.pmean[data-i="${picked.dataset.i}"]`); h && h.classList.add("hint"); }
        P.say({ en: "Not this one. Read it once more.", hi: "यह नहीं। एक बार और पढ़ो।" }, { remember: false });
      }
    }));
  };
  const L = (label) => ({ en: label.en + "!", hi: label.hi + "!" });

  /* ---------- sort: tap a card, then the basket it belongs in (good / not good, app / file ...) */
  G.sort = function (el, step, done) {
    const items = shuffle(step.items), bins = step.bins; let left = items.length, wrong = 0, picked = null;
    el.innerHTML = `<div id="gcount">${counter(0, items.length)}</div>
      <div class="sort-items">${items.map((it, i) => `<button class="sitem" data-i="${i}">${it.icon ? `<span class="ic">${it.icon}</span>` : ""}<span>${T(it.label)}</span></button>`).join("")}</div>
      <div class="sort-bins">${bins.map((b) => `<button class="sbin" data-b="${b.id}" style="--bc:${b.color || "var(--lv)"}"><span class="ic">${b.icon}</span><b>${T(b.label)}</b><span class="in"></span></button>`).join("")}</div>`;
    const choose = (b) => {
      el.querySelectorAll(".sitem").forEach((x) => x.classList.toggle("picked", x === b));
      picked = b; P.sound("tap");
    };
    el.querySelectorAll(".sitem").forEach((b) => b.addEventListener("click", () => choose(b)));
    el.querySelectorAll(".sbin").forEach((bin) => bin.addEventListener("click", () => {
      if (!picked) { bin.classList.remove("shake"); void bin.offsetWidth; bin.classList.add("shake"); return P.say({ en: "First tap a card, then its basket.", hi: "पहले कोई कार्ड दबाओ, फिर उसकी टोकरी।" }, { remember: false }); }
      const it = items[picked.dataset.i];
      if (it.bin === bin.dataset.b) {
        P.sound("pop"); const fly = picked; picked = null; fly.classList.add("fly");
        const chip = document.createElement("span"); chip.className = "chip-in"; chip.textContent = it.icon || "✔"; bin.querySelector(".in").appendChild(chip);
        setTimeout(() => fly.remove(), 380); left--;
        P.$("#gcount", el).innerHTML = counter(items.length - left, items.length);
        if (it.why) P.say(it.why, { remember: false });
        if (!left) { P.sound("ok"); done({ mistakes: wrong > 3 ? 2 : wrong > 1 ? 1 : 0 }); }
      } else {
        wrong++; P.sound("bad"); picked.classList.remove("shake"); void picked.offsetWidth; picked.classList.add("shake");
        P.say(it.why || { en: "Not this basket. Think again.", hi: "यह टोकरी नहीं। फिर से सोचो।" }, { remember: false });
      }
    }));
  };

  /* ---------- order: tap the steps in the right order; each right tap moves it onto the path */
  G.order = function (el, step, done) {
    const steps = step.steps; let n = 0, wrong = 0;
    el.innerHTML = `<div class="order-path">${steps.map((_, i) => `<div class="oslot" data-s="${i}"><span class="num">${i + 1}</span></div>`).join('<span class="oarrow">➜</span>')}</div>
      <div class="order-pool">${shuffle(steps.map((s, i) => ({ s, i }))).map(({ s, i }) => `<button class="ostep" data-i="${i}">${s.icon ? `<span class="ic">${s.icon}</span>` : ""}<span>${T(s.label)}</span></button>`).join("")}</div>`;
    el.querySelectorAll(".ostep").forEach((b) => b.addEventListener("click", () => {
      if (+b.dataset.i === n) {
        const slot = el.querySelector(`[data-s="${n}"]`); slot.classList.add("filled");
        slot.innerHTML = `<span class="num">${n + 1}</span>${b.innerHTML}`; b.remove(); P.sound("pop"); n++;
        if (n === steps.length) { P.sound("ok"); done({ mistakes: wrong > 3 ? 2 : wrong > 1 ? 1 : 0 }); }
      } else {
        wrong++; P.sound("bad"); b.classList.remove("shake"); void b.offsetWidth; b.classList.add("shake");
        if (wrong % 2 === 0) { const hint = el.querySelector(`.ostep[data-i="${n}"]`); hint && hint.classList.add("hint"); }
        P.say({ en: `Not yet. What comes at number ${n + 1}?`, hi: `अभी नहीं। नंबर ${n + 1} पर क्या आएगा?` }, { remember: false });
      }
    }));
  };

  /* ---------- build: tap the English words in the right order to make the sentence (Hindi meaning shown) */
  G.build = function (el, step, done) {
    const words = step.sentence.split(" "); let n = 0, wrong = 0;
    el.innerHTML = `${step.meaning ? `<div class="build-hi">${T(step.meaning)}</div>` : ""}<div class="build-line">${words.map((_, i) => `<span class="bslot" data-s="${i}"></span>`).join("")}</div>
      <div class="order-pool">${shuffle(words.map((w, i) => ({ w, i }))).map(({ w, i }) => `<button class="ostep bword" data-i="${i}" data-w="${P.esc(w.toLowerCase())}">${P.esc(w)}</button>`).join("")}</div>`;
    el.querySelectorAll(".bword").forEach((b) => b.addEventListener("click", () => {
      if (b.dataset.w === words[n].toLowerCase()) { // the same word twice: either tile is right
        const slot = el.querySelector(`[data-s="${n}"]`); slot.textContent = words[n]; slot.classList.add("filled"); b.remove(); P.sound("pop"); n++;
        if (n === words.length) { P.sound("ok"); P.say({ en: step.sentence, hi: `«${step.sentence}»` }).then(() => done({ mistakes: wrong > 3 ? 2 : wrong > 1 ? 1 : 0 })); }
      } else {
        wrong++; P.sound("bad"); b.classList.remove("shake"); void b.offsetWidth; b.classList.add("shake");
        if (wrong % 2 === 0) { const h = [...el.querySelectorAll(".bword")].find((x) => x.dataset.w === words[n].toLowerCase()); h && h.classList.add("hint"); }
        P.say(n === 0 ? { en: "Not yet. Which word comes first?", hi: "अभी नहीं। पहला शब्द कौन सा होगा?" } : { en: `Not yet. What comes after "${words[n - 1]}"?`, hi: `अभी नहीं। «${words[n - 1]}» के बाद क्या आएगा?` }, { remember: false });
      }
    }));
  };

  /* ---------- hover: move the arrow over each star to light it (no clicking) */
  G.hover = function (el, step, done) {
    const total = step.count || 6; let lit = 0;
    el.innerHTML = `<div id="gcount">${counter(0, total)}</div><div id="night" class="night">${Array.from({ length: total }, (_, i) =>
      `<span class="hstar" style="left:${8 + ((i * 37) % 84)}%;top:${12 + ((i * 53) % 70)}%">☆</span>`).join("")}<span class="moon">🌙</span></div>`;
    el.querySelectorAll(".hstar").forEach((st) => st.addEventListener("pointerenter", () => {
      if (st.classList.contains("on")) return;
      st.classList.add("on"); st.textContent = "⭐"; lit++; P.sound("pop");
      P.$("#gcount", el).innerHTML = counter(lit, total);
      if (lit === total) { P.sound("ok"); done({ mistakes: 0 }); } else if (lit % 2 === 0) cheer();
    }));
  };
})();
