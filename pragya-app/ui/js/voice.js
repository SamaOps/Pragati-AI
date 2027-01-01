/* Computer Didi's voice, shared by the lessons window and the floating helper.
   ONE voice, everywhere: the Swara voice (ui/swara-voice, Piper running inside the app, offline) speaks
   every Hindi and English line, in both windows.
   - Hindi lines: English words in them are respelled in Devanagari first (ui/content/pronounce.json,
     the same list the laptop voice uses: Control -> कंट्रोल), so Swara says them like an Indian teacher.
   - Once Swara has spoken on this laptop, no other voice is ever used: if one line fails, the caption
     still shows and the next line is Swara again.
   - Only if Swara cannot start at all on this laptop (missing files, very old WebView) does the laptop
     voice or a Windows voice speak, so a child is never left in silence; the teacher screen shows this.
   - Only one window talks: starting to talk tells the other window (helper or lessons) to stop.
   While she talks, the caption lights up word by word. */
"use strict";
(function () {
  const O = { api: () => null, caps: () => null, cap: () => null, rate: () => 1, state: () => {}, claim: () => {} };
  /* Voice problems go to pragya.log (api.voice_log), so a silent didi can be explained. A few lines at most. */
  let logged = 0;
  const report = (what, e) => {
    const msg = what + (e ? ": " + String((e && (e.message || e.name)) || e) : "");
    console.warn("voice:", msg);
    if (logged++ >= 20) return;
    try { const a = O.api(); if (a && a.voice_log) Promise.resolve(a.voice_log(msg)).catch(() => {}); } catch (x) {}
  };
  let speaking = false, paused = false;
  let VOICES = [];
  const VOICE = { rate: 0.92, pitch: 1.12, prefer: { hi: ["Swara", "Kalpana", "hi-IN"], en: ["Neerja", "Heera", "en-IN"] } };
  let audioEl = null, token = 0, manifest = null, capWords = [];
  /* Voice off (a classroom, a bus, a quiet place): Didi only shows her words. One switch for both windows
     (same localStorage + SQLite settings), kept after a restart. */
  const MUTE_KEY = "pragati.mute";
  let muted = false;
  try { muted = localStorage.getItem(MUTE_KEY) === "1"; } catch (e) {}
  const muteListeners = [], pauseListeners = [];
  const emitMute = () => muteListeners.forEach((f) => { try { f(muted); } catch (e) {} });
  const emitPause = () => pauseListeners.forEach((f) => { try { f(paused, speaking); } catch (e) {} });
  /* Voice off does not throw her line away: the sound is held at the exact word, her words stay on screen
     (and whoever waits for the line carries on, as when the voice was off from the start). Voice on plays
     the rest from that word. A line that only showed while the voice was off is said when it comes back on.
     The microphone is not touched: she still hears the child with her voice off. */
  let held = null;       // { tk } the line whose sound is held by voice off
  let silentLine = null; // { text, lang, at } the last line shown while the voice was off
  function hold() {
    if (!speaking) return;
    held = { tk: token, userPaused: paused };
    if (!paused) {
      if (swara && swara.pauseSpeaking) { try { swara.pauseSpeaking(); } catch (e) {} }
      if (audioEl && !audioEl.paused) { try { audioEl.pause(); } catch (e) {} }
      if ("speechSynthesis" in window && speechSynthesis.speaking) { try { speechSynthesis.pause(); } catch (e) {} }
      paused = true;
    }
    karaoke(1); setWaiting(false);
    O.state("idle"); emitPause();
    if (release) { const r = release; release = null; r(); }
  }
  function unhold(speakMissed) {
    const h = held; held = null;
    if (h && h.tk === token && speaking) {
      if (!h.userPaused) { paused = false; if (!resumeSound()) { stop(); return; } O.state("speaking"); emitPause(); }
      return;
    }
    const s = silentLine; silentLine = null;
    if (speakMissed && s && Date.now() - s.at < 90000) say(s.text, s.lang, s.opts);
  }
  function resumeSound() {
    let ok = false;
    if (swara && swara.resumeSpeaking) { try { ok = swara.resumeSpeaking() || ok; } catch (e) {} }
    if (audioEl && audioEl.paused) { try { audioEl.play().catch(() => {}); ok = true; } catch (e) {} }
    if ("speechSynthesis" in window && speechSynthesis.paused) { try { speechSynthesis.resume(); ok = true; } catch (e) {} }
    return ok || (swara && swara.isSpeaking && swara.isSpeaking());
  }
  function syncMute() {
    if (swara && swara.setMuted) { try { swara.setMuted(muted); } catch (e) {} }
    if (audioEl) { try { audioEl.muted = muted; } catch (e) {} }
    if (muted && "speechSynthesis" in window && speechSynthesis.speaking) { try { speechSynthesis.cancel(); } catch (e) {} }
  }
  function setMuted(on, persist = true, speakMissed = true) {
    if (!!on === muted) return;
    muted = !!on;
    try { localStorage.setItem(MUTE_KEY, muted ? "1" : "0"); } catch (e) {}
    syncMute();
    if (muted) unfollow(); // no sound to follow: the words can all be read now
    if (!muted && !speaking && speakMissed) {
      const s = silentLine; silentLine = null;
      if (s && Date.now() - s.at < 90000) say(s.text, s.lang, s.opts);
    }
    emitMute();
    if (persist) {
      try { const a = O.api(); if (a && a.set_voice_prefs) Promise.resolve(a.set_voice_prefs({ muted })).catch(() => {}); } catch (e) {}
    }
  }
  function applyPrefs(prefs) {
    if (!prefs || typeof prefs !== "object") return;
    if (typeof prefs.muted === "boolean" && prefs.muted !== muted) setMuted(prefs.muted, false, false);
  }
  if (window.addEventListener) window.addEventListener("storage", (e) => {
    if (e.key !== MUTE_KEY) return;
    const m = e.newValue === "1";
    if (m === muted) return;
    muted = m;
    syncMute();
    emitMute();
  });
  let swara = null;
  // Swara's state on this laptop: "loading" -> "ok" (has spoken) or "failed" (could not start).
  let swaraState = "loading";
  let PRON = { words: {}, rx: null, letters: {} };
  function loadVoices() { if ("speechSynthesis" in window) VOICES = speechSynthesis.getVoices().filter((v) => v.localService); }
  if ("speechSynthesis" in window) { loadVoices(); speechSynthesis.onvoiceschanged = loadVoices; }

  /** Same as pragya/textkey.py: used to find pre-recorded audio for a sentence. */
  function textKey(text) {
    let h = 5381;
    for (const ch of String(text).split(/\s+/).filter(Boolean).join(" ")) {
      const c = ch.codePointAt(0);
      if (c > 0xffff) continue;
      h = (Math.imul(h, 33) ^ c) >>> 0;
    }
    return h.toString(16).padStart(8, "0");
  }
  /** Same split as tools/prerender_audio.py, so each recorded sentence can be found. */
  const sentences = (text) => text.split(/(?<=[.!?\u0964])\s+/).map((x) => x.trim()).filter(Boolean);
  const clean = (text) => String(text).replace(/[\u{1F000}-\u{1FFFF}☀-➿]/gu, "").replace(/_{2,}/g, " ... ").replace(/\s+/g, " ").trim();

  /* A child's name typed in English letters, in Devanagari for the Hindi voice. Same rules as pragya/translit.py. */
  const T_CONS = [["chh", "छ"], ["ksh", "क्ष"], ["shr", "श्र"], ["gya", "ज्ञ"], ["kh", "ख"], ["gh", "घ"], ["ch", "च"], ["jh", "झ"],
    ["th", "थ"], ["dh", "ध"], ["ph", "फ"], ["bh", "भ"], ["sh", "श"], ["ng", "ङ्ग"], ["k", "क"], ["g", "ग"], ["c", "क"], ["j", "ज"],
    ["t", "त"], ["d", "द"], ["n", "न"], ["p", "प"], ["f", "फ़"], ["b", "ब"], ["m", "म"], ["y", "य"], ["r", "र"], ["l", "ल"],
    ["v", "व"], ["w", "व"], ["s", "स"], ["h", "ह"], ["z", "ज़"], ["q", "क"], ["x", "क्स"]];
  const T_VOW = [["aa", "आ", "ा"], ["ee", "ई", "ी"], ["ii", "ई", "ी"], ["oo", "ऊ", "ू"], ["uu", "ऊ", "ू"], ["ai", "ऐ", "ै"],
    ["au", "औ", "ौ"], ["ou", "औ", "ौ"], ["a", "अ", ""], ["i", "इ", "ि"], ["u", "उ", "ु"], ["e", "ए", "े"], ["o", "ओ", "ो"]];
  const take = (w, i, table) => table.find((r) => w.startsWith(r[0], i)) || null;
  function nameToDevanagari(word) {
    const w = word.toLowerCase().replace(/([bcdfghjklmnpqrstvwxyz])\1/g, "$1");
    const out = []; let i = 0, prevCons = false;
    while (i < w.length) {
      const v = take(w, i, T_VOW);
      if (v) {
        let [letters, alone, sign] = v; const end = i + letters.length === w.length;
        if (letters === "a" && end && prevCons) sign = "ा";
        if (letters === "i" && end) { alone = "ई"; sign = "ी"; }
        out.push(prevCons ? sign : alone); prevCons = false; i += letters.length; continue;
      }
      const c = take(w, i, T_CONS);
      if (!c) { out.push(w[i]); prevCons = false; i += 1; continue; }
      const [letters, deva] = c, nxt = i + letters.length;
      if (letters === "y" && nxt === w.length && prevCons) { out.push("ी"); prevCons = false; i = nxt; continue; }
      if ((letters === "n" || letters === "m") && !prevCons && out.length && nxt < w.length && !"yrlvwh".includes(w[nxt])
          && take(w, nxt, T_CONS) && !take(w, nxt, T_VOW)) { out.push("ं"); i = nxt; continue; }
      if (prevCons) out.push("्");
      out.push(deva); prevCons = true; i = nxt;
    }
    return out.join("");
  }
  /** Same as speakable_hindi() in pragya/tts.py: English words in a Hindi line, respelled for the voice. */
  function speakableHindi(text) {
    text = text.replace(/[«»]/g, ""); // English-voice marks: say() already split them off (see voiceParts)
    if (!/[A-Za-z]/.test(text)) return text;
    text = text.replace(/(?<=[A-Za-z])\.(?=[A-Za-z])/g, " डॉट ");
    if (PRON.rx) text = text.replace(PRON.rx, (m) => PRON.words[m.toLowerCase()] || m);
    text = text.replace(/(?<![A-Za-z])[A-Z][a-z]{1,15}(?![A-Za-z])/g, (m) => nameToDevanagari(m)); // "Aman" -> "अमन"
    text = text.replace(/(?<![A-Za-z])([A-Za-z])(?![A-Za-z'])/g, (m) => PRON.letters[m.toLowerCase()] || m);
    return text;
  }
  /** What Swara is given: the screen keeps the written words; only the voice hears these. */
  function forVoice(text, lang) {
    if (lang === "hi") return speakableHindi(text);
    return text.replace(/\bAI\b/g, "A I").replace(/\bCtrl\b/gi, "Control").replace(/\bURL\b/g, "U R L");
  }
  function setPronounce(d) {
    const words = {};
    for (const [k, v] of Object.entries((d && d.words) || {})) words[k.toLowerCase()] = v;
    const keys = Object.keys(words).sort((a, b) => b.length - a.length).map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    PRON = { words, letters: (d && d.letters) || {}, rx: keys.length ? new RegExp("(?<![A-Za-z])(" + keys.join("|") + ")(?![A-Za-z])", "gi") : null };
  }

  function pickVoice(lang) {
    // Friendly Indian voices first (Microsoft Swara / Kalpana for Hindi, Neerja / Heera for English),
    // then any Indian voice, then any voice of the language.
    for (const want of VOICE.prefer[lang] || []) {
      const w = want.toLowerCase();
      const v = VOICES.find((x) => x.name.toLowerCase().includes(w)) || VOICES.find((x) => x.lang.toLowerCase().replace("_", "-") === w);
      if (v) return v;
    }
    const prefs = lang === "hi" ? [/^hi/i] : [/en[-_]IN/i, /en[-_]GB/i, /^en/i];
    for (const re of prefs) { const v = VOICES.find((x) => re.test(x.lang)); if (v) return v; }
    return null;
  }

  /* karaoke caption */
  /* While she speaks (`follow`) each word of the caption appears as she says it, so what is on the screen is what
     is heard. `live`: the line is also written in full elsewhere (the chat), so the caption is only a subtitle of her
     voice: it goes away when she is quiet, and the same words never stand on the screen twice. */
  let box = null, litNow = null, lateTimer = 0, liveLine = false;
  function setCaption(text, follow, live) {
    text = String(text).replace(/[«»]/g, ""); // the marks only pick the English voice
    unfollow();
    capWords = []; litNow = null; liveLine = !!live; box = O.cap();
    if (!box) return;
    if (live && !follow) { box.innerHTML = ""; return; } // no sound: the chat has the words
    fillBox(box, text);
    if (!follow) return;
    box.classList.add("follow");
    // Her voice is late (a slow laptop, a new long sentence): show the words faintly, never an empty box.
    lateTimer = setTimeout(() => { if (!spoken && box) box.classList.add("late"); }, 2500);
  }
  function unfollow() { clearTimeout(lateTimer); if (box) box.classList.remove("follow", "late"); }
  /** She is quiet now: the whole line stays to be read, or goes away if it is written in the chat. */
  function endCaption() {
    karaoke(1);
    if (liveLine && box) { box.innerHTML = ""; capWords = []; liveLine = false; }
  }
  function fillBox(cap, text) {
    cap.innerHTML = ""; cap.scrollTop = 0;
    const total = text.length || 1; let pos = 0;
    for (const part of text.split(/(\s+)/)) {
      if (!part) continue;
      if (/^\s+$/.test(part)) { cap.appendChild(document.createTextNode(part)); pos += part.length; continue; }
      const w = document.createElement("span"); w.className = "w"; w.textContent = part;
      capWords.push([w, pos / total]); cap.appendChild(w); pos += part.length;
    }
  }
  function karaoke(frac) {
    let last = null;
    for (const c of capWords) { const on = frac > 0 && c[1] <= frac; c[0].classList.toggle("lit", on); if (on) last = c; }
    if (frac >= 1) unfollow();
    // The caption holds two lines: keep the word she is on in sight.
    if (!last || last === litNow || !box || !box.getBoundingClientRect) return;
    litNow = last;
    const w = last[0].getBoundingClientRect(), b = box.getBoundingClientRect();
    if (w.bottom > b.bottom + 1) box.scrollTop += w.bottom - b.bottom;
    else if (w.top < b.top - 1) box.scrollTop -= b.top - w.top;
  }
  /* From asking her to speak until the first sound: her mouth waits too (css .voice-wait). */
  let waiting = false, everHeard = false;
  function setWaiting(on) {
    if (waiting === on) return;
    waiting = on;
    if (document.documentElement && document.documentElement.classList) document.documentElement.classList.toggle("voice-wait", on);
    if (O.sound) { try { O.sound(!on); } catch (e) {} }
  }
  /* How much of the line she has really said (0..1), read from the sound itself. The caption lights up by it,
     and the blackboard writes each word by it (chalk.js). A line may be said in pieces (Hindi, «English», Hindi). */
  let spoken = 0, seg = { at: 0, span: 1, lens: [] };
  function mark(f) {
    if (f > 0 && waiting) {
      setWaiting(false);
      // Her first word has sounded: now the heavy listening model may load (it would have slowed her down).
      if (!everHeard) { everHeard = true; try { const a = O.api(); if (a && a.voice_heard) Promise.resolve(a.voice_heard()).catch(() => {}); } catch (e) {} }
    }
    spoken = seg.at + seg.span * Math.max(0, Math.min(1, f)); karaoke(spoken);
  }
  function markSwara() {
    const p = swara && swara.progress ? swara.progress() : null;
    if (!p) return;
    // sentence lengths as written on the screen (the voice may hear longer, respelled words)
    const L = seg.lens.length === p.n ? seg.lens : p.lengths, sum = L.reduce((a, b) => a + b, 0) || 1;
    mark((L.slice(0, p.i).reduce((a, b) => a + b, 0) + L[p.i] * p.f) / sum);
  }

  function playSrc(src, tk, from = 0, to = 1) {
    return new Promise((res) => {
      if (tk !== token) return res(false);
      audioEl = new Audio(src); audioEl.muted = muted; audioEl.playbackRate = Math.max(0.75, Math.min(1.6, Number(O.rate()) || 1));
      audioEl.ontimeupdate = function () { if (tk === token && this.duration) mark(from + (to - from) * (this.currentTime / this.duration)); };
      audioEl.onended = () => { if (!paused || tk !== token) res(true); else { const iv = setInterval(() => { if (!paused || tk !== token) { clearInterval(iv); res(true); } }, 80); } };
      audioEl.onerror = () => res(false);
      if (!paused) audioEl.play().catch(() => res(false));
      // the sound stopped moving (device lost): do not wait for ever
      const a = audioEl; let at = -1, still = 0;
      const iv = setInterval(() => {
        if (tk !== token || a.ended || a !== audioEl) return clearInterval(iv);
        still = paused || a.currentTime !== at ? 0 : still + 500; at = a.currentTime;
        if (still >= 5000) { clearInterval(iv); a.pause(); res(false); }
      }, 500);
    });
  }
  function browserSpeak(text, lang, tk, from = 0, to = 1) {
    return new Promise((res) => {
      if (!("speechSynthesis" in window) || tk !== token) return res();
      const u = new SpeechSynthesisUtterance(text);
      const v = pickVoice(lang); if (v) u.voice = v;
      u.lang = v ? v.lang : lang === "hi" ? "hi-IN" : "en-IN";
      u.rate = VOICE.rate * O.rate(); u.pitch = VOICE.pitch;
      let real = false, est = null; // some voices never tell which word they are on: then it is estimated from the time
      u.onboundary = (e) => { real = true; if (tk === token) mark(from + (to - from) * ((e.charIndex + 1) / text.length)); };
      u.onstart = () => { let t = 0; est = setInterval(() => { if (tk !== token || real) return clearInterval(est); if (!paused) t += 100; mark(from + (to - from) * Math.min(0.95, t * u.rate / (text.length * 75))); }, 100); };
      let done = false; const fin = () => { if (!done) { done = true; clearInterval(est); res(); } };
      u.onend = u.onerror = fin;
      speechSynthesis.speak(u);
      setTimeout(fin, 1500 + text.length * 110); // some engines never fire onend
    });
  }
  const voiceId = (lang) => { const c = O.caps(); return (c && c.tts && c.tts.voice_id && c.tts.voice_id[lang]) || null; };
  /** Recordings are used only when they were made with the voice that speaks live. */
  const recOk = (lang) => !!(manifest && manifest.voice && voiceId(lang) && manifest.voice[lang] === voiceId(lang));
  const hasAudio = (lang, t) => recOk(lang) && !!(manifest[lang] && manifest[lang].includes(textKey(t)));
  /** Recorded sentences play as they are; the sentences between them are joined and spoken live. */
  function plan(text, lang) {
    if (hasAudio(lang, text)) return [{ text, rec: true, from: 0, to: 1 }];
    const out = []; let at = 0;
    for (const s of sentences(text)) {
      const i = text.indexOf(s, at); const from = i / text.length, to = (i + s.length) / text.length; at = i + s.length;
      const rec = hasAudio(lang, s), last = out[out.length - 1];
      if (!rec && last && !last.rec) { last.text += " " + s; last.to = to; } else out.push({ text: s, rec, from, to });
    }
    return out;
  }
  const live = (lang) => { const c = O.caps(); return !!(c && c.tts && c.tts.engine_langs.includes(lang)); };

  function pause() {
    if (!speaking || paused || held) return false;
    paused = true;
    if (swara && swara.pauseSpeaking) { try { swara.pauseSpeaking(); } catch (e) {} }
    if (audioEl && !audioEl.paused) { try { audioEl.pause(); } catch (e) {} }
    if ("speechSynthesis" in window && speechSynthesis.speaking) { try { speechSynthesis.pause(); } catch (e) {} }
    O.state("paused");
    emitPause();
    return true;
  }
  function resume() {
    if (!speaking || !paused || held) return false;
    paused = false;
    if (swara && swara.resumeSpeaking) { try { swara.resumeSpeaking(); } catch (e) {} }
    if (audioEl && audioEl.paused) { try { audioEl.play().catch(() => {}); } catch (e) {} }
    if ("speechSynthesis" in window && speechSynthesis.paused) { try { speechSynthesis.resume(); } catch (e) {} }
    O.state("speaking");
    emitPause();
    return true;
  }
  function togglePause() { return paused ? resume() : pause(); }
  /** Say the line she is on again from its start (used when the speed changes). False when she is quiet. */
  function respeak() {
    if (!speaking || muted || held) return false;
    cuts++;
    if (paused) { paused = false; O.state("speaking"); emitPause(); }
    if (swara) { try { swara.stopSpeaking(); } catch (e) {} }
    if (audioEl) { const a = audioEl; audioEl = null; try { a.pause(); } catch (e) {} if (a.onended) a.onended(); }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    return true;
  }

  function stop() {
    token++;
    held = null;
    if (release) { const r = release; release = null; r(); }
    const wasPaused = paused;
    paused = false;
    setWaiting(false);
    if (speaking || wasPaused) { speaking = false; O.state("idle"); emitPause(); }
    if (swara) { try { swara.stopSpeaking(); } catch (e) {} }
    if (audioEl) { audioEl.pause(); audioEl = null; }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    endCaption();
  }
  /* English inside a Hindi line: «Good morning» is spoken by the English voice, the rest by the Hindi voice,
     so a child learning English hears the real English sound, not a Hindi respelling. (The Python fallback
     voice reads the whole line in Hindi.) The guillemets stay in the caption, where they read like quotation marks. */
  function voiceParts(text, lang) {
    if (lang !== "hi" || !text.includes("«")) return [[text.replace(/[«»]/g, ""), lang]];
    const out = []; let last = 0;
    for (const m of text.matchAll(/«([^»]+)»/g)) {
      const before = text.slice(last, m.index).trim();
      if (/[\p{L}\p{N}]/u.test(before)) out.push([before, "hi"]);
      if (m[1].trim()) out.push([m[1].trim(), "en"]);
      last = m.index + m[0].length;
    }
    const tail = text.slice(last).replace(/[«»]/g, "").trim();
    if (tail && /[\p{L}\p{N}]/u.test(tail)) out.push([tail, "hi"]);
    return out;
  }
  /** The silence between two pieces of a line: a full stop, a comma, or none in the middle of a sentence.
      The marks are read from the line itself, because a lone "।" between two pieces is not a piece. */
  function partGap(text, a, b, from) {
    const i = text.indexOf(a, from), j = i < 0 ? -1 : text.indexOf(b, i + a.length);
    const mid = a.slice(-1) + (j < 0 ? "" : text.slice(i + a.length, j)) + b.slice(0, 1);
    const ms = /[.!?।]/.test(mid) ? 340 : /[,;:]/.test(mid) ? 130 : 0;
    return Math.round(ms / Math.max(0.8, Math.min(1.5, Number(O.rate()) || 1)));
  }
  const heard = (parts) => parts.map(([p, l]) => [forVoice(p, l), l]);
  /** Speak one piece in one language (no caption change). */
  let failedAt = 0, cuts = 0, release = null;
  async function speakOne(t, lang, tk) {
    const c0 = cuts, cut = () => tk !== token || cuts !== c0;
    if (swaraState === "failed" && swara && Date.now() - failedAt > 30000) swaraState = "loading"; // try Swara again later, not never
    if (swara && swaraState !== "failed" && (lang === "hi" || lang === "en")) {
      const rate = Math.max(0.75, Math.min(1.6, Number(O.rate()) || 1));
      try {
        await swara.speak(forVoice(t, lang), lang, rate);
        swaraState = "ok";
        return;
      } catch (e) {
        if (cut()) return; // stopped on purpose (or restarted at a new speed)
        const msg = String(e && e.message || e || "");
        report(`Swara could not say a line (${lang}, state ${swaraState})`, e);
        if (swaraState === "ok" && !/timed out/i.test(msg)) { // (after a time-out it was already tried on a new engine)
          // Swara worked before: try the line once more; if it fails again, the backup voice says it (never silence).
          try { await swara.speak(forVoice(t, lang), lang, rate); return; }
          catch (e2) { if (cut()) return; report("Swara retry failed, using the backup voice", e2); }
        } else if (/timed out/i.test(msg)) {
          swaraState = "failed"; failedAt = Date.now(); // the backup voice carries on; Swara is tried again in half a minute
        } else if (/blocked audio|NotAllowedError/i.test(msg)) {
          console.warn("Swara waiting for user interaction, using fallback:", msg);
        } else {
          try { await swara.preloadVoice(lang); swaraState = "ok"; await swara.speak(forVoice(t, lang), lang, rate); return; }
          catch (e2) {
            const msg2 = String(e2 && e2.message || e2 || "");
            if (!/blocked audio|NotAllowedError/i.test(msg2)) { swaraState = "failed"; failedAt = Date.now(); }
            report("Swara voice could not start", e2);
          }
        }
      }
    }
    if (cut()) return;
    if (!live(lang)) { await browserSpeak(t, lang, tk); return; }
    const r = await Promise.resolve(O.api().speak(t, lang, O.rate())).catch(() => null);
    if (r && r.ok) {
      const played = await playSrc(r.audio, tk, 0, 1);
      if (!played && !cut()) await browserSpeak(t, lang, tk, 0, 1);
    } else if (!cut()) {
      await browserSpeak(t, lang, tk, 0, 1);
    }
  }
  /** Show and speak text. Resolves when she stops: true when the line was said to its end, false when something
      else stopped it. opts.next: lines she will say after this one, made ready meanwhile. opts.caption: other words for the caption (the line itself is on the blackboard). */
  async function say(text, lang, opts = {}) {
    const t = clean(text);
    stop(); spoken = 0; setCaption(opts.caption || text, !!t && !muted && !opts.caption, opts.live);
    if (opts.caption) { karaoke(1); capWords = []; }
    const tk = token;
    if (!t) { karaoke(1); return true; }
    if (muted) {
      // No sound: show the full caption immediately and resolve without artificial lag.
      silentLine = { text, lang, opts, at: Date.now() };
      endCaption();
      await new Promise((r) => setTimeout(r, 40));
      return tk === token;
    }
    silentLine = null;
    speaking = true; paused = false; O.state("speaking"); emitPause(); setWaiting(true);
    // Resolves when the line ends, or at once when the voice is turned off (the rest is held, not lost).
    const released = new Promise((r) => { release = r; });
    try { O.claim(); } catch (e) {}
    try { const a = O.api(); if (a && a.voice_said) Promise.resolve(a.voice_said(t.replace(/[«»]/g, ""))).catch(() => {}); } catch (e) {} // so the mic never takes her voice for the child's
    let ticker = null;
    const run = (async () => { try {
      const parts = voiceParts(t, lang), size = parts.reduce((a, p) => a + p[0].length, 0) || 1;
      let before = 0;
      // The whole line is made ahead, in both voices, then what comes after it (opts.next): no silence at «English» words.
      if (swara && swara.prepare && swaraState !== "failed") {
        const next = [].concat(opts.next || []).map(clean).filter(Boolean).flatMap((x) => voiceParts(x, lang));
        swara.prepare(heard(parts.concat(next)), () => tk === token && !muted);
      }
      ticker = setInterval(() => { if (tk !== token) clearInterval(ticker); else markSwara(); }, 60);
      for (let i = 0; i < parts.length; i++) {
        if (tk !== token) break;
        while (tk === token && paused) await new Promise((r) => setTimeout(r, 80)); // paused between two pieces
        if (tk !== token) break;
        const c0 = cuts;
        seg = { at: before / size, span: parts[i][0].length / size, lens: (swara && swara.splitIntoSentences ? swara.splitIntoSentences(parts[i][0]) : []).map((x) => x.length) };
        await speakOne(parts[i][0], parts[i][1], tk);
        // The speed changed in the middle: say this same piece again at the new speed. The line goes on;
        // whoever is waiting for it (a lesson step) keeps waiting, so Didi never loses her place.
        if (tk === token && cuts !== c0) { mark(0); i--; }
        else {
          before += parts[i][0].length;
          const gap = tk === token && i < parts.length - 1 ? partGap(t, parts[i][0], parts[i + 1][0], before - parts[i][0].length) : 0; // (what was said is never longer than the line)
          if (gap) await new Promise((r) => setTimeout(r, gap));
        }
        while (tk === token && held) await new Promise((r) => setTimeout(r, 120)); // voice off: wait here
      }
    } finally {
      clearInterval(ticker);
      if (tk === token) { endCaption(); setWaiting(false); speaking = false; paused = false; held = null; O.state("idle"); emitPause(); }
      if (release && tk === token) { const r = release; release = null; r(); }
    } })();
    await Promise.race([run, released]);
    return tk === token;
  }
  /* What she has said once is kept as sound on the laptop (pragya/voicecache.py): the greeting, the lessons and her
     praise then start at once, also after a restart. The key holds the voice too: a new voice never plays old sound. */
  const token0 = () => (document.querySelector('meta[name="pragya-token"]') || {}).content || "";
  async function soundUrl(lang, sentence) {
    const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(["swara-1", lang, sentence].join("\u0001")));
    return "/voice-cache/" + [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
  }
  const soundStore = {
    async get(lang, sentence) { const r = await fetch(await soundUrl(lang, sentence)); return r.status === 200 ? r.blob() : null; },
    async put(lang, sentence, blob) { await fetch(await soundUrl(lang, sentence), { method: "POST", headers: { "X-Pragati-Token": token0() }, body: blob }); },
  };
  async function init(opts) {
    Object.assign(O, opts);
    const get = async (u) => { const r = await fetch(u, { cache: "no-store" }); if (!r.ok) throw new Error(u); return DIDI.json(r); };
    try { Object.assign(VOICE, (await get("content/voice.json")).browser || {}); } catch (e) {}
    try { setPronounce(await get("content/pronounce.json")); } catch (e) {}
    try {
      swara = await import("../swara-voice/swaraVoice.js");
      swara.configureSwaraVoice({ basePath: "./swara-voice/voice-files/", store: soundStore });
      if (swara.setMuted) swara.setMuted(muted);
      swara.preloadVoice("hi").then(() => { if (swaraState === "loading") swaraState = "ok"; }).catch((e) => report("Swara Hindi voice did not load", e));
      // The second voice loads a little later, so the window and the first words are not slowed at start.
      const loadEn = () => swara.preloadVoice("en").catch((e) => report("Swara English voice did not load", e));
      if (O.lang && O.lang() === "en") loadEn(); else setTimeout(loadEn, 15000);
    } catch (e) { swara = null; swaraState = "failed"; report("Swara module did not load", e); }
  }
  /** Prepare the audio of lines she will surely say (praise, "समझ आया?") while she is quiet: then they play at once. */
  async function prewarm(lines, lang) {
    if (!swara || !swara.prewarm || swaraState === "failed") return;
    const byLang = { hi: [], en: [] };
    for (const line of lines || []) {
      const t = clean(typeof line === "string" ? line : (line[lang] || line.en || ""));
      if (t) for (const [part, pl] of voiceParts(t, lang)) if (byLang[pl]) byLang[pl].push(forVoice(part, pl));
    }
    for (const pl of ["hi", "en"]) if (byLang[pl].length) { try { await swara.prewarm(byLang[pl], pl); } catch (e) {} }
  }
  window.PragyaVoice = { init, say, stop, pause, resume, togglePause, respeak, isPaused: () => paused, isSpeaking: () => speaking, progress: () => spoken,
    onPause: (f) => pauseListeners.push(f), isMuted: () => muted, setMuted, applyPrefs, onMute: (f) => muteListeners.push(f),
    prewarm, textKey, sentences, setCaption, voices: () => VOICES, pick: pickVoice, prefs: VOICE,
    forVoice, voiceParts, nameToDevanagari, engine: () => (swara ? swaraState : "failed") };
})();
