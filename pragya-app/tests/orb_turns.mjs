/* Plays short conversations through the real ui/js/orb.js, with a pretend page, voice and microphone.
   Prints one JSON line; tests/test_conversation_turns.py checks it. Usage: node orb_turns.mjs path/to/orb.js */
import fs from "node:fs";
import vm from "node:vm";
const code = fs.readFileSync(process.argv[2], "utf8").replace(/const THINK_MS = \d+/, "const THINK_MS = 400");
const nap = (ms) => new Promise((r) => setTimeout(r, ms));

function page() {
  const els = {}, winOn = {}, docOn = {}, log = [];
  const cls = () => { const s = new Set(); return { add: (...a) => a.forEach((x) => s.add(x)), remove: (...a) => a.forEach((x) => s.delete(x)), contains: (x) => s.has(x),
    toggle: (x, on) => ((on === undefined ? !s.has(x) : on) ? s.add(x) : s.delete(x)) }; };
  const el = () => { const on = {}; return { on, children: [], dataset: {}, style: {}, classList: cls(), value: "", textContent: "", innerHTML: "", setAttribute() {}, focus() {}, remove() {},
    addEventListener: (e, f) => (on[e] = f), querySelector: () => el(), querySelectorAll: () => [], removeChild() { this.children.shift(); },
    appendChild(c) { this.children.push(c); this.lastElementChild = c; if (c.className && this === els["#feed"] && c.dataset.raw) log.push(c.className.split(" ")[1] + ":" + c.dataset.raw); return c; } }; };
  const $ = (s) => (s === "#typingMsg" ? null : (els[s] = els[s] || el()));
  let speaking = false, cut = null, state = () => {}, hear = null;
  const V = { init: async (o) => { state = o.state; }, isSpeaking: () => speaking, isMuted: () => false, onMute() {}, prewarm: async () => {},
    stop() { if (cut) { const c = cut; cut = null; speaking = false; state("idle"); c(false); } },
    say(t) { V.stop(); log.push("voice:" + t); speaking = true; state("speaking"); return new Promise((r) => { const mine = (ok) => { clearTimeout(tm); r(ok); }; cut = mine;
      const tm = setTimeout(() => { if (cut === mine) { cut = null; speaking = false; state("idle"); r(true); } }, 60); }); } };
  const api = { boot: async () => ({ lang: "hi", stt: { available: true } }), resize() {}, button: async (b) => b, send_text: async (t) => { log.push("sent:" + t); },
    listen: () => { log.push("mic on"); setTimeout(() => Orb.opened(), 5); return new Promise((r) => (hear = r)); },
    finish_listen() {}, cancel_listen: () => { log.push("mic off"); if (hear) { const h = hear; hear = null; h({ ok: false, cancelled: true }); } } };
  const document = { body: el(), documentElement: el(), activeElement: null, hasFocus: () => true, querySelector: $, querySelectorAll: () => [], createElement: el, addEventListener: (e, f) => (docOn[e] = f) };
  const win = { pywebview: { api }, PragyaVoice: V, PragyaMascot: { fill() {}, mood() {} }, addEventListener: (e, f) => (winOn[e] = f) };
  const DIDI = { en: "Didi", hi: "दीदी", json: (r) => r.json() };
  const ctx = vm.createContext({ window: win, document, DIDI, fetch: async () => { throw new Error("offline"); }, setTimeout, clearTimeout, setInterval, clearInterval, console, Promise, Date });
  vm.runInContext(code, ctx);
  const Orb = win.Orb;
  return { log, Orb, start: async () => { docOn.DOMContentLoaded(); await nap(60); },
    write(t) { $("#askIn").value = t; if ($("#askIn").on.input) $("#askIn").on.input(); },
    send(t) { $("#askIn").value = t; $("#ask").on.submit({ preventDefault() {} }); },
    heard: (r) => { const h = hear; hear = null; h(r); }, status: () => $("#status").textContent, cls: (c) => document.body.classList.contains(c) };
}
const out = {};
async function play(name, f) { const p = page(); await p.start(); await f(p); out[name] = { log: p.log.slice(), busy: ["listening", "thinking", "speaking"].filter(p.cls) }; }
const ASK = { hi: "किस क्लास में हो?" }, NEXT = { hi: "वाह! क्या पसंद है?" };

await play("typed", async (p) => { p.Orb.say(ASK, "hi"); await nap(650); p.send("7"); await nap(20); p.Orb.say(NEXT, "hi"); await nap(700); });
await play("writing", async (p) => { p.Orb.say(ASK, "hi"); await nap(650); p.write("7"); await nap(20); });
await play("early", async (p) => { p.Orb.say(ASK, "hi"); await nap(20); p.send("7"); await nap(600); });
await play("late", async (p) => { p.Orb.say(ASK, "hi"); await nap(650); p.Orb.say(NEXT, "hi"); await nap(20); p.heard({ ok: true, text: "" }); await nap(150); });
await play("spoken", async (p) => { p.Orb.say(ASK, "hi"); await nap(650); p.Orb.said("7"); p.heard({ ok: true, text: "7", told: true }); p.Orb.say(NEXT, "hi"); await nap(700); });
await play("no_answer", async (p) => { p.send("7"); await nap(600); });
await play("answered", async (p) => { p.send("7"); await nap(20); p.Orb.say({ hi: "ठीक है।" }, "hi"); await nap(700); });
console.log(JSON.stringify(out));
process.exit(0);
