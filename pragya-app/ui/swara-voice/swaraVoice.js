// swaraVoice.js
// Makes the "Swara" voice (Piper text-to-speech, running fully in the browser)
// speak Hindi and English. Plain ES module: no framework, no build step.
//
//   import { configureSwaraVoice, speak, stopSpeaking, isSpeaking, preloadVoice } from './swaraVoice.js';
//   await speak('नमस्ते, मैं स्वरा हूँ।', 'hi');

// Where the voice files are served from. Change it with configureSwaraVoice().
let voiceFilesBaseUrl = new URL('./swara-voice/', document.baseURI).href;

// Both languages use the same engine files; only the model differs.
const VOICE_MODELS = {
  en: { model: 'models/Indian_accent_1.onnx', config: 'models/Indian_accent_1.json', warmupText: 'Hello' },
  hi: { model: 'models/hi_IN-priyamvada-medium.onnx', config: 'models/hi_IN-priyamvada-medium.json', warmupText: 'नमस्ते' },
};

// Same sentence ends the chatbot uses: . ! ? । and a new line.
const SENTENCE_PATTERN = /[^.!?।\n]+[.!?।]*/g;
const SENTENCE_PAUSE_MS = 340;
// AI Didi speaks "one idea at a time, with a pause after each instruction":
// after a line that tells the child to do something, she waits longer so they can do it.
const INSTRUCTION_PAUSE_MS = 750;
const CLAUSE_PAUSE_MS = 130;
const HINDI_DO = /(ओ|ो|िए|िये|इए|इये|ें|ना)\s*[।.!]?\s*$/;
const ENGLISH_DO = /^(press|click|open|type|move|put|look|find|hold|drag|close|save|tap|say|try|write|choose|select|go|now press|now click|now type)\b/i;
function pauseAfter(sentence, language) {
  const s = String(sentence || '').trim();
  if (/[,;:]$/.test(s)) return CLAUSE_PAUSE_MS; // a long sentence said in two breaths
  if (/\?\s*$/.test(s)) return SENTENCE_PAUSE_MS + 120; // a question: a little time to think
  const isDo = language === 'hi' ? HINDI_DO.test(s) : ENGLISH_DO.test(s);
  return isDo ? INSTRUCTION_PAUSE_MS : SENTENCE_PAUSE_MS;
}

// Worker start-up is allowed this long (model + phonemizer load) before we give up.
const WORKER_START_TIMEOUT_MS = 60000;
// One sentence normally takes well under a second. The engine is given several times the slowest pace seen on
// this laptop; after that it is taken as dead (it can die when the laptop sleeps) and a new one is started.
const JOB_TIMEOUT_MIN_MS = 8000;
let slowestMsPerChar = 0; // 0: nothing measured yet
function jobTimeout(text) {
  if (!slowestMsPerChar) return WORKER_START_TIMEOUT_MS;
  return Math.min(WORKER_START_TIMEOUT_MS, Math.max(JOB_TIMEOUT_MIN_MS, 4000 + text.length * slowestMsPerChar * 4));
}

// Where finished sentences are kept between two starts of the app: { get(language, sentence) -> Blob | null, put(language, sentence, blob) }.
let soundStore = null;

export function configureSwaraVoice({ basePath, store } = {}) {
  if (store) soundStore = store;
  if (basePath) {
    const withSlash = basePath.endsWith('/') ? basePath : basePath + '/';
    voiceFilesBaseUrl = new URL(withSlash, document.baseURI).href;
  }
}

// ---------- Downloading files (once, then Cache Storage) ----------

// Same idea as the chatbot's getCachedBlobOnce: each file is read from the
// browser cache (or downloaded the very first time) once per page load.
const blobPromiseByUrl = new Map();

function getFileBlob(url) {
  if (!blobPromiseByUrl.has(url)) {
    const blobPromise = loadBlobFromCacheOrNetwork(url).catch((error) => {
      blobPromiseByUrl.delete(url); // a failed download may be tried again
      throw error;
    });
    blobPromiseByUrl.set(url, blobPromise);
  }
  return blobPromiseByUrl.get(url);
}

async function loadBlobFromCacheOrNetwork(url) {
  // Cache Storage only exists on https or localhost; without it we just download each time.
  const cache = self.caches ? await caches.open('piper-models') : null;
  const cachedResponse = cache ? await cache.match(url) : null;
  if (cachedResponse) return cachedResponse.blob();

  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`Swara voice: could not download ${url} (${response.status} ${response.statusText}). Check basePath.`);
  }
  const blob = await response.blob();
  if (cache) await cache.put(url, new Response(blob));
  return blob;
}

