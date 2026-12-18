/* Pragati didi's voice, shared by the lessons window and the floating helper.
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
  let speaking = false;
  let VOICES = [];
  const VOICE = { rate: 0.92, pitch: 1.12, prefer: { hi: ["Swara", "Kalpana", "hi-IN"], en: ["Neerja", "Heera", "en-IN"] } };
  let audioEl = null, token = 0, manifest = null, capWords = [];
  /* Voice off (a classroom, a bus, a quiet place): Didi only shows her words. One switch for both windows
     (same localStorage), kept after a restart. */
  const MUTE_KEY = "pragati.mute";
  let muted = false;
  try { muted = localStorage.getItem(MUTE_KEY) === "1"; } catch (e) {}
  const muteListeners = [];
  function setMuted(on) {
    muted = !!on;
    try { localStorage.setItem(MUTE_KEY, muted ? "1" : "0"); } catch (e) {}
    if (muted) stop();
    muteListeners.forEach((f) => { try { f(muted); } catch (e) {} });
  }
  if (window.addEventListener) window.addEventListener("storage", (e) => {
    if (e.key !== MUTE_KEY) return;
    muted = e.newValue === "1";
    if (muted) stop();
    muteListeners.forEach((f) => { try { f(muted); } catch (x) {} });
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
  function setCaption(text) {
    text = String(text).replace(/[«»]/g, ""); // the marks only pick the English voice
    const cap = O.cap(); capWords = []; if (!cap) return;
    cap.innerHTML = "";
    const total = text.length || 1; let pos = 0;
    for (const part of text.split(/(\s+)/)) {
      if (!part) continue;
      if (/^\s+$/.test(part)) { cap.appendChild(document.createTextNode(part)); pos += part.length; continue; }
      const w = document.createElement("span"); w.className = "w"; w.textContent = part;
      capWords.push([w, (pos + part.length / 2) / total]); cap.appendChild(w); pos += part.length;
    }
  }
  function karaoke(frac) { for (const [w, at] of capWords) w.classList.toggle("lit", at <= frac); }

  function playSrc(src, tk, from = 0, to = 1) {
    return new Promise((res) => {
      if (tk !== token) return res(false);
      audioEl = new Audio(src); audioEl.playbackRate = O.rate() < 1 ? 0.9 : 1;
      audioEl.ontimeupdate = function () { if (tk === token && this.duration) karaoke(from + (to - from) * (this.currentTime / this.duration)); };
      audioEl.onended = () => res(true);
      audioEl.onerror = () => res(false);
      audioEl.play().catch(() => res(false));
    });
  }
  function browserSpeak(text, lang, tk, from = 0, to = 1) {
    return new Promise((res) => {
      if (!("speechSynthesis" in window) || tk !== token) return res();
      const u = new SpeechSynthesisUtterance(text);
      const v = pickVoice(lang); if (v) u.voice = v;
      u.lang = v ? v.lang : lang === "hi" ? "hi-IN" : "en-IN";
      u.rate = VOICE.rate * O.rate(); u.pitch = VOICE.pitch;
      u.onboundary = (e) => { if (tk === token) karaoke(from + (to - from) * ((e.charIndex + 1) / text.length)); };
      let done = false; const fin = () => { if (!done) { done = true; res(); } };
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

  function stop() {
    token++;
    if (speaking) { speaking = false; O.state("idle"); }
    if (swara) { try { swara.stopSpeaking(); } catch (e) {} }
    if (audioEl) { audioEl.pause(); audioEl = null; }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    karaoke(1);
  }
  /* English inside a Hindi line: «Good morning» is spoken by the English voice, the rest by the Hindi voice,
     so a child learning English hears the real English sound, not a Hindi respelling. (The Python fallback
     voice reads the whole line in Hindi.) The guillemets stay in the caption, where they read like quotation marks. */
  function voiceParts(text, lang) {
    if (lang !== "hi" || !text.includes("«")) return [[text.replace(/[«»]/g, ""), lang]];
    const out = []; let last = 0;
    for (const m of text.matchAll(/«([^»]+)»/g)) {
      const before = text.slice(last, m.index).trim();
      if (before) out.push([before, "hi"]);
      if (m[1].trim()) out.push([m[1].trim(), "en"]);
      last = m.index + m[0].length;
    }
    const tail = text.slice(last).replace(/[«»]/g, "").trim();
    if (tail && /[\p{L}\p{N}]/u.test(tail)) out.push([tail, "hi"]);
    return out;
  }
  /** Speak one piece in one language (no caption change). */
  let failedAt = 0;
  async function speakOne(t, lang, tk) {
    if (swaraState === "failed" && swara && Date.now() - failedAt > 30000) swaraState = "loading"; // try Swara again later, not never
    if (swara && swaraState !== "failed" && (lang === "hi" || lang === "en")) {
      try {
        await swara.speak(forVoice(t, lang), lang);
        swaraState = "ok";
        return;
      } catch (e) {
        if (tk !== token) return; // stopped on purpose
        const msg = String(e && e.message || e || "");
        report(`Swara could not say a line (${lang}, state ${swaraState})`, e);
        if (swaraState === "ok") {
          // Swara worked before: try the line once more; if it fails again, the backup voice says it (never silence).
          try { await swara.speak(forVoice(t, lang), lang); return; }
          catch (e2) { if (tk !== token) return; report("Swara retry failed, using the backup voice", e2); }
        } else if (/blocked audio|NotAllowedError/i.test(msg)) {
          console.warn("Swara waiting for user interaction, using fallback:", msg);
        } else {
          try { await swara.preloadVoice(lang); swaraState = "ok"; await swara.speak(forVoice(t, lang), lang); return; }
          catch (e2) {
            const msg2 = String(e2 && e2.message || e2 || "");
            if (!/blocked audio|NotAllowedError/i.test(msg2)) { swaraState = "failed"; failedAt = Date.now(); }
            report("Swara voice could not start", e2);
          }
        }
      }
    }
    if (!live(lang)) { await browserSpeak(t, lang, tk); return; }
    const r = await Promise.resolve(O.api().speak(t, lang, O.rate())).catch(() => null);
    if (r && r.ok) {
      const played = await playSrc(r.audio, tk, 0, 1);
      if (!played && tk === token) await browserSpeak(t, lang, tk, 0, 1);
    } else if (tk === token) {
      await browserSpeak(t, lang, tk, 0, 1);
    }
  }
  /** Show and speak text. Resolves when she stops (or is stopped). */
  async function say(text, lang) {
    stop(); setCaption(text);
    const tk = token, t = clean(text);
    if (!t) return karaoke(1);
    if (muted) {
      // No sound: the whole line shows at once, with a moment to read it before what comes next.
      karaoke(1);
      await new Promise((r) => setTimeout(r, Math.min(1800, 250 + t.length * 18)));
      return;
    }
    speaking = true; O.state("speaking");
    try { O.claim(); } catch (e) {}
    try { const a = O.api(); if (a && a.voice_said) Promise.resolve(a.voice_said(t.replace(/[«»]/g, ""))).catch(() => {}); } catch (e) {} // so the mic never takes her voice for the child's
    try {
      for (const [part, pl] of voiceParts(t, lang)) {
        if (tk !== token) break;
        await speakOne(part, pl, tk);
      }
    } finally {
      if (tk === token) { karaoke(1); speaking = false; O.state("idle"); }
    }
  }
  async function init(opts) {
    Object.assign(O, opts);
    const get = async (u) => { const r = await fetch(u, { cache: "no-store" }); if (!r.ok) throw new Error(u); return r.json(); };
    try { Object.assign(VOICE, (await get("content/voice.json")).browser || {}); } catch (e) {}
    try { setPronounce(await get("content/pronounce.json")); } catch (e) {}
    try {
      swara = await import("../swara-voice/swaraVoice.js");
      swara.configureSwaraVoice({ basePath: "./swara-voice/voice-files/" });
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
  window.PragyaVoice = { init, say, stop, isMuted: () => muted, setMuted, onMute: (f) => muteListeners.push(f), prewarm, textKey, sentences, setCaption, voices: () => VOICES, pick: pickVoice, prefs: VOICE,
    forVoice, voiceParts, nameToDevanagari, engine: () => (swara ? swaraState : "failed") };
})();
