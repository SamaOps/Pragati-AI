// worker_blob_cache.js
// NavGurukul change: the page sends every file this worker needs once, on the
// "init" message (loaded from Cache Storage there). They are kept here so later
// messages need no blobs and nothing is downloaded again per sentence.
var receivedBlobs = {};
var objectUrls = {};
// A blob: URL per file, made once. Creating a new one for every sentence leaks it.
var objectUrlFor = async (url, blobs) => {
  if (!objectUrls[url]) {
    const blob = await getBlob(url, blobs);
    // A blob from Cache Storage has no type, and WebAssembly refuses to stream
    // a file that is not served as application/wasm.
    objectUrls[url] = URL.createObjectURL(url.endsWith(".wasm") ? blob.slice(0, blob.size, "application/wasm") : blob);
  }
  return objectUrls[url];
};
var getBlob = async (url, blobs) => new Promise((resolve) => {
  const cached = blobs[url] || receivedBlobs[url];
  if (cached)
    return resolve(cached);
  const id = new Date().getTime();
  let xContentLength;
  self.postMessage({ kind: "fetch", id, url });
  const xhr = new XMLHttpRequest;
  xhr.responseType = "blob";
  xhr.onprogress = (event) => self.postMessage({
    kind: "fetch",
    id,
    url,
    total: xContentLength ?? event.total,
    loaded: event.loaded
  });
  xhr.onreadystatechange = () => {
    if (xhr.readyState >= xhr.HEADERS_RECEIVED && xContentLength === undefined && xhr.getAllResponseHeaders().includes("x-content-length"))
      xContentLength = Number(xhr.getResponseHeader("x-content-length"));
    if (xhr.readyState === xhr.DONE) {
      self.postMessage({ kind: "fetch", id, url, blob: xhr.response });
      resolve(xhr.response);
    }
  };
  xhr.open("GET", url);
  xhr.send();
});