// ---------- One worker per language ----------

// The worker (piper_worker.js) turns text into a WAV file. It keeps the model in
// memory, so we keep one worker per language alive (at most two: en and hi).
const voiceByLanguage = new Map();

function fileUrl(relativePath) {
  return voiceFilesBaseUrl + relativePath;
}

function checkLanguage(language) {
  if (!VOICE_MODELS[language]) {
    throw new Error(`Swara voice: language must be 'en' or 'hi', got '${language}'.`);
  }
}

// Several threads make a sentence two to three times sooner. They need a cross-origin isolated page (main.py sends
// the two headers); without it the engine works on one. One thread per real core: more only get in each other's way.
let oneThreadOnly = false; // several threads did not start on this laptop
function voiceThreads() {
  if (oneThreadOnly || !self.crossOriginIsolated) return 1;
  return Math.max(1, Math.min(4, Math.floor((navigator.hardwareConcurrency || 2) / 2)));
}

// Messages the worker needs. Every url is absolute so it works from any page.
function buildWorkerMessage(kind, language, text, blobs) {
  const { model, config } = VOICE_MODELS[language];
  return {
    kind,
    input: text,
    modelUrl: fileUrl(model),
    modelConfigUrl: fileUrl(config),
    piperPhonemizeJsUrl: fileUrl('piper-wasm/piper_phonemize.js'),
    piperPhonemizeWasmUrl: fileUrl('piper-wasm/piper_phonemize.wasm'),
    piperPhonemizeDataUrl: fileUrl('piper-wasm/piper_phonemize.data'),
    onnxruntimeUrl: fileUrl('piper-wasm/dist/'),
    threads: voiceThreads(),
    blobs, // only the init message carries blobs; the worker keeps them
  };
}

async function loadAllFilesForLanguage(language) {
  const { model, config } = VOICE_MODELS[language];
  // onnxruntime uses the threaded wasm only on cross-origin isolated pages.
  const onnxWasmName = self.crossOriginIsolated ? 'ort-wasm-simd-threaded.wasm' : 'ort-wasm-simd.wasm';
  const urls = [
    fileUrl(model),
    fileUrl(config),
    fileUrl('piper-wasm/piper_phonemize.js'),
    fileUrl('piper-wasm/piper_phonemize.wasm'),
    fileUrl('piper-wasm/piper_phonemize.data'),
    fileUrl('piper-wasm/dist/ort.min.js'),
    fileUrl('piper-wasm/dist/' + onnxWasmName),
  ];
  const fileBlobs = await Promise.all(urls.map(getFileBlob));
  const blobsByUrl = {};
  urls.forEach((url, index) => { blobsByUrl[url] = fileBlobs[index]; });
  return blobsByUrl;
}

// Start (once) the worker for a language. Resolves to a "voice" object.
function getVoice(language) {
  checkLanguage(language);
  if (!voiceByLanguage.has(language)) {
    const voicePromise = startVoice(language).catch((error) => {
      if (voiceThreads() === 1) throw error;
      oneThreadOnly = true; // try the plain engine before giving up on her voice
      console.warn('Swara voice: several threads did not start, going on with one.', error);
      return startVoice(language);
    }).catch((error) => {
      voiceByLanguage.delete(language); // allow a retry
      throw error;
    });
    voiceByLanguage.set(language, voicePromise);
  }
  return voiceByLanguage.get(language);
}

