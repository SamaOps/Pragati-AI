/* Safe practice copies of Windows things: desktop, File Explorer, browser, app store, calculator, settings.
   Each sim: (el, step, done). It walks through step.tasks, speaking each instruction, and calls done({mistakes}). */
"use strict";
(function () {
  const P = window.Pragya, S = P.S, esc = P.esc;
  const SIM = (P.sims = {});

  /** Small helper that runs a list of tasks and shows the current one above the sim. */
  function runner(el, step, texts, check, done) {
    let i = 0, mistakes = 0;
    const head = document.createElement("div");
    head.className = "fb"; el.prepend(head);
    const show = () => { head.innerHTML = `<b>${i + 1}/${step.tasks.length}</b> · ${esc(P.tx(texts[step.tasks[i]]))}`; P.say(texts[step.tasks[i]]); };
    show();
    return {
      miss: (msg) => { mistakes++; P.sound("bad"); if (msg) P.say(msg, { remember: false }); },
      tick: () => {
        while (i < step.tasks.length && check(step.tasks[i])) {
          i++; P.sound("pop");
          if (i === step.tasks.length) { head.className = "fb ok"; head.innerHTML = "✅ " + esc(P.tx({ en: "All done!", hi: "सब हो गया!" })); P.sound("ok"); return done({ mistakes: mistakes > 4 ? 2 : mistakes > 1 ? 1 : 0 }); }
          show();
        }
      },
      current: () => step.tasks[i],
    };
  }

  /* ================================================================ Windows desktop */
  SIM.desktop = function (el, step, done) {
    const texts = {
      open_start: { en: "Click the blue Start button at the bottom.", hi: "नीचे नीले Start बटन पर क्लिक करो।" },
      open_notepad: { en: "Now click Notepad to open it.", hi: "अब Notepad पर क्लिक करके उसे खोलो।" },
      open_paint: { en: "Click Paint to open it.", hi: "Paint पर क्लिक करके उसे खोलो।" },
      maximize: { en: "Make the window big: click the square button at the top right.", hi: "विंडो बड़ी करो: ऊपर दाईं ओर चौकोर बटन दबाओ।" },
      minimize: { en: "Make it small: click the minus button.", hi: "छोटा करो: माइनस बटन दबाओ।" },
      restore: { en: "The window is hiding in the taskbar. Click its icon at the bottom to bring it back.", hi: "विंडो नीचे टास्कबार में छिपी है। उसे वापस लाने के लिए नीचे उसके निशान पर क्लिक करो।" },
      close: { en: "Now close it with the red cross button.", hi: "अब लाल क्रॉस बटन से इसे बंद करो।" },
    };
    const apps = [["Notepad", "📝"], ["Paint", "🎨"], ["Calculator", "🧮"], ["Files", "📁"], ["Browser", "🌐"]];
    const st = { start: false, app: null, win: "normal", wasMin: false };
    el.innerHTML = `<div id="desk" data-fit="230" style="position:relative;height:470px;border-radius:16px;overflow:hidden;background:linear-gradient(135deg,#2563EB,#7C3AED);font-family:'Segoe UI',sans-serif">
      <div style="position:absolute;left:18px;top:14px;display:grid;gap:18px;color:#fff;font-size:14px;text-align:center">${["📁", "🗑️"].map((e) => `<div><div style="font-size:40px">${e}</div></div>`).join("")}</div>
      <div id="win"></div><div id="menu"></div>
      <div style="position:absolute;left:0;right:0;bottom:0;height:56px;background:rgba(15,23,42,.92);display:flex;align-items:center;justify-content:center;gap:10px">
        <button id="startBtn" aria-label="Start" style="width:46px;height:46px;border-radius:10px;border:0;background:#38BDF8;display:grid;grid-template-columns:1fr 1fr;gap:3px;padding:10px"><i style="background:#fff"></i><i style="background:#fff"></i><i style="background:#fff"></i><i style="background:#fff"></i></button>
        <div id="tbApp"></div>
        <span style="position:absolute;right:16px;color:#fff;font-size:15px">10:30</span></div></div>`;
    const desk = P.$("#desk", el);
    const r = runner(el, step, texts, (t) => ({
      open_start: st.start || !!st.app, open_notepad: st.app === "Notepad" && st.win !== "min", open_paint: st.app === "Paint" && st.win !== "min",
      maximize: st.win === "max", minimize: st.win === "min", restore: st.wasMin && st.app && st.win !== "min", close: !st.app,
    })[t], done);
    function draw() {
      P.$("#menu", desk).innerHTML = st.start ? `<div style="position:absolute;left:50%;transform:translateX(-50%);bottom:62px;width:min(500px,94%);background:#F8FAFC;border-radius:14px;padding:10px 14px;box-shadow:0 10px 30px rgba(0,0,0,.3)">
        <div style="font-weight:800;margin-bottom:6px;font-size:15px">Apps</div><div style="display:grid;grid-template-columns:repeat(5,1fr);gap:8px">
        ${apps.map(([n, e]) => `<button data-app="${n}" style="border:0;background:#fff;border-radius:12px;padding:6px 2px;font-size:14px;font-weight:700"><div style="font-size:32px;line-height:1.3">${e}</div>${n}</button>`).join("")}</div></div>` : "";
      const a = apps.find((x) => x[0] === st.app);
      P.$("#tbApp", desk).innerHTML = a ? `<button id="tbBtn" style="width:46px;height:46px;border-radius:10px;border:0;background:${st.win === "min" ? "rgba(255,255,255,.12)" : "rgba(255,255,255,.3)"};font-size:26px;border-bottom:3px solid #38BDF8">${a[1]}</button>` : "";
      const big = st.win === "max";
      P.$("#win", desk).innerHTML = a && st.win !== "min" ? `<div style="position:absolute;${big ? "left:0;top:0;right:0;bottom:56px" : "left:16%;top:5%;width:62%;height:min(300px,calc(95% - 66px))"};background:#fff;border-radius:${big ? 0 : 10}px;box-shadow:0 10px 30px rgba(0,0,0,.35);overflow:hidden">
        <div style="height:40px;background:#E2E8F0;display:flex;align-items:center;padding-left:12px;font-weight:700;font-size:15px">${a[1]} ${a[0]}<span style="flex:1"></span>
        <button data-w="min" aria-label="minimize" style="width:48px;height:40px;border:0;background:none;font-size:22px">−</button>
        <button data-w="max" aria-label="maximize" style="width:48px;height:40px;border:0;background:none;font-size:20px">${big ? "❐" : "□"}</button>
        <button data-w="close" aria-label="close" style="width:52px;height:40px;border:0;background:#EF4444;color:#fff;font-size:22px">×</button></div>
        <div style="padding:18px;font-size:16px;color:#64748B">${a[0] === "Paint" ? "🖌️ 🟥 🟩 🟦" : "…"}</div></div>` : "";
      bind();
    }
    function bind() {
      desk.querySelectorAll("[data-app]").forEach((b) => b.onclick = () => {
        const want = r.current() === "open_paint" ? "Paint" : "Notepad";
        if (b.dataset.app !== want) return r.miss({ en: `That is ${b.dataset.app}. Find ${want}.`, hi: `यह ${b.dataset.app} है। ${want} ढूँढो।` });
        st.app = want; st.win = "normal"; st.start = false; draw(); r.tick();
      });
      desk.querySelectorAll("[data-w]").forEach((b) => b.onclick = () => {
        const w = b.dataset.w, cur = r.current();
        const expected = { maximize: "max", minimize: "min", close: "close" }[cur];
        if (expected && w !== expected) return r.miss({ en: "Not that one. Listen again.", hi: "वह नहीं। फिर से सुनो।" });
        if (w === "min") { st.win = "min"; st.wasMin = true; } else if (w === "max") st.win = st.win === "max" ? "normal" : "max"; else { st.app = null; st.win = "normal"; }
        draw(); r.tick();
      });
      const tb = P.$("#tbBtn", desk); if (tb) tb.onclick = () => { st.win = st.win === "min" ? "normal" : "min"; if (st.win === "min") st.wasMin = true; draw(); r.tick(); };
    }
    P.$("#startBtn", desk).onclick = () => { st.start = !st.start; draw(); r.tick(); };
    desk.addEventListener("click", (e) => { if (e.target === desk && st.start) { st.start = false; draw(); } });
    draw();
  };

  /* ================================================================ File Explorer */
  SIM.explorer = function (el, step, done) {
    const texts = {
      new_folder: { en: "Click New folder. Type My Work and press Enter.", hi: "New folder दबाओ। My Work टाइप करो और Enter दबाओ।" },
      move_file: { en: "Drag the photo into the My Work folder.", hi: "फ़ोटो को My Work फ़ोल्डर में ड्रैग करो।" },
      delete_file: { en: "Click old letter once to select it, then click Delete.", hi: "old letter पर एक बार क्लिक करके चुनो, फिर Delete दबाओ।" },
    };
    const items = [{ n: "photo.jpg", i: "🖼️" }, { n: "old letter.txt", i: "📄" }, { n: "song.mp3", i: "🎵" }];
    const st = { folder: null, renaming: false, moved: false, deleted: false, sel: null, bin: 0, inside: [] };
    el.innerHTML = `<div style="border:2px solid #CBD5E1;border-radius:14px;overflow:hidden;font-family:'Segoe UI',sans-serif;background:#fff">
      <div style="display:flex;gap:10px;padding:10px;background:#F1F5F9;align-items:center">
        <button id="nf" class="btn ghost" style="min-height:48px;font-size:18px">📁＋ New folder</button>
        <button id="del" class="btn ghost" style="min-height:48px;font-size:18px">🗑️ Delete</button>
        <span style="flex:1"></span><span style="font-size:16px;color:#475569">📂 Documents › Pragati</span></div>
      <div style="display:flex;min-height:clamp(200px,34vh,330px)"><div style="width:170px;background:#F8FAFC;padding:12px;font-size:16px;color:#475569;line-height:2.2">🏠 Home<br>📂 Documents<br>⬇️ Downloads<br><span id="bin">🗑️ Recycle Bin</span></div>
      <div id="files" style="flex:1;display:flex;flex-wrap:wrap;gap:16px;padding:18px;align-content:flex-start;position:relative"></div></div></div>`;
    const files = P.$("#files", el);
    const r = runner(el, step, texts, (t) => ({ new_folder: st.folder === "my work", move_file: st.moved, delete_file: st.deleted })[t], done);
    function draw() {
      const list = items.filter((x) => !x.gone && !x.inFolder);
      files.innerHTML = (st.folder !== null || st.renaming ? `<div data-folder style="width:130px;text-align:center;padding:8px;border-radius:10px;border:2px dashed transparent"><div style="font-size:64px">📁</div>${st.renaming ? `<input id="fname" class="inp" style="min-height:40px;font-size:16px;padding:4px 8px" value="New folder">` : `<div style="font-size:16px;font-weight:700">${esc(st.folderLabel)}</div><div style="font-size:13px;color:#64748B">${st.inside.length} item(s)</div>`}</div>` : "") +
        list.map((x) => `<div data-file="${esc(x.n)}" style="width:130px;text-align:center;padding:8px;border-radius:10px;cursor:grab;touch-action:none;${st.sel === x.n ? "background:#DBEAFE;outline:2px solid #3B82F6" : ""}"><div style="font-size:60px">${x.i}</div><div style="font-size:16px">${esc(x.n.replace(/\.\w+$/, ""))}</div></div>`).join("");
      P.$("#bin", el).textContent = `🗑️ Recycle Bin${st.bin ? " (" + st.bin + ")" : ""}`;
      const fi = P.$("#fname", el);
      if (fi) { fi.focus(); fi.select(); fi.onkeydown = (e) => { if (e.key === "Enter") finishRename(fi.value); }; fi.onblur = () => setTimeout(() => { if (st.renaming) finishRename(fi.value); }, 100); }
      files.querySelectorAll("[data-file]").forEach(bindFile);
    }
    function finishRename(v) {
      const name = v.trim().replace(/\s+/g, " ");
      if (name.toLowerCase() !== "my work") { r.miss({ en: "Name it My Work. Clear the box and type My Work.", hi: "इसका नाम My Work रखो। बॉक्स साफ़ करके My Work टाइप करो।" }); draw(); return; }
      st.renaming = false; st.folder = "my work"; st.folderLabel = name; draw(); r.tick();
    }
    function bindFile(d) {
      const name = d.dataset.file; let sx, sy, moved = false, down = false;
      d.addEventListener("pointerdown", (e) => { down = true; moved = false; sx = e.clientX; sy = e.clientY; d.setPointerCapture(e.pointerId); });
      d.addEventListener("pointermove", (e) => { if (!down) return; const dx = e.clientX - sx, dy = e.clientY - sy; if (Math.abs(dx) + Math.abs(dy) > 8) { moved = true; d.style.transform = `translate(${dx}px,${dy}px)`; d.style.opacity = ".8"; } });
      d.addEventListener("pointerup", (e) => {
        if (!down) return; down = false; d.style.transform = ""; d.style.opacity = "";
        if (!moved) { st.sel = name; draw(); return; }
        const f = files.querySelector("[data-folder]");
        if (f && st.folder) { const b = f.getBoundingClientRect(); if (e.clientX > b.left && e.clientX < b.right && e.clientY > b.top && e.clientY < b.bottom) {
          const it = items.find((x) => x.n === name);
          if (r.current() === "move_file" && name !== "photo.jpg") return r.miss({ en: "Move the photo, please.", hi: "कृपया फ़ोटो को खिसकाओ।" });
          it.inFolder = true; st.inside.push(name); if (name === "photo.jpg") st.moved = true; draw(); r.tick(); return; } }
      });
    }
    P.$("#nf", el).onclick = () => { if (st.folder !== null || st.renaming) return; st.renaming = true; draw(); };
    const doDelete = () => {
      if (!st.sel) return r.miss({ en: "First click a file once to select it.", hi: "पहले किसी फ़ाइल पर एक बार क्लिक करके चुनो।" });
      if (st.sel !== "old letter.txt") return r.miss({ en: "That is not the old letter. Select old letter.", hi: "यह पुरानी चिट्ठी नहीं है। old letter चुनो।" });
      items.find((x) => x.n === st.sel).gone = true; st.bin++; st.deleted = true; st.sel = null; draw(); r.tick();
    };
    P.$("#del", el).onclick = doDelete;
    const onKey = (e) => { if (!document.body.contains(el)) return document.removeEventListener("keydown", onKey); if (e.key === "Delete" && !st.renaming) doDelete(); };
    document.addEventListener("keydown", onKey);
    draw();
  };

  /* ================================================================ Browser (offline practice web) */
  const WEB = {
    "learn.pragati": { title: "Pragati Learning", body: `<h2>🌟 Pragati Learning</h2><p>Welcome! Pick a page:</p><p><a data-go="learn.pragati/animals">🐯 Animals of India</a></p><p><a data-go="learn.pragati/books">📚 Story books</a></p>` },
    "learn.pragati/animals": { title: "Animals", body: `<h2>🐯 Animals of India</h2><p>The tiger is India's national animal. The peacock is India's national bird. 🦚</p>` },
    "learn.pragati/books": { title: "Story books", body: `<h2>📚 Story books</h2><p>📕 The Clever Crow (PDF, 1 MB)</p><button data-dl="The Clever Crow.pdf" class="btn ok" style="min-height:52px;font-size:19px">⬇️ Download</button>` },
  };
  const SEARCH = { rainbow: "🌈 A rainbow has seven colours: violet, indigo, blue, green, yellow, orange and red.", tiger: "🐯 Tigers are big cats. India has the most tigers in the world.", india: "🏛️ India is a country in South Asia. Its capital is New Delhi.", computer: "💻 A computer is a machine that helps us write, draw, learn and talk to others." };
  SIM.browser = function (el, step, done) {
    const texts = {
      type_address: { en: "Click the address bar at the top. Type learn.pragati and press Enter.", hi: "ऊपर पते वाली पट्टी पर क्लिक करो। learn.pragati टाइप करो और Enter दबाओ।" },
      open_link: { en: "Click the link: Animals of India.", hi: "लिंक पर क्लिक करो: Animals of India।" },
      go_back: { en: "Go back to the last page with the back arrow at the top left.", hi: "ऊपर बाईं ओर पीछे वाले तीर से पिछले पेज पर जाओ।" },
      search: { en: "Search for something. Click the address bar, type rainbow and press Enter.", hi: "कुछ खोजो। पते वाली पट्टी पर क्लिक करो, rainbow टाइप करो और Enter दबाओ।" },
      download: { en: "Click Story books, then click the green Download button.", hi: "Story books पर क्लिक करो, फिर हरा Download बटन दबाओ।" },
      open_downloads: { en: "Your file is downloaded. Click the Downloads button at the top right and open the book.", hi: "फ़ाइल डाउनलोड हो गई। ऊपर दाईं ओर Downloads बटन दबाओ और किताब खोलो।" },
    };
    const st = { url: step.tasks[0] === "download" ? "learn.pragati" : "", hist: [], did: {}, downloads: [], panel: false };
    el.innerHTML = `<div style="border:2px solid #CBD5E1;border-radius:14px;overflow:hidden;font-family:'Segoe UI',sans-serif;background:#fff">
      <div style="background:#E2E8F0;padding:8px 10px 0;display:flex;gap:6px"><div id="tab" style="background:#fff;border-radius:10px 10px 0 0;padding:8px 16px;font-size:15px;font-weight:700;max-width:240px;overflow:hidden;white-space:nowrap">New tab</div></div>
      <div style="display:flex;gap:8px;padding:8px;align-items:center;border-bottom:1px solid #E2E8F0">
        <button id="bk" aria-label="Back" style="width:46px;height:46px;border-radius:50%;border:0;background:#F1F5F9;font-size:22px">←</button>
        <input id="addr" class="inp" style="min-height:48px;font-size:19px;border-radius:24px" placeholder="Search or type an address" autocomplete="off">
        <button id="dlb" aria-label="Downloads" style="height:46px;border-radius:12px;border:0;background:#F1F5F9;font-size:16px;font-weight:700;padding:0 12px">⬇️ Downloads</button></div>
      <div style="position:relative"><div id="page" style="min-height:clamp(170px,30vh,300px);padding:16px 22px;font-size:18px"></div><div id="dlp"></div></div></div>`;
    const r = runner(el, step, texts, (t) => !!st.did[t], done);
    const page = P.$("#page", el), addr = P.$("#addr", el);
    function nav(url, push = true) {
      if (push && st.url) st.hist.push(st.url);
      st.url = url; addr.value = url; render();
    }
    function render() {
      let title = "New tab", body = `<p style="color:#64748B">🔎 Type an address or something to search.</p>`;
      if (st.url.startsWith("search:")) { const q = st.url.slice(7); title = q; const hit = Object.keys(SEARCH).find((k) => q.toLowerCase().includes(k)); body = `<p style="color:#64748B">Results for “${esc(q)}”</p><p>${hit ? SEARCH[hit] : "No results in the practice web. Try rainbow, tiger or India."}</p>`; }
      else if (WEB[st.url]) { title = WEB[st.url].title; body = WEB[st.url].body; }
      else if (st.url) { title = st.url; body = `<p>😕 This page is not in the practice web. Try <b>learn.pragati</b></p>`; }
      P.$("#tab", el).textContent = title; page.innerHTML = body;
      page.querySelectorAll("[data-go]").forEach((a) => { a.style.cssText = "color:#1D4ED8;text-decoration:underline;cursor:pointer;font-weight:700;font-size:22px"; a.onclick = () => {
        if (r.current() === "open_link" && !a.dataset.go.endsWith("animals")) return r.miss({ en: "Click Animals of India.", hi: "Animals of India पर क्लिक करो।" });
        nav(a.dataset.go); if (a.dataset.go.endsWith("animals")) st.did.open_link = true; r.tick(); }; });
      page.querySelectorAll("[data-dl]").forEach((b) => b.onclick = () => {
        st.downloads.push(b.dataset.dl); st.did.download = true; P.sound("ok");
        b.textContent = "✅ Downloaded"; b.disabled = true; r.tick();
      });
      drawPanel();
    }
    function drawPanel() {
      P.$("#dlp", el).innerHTML = st.panel ? `<div style="position:absolute;right:10px;top:6px;width:300px;background:#fff;border:2px solid #CBD5E1;border-radius:14px;padding:12px;box-shadow:0 10px 30px rgba(0,0,0,.15)">
        <b>⬇️ Downloads</b>${st.downloads.length ? st.downloads.map((d) => `<button data-open="${esc(d)}" style="display:flex;gap:10px;align-items:center;width:100%;margin-top:8px;border:2px solid #E2E8F0;background:#F8FAFC;border-radius:10px;padding:8px;font-size:16px;text-align:left">📕 ${esc(d)}</button>`).join("") : `<p style="color:#64748B;font-size:16px">Nothing downloaded yet.</p>`}</div>` : "";
      el.querySelectorAll("[data-open]").forEach((b) => b.onclick = () => {
        st.panel = false; page.innerHTML = `<h2>📕 The Clever Crow</h2><p>A thirsty crow found a pot with a little water. It dropped stones in, one by one, until the water came up. It drank and flew away happily. 🐦</p>`;
        P.$("#tab", el).textContent = "The Clever Crow.pdf"; st.did.open_downloads = true; drawPanel(); r.tick();
      });
    }
    addr.addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      const v = addr.value.trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").replace(/\/$/, "");
      if (!v) return;
      if (/\.|\//.test(v)) { nav(v); if (v === "learn.pragati") st.did.type_address = true; else if (r.current() === "type_address") r.miss({ en: "Check the spelling: learn dot pragya.", hi: "स्पेलिंग देखो: learn डॉट pragya।" }); }
      else { nav("search:" + v); if (v.includes("rainbow")) st.did.search = true; else if (r.current() === "search") r.miss({ en: "Type rainbow.", hi: "rainbow टाइप करो।" }); }
      r.tick();
    });
    P.$("#bk", el).onclick = () => { if (!st.hist.length) return r.miss({ en: "There is no page to go back to yet.", hi: "अभी पीछे जाने के लिए कोई पेज नहीं है।" }); nav(st.hist.pop(), false); if (st.did.open_link) st.did.go_back = true; r.tick(); };
    P.$("#dlb", el).onclick = () => { st.panel = !st.panel; drawPanel(); };
    if (st.url) nav(st.url, false); else render();
  };

  /* ================================================================ App store (safe installs) */
  SIM.appstore = function (el, step, done) {
    const texts = {
      pick_safe: { en: "Look carefully. Which app is safe? Click it.", hi: "ध्यान से देखो। कौन-सा ऐप सुरक्षित है? उस पर क्लिक करो।" },
      ask_teacher: { en: "Before installing, always ask. Click Install.", hi: "इंस्टॉल करने से पहले हमेशा पूछो। Install दबाओ।" },
      install: { en: "Installing… please wait.", hi: "इंस्टॉल हो रहा है… रुको।" },
      open_app: { en: "It is installed! Click Open.", hi: "इंस्टॉल हो गया! Open दबाओ।" },
    };
    const apps = [
      { id: "fun", n: "Drawing Fun", by: "Pragati School", r: 4.6, i: "🎨", perms: "No special permissions", safe: true },
      { id: "win", n: "FREE PHONE WINNER!!!", by: "unknown-dev-999", r: 1.9, i: "🎁", perms: "Wants: your contacts, messages, location", safe: false },
      { id: "song", n: "Cool Songs 2", by: "free-apk-site", r: 2.3, i: "🎵", perms: "Wants: your photos and SMS", safe: false },
    ];
    const st = { did: {} };
    const r = runner(el, step, texts, (t) => !!st.did[t], done);
    const body = document.createElement("div"); el.appendChild(body);
    const list = () => {
      body.innerHTML = `<div class="grid g3">${apps.map((a) => `<button class="tile" data-app="${a.id}"><span class="ic">${a.i}</span><span class="t" style="font-size:21px">${esc(a.n)}</span>
        <span class="d">by ${esc(a.by)} · ⭐ ${a.r}</span><span class="d" style="font-size:15px">${esc(a.perms)}</span></button>`).join("")}</div>`;
      body.querySelectorAll("[data-app]").forEach((b) => b.onclick = () => {
        const a = apps.find((x) => x.id === b.dataset.app);
        if (!a.safe) return r.miss({ en: `Careful! ${a.n} is from an unknown maker, has a low rating and wants your private things. That is not safe.`, hi: `सावधान! ${a.n} किसी अनजान का बनाया है, रेटिंग कम है और यह तुम्हारी निजी चीज़ें माँगता है। यह सुरक्षित नहीं है।` });
        st.did.pick_safe = true; r.tick(); detail(a);
      });
    };
    const detail = (a) => {
      body.innerHTML = `<div class="card row"><span style="font-size:90px">${a.i}</span><div style="flex:1"><h2>${esc(a.n)}</h2><p class="lead" style="margin:0">by ${esc(a.by)} · ⭐ ${a.r} · ${esc(a.perms)}</p></div>
        <button class="btn ok" id="inst">⬇️ Install</button></div><div id="dlg"></div>`;
      P.$("#inst", body).onclick = () => {
        P.$("#dlg", body).innerHTML = `<div class="fb warn" style="font-size:22px">👩‍🏫 ${esc(P.tx({ en: "Did you ask your teacher or parent?", hi: "क्या तुमने अपने टीचर या माता-पिता से पूछा?" }))}
          <div class="row" style="margin-top:12px"><button class="btn ok" id="askedYes" data-yes>✅ ${esc(P.tx({ en: "Yes, my teacher said OK", hi: "हाँ, टीचर ने हाँ कहा" }))}</button><button class="btn ghost" id="askedNo" data-no>✋ ${esc(P.tx({ en: "Not yet", hi: "अभी नहीं" }))}</button></div></div>`;
        P.say({ en: "Did you ask your teacher or parent?", hi: "क्या तुमने अपने टीचर या माता-पिता से पूछा?" });
        P.$("#askedNo", body).onclick = () => P.say({ en: "Good thinking. Ask your teacher first, then click Yes.", hi: "बहुत अच्छा सोचा। पहले टीचर से पूछो, फिर हाँ दबाओ।" });
        P.$("#askedYes", body).onclick = () => { st.did.ask_teacher = true; r.tick(); install(a); };
      };
    };
    const install = (a) => {
      body.innerHTML = `<div class="card"><h2>${a.i} ${esc(a.n)}</h2><div class="bar" style="width:100%"><i id="pb"></i></div></div>`;
      let p = 0; const iv = setInterval(() => {
        p += 10; const pb = P.$("#pb", body); if (pb) pb.style.width = p + "%";
        if (p >= 100) { clearInterval(iv); st.did.install = true; r.tick();
          body.innerHTML = `<div class="card row"><span style="font-size:90px">${a.i}</span><h2 style="flex:1">${esc(a.n)} ✅</h2><button class="btn" id="op">▶ Open</button></div>`;
          P.$("#op", body).onclick = () => { body.innerHTML = `<div class="card center" style="font-size:120px">🎨🖌️🌈</div>`; st.did.open_app = true; r.tick(); }; }
      }, 250);
    };
    list();
  };

  /* ================================================================ Calculator */
  /** Tiny calculator maths (+ − × ÷ with normal order). No eval: the app's security policy forbids it. */
  function calc(expr) {
    const toks = String(expr).replace(/×/g, "*").replace(/÷/g, "/").replace(/−/g, "-").match(/\d+(\.\d+)?|[-+*/]/g) || [];
    const nums = [], ops = [];
    let expectNum = true;
    for (const t of toks) {
      if (/\d/.test(t)) { nums.push(parseFloat(t)); expectNum = false; }
      else { if (expectNum) return NaN; ops.push(t); expectNum = true; }
    }
    if (expectNum || nums.length !== ops.length + 1) return NaN;
    for (let i = 0; i < ops.length; ) {
      if (ops[i] === "*" || ops[i] === "/") { const v = ops[i] === "*" ? nums[i] * nums[i + 1] : nums[i] / nums[i + 1]; nums.splice(i, 2, v); ops.splice(i, 1); }
      else i++;
    }
    return ops.reduce((acc, op, i) => (op === "+" ? acc + nums[i + 1] : acc - nums[i + 1]), nums[0]);
  }
  P.calc = calc;

  SIM.calculator = function (el, step, done) {
    let qi = 0, mistakes = 0, disp = "0", fresh = true;
    const qs = step.tasks;
    const pretty = (q) => q.replace("*", " × ").replace("-", " − ").replace("+", " + ");
    el.innerHTML = `<div class="grid g2" style="align-items:start"><div><div class="fb" id="q" style="font-size:30px;font-weight:800"></div><div id="res"></div></div>
      <div style="background:#1E293B;border-radius:18px;padding:12px;max-width:340px">
        <div id="disp" style="background:#0F172A;color:#fff;border-radius:12px;padding:6px 14px;text-align:right;font:700 clamp(26px,5vh,40px) Consolas,monospace;overflow:hidden"></div>
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:12px">${["7", "8", "9", "÷", "4", "5", "6", "×", "1", "2", "3", "−", "C", "0", "=", "+"].map((k) => `<button data-k="${k}" style="height:clamp(38px,7vh,64px);border-radius:12px;border:0;font-size:22px;font-weight:800;background:${"÷×−+=".includes(k) ? "#F59E0B" : k === "C" ? "#EF4444" : "#334155"};color:#fff">${k}</button>`).join("")}</div></div></div>`;
    const show = () => { P.$("#disp", el).textContent = disp; };
    const ask = () => { P.$("#q", el).textContent = `${qi + 1}/${qs.length}:  ${pretty(qs[qi])} = ?`; P.say({ en: `Use the calculator: what is ${pretty(qs[qi]).replace("×", "times").replace("−", "minus").replace("+", "plus")}?`, hi: `कैलकुलेटर से हल करो: ${pretty(qs[qi]).replace("×", "गुणा").replace("−", "घटा").replace("+", "जोड़")} कितना होता है?` }); };
    el.querySelectorAll("[data-k]").forEach((b) => b.onclick = () => {
      const k = b.dataset.k; P.sound("tap");
      if (k === "C") { disp = "0"; fresh = true; }
      else if (k === "=") {
        const val = calc(disp), want = calc(qs[qi]);
        disp = Number.isFinite(val) ? String(Math.round(val * 1000) / 1000) : "Error"; fresh = true;
        if (val === want) { P.sound("ok"); P.$("#res", el).innerHTML = `<div class="fb ok">✅ ${pretty(qs[qi])} = ${want}</div>`; qi++; if (qi === qs.length) { show(); return done({ mistakes: mistakes > 3 ? 2 : mistakes > 1 ? 1 : 0 }); } setTimeout(() => { disp = "0"; show(); ask(); }, 900); }
        else { mistakes++; P.sound("bad"); P.say({ en: "Not quite. Press C to clear, and try again.", hi: "सही नहीं है। C दबाकर साफ़ करो और फिर से करो।" }, { remember: false }); }
      } else { disp = fresh && !"÷×−+".includes(k) ? k : disp + k; fresh = false; }
      show();
    });
    show(); ask();
  };

  /* ================================================================ Settings: volume and brightness */
  SIM.settings = function (el, step, done) {
    const texts = {
      volume: { en: "Drag the sound slider to the middle, near 50.", hi: "आवाज़ वाले स्लाइडर को बीच में, 50 के पास ले जाओ।" },
      brightness: { en: "Now make the screen brighter: drag the light slider all the way to the right.", hi: "अब स्क्रीन की रोशनी बढ़ाओ: रोशनी वाले स्लाइडर को पूरा दाईं ओर ले जाओ।" },
    };
    const st = { vol: 10, bri: 30, did: {} };
    el.innerHTML = `<div id="scr" style="border-radius:18px;padding:14px 22px;background:#fff;border:2px solid #CBD5E1;transition:filter .2s">
      <label class="row" style="font-size:19px;font-weight:800">🔊 Sound <span id="vv" class="tag"></span></label><input id="vol" type="range" min="0" max="100" value="10" style="width:100%;height:40px">
      <label class="row" style="font-size:19px;font-weight:800;margin-top:10px">☀️ Brightness <span id="bv" class="tag"></span></label><input id="bri" type="range" min="0" max="100" value="30" style="width:100%;height:40px"></div>`;
    const r = runner(el, step, texts, (t) => !!st.did[t], done);
    const upd = () => { P.$("#vv", el).textContent = st.vol; P.$("#bv", el).textContent = st.bri; P.$("#scr", el).style.filter = `brightness(${0.55 + st.bri / 220})`; };
    P.$("#vol", el).addEventListener("input", (e) => { st.vol = +e.target.value; upd(); });
    P.$("#vol", el).addEventListener("change", () => { if (st.vol >= 40 && st.vol <= 60) { st.did.volume = true; r.tick(); } else if (r.current() === "volume") r.miss({ en: "Try to stop near 50, in the middle.", hi: "बीच में, 50 के पास रोको।" }); });
    P.$("#bri", el).addEventListener("input", (e) => { st.bri = +e.target.value; upd(); });
    P.$("#bri", el).addEventListener("change", () => { if (st.bri >= 90) { st.did.brightness = true; r.tick(); } });
    upd();
  };
})();