// piper_worker.js
var phonemizerWasm, phonemizerData;
async function phonemize(data, onnxruntimeBase, modelConfig) {
  const { input, speakerId, blobs, modelUrl, modelConfigUrl } = data;
  const piperPhonemizeJs = await objectUrlFor(data.piperPhonemizeJsUrl, blobs);
  // NavGurukul change: the phonemizer's program is compiled once and its 18 MB of word data read once, not for every sentence.
  phonemizerWasm ??= WebAssembly.compile(await (await getBlob(data.piperPhonemizeWasmUrl, blobs)).arrayBuffer());
  phonemizerData ??= (await getBlob(data.piperPhonemizeDataUrl, blobs)).arrayBuffer();
  const [compiledWasm, wordData] = await Promise.all([phonemizerWasm, phonemizerData]);
  // NavGurukul change: load the phonemizer script once, not for every sentence.
  if (typeof createPiperPhonemize === "undefined")
    importScripts(piperPhonemizeJs);
  const phonemeIds = await new Promise(async (resolve) => {
    const module = await createPiperPhonemize({
      print: (data2) => {
        resolve(JSON.parse(data2).phoneme_ids);
      },
      printErr: (message) => {
        self.postMessage({ kind: "stderr", message });
      },
      getPreloadedPackage: () => wordData,
      instantiateWasm: (imports, ready) => {
        WebAssembly.instantiate(compiledWasm, imports).then((instance) => ready(instance, compiledWasm));
        return {};
      }
    });
    module.callMain([
      "-l",
      modelConfig.espeak.voice,
      "--input",
      JSON.stringify([{ text: input }]),
      "--espeak_data",
      "/espeak-ng-data"
    ]);
  });
  return phonemeIds;
}
async function init(data, phonemizeOnly = false) {
  const { input, speakerId, blobs, modelUrl, modelConfigUrl, onnxruntimeUrl } = data;
  const modelConfigBlob = await getBlob(modelConfigUrl, blobs);
  const modelConfig = JSON.parse(await modelConfigBlob.text());
  const onnxruntimeBase = onnxruntimeUrl;
  const providedPhonemeIds = data.phonemeIds;
  const phonemeIds = providedPhonemeIds ?? await phonemize(data, onnxruntimeBase, modelConfig);
  const phonemeIdMap = Object.entries(modelConfig.phoneme_id_map);
  const idPhonemeMap = Object.fromEntries(phonemeIdMap.map(([k, v]) => [v[0], k]));
  const phonemes = phonemeIds.map((id) => idPhonemeMap[id]);
  if (phonemizeOnly) {
    self.postMessage({ kind: "output", input, phonemes, phonemeIds });
    self.postMessage({ kind: "complete" });
    return;
  }
  // NavGurukul change: load onnxruntime once, not for every sentence.
  if (typeof ort === "undefined") {
    importScripts(await objectUrlFor(`${onnxruntimeBase}ort.min.js`, blobs));
    // NavGurukul change: the page says how many threads (swaraVoice.js voiceThreads()).
    ort.env.wasm.numThreads = data.threads || 1;
    // onnxruntime 1.14 accepts a map from wasm file name to URL. The page sends
    // the one wasm this device will use (from Cache Storage); the others stay plain paths.
    const wasmPaths = {};
    for (const name of ["ort-wasm.wasm", "ort-wasm-simd.wasm", "ort-wasm-threaded.wasm", "ort-wasm-simd-threaded.wasm"]) {
      const url = `${onnxruntimeBase}${name}`;
      wasmPaths[name] = receivedBlobs[url] ? await objectUrlFor(url, blobs) : url;
    }
    ort.env.wasm.wasmPaths = wasmPaths;
  }
  const sampleRate = modelConfig.audio.sample_rate;
  const numChannels = 1;
  const noiseScale = modelConfig.inference.noise_scale;
  const lengthScale = modelConfig.inference.length_scale;
  const noiseW = modelConfig.inference.noise_w;
  // NavGurukul change: only touch the model file when no session exists yet.
  const session = cachedSession[modelUrl] ?? await createSession(modelUrl, blobs);
  if (Object.keys(cachedSession).length && !cachedSession[modelUrl])
    cachedSession = {};
  cachedSession[modelUrl] = session;
  const phonemeIds64 = BigInt64Array.from(phonemeIds, (id) => BigInt(id));
  const inputLengths64 = BigInt64Array.from([phonemeIds.length], (len) => BigInt(len));
  const feeds = {
    input: new ort.Tensor("int64", phonemeIds64, [1, phonemeIds.length]),
    input_lengths: new ort.Tensor("int64", inputLengths64, [1]),
    scales: new ort.Tensor("float32", new Float32Array([noiseScale, lengthScale, noiseW]), [3])
  };
  if (Object.keys(modelConfig.speaker_id_map).length)
    feeds.sid = new ort.Tensor("int64", BigInt64Array.from([speakerId], (id) => BigInt(id)), [1]);
  const {
    output: { data: pcm }
  } = await session.run(feeds);
  function PCM2WAV(buffer, sampleRate2, numChannels2) {
    const bufferLength = buffer.length;
    const headerLength = 44;
    const view = new DataView(new ArrayBuffer(bufferLength * numChannels2 * 2 + headerLength));
    view.setUint32(0, 1179011410, true);
    view.setUint32(4, view.buffer.byteLength - 8, true);
    view.setUint32(8, 1163280727, true);
    view.setUint32(12, 544501094, true);
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, numChannels2, true);
    view.setUint32(24, sampleRate2, true);
    view.setUint32(28, numChannels2 * 2 * sampleRate2, true);
    view.setUint16(32, numChannels2 * 2, true);
    view.setUint16(34, 16, true);
    view.setUint32(36, 1635017060, true);
    view.setUint32(40, 2 * bufferLength, true);
    let p = headerLength;
    for (let i = 0;i < bufferLength; i++) {
      const v = buffer[i];
      if (v >= 1)
        view.setInt16(p, 32767, true);
      else if (v <= -1)
        view.setInt16(p, -32768, true);
      else
        view.setInt16(p, v * 32768 | 0, true);
      p += 2;
    }
    const wavBuffer = view.buffer;
    const duration2 = bufferLength / (sampleRate2 * numChannels2);
    return { wavBuffer, duration: duration2 };
  }
  const result = PCM2WAV(pcm, sampleRate, numChannels);
  const file = new Blob([result.wavBuffer], { type: "audio/x-wav" });
  const duration = Math.floor(result.duration * 1000);
  self.postMessage({
    kind: "output",
    input,
    file,
    duration,
    phonemes,
    phonemeIds
  });
  self.postMessage({ kind: "complete" });
}
var cachedSession = {};
var createSession = async (modelUrl, blobs) => {
  const modelObjectUrl = URL.createObjectURL(await getBlob(modelUrl, blobs));
  try {
    return await ort.InferenceSession.create(modelObjectUrl);
  } finally {
    URL.revokeObjectURL(modelObjectUrl);
  }
};
self.addEventListener("message", async (event) => {
  try {
    const data = event.data;
    data.blobs = data.blobs || {};
    for (const [url, blob] of Object.entries(data.blobs || {}))
      if (blob instanceof Blob)
        receivedBlobs[url] = blob;
    if (data.kind === "init")
      await init(data);
    else if (data.kind === "generate")
      await init(data);
    else if (data.kind === "isAlive")
      isAlive(data.modelUrl);
    else if (data.kind === "phonemize")
      await init(data, true);
  } catch (err) {
    console.error("[Worker Error]:", err);
    self.postMessage({ kind: "stderr", message: `Worker Error: ${err.message}` });
  }
});
var isAlive = (modelUrl) => {
  self.postMessage({
    kind: "isAlive",
    isAlive: cachedSession[modelUrl] != null
  });
};
