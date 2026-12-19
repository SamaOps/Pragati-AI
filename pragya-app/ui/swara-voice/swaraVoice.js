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
const HINDI_DO = /(ओ|ो|िए|िये|इए|इये|ें|ना)\s*[।.!]?\s*$/;
const ENGLISH_DO = /^(press|click|open|type|move|put|look|find|hold|drag|close|save|tap|say|try|write|choose|select|go|now press|now click|now type)\b/i;
function pauseAfter(sentence, language) {
  const s = String(sentence || '').trim();
  if (/\?\s*$/.test(s)) return SENTENCE_PAUSE_MS + 120; // a question: a little time to think
  const isDo = language === 'hi' ? HINDI_DO.test(s) : ENGLISH_DO.test(s);
  return isDo ? INSTRUCTION_PAUSE_MS : SENTENCE_PAUSE_MS;
}

// Worker start-up is allowed this long (model + phonemizer load) before we give up.
const WORKER_START_TIMEOUT_MS = 60000;

export function configureSwaraVoice({ basePath } = {}) {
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
  const voice = { worker, jobChain: Promise.resolve() };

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
    finishWaiting(new Error('Swara voice: worker failed to run. ' + (event.message || 'Check that piper_worker.js is reachable.')));
  };

  // Send one message and wait for its audio. Messages are sent one at a time.
  const sendAndWait = (message, timeoutMs) => new Promise((resolve, reject) => {
    const timer = setTimeout(
      () => finishWaiting(new Error('Swara voice: timed out waiting for the voice engine.')),
      timeoutMs,
    );
    waiting = { resolve, reject, timer };
    worker.postMessage(message);
  });

  // The init message also speaks a short warm-up word, so the model is loaded after it.
  await sendAndWait(
    buildWorkerMessage('init', language, VOICE_MODELS[language].warmupText, blobsByUrl),
    WORKER_START_TIMEOUT_MS,
  );

  // Turn text into a WAV blob. Jobs run one after another in the worker.
  voice.synthesize = (text, shouldSkip) => {
    const job = voice.jobChain.then(() => {
      if (shouldSkip()) return null; // speech was stopped, do not waste time
      return sendAndWait(buildWorkerMessage('generate', language, text, undefined), WORKER_START_TIMEOUT_MS);
    });
    voice.jobChain = job.catch(() => {}); // one failure must not block later jobs
    return job;
  };
  return voice;
}

// ---------- Splitting text ----------

function splitIntoSentences(text) {
  return (text.match(SENTENCE_PATTERN) || []).map((sentence) => sentence.trim()).filter(Boolean);
}

// ---------- Remembering short sentences ----------
// Didi says the same short lines again and again ("शाबाश!", "समझ आया?"). Their audio is kept (only short
// sentences, at most CACHE_MAX, oldest dropped first: a few MB), so the second time they play at once.
const CACHE_MAX = 80;
const CACHE_MAX_CHARS = 90;
const wavCache = new Map();

function synthesizeRemembered(voice, language, sentence, shouldSkip) {
  const key = language + '\u0001' + sentence;
  const hit = wavCache.get(key);
  if (hit) {
    wavCache.delete(key); wavCache.set(key, hit); // most recently used last
    return Promise.resolve(hit);
  }
  return voice.synthesize(sentence, shouldSkip).then((blob) => {
    if (blob && sentence.length <= CACHE_MAX_CHARS) {
      wavCache.set(key, blob);
      if (wavCache.size > CACHE_MAX) wavCache.delete(wavCache.keys().next().value);
    }
    return blob;
  });
}

// Make the audio of lines Didi will surely say, while she is quiet (each job is skipped if she starts talking).
export async function prewarm(texts, language) {
  checkLanguage(language);
  const voice = await getVoice(language);
  for (const text of texts || []) {
    for (const sentence of splitIntoSentences(String(text || ''))) {
      if (sentence.length > CACHE_MAX_CHARS || wavCache.has(language + '\u0001' + sentence)) continue;
      if (currentSpeech) return; // she started talking: stop warming, the child comes first
      await synthesizeRemembered(voice, language, sentence, () => currentSpeech !== null).catch(() => {});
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

function playWavBlob(wavBlob, speech, rate = 1.0) {
  return new Promise((resolve) => {
    const audioUrl = URL.createObjectURL(wavBlob);
    const audio = new Audio(audioUrl);
    audio.muted = isMuted;
    const safeRate = Math.max(0.75, Math.min(1.6, Number(rate) || 1.0));
    audio.playbackRate = safeRate;
    speech.audio = audio;
    const done = () => {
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
        // Browsers block sound until the user has clicked or tapped the page.
        speech.playError = new Error('Swara voice: the browser blocked audio. Call speak() after a click or tap. (' + error.message + ')');
        done();
      });
    };
    if (speech.paused) waitIfPaused(speech).then(startPlay);
    else startPlay();
  });
}

export async function speak(text, language, rate = 1.0) {
  checkLanguage(language);
  stopSpeaking();
  const sentences = splitIntoSentences(String(text || ''));
  if (sentences.length === 0) return;

  const speech = { stopped: false, paused: false, resumeResolvers: [], audio: null, finishCurrentSentence: null, playError: null };
  currentSpeech = speech;
  try {
    const voice = await getVoice(language);
    if (speech.stopped) return;
    // Synthesize lazily (current + 1 lookahead sentence), so fast navigation does not queue an entire
    // paragraph into the WASM worker and stall the next screen's speech.
    const synthAt = (idx) => {
      if (idx >= sentences.length) return null;
      const p = synthesizeRemembered(voice, language, sentences[idx], () => speech.stopped);
      p.catch(() => {});
      return p;
    };
    let nextPromise = synthAt(0);

    for (let i = 0; i < sentences.length; i++) {
      const currentPromise = nextPromise || synthAt(i);
      nextPromise = (i + 1 < sentences.length) ? synthAt(i + 1) : null;
      const wavBlob = await currentPromise;
      if (speech.stopped || !wavBlob) return;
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
  if (currentSpeech.audio && currentSpeech.audio.paused) {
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

export function isSpeaking() {
  return currentSpeech !== null;
}

// Optional: load the model before the first speak() so it answers quickly.
export async function preloadVoice(language) {
  await getVoice(language);
}
