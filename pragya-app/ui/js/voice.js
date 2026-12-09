/* Pragati didi's voice, shared by the lessons window and the floating helper.
   ONE voice at a time, never two:
   - With the laptop voice (Kokoro, through the Python bridge): every sentence is Kokoro. Sentences that
     were recorded earlier with the same voice (tools/prerender_audio.py) play from file, the rest are made live.
   - Without it: the whole message uses one Windows voice (recordings of another voice are not mixed in).
   - Only one window talks: starting to talk tells the other window (helper or lessons) to stop.
   While she talks, the caption lights up word by word. */
"use strict";
(function () {
  const O = { api: () => null, caps: () => null, cap: () => null, rate: () => 1, state: () => {}, claim: () => {} };
  let speaking = false;
  let VOICES = [];
  const VOICE = { rate: 0.92, pitch: 1.12, prefer: { hi: ["Swara", "Kalpana", "hi-IN"], en: ["Neerja", "Heera", "en-IN"] } };
  let audioEl = null, token = 0, manifest = null, capWords = [];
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
  const clean = (text) => String(text).replace(/[\u{1F000}-\u{1FFFF}☀-➿]/gu, "").replace(/\s+/g, " ").trim();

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
    if (audioEl) { audioEl.pause(); audioEl = null; }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    karaoke(1);
  }
  /** Show and speak text. Resolves when she stops (or is stopped). */
  async function say(text, lang) {
    stop(); setCaption(text);
    const tk = token, t = clean(text);
    if (!t) return karaoke(1);
    speaking = true; O.state("speaking");
    try { O.claim(); } catch (e) {}
    try {
      if (!live(lang)) { await browserSpeak(t, lang, tk); return; } // one Windows voice for the whole message
      const parts = plan(t, lang);
      // live parts are made one step ahead, so there is no gap between sentences
      const make = (p) => (p.rec ? null : Promise.resolve(O.api().speak(p.text, lang, O.rate())).catch(() => null));
      let next = parts.length ? make(parts[0]) : null;
      for (let i = 0; i < parts.length && tk === token; i++) {
        const p = parts[i], ready = next;
        next = i + 1 < parts.length ? make(parts[i + 1]) : null;
        if (p.rec) await playSrc(`audio/${lang}/${textKey(p.text)}.${manifest.format || "wav"}`, tk, p.from, p.to);
        else {
          let r = ready ? await ready : null;
          if (!(r && r.ok) && tk === token) r = await Promise.resolve(O.api().speak(p.text, lang, O.rate())).catch(() => null); // one retry
          if (r && r.ok) {
            const played = await playSrc(r.audio, tk, p.from, p.to);
            if (!played && tk === token) await browserSpeak(p.text, lang, tk, p.from, p.to);
          } else if (tk === token) {
            await browserSpeak(p.text, lang, tk, p.from, p.to);
          }
        }
      }
    } finally {
      if (tk === token) { karaoke(1); speaking = false; O.state("idle"); }
    }
  }
  async function init(opts) {
    Object.assign(O, opts);
    const get = async (u) => { const r = await fetch(u, { cache: "no-store" }); if (!r.ok) throw new Error(u); return r.json(); };
    try { manifest = await get("audio/manifest.json"); } catch (e) { manifest = null; }
    try { Object.assign(VOICE, (await get("content/voice.json")).browser || {}); } catch (e) {}
  }
  window.PragyaVoice = { init, say, stop, textKey, sentences, setCaption, voices: () => VOICES, pick: pickVoice, prefs: VOICE };
})();
