/* Plays "Next is tapped while she is still asking" through the real functions of ui/js/core.js, with a pretend voice
   and microphone. Prints one JSON line for tests/test_conversation_turns.py. Usage: node next_turns.mjs path/to/core.js */
import fs from "node:fs";
const src = fs.readFileSync(process.argv[2], "utf8").replace(/\r/g, "");
const part = (start) => { const i = src.indexOf(start), j = src.indexOf("\n};", i); if (i < 0) throw new Error("not found: " + start); return src.slice(i, j + 3); };
const line = (start) => { const i = src.indexOf(start); if (i < 0) throw new Error("not found: " + start); return src.slice(i, src.indexOf("\n", i)); };
const nap = (ms) => new Promise((r) => setTimeout(r, ms));
function world() {
  const log = [], P = {}, S = { lang: "hi", caps: { stt: { available: true } }, page: 1 };
  let speaking = false, cut = null; const cls = new Set();
  const mascot = () => ({ classList: { contains: (c) => cls.has(c) } });
  P.setState = (s) => { cls.clear(); cls.add(s); };
  const V = { isSpeaking: () => speaking, isMuted: () => false, isPaused: () => false,
    stop() { if (cut) { const c = cut; cut = null; speaking = false; c(false); } },
    say(t) { V.stop(); log.push("say " + t); speaking = true; P.setState("speaking"); return new Promise((r) => { const mine = cut = (ok) => { clearTimeout(tm); log.push((ok ? "said " : "cut ") + t); r(ok); };
      const tm = setTimeout(() => { if (cut === mine) { cut = null; speaking = false; P.setState("idle"); mine(true); } }, 80); }); } };
  Object.assign(P, { tx: (m) => (typeof m === "string" ? m : m.hi), $: () => ({ textContent: "" }), sound() {}, screenWords: () => [], stopTalking() { V.stop(); }, YESNO: [], explainAgain() {},
    api: { listen: async () => { log.push("mic"); return { ok: true, cancelled: true }; }, cancel_listen() {} } });
  new Function("P", "S", "V", "mascot", [part("P.say = function"), line("P.isOver = "), part("P.checkUnderstood = async"), part("P.converse = function"), part("P.listen = async")].join("\n"))(P, S, V, mascot);
  return { P, S, V, log, next(t) { P.stopTalking(); S.page++; S.pendingYes = null; if (t) P.say(t); } };
}
const out = {};
async function play(name, f) { const w = world(); await f(w); out[name] = { log: w.log, yes: !!w.S.pendingYes }; }
await play("stays", async (w) => { await w.P.checkUnderstood(() => {}, true); });
await play("next_while_asking", async (w) => { w.P.checkUnderstood(() => {}, true); await nap(20); w.next("नया"); await nap(500); });
await play("next_before_new_words", async (w) => { w.P.checkUnderstood(() => {}, true); await nap(20); w.next(); await nap(60); w.P.say("नया"); await nap(500); });
await play("next_after_mic_tap", async (w) => { w.P.say("पुराना"); await nap(20); w.P.listen(); await nap(50); w.next("नया"); await nap(500); });
await play("other_line_on_same_page", async (w) => { w.P.say("सवाल?").then(() => w.P.converse(7)); await nap(20); w.P.say("जवाब"); await nap(300); });
console.log(JSON.stringify(out));