async function startVoice(language) {
  const blobsByUrl = await loadAllFilesForLanguage(language);
  const worker = new Worker(fileUrl('piper-wasm/piper_worker.js'));

  // The worker answers each message with one 'output' (or an error), in order.
  // 'waiting' is the job we are waiting on right now.
  let waiting = null;
  const voice = { worker, jobChain: Promise.resolve(), dead: false };
  // A worker that did not answer in time is closed for good. If it were kept, its late answer would be taken
  // for the next sentence, and every line after that would be said with the wrong words.
  const retire = () => {
    voice.dead = true;
    voiceByLanguage.delete(language);
    worker.terminate();
  };

  const finishWaiting = (error, wavBlob) => {
    if (!waiting) return;
    const job = waiting;
    waiting = null;
    clearTimeout(job.timer);
    if (error) job.reject(error); else job.resolve(wavBlob);
  };

  worker.onmessage = (event) => {
    const message = event.data;
    if (message.kind === 'output') {
      finishWaiting(null, message.file);
    } else if (message.kind === 'stderr' && String(message.message).toLowerCase().includes('error')) {
      finishWaiting(new Error('Swara voice: ' + message.message));
    }
  };
  worker.onerror = (event) => {
    retire();
    finishWaiting(new Error('Swara voice: worker failed to run. ' + (event.message || 'Check that piper_worker.js is reachable.')));
  };

  // Send one message and wait for its audio. Messages are sent one at a time.
  const sendAndWait = (message, timeoutMs) => new Promise((resolve, reject) => {
    if (voice.dead) { reject(new Error('Swara voice: the voice engine was restarted.')); return; }
    const timer = setTimeout(() => {
      retire();
      finishWaiting(new Error('Swara voice: timed out waiting for the voice engine.'));
    }, timeoutMs);
    waiting = { resolve, reject, timer };
    worker.postMessage(message);
  });

  // The init message also speaks a short warm-up word, so the model is loaded after it.
  await sendAndWait(
    buildWorkerMessage('init', language, VOICE_MODELS[language].warmupText, blobsByUrl),
    slowestMsPerChar ? 20000 : voiceThreads() > 1 ? WORKER_START_TIMEOUT_MS / 2 : WORKER_START_TIMEOUT_MS, // started before on this laptop: it cannot need a minute
  );

  // Turn text into a WAV blob. Jobs run one after another in the worker.
  voice.synthesize = (text, shouldSkip) => {
    const job = voice.jobChain.then(() => {
      if (shouldSkip()) return null; // speech was stopped, do not waste time
      const startedAt = performance.now();
      return sendAndWait(buildWorkerMessage('generate', language, text, undefined), jobTimeout(text)).then((wav) => {
        const pace = (performance.now() - startedAt) / Math.max(12, text.length);
        slowestMsPerChar = Math.max(pace, slowestMsPerChar * 0.9);
        return wav;
      });
    });
    voice.jobChain = job.catch(() => {}); // one failure must not block later jobs
    return job;
  };
  return voice;
}

// ---------- Splitting text ----------

// A very long sentence is said in two or three breaths, cut at a comma: the first words come sooner.
const LONG_SENTENCE = 90;
function splitLong(sentence) {
  if (sentence.length <= LONG_SENTENCE) return [sentence];
  const out = [];
  for (const clause of sentence.split(/(?<=[,;:])\s+/)) {
    const last = out.length - 1;
    if (last >= 0 && (out[last].length < 30 || out[last].length + clause.length < 60)) out[last] += ' ' + clause;
    else out.push(clause);
  }
  if (out.length > 1 && out[out.length - 1].length < 15) { const tail = out.pop(); out[out.length - 1] += ' ' + tail; }
  return out;
}

/** The pieces she says one after another. A piece with no letter or number (a lone "।") has nothing to say. */
export function splitIntoSentences(text) {
  return (String(text || '').match(SENTENCE_PATTERN) || []).map((s) => s.trim())
    .filter((s) => /[\p{L}\p{N}]/u.test(s)).flatMap(splitLong);
}

// ---------- Remembering sentences ----------
// Audio is made ahead of time (prepare, prewarm) and Didi says the same short lines again and again ("शाबाश!"),
// so finished sentences are kept, oldest dropped first, up to CACHE_MAX_BYTES (about 5 minutes of speech).
const CACHE_MAX_BYTES = 14 * 1024 * 1024;
const wavCache = new Map();
const beingMade = new Map(); // the same sentence is never made twice at once
let cacheBytes = 0;
const cacheKey = (language, sentence) => language + '\u0001' + sentence;

function remember(key, blob) {
  if (wavCache.has(key)) return;
  wavCache.set(key, blob); cacheBytes += blob.size;
  for (const [oldKey, old] of wavCache) {
    if (cacheBytes <= CACHE_MAX_BYTES || oldKey === key) break;
    wavCache.delete(oldKey); cacheBytes -= old.size;
  }
}

// One sentence: from the laptop's store if she has said it before (then the engine need not even be loaded), else made now.
async function fetchOrSynthesize(language, sentence, shouldSkip) {
  const kept = soundStore ? await soundStore.get(language, sentence).catch(() => null) : null;
  if (kept) return kept;
  if (shouldSkip()) return null;
  const blob = await synthesizeSafely(language, sentence, shouldSkip);
  if (blob && soundStore) soundStore.put(language, sentence, blob).catch(() => {});
  return blob;
}

// Make one sentence. If the engine died, a new one is started and the sentence is tried once more.
async function synthesizeSafely(language, sentence, shouldSkip) {
  const voice = await getVoice(language);
  try {
    return await voice.synthesize(sentence, shouldSkip);
  } catch (error) {
    if (shouldSkip()) return null;
    const fresh = await getVoice(language);
    return fresh.synthesize(sentence, shouldSkip);
  }
}

