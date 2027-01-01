/* Pragati core: state, language, talking, listening, commands and the bridge to the laptop.
   Everything here works offline. In a plain browser (no desktop app) a local fallback is used. */
"use strict";
const P = (window.Pragya = {});

/* ------------------------------------------------------------------ UI words */
const T = {
  send: { en: "Say it", hi: "बोलो" },
  again: { en: "Again", hi: "दोबारा" },
  slow: { en: "Speed", hi: "गति" },
  fast: { en: "Fast", hi: "तेज़" },
  whatSay: { en: "What to say", hi: "क्या बोलूँ" },
  home: { en: "Home", hi: "होम" },
  tapToTalk: { en: "Tap & talk", hi: "दबाओ, बोलो" },
  idle: { en: "Tap me and talk", hi: "मुझे दबाओ और बोलो" },
  listening: { en: "I am listening… (tap when done)", hi: "मैं सुन रही हूँ… (बोलकर दबाओ)" },
  paused: { en: "Paused (tap ▶ to resume)", hi: "रुका है (चलाने के लिए ▶ दबाओ)" },
  thinking: { en: "Thinking…", hi: "सोच रही हूँ…" },
  speaking: { en: `${DIDI.en} is talking`, hi: `${DIDI.hi} बोल रही है` },
  typeOrTap: { en: "Type here, or tap a button above", hi: "यहाँ लिखो, या ऊपर का बटन दबाओ" },
  next: { en: "Next", hi: "आगे" },
  back: { en: "Back", hi: "पीछे" },
  exitSession: { en: "Exit Session", hi: "सत्र समाप्त" },
  smallDidi: { en: "Exit", hi: "बाहर निकलें" },
  you: { en: "You", hi: "तुम" },
};
P.T = T;

/* ------------------------------------------------------------------ state */
const S = (P.S = {
  lang: "hi", student: null, caps: null, rate: 1, screen: null, params: null,
  content: {}, lastSay: null, hook: null, sessionId: null, busy: false, coach: false,
});
P.L = (k) => (T[k] ? T[k][S.lang] : k);
P.tx = (m) => (m == null ? "" : typeof m === "string" ? m : m[S.lang] ?? m.en ?? "");
/** The name of a class's syllabus, as the team decided: NCERT only for Classes 9-12; Classes 5-8 say "school syllabus".
    (Only the label: the topics are the same.) form: "based" (small tag), "short" (track name), "tag" (after "My Class 7"). */
