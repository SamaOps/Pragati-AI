# Training Computer Didi's own voice

Today didi speaks with two different ready-made Piper voices: `hi_IN-priyamvada-medium` for Hindi and
`Indian_accent_1` for English. They are two different women, and Priyamvada sounds a little flat. The fix is
one voice of our own: one Indian woman reading didi's real lines in Hindi, Hinglish and Indian English.
The result is a normal Piper `.onnx` file, so the app plays it the same way, offline, on a 4 GB laptop.

## 1. Make the recording script

```bash
python tools/voice_dataset.py --max-minutes 150
```

This writes `voice-training/` (not committed):

| File | What it is |
|---|---|
| `script_hi.csv` | Hindi and Hinglish lines. `text` is what the reader sees; `voice_text` is what the voice model gets (English words respelled, from `ui/content/pronounce.json`). |
| `script_en.csv` | Indian English lines. |
| `coverage.txt` | Sentences, minutes, different words and letters covered. |
| `metadata.csv` | Empty. Add `id|voice_text` for each clip that was recorded well. |

The full script is about 4 hours (3,200 Hindi + 3,200 English sentences). `--max-minutes 150` picks
about 2.5 hours that still cover every different word. Re-run it after adding lessons or chat lines.

## 2. Record

- **One reader** for everything: a calm, warm woman with a natural North Indian Hindi accent, for example a
  teacher or a local radio voice. Pay her, and get written consent to use her voice in the app.
- Quiet room, a USB microphone 15 cm away, the same room and microphone every day.
- Read the way didi talks to a child: unhurried, smiling, a small pause at commas.
- Save each line as `voice-training/wavs/<id>.wav`, 22050 Hz, mono, 16-bit. Re-record any line with a
  mistake or noise; leave it out of `metadata.csv` if it can't be fixed.
- 2 to 3 hours of good clips is enough for fine-tuning. 1 hour already beats the current voice.

No voice actor yet? AI4Bharat Indic Parler-TTS can read the script in one consistent Indian voice
(`tools/prerender_audio.py --engine parler` shows how). It is a free model, about 2 GB, best run on a GPU or
Colab. The result is good but less natural than a real person. **Ask before downloading it.**

## 3. Fine-tune Piper (on a GPU or Colab, not on the laptops)

Start from the existing Hindi voice so training is short (about 1,000 to 2,000 steps):

```bash
pip install piper-tts piper-phonemize            # in the training machine's own environment
python -m piper_train.preprocess --language hi --input-dir voice-training \
    --output-dir train --dataset-format ljspeech --single-speaker --sample-rate 22050
python -m piper_train --dataset-dir train --accelerator gpu --devices 1 --batch-size 16 \
    --max_epochs 3000 --resume_from_checkpoint hi_IN-priyamvada-medium.ckpt \
    --checkpoint-epochs 50 --quality medium
python -m piper_train.export_onnx train/lightning_logs/version_0/checkpoints/last.ckpt didi-hi.onnx
cp train/config.json didi-hi.onnx.json
```

Use `--language hi` for the whole set: English lines are read by an Indian voice, which is what we want.

## 4. Check it before it reaches children

1. Listen to 30 lines it was **not** trained on (lessons added later, or chat replies with names).
2. Play them to 3 or 4 children and a teacher: can they follow every word? Does it sound like one person?
3. Size and speed: the `.onnx` must stay about 60 MB, and one sentence must take under 1 second on the
   oldest laptop.

## 5. Put it in the app

Copy `didi-hi.onnx` and `didi-hi.onnx.json` to `ui/swara-voice/models/` and point both Hindi and English at
it in `ui/swara-voice/swaraVoice.js`. Keep the old files for one release so it can be switched back.
Then re-run `tools/prerender_audio.py --engine piper` so the pre-recorded lines match the live voice.

## What is already done in the app (no training needed)

- English words inside Hindi lines are respelled for the voice (`pronounce.json`, 470+ words).
- Children's names typed in English (`Aman`, `Priya`) are written in Devanagari before the Hindi voice reads
  them (`pragya/translit.py`, same rules in `ui/js/voice.js`), so "शाबाश, Aman!" no longer sounds broken.
- Longer pauses after instructions and questions (`swaraVoice.js`), so a child can follow step by step.