async function synthesizeRemembered(language, sentence, shouldSkip) {
  const key = cacheKey(language, sentence);
  for (;;) {
    const hit = wavCache.get(key);
    if (hit) {
      wavCache.delete(key); wavCache.set(key, hit); // most recently used last
      return hit;
    }
    if (shouldSkip()) return null;
    const running = beingMade.get(key);
    if (!running) break;
    // Someone else is making it. If they gave up (their line was stopped), make it here.
    const blob = await running.catch(() => null);
    if (blob) return blob;
    if (beingMade.get(key) === running) beingMade.delete(key);
  }
  const job = fetchOrSynthesize(language, sentence, shouldSkip);
  beingMade.set(key, job);
  try {
    const blob = await job;
    if (blob) remember(key, blob);
    return blob;
  } finally {
    if (beingMade.get(key) === job) beingMade.delete(key);
  }
}

/** Make the audio of these parts ([[text, language], ...]) in the background, in this order, while she talks.
    A line that changes voice in the middle («Hello» in a Hindi line) then has no silence at the change.
    One piece at a time: two voices working at once would make the first word come later.
    isWanted() turns false when the line was stopped: what is not made yet is then skipped. */
export async function prepare(parts, isWanted) {
  for (const [text, language] of parts || []) {
    if (!VOICE_MODELS[language]) continue;
    for (const sentence of splitIntoSentences(text)) {
      if (!isWanted()) return;
      await synthesizeRemembered(language, sentence, () => !isWanted()).catch(() => {}); // speak() reports real trouble
    }
  }
}

// Make the audio of lines Didi will surely say, while she is quiet (each job is skipped if she starts talking).
export async function prewarm(texts, language) {
  checkLanguage(language);
  for (const text of texts || []) {
    for (const sentence of splitIntoSentences(text)) {
      if (currentSpeech) return; // she started talking: stop warming, the child comes first
      await synthesizeRemembered(language, sentence, () => currentSpeech !== null).catch(() => {});
    }
  }
}

// ---------- Playing ----------

// Only one thing is spoken at a time: a new speak() stops the previous one.
let currentSpeech = null;
let isMuted = false; // { stopped, paused, resumeResolvers, audio, finish }

function waitIfPaused(speech) {
  if (!speech || speech.stopped || !speech.paused) return Promise.resolve();
  return new Promise((resolve) => { speech.resumeResolvers.push(resolve); });
}

// Sound that has not moved for this long has lost its device (headphones out, laptop slept) or was paused by
// Windows. It is started again once; if it still does not move, she goes on with the next sentence.
const STALL_MS = 2500;

function playWavBlob(wavBlob, speech, rate = 1.0) {
  return new Promise((resolve) => {
    const audioUrl = URL.createObjectURL(wavBlob);
    const audio = new Audio(audioUrl);
    audio.muted = isMuted;
    const safeRate = Math.max(0.75, Math.min(1.6, Number(rate) || 1.0));
    audio.playbackRate = safeRate;
    speech.audio = audio;
    let watch = null, lastTime = -1, movedAt = Date.now(), revived = false, finished = false;
    const done = () => {
      if (finished) return;
      finished = true; clearInterval(watch);
      speech.sentenceDone = true;
      URL.revokeObjectURL(audioUrl);
      speech.audio = null;
      speech.finishCurrentSentence = null;
      resolve();
    };
    speech.finishCurrentSentence = done; // lets stopSpeaking() end the wait at once
    audio.onended = () => {
      // Do not advance if paused right at the end of a sentence; pause gate handles waiting.
      if (speech.paused && !speech.stopped) {
        waitIfPaused(speech).then(done);
      } else {
        done();
      }
    };
    audio.onerror = () => done();
    const startPlay = () => {
      if (speech.stopped) return done();
      audio.play().catch((error) => {
        // "Interrupted by pause()": the child paused just as the sound began. Resume plays it; it is not a failure.
        if (error.name === 'AbortError') return;
        // Browsers block sound until the user has clicked or tapped the page.
        speech.playError = new Error('Swara voice: the browser blocked audio. Call speak() after a click or tap. (' + error.message + ')');
        done();
      });
    };
    watch = setInterval(() => {
      const now = Date.now();
      if (speech.stopped) return done();
      if (speech.paused || audio.currentTime !== lastTime) { lastTime = audio.currentTime; movedAt = now; return; }
      if (audio.duration > 0 && audio.currentTime >= audio.duration - 0.05) { if (now - movedAt > 400) done(); return; }
      if (now - movedAt < STALL_MS) return;
      if (revived) { console.warn('Swara voice: the sound did not move, going on with the next sentence.'); audio.pause(); return done(); }
      revived = true; movedAt = now;
      audio.pause(); startPlay();
    }, 250);
    if (speech.paused) waitIfPaused(speech).then(startPlay);
    else startPlay();
  });
}

