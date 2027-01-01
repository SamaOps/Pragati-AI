/* Dynamic interactive Jarvis HUD controller (connects to pywebview OR dev_server /api/*) */
"use strict";
(function () {
  const $ = (s) => document.querySelector(s);
  const T = {
    idle: { en: "Tap mic or press Ctrl+Space", hi: "माइक दबाओ या Ctrl+Space" },
    listening: { en: "Listening… speak now", hi: "सुन रही हूँ… बोलो" },
    thinking: { en: "Thinking with AI…", hi: "AI सोच रही है…" },
    speaking: { en: "Speaking…", hi: "बोल रही हूँ…" },
    wait: { en: "One moment…", hi: "एक पल…" },
    micWait: { en: "Opening the mic…", hi: "माइक खुल रहा है…" },
    repeat: { en: "Again", hi: "फिर से" },
    doit: { en: "Do it for me", hi: "तुम करो" },
    done: { en: "Done", hi: "हो गया" },
    lessons: { en: "Open Lessons", hi: "पाठ और यात्रा" },
    task: { en: "Live Task", hi: "लाइव टास्क" },
    terms: { en: "Tech Terms", hi: "तकनीकी शब्द" },
    keys: { en: "Keyboard", hi: "कीबोर्ड सीखो" },
    nextKey: { en: "Next key", hi: "अगला बटन" },
    check: { en: "Check my work", hi: "काम जाँचो" },
    showMe: { en: "Show me", hi: "सिखाओ" },
    watching: { en: `${DIDI.en} is watching your screen`, hi: `${DIDI.hi} तुम्हारी स्क्रीन देख रही है` },
    inTitle: { en: `Namaste! I am ${DIDI.en}`, hi: `नमस्ते! मैं ${DIDI.hi} हूँ` },
    inSub: { en: "Your friendly computer teacher. Where shall we start?", hi: "तुम्हारी कंप्यूटर टीचर। चलो बताओ, कहाँ से शुरू करें?" },
    inTerms: { en: "Computer Words", hi: "कंप्यूटर शब्द" },
    inKeys: { en: "Keyboard Practice", hi: "कीबोर्ड सीखो" },
    inTask: { en: "Live Screen Task", hi: "लाइव टास्क" },
    inLessons: { en: "Start Learning", hi: "पाठ खोलो" },
    hearIntro: { en: "Hear Intro", hi: "परिचय सुनो" },
    allTools: { en: "All Tools", hi: "सभी विकल्प" },
    next: { en: "Next term", hi: "अगला शब्द" },
    tour: { en: "Laptop tour", hi: "लैपटॉप की सैर" },
    what: { en: "What is this?", hi: "यह क्या है?" },
    notepad: { en: "Open Notepad", hi: "नोटपैड खोलो" },
    folder: { en: "Make a folder", hi: "फ़ोल्डर बनाओ" },
    help: { en: "What can I say?", hi: "क्या बोलूँ?" },
    type: { en: `Ask ${DIDI.en} anything…`, hi: `${DIDI.hi} से कुछ भी पूछो…` },
    step: { en: "Step", hi: "चरण" },
    late: { en: "Sorry, I could not find an answer in time. Please ask me once more.", hi: "माफ़ करना, मुझे जवाब देने में बहुत देर हो गई। एक बार फिर से पूछो।" },
    noMic: { en: "Mic not ready: type your question below.", hi: "माइक तैयार नहीं: नीचे लिखो।" },
  };
  const S = { lang: "hi", caps: null, expanded: true, mode: "idle", guide: null, api: null };
  const tx = (m) => (m == null ? "" : typeof m === "string" ? m : m[S.lang] || m.en || "");

  const V = window.PragyaVoice, M = window.PragyaMascot;
  /* The child did something (typed, tapped a button, pressed a key): that is their turn. Whatever she was saying,
     asking or listening for is over, so a forgotten open mic can never keep her silent. All inputs come through here. */
  const stop = () => { closeMic(); V.stop(); };
  const speak = (text, lang, live) => V.say(text, lang, { live }); // live: the words are in the chat, the caption only follows her voice
  /* Turn-taking like a real conversation: when didi asks a question, the mic opens by itself once she has
     finished speaking (once per question; nothing heard = she simply waits, no nagging). Not while the
     child is typing, and never over her own voice: the speech engine drops her own words (stt.is_echo). */
  let lastQuestion = "", lastNoisy = false;
  function answerTurn(text, spoken) {
    if (lastNoisy || (S.caps && S.caps.voice_prefs && S.caps.voice_prefs.quiet_mic)) return;
    if (!/[?？]\s*$/.test(text || "") || !(S.caps && S.caps.stt && S.caps.stt.available)) return;
    lastQuestion = text;
    Promise.resolve(spoken).then((toTheEnd) => toTheEnd !== false && setTimeout(() => { // stopped before the end: the child has moved on
      const typing = document.activeElement && document.activeElement.id === "askIn" && document.activeElement.value;
      if (lastQuestion !== text || typing || !S.expanded || mic !== "closed" || isState("thinking") || document.body.classList.contains("listening")
          || document.body.classList.contains("speaking")) return;
      lastQuestion = "";
      Orb.listen();
    }, 450)).catch(() => {});
  }

  let lastAiSay = "", lastAiAt = 0;
  function addFeed(who, text, tag) {
    const feed = $("#feed");
    if (!feed || !text) return;
    const last = feed.lastElementChild;
    if (last && last.classList.contains(who) && last.dataset.raw === text) return last.querySelector(".txt");
    const div = document.createElement("div");
    div.className = "msg " + who;
    div.dataset.raw = text;
    if (who === "ai" && tag) {
      const sp = document.createElement("span");
      sp.className = "tag";
      sp.textContent = tag;
      div.appendChild(sp);
    }
    const body = document.createElement("span");
    body.className = "txt";
    body.textContent = text;
    div.appendChild(body);
    const typing = $("#typingMsg");
    if (who === "ai" && typing) typing.remove();
    feed.appendChild(div);
    if (who === "user" && typing) feed.appendChild(typing);
    // The conversation has begun: the big welcome card gives its place to the chat.
    if (who === "user" && !$("#intro").classList.contains("hidden")) show("menu");
    if (who === "user") $("#cap").textContent = ""; // her last line is over
    while (feed.children.length > 8) feed.removeChild(feed.firstChild);
    feed.scrollTop = feed.scrollHeight;
    return body;
  }

  function showTyping(on) {
    const feed = $("#feed");
    if (!feed) return;
    const old = $("#typingMsg");
    if (old) old.remove();
    if (!on) return;
    const div = document.createElement("div");
    div.id = "typingMsg";
    div.className = "msg ai typing";
    div.innerHTML = `<span class="tag">${DIDI.en}</span><span class="dots"><i></i><i></i><i></i></span>`;
    feed.appendChild(div);
    feed.scrollTop = feed.scrollHeight;
  }

  const THINK_MS = 30000;
  let thinkTimer = 0, settleTimer = 0;
  const isState = (st) => document.body.classList.contains(st);
  /** What she was working on is finished. If she is not saying anything about it, she is simply ready again. */
  function settle(ms = 0) {
    clearTimeout(settleTimer);
    settleTimer = setTimeout(() => { if (isState("thinking") && !V.isSpeaking()) setState("idle"); }, ms);
  }
  /* The microphone. Every tap counts at once and the last one wins:
     "opening" (the laptop is switching the mic on: do not speak yet), "open", then "closed" (working out the words). */
  let mic = "closed", turn = 0;
  let hearing = false; // the laptop is recording, or still working out the words
  let unsaid = "";     // an answer that came while the child was speaking: written, not spoken yet
  let awaiting = false; // the child said something and she has not answered yet
  function closeMic() {
    lastQuestion = ""; unsaid = "";
    if (!hearing && mic === "closed") return;
    turn++; hearing = false; mic = "closed"; $("#you").textContent = "";
    if (S.api && S.api.cancel_listen) S.api.cancel_listen();
    if (isState("listening") || isState("thinking")) setState("idle");
  }
  /** Say a line that is already in the chat; when it is a question, the mic opens after it. */
  function sayAloud(t) {
    unsaid = "";
    const spoken = speak(t, S.lang, true);
    settle(); // voice off: nothing will be spoken
    answerTurn(t, spoken);
    return spoken;
  }
  /** The child asked or answered something: an answer has to come. */
  function theirTurn(text) { addFeed("user", text); awaiting = true; setState("thinking"); }
  function micTap() {
    if (mic === "opening") closeMic(); // changed their mind
    else if (mic === "open") { if (S.api && S.api.finish_listen) S.api.finish_listen(); else if (S.api && S.api.cancel_listen) S.api.cancel_listen(); }
    else Orb.listen();
  }
  function setState(st) {
    document.body.classList.remove("listening", "thinking", "speaking", "paused");
    if (st && st !== "idle") document.body.classList.add(st);
    if (st !== "listening") document.body.classList.remove("mic-wait");
    clearTimeout(thinkTimer);
    if (st === "thinking") thinkTimer = setTimeout(() => { // the AI can take 15 s+; never for ever, and never without a word
      setState("idle");
      if (awaiting) Orb.say(T.late);
    }, THINK_MS);
    $("#orb").className = "orb " + (st === "idle" ? "" : st);
    $("#status").textContent = st === "paused"
      ? tx({ en: "Paused — tap ▶ to resume", hi: "रुका है — चलाने के लिए ▶ दबाओ" })
      : tx(st === "speaking" && document.documentElement.classList.contains("voice-wait") ? T.wait : T[st] || T.idle);
    showTyping(st === "thinking");
    if (st === "listening") M.mood($("#orb"), "curious");
    else if (st === "speaking") M.mood($("#orb"), "happy");
  }

  function labels() {
    document.querySelectorAll("[data-t]").forEach((el) => (el.textContent = tx(T[el.dataset.t])));
    $("#askIn").placeholder = tx(T.type);
    if ($("#inTitle")) $("#inTitle").textContent = tx(T.inTitle);
    if ($("#inSub")) $("#inSub").textContent = tx(T.inSub);
    document.documentElement.lang = S.lang;
  }

  function expand(on) {
    S.expanded = on;
    document.body.classList.toggle("collapsed", !on);
    $("#more").textContent = on ? "▾" : "▴";
    if (S.api && S.api.resize) S.api.resize(on);
  }

  const TERM_SVGS = {
    desktop: `<svg viewBox="0 0 220 76"><rect x="10" y="6" width="200" height="64" rx="8" fill="#453722" stroke="#A9BFA7" stroke-width="2"/><rect x="18" y="14" width="16" height="16" rx="3" fill="#A9BFA7"/><rect x="18" y="36" width="16" height="16" rx="3" fill="#C9BE8C"/><rect x="10" y="58" width="200" height="12" rx="3" fill="#3F4D38"/><circle cx="20" cy="64" r="3" fill="#8FB58B"/><text x="118" y="38" fill="#DCD7CB" font-size="11" text-anchor="middle" font-weight="bold">DESKTOP</text></svg>`,
    icon: `<svg viewBox="0 0 220 76"><rect x="24" y="12" width="44" height="44" rx="10" fill="#3F4D38" stroke="#A9BFA7" stroke-width="2"/><text x="46" y="40" font-size="22" text-anchor="middle">📝</text><rect x="88" y="12" width="44" height="44" rx="10" fill="#3F4D38" stroke="#C9BE8C" stroke-width="2"/><text x="110" y="40" font-size="22" text-anchor="middle">📁</text><rect x="152" y="12" width="44" height="44" rx="10" fill="#3F4D38" stroke="#8FB58B" stroke-width="2"/><text x="174" y="40" font-size="22" text-anchor="middle">🧮</text><text x="110" y="70" fill="#A9BFA7" font-size="10" text-anchor="middle">APPS &amp; FOLDERS = ICONS</text></svg>`,
    cursor: `<svg viewBox="0 0 220 76"><rect x="20" y="18" width="84" height="40" rx="10" fill="#5C785A"/><text x="62" y="42" fill="#fff" font-size="12" text-anchor="middle" font-weight="bold">Click Me</text><polygon points="100,36 100,64 108,56 116,66 121,62 113,52 124,52" fill="#E6DDB4" stroke="#2C2316" stroke-width="2"/><text x="166" y="42" fill="#DCD7CB" font-size="11" text-anchor="middle">← CURSOR</text></svg>`,
    click: `<svg viewBox="0 0 220 76"><rect x="30" y="16" width="68" height="44" rx="10" fill="#3F4D38" stroke="#A9BFA7" stroke-width="2"/><text x="64" y="36" fill="#A9BFA7" font-size="11" text-anchor="middle" font-weight="bold">1x CLICK</text><text x="64" y="50" fill="#DCD7CB" font-size="10" text-anchor="middle">Select</text><rect x="118" y="16" width="76" height="44" rx="10" fill="#3F4D38" stroke="#8FB58B" stroke-width="2"/><text x="156" y="36" fill="#8FB58B" font-size="11" text-anchor="middle" font-weight="bold">2x CLICK</text><text x="156" y="50" fill="#DCD7CB" font-size="10" text-anchor="middle">Open</text></svg>`,
    folder_file: `<svg viewBox="0 0 220 76"><path d="M26 22 h24 l6 6 h34 v32 h-64 z" fill="#9C9265" rx="4"/><text x="58" y="48" fill="#2C2316" font-size="11" text-anchor="middle" font-weight="bold">FOLDER</text><text x="110" y="45" fill="#C9BE8C" font-size="16" text-anchor="middle">→</text><rect x="134" y="16" width="52" height="46" rx="6" fill="#F2F0EA"/><text x="160" y="43" fill="#2C2316" font-size="11" text-anchor="middle" font-weight="bold">FILE</text></svg>`,
    taskbar: `<svg viewBox="0 0 220 76"><rect x="14" y="10" width="192" height="54" rx="8" fill="#2C2316" stroke="#6B5A3C"/><rect x="14" y="42" width="192" height="22" rx="4" fill="#3F4D38" stroke="#A9BFA7" stroke-width="2"/><circle cx="30" cy="53" r="6" fill="#A9BFA7"/><rect x="46" y="47" width="16" height="12" rx="2" fill="#C9BE8C"/><rect x="68" y="47" width="16" height="12" rx="2" fill="#8FB58B"/><text x="145" y="57" fill="#E6DDB4" font-size="10" text-anchor="middle" font-weight="bold">TASKBAR</text></svg>`,
    shortcut: `<svg viewBox="0 0 220 76"><rect x="28" y="16" width="56" height="38" rx="8" fill="#453722" stroke="#A9BFA7" stroke-width="2"/><text x="56" y="40" fill="#fff" font-size="13" text-anchor="middle" font-weight="bold">Ctrl</text><text x="100" y="40" fill="#E6DDB4" font-size="18" text-anchor="middle" font-weight="bold">+</text><rect x="116" y="16" width="44" height="38" rx="8" fill="#453722" stroke="#8FB58B" stroke-width="2"/><text x="138" y="40" fill="#8FB58B" font-size="14" text-anchor="middle" font-weight="bold">S</text><text x="110" y="69" fill="#DCD7CB" font-size="10" text-anchor="middle">SAVE FASTER</text></svg>`,
    browser: `<svg viewBox="0 0 220 76"><rect x="14" y="10" width="192" height="56" rx="8" fill="#453722" stroke="#A9BFA7" stroke-width="2"/><rect x="24" y="18" width="172" height="16" rx="8" fill="#2C2316"/><text x="110" y="30" fill="#A9BFA7" font-size="9.5" text-anchor="middle">🔍 address bar (website name)</text><text x="110" y="54" fill="#DCD7CB" font-size="11" text-anchor="middle">🌐 BROWSER</text></svg>`,
    ai: `<svg viewBox="0 0 220 76"><circle cx="66" cy="38" r="22" fill="#5C785A" stroke="#A9BFA7" stroke-width="2"/><text x="66" y="45" font-size="22" text-anchor="middle">🤖</text><text x="144" y="34" fill="#E6DDB4" font-size="12" text-anchor="middle" font-weight="bold">${DIDI.en.toUpperCase()}</text><text x="144" y="50" fill="#DCD7CB" font-size="10" text-anchor="middle">Listen • Think • Help</text></svg>`,
  };

  /* Keyboard practice. Each key: use = what it is for (said first, with an everyday example),
     say = where it is / what to press, after = one line to remember, said once she presses it. */
  const ctrl = (e) => e.ctrlKey || e.metaKey; // Ctrl on the laptops; Cmd works too when testing on a Mac
  const KBD_LESSONS = [
    { title: { en: "Enter key", hi: "Enter (एंटर) बटन" }, caps: ["↵ Enter"],
      match: (e) => e.key === "Enter" && !ctrl(e),
      use: { en: "Enter means: OK, go! It starts a new line when you write, and it starts a search after you type.", hi: "Enter का मतलब है: ठीक है, आगे बढ़ो! लिखते समय इससे नई लाइन शुरू होती है, और कुछ खोजने के लिए लिखकर Enter दबाते हैं।" },
      say: { en: "Press the big Enter key on the right.", hi: "दाईं ओर का बड़ा Enter बटन दबाओ।" },
      after: { en: "Remember: new line, or OK, go!", hi: "याद रखो: नई लाइन, या ठीक है आगे बढ़ो।" } },
    { title: { en: "Spacebar", hi: "Space (स्पेस) बटन" }, caps: ["Space"],
      match: (e) => e.key === " ",
      use: { en: "Space puts a gap between two words, so 'mynameis' becomes 'my name is'.", hi: "Space दो शब्दों के बीच खाली जगह देता है। इसके बिना सारे शब्द चिपक जाते हैं।" },
      say: { en: "Press the longest key at the bottom.", hi: "नीचे वाला सबसे लंबा बटन दबाओ।" },
      after: { en: "Remember: one space after every word.", hi: "याद रखो: हर शब्द के बाद एक Space।" } },
    { title: { en: "Backspace key", hi: "Backspace (मिटाने का बटन)" }, caps: ["⌫ Backspace"],
      match: (e) => e.key === "Backspace",
      use: { en: "Backspace is your eraser. It rubs out the letter just before the blinking line.", hi: "Backspace तुम्हारा रबर है। यह पीछे वाला एक अक्षर मिटाता है।" },
      say: { en: "Press Backspace, at the top right with the left arrow.", hi: "ऊपर दाईं ओर, उल्टे तीर वाला Backspace दबाओ।" },
      after: { en: "Remember: mistake? Backspace.", hi: "याद रखो: गलती हुई? Backspace दबाओ।" } },
    { title: { en: "Delete key", hi: "Delete (डिलीट) बटन" }, caps: ["Delete"],
      match: (e) => e.key === "Delete",
      use: { en: "Delete also erases, but the letter after the blinking line. It also deletes a chosen file.", hi: "Delete भी मिटाता है, पर आगे वाला अक्षर। चुनी हुई फ़ाइल भी इससे मिटती है।" },
      say: { en: "Find Delete, near the top right, and press it.", hi: "ऊपर दाईं ओर Delete ढूँढो और दबाओ।" },
      after: { en: "Remember: Backspace erases behind, Delete erases ahead.", hi: "याद रखो: Backspace पीछे का, Delete आगे का मिटाता है।" } },
    { title: { en: "Capital letter (Shift + A)", hi: "बड़ा अक्षर (Shift + A)" }, caps: ["⇧ Shift", "+", "A"],
      match: (e) => e.shiftKey && e.key.toLowerCase() === "a",
      use: { en: "Shift makes one big letter, like the A in Asha. Names start with a big letter.", hi: "Shift से एक बड़ा अक्षर बनता है, जैसे Asha का A। नाम हमेशा बड़े अक्षर से शुरू होते हैं।" },
      say: { en: "Hold Shift, then press A.", hi: "Shift दबाकर रखो, फिर A दबाओ।" },
      after: { en: "Remember: Shift for one big letter.", hi: "याद रखो: एक बड़ा अक्षर चाहिए तो Shift।" } },
    { title: { en: "Caps Lock", hi: "Caps Lock (कैप्स लॉक)" }, caps: ["Caps Lock"],
      match: (e) => e.key === "CapsLock",
      use: { en: "Caps Lock makes ALL letters big until you press it again. A small light may turn on.", hi: "Caps Lock से सारे अक्षर बड़े हो जाते हैं, जब तक दोबारा न दबाओ। एक छोटी बत्ती भी जल सकती है।" },
      say: { en: "Press Caps Lock, on the left side.", hi: "बाईं ओर वाला Caps Lock दबाओ।" },
      after: { en: "Remember: if everything types big, press Caps Lock again.", hi: "याद रखो: सब बड़ा लिख रहा हो तो Caps Lock फिर से दबाओ।" } },
    { title: { en: "Arrow keys", hi: "तीर वाले बटन" }, caps: ["←", "↑", "↓", "→"],
      match: (e) => e.key.startsWith("Arrow"),
      use: { en: "Arrow keys move the blinking line left, right, up and down, without erasing anything.", hi: "तीर वाले बटन से टिमटिमाती लाइन आगे-पीछे, ऊपर-नीचे जाती है। कुछ मिटता नहीं।" },
      say: { en: "Press any arrow key, at the bottom right.", hi: "नीचे दाईं ओर कोई भी तीर वाला बटन दबाओ।" },
      after: { en: "Remember: arrows to move, without erasing.", hi: "याद रखो: बिना मिटाए चलने के लिए तीर।" } },
    { title: { en: "Tab key", hi: "Tab (टैब) बटन" }, caps: ["⇥ Tab"],
      match: (e) => e.key === "Tab",
      use: { en: "Tab jumps to the next box in a form, like from Name to Class.", hi: "Tab से फ़ॉर्म में अगले खाने पर पहुँचते हो, जैसे नाम से कक्षा वाले खाने पर।" },
      say: { en: "Press Tab, on the left above Caps Lock.", hi: "बाईं ओर, Caps Lock के ऊपर Tab दबाओ।" },
      after: { en: "Remember: Tab for the next box.", hi: "याद रखो: अगले खाने के लिए Tab।" } },
    { title: { en: "Escape key", hi: "Esc (एस्केप) बटन" }, caps: ["Esc"],
      match: (e) => e.key === "Escape",
      use: { en: "Esc means: no, go back. It closes a menu or a box that opened by mistake.", hi: "Esc का मतलब है: नहीं, वापस चलो। गलती से खुला मेन्यू या डिब्बा इससे बंद होता है।" },
      say: { en: "Press Esc, at the top left corner.", hi: "सबसे ऊपर बाएँ कोने में Esc दबाओ।" },
      after: { en: "Remember: something opened by mistake? Esc.", hi: "याद रखो: गलती से कुछ खुल गया? Esc।" } },
    { title: { en: "Save (Ctrl + S)", hi: "सेव करो (Ctrl + S)" }, caps: ["Ctrl", "+", "S"],
      match: (e) => ctrl(e) && e.key.toLowerCase() === "s",
      use: { en: "Ctrl and S saves your work, so it is still there tomorrow. S for Save.", hi: "Ctrl और S से तुम्हारा काम सेव होता है, ताकि कल भी मिले। S मतलब Save।" },
      say: { en: "Hold Ctrl, then press S.", hi: "Ctrl दबाकर रखो, फिर S दबाओ।" },
      after: { en: "Remember: save often, Ctrl S.", hi: "याद रखो: बार-बार सेव करो, Ctrl S।" } },
    { title: { en: "Undo (Ctrl + Z)", hi: "वापस लो (Ctrl + Z)" }, caps: ["Ctrl", "+", "Z"],
      match: (e) => ctrl(e) && e.key.toLowerCase() === "z",
      use: { en: "Ctrl and Z undoes your last change. Deleted something by mistake? It comes back.", hi: "Ctrl और Z से आख़िरी काम वापस हो जाता है। गलती से कुछ मिट गया? वापस आ जाएगा।" },
      say: { en: "Hold Ctrl, then press Z.", hi: "Ctrl दबाकर रखो, फिर Z दबाओ।" },
      after: { en: "Remember: oops? Ctrl Z.", hi: "याद रखो: गलती हुई? Ctrl Z।" } },
    { title: { en: "Copy (Ctrl + C)", hi: "कॉपी करो (Ctrl + C)" }, caps: ["Ctrl", "+", "C"],
      match: (e) => ctrl(e) && e.key.toLowerCase() === "c",
      use: { en: "Ctrl and C copies the chosen words, so you don't have to type them again. Like a photocopy.", hi: "Ctrl और C से चुने हुए शब्द कॉपी होते हैं, दोबारा लिखना नहीं पड़ता। फ़ोटोकॉपी जैसा।" },
      say: { en: "Hold Ctrl, then press C.", hi: "Ctrl दबाकर रखो, फिर C दबाओ।" },
      after: { en: "Remember: C for Copy.", hi: "याद रखो: C मतलब Copy।" } },
    { title: { en: "Paste (Ctrl + V)", hi: "पेस्ट करो (Ctrl + V)" }, caps: ["Ctrl", "+", "V"],
      match: (e) => ctrl(e) && e.key.toLowerCase() === "v",
      use: { en: "Ctrl and V puts the copied words where the blinking line is.", hi: "Ctrl और V से कॉपी किए शब्द वहाँ चिपक जाते हैं जहाँ टिमटिमाती लाइन है।" },
      say: { en: "Hold Ctrl, then press V.", hi: "Ctrl दबाकर रखो, फिर V दबाओ।" },
      after: { en: "Remember: copy with C, paste with V.", hi: "याद रखो: C से कॉपी, V से पेस्ट।" } },
  ];
  let kbdIdx = -1;

  function showKeyboard(idx) {
    kbdIdx = ((idx % KBD_LESSONS.length) + KBD_LESSONS.length) % KBD_LESSONS.length;
    const item = KBD_LESSONS[kbdIdx];
    S.mode = "keys";
    show("keys");
    expand(true);
    $("#kTitle").textContent = tx(item.title);
    $("#kStep").textContent = `${kbdIdx + 1}/${KBD_LESSONS.length}`;
    $("#kUse").textContent = tx(item.use);
    $("#kText").textContent = "👉 " + tx(item.say);
    $("#kHint").textContent = S.lang === "hi" ? "अपने कीबोर्ड पर यह बटन दबाओ…" : "Press this on your keyboard…";
    $("#kVisual").innerHTML = item.caps
      .map((c) => (c === "+" ? `<span class="kbd-plus">+</span>` : `<span class="keycap">${c}</span>`))
      .join("");
    speak(tx(item.use) + " " + tx(item.say), S.lang); // what it is for first, then what to press
  }

  function show(section) {
    ["intro", "guide", "offer", "task", "terms", "keys", "menu"].forEach((id) => $("#" + id).classList.toggle("hidden", id !== section));
  }
  function showIntro(speakNow) {
    $("#inTitle").textContent = tx(T.inTitle);
    $("#inSub").textContent = tx(T.inSub);
    show("intro");
    expand(true);
    if (speakNow && S.caps && S.caps.intro) answerTurn(tx(S.caps.intro), speak(tx(S.caps.intro), S.lang));
  }

  const Orb = (window.Orb = {
    expand(on) { expand(on); },
    say(msg, lang) {
      if (lang) { S.lang = lang; labels(); }
      const t = tx(msg);
      const now = Date.now();
      awaiting = false;
      if (t && t === lastAiSay && now - lastAiAt < 1800 && V.isSpeaking()) return; // sent twice (after a stop it is a real repeat)
      lastAiSay = t; lastAiAt = now;
      addFeed("ai", t, `${DIDI.en}`);
      expand(true);
      if (mic !== "closed") { unsaid = t; return; } // the child is speaking: she does not talk over them; it is said if they say nothing
      return sayAloud(t);
    },
    /** The child has finished speaking: she is working out the words, not listening any more. */
    heard() { if (mic === "closed") return; mic = "closed"; setState("thinking"); },
    /** The microphone is really open now: speak. */
    opened() { if (mic !== "opening") return; mic = "open"; $("#status").textContent = tx(T.listening); document.body.classList.remove("mic-wait"); },
    /** What the child said, sent before her answer, so the chat is always in the right order. */
    said(t, noisy) {
      mic = "closed"; lastNoisy = !!noisy; unsaid = "";
      $("#you").textContent = ""; // it is in the chat now
      theirTurn(t);
    },
    partial(t) { if (mic !== "closed") $("#you").textContent = "“" + t + "…”"; },
    ui(st) {
      if (st.mode === "thinking") { if (!V.isSpeaking() && mic === "closed") setState("thinking"); M.mood($("#orb"), "think"); return; }
      awaiting = false; // a card is an answer too
      settle(700); // most cards come with a spoken line; if none comes she is ready again
      S.mode = st.mode;
      if (st.mode === "guide") {
        S.guide = Object.assign(S.guide || {}, st);
        const g = S.guide; show("guide"); expand(true);
        $("#gTitle").textContent = tx(g.title); $("#gText").textContent = tx(g.text || "");
        $("#gStep").textContent = g.step ? `${tx(T.step)} ${g.step}/${g.total}` : "";
        $("#gDots").innerHTML = Array.from({ length: g.total || 0 }, (_, i) => `<i class="${i + 1 < (g.step || 0) ? "done" : i + 1 === g.step ? "on" : ""}"></i>`).join("");
        $("#doBtn").classList.toggle("hidden", !g.can_do);
        $("#doBtn").classList.toggle("glow", !!g.offer_do);
        $("#nextBtn").classList.toggle("glow", !!g.confirm);
      } else if (st.mode === "tick") {
        $("#app").classList.remove("done-flash"); void $("#app").offsetWidth; $("#app").classList.add("done-flash"); M.mood($("#orb"), "happy");
      } else if (st.mode === "done") {
        S.guide = null; show("menu"); M.mood($("#orb"), "happy", 3000);
      } else if (st.mode === "offer") {
        $("#yesBtn").textContent = "✅ " + tx(st.yes); $("#noBtn").textContent = tx(st.no); show("offer"); expand(true);
      } else if (st.mode === "task") {
        $("#tTitle").textContent = tx(st.title); $("#tText").textContent = tx(st.text);
        $("#tStep").textContent = st.step ? `${st.step}/${st.total}` : "";
        $("#tGuide").classList.toggle("hidden", st.can_guide === false && !st.text);
        show("task"); expand(true);
      } else if (st.mode === "terms") {
        $("#tmTitle").textContent = tx(st.title); $("#tmText").textContent = tx(st.text);
        $("#tmStep").textContent = st.step ? `${st.step}/${st.total}` : "";
        $("#tmVisual").innerHTML = TERM_SVGS[st.id] || "";
        show("terms"); expand(true);
      } else if (st.mode === "help") {
        show("menu"); expand(true);
      } else { S.guide = null; show("menu"); }
    },
    async listen() {
      if (!(S.caps && S.caps.stt && S.caps.stt.available)) {
        show(S.guide ? "guide" : "menu"); expand(true);
        if (!S.guide) $("#askIn").focus();
        const reason = S.caps && S.caps.stt && S.caps.stt.reason ? ` (${S.caps.stt.reason})` : "";
        $("#cap").textContent = tx(T.noMic) + reason;
        return;
      }
      const wasTalking = V.isSpeaking();
      stop();
      const my = ++turn;
      mic = "opening"; hearing = true; setState("listening"); document.body.classList.add("mic-wait");
      $("#status").textContent = tx(T.micWait); $("#you").textContent = "";
      if (wasTalking) await new Promise((res) => setTimeout(res, 200)); // let the speakers go quiet first
      if (my !== turn) return;
      let r = null;
      try { r = await S.api.listen(); } catch (e) { r = { ok: false }; }
      if (my !== turn) return; // tapped again meanwhile: only the last tap counts
      mic = "closed"; hearing = false;
      if (r && r.ok === false && r.error) {
        setState("idle");
        if (r.error_code === "mic_permission") {
          const msg = S.lang === "hi"
            ? "माइक की अनुमति बंद है। कृपया Windows Settings → Privacy → Microphone में जाकर माइक ऑन करें, या नीचे टाइप करें।"
            : "Microphone access is blocked. Please allow microphone in Windows Settings → Privacy → Microphone, or type below.";
          $("#cap").textContent = msg;
          addFeed("ai", msg);
          expand(true);
          if ($("#askIn")) $("#askIn").focus();
          if (S.api && S.api.open_mic_settings) {
            const btn = document.createElement("button");
            btn.className = "btn";
            btn.style.cssText = "margin:4px 0 8px;font-size:12px;padding:6px 10px;";
            btn.textContent = S.lang === "hi" ? "⚙️ माइक सेटिंग खोलें" : "⚙️ Open Mic Settings";
            btn.onclick = () => S.api.open_mic_settings();
            $("#feed")?.appendChild(btn);
          }
        } else if (r.error_code === "mic_missing") {
          const msg = S.lang === "hi"
            ? "माइक नहीं मिला। चेक करें कि माइक जुड़ा है या नहीं — आप नीचे टाइप भी कर सकते हैं।"
            : "No microphone found. Please check your mic, or type below.";
          $("#cap").textContent = msg;
          addFeed("ai", msg);
          expand(true);
          if ($("#askIn")) $("#askIn").focus();
        } else {
          $("#cap").textContent = r.error;
        }
        return;
      }
      if (r && r.text && !r.unsure) {
        if (!r.told) Orb.said(r.text, r.noisy);
        return;
      }
      if (r && r.noisy) {
        lastNoisy = true;
        $("#cap").textContent = S.lang === "hi"
          ? "कमरे में शोर है — हेडफ़ोन लगाओ, पास से बोलो, या नीचे लिखो।"
          : "Room is noisy — use headphones, speak close, or type below.";
      }
      if (!(r && r.text) || r.unsure) $("#you").textContent = ""; // the live guess was not what she heard: do not leave it there
      if (unsaid) { sayAloud(unsaid); return; } // nothing was said over her answer: now she says it
      if (!V.isSpeaking()) setState("idle"); // (she may be asking to hear it again)
    },
  });

  const apiHeaders = () => {
    const t = document.querySelector('meta[name="pragya-token"]')?.content || "";
    return t ? { "X-Pragati-Token": t } : {};
  };

  async function bridge() {
    if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.boot === "function") return window.pywebview.api;
    const ok = await new Promise((res) => {
      let done = false;
      const fin = (v) => { if (!done) { done = true; clearInterval(iv); res(v); } };
      window.addEventListener("pywebviewready", () => fin(true), { once: true });
      const iv = setInterval(() => {
        if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.boot === "function") fin(true);
      }, 50);
      setTimeout(() => fin(false), 800);
    });
    if (ok) return window.pywebview.api;
    try {
      const orbProbe = await fetch("/orb-api/boot", { method: "POST", headers: apiHeaders(), body: "[]" });
      if (orbProbe.ok) return orbHttpApi();
    } catch (e) {}
    try {
      const probe = await fetch("/api/boot", { method: "POST", headers: apiHeaders(), body: "[]" });
      if (probe.ok) return webApi();
    } catch (e) {}
    return demoApi();
  }

  function orbHttpApi() {
    const call = async (m, ...args) => {
      const r = await fetch("/orb-api/" + m, { method: "POST", headers: apiHeaders(), body: JSON.stringify(args) });
      return r.ok ? r.json() : { ok: false };
    };
    const drain = async () => {
      for (let i = 0; i < 80; i++) {
        await new Promise((r) => setTimeout(r, 100));
        const evs = await call("poll");
        if (Array.isArray(evs) && evs.length) {
          for (const [kind, payload] of evs) {
            if (kind === "say") Orb.say(payload.msg, payload.lang);
            else if (kind === "ui") Orb.ui(payload);
          }
          settle();
          return;
        }
      }
      setState("idle");
    };
    return {
      boot: () => call("boot"),
      listen: async () => {
        const r = await call("listen");
        if (r && r.ok && r.text) drain();
        return r;
      },
      speak: (t, l, r) => call("speak", t, l, r),
      resize: (on) => call("resize", !!on),
      send_text: async (t) => { const r = await call("send_text", t); drain(); return r; },
      button: async (b) => { const r = await call("button", b); if (b !== "lessons") drain(); return r; },
      finish_listen: () => call("finish_listen"),
      cancel_listen: () => call("cancel_listen"),
      set_voice_prefs: (p) => call("set_voice_prefs", p),
      quit: () => call("quit"),
      voice_start: () => call("voice_start"),
      voice_heard: () => call("voice_heard"),
      voice_log: (m) => call("voice_log", m),
      voice_said: (t) => call("voice_said", t),
    };
  }

  function webApi() {
    const call = async (m, ...args) => {
      const r = await fetch("/api/" + m, { method: "POST", headers: apiHeaders(), body: JSON.stringify(args) });
      return r.ok ? r.json() : { ok: false };
    };
    const api = {
      boot: async () => {
        const b = await call("boot");
        setTimeout(() => {
          Orb.say({
            en: `Hello! I am ${DIDI.en}, your AI laptop helper. Ask me anything or tap Open Lessons to start.`,
            hi: `नमस्ते! मैं ${DIDI.hi} हूँ, तुम्हारी AI लैपटॉप सहायक। कुछ भी पूछो या सीखने के लिए पाठ और यात्रा दबाओ।`,
          });
          Orb.ui({ mode: "help" });
        }, 300);
        return Object.assign({ lang: S.lang }, b);
      },
      listen: async () => {
        const r = await call("listen", S.lang, null, 8.0, "agent");
        if (r && r.ok && r.text) api.send_text(r.text);
        return r;
      },
      speak: (t, l, r) => call("speak", t, l, r),
      resize: (on) => {
        if (!window.pywebview) {
          document.body.style.height = on ? "520px" : "124px";
        }
      },
      send_text: async (text) => {
        const res = await call("agent_command", text, S.lang);
        if (res && res.action === "open_lessons") window.open("/", "_blank");
        if (res && res.reply) Orb.say(res.reply, S.lang);
        settle();
        return res && res.action ? res.action : "ai";
      },
      button: async (b) => {
        if (b === "lessons") { window.open("/", "_blank"); return b; }
        if (b === "lang") { S.lang = S.lang === "hi" ? "en" : "hi"; labels(); return b; }
        if (b === "help") { Orb.ui({ mode: "help" }); return b; }
        if (b === "tour" || b === "what") return api.send_text(b === "tour" ? "show me around my laptop" : "what is this screen");
        return b;
      },
    };
    return api;
  }

  async function start() {
    // Render face, labels, and interactive controls immediately so the HUD is never blank
    M.fill();
    labels();
    setState("idle");
    show("menu");

    let orbDrag = null, orbMoved = false;
    let holdAt = 0; // this press opened the mic (its own click must not close it again)
    $("#orb").addEventListener("pointerdown", (e) => {
      if (!S.expanded) {
        orbDrag = { x: e.screenX, y: e.screenY };
        orbMoved = false;
        $("#orb").setPointerCapture && $("#orb").setPointerCapture(e.pointerId);
        return;
      }
      if (mic === "closed") { holdAt = Date.now(); Orb.listen(); }
    });
    $("#orb").addEventListener("pointermove", (e) => {
      if (!orbDrag || S.expanded) return;
      const dx = Math.round(e.screenX - orbDrag.x), dy = Math.round(e.screenY - orbDrag.y);
      if (Math.abs(dx) + Math.abs(dy) >= 4) {
        orbMoved = true;
        orbDrag = { x: e.screenX, y: e.screenY };
        S.api && S.api.move_by && S.api.move_by(dx, dy);
      }
    });
    $("#orb").addEventListener("pointerup", () => {
      orbDrag = null;
      if (holdAt && Date.now() - holdAt > 450 && mic === "open") { // held while speaking, like a walkie-talkie
        S.api && S.api.finish_listen && S.api.finish_listen();
      }
    });
    $("#orb").addEventListener("click", () => {
      if (orbMoved) { orbMoved = false; return; }
      if (!S.expanded) {
        expand(true);
        return;
      }
      if (holdAt) { holdAt = 0; return; }
      micTap();
    });
    $("#micBtn").addEventListener("click", micTap);
    $("#more").addEventListener("click", () => expand(!S.expanded));
    // The child went to another app (a game, Paint, a video): after a short while Didi folds into the small
    // circle so she is not in the way. Never while she is talking or listening, or guiding a live task.
    let awayTimer = 0;
    window.addEventListener("blur", () => {
      clearTimeout(awayTimer);
      awayTimer = setTimeout(() => {
        const b = document.body.classList;
        const talking = b.contains("listening") || b.contains("speaking") || b.contains("thinking") || (V.isPaused && V.isPaused());
        const helping = ["guide", "offer", "task"].some((id) => !$("#" + id).classList.contains("hidden"));
        if (S.expanded && !talking && !helping && !document.hasFocus()) expand(false);
      }, 12000);
    });
    window.addEventListener("focus", () => clearTimeout(awayTimer));
    if ($("#closeOrb")) $("#closeOrb").addEventListener("click", () => {
      stop();
      if (S.api && S.api.quit) S.api.quit();
      else expand(false);
    });
    const pauseBtn = $("#pause");
    const showPause = (p, sp) => {
      if (!pauseBtn) return;
      pauseBtn.disabled = !sp && !p;
      pauseBtn.textContent = p ? "▶️" : "⏸️";
      pauseBtn.setAttribute("aria-pressed", !!p);
    };
    showPause(false, false);
    V.onPause && V.onPause(showPause);
    if (pauseBtn) pauseBtn.addEventListener("click", () => V.togglePause && V.togglePause());
    // Voice off / on, shared with the lessons window: captions still show everything she says.
    const showMute = (m) => { $("#mute").textContent = m ? "🔇" : "🔊"; $("#mute").setAttribute("aria-pressed", m); };
    showMute(V.isMuted());
    V.onMute(showMute);
    // No spoken "voice is on": it would replace what Didi is guiding the child through. The button shows the state.
    $("#mute").addEventListener("click", () => V.setMuted(!V.isMuted()));
    $("#lang").addEventListener("click", () => {
      S.lang = S.lang === "hi" ? "en" : "hi";
      labels();
      if (S.api && S.api.button) S.api.button("lang");
    });
    document.querySelectorAll("[data-btn]").forEach((b) => b.addEventListener("click", async () => {
      const name = b.dataset.btn;
      stop();
      if (!S.api) return;
      if (name !== "stop" && name !== "stop_task") setState("thinking"); // the tap is seen at once
      const r = await Promise.resolve(S.api.button(name)).catch(() => "none");
      if (r === "none") settle(); else if (name === "lessons") settle(3000);
    }));
    document.querySelectorAll("[data-say]").forEach((b) => b.addEventListener("click", () => {
      stop();
      const label = tx(T[b.querySelector("[data-t]").dataset.t]);
      theirTurn(label);
      if (S.api) S.api.send_text(b.dataset.say);
    }));
    $("#ask").addEventListener("submit", (e) => {
      e.preventDefault();
      const v = $("#askIn").value.trim();
      if (!v) return;
      $("#askIn").value = "";
      stop(); // a new question: she stops the old line at once
      $("#you").textContent = "";
      theirTurn(v);
      if (S.api) S.api.send_text(v);
    });
    $("#keysChip").addEventListener("click", () => { stop(); showKeyboard(0); });
    $("#inKeysBtn").addEventListener("click", () => { stop(); showKeyboard(0); });
    $("#inHearBtn").addEventListener("click", () => { stop(); showIntro(true); });
    $("#askIn").addEventListener("input", () => { if ($("#askIn").value) closeMic(); }); // they chose to write: no need to listen
    $("#inMenuBtn").addEventListener("click", () => { stop(); show("menu"); });
    $("#kNextBtn").addEventListener("click", () => { stop(); showKeyboard(kbdIdx + 1); });
    $("#kCloseBtn").addEventListener("click", () => { stop(); S.mode = "idle"; show("menu"); });
    document.addEventListener("keydown", (e) => {
      if (S.mode === "keys" && !$("#keys").classList.contains("hidden")) {
        const item = KBD_LESSONS[kbdIdx];
        if (item && item.match(e)) {
          e.preventDefault();
          document.querySelectorAll("#kVisual .keycap").forEach((k) => k.classList.add("hit"));
          $("#app").classList.remove("done-flash"); void $("#app").offsetWidth; $("#app").classList.add("done-flash");
          $("#kHint").textContent = "✅ " + tx(item.after);
          const at = kbdIdx;
          Promise.resolve(speak(tx({ en: "Well done! ", hi: "शाबाश! " }) + tx(item.after), S.lang))
            .then(() => setTimeout(() => { if (S.mode === "keys" && kbdIdx === at) showKeyboard(kbdIdx + 1); }, 900));
          return;
        }
        if (!["Shift", "Control", "Meta", "Alt"].includes(e.key)) {
          $("#kHint").textContent = (S.lang === "hi" ? "तुमने दबाया: " : "You pressed: ") + (e.key === " " ? "Space" : e.key);
        }
        return;
      }
      if (e.key === "Escape") stop();
    });

    try {
      S.api = await bridge();
      await V.init({ api: () => S.api, caps: () => S.caps, cap: () => $("#cap"), state: (st) => setState(st),
        sound: (on) => { if (document.body.classList.contains("speaking")) $("#status").textContent = tx(on ? T.speaking : T.wait); }, claim: () => S.api.voice_start && S.api.voice_start() });
      S.caps = await S.api.boot();
      if (S.caps && S.caps.voice_prefs && V.applyPrefs) V.applyPrefs(S.caps.voice_prefs);
      if (S.caps && S.caps.setup_problems && S.caps.setup_problems.length) { // copied models are incomplete: say it plainly
        addFeed("ai", S.lang === "hi"
          ? "⚠️ टीचर के लिए: कुछ फ़ाइलें पूरी कॉपी नहीं हुईं, इसलिए आवाज़, सुनना या AI ठीक से काम नहीं करेंगे। पेनड्राइव से models फ़ोल्डर फिर से कॉपी करें। (" + S.caps.setup_problems[0] + ")"
          : "⚠️ For the teacher: some files were not copied completely, so voice, listening or AI may not work. Copy the models folder from the pendrive again. (" + S.caps.setup_problems[0] + ")", "Setup");
      }
      S.lang = (S.caps && S.caps.lang) || S.lang;
      labels();
      if (S.caps && S.caps.quiet) {
        // Windows started her at login: a small quiet circle until the child taps her.
        expand(false);
        $("#cap").textContent = S.lang === "hi" ? "ज़रूरत हो तो मुझे दबाओ" : "Tap me when you need me";
        return;
      }
      expand(true);
      if (S.api.demo) {
        $("#cap").textContent = "Bridge not connected (demo mode)";
      } else if (S.caps && S.caps.intro) {
        showIntro(true);
      } else if (S.caps && S.caps.stt && S.caps.stt.available) {
        $("#cap").textContent = S.lang === "hi" ? "माइक और आवाज़ तैयार हैं — बोलो या लिखो!" : "Mic & Voice ready — speak or type!";
      }
    } catch (err) {
      $("#cap").textContent = "Init error: " + (err && err.message ? err.message : String(err));
    }
  }

  function demoApi() {
    return {
      demo: true,
      boot: async () => ({ lang: "hi", stt: { available: false }, tts: { engine_langs: [] } }),
      listen: async () => ({ ok: false }),
      speak: async () => ({ ok: false }),
      resize: () => {},
      send_text: async () => "demo",
      button: async () => "demo",
    };
  }

  /* Her everyday lines are made ahead, one at a time, only while nothing is happening, and stay on the laptop
     (voice-cache): then she answers "नमस्ते", praise and the keyboard lessons without any wait. */
  async function warmLines() {
    let chat = {};
    try { chat = await DIDI.json(await fetch("content/chat.json")); } catch (e) {}
    const flat = (x) => (!x ? [] : Array.isArray(x) ? x.flatMap(flat) : x[S.lang] ? [].concat(x[S.lang]).filter((l) => typeof l === "string") : typeof x === "object" ? Object.values(x).flatMap((v) => (typeof v === "object" ? flat(v) : [])) : []);
    const lines = [].concat(flat(chat.moments), KBD_LESSONS.flatMap((k) => [tx(k.use) + " " + tx(k.say), tx({ en: "Well done! ", hi: "शाबाश! " }) + tx(k.after)]))
      .filter((l) => l && !/[{}]/.test(l));
    const lang = S.lang;
    let quietFrom = Date.now();
    for (const l of new Set(lines)) {
      for (;;) { // wait for four quiet seconds: the child always comes first
        if (S.lang !== lang) return warmLines();
        if (mic !== "closed" || V.isSpeaking() || isState("thinking") || isState("paused")) quietFrom = Date.now();
        if (Date.now() - quietFrom > 4000 && !V.isMuted()) break;
        await new Promise((r) => setTimeout(r, 500));
      }
      await V.prewarm([l], lang);
      await new Promise((r) => setTimeout(r, 250));
    }
  }

  document.addEventListener("DOMContentLoaded", () => start().then(() => setTimeout(warmLines, 20000)));
})();
