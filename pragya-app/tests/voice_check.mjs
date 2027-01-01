// Runs ui/swara-voice/swaraVoice.js with a pretend engine and pretend sound, to prove Didi never gets stuck.
// Started by tests/test_voice_stuck.py. Time runs 20 times faster than real, so the whole check takes seconds.
import { readFileSync } from "node:fs";
const SPEED = 20, realTimeout = globalThis.setTimeout, realInterval = globalThis.setInterval;
const realNow = Date.now.bind(Date), t0 = realNow();
const now = () => (realNow() - t0) * SPEED;
globalThis.setTimeout = (f, ms, ...a) => realTimeout(f, (ms || 0) / SPEED, ...a);
globalThis.setInterval = (f, ms, ...a) => realInterval(f, ms / SPEED, ...a);
Date.now = () => 1e12 + now();
performance.now = now;
globalThis.document = { baseURI: "http://x/" };
globalThis.self = globalThis;
globalThis.fetch = async () => ({ ok: true, blob: async () => new Blob(["x"]) });
URL.createObjectURL = (b) => b; URL.revokeObjectURL = () => {};
console.warn = () => {};

const E = { dieNext: false, workers: 0, made: [], played: [], sound: "ok" };
globalThis.Worker = class {
  constructor() { E.workers++; }
  terminate() { this.gone = true; }
  postMessage(m) {
    if (this.stopped) return;
    if (m.kind === "generate" && E.dieNext) { E.dieNext = false; this.stopped = true; return; }
    setTimeout(() => {
      if (this.gone) return;
      if (m.kind === "generate") E.made.push(m.input);
      this.onmessage({ data: { kind: "output", file: { size: 1000, words: m.input } } });
    }, 100 + m.input.length * 10);
  }
};
globalThis.Audio = class {
  constructor(blob) { this.words = blob.words; this.duration = blob.words.length * 0.06; this.currentTime = 0; this.paused = true; this.ended = false; }
  play() {
    this.paused = false;
    if (E.sound === "lost") return Promise.resolve();
    if (E.sound === "lost once") { E.sound = "ok"; return Promise.resolve(); }
    return new Promise((ok, no) => {
      this.reject = no;
      setTimeout(() => {
        if (this.paused) return;
        this.reject = null; ok();
        if (!this.currentTime) E.played.push([this.words, now()]);
        clearInterval(this.iv);
        this.iv = setInterval(() => {
          this.currentTime = Math.min(this.duration, this.currentTime + 0.1);
          if (this.currentTime >= this.duration) { clearInterval(this.iv); this.ended = this.paused = true; this.onended(); }
        }, 100);
      }, 20);
    });
  }
  pause() {
    this.paused = true; clearInterval(this.iv);
    if (this.reject) { const no = this.reject; this.reject = null; no(Object.assign(new Error("interrupted by pause()"), { name: "AbortError" })); }
  }
};
const src = readFileSync(new URL("../ui/swara-voice/swaraVoice.js", import.meta.url), "utf8");
const V = await import("data:text/javascript;base64," + Buffer.from(src).toString("base64"));
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const out = {};
const timed = async (p, limit) => { const s = now(); const r = await Promise.race([p.then(() => "ended", (e) => "error " + e.message), wait(limit).then(() => "STUCK")]); return { r, ms: Math.round(now() - s) }; };
const words = () => E.played.map((x) => x[0]);

await V.speak("नमस्ते।", "hi");
E.played = []; E.dieNext = true;
out.engineDied = await timed(V.speak("पहली लाइन। दूसरी लाइन।", "hi"), 60000); out.engineDied.words = words();
E.played = []; E.sound = "lost once";
out.soundBack = await timed(V.speak("तीसरी लाइन।", "hi"), 30000); out.soundBack.words = words();
E.sound = "lost";
out.soundLost = await timed(V.speak("चौथी लाइन।", "hi"), 30000); E.sound = "ok";
// paused at the very moment the sound begins, then resumed
E.played = [];
await V.prewarm(["पाँचवीं लाइन।"], "hi");
const p = V.speak("पाँचवीं लाइन।", "hi");
while (!V.isSpeaking() || !V.pauseSpeaking()) await wait(1);
await wait(6000); out.playedWhilePaused = words().length;
V.resumeSpeaking(); out.resumed = await timed(p, 30000); out.resumed.words = words();
// the pieces of a line are ready before she needs them, and a stopped line is not made any more
E.made = []; let wanted = true;
V.prepare([["एक दो तीन।", "hi"], ["Good morning", "en"]], () => wanted); await wait(4000);
const made = E.made.length; await V.speak("एक दो तीन।", "hi"); await V.speak("Good morning", "en");
out.prepared = [made, E.made.length];
E.made = []; V.prepare([["चार पाँच छह।", "hi"], ["सात आठ नौ।", "hi"], ["दस।", "hi"]], () => wanted); await wait(20); wanted = false;
await V.speak("सात आठ नौ।", "hi"); out.afterStop = E.made;
out.split = V.splitIntoSentences("पहली बात, " + "बहुत लंबा वाक्य ".repeat(5) + ", और फिर दूसरी बात यहाँ आती है। । छोटा।").map((x) => x.length);
process.stdout.write(JSON.stringify(out)); process.exit(0);