export async function speak(text, language, rate = 1.0) {
  checkLanguage(language);
  stopSpeaking();
  const sentences = splitIntoSentences(text);
  if (sentences.length === 0) return;

  const speech = { stopped: false, paused: false, resumeResolvers: [], audio: null, finishCurrentSentence: null, playError: null };
  currentSpeech = speech;
  try {
    // The sentence now and the next one. voice.js has usually asked for the whole line already (prepare);
    // whatever is not made yet when the child moves on is skipped, so the next screen never waits for it.
    const synthAt = (idx) => {
      if (idx >= sentences.length) return null;
      const p = synthesizeRemembered(language, sentences[idx], () => speech.stopped);
      p.catch(() => {});
      return p;
    };
    let nextPromise = synthAt(0);

    for (let i = 0; i < sentences.length; i++) {
      const currentPromise = nextPromise || synthAt(i);
      nextPromise = (i + 1 < sentences.length) ? synthAt(i + 1) : null;
      const wavBlob = await currentPromise;
      if (speech.stopped || !wavBlob) return;
      speech.index = i; speech.sentenceDone = false; speech.lengths = sentences.map((s) => s.length);
      await waitIfPaused(speech);
      if (speech.stopped) return;
      await playWavBlob(wavBlob, speech, rate);
      if (speech.playError) throw speech.playError;
      if (speech.stopped) return;
      await waitIfPaused(speech);
      if (speech.stopped) return;
      // A pause after each sentence (longer after an instruction): one idea at a time, time to do it.
      if (i < sentences.length - 1) {
        const basePause = pauseAfter(sentences[i], language);
        const scaledPause = Math.round(basePause / Math.max(0.8, Math.min(1.5, Number(rate) || 1.0)));
        await new Promise((resolve) => setTimeout(resolve, scaledPause));
      }
      if (speech.stopped) return;
    }
  } finally {
    if (currentSpeech === speech) currentSpeech = null;
  }
}

export function pauseSpeaking() {
  if (!currentSpeech || currentSpeech.stopped || currentSpeech.paused) return false;
  currentSpeech.paused = true;
  if (currentSpeech.audio && !currentSpeech.audio.paused) currentSpeech.audio.pause();
  return true;
}

export function resumeSpeaking() {
  if (!currentSpeech || currentSpeech.stopped || !currentSpeech.paused) return false;
  currentSpeech.paused = false;
  const resolvers = currentSpeech.resumeResolvers.splice(0);
  resolvers.forEach((fn) => { try { fn(); } catch (e) {} });
  if (currentSpeech.audio && currentSpeech.audio.paused && !currentSpeech.audio.ended) {
    currentSpeech.audio.play().catch(() => {});
  }
  return true;
}

export function setMuted(on) {
  isMuted = !!on;
  if (currentSpeech && currentSpeech.audio) currentSpeech.audio.muted = isMuted;
}

export function isPaused() {
  return !!(currentSpeech && currentSpeech.paused && !currentSpeech.stopped);
}

export function stopSpeaking() {
  if (!currentSpeech) return;
  currentSpeech.stopped = true;
  currentSpeech.paused = false;
  const resolvers = currentSpeech.resumeResolvers.splice(0);
  resolvers.forEach((fn) => { try { fn(); } catch (e) {} });
  if (currentSpeech.audio) currentSpeech.audio.pause();
  if (currentSpeech.finishCurrentSentence) currentSpeech.finishCurrentSentence();
  currentSpeech = null;
}

// Where she is in the text right now: sentence i of n, f (0..1) of it said. null while nothing has sounded yet.
export function progress() {
  const s = currentSpeech;
  if (!s || s.stopped || !s.lengths) return null;
  const a = s.audio;
  const f = s.sentenceDone ? 1 : a && a.duration > 0 && Number.isFinite(a.duration) ? Math.min(1, a.currentTime / a.duration) : 0;
  return { i: s.index, n: s.lengths.length, f, lengths: s.lengths };
}

export function isSpeaking() {
  return currentSpeech !== null;
}

// Optional: load the model before the first speak() so it answers quickly.
export async function preloadVoice(language) {
  await getVoice(language);
}
