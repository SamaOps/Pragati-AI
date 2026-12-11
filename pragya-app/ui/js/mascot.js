/* Pragati didi: the friendly face used in the lessons app and in the floating helper.
   The face is plain SVG. Its look comes from two attributes on the element that holds it:
     class  idle | listening | thinking | speaking   (what Pragati is doing)
     data-mood  happy | oops | think | nod | clap | ""            (a short feeling after an answer)
   Her eyes follow the mouse pointer and she blinks now and then. */
"use strict";
(function () {
  let n = 0;
  function svg() {
    const id = "pm" + ++n;
    return `<svg class="pm" viewBox="0 0 120 120" aria-hidden="true">
  <defs>
    <radialGradient id="${id}b" cx="35%" cy="28%" r="80%"><stop offset="0" stop-color="#A5B4FC"/><stop offset=".6" stop-color="#6366F1"/><stop offset="1" stop-color="#4338CA"/></radialGradient>
    <radialGradient id="${id}s" cx="45%" cy="35%" r="70%"><stop offset="0" stop-color="#FFD9B8"/><stop offset="1" stop-color="#EDB58A"/></radialGradient>
  </defs>
  <circle class="pm-bg" cx="60" cy="60" r="58" fill="url(#${id}b)"/>
  <ellipse cx="40" cy="22" rx="16" ry="7" fill="#fff" opacity=".22"/>
  <g class="pm-head">
    <circle cx="60" cy="19" r="12" fill="#2A1A14"/>
    <ellipse cx="60" cy="60" rx="39" ry="41" fill="#2A1A14"/>
    <circle cx="25" cy="72" r="3.2" fill="#FBBF24"/><circle cx="95" cy="72" r="3.2" fill="#FBBF24"/>
    <ellipse cx="60" cy="66" rx="32" ry="34" fill="url(#${id}s)"/>
    <path d="M28 62 Q29 30 60 29 Q91 30 92 62 Q86 45 66 41 Q58 50 40 47 Q32 52 28 62Z" fill="#2A1A14"/>
    <g class="pm-brows" stroke="#2A1A14" stroke-width="2.6" stroke-linecap="round" fill="none">
      <path class="pm-bl" d="M40 55 Q46 52 52 55"/><path class="pm-br" d="M68 55 Q74 52 80 55"/>
    </g>
    <g class="pm-eyes">
      <g class="pm-open">
        <ellipse cx="46" cy="65" rx="5" ry="6.4" fill="#2A1A14"/><ellipse cx="74" cy="65" rx="5" ry="6.4" fill="#2A1A14"/>
        <circle cx="47.8" cy="62.6" r="1.9" fill="#fff"/><circle cx="75.8" cy="62.6" r="1.9" fill="#fff"/>
      </g>
      <g class="pm-joy" stroke="#2A1A14" stroke-width="3" stroke-linecap="round" fill="none">
        <path d="M41 66 Q46 59 51 66"/><path d="M69 66 Q74 59 79 66"/>
      </g>
    </g>
    <ellipse cx="38" cy="78" rx="6" ry="3.6" fill="#F472B6" opacity=".45"/><ellipse cx="82" cy="78" rx="6" ry="3.6" fill="#F472B6" opacity=".45"/>
    <path class="pm-smile" d="M51 81 Q60 89 69 81" stroke="#9F1239" stroke-width="3" stroke-linecap="round" fill="none"/>
    <path class="pm-sad" d="M52 86 Q60 80 68 86" stroke="#9F1239" stroke-width="3" stroke-linecap="round" fill="none"/>
    <g class="pm-talk"><ellipse cx="60" cy="83" rx="7" ry="5" fill="#9F1239"/><ellipse cx="60" cy="86" rx="4" ry="1.8" fill="#FB7185"/></g>
    <circle class="pm-oh" cx="60" cy="84" r="3.6" fill="#9F1239"/>
  </g>
</svg>`;
  }

  /* eyes follow the pointer; random blinks */
  const faces = new Set();
  function attach(el) {
    if (!el || el.dataset.pm) return el; el.dataset.pm = 1; faces.add(el);
    (function blink() {
      setTimeout(() => { if (!el.isConnected) return faces.delete(el); el.classList.add("blink"); setTimeout(() => el.classList.remove("blink"), 140); blink(); }, 2500 + Math.random() * 3500);
    })();
    return el;
  }
  let raf = 0;
  document.addEventListener("pointermove", (e) => {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      for (const el of faces) {
        if (!el.isConnected) { faces.delete(el); continue; }
        const r = el.getBoundingClientRect(); if (!r.width) continue;
        const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
        const d = Math.max(1, Math.hypot(dx, dy)), k = Math.min(1, d / 400);
        el.style.setProperty("--px", ((dx / d) * k).toFixed(2)); el.style.setProperty("--py", ((dy / d) * k).toFixed(2));
      }
    });
  }, { passive: true });

  /* a short feeling: happy after a right answer, oops after a wrong one */
  const timers = new WeakMap();
  function mood(el, m, ms = 1800) {
    if (!el) return;
    clearTimeout(timers.get(el)); el.dataset.mood = m || "";
    if (m && ms) timers.set(el, setTimeout(() => (el.dataset.mood = ""), ms));
  }

  /** Put a face inside every element with data-pragya-face (used by screens that show a big Pragati). */
  function fill(root = document) {
    root.querySelectorAll("[data-pragya-face]:not([data-pm])").forEach((el) => { el.innerHTML = svg(); attach(el); });
  }
  window.PragyaMascot = { svg, attach, mood, fill };
})();
