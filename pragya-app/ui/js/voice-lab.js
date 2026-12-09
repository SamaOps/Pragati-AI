/* Voice lab: plays the lab samples (ui/voice-lab/lab.json) and the laptop's own voices side by side. */
"use strict";
(function () {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const face = () => $(".lab-face");
  const liked = new Set(JSON.parse(localStorage.getItem("pragya_voice_likes") || "[]"));
  let audio = null, samples = { hi: [], en: [] };
  const talk = (on) => { face().className = "lab-face " + (on ? "speaking" : ""); };
  function stop() { if (audio) audio.pause(); speechSynthesis.cancel(); document.querySelectorAll(".plays .on").forEach((b) => b.classList.remove("on")); talk(false); }
  function likeBtn(key) {
    return `<button class="like" data-like="${esc(key)}" aria-pressed="${liked.has(key)}">❤️</button>`;
  }
  function showLiked() { $("#liked").textContent = liked.size ? [...liked].join(" · ") : "Nothing yet."; }
  function buttons(texts) {
    const out = [];
    for (const lang of ["hi", "en"]) (texts[lang] || []).forEach((t, i) => out.push(`<button data-k="${lang}${i}" title="${esc(t)}">${lang === "hi" ? "हिं" : "En"} ${i + 1}</button>`));
    return out.join("");
  }
  async function loadRecorded() {
    let lab = null;
    try { const r = await fetch("voice-lab/lab.json", { cache: "no-store" }); if (r.ok) lab = await r.json(); } catch (e) {}
    if (lab) samples = lab.samples;
    if (!lab || !lab.voices.length) { $("#rec").innerHTML = `<p class="lead">No recordings yet. On the build machine run <code>python tools/voice_lab.py</code> (needs Parler-TTS or Kokoro installed).</p>`; return; }
    $("#rec").innerHTML = lab.voices.map((v) => `<div class="vrow" data-v="${esc(v.engine + "/" + v.id)}"><span class="nm">${esc(v.label)}<small>${esc(v.engine)}</small></span>
      <span class="plays">${buttons(Object.fromEntries(["hi", "en"].map((l) => [l, samples[l].filter((_, i) => v.files[l + i])])))}</span>${likeBtn(v.engine + "/" + v.id)}</div>`).join("");
    $("#rec").querySelectorAll(".vrow").forEach((row) => {
      const v = lab.voices.find((x) => x.engine + "/" + x.id === row.dataset.v);
      row.querySelectorAll("[data-k]").forEach((b) => b.onclick = () => { stop(); b.classList.add("on"); talk(true); audio = new Audio("voice-lab/" + v.files[b.dataset.k]); audio.onended = stop; audio.play().catch(stop); });
    });
  }
  function loadLive() {
    const vs = speechSynthesis.getVoices().filter((v) => /^(hi|en)/i.test(v.lang));
    if (!vs.length) { $("#live").innerHTML = `<p class="lead">No Hindi or English voices found. On Windows: Settings → Time &amp; language → Speech → Add voices (Hindi: Swara/Kalpana, English (India): Neerja/Heera).</p>`; return; }
    vs.sort((a, b) => (/IN/i.test(b.lang) - /IN/i.test(a.lang)) || a.lang.localeCompare(b.lang));
    const fallback = { hi: ["नमस्ते! मैं प्रगति हूँ, तुम्हारी लैपटॉप सहायक।", "शाबाश! तुमने बिल्कुल सही जवाब दिया।"], en: ["Hello! I am Pragati, your laptop helper.", "Well done! That is exactly right."] };
    $("#live").innerHTML = vs.map((v, i) => { const lang = /^hi/i.test(v.lang) ? "hi" : "en"; const t = samples[lang].length ? samples[lang] : fallback[lang];
      return `<div class="vrow" data-i="${i}"><span class="nm">${esc(v.name)}<small>${esc(v.lang)}${v.localService ? " · offline" : " · needs internet"}</small></span>
      <span class="plays">${buttons({ [lang]: t })}</span>${likeBtn("windows/" + v.name)}</div>`; }).join("");
    $("#live").querySelectorAll(".vrow").forEach((row) => {
      const v = vs[+row.dataset.i], lang = /^hi/i.test(v.lang) ? "hi" : "en"; const t = samples[lang].length ? samples[lang] : fallback[lang];
      row.querySelectorAll("[data-k]").forEach((b) => b.onclick = () => {
        stop(); b.classList.add("on"); talk(true);
        const u = new SpeechSynthesisUtterance(t[+b.dataset.k.slice(2)]); u.voice = v; u.lang = v.lang; u.rate = +$("#rate").value; u.pitch = +$("#pitch").value;
        u.onend = u.onerror = stop; speechSynthesis.speak(u);
      });
    });
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-like]"); if (!b) return;
    const k = b.dataset.like; liked.has(k) ? liked.delete(k) : liked.add(k); b.setAttribute("aria-pressed", liked.has(k));
    localStorage.setItem("pragya_voice_likes", JSON.stringify([...liked])); showLiked();
  });
  async function start() {
    window.PragyaMascot.fill();
    let pref = { rate: 0.92, pitch: 1.12 };
    try { const r = await fetch("content/voice.json"); if (r.ok) Object.assign(pref, (await r.json()).browser || {}); } catch (e) {}
    for (const k of ["rate", "pitch"]) { const el = $("#" + k); el.value = pref[k]; const show = () => ($("#" + k + "V").textContent = (+el.value).toFixed(2)); el.oninput = show; show(); }
    await loadRecorded(); loadLive(); showLiked();
    speechSynthesis.onvoiceschanged = loadLive;
  }
  document.addEventListener("DOMContentLoaded", start);
})();
