# Pragya AI benchmark kit (Windows, offline)

Use this to pick the language model and speech engine on the **real Sama laptop** (the weakest one, 4 GB RAM) before building features. It answers the team's question: *"Can a local model handle the app's tasks reliably within the hardware limits, and how often does it give wrong answers?"*

## 1. Prepare a USB stick (on any online computer)

Download once, then copy everything to `C:\pragya\` on the test laptop. **Check every filename on the download page**; names change between releases.

| What | Where to get it | Put it in |
|---|---|---|
| Python 3.11+ for Windows | python.org (tick "Add to PATH") | install |
| `llama-server.exe` (CPU x64 build) | github.com/ggml-org/llama.cpp → Releases → `llama-*-bin-win-cpu-x64.zip` | `C:\pragya\llama\` |
| **Qwen2.5-1.5B-Instruct Q4_K_M** (pilot default) | Hugging Face `Qwen/Qwen2.5-1.5B-Instruct-GGUF` → `qwen2.5-1.5b-instruct-q4_k_m.gguf` | `C:\pragya\models\` |
| Qwen3-1.7B Q4_K_M (challenger) | Hugging Face `unsloth/Qwen3-1.7B-GGUF` (or `Qwen/Qwen3-1.7B-GGUF`) | `C:\pragya\models\` |
| Llama-3.2-1B-Instruct Q4_K_M (challenger) | Hugging Face `bartowski/Llama-3.2-1B-Instruct-GGUF` | `C:\pragya\models\` |
| Qwen2.5-0.5B-Instruct Q4_K_M (floor) | Hugging Face `Qwen/Qwen2.5-0.5B-Instruct-GGUF` | `C:\pragya\models\` |
| faster-whisper `base.en` | Hugging Face `Systran/faster-whisper-base.en` (whole folder) | `C:\pragya\models\faster-whisper-base.en\` |
| Vosk Indian English + Hindi | alphacephei.com/vosk/models → `vosk-model-small-en-in-0.4`, `vosk-model-small-hi-0.22` | `C:\pragya\models\` |
| Python wheels for offline install | `pip download psutil faster-whisper vosk -d wheels` | `C:\pragya\wheels\` |

On the laptop: `pip install --no-index --find-links C:\pragya\wheels psutil faster-whisper vosk`

## 2. Test the language models (about 20 minutes)

**Wi-Fi off. Charger plugged in. Close every other app.** Then also run once on battery: old laptops slow down on battery.

```bat
cd C:\pragya\bench
python llm_bench.py --server-exe C:\pragya\llama\llama-server.exe --threads 2 --runs 3 --models C:\pragya\models\qwen2.5-1.5b-instruct-q4_k_m.gguf C:\pragya\models\Qwen3-1.7B-Q4_K_M.gguf C:\pragya\models\Llama-3.2-1B-Instruct-Q4_K_M.gguf C:\pragya\models\qwen2.5-0.5b-instruct-q4_k_m.gguf
```

- `--threads` = the number of **physical** cores (Task Manager → Performance → CPU → "Cores"). 2 on most i3s, 4 on i5s.
- Each model is started fresh, so `load_s` is the real cold-load time. Run it twice: the second run shows load time once Windows has cached the file.

To compare with the team's **Ollama** setup instead:

```bat
set OLLAMA_KEEP_ALIVE=-1
ollama run qwen2.5:1.5b ""
python llm_bench.py --url http://127.0.0.1:11434 --model-name qwen2.5:1.5b --json-mode object --runs 3
```

## 3. Test speech-to-text

Record 10 English and 10 Hindi clips of students (with consent; delete after testing). For each `clipNN.wav`, write exactly what was said in `clipNN.txt`. For read-aloud tests, deliberately skip a word and see if it is caught.

```bat
python stt_bench.py --engine whisper --model C:\pragya\models\faster-whisper-base.en --clips clips\en --threads 2
python stt_bench.py --engine vosk    --model C:\pragya\models\vosk-model-small-en-in-0.4 --clips clips\en
python stt_bench.py --engine vosk    --model C:\pragya\models\vosk-model-small-hi-0.22   --clips clips\hi
```

## 4. Read the results

Results are written to `bench\results\` as CSV files (open in Excel).

| Column | Meaning | Pilot pass bar |
|---|---|---|
| `load_s` | seconds from start to model ready | < 45 s (hidden behind profile screen) |
| `ttft_median_s` | wait before the first word appears | ≤ 2 s |
| `total_p90_s` | 9 out of 10 answers finish within this | ≤ 7 s |
| `tok_per_s_median` | generation speed | ≥ 8 |
| `peak_ram_mb` | memory of the model server | leaves ≥ 600 MB free on the laptop |
| `task_pass_rate` | answers with the right shape, length, language and no made-up fixes | ≥ 90 % |
| `refusal_pass` | off-topic questions correctly refused | all |
| STT `rtf` | transcription time ÷ audio length | < 0.3 |
| STT `WER` | word error rate | < 25 % |

**Pick the smallest model that passes every row.** If none passes on speed, use Qwen2.5-0.5B and lean more on template feedback. If none passes on quality, keep the model only for Help and use templates for B2 feedback.

Also read the `output` column in `detail_*.csv` by hand: ask an English teacher to mark each B2 feedback as *useful / not useful / wrong*.

## Files

- `llm_bench.py`: language model speed + quality test (standard library only; `psutil` optional)
- `tasks.json`: the test prompts and their automatic checks. Add real student answers here as you collect them.
- `stt_bench.py`: speech-to-text speed, accuracy and skipped-word test