P.syllabusTag = (cls, form = "based") => {
  const hi = (+cls || 0) >= 9;
  if (form === "short") return hi ? { en: "My class (NCERT)", hi: "मेरी कक्षा (NCERT)" } : { en: "My class syllabus", hi: "मेरी कक्षा का सिलेबस" };
  if (form === "tag") return hi ? " (NCERT)" : "";
  return hi ? { en: "NCERT based", hi: "NCERT पर आधारित" } : { en: "School syllabus based", hi: "स्कूल सिलेबस पर आधारित" };
};
P.esc = (s) => String(s ?? "").replace(/[«»]/g, "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
P.$ = (sel, el = document) => el.querySelector(sel);
P.sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ------------------------------------------------------------------ bridge */
async function connectBridge() {
  if (window.pywebview && window.pywebview.api) return window.pywebview.api;
  const ok = await new Promise((res) => {
    window.addEventListener("pywebviewready", () => res(true), { once: true });
    setTimeout(() => res(false), 1200);
  });
  if (ok && window.pywebview && window.pywebview.api) return window.pywebview.api;
  return (await serverApi()) || localApi();
}
/** Preview with tools/dev_server.py: the real back end over HTTP (same voice and answers as the app). */
async function serverApi() {
  const hdrs = () => {
    const t = document.querySelector('meta[name="pragya-token"]')?.content || "";
    return t ? { "X-Pragati-Token": t } : {};
  };
  const call = (name) => (...args) => fetch("/api/" + name, { method: "POST", headers: hdrs(), body: JSON.stringify(args) }).then((r) => r.json());
  try { const r = await fetch("/api/status", { method: "POST", headers: hdrs(), body: "[]" }); if (!r.ok) return null; } catch (e) { return null; }
  return new Proxy({ server: true }, { get: (t, k) => (k in t ? t[k] : typeof k === "string" && k !== "then" ? call(k) : undefined) }); // no "then": it is awaited
}

/** Browser-only fallback with the same methods, storing data in localStorage. */
function localApi() {
  const KEY = "pragya_local_v1";
  let db;
  try { db = JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { db = null; }
  db = Object.assign({ students: [], progress: {}, attempts: [], sessions: [], ratings: [], events: [], pin: "123456",
    badges: [], skills: [], helps: [], surveys: [], days: [] }, db || {});
  const typingStats = (sid, today, days) => {
    const rows = (db.typing || []).filter((r) => r.sid === sid).slice(-30), tdy = rows.filter((r) => r.created_at.slice(0, 10) === today);
    const prev = rows.filter((r) => r.created_at.slice(0, 10) < today), keys = {};
    rows.slice(-5).forEach((r) => Object.entries(r.tricky_keys || {}).forEach(([k, v]) => (keys[k] = (keys[k] || 0) + v)));
    const max = (a, m) => a.length ? Math.max(...a.map((r) => r[m])) : null;
    return { goal_min: 10, today_min: Math.round(tdy.reduce((x, r) => x + r.active_seconds, 0) / 6) / 10, today_sessions: tdy.length, today_wpm: max(tdy, "wpm"),
      best_wpm: max(rows, "wpm"), best_accuracy: max(rows, "accuracy"), last_day_wpm: prev.length ? prev[prev.length - 1].wpm : null, days: days || 0,
      tricky_keys: Object.entries(keys).sort((a, b) => b[1] - a[1]).slice(0, 5).map((x) => x[0]), recent: rows.slice(-10) };
  };
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(db)); } catch (e) {} };
  const now = () => new Date().toISOString();
  const lessonIds = () => P.allLessons().map((l) => l.id);
  return {
    local: true,
    boot: async () => ({ version: "browser", os: "browser", stt: { available: false, langs: [] }, tts: { engine_langs: [] }, ai: { installed: false, ready: false }, laptop_id: "BROWSER", wake_word: false, school: db.school?.name || "", school_udise: db.school?.udise || "", school_setup_done: !!db.school, school_setup_deferred: !!db.school_setup_deferred }),
    status: async () => ({ ai_ready: false }),
    students: async () => db.students.filter((s) => !s.archived),
    create_student: async (d) => {
      if (!String(d.name || "").trim()) throw new Error("name required");
      const s = { id: Math.random().toString(36).slice(2, 14), name: d.name.trim().slice(0, 30), cls: +d.cls || 0, lang: d.lang || "hi", avatar: d.avatar || "🦁", experience: d.experience || "never", created_at: now(), archived: 0 };
      db.students.push(s); save(); return s;
    },
    update_student: async (id, d) => { const s = db.students.find((x) => x.id === id); Object.assign(s, d); save(); return s; },
    start_session: async (sid) => { db.sessions.push({ sid, at: now() }); save(); return db.sessions.length; },
    end_session: async () => {},
    progress: async (sid) => db.progress[sid] || {},
    record: async (sid, lid, passed, stars, detail) => {
      db.attempts.push({ student_id: sid, lesson_id: lid, passed: passed ? 1 : 0, stars, detail: JSON.stringify(detail || {}), created_at: now() });
      const p = (db.progress[sid] = db.progress[sid] || {});
      const cur = p[lid] || { lesson_id: lid, status: "tried", stars: 0, attempts: 0 };
      cur.attempts++; if (passed) { cur.status = "done"; cur.stars = Math.max(cur.stars, Math.min(3, stars)); }
      cur.updated_at = now(); p[lid] = cur;
      for (const m of ["wpm", "accuracy"]) if (detail && typeof detail[m] === "number" && !detail.fluency) db.skills.push({ sid, skill: "typing", metric: m, value: detail[m], at: now() });
      save(); return cur;
    },
    learner_summary: async (sid) => {
      const today = now().slice(0, 10), att = db.attempts.filter((a) => a.student_id === sid);
      const days = new Set(att.filter((a) => a.passed).map((a) => a.created_at.slice(0, 10)));
      let streak = 0; const d = new Date(today + "T12:00:00Z");
      if (!days.has(today)) d.setUTCDate(d.getUTCDate() - 1);
      while (days.has(d.toISOString().slice(0, 10))) { streak++; d.setUTCDate(d.getUTCDate() - 1); }
      const sk = (m) => db.skills.filter((k) => k.sid === sid && k.skill === "typing" && k.metric === m).slice(-12).map((k) => ({ value: k.value, created_at: k.at }));
      const plans = db.days.filter((x) => x.sid === sid), prev = plans.filter((x) => x.day < today && x.goal_next).pop(), mine = plans.find((x) => x.day === today);
      const st = db.students.find((x) => x.id === sid) || {};
      const tmin = db.skills.filter((k) => k.sid === sid && k.skill === "typing" && k.metric === "minutes");
      const byDay = {}; tmin.forEach((k) => (byDay[k.at.slice(0, 10)] = (byDay[k.at.slice(0, 10)] || 0) + k.value));
      const locked = (db.days || []).find((x) => x.sid === sid && x.day === today && x.locked_at && x.target_json);
      const tom = (db.days || []).find((x) => x.sid === sid && x.day > today && x.locked_at && x.target_json);
      const missionsDone = Object.values(db.progress[sid] || {}).filter((p) => p.status === "done" && String(p.lesson_id).startsWith("mission:")).map((p) => p.lesson_id.split(":")[1]);
      const missionsToday = att.filter((a) => a.passed && String(a.lesson_id).startsWith("mission:") && a.created_at.slice(0, 10) === today).length;
      const tourDone = !!((db.progress[sid] || {})["guide:desktop_tour"]?.status === "done" || (db.progress[sid] || {})["day1:tour"]?.status === "done");
      return { ok: true, today, streak, greeted_today: (db.greeted || {})[sid] === today, typing_today_min: byDay[today] || 0, typing_days: Object.values(byDay).filter((m) => m >= 9.5).length, typing: typingStats(sid, today, Object.values(byDay).filter((m) => m >= 9.5).length), lessons_today: new Set(att.filter((a) => a.passed && !/^(mission|guide|day1):/.test(a.lesson_id) && a.created_at.slice(0, 10) === today).map((a) => a.lesson_id)).size,
        missions_done: missionsDone, missions_today: missionsToday, tour_done: tourDone,
        locked_target: locked ? locked.target_json : null, tomorrow_locked: tom ? { day: tom.day, plan: tom.target_json, locked_at: tom.locked_at } : null,
        badges: db.badges.filter((b) => b.sid === sid).map((b) => ({ badge_id: b.id, earned_at: b.at })), wpm: sk("wpm"), accuracy: sk("accuracy"),
        surveys: db.surveys.filter((x) => x.sid === sid).map((x) => x.wave), goal_today: prev ? prev.goal_next : "",
        warmup_done: !!(mine && mine.warmup), closed_today: !!(mine && mine.closed_at), attempts: att.slice(-200).reverse(),
        coach_today: db.skills.filter((k) => k.sid === sid && (k.skill === "prompt" || k.skill === "coach") && k.at.slice(0, 10) === today).length,
        coach: db.skills.filter((k) => k.sid === sid && k.skill === "coach" && k.metric === "quiz" && k.lid).reduce((o, k) => ((o[k.lid] = Math.max(o[k.lid] || 0, k.value)), o), {}),
        help_count: db.helps.filter((h) => h.sid === sid).length, created_at: st.created_at || "" };
    },
    mark_greeted: async (sid) => { (db.greeted = db.greeted || {})[sid] = now().slice(0, 10); save(); return { ok: true }; },
    save_typing_session: async (sid, d) => {
      const secs = Math.round(d.active_seconds || 0), chars = d.chars | 0, errors = Math.min(chars, d.errors | 0);
      if (!d.lines || !chars || secs < 5) return { ok: false };
      const r = { sid, source: d.source || "gym", level: String(d.level || ""), active_seconds: secs, lines: d.lines, chars, errors,
        wpm: Math.round(Math.min(150, (chars - errors) / 5 / ((Math.min(d.type_seconds || secs, secs) || secs) / 60)) * 10) / 10, accuracy: Math.round(1000 * (chars - errors) / chars) / 10,
        tricky_keys: d.tricky_keys || {}, created_at: now() };
      (db.typing = db.typing || []).push(r);
      db.skills.push({ sid, skill: "typing", metric: "minutes", value: Math.round(secs / 6) / 10, at: now() });
      if (r.source !== "lesson") { db.skills.push({ sid, skill: "typing", metric: "wpm", value: r.wpm, at: now() }); db.skills.push({ sid, skill: "typing", metric: "accuracy", value: r.accuracy, at: now() }); }
      save(); return { ok: true, session: r, stats: typingStats(sid, now().slice(0, 10)) };
    },
    award_badge: async (sid, id) => { if (db.badges.some((b) => b.sid === sid && b.id === id)) return { ok: true, new: false }; db.badges.push({ sid, id, at: now() }); save(); return { ok: true, new: true }; },
    log_skill: async (sid, skill, metric, value, lid) => { db.skills.push({ sid, skill, metric, value, lid, at: now() }); save(); return { ok: true }; },
    log_help: async (sid, lid, step, kind, level, seconds) => { db.helps.push({ sid, lid, step, kind, level, seconds, at: now() }); if (db.helps.length > 500) db.helps.shift(); save(); return { ok: true }; },
    save_survey: async (sid, wave, answers) => { if (db.surveys.some((x) => x.sid === sid && x.wave === wave)) return { ok: false }; db.surveys.push({ sid, wave, answers, at: now() }); save(); return { ok: true }; },
    start_warmup: async (sid, game) => { const day = now().slice(0, 10); let x = db.days.find((p) => p.sid === sid && p.day === day); if (!x) db.days.push(x = { sid, day }); x.warmup = game; save(); return { ok: true }; },
    close_day: async (sid, lessons, goal) => { const day = now().slice(0, 10); let x = db.days.find((p) => p.sid === sid && p.day === day); if (!x) db.days.push(x = { sid, day }); Object.assign(x, { lessons, goal_next: goal, closed_at: now() }); save(); return { ok: true }; },
    lock_tomorrow_target: async (sid, day, plan) => {
      const tom = day || new Date(Date.now() + 864e5).toISOString().slice(0, 10);
      let x = db.days.find((p) => p.sid === sid && p.day === tom);
      if (!x) db.days.push(x = { sid, day: tom });
      Object.assign(x, { target_json: plan, locked_at: now() }); save();
      return { ok: true, day: tom, plan, locked_at: x.locked_at };
    },
    live_tasks: async (sid) => {
      const p = (db.progress[sid] || {});
      return [
        { id: "open_notepad", title: { en: "Open Notepad yourself", hi: "नोटपैड खुद खोलो" }, goal: { en: "Open Notepad on your laptop.", hi: "अपने लैपटॉप पर नोटपैड खोलो।" }, level: 1, done: p["mission:open_notepad"]?.status === "done" },
        { id: "folder_work", title: { en: "Make a 'My Work' folder", hi: "'My Work' फ़ोल्डर बनाओ" }, goal: { en: "Create a folder named My Work inside your folder.", hi: "अपने फ़ोल्डर में My Work नाम का फ़ोल्डर बनाओ।" }, level: 1, done: p["mission:folder_work"]?.status === "done" },
        { id: "notepad_note", title: { en: "Write and save a note", hi: "नोट लिखो और सेव करो" }, goal: { en: "Write a line in Notepad and save it.", hi: "नोटपैड में एक लाइन लिखकर सेव करो।" }, level: 1, done: p["mission:notepad_note"]?.status === "done" },
      ];
    },
    start_live_task: async () => ({ ok: false, sim: true }),
    start_tour: async () => ({ ok: false, sim: true }),
    save_project: async (sid, name, html) => { db.notes = db.notes || {}; db.notes[sid + "/" + name + ".html"] = html.length; save(); return { ok: true, file: name + ".html" }; },
    typing_course: async (sid) => Object.assign({ lessons: {}, words: {}, start: "" }, (db.typingCourse || {})[sid]),
    save_typing_course: async (sid, d) => {
      const all = (db.typingCourse = db.typingCourse || {}), c = (all[sid] = Object.assign({ lessons: {}, words: {}, start: "" }, all[sid]));
      if (d.lesson) { const o = c.lessons[d.lesson] || {}; c.lessons[d.lesson] = { s: Math.max(d.stars | 0, o.s || 0), wpm: Math.max(d.wpm | 0, o.wpm || 0), acc: Math.max(d.accuracy | 0, o.acc || 0), n: (o.n || 0) + 1, at: now() }; }
      Object.entries(d.words || {}).forEach(([w, v]) => (c.words[w] = Math.max(1, Math.min(5, (c.words[w] || 1) + Math.sign(v)))));
      if (d.start) c.start = d.start;
      save(); return c;
    },
    my_words: async (sid) => (db.words || {})[sid] || {},
    set_my_words: async (sid, w) => { db.words = db.words || {}; db.words[sid] = w; save(); return { ok: true, words: w }; },
    check_prompt: async (sid, t) => { const x = (t || "").toLowerCase(), parts = { who: /\b(i am|i'm|main|mera naam|student|class)\b|मैं/.test(x), what: /\b(write|make|explain|translate|likh|bana|samjha|want|need)|लिख|बना|समझा/.test(x), format: /\b(points?|list|table|letter|lines?|words?|short|simple|in hindi|in english)\b|पॉइंट|लाइन/.test(x) };
      const score = Object.values(parts).filter(Boolean).length, nxt = x.split(/\s+/).length < 4 ? "short" : ["who", "what", "format"].find((k) => !parts[k]) || "done";
      return { parts, score, next: nxt, coach: { en: "(preview) next: " + nxt, hi: "(preview) अगला: " + nxt }, words: x.split(/\s+/).length }; },
    try_prompt: async () => ({ text: null, source: "none" }),
    teacher_week: async () => ({ ok: true, students: [], last_review: null }),
    teacher_mark_reviewed: async () => ({ ok: true }),
    save_note: async (sid, name, text) => { db.notes = db.notes || {}; db.notes[sid + "/" + name] = text; save(); return { ok: true, file: name + ".txt" }; },
    rate: async (sid, lid, face) => { db.ratings.push({ sid, lid, face }); save(); },
    log_event: async (sid, kind, detail) => { db.events.push({ sid, kind, detail, at: now() }); if (db.events.length > 500) db.events.shift(); save(); },
    listen: async () => ({ ok: false, error: "no speech engine in browser", text: "" }),
    finish_listen: async () => {},
    cancel_listen: async () => {},
    get_voice_prefs: async () => db.voice_prefs || { muted: false, rate: 1, quiet_mic: false },
    set_voice_prefs: async (p) => { db.voice_prefs = Object.assign(db.voice_prefs || { muted: false, rate: 1, quiet_mic: false }, p || {}); save(); return db.voice_prefs; },
    speak: async () => ({ ok: false }),
    set_wake: async () => ({ ok: false }),
    ask: async (sid, q, lang, levelId) => P.localAnswer(q, levelId),
    explain: async () => ({ ok: false }),
    coach_tip: async () => ({ text: null, source: "none" }),
    open_app: async () => ({ ok: false, sim: true }),
    open_student_folder: async () => ({ ok: false, sim: true }),
    check: async () => ({ ok: false, sim: true }),
    coach: async () => {},
    teacher_login: async (pin) => ({ ok: pin === db.pin, must_change: db.pin === "123456" }),
    teacher_set_pin: async (pin) => { if (!/^\d{6}$/.test(pin)) return { ok: false }; db.pin = pin; save(); return { ok: true }; },
    teacher_settings: async () => ({ ok: true }),
    get_schools: async () => ({ ok: false, source: "none", schools: [] }),
    save_school_setup: async () => ({ ok: false, error: "School registration is unavailable in browser-only preview." }),
    defer_school_setup: async () => { db.school_setup_deferred = true; save(); return { ok: true }; },
    teacher_overview: async () => {
      const ids = lessonIds(); const weekAgo = Date.now() - 7 * 864e5;
      const rows = db.students.filter((s) => !s.archived).map((s) => {
        const p = db.progress[s.id] || {}; const done = Object.values(p).filter((x) => x.status === "done");
        const mine = ((s.cls && P.classLevel(+s.cls)) || { lessons: [] }).lessons.map((l) => l.id), counted = done.filter((x) => !/^k\d+_/.test(x.lesson_id) || mine.includes(x.lesson_id));
        const stuck = Object.values(p).find((x) => x.status !== "done" && x.attempts >= 3);
        const times = db.attempts.filter((a) => a.student_id === s.id).map((a) => a.created_at).concat(db.sessions.filter((x) => x.sid === s.id).map((x) => x.at), [s.created_at]).sort();
        const last = times[times.length - 1];
        return { id: s.id, name: s.name, cls: s.cls, avatar: s.avatar, lang: s.lang, lessons_done: counted.length, lessons_total: ids.length + mine.length, stars: done.reduce((a, b) => a + b.stars, 0), sessions: db.sessions.filter((x) => x.sid === s.id).length, last_active: last.slice(0, 10), flag: new Date(last) < weekAgo ? "inactive" : stuck ? "stuck:" + stuck.lesson_id : "" };
      });
      const r = db.ratings; return { students: rows, rated_easy_pct: r.length ? Math.round((100 * r.filter((x) => x.face === 3).length) / r.length) : null, voice_commands: db.events.filter((e) => e.kind === "voice_command").length, laptop_id: "BROWSER", sessions: db.sessions.length };
    },
    teacher_history: async (sid) => db.attempts.filter((a) => a.student_id === sid),
    export_csv: async function () {
      const ov = await this.teacher_overview(); const ids = lessonIds();
      const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
      const lines = [["laptop_id", "student", "class", "language", "lessons_done", "stars", "sessions", "last_active", "flag", ...ids].join(",")];
      ov.students.forEach((r) => { const p = db.progress[r.id] || {}; lines.push([ov.laptop_id, r.name, r.cls, r.lang, r.lessons_done, r.stars, r.sessions, r.last_active, r.flag, ...ids.map((l) => (p[l] ? (p[l].status === "done" ? p[l].stars : "tried") : ""))].map(q).join(",")); });
      return { ok: true, csv: lines.join("\r\n"), path: null };
    },
    _seed: () => db,
    _save: save,
  };
}

/* ------------------------------------------------------------------ content */
async function loadJson(path) { const r = await fetch(path, { cache: "no-store" }); if (!r.ok) throw new Error(path); return DIDI.json(r); }
P.allLessons = () => S.content.curriculum.levels.flatMap((lv) => lv.lessons.map((l) => Object.assign({ level: lv }, l)));
/* Computer studies by class (syllabus.js): one level of lessons per class, "K5" to "K12". It follows the class in the
   child's profile, so a new class changes the lessons and the answers at once. Not part of the journey's steps. */
P.myClass = () => parseInt(S.student && S.student.cls, 10) || 0;
P.classLevel = (cls) => (S.syllabus ? window.PragyaSyllabus.level(S.syllabus, cls || P.myClass()) : null);
P.findLevel = (id) => { const m = /^K(\d+)$/.exec(id || ""); return m ? P.classLevel(+m[1]) : S.content.curriculum.levels.find((l) => l.id === id) || null; };
const inLevel = (lv) => (lv ? lv.lessons.map((l) => Object.assign({ level: lv }, l)) : []);
/** The journey's lessons and the child's own class lessons. */
P.myLessons = () => P.allLessons().concat(inLevel(P.classLevel()));
P.findLesson = (id) => { const m = /^k(\d+)_/.exec(id || ""); return (m ? inLevel(P.classLevel(+m[1])) : P.allLessons()).find((l) => l.id === id); };
/** Read the syllabus (again after a sync brought a newer one). A lesson being read stays as it is. */
P.loadSyllabus = async function () {
  let data = null;
  try { if (P.api && P.api.local !== true && P.api.syllabus) data = await P.api.syllabus(); } catch (e) {}
  if (!data || !data.classes || !data.classes.length) data = await loadJson("content/syllabus.json").catch(() => null);
  if (!data || !window.PragyaSyllabus) return;
  S.syllabus = window.PragyaSyllabus.build(data);
  if (S.screen === "home" || S.screen === "level") P.render(false);
};
/** The child told us a class (by voice, typing or the class buttons): save it, and everything follows it. */
P.setClass = async function (cls) {
  if (!S.student || !(cls >= 5 && cls <= 12)) return;
  S.student.cls = cls;
  await P.api.update_student(S.student.id, { cls });
  S.students = null;
  S.run = null; P.go("level", { id: "K" + cls, quiet: true });
  await P.say({ en: `Okay! You are in Class ${cls}. These are the computer lessons for your class.`, hi: `ठीक है! तुम कक्षा ${cls} में हो। ये तुम्हारी कक्षा के कंप्यूटर के पाठ हैं।` });
};

/* Answers worth explaining again (not small talk, not "I don't know"). */
const REAL_ANSWER = ["faq", "school", "syllabus", "ai", "approved"];
/* safety-check:start */
/** The same check as pragya/safety.py (tests/test_safety_distress.py compares the two). */
function safetyFlag(sf, q) {
  const esc = (w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), low = q.toLowerCase();
  const plain = (x) => x.toLowerCase().normalize("NFD").replace(/\u093c/g, "").replace(/\u0901/g, "\u0902").replace(/['’]/g, "")
    .replace(/[^\p{L}\p{M}\p{N}]/gu, " ").replace(/aa/g, "a").trim().replace(/\s+/g, " ");
  const hit = (list) => list.some((w) => new RegExp(`(^|[^\\p{L}\\p{M}])${esc(w)}($|[^\\p{L}\\p{M}])`, "iu").test(low));
  const anyOf = (ws) => "(?:" + ws.map((w) => w.split("*").map((p) => esc(plain(p))).join("\\S*")).join("|") + ")";
  const said = plain(q), whole = (p) => new RegExp(`(?:^| )${p}(?= |$)`, "u").test(said);
  const rule = (r) => whole(r.say.map((g) => anyOf(typeof g === "string" ? sf.rule_words[g] : g)).join(`(?: \\S+){0,${r.gap || 0}} `))
    && !(r.not && whole(anyOf(r.not)));
  if (hit(sf.selfharm) || (sf.selfharm_rules || []).some(rule)) return "selfharm";
  if ((sf.abuse_rules || []).some(rule)) return "abuse";
  return hit(sf.block) ? "blocked" : hit(sf.personal) ? "personal" : null;
}
/* safety-check:end */
P.localAnswer = function (q) {
  const sf = S.content.safety, flag = safetyFlag(sf, q);
  if (flag) return { text: sf.messages[flag], source: "safety", flag };
  if (S.chat) { // everyday talk first ("डर लग रहा है", "tum kaun ho"), as on the laptop
    const talk = window.PragyaChat.reply(S.chat, q, S.student && S.student.name, "lessons");
    if (talk) return talk;
  }
  let r = window.PragyaQA.match(S.qa, q);
  const brief = (x) => ({ id: x.id, t: x.t });
  // Class 5-12 school knowledge, with sound-alike spelling ("बाहरत की राज्दानी"). Same rule as Helper.ask:
  // the more specific answer wins ("सबसे बड़ा ग्रह" is about planets, not the maximize button).
  const sc = S.school ? window.PragyaQA.match(S.school, window.PragyaQA.fold(q)) : { item: null };
  if (sc.item && r.item) {
    const faqHits = new Set(r.item.k.concat(r.item.need || []).filter((c) => r.found.includes(c))).size;
    const schoolHits = new Set(sc.item.k.concat(sc.item.need || []).filter((c) => sc.found.includes(c))).size;
    if (schoolHits > faqHits) r = Object.assign({}, r, { item: null, alts: [] });
  }
  // Computer studies for the child's class, as in Helper._ask.
  const cls = P.myClass(), topic = S.syllabus ? window.PragyaSyllabus.match(S.syllabus, q, cls) : null;
  if (topic && topic.full && (topic.own || (cls && topic.phrase >= 2 && !r.item))) return window.PragyaSyllabus.answer(S.syllabus, topic, cls);
  const exact = S.syllabus && !sc.item ? window.PragyaSyllabus.specific(S.syllabus, q, cls, topic, !!r.item && r.item.id.startsWith("cs_"), !!r.item && !r.item.id.startsWith("cs_")) : null;
  if (exact) return exact;
  if (topic && !r.item && !sc.item) return window.PragyaSyllabus.answer(S.syllabus, topic, cls);
  if (r.item) {
    const seen = new Set([JSON.stringify(r.item.a)]), alts = [];
    for (const x of r.alts) { const k = JSON.stringify(x.a); if (!seen.has(k)) { seen.add(k); alts.push(brief(x)); } }
    return { text: r.item.a, source: "faq", id: r.item.id, show: r.item.show || null, alts, simple: r.item.simple || null, example: r.item.example || null };
  }
  if (sc.item) return { text: sc.item.a, source: "school", id: "school:" + sc.item.id, alts: [], simple: sc.item.simple || null, example: sc.item.example || null };
  const note = S.syllabus && !(r.alts || []).length ? window.PragyaSyllabus.fromNotes(S.syllabus, q, cls) : null; // a sentence of the class notes
  if (note) return note;
  const pop = ["make_folder", "save", "copy_paste", "shutdown", "screenshot", "safe_online"];
  const guess = r.alts || []; // close but not sure (qa.js rule 5): offered first
  const more = S.content.faq.items.filter((x) => pop.includes(x.id) && !guess.includes(x));
  return { text: S.content.faq.unknown || sf.messages.unknown, source: "none", alts: guess.concat(more).slice(0, 4).map(brief) };
};

/* ------------------------------------------------------------------ sounds (generated, no files) */
let actx;
P.sound = function (kind) {
  if (kind === "ok") { P.mood("happy"); S.combo = (S.combo || 0) + 1; if ([3, 5, 7, 10, 15].includes(S.combo)) P.comboToast(S.combo); }
  if (kind === "bad") { P.mood("oops"); S.combo = 0; }
  if (V.isMuted()) return; // voice off means no beeps either
  try {
    actx = actx || new (window.AudioContext || window.webkitAudioContext)();
    const notes = { pop: [[660, 0.06]], ok: [[523, 0.1], [659, 0.1], [784, 0.18]], bad: [[220, 0.18]], tap: [[880, 0.04]], listen: [[740, 0.08], [988, 0.1]], star: [[988, 0.08], [1319, 0.16]] }[kind] || [];
    let t = actx.currentTime;
    for (const [f, d] of notes) {
      const o = actx.createOscillator(), g = actx.createGain();
      o.type = kind === "bad" ? "square" : "sine"; o.frequency.value = f;
      g.gain.setValueAtTime(0.12, t); g.gain.exponentialRampToValueAtTime(0.001, t + d);
      o.connect(g).connect(actx.destination); o.start(t); o.stop(t + d); t += d * 0.9;
    }
  } catch (e) {}
};
/* ------------------------------------------------------------------ rewards: toasts, flying stars, badges */
P.toast = function (html, kind = "") {
  const box = P.$("#toasts"); if (!box) return;
  const t = document.createElement("div"); t.className = "toast " + kind; t.innerHTML = html;
  box.appendChild(t); setTimeout(() => t.classList.add("out"), 2200); setTimeout(() => t.remove(), 2700);
};
P.comboToast = function (n) {
  P.toast(`🔥 <b>${n}</b> ${P.esc(P.tx({ en: "in a row!", hi: "लगातार सही!" }))}`, "combo");
};
/** Stars fly from an element (or the middle of the screen) to the star counter at the top. */
P.starBurst = function (from, n = 3) {
  const target = P.$("#starN"); if (!target) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const a = from && from.getBoundingClientRect ? from.getBoundingClientRect() : { left: innerWidth / 2, top: innerHeight / 2, width: 0, height: 0 };
  const b = target.getBoundingClientRect();
  for (let i = 0; i < n; i++) {
    const s = document.createElement("span"); s.className = "fly-star"; s.textContent = "⭐";
    const x0 = a.left + a.width / 2 + (Math.random() - 0.5) * 80, y0 = a.top + a.height / 2 + (Math.random() - 0.5) * 40;
    s.style.left = x0 + "px"; s.style.top = y0 + "px"; document.body.appendChild(s);
    const dx = b.left + b.width / 2 - x0, dy = b.top + b.height / 2 - y0;
    if (reduce || !s.animate) { s.remove(); continue; }
    const anim = s.animate([
      { transform: "translate(-50%,-50%) scale(.3)", opacity: 0 },
      { transform: `translate(calc(-50% + ${dx * 0.15}px), calc(-50% - 90px)) scale(1.5)`, opacity: 1, offset: 0.3 },
      { transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px)) scale(.6)`, opacity: 1 },
    ], { duration: 900 + i * 160, easing: "cubic-bezier(.5,0,.6,1)", delay: i * 90 });
    anim.onfinish = () => { s.remove(); const st = P.$("#stats"); st.classList.remove("bump"); void st.offsetWidth; st.classList.add("bump"); P.sound("pop"); };
  }
};
/** Top-bar counters: stars from progress, streak = days in a row with any lesson. */
P.refreshStats = async function () {
  const box = P.$("#stats"); if (!S.student) { box.classList.add("hidden"); return; }
  box.classList.remove("hidden");
  const prog = S.progress || {};
  P.$("#starN").textContent = Object.values(prog).reduce((a, p) => a + (p.status === "done" ? p.stars : 0), 0);
  try {
    // The child's own summary (teacher_history is teacher-only, so the streak used to show 0 in the app).
    const sum = (S.summary = await P.api.learner_summary(S.student.id));
    if (sum && sum.ok) { S.streak = sum.streak; S.todayCount = sum.lessons_today; P.$("#streakN").textContent = sum.streak; }
  } catch (e) {}
};
/** Big badge when a whole level is finished. */
P.badge = function (lv) {
  const ov = P.$("#overlay");
  ov.innerHTML = `<div class="overlay badge-ov"><div class="sheet badge-sheet" style="--c:${lv.color}"><div class="rays"></div>
    <div class="medal"><span>${lv.icon}</span></div><h1>${P.esc(P.tx({ en: "New badge!", hi: "नया बैज!" }))}</h1>
    <p class="lead">${P.esc(P.tx(lv.title))}</p><button class="btn big" id="badgeOk">🎉 ${P.esc(P.tx({ en: "Yay!", hi: "वाह!" }))}</button></div></div>`;
  P.confetti(); P.sound("star"); P.mood("happy", 3000);
  P.$("#badgeOk").onclick = () => (ov.innerHTML = "");
  return P.say({ en: `Wow! You finished ${lv.title.en}. You earned a new badge!`, hi: `वाह! तुमने ${lv.title.hi} पूरा कर लिया। तुम्हें नया बैज मिला!` });
};
/* every new list on screen pops in one item after another */
function stagger(root) {
  root.querySelectorAll(".grid,.opts,.faces,.saylist,.chips").forEach((g) => {
    if (g.dataset.st) return; g.dataset.st = 1;
    [...g.children].forEach((c, i) => c.style.setProperty("--i", Math.min(i, 12)));
  });
}
P.confetti = function () {
  const box = document.createElement("div"); box.className = "confetti";
  const colors = ["#4F46E5", "#F59E0B", "#15803D", "#DB2777", "#0EA5E9"];
  box.innerHTML = Array.from({ length: 60 }, (_, i) => `<i style="left:${Math.random() * 100}%;background:${colors[i % 5]};animation-delay:${Math.random() * 0.6}s"></i>`).join("");
  document.body.appendChild(box); setTimeout(() => box.remove(), 3000);
};

/* ------------------------------------------------------------------ talking */
const mascot = () => P.$("#mascot");
P.setState = function (st) {
  mascot().className = "mascot " + (st === "idle" ? "" : st);
  mascot().setAttribute("aria-label", P.L(st === "idle" ? "idle" : st)); // said by screen readers, not shown
};
/* Talking is in js/voice.js (shared with the floating helper). */
const V = window.PragyaVoice;
P.textKey = V.textKey;
P.sentences = V.sentences;
P.mood = (m, ms) => window.PragyaMascot.mood(mascot(), m, ms);
P.stopTalking = function () {
  V.stop();
  if (mascot().classList.contains("speaking")) P.setState("idle");
};
/** Speak and show a message ({en,hi} or string). Resolves when Pragati stops talking. */
P.say = function (msg, opts = {}) {
  const lang = typeof msg === "string" ? S.lang : msg[S.lang] ? S.lang : "en";
  const named = (m) => P.tx(m).replace(/\{name\}/g, S.student ? S.student.name : ""), text = named(msg);
  if (opts.remember !== false) S.lastSay = msg;
  S.lastSaid = text; S.lastSaidAt = Date.now(); // to tell her own voice from the child's (P.isEcho)
  if (mascot().classList.contains("speaking")) P.setState("idle");
  const page = S.page, said = V.say(text, lang, { caption: opts.caption && P.tx(opts.caption), next: [].concat(opts.next || []).filter(Boolean).map(named) });
  said.then(() => { S.saidOn = page; }); // known before whoever waits for this line goes on (P.isOver)
  return said;
};

/** Is the line she last finished (or was cut off in) from a page or lesson step the child has already left? Then what
    was to come after it (opening the mic, waiting for "yes") must not happen: it would stop her on the new page. */
P.isOver = () => S.saidOn != null && S.saidOn !== S.page;

/* ------------------------------------------------------------------ commands (no AI) */
let INTENT_INDEX = [];
function norm(s) { return " " + String(s).toLowerCase().replace(/[^\p{L}\p{M}\p{N}' ]+/gu, " ").replace(/\s+/g, " ").trim() + " "; }
function buildIntents() {
  INTENT_INDEX = [];
  for (const it of S.content.intents.intents) for (const k of ["en", "roman", "hi"]) for (const p of it[k] || []) INTENT_INDEX.push([norm(p), it.id]);
  INTENT_INDEX.sort((a, b) => b[0].length - a[0].length); // longest phrase wins ("open notepad" before "open")
}
P.matchIntent = function (text) {
  const t = norm(text);
  if (t.trim().split(" ").length > 7) return null; // long sentences are questions
  for (const [p, id] of INTENT_INDEX) if (t.includes(p)) return id;
  return null;
};
P.commandPhrases = function (lang, extra = []) {
  const k = lang === "hi" ? "hi" : "en";
  return S.content.intents.intents.flatMap((i) => i[k] || []).concat(extra);
};
/** Fuzzy match of what the child said against a list of options [{id, words:[...]}]. */
/** Two words that differ by a letter or two ("explane" / "explain", "baloon" / "balloon") count as the same. */
P.fuzzyEq = function (a, b) {
  a = String(a || "").toLowerCase(); b = String(b || "").toLowerCase();
  if (a === b) return true;
  const n = Math.max(a.length, b.length); if (Math.min(a.length, b.length) < 4 || Math.abs(a.length - b.length) > 2) return false;
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) { const cur = [i]; for (let j = 1; j <= b.length; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); prev = cur; }
  return prev[b.length] <= (n >= 8 ? 2 : 1);
};
const HOMOPHONES = [
  ["write", "right", "rite"], ["read", "red"], ["see", "sea"], ["know", "no"],
  ["new", "knew"], ["two", "to", "too"], ["there", "their"], ["here", "hear"],
  ["for", "four"], ["one", "won"], ["wait", "weight"], ["mail", "male"],
  ["save", "safe"], ["click", "clik"], ["make", "mac"], ["buy", "by", "bye"],
];
function phoneticKey(s) {
  return String(s || "").toLowerCase().replace(/[^a-z]/g, "")
    .replace(/^wr/, "r").replace(/^kn/, "n").replace(/ph/g, "f").replace(/wh/g, "w")
    .replace(/gh/g, "").replace(/(.)\1+/g, "$1").replace(/e$/, "");
}
P.soundAlike = function (a, b) {
  a = String(a || "").toLowerCase().replace(/[^a-z]/g, "");
  b = String(b || "").toLowerCase().replace(/[^a-z]/g, "");
  if (!a || !b) return false;
  if (a === b || P.fuzzyEq(a, b)) return true;
  if (HOMOPHONES.some((g) => g.includes(a) && g.includes(b))) return true;
  const pa = phoneticKey(a), pb = phoneticKey(b);
  return !!(pa && pb && (pa === pb || P.fuzzyEq(pa, pb)));
};
P.matchOption = function (text, options) {
  const t = norm(text);
  for (const o of options) for (const w of o.words) { const nw = norm(w); if (nw.trim() && t.includes(nw)) return o.id; }
  // Nothing exact: the speech engine may have spelled a word a little differently.
  const heard = t.trim().split(" ").filter((x) => x.length >= 4);
  if (heard.length && heard.length <= 6) for (const o of options) for (const w of o.words) {
    const ws = norm(w).trim().split(" ").filter(Boolean);
    if (ws.length && ws.every((x) => x.length < 4 ? t.includes(" " + x + " ") : heard.some((h) => P.fuzzyEq(h, x)))) return o.id;
  }
  return null;
};
/** The words on the screen right now (tiles, buttons, chips): what a child is most likely to say. */
P.screenWords = function () {
  const app = document.getElementById("app"); if (!app) return [];
  const out = new Set();
  app.querySelectorAll(".tile .t, button.btn, .chip, .qopt, .mword, .wchip, .lvl .t, .unit .t, .challenge .t, .dp-step .nm").forEach((el) => {
    const w = (el.textContent || "").replace(/[^\p{L}\p{M}\p{N}' ]+/gu, " ").replace(/\s+/g, " ").trim().toLowerCase();
    if (w && w.length <= 40) out.add(w);
  });
  return [...out].slice(0, 30);
};

const updateSpeedBtn = () => {
  const b = P.$("#slowBtn"); if (!b) return;
  const ic = b.querySelector(".i"), lb = b.querySelector("[data-t]");
  b.setAttribute("aria-pressed", S.rate !== 1);
  if (S.rate > 1) { if (ic) ic.textContent = "⏩"; if (lb) lb.textContent = P.tx({ en: "Fast", hi: "तेज़" }); }
  else if (S.rate < 1) { if (ic) ic.textContent = "🐢"; if (lb) lb.textContent = P.tx({ en: "Slow", hi: "धीरे" }); }
  else { if (ic) ic.textContent = "⚡"; if (lb) lb.textContent = P.tx({ en: "Normal", hi: "सामान्य" }); }
};
const setRate = (r, speakFeedback) => {
  S.rate = r; updateSpeedBtn();
  if (P.api && P.api.set_voice_prefs) Promise.resolve(P.api.set_voice_prefs({ rate: r })).catch(() => {});
  if (!speakFeedback) return;
  // A short note, not a spoken line: speaking it used to cut off what Didi was teaching, and she lost her place.
  P.toast(P.tx(r > 1 ? { en: "⏩ Fast voice", hi: "⏩ तेज़ आवाज़" } : r < 1 ? { en: "🐢 Slow voice", hi: "🐢 धीमी आवाज़" } : { en: "⚡ Normal voice", hi: "⚡ सामान्य आवाज़" }));
  V.respeak(); // she was talking: the same line again, at the new speed
};
const CMD = {
  repeat: () => ((P.typingAgain && P.typingAgain()) || (P.boardAgain && P.boardAgain()) ? undefined : S.lastSay ? P.say(S.lastSay) : P.say({ en: "Tap a big picture to begin.", hi: "शुरू करने के लिए किसी बड़ी तस्वीर पर दबाओ।" })),
  speed: () => setRate(S.rate === 1 ? 1.35 : S.rate > 1 ? 0.8 : 1, true),
  slower: () => setRate(S.rate <= 0.8 ? 1 : 0.8, true),
  faster: () => setRate(S.rate >= 1.35 ? 1 : 1.35, true),
  hindi: () => P.setLang("hi", true),
  english: () => P.setLang("en", true),
  stop: () => P.stopTalking(),
  home: () => (S.student ? P.go("home") : P.go("profiles")),
  back: () => { const b = P.$("[data-back]"); b ? b.click() : CMD.home(); },
  next: () => { const b = P.$("[data-next]:not([disabled])"); b ? b.click() : P.say({ en: "Finish this step first.", hi: "पहले यह काम पूरा करो।" }); },
  help: () => P.spokenHelp(),
  explain_simpler: () => P.explainAgain("simpler"),
  example: () => P.explainAgain("example"),
  dont_know: () => (S.onDontKnow ? S.onDontKnow() : CMD.what_now()),
  tired: () => {
    P.setChips([{ icon: "🎮", label: { en: "Play a game", hi: "खेल खेलो" }, cmd: "games" }, { icon: "🏠", label: { en: "Rest now", hi: "अभी आराम" }, cmd: "home" }]);
    return P.say({ en: "That's okay! You worked hard. Drink some water and stretch your arms. Shall we play a small game, or rest now?", hi: "कोई बात नहीं! तुमने बहुत मेहनत की। थोड़ा पानी पी लो, हाथ खींचो। छोटा सा खेल खेलें, या अभी आराम करें?" }).then(() => P.converse());
  },
  what_now: () => {
    if (S.screen === "lesson" && S.explain) return P.say({ en: "Right now we are doing this:", hi: "अभी हम यह कर रहे हैं:" }, { remember: false }).then(() => P.say(S.explain.say)).then(() => P.converse());
    if (S.student) return P.say({ en: "Let's start your next lesson.", hi: "चलो, तुम्हारा अगला पाठ शुरू करते हैं।" }).then(() => P.go("lesson", { id: P.nextLessonId() }));
    return P.say({ en: "Tap your picture to start.", hi: "शुरू करने के लिए अपनी तस्वीर दबाओ।" });
  },
  previous_lesson: () => {
    if (!S.student) return null;
    const cur = S.screen === "lesson" && S.params ? S.params.id : P.nextLessonId(), here = P.findLesson(cur);
    const all = here && here.level.cls ? here.level.lessons : P.allLessons();
    const i = all.findIndex((l) => l.id === cur), prev = all[Math.max(0, i - 1)];
    S.run = null; return P.go("lesson", { id: prev.id });
  },
  what_to_ask: () => P.suggestQuestions(),
  whatcanisay: () => P.showSayList(),
  progress: () => (S.student ? P.go("progress") : null),
  continue_learning: () => (S.student ? P.go("lesson", { id: P.nextLessonId() }) : null),
  placement: () => (S.student ? P.go("placement", { i: 0 }) : null),
  games: () => (S.student ? P.go(P.screens.games ? "games" : "level", { id: "L1" }) : null),
  open_notepad: () => P.openApp("notepad"),
  open_paint: () => P.openApp("paint"),
  open_calculator: () => P.openApp("calculator"),
  open_files: () => (S.student ? P.api.open_student_folder(S.student.id).then((r) => P.say(r.ok ? { en: "I opened your folder.", hi: "मैंने तुम्हारा फ़ोल्डर खोल दिया।" } : simMsg())) : null),
  yes: () => { P.mood("nod", 1200); const f = S.pendingYes; S.pendingYes = S.pendingNo = null; if (f) return f(); const b = P.$("[data-yes]"); b ? b.click() : CMD.next(); },
  no: () => { const f = S.pendingNo; S.pendingYes = S.pendingNo = null; if (f) return f(); const b = P.$("[data-no]"); if (b) b.click(); },
};
const simMsg = () => ({ en: "In the practice version I cannot open apps. On the school laptop I can.", hi: "अभ्यास वाले वर्ज़न में मैं ऐप नहीं खोल सकती। स्कूल के लैपटॉप पर खोल सकती हूँ।" });
P.openApp = async (name) => { const r = await P.api.open_app(name); P.say(r.ok ? { en: "Opening it for you.", hi: "मैं खोल रही हूँ।" } : simMsg()); return r; };
P.runCommand = function (id) { if (CMD[id]) { CMD[id](); return true; } return false; };

/** Everything the child says or types comes here: screen answer → command → question. */
/* "Pragati didi, …" / "प्रगति, …": the name is how children start talking, not part of the request.
   (प्रगति also means "progress", so it must not trigger the "my progress" command.) */
// Her name is in js/brand.js (with her earlier names, which children may still say).
const ADDRESS = new RegExp("^(?:(?:hello|hi|hey|namaste|नमस्ते|हेलो|हाय)\\s+)?(?:" + DIDI.calls + "|(?:pragati|प्रगति)(?:\\s+(?:didi|di|दीदी))?)(?:[\\s,!।?]+|$)|^(?:didi|दीदी)[\\s,!।]+", "iu");
/* Question words: "notepad क्या है?" is a question, not "open Notepad". */
const QWORDS = /(^|\s)(kya|kaise|kyu|kyun|kyon|kahan|kab|kaun|what|how|why|where|when|which|क्या|कैसे|क्यों|क्यूँ|कहाँ|कहां|कब|कौन)(?=\s|$|\?)/iu;
const ACTION_INTENTS = new Set(["open_notepad", "open_paint", "open_calculator", "open_files", "continue_learning", "games", "home", "progress", "next", "back"]);
const LESSON_WORDS = /(lesson|paath|path|पाठ|लेसन|chapter|sikhao|sikha do|सिखाओ|सिखा दो|seekhna|सीखना|padhao|पढ़ाओ|पढाओ)/iu;
const STOP = new Set("wala wali vala vale ka ki ke ko mein me se par open kholo khol do lesson paath path chapter sikhao seekhna hai padhao the a an to of on about please mujhe muje वाला वाली वाले का की के को में से पर खोलो खोल दो पाठ लेसन सिखाओ सीखना है पढ़ाओ पढाओ मुझे".split(" "));
const NUMW = { zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, ek: 1, do: 2, teen: 3, char: 4, paanch: 5, chhe: 6, saat: 7, "शून्य": 0, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "सात": 7 };
/* "english sikhao" / "अंग्रेज़ी बोलना सीखना है": the Speak English course (level L9), not "talk to me in English". */
const ENGLISH_COURSE = /(english|angrezi|अंग्रेज़ी|अंग्रेजी|इंग्लिश)\s*(?:\S+\s+)?(speaking|sikh|seekh|सीख|सिख|bolna|bolna sikh|बोलना|padh|पढ़|पढ|course|lesson|पाठ|class|क्लास)|learn(?:ing)?\s+english|english\s+speaking/iu;
/** "level 3" / "लेवल तीन" → level id; "टाइपिंग वाला पाठ खोलो" → lesson id. */
P.findPlace = function (text) {
  const t = norm(text);
  const lv = t.match(/(?:level|लेवल|स्तर)\s+(\S+)/u);
  if (lv) { const n = /^\d+$/.test(lv[1]) ? +lv[1] : NUMW[lv[1]]; const L = S.content.curriculum.levels.find((x) => x.id === "L" + n); if (L) return { level: L.id }; }
  if (!LESSON_WORDS.test(t)) return null;
  const words = t.trim().split(" ").filter((w) => w.length > 1 && !STOP.has(w));
  if (!words.length) return null;
  let best = null, bestScore = 0;
  for (const l of P.myLessons()) {
    const hay = norm([l.title.en, l.title.hi, ...(l.voice || [])].join(" ")).replace(/\u093C/g, "");
    const score = words.filter((w) => hay.includes(" " + w.replace(/\u093C/g, "")) ).length;
    if (score > bestScore) { best = l; bestScore = score; }
  }
  if (best) return { lesson: best.id };
  const r = window.PragyaQA.match(S.qa, text); // "folder wala lesson" → the lesson linked to the folder answer
  if (r.item && r.item.show && r.item.show.lesson) return { lesson: r.item.show.lesson };
  const m = S.syllabus && window.PragyaSyllabus.match(S.syllabus, words.join(" "), P.myClass()); // "spreadsheet wala paath kholo"
  return m ? { lesson: m.card.id } : null;
};
P.handleUtterance = async function (text, opts = {}) {
  text = String(text || "").trim();
  if (!text) return;
  P.$("#you").textContent = `${P.L("you")}: “${text}”`;
  const bare = text.replace(ADDRESS, "").trim();
  if (!bare && ADDRESS.test(text.trim())) { // just her name ("Didi!"): she answers, then listens
    await P.say({ en: "Yes? Tell me, I am listening.", hi: "हाँ? बोलो, मैं सुन रही हूँ।" });
    return P.converse();
  }
  text = bare || text;
  S.answerScreen = S.screen;
  // "मुझे घर पर मारते हैं" is a child asking for help, not the command "home": straight to the caring reply.
  const care = ["selfharm", "abuse"].includes(safetyFlag(S.content.safety, text));
  if (!care && S.hook && (await S.hook(text))) return;
  if (!care && S.student && S.syllabus) { // "मैं कक्षा 9 में हूँ" changes the class; "meri class ka computer" opens its lessons
    const said = window.PragyaSyllabus.saysClass(text);
    if (said) { P.api.log_event(S.student.id, "voice_command", "class:" + said); return P.setClass(said); }
    const want = window.PragyaSyllabus.wantsClass(text), cls = want === 0 ? P.myClass() : want;
    if (want !== null && P.classLevel(cls)) { P.api.log_event(S.student.id, "voice_command", "level:K" + cls); S.run = null; return P.go("level", { id: "K" + cls }); }
  }
  if (!care && S.student && ENGLISH_COURSE.test(text) && P.levelOpen("L9")) {
    P.api.log_event(S.student.id, "voice_command", "level:L9"); S.run = null; return P.go("level", { id: "L9" });
  }
  let intent = care ? null : P.matchIntent(text);
  if (intent && ACTION_INTENTS.has(intent) && QWORDS.test(text) && window.PragyaQA.match(S.qa, text).item) intent = null;
  if (!care && !intent && S.student) {
    const place = P.findPlace(text);
    if (place) {
      if (place.lesson ? !P.lessonOpen(place.lesson) : !P.levelOpen(place.level)) return P.sayLocked();
      P.api.log_event(S.student.id, "voice_command", place.lesson ? "lesson:" + place.lesson : "level:" + place.level); S.run = null; return place.lesson ? P.go("lesson", { id: place.lesson }) : P.go("level", { id: place.level });
    }
  }
  if (intent) { P.api.log_event(S.student && S.student.id, "voice_command", intent); P.runCommand(intent); return; }
  P.setState("thinking");
  // Answers from the bank come back at once. If it takes longer (the AI is thinking), she says so right away,
  // in a few words, instead of going quiet: a child waits happily when she knows Didi is thinking.
  let filler = null;
  const think = setTimeout(() => { if (P.thinkingLine) filler = P.say(P.thinkingLine(), { remember: false }).then(() => P.setState("thinking")); }, 700);
  let res;
  try { res = await P.api.ask(S.student && S.student.id, text, S.lang, S.levelId || null, S.lessonTitle || ""); }
  catch (e) { res = { text: { en: "Sorry, I could not think of that. Ask me again?", hi: "माफ़ करना, मैं सोच नहीं पाई। फिर से पूछोगे?" }, source: "none", alts: [] }; }
  finally { clearTimeout(think); }
  if (filler) await filler;
  if (opts.quiet && !filler && res && res.source === "none") { P.setState("idle"); return; } // a stray word while she waited: let it go
  P.showAnswer(res, opts);
};

/* ------------------------------------------------------------------ explaining again
   S.explain is what Pragati explained last: {say, simple, example, topic}. "समझ नहीं आया" gives the
   simpler version, then the example; "example दो" gives the example. If nothing is written for it,
   the AI (when switched on) re-explains; otherwise she says it again slowly. */
P.setExplain = (e) => { S.explain = e && e.say ? Object.assign({ tries: 0 }, e) : null; };
P.explainAgain = async function (mode) {
  if (S.run && S.screen === "lesson") S.run.helped = true; // asked didi to explain: not "on my own"
  const e = S.explain;
  if (!e) return P.say({ en: "Ask me something first. Then I can explain it again.", hi: "पहले मुझसे कुछ पूछो। फिर मैं उसे दोबारा समझाऊँगी।" }).then(() => P.converse());
  let line = null;
  if (mode === "example") line = e.example;
  else { line = [e.simple, e.example][e.tries] || null; e.tries++; }
  const goOn = S.screen === "lesson" ? () => { const b = P.$("[data-next]:not([disabled])"); if (b) b.click(); else P.converse(); } : undefined;
  if (line) { await P.say(line, { remember: false }); return P.checkUnderstood(goOn); }
  P.setState("thinking");
  let r = null;
  try { r = await P.api.explain(S.student && S.student.id, P.tx(e.say), S.lang, mode === "example" ? "example" : "simpler", e.topic || S.lessonTitle || ""); } catch (x) {}
  P.setState("idle");
  if (r && r.ok && r.text) { await P.say(r.text, { remember: false }); return P.checkUnderstood(goOn); }
  const old = S.rate; S.rate = 0.8;
  await P.say({ en: "Let me say it slowly.", hi: "चलो, मैं धीरे-धीरे बोलती हूँ।" }, { remember: false });
  await P.say(e.say, { remember: false }); S.rate = old;
  if (S.screen !== "lesson") return P.converse();
  await P.say({ en: "If it is still hard, ask your teacher. That's okay!", hi: "फिर भी मुश्किल लगे, तो टीचर से पूछो। कोई बात नहीं!" }, { remember: false });
  return P.converse();
};
/** "अब समझ आया?": हाँ goes on, नहीं explains again (simpler, then example, then slowly). */
P.checkUnderstood = async function (onYes, first) {
  await P.say(first ? { en: "Did you understand?", hi: "समझ आया?" } : { en: "Is it clear now?", hi: "अब समझ आया?" }, { remember: false });
  if (P.isOver()) return null; // the child tapped "next" while she was asking
  S.pendingYes = onYes || (() => P.say({ en: "Great! You can ask me more, or say: next.", hi: "बहुत बढ़िया! और पूछो, या बोलो: आगे।" }, { remember: false }).then(() => P.converse()));
  S.pendingNo = () => P.explainAgain("simpler");
  return P.converse(6, P.YESNO);
};
/** Wait for the child's reply without a tap (only when the laptop can listen and room is quiet). */
P.converse = function (seconds, expect) {
  if (!(S.caps && S.caps.stt.available) || S.busy || S.noisyRoom || (S.caps.voice_prefs && S.caps.voice_prefs.quiet_mic)) return Promise.resolve(null);
  return P.listen({ seconds: seconds || 6, quiet: true, expect });
};
/** Words a yes/no question waits for: tried first, so a short "हाँ" is heard as हाँ. */
P.YESNO = ["haan", "हाँ", "हां", "ha", "yes", "nahi", "नहीं", "no", "samajh aaya", "समझ आया", "समझ नहीं आया", "aage", "आगे", "next"];
/** Help is spoken, not typed: a child who cannot read yet hears what to say. */
P.spokenHelp = async function () {
  P.showSayList(true);
  await P.say({ en: "You can say: I didn't understand. Or: next. Or ask me anything, like: how do I save a file?", hi: "तुम बोल सकते हो: समझ नहीं आया। या: आगे। या कुछ भी पूछो, जैसे: फ़ाइल कैसे सेव करें?" });
  return P.converse(7);
};
/** "मैं क्या पूछूँ?": three questions children often ask, as buttons and spoken. */
P.suggestQuestions = async function () {
  const ids = ["make_folder", "save", "copy_paste", "screenshot", "shutdown", "safe_online"];
  const items = ids.map((id) => S.content.faq.items.find((x) => x.id === id)).filter(Boolean).sort(() => Math.random() - 0.5).slice(0, 3);
  const cls = P.myClass(), mine = S.syllabus ? S.syllabus.cards.filter((c) => c.cls === cls) : [];
  if (mine.length) { // one of the three is from the computer lessons of the child's class
    const c = mine[Math.floor(Math.random() * mine.length)];
    items[0] = { t: c.card.title, fn: () => P.showAnswer(window.PragyaSyllabus.answer(S.syllabus, c, cls)) };
  }
  P.setChips(items.map((it) => ({ icon: "❓", label: it.t, fn: it.fn || (() => P.answerItem(it.id)) })));
  await P.say({ en: "You can ask: " + items.map((x) => x.t.en).join(" Or: "), hi: "तुम पूछ सकते हो: " + items.map((x) => x.t.hi).join(" या: ") });
  return P.converse(7);
};

/** Speak an answer and make it a conversation: "show me", "did you mean", "ask another",
    and (when the question was spoken) listen once more for a follow-up question. */
P.showAnswer = async function (res, opts = {}) {
  const chips = [], show = res.show || {};
  if (REAL_ANSWER.includes(res.source)) P.setExplain({ say: res.text, simple: res.simple, example: res.example, topic: res.id || "" });
  if (REAL_ANSWER.includes(res.source)) chips.push({ icon: "🤔", label: { en: "I didn't understand", hi: "समझ नहीं आया" }, cmd: "explain_simpler" });
  if (show.lesson && P.findLesson(show.lesson) && S.student) chips.push({ icon: "📺", label: { en: "Show me", hi: "मुझे दिखाओ" }, fn: () => { S.run = null; P.go("lesson", { id: show.lesson }); } });
  const nt = /^(k\d+_[a-z0-9]+)_(?!test$)/.exec(show.lesson || "");
  if (nt && S.student && P.findLesson(show.lesson)) chips.push({ icon: "📖", label: { en: "Read the notes", hi: "नोट्स पढ़ो" }, fn: () => P.go("notes", { unit: nt[1], card: show.lesson }) });
  if (show.guide && S.caps && S.caps.agent) chips.push({ icon: "🖥️", label: { en: "Show me on my laptop", hi: "लैपटॉप पर दिखाओ" }, fn: () => P.api.start_guide(show.guide) });
  for (const a of res.alts || []) chips.push({ icon: "🤔", label: a.t, fn: () => P.answerItem(a.id) });
  chips.push({ icon: "🎤", label: { en: "Ask another", hi: "और पूछो" }, fn: () => P.listen() });
  P.setChips(chips);
  if (res.source === "chat" && res.mood) P.mood(res.mood, 2600); // didi's face: clap, nod, think, smile
  if (res.source === "chat" && /^(interest|dream):/.test(res.id || "") && P.refreshMyWords) P.refreshMyWords(); // she remembers it
  const spoken = await P.say(res.text);
  if (opts.voice && S.caps && S.caps.stt.available && !S.busy && S.screen === S.answerScreen) {
    // a real answer: now and then she asks the child something back, so it feels like a conversation
    const real = REAL_ANSWER.includes(res.source);
    if (!(real && P.askBack && (await P.askBack()))) P.listen({ seconds: 6, quiet: true, voice: true });
  }
  return spoken;
};
/** A "did you mean" chip: answer that question directly. */
P.answerItem = function (id) {
  const it = S.content.faq.items.find((x) => x.id === id); if (!it) return;
  P.$("#you").textContent = `${P.L("you")}: “${P.tx(it.t)}”`;
  P.showAnswer({ text: it.a, source: "faq", id, show: it.show || null, alts: [], simple: it.simple || null, example: it.example || null });
};

/* ------------------------------------------------------------------ listening */
P.onHeard = () => { if (S.busy) P.setState("thinking"); }; // the child has finished; Didi is working out the words
P.onPartial = (t) => { P.$("#you").textContent = `${P.L("you")}: “${t}…”`; };
P.onWake = () => { if (!S.busy) P.listen(); };
/** Did the mic just hear Didi herself (her voice from the speakers), not the child? */
P.isEcho = function (heard) {
  const said = S.lastSaid || ""; if (!said || Date.now() - (S.lastSaidAt || 0) > 60000) return false;
  const words = (t) => t.toLowerCase().replace(/[^\p{L}\p{N} ]/gu, " ").split(/\s+/).filter((w) => w.length > 1);
  const h = words(heard), mine = new Set(words(said));
  if (h.length < 3) return false;
  return h.filter((w) => mine.has(w)).length / h.length >= 0.5;
};
P.listen = async function (opts = {}) {
  if (!opts.raw && S.onMic) return S.onMic(); // a reading step: Didi's mic listens for the sentence too
  // Listening by herself (no tap) never talks over anything: not after a page the child has left, not while she speaks.
  if (opts.quiet && (P.isOver() || (V.isSpeaking() && !V.isMuted()))) return null;
  const wasTalking = mascot().classList.contains("speaking"), page = S.page;
  P.stopTalking();
  if (wasTalking) await new Promise((r) => setTimeout(r, 350)); // let the speakers go quiet before the mic opens
  if (page !== S.page) return null; // the child went on meanwhile
  if (!(S.caps && S.caps.stt.available)) { P.openAsk(true); return null; }
  if (S.busy) { P.api.finish_listen ? P.api.finish_listen() : P.api.cancel_listen(); return null; }
  S.busy = true; P.sound("listen"); P.setState("listening"); P.$("#you").textContent = "";
  try {
    const phrases = opts.phrases || null;
    // What the screen is waiting for first; else every label on the screen, as hints for the speech engine.
    const expect = (opts.expect || (S.expect && S.expect.length ? S.expect : P.screenWords())).filter(Boolean).slice(0, 30);
    const r = await P.api.listen(S.lang, phrases, opts.seconds || 8, opts.mode || "auto", expect.length ? expect : null);
    P.setState(V.isSpeaking() && !V.isPaused() && !V.isMuted() ? "speaking" : "idle"); // (she may already be teaching the next step)
    if (r && r.cancelled) return null;
    if (!r || !r.ok) {
      if (r && r.error_code === "mic_permission") {
        P.say({
          en: "Microphone access is blocked. Please allow microphone in Windows Settings -> Privacy -> Microphone, or type your question below.",
          hi: "माइक की अनुमति बंद है। कृपया Windows Settings में माइक ऑन करें, या नीचे टाइप करें।",
        });
        P.openAsk(true);
        if (P.api && P.api.open_mic_settings) {
          P.setChips([{ icon: "⚙️", label: { en: "Open Mic Settings", hi: "माइक सेटिंग खोलें" }, fn: () => P.api.open_mic_settings() }]);
        }
      } else if (r && r.error_code === "mic_missing") {
        P.say({
          en: "No microphone found. You can type your question below.",
          hi: "माइक नहीं मिला। आप नीचे टाइप करके भी पूछ सकते हैं।",
        });
        P.openAsk(true);
      }
      return null;
    }
    if (!r.text) {
      P.$("#you").textContent = ""; // the live guess was not what was heard
      if (r.noisy) S.noisyRoom = true;
      if (opts.quiet) return null;
      // Twice in a row not heard (a noisy room): offer the typing box too, so the child is not stuck.
      S.missed = (S.missed || 0) + 1;
      if (S.missed >= 2 || r.noisy) {
        P.openAsk(true);
        P.say({ en: "It is noisy here, I could not hear you. Headphones with a mic help a lot. You can also type in the box, or tap me and speak close to the laptop.", hi: "यहाँ शोर है, मुझे सुनाई नहीं दिया। माइक वाले हेडफ़ोन लगाओ तो अच्छा सुनाई देगा। डिब्बे में लिख भी सकते हो, या मुझे दबाकर लैपटॉप के पास बोलो।" });
      } else P.say({ en: "I did not hear you. Tap me and try again, a little louder.", hi: "मुझे सुनाई नहीं दिया। मुझे दबाओ और थोड़ा ज़ोर से फिर बोलो।" });
      return null;
    }
    S.missed = 0;
    S.noisyRoom = !!r.noisy;
    if (P.isEcho(r.text) || (r.first && P.isEcho(r.first))) { // her own voice from the speakers
      if (!opts.quiet) P.say({ en: "Now it is your turn. Tap me and speak.", hi: "अब तुम्हारी बारी। मुझे दबाओ और बोलो।" }, { remember: false });
      return opts.raw ? { ok: true, text: "" } : null;
    }
    if (opts.raw) return r;
    if (opts.quiet && r.conf != null && r.conf < 0.45 && !r.first) return null; // noise while she waited
    await P.handleUtterance(r.text, { voice: true, quiet: !!opts.quiet });
    return r;
  } finally { S.busy = false; }
};
/** The child typed or tapped instead of speaking: close the mic that was waiting for them, then go on.
    (Left open, it recorded her next words and kept her next question from listening.) */
P.freeMic = async function () {
  if (!S.busy || !P.api.cancel_listen) return;
  P.api.cancel_listen();
  for (let i = 0; i < 30 && S.busy; i++) await new Promise((r) => setTimeout(r, 50));
};
P.openAsk = function (open) {
  const a = P.$("#ask"); a.classList.toggle("open", open);
  if (open) { const i = P.$("#askInput"); i.placeholder = P.L("typeOrTap"); i.focus(); }
};
async function sendAsk() { const i = P.$("#askInput"); const v = i.value.trim(); if (!v) return; i.value = ""; await P.freeMic(); P.handleUtterance(v); }

/* chips: quick things to say on every screen (screens can add their own) */
P.setChips = function (extra = []) {
  const base = [
    { icon: "🙋", label: { en: "Help me", hi: "मदद करो" }, cmd: "help" },
  ];
  const all = extra.concat(base);
  P.$("#chips").innerHTML = all.map((c, i) => `<button data-chip="${i}">${c.icon || ""} ${P.esc(P.tx(c.label))}</button>`).join("");
  P.$("#chips").querySelectorAll("button").forEach((b) => b.addEventListener("click", async () => {
    const c = all[+b.dataset.chip]; P.sound("tap"); await P.freeMic();
    if (c.cmd) P.runCommand(c.cmd); else if (c.say) P.handleUtterance(P.tx(c.say)); else if (c.fn) c.fn();
  }));
};

P.showSayList = function (silent) {
  const list = S.content.intents.intents.filter((i) => i.show);
  const ov = P.$("#overlay");
  ov.innerHTML = `<div class="overlay" id="ovl"><div class="sheet">
    <div class="row" style="justify-content:space-between"><h1>💬 ${S.lang === "hi" ? "तुम मुझसे ये बोल सकते हो" : "Things you can say to me"}</h1>
    <button class="btn ghost" id="ovClose">✖</button></div>
    <p class="lead">${S.lang === "hi" ? `नीचे गोल ${DIDI.hi} को दबाओ, फिर बोलो। जब मैं सवाल पूछती हूँ, तब सीधे बोल भी सकते हो।` : `First tap round ${DIDI.en} at the bottom, then speak.`}</p>
    <div class="saylist">${list.map((i) => `<div><span class="ic">${i.icon}</span><span><b>“${P.esc(i.label[S.lang])}”</b><small>${P.esc((S.lang === "hi" ? i.roman[0] || i.hi[0] : i.en[0]) || "")}</small></span></div>`).join("")}</div>
    <p class="lead" style="margin-top:18px">${S.lang === "hi" ? "तुम कोई सवाल भी पूछ सकते हो, जैसे: “फ़ाइल कैसे सेव करें?”" : "You can also ask a question, like: “How do I save a file?”"}</p></div></div>`;
  const close = () => (ov.innerHTML = "");
  P.$("#ovClose").onclick = close; P.$("#ovl").onclick = (e) => { if (e.target.id === "ovl") close(); };
  if (!silent) P.say({ en: "Here are things you can say to me. You can also ask me a question.", hi: "ये बातें तुम मुझसे बोल सकते हो। तुम मुझसे सवाल भी पूछ सकते हो।" });
};

/* ------------------------------------------------------------------ language and navigation */
P.setLang = function (l, speak, noRender) {
  S.lang = l; document.documentElement.lang = l;
  P.$("#lang-hi").setAttribute("aria-pressed", l === "hi");
  P.$("#lang-en").setAttribute("aria-pressed", l === "en");
  if (S.student && S.student.lang !== l) { S.student.lang = l; P.api.update_student(S.student.id, { lang: l }); }
  if (!noRender) P.render(false);
  if (speak && S.lastSay) P.say(S.lastSay);
};
P.screens = {};
/** Log the student out: their session ends, and every registered student is shown for the next child. */
P.endSession = function () {
  const name = S.student ? S.student.name : "";
  S.students = null; // fresh stars and days on the cards
  P.go("profiles", { bye: name });
};
const exitLabel = () => {
  const b = P.$("#exitToOrb"); if (!b) return;
  const lb = b.querySelector("[data-t]"), out = !!S.student;
  b.classList.toggle("hidden", !out && !(S.caps && S.caps.agent));
  b.firstChild.textContent = out ? "🚪 " : "↩️ ";
  if (lb) { lb.dataset.t = out ? "exitSession" : "smallDidi"; lb.textContent = P.L(lb.dataset.t); }
  b.title = P.tx(out ? { en: "Log out, so the next child can sign in", hi: "लॉग आउट करो, ताकि अगला बच्चा आ सके" } : { en: `Exit to the floating ${DIDI.en} window`, hi: `${DIDI.hi} की छोटी विंडो पर वापस जाएँ` });
};
P.go = function (screen, params) {
  if (S.busy) P.api.cancel_listen(); // stop waiting for an answer to the old screen
  P.stopTalking(); S.combo = 0; S.hook = null; S.expect = null; S.onMic = null; S.onDontKnow = null; S.pendingYes = S.pendingNo = null; S.screen = screen; S.params = params || {};
  if (S.stopHelp) { S.stopHelp(); S.stopHelp = null; }
  P.$("#you").textContent = ""; P.openAsk(false); P.$("#overlay").innerHTML = "";
  window.scrollTo(0, 0); P.render(true);
  setTimeout(exitLabel, 0); // after the screen has set (or cleared) the student
};
/** The school form, from anywhere: straight in on a new laptop; after the teacher PIN to change a school. */
P.openSchoolSetup = function () {
  if (S.screen === "schoolSetup") return;
  P.sound("tap");
  if (!S.caps.school_setup_done) P.go("schoolSetup", {});
  else P.go("teacher", { next: "schoolChange" });
};
/* A game's play area ([data-fit]) gets exactly the room between the text above it and the Didi bar, so no game is
   cut off on a small laptop. data-fit="340" is the least height it needs. */
P.fit = function () {
  document.querySelectorAll("#app [data-fit]").forEach((el) => {
    const stage = el.closest(".stage"), nav = P.$("#app > .nav"), box = el.getBoundingClientRect();
    const under = stage ? stage.getBoundingClientRect().bottom - box.bottom : 0; // what stands below it in the same card
    const room = innerHeight - P.$(".dock").offsetHeight - (box.top + scrollY) - under - (nav && getComputedStyle(nav).position !== "fixed" ? nav.offsetHeight + 16 : 0) - 12;
    const h = Math.round(Math.max(+el.dataset.fit || 200, Math.min(room, 480))) + "px";
    if (el.style.height !== h) el.style.height = h;
  });
};
P.render = function (announce) {
  S.page = (S.page || 0) + 1; // a new page or lesson step (P.isOver)
  document.body.classList.toggle("adult", S.screen === "schoolSetup"); // a form for grown-ups: no child helpers
  document.querySelectorAll("[data-t]").forEach((el) => (el.textContent = P.L(el.dataset.t)));
  const me = P.$("#me");
  if (S.student) { me.classList.remove("hidden"); me.innerHTML = `<span class="av">${P.esc(S.student.avatar)}</span><span>${P.esc(S.student.name)}</span>`; }
  else { me.classList.add("hidden"); P.$("#stats").classList.add("hidden"); }
  if (!mascot().className.includes("speaking") && !mascot().className.includes("listening")) P.setState("idle");
  P.setChips();
  if (P.drawRail) P.drawRail();
  const main = P.$("#app"); main.classList.remove("enter"); void main.offsetWidth; main.classList.add("enter");
  const fn = P.screens[S.screen]; if (fn) fn(announce, S.params);
  P.updateBar();
};
/* A newer version is downloaded: offer it where nobody is in the middle of a lesson. Otherwise it installs by itself
   when the app is closed or opened, so "later" loses nothing. */
P.updateBar = async function () {
  const fits = () => ["profiles", "home"].includes(S.screen) && !S.updateLater;
  const r = fits() && P.api && P.api.update_ready ? await Promise.resolve(P.api.update_ready()).catch(() => null) : null;
  const old = P.$("#updateBar");
  if (!r || !r.ready || !fits()) { if (old) old.remove(); return; }
  const L = (en, hi) => P.esc(S.lang === "hi" ? hi : en), bar = old || document.createElement("div");
  if (bar.dataset.busy) return;
  bar.id = "updateBar"; bar.setAttribute("role", "status");
  bar.innerHTML = `<span class="ut"><b>🔄 ${L("A new update is ready", "नया अपडेट तैयार है")}</b>
    <small>${L("The app will close and open again by itself in 1–2 minutes. Your work is safe.", "ऐप बंद होकर 1–2 मिनट में अपने आप फिर खुलेगा। तुम्हारा काम सुरक्षित रहेगा।")}</small></span>
    <button class="btn ghost" id="updLater">${L("Later", "बाद में")}</button><button class="btn" id="updNow">${L("Update now", "अभी अपडेट करो")}</button>`;
  if (!old) P.$("#app").before(bar);
  P.$("#updLater").onclick = () => { P.sound("tap"); S.updateLater = true; bar.remove(); };
  P.$("#updNow").onclick = async () => {
    P.sound("tap"); bar.dataset.busy = "1";
    bar.innerHTML = `<span class="ut"><b>⏳ ${L("Updating… please keep the laptop on", "अपडेट हो रहा है… लैपटॉप बंद मत करना")}</b></span>`;
    const x = await Promise.resolve(P.api.install_update()).catch(() => null);
    if (!x || !x.ok) { S.updateLater = true; bar.remove(); } // it installs at the next start instead
  };
};
setInterval(() => P.updateBar(), 5 * 60 * 1000); // the page may stay open for days
/* Lessons open one by one: a lesson opens when the one before it is done (a stage opens when the
   stage before it is finished). What a child already reached stays open, also when new lessons are
   added to earlier stages later, so an update never locks away a child's place. */
const isDone = (prog, id) => !!(prog[id] && prog[id].status === "done");
P.frontier = function () {
  const prog = S.progress || {}, all = P.allLessons();
  const firstUndone = all.findIndex((l) => !isDone(prog, l.id));
  let lastDone = -1;
  all.forEach((l, i) => { if (isDone(prog, l.id)) lastDone = i; });
  return Math.max(firstUndone < 0 ? all.length - 1 : firstUndone, Math.min(lastDone + 1, all.length - 1));
};
/* All stages and lessons are open for every child, while nextLessonId still guides them forward. */
P.lessonOpen = (id) => !!P.findLesson(id);
P.levelOpen = (lvId) => {
  const lv = P.findLevel(lvId);
  if (!lv) return false;
  if (lv.cls || lv.id === "L9" || !P.stageStats) return true;
  const { list } = P.stageStats();
  const idx = list.findIndex((x) => x.lv.id === lvId);
  if (idx <= 0) return true;
  if (list[idx].dn > 0 || list[idx].gDn > 0) return true;
  return list[idx - 1].complete;
};
P.nextLessonId = function () {
  // Keep moving forward: the first unfinished lesson after the furthest one done, else any unfinished one.
  const prog = S.progress || {}, all = P.allLessons();
  let lastDone = -1;
  all.forEach((l, i) => { if (isDone(prog, l.id)) lastDone = i; });
  const ahead = all.find((l, i) => i > lastDone && !isDone(prog, l.id));
  return (ahead || all.find((l) => !isDone(prog, l.id)) || all[0]).id;
};
/* A locked lesson or stage was asked for (tap, voice, link): say what to finish first. */
P.sayLocked = function (target) {
  const next = P.findLesson(P.nextLessonId());
  P.sound && P.sound("bad");
  return P.say({ en: `This one is still locked. First finish ${next.title.en}, then it opens.`,
                 hi: `यह अभी बंद है। पहले ${next.title.hi} पूरा करो, फिर यह खुलेगा।` });
};

/* ------------------------------------------------------------------ start */
P.start = async function () {
  P.api = await connectBridge();
  // The Didi bar's real height, kept up to date (window size, scaling, a two-line caption): the page leaves
  // exactly that much room at the bottom (app.css --dock-h), so nothing hides behind it on any laptop.
  const dockEl = document.querySelector(".dock");
  if (dockEl && "ResizeObserver" in window) {
    new ResizeObserver(() => { document.documentElement.style.setProperty("--dock-h", dockEl.offsetHeight + "px"); requestAnimationFrame(P.fit); }).observe(dockEl);
  }
  addEventListener("resize", P.fit);
  new MutationObserver(P.fit).observe(P.$("#app"), { childList: true, subtree: true });
  try {
    const [curriculum, intents, faq, safety] = await Promise.all(["content/curriculum.json", "content/intents.json", "content/faq.json", "content/safety.json"].map(loadJson));
    Object.assign(S.content, { curriculum, intents, faq, safety });
    S.content.chat = await loadJson("content/chat.json").catch(() => null); // everyday talk (optional)
    S.content.school = await loadJson("content/school.json").catch(() => null); // class 5-12 knowledge (optional)
  } catch (e) { document.body.innerHTML = `<h1 style="padding:40px">Pragati could not load its lessons (${P.esc(e.message)}).</h1>`; return; }
  await V.init({ api: () => P.api, caps: () => S.caps, cap: () => P.$("#cap"), rate: () => S.rate, state: (st) => P.setState(st), claim: () => P.api.voice_start && P.api.voice_start() });
  new MutationObserver(() => { window.PragyaMascot.fill(); stagger(document.body); }).observe(document.body, { childList: true, subtree: true });
  window.PragyaMascot.fill();
  buildIntents();
  S.qa = window.PragyaQA.build(S.content.faq);
  S.school = S.content.school ? window.PragyaQA.build(window.PragyaQA.foldKb(S.content.school)) : null;
  S.chat = S.content.chat && window.PragyaChat ? window.PragyaChat.build(S.content.chat) : null;
  S.caps = await P.api.boot();
  if (S.caps && S.caps.voice_prefs) {
    if (V.applyPrefs) V.applyPrefs(S.caps.voice_prefs);
    if (typeof S.caps.voice_prefs.rate === "number") S.rate = S.caps.voice_prefs.rate;
  }
  updateSpeedBtn();
  await P.loadSyllabus(); // computer studies for classes 5-12 (optional)
  if (P.$("#exitToOrb")) {
    // A student is in: "Exit session" logs them out and opens the page of all students, for the next child.
    // Nobody is in (that page): the same button makes Didi small again (the floating helper), when there is one.
    P.$("#exitToOrb").addEventListener("click", () => {
      P.stopTalking();
      if (S.student) return P.endSession();
      if (S.caps && S.caps.agent && P.api.exit_to_orb) P.api.exit_to_orb();
    });
    exitLabel();
  }
  let micHoldAt = 0;
  P.$("#mascot").addEventListener("pointerdown", () => {
    if (!S.busy && !mascot().classList.contains("speaking") && !V.isPaused()) {
      micHoldAt = Date.now();
      P.listen();
    }
  });
  P.$("#mascot").addEventListener("pointerup", () => {
    if (micHoldAt && Date.now() - micHoldAt > 450 && S.busy) {
      micHoldAt = 0;
      P.api.finish_listen ? P.api.finish_listen() : P.api.cancel_listen();
    }
  });
  P.$("#mascot").addEventListener("click", () => {
    if (micHoldAt && Date.now() - micHoldAt < 350) { micHoldAt = 0; return; }
    P.sound("tap");
    if (V.isPaused && V.isPaused()) return V.resume();
    if (mascot().classList.contains("speaking")) return P.stopTalking();
    P.listen();
  });
  P.$("#lang-hi").addEventListener("click", () => P.setLang("hi", true));
  P.$("#lang-en").addEventListener("click", () => P.setLang("en", true));
  // Pause / Resume voice
  const pauseBtn = P.$("#pauseBtn");
  const showPause = (paused, sp) => {
    if (!pauseBtn) return;
    pauseBtn.disabled = !sp && !paused;
    pauseBtn.textContent = paused ? "▶️" : "⏸️";
    pauseBtn.setAttribute("aria-pressed", !!paused);
    pauseBtn.title = P.tx(paused ? { en: "Paused: tap to resume", hi: "रुका है: चलाने के लिए दबाओ" } : { en: "Pause voice", hi: "आवाज़ रोकें" });
  };
  showPause(false, false);
  V.onPause && V.onPause(showPause);
  if (pauseBtn) pauseBtn.addEventListener("click", () => { P.sound("tap"); V.togglePause && V.togglePause(); });
  // Voice off / on: Didi then only shows her words (classroom, bus, quiet places). Shared with the floating Didi.
  const muteBtn = P.$("#muteBtn");
  const showMute = (m) => { muteBtn.textContent = m ? "🔇" : "🔊"; muteBtn.setAttribute("aria-pressed", m); muteBtn.title = P.tx(m ? { en: "Voice is off: tap to hear Didi", hi: "आवाज़ बंद है: सुनने के लिए दबाओ" } : { en: "Voice is on: tap to turn it off", hi: "आवाज़ चालू है: बंद करने के लिए दबाओ" }); };
  showMute(V.isMuted());
  V.onMute(showMute);
  muteBtn.addEventListener("click", () => {
    const m = !V.isMuted();
    V.setMuted(m);
    if (m) P.toast(P.tx({ en: "Voice off. Read Didi's words below.", hi: "आवाज़ बंद। दीदी की बातें नीचे पढ़ो।" }));
    else P.toast(P.tx({ en: "🔊 Voice on", hi: "🔊 आवाज़ चालू" })); // a spoken line here would replace her lesson words
  });
  document.querySelectorAll(".tool").forEach((b) => b.addEventListener("click", async () => { P.sound("tap"); await P.freeMic(); P.runCommand(b.dataset.cmd); }));
  P.$("#askSend").addEventListener("click", sendAsk);
  P.$("#askInput").addEventListener("keydown", (e) => { if (e.key === "Enter") sendAsk(); });
  // Installer / teacher shortcut: Ctrl+A (Cmd+A on a Mac) 5 times within 3 seconds opens the school form.
  // Children select-all by accident, but not five times in a row; changing a school also needs the PIN.
  let ctrlA = [];
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && (e.key === "a" || e.key === "A") && !e.repeat) {
      const t = Date.now();
      ctrlA = ctrlA.filter((x) => t - x < 3000).concat(t);
      if (ctrlA.length >= 5) { ctrlA = []; e.preventDefault(); P.openSchoolSetup(); return; }
    }
  }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") P.stopTalking();
    if (e.key === "F2") { e.preventDefault(); P.listen(); } // F2 = talk (teachers can tell students)
  });
  if (S.caps.wake_word) P.api.set_wake(true, S.lang);
  P.go("wake");
};
document.addEventListener("DOMContentLoaded", () => P.start());
