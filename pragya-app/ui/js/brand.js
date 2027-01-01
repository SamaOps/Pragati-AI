/* Didi's name, in one place. To rename her, change "en" and "hi" here: every screen, her voice, the lesson
   content ({didi_en} / {didi_hi} in ui/content/*.json and in the pages) and the Python side (pragya/brand.py
   reads this same file) follow. Put the old name in "old" too: children who still say it are understood, and
   answers saved on the laptop under the old name are shown with the new one.
   Not named here on purpose: Pragati.exe, ComputerDidiSetup.exe and the data folder. Updates and saved work need them.
   Between the two marks: plain JSON only. */
window.DIDI = /*brand*/{
  "en": "Sama Didi",
  "hi": "समा दीदी",
  "heard": ["सामा दीदी", "समां दीदी", "summer didi"],
  "old": ["AI Didi", "AI दीदी", "एआई दीदी", "ए आई दीदी", "Computer Didi", "कंप्यूटर दीदी", "कम्प्यूटर दीदी"]
}/*brand*/;
(function () {
  "use strict";
  const D = window.DIDI;
  /** Put her name in a text that comes from a file. */
  D.fill = (t) => String(t).split("{didi_en}").join(D.en).split("{didi_hi}").join(D.hi);
  /** A content file, with her name in it. */
  D.json = async (response) => JSON.parse(D.fill(await response.text()));
  /** Every way a child may call her, as one pattern ("a.i. didi" and "ए  आई दीदी" too). */
  D.calls = [D.en, D.hi].concat(D.heard, D.old).map((n) => n.toLowerCase().split(/\s+/).join("\\s+").replace(/\bai\b/, "a\\.?i\\.?")).join("|");
  // The page itself (title, labels, the name beside the logo)
  if (!window.document || !document.documentElement) return;
  if (document.title.includes("{didi_")) document.title = D.fill(document.title);
  const walk = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  while (walk.nextNode()) {
    const n = walk.currentNode;
    if (n.nodeType === 3) { if (n.data.includes("{didi_")) n.data = D.fill(n.data); continue; }
    for (const a of ["aria-label", "title", "placeholder"]) if ((n.getAttribute(a) || "").includes("{didi_")) n.setAttribute(a, D.fill(n.getAttribute(a)));
  }
})();
