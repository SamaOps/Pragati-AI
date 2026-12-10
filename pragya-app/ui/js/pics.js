/* Simple, large drawings for lessons. All inline SVG: no image files, crisp on any screen. */
"use strict";
(function () {
  const P = window.Pragya;

  const HOT = {
    screen: '<rect class="hot" data-hot="screen" x="148" y="40" width="344" height="200" rx="6"/>',
    camera: '<circle class="hot" data-hot="camera" cx="320" cy="30" r="12"/>',
    keyboard: '<polygon class="hot" data-hot="keyboard" points="128,276 512,276 528,322 112,322"/>',
    touchpad: '<rect class="hot" data-hot="touchpad" x="262" y="326" width="116" height="30" rx="6"/>',
    power: '<circle class="hot" data-hot="power" cx="524" cy="283" r="16"/>',
    usb: '<circle class="hot" data-hot="usb" cx="68" cy="341" r="22"/>',
    charger: '<circle class="hot" data-hot="charger" cx="572" cy="341" r="22"/>',
  };

  function laptop(opts = {}) {
    let keys = "";
    for (let r = 0; r < 4; r++) {
      const y = 280 + r * 11, inset = 14 - r * 4, n = 13;
      const x0 = 132 - r * 4 + inset, w = (376 + r * 8 - inset * 2) / n;
      for (let i = 0; i < n; i++) keys += `<rect x="${(x0 + i * w + 1).toFixed(1)}" y="${y}" width="${(w - 3).toFixed(1)}" height="8" rx="2" fill="#FBFCFE" stroke="#B9BFCC"/>`;
    }
    keys += '<rect x="240" y="324" width="0" height="0"/>';
    const hot = Object.entries(HOT).map(([id, s]) => s.replace('class="hot"', `class="hot${opts.highlight === id ? " lit" : ""}"`)).join("");
    return `<svg viewBox="0 0 640 400" role="img" aria-label="laptop">
      <defs><linearGradient id="sky" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#60A5FA"/><stop offset="1" stop-color="#A78BFA"/></linearGradient></defs>
      <ellipse cx="320" cy="384" rx="290" ry="12" fill="#000" opacity=".08"/>
      <rect x="130" y="18" width="380" height="244" rx="18" fill="#2B2D42"/>
      <rect x="148" y="40" width="344" height="200" rx="6" fill="url(#sky)"/>
      <circle cx="210" cy="95" r="26" fill="#FDE68A"/><path d="M148 240 L250 160 L320 210 L390 150 L492 240Z" fill="#34D399" opacity=".85"/>
      <rect x="148" y="222" width="344" height="18" fill="#1E293B" opacity=".85"/><rect x="156" y="226" width="12" height="10" rx="2" fill="#60A5FA"/>
      <circle cx="320" cy="30" r="4" fill="#64748B"/>
      <rect x="126" y="258" width="388" height="12" rx="4" fill="#8B93A7"/>
      <polygon points="92,270 548,270 600,362 40,362" fill="#D9DDE6"/>
      <rect x="40" y="362" width="560" height="12" rx="5" fill="#B9BFCC"/>
      ${keys}
      <rect x="266" y="330" width="108" height="24" rx="5" fill="#C9CEDA" stroke="#AEB5C4"/>
      <circle cx="524" cy="283" r="6" fill="#334155"/><path d="M524 279 v4" stroke="#fff" stroke-width="1.6"/>
      <rect x="58" y="337" width="20" height="8" rx="1.5" fill="#334155"/>
      <circle cx="572" cy="341" r="5" fill="#334155"/>
      ${hot}
    </svg>`;
  }

  function mouse(part) {
    const lit = (p) => (part === p || (part === "both" && p === "left") ? "#F59E0B" : "#E5E7EB");
    const target = part === "left"
      ? `<text x="68" y="130" font-size="68" text-anchor="middle">🎈<animateTransform attributeName="transform" type="scale" values="1;1.12;1" additive="sum" dur="1.6s" repeatCount="indefinite"/></text>
         <circle cx="68" cy="122" r="14" fill="none" stroke="#4F46E5" stroke-width="4"><animate attributeName="r" values="12;42" dur="1.6s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.9;0" dur="1.6s" repeatCount="indefinite"/></circle>
         <text x="68" y="210" font-size="20" font-weight="900" fill="#4F46E5" text-anchor="middle">1× CLICK</text>`
      : part === "both"
      ? `<text x="68" y="130" font-size="68" text-anchor="middle">🎁<animateTransform attributeName="transform" type="translate" values="0,0;0,-8;0,0;0,-8;0,0" dur="1.8s" repeatCount="indefinite"/></text>
         <circle cx="68" cy="122" r="12" fill="none" stroke="#4F46E5" stroke-width="4"><animate attributeName="r" values="10;38;10;44" dur="1.8s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.9;0;0.9;0" dur="1.8s" repeatCount="indefinite"/></circle>
         <text x="68" y="210" font-size="22" font-weight="900" fill="#4F46E5" text-anchor="middle">2× CLICK!</text>`
      : part === "right"
      ? `<text x="68" y="115" font-size="60" text-anchor="middle">📄</text>
         <g><rect x="82" y="128" width="84" height="58" rx="8" fill="#fff" stroke="#4F46E5" stroke-width="3"/><line x1="94" y1="146" x2="150" y2="146" stroke="#94A3B8" stroke-width="4" stroke-linecap="round"/><line x1="94" y1="162" x2="140" y2="162" stroke="#94A3B8" stroke-width="4" stroke-linecap="round"/><animate attributeName="opacity" values="0.3;1;1;0.3" dur="2s" repeatCount="indefinite"/></g>
         <text x="68" y="220" font-size="18" font-weight="900" fill="#4F46E5" text-anchor="middle">MENU</text>`
      : `<rect x="44" y="80" width="54" height="90" rx="8" fill="#fff" stroke="#94A3B8" stroke-width="3"/>
         <g><line x1="54" y1="100" x2="88" y2="100" stroke="#64748B" stroke-width="4"/><line x1="54" y1="120" x2="88" y2="120" stroke="#4F46E5" stroke-width="4"/><line x1="54" y1="140" x2="88" y2="140" stroke="#64748B" stroke-width="4"/><animateTransform attributeName="transform" type="translate" values="0,8;0,-8;0,8" dur="1.6s" repeatCount="indefinite"/></g>
         <text x="71" y="205" font-size="20" font-weight="900" fill="#4F46E5" text-anchor="middle">SCROLL ↕️</text>`;
    const leftAnim = part === "left"
      ? `<animate attributeName="opacity" values="1;0.35;1" dur="1.6s" repeatCount="indefinite"/>`
      : part === "both"
      ? `<animate attributeName="opacity" values="1;0.3;1;0.3;1" dur="1.8s" repeatCount="indefinite"/>`
      : "";
    const rightAnim = part === "right"
      ? `<animate attributeName="opacity" values="1;0.35;1" dur="2s" repeatCount="indefinite"/>`
      : "";
    return `<svg viewBox="0 0 460 320"><ellipse cx="290" cy="300" rx="90" ry="10" fill="#000" opacity=".08"/>
      ${target}
      <path d="M290 40 C 370 40 390 110 390 180 C 390 250 350 290 290 290 C 230 290 190 250 190 180 C 190 110 210 40 290 40Z" fill="#F8FAFC" stroke="#94A3B8" stroke-width="4"/>
      <path d="M290 40 C 220 40 194 100 191 150 L290 150Z" fill="${lit("left")}" stroke="#94A3B8" stroke-width="3">${leftAnim}</path>
      <path d="M290 40 C 360 40 386 100 389 150 L290 150Z" fill="${lit("right")}" stroke="#94A3B8" stroke-width="3">${rightAnim}</path>
      <rect x="278" y="70" width="24" height="52" rx="12" fill="${part === "wheel" ? "#F59E0B" : "#64748B"}"/>
      ${part === "left" || part === "both" ? `<text x="225" y="34" font-size="34">👆<animateTransform attributeName="transform" type="translate" values="0,0;0,8;0,0${part === "both" ? ";0,8;0,0" : ""}" dur="${part === "both" ? "1.8s" : "1.6s"}" repeatCount="indefinite"/></text>` : ""}
      ${part === "right" ? `<text x="335" y="34" font-size="34">👆<animateTransform attributeName="transform" type="translate" values="0,0;0,8;0,0" dur="2s" repeatCount="indefinite"/></text>` : ""}
      ${part === "wheel" ? `<text x="320" y="102" font-size="34">↕️<animateTransform attributeName="transform" type="translate" values="0,-6;0,6;0,-6" dur="1.6s" repeatCount="indefinite"/></text>` : ""}
    </svg>`;
  }

  function scene(emojis, extra = "") {
    return `<svg viewBox="0 0 600 300">${emojis.map(([e, x, y, s]) => `<text x="${x}" y="${y}" font-size="${s || 90}" text-anchor="middle" dominant-baseline="middle">${e}</text>`).join("")}${extra}</svg>`;
  }

  function desktop(win) {
    return `<svg viewBox="0 0 640 380"><defs><linearGradient id="wp" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2563EB"/><stop offset="1" stop-color="#7C3AED"/></linearGradient></defs>
      <rect x="20" y="10" width="600" height="340" rx="12" fill="url(#wp)"/>
      ${["📁", "🗑️", "🌐"].map((e, i) => `<text x="60" y="${60 + i * 70}" font-size="34" text-anchor="middle">${e}</text>`).join("")}
      ${win ? `<rect x="160" y="60" width="380" height="220" rx="8" fill="#fff"/><rect x="160" y="60" width="380" height="34" rx="8" fill="#E2E8F0"/>
        <text x="176" y="84" font-size="16" font-family="Segoe UI">Notepad</text>
        <g font-size="22" font-family="Segoe UI"><text x="452" y="85">−</text><text x="482" y="85">□</text><rect x="506" y="62" width="32" height="30" fill="#EF4444" rx="4"/><text x="514" y="85" fill="#fff">×</text></g>
        <g font-size="15" font-weight="700" fill="#B45309"><text x="410" y="120">small</text><text x="460" y="140">big</text><text x="500" y="120">close</text></g>` : ""}
      <rect x="20" y="314" width="600" height="36" rx="0" fill="#0F172A" opacity=".92"/>
      <g class="hot" data-hot="start" style="cursor:pointer">
        <rect x="290" y="318" width="28" height="28" rx="6" fill="#38BDF8"/><g fill="#fff"><rect x="295" y="323" width="8" height="8"/><rect x="305" y="323" width="8" height="8"/><rect x="295" y="333" width="8" height="8"/><rect x="305" y="333" width="8" height="8"/></g>
      </g>
      <text x="304" y="306" font-size="15" font-weight="800" fill="#FDE68A" text-anchor="middle">Start</text>
      <g class="hot" data-hot="wifi" style="cursor:pointer"><rect x="466" y="318" width="28" height="28" rx="6" fill="rgba(255,255,255,.08)"/><text x="480" y="338" font-size="17" text-anchor="middle">📶</text></g>
      <g class="hot" data-hot="speaker" style="cursor:pointer"><rect x="500" y="318" width="28" height="28" rx="6" fill="rgba(255,255,255,.08)"/><text x="514" y="338" font-size="17" text-anchor="middle">🔊</text></g>
      <g class="hot" data-hot="battery" style="cursor:pointer"><rect x="534" y="318" width="28" height="28" rx="6" fill="rgba(255,255,255,.08)"/><text x="548" y="338" font-size="17" text-anchor="middle">🔋</text></g>
      <text x="606" y="337" font-size="13" fill="#fff" text-anchor="end">10:30</text>
      <text x="120" y="306" font-size="15" font-weight="800" fill="#FDE68A">taskbar →</text>
    </svg>`;
  }

  function keyboard() {
    const rows = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"];
    let s = `<svg viewBox="0 0 640 300"><rect x="10" y="10" width="620" height="280" rx="18" fill="#E2E8F0"/>`;
    rows.forEach((r, ri) => [...r].forEach((ch, i) => {
      const x = 40 + ri * 22 + i * 54, y = 30 + ri * 58;
      s += `<rect x="${x}" y="${y}" width="48" height="48" rx="8" fill="#fff" stroke="#94A3B8"/><text x="${x + 24}" y="${y + 32}" font-size="22" text-anchor="middle" font-family="Segoe UI" font-weight="700">${ch}</text>`;
    }));
    s += `<rect x="30" y="146" width="80" height="48" rx="8" fill="#FDE68A" stroke="#B45309"/><text x="70" y="176" font-size="17" text-anchor="middle" font-weight="800">Shift</text>
      <rect x="520" y="88" width="90" height="48" rx="8" fill="#BBF7D0" stroke="#15803D"/><text x="565" y="118" font-size="17" text-anchor="middle" font-weight="800">Enter ↵</text>
      <rect x="500" y="30" width="110" height="48" rx="8" fill="#FECACA" stroke="#B42318"/><text x="555" y="60" font-size="16" text-anchor="middle" font-weight="800">⌫ Backspace</text>
      <rect x="170" y="212" width="300" height="48" rx="8" fill="#C7D2FE" stroke="#4F46E5"/><text x="320" y="242" font-size="18" text-anchor="middle" font-weight="800">Space</text></svg>`;
    return s;
  }

  const PICS = {
    laptop,
    click: () => mouse("left"), dblclick: () => mouse("both"), rightclick: () => mouse("right"), scroll: () => mouse("wheel"),
    drag: () => scene([["🖐️", 160, 150, 90], ["➡️", 300, 150, 70], ["🧺", 450, 160, 110]]),
    keyboard,
    desktop: () => desktop(false), window: () => desktop(true),
    power: () => scene([["💻", 220, 150, 140], ["⏻", 420, 150, 110]]),
    shutdown: () => scene([["🟦", 110, 150, 80], ["➡️", 210, 150, 50], ["⏻", 310, 150, 80], ["➡️", 410, 150, 50], ["🌙", 510, 150, 80]]),
    posture: () => scene([["🧍", 150, 150, 130], ["💻", 330, 180, 100], ["⏰", 500, 120, 80]]),
    real: () => scene([["💻", 260, 150, 170], ["🟣", 430, 210, 60]]),
    folder: () => scene([["🎒", 150, 150, 120], ["=", 300, 150, 70], ["📁", 450, 150, 130]]),
    internet: () => scene([["💻", 110, 200, 80], ["🌍", 300, 130, 130], ["🏫", 490, 200, 80], ["📱", 300, 260, 50]],
      '<path d="M140 190 L250 150 M350 150 L460 190" stroke="#94A3B8" stroke-width="4" stroke-dasharray="8 8"/>'),
    download: () => scene([["🌐", 120, 150, 110], ["⬇️", 300, 150, 80], ["📂", 480, 150, 110]]),
    apps: () => scene([["🏪", 150, 150, 110], ["👩‍🏫", 300, 150, 90], ["✅", 450, 150, 100]]),
    speaker: () => `<svg viewBox="0 0 600 300">
      <rect x="90" y="40" width="420" height="220" rx="22" fill="#0F172A" stroke="#38BDF8" stroke-width="3"/>
      <text x="155" y="135" font-size="68" text-anchor="middle">🔇</text>
      <text x="225" y="130" font-size="36" fill="#94A3B8" text-anchor="middle">→</text>
      <text x="290" y="135" font-size="74" text-anchor="middle">🔊</text>
      <rect x="140" y="185" width="320" height="18" rx="9" fill="#334155"/>
      <rect x="140" y="185" width="240" height="18" rx="9" fill="#38BDF8"/>
      <circle cx="380" cy="194" r="15" fill="#fff" stroke="#0284C7" stroke-width="4"/>
      <text x="435" y="132" font-size="30" font-weight="800" fill="#4ADE80" text-anchor="middle">80%</text>
    </svg>`,
    wifi: () => `<svg viewBox="0 0 600 300">
      <rect x="90" y="40" width="420" height="220" rx="22" fill="#0F172A" stroke="#60A5FA" stroke-width="3"/>
      <rect x="125" y="75" width="165" height="150" rx="16" fill="#1D4ED8"/>
      <text x="207" y="140" font-size="60" text-anchor="middle">📶</text>
      <text x="207" y="198" font-size="22" font-weight="800" fill="#fff" text-anchor="middle">Wi-Fi ON</text>
      <rect x="315" y="75" width="165" height="150" rx="16" fill="#1E293B" stroke="#475569" stroke-width="2"/>
      <text x="397" y="140" font-size="60" text-anchor="middle">✈️</text>
      <text x="397" y="198" font-size="20" font-weight="800" fill="#F87171" text-anchor="middle">Airplane OFF</text>
    </svg>`,
    scam: () => `<svg viewBox="0 0 600 300">
      <rect x="45" y="45" width="235" height="210" rx="18" fill="#FEF2F2" stroke="#EF4444" stroke-width="4"/>
      <text x="162" y="100" font-size="48" text-anchor="middle">🎁 ❌</text>
      <text x="162" y="155" font-size="20" font-weight="800" fill="#991B1B" text-anchor="middle">"You won! Send OTP"</text>
      <text x="162" y="205" font-size="22" font-weight="900" fill="#DC2626" text-anchor="middle">FAKE</text>
      <rect x="320" y="45" width="235" height="210" rx="18" fill="#F0FDF4" stroke="#22C55E" stroke-width="4"/>
      <text x="437" y="100" font-size="48" text-anchor="middle">🛡️ 🔒</text>
      <text x="437" y="155" font-size="20" font-weight="800" fill="#166534" text-anchor="middle">Never share OTP</text>
      <text x="437" y="205" font-size="22" font-weight="900" fill="#16A34A" text-anchor="middle">SAFE</text>
    </svg>`,
  };

  /** Returns SVG markup for a picture key. */
  // A list of emojis (a lesson's "scene") is laid out in a row, gently bouncing one after another.
  const row = (list) => scene(list.map((e, i) => [e, (600 / (list.length + 1)) * (i + 1), 150, list.length > 4 ? 76 : 100]))
    .replace(/<text x/g, '<text class="bob" x');
  P.pic = (key, opts) => (Array.isArray(key) ? row(key) : PICS[key] ? PICS[key](opts) : scene([["💡", 300, 150, 120]]));
})();
