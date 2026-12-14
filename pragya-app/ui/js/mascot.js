/* Computer Didi: friendly older-sister character used in the lessons app and floating orb.
   Plain SVG with clip-path portrait + everyday kurta + expressive states:
     class:     idle | listening | thinking | speaking
     data-mood: happy | oops | think | nod | clap | ""
   Eyes follow the mouse pointer and blink naturally. */
"use strict";
(function () {
  let n = 0;
  function svg() {
    const id = "pm" + ++n;
    return `<svg class="pm" viewBox="0 0 120 120" aria-hidden="true">
  <defs>
    <radialGradient id="${id}b" cx="35%" cy="25%" r="82%"><stop offset="0" stop-color="#C7D2FE"/><stop offset=".55" stop-color="#6366F1"/><stop offset="1" stop-color="#4338CA"/></radialGradient>
    <radialGradient id="${id}s" cx="45%" cy="35%" r="72%"><stop offset="0" stop-color="#FFE0C2"/><stop offset="1" stop-color="#EBB082"/></radialGradient>
    <linearGradient id="${id}k" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0" stop-color="#FB923C"/><stop offset="1" stop-color="#EA580C"/></linearGradient>
    <clipPath id="${id}c"><circle cx="60" cy="60" r="56"/></clipPath>
  </defs>
  <circle class="pm-bg" cx="60" cy="60" r="58" fill="url(#${id}b)" stroke="#fff" stroke-width="2.5" stroke-opacity=".85"/>
  <g clip-path="url(#${id}c)">
    <ellipse cx="40" cy="20" rx="18" ry="8" fill="#fff" opacity=".2"/>
    <g class="pm-body">
      <path d="M22 122 C24 94 38 86 60 86 C82 86 96 94 98 122 Z" fill="url(#${id}k)"/>
      <path d="M25 120 C29 97 38 90 48 89 L42 120 Z" fill="#FDE68A" opacity=".88"/>
      <path d="M50 86 L60 98 L70 86" fill="none" stroke="#FFF7ED" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
      <rect x="53" y="78" width="14" height="12" rx="6" fill="#E5A778"/>
    </g>
    <g class="pm-head">
      <circle cx="60" cy="20" r="11" fill="#2A1A14"/>
      <ellipse cx="60" cy="52" rx="31" ry="33" fill="#2A1A14"/>
      <circle cx="31" cy="63" r="2.8" fill="#FBBF24"/><circle cx="89" cy="63" r="2.8" fill="#FBBF24"/>
      <ellipse cx="60" cy="57" rx="25" ry="27" fill="url(#${id}s)"/>
      <path d="M35 54 Q36 28 60 27 Q84 28 85 54 Q80 40 65 37 Q58 44 44 42 Q38 46 35 54Z" fill="#2A1A14"/>
      <circle cx="60" cy="46" r="1.9" fill="#DC2626"/>
      <g class="pm-brows" stroke="#2A1A14" stroke-width="2.3" stroke-linecap="round" fill="none">
        <path class="pm-bl" d="M44 48 Q49 45.5 54 48"/><path class="pm-br" d="M66 48 Q71 45.5 76 48"/>
      </g>
      <g class="pm-eyes">
        <g class="pm-open">
          <ellipse cx="49" cy="56" rx="4.2" ry="5.3" fill="#2A1A14"/><ellipse cx="71" cy="56" rx="4.2" ry="5.3" fill="#2A1A14"/>
          <circle cx="50.5" cy="54" r="1.6" fill="#fff"/><circle cx="72.5" cy="54" r="1.6" fill="#fff"/>
        </g>
        <g class="pm-joy" stroke="#2A1A14" stroke-width="2.7" stroke-linecap="round" fill="none">
          <path d="M45 57 Q49 51 53 57"/><path d="M67 57 Q71 51 75 57"/>
        </g>
      </g>
      <ellipse cx="42" cy="66" rx="4.8" ry="2.8" fill="#F472B6" opacity=".42"/><ellipse cx="78" cy="66" rx="4.8" ry="2.8" fill="#F472B6" opacity=".42"/>
      <path class="pm-smile" d="M53 69 Q60 76 67 69" stroke="#9F1239" stroke-width="2.6" stroke-linecap="round" fill="none"/>
      <path class="pm-sad" d="M54 73 Q60 68 66 73" stroke="#9F1239" stroke-width="2.6" stroke-linecap="round" fill="none"/>
      <g class="pm-talk"><ellipse cx="60" cy="70.5" rx="5.5" ry="4" fill="#9F1239"/><ellipse cx="60" cy="73" rx="3.2" ry="1.5" fill="#FB7185"/></g>
      <circle class="pm-oh" cx="60" cy="71" r="3" fill="#9F1239"/>
    </g>
    <g class="pm-clap">
      <ellipse class="pm-hl" cx="46" cy="99" rx="7" ry="9" transform="rotate(-20 46 99)" fill="#FFD9B8" stroke="#D97706" stroke-width="1.5"/>
      <ellipse class="pm-hr" cx="74" cy="99" rx="7" ry="9" transform="rotate(20 74 99)" fill="#FFD9B8" stroke="#D97706" stroke-width="1.5"/>
    </g>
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
