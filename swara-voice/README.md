# swara-voice

The Swara voice (Piper text-to-speech) in a small package, with no framework.
It speaks Hindi and English fully inside the browser. No server and no API key.

## What is inside

| Path | What | Size |
|---|---|---|
| `swaraVoice.js` | the module you import | small |
| `voice-files/models/` | English model `Indian_accent_1` and Hindi model `hi_IN-priyamvada-medium` (.onnx + .json) | 2 x 63 MB |
| `voice-files/piper-wasm/` | `piper_worker.js`, phonemizer (.js .wasm .data) | 19 MB |
| `voice-files/piper-wasm/dist/` | onnxruntime-web 1.14 (`ort.min.js` + three `ort-wasm*.wasm`) | 30 MB |
| `demo.html` | try it out | small |

Total about 168 MB on disk.

## Use it in another project

1. Copy `swaraVoice.js` next to your own scripts, and copy the `voice-files` folder to
   your static files (for example rename it `swara-voice` and put it in `public/`).
2. Tell the module where the files are, then speak:

```js
import { configureSwaraVoice, speak, stopSpeaking, isSpeaking, preloadVoice } from './swaraVoice.js';

configureSwaraVoice({ basePath: '/swara-voice/' }); // default is './swara-voice/'

await preloadVoice('hi');                 // optional: load early so the first sentence is quick
await speak('नमस्ते, आप कैसे हैं?', 'hi'); // resolves when speaking is finished
await speak('Hello, how are you?', 'en');
stopSpeaking();                           // stops at once, speak() resolves
isSpeaking();                             // true or false
```

`speak(text, language)` takes `'en'` or `'hi'`. Long text is split at `. ! ? । ` and new lines
and played in order. A new `speak()` stops the one before. If something fails (files not
found, audio blocked), `speak()` rejects with a clear message.
Call `speak()` after a click or tap, because browsers block sound before that.

Things to watch out for when you copy:
- Serve `.wasm` files as `application/wasm` (most static servers already do).
- If your `.gitignore` has a `dist` rule, it will hide `piper-wasm/dist`. Add an exception.
- Keep the folder out of a service worker precache. It is large, and the module already
  stores the files in Cache Storage (`piper-models`) by itself.
- Voice files must come from the same origin as the page (or have CORS headers).

## Run the demo

In this folder:

```
python3 -m http.server 8000
```

(or `npx serve`) and open http://localhost:8000/demo.html. It must be http://localhost or
https, not a `file://` page.

## Browser support

Needs WebAssembly, Web Workers and Cache Storage, so any current Chrome, Edge, Firefox or Safari
works, on phone too. The first use downloads about 63 MB for each language plus about 48 MB of
shared files. After that it comes from the browser cache. Loading the model takes a few seconds.

## Licences

Piper, its phonemizer (espeak-ng based) and onnxruntime-web keep their own licences.
The two voice models have their own model cards and terms. Please check the model cards
for `Indian_accent_1` and `hi_IN-priyamvada-medium` before using the voice commercially.
