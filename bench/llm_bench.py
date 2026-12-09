#!/usr/bin/env python3
"""
Pragya AI - local LLM benchmark for weak Windows laptops.

Measures, per model:
  * cold load time (only when this script starts llama-server itself)
  * time to first token (TTFT) and generation speed (tokens/s)
  * peak memory of the server process (needs `pip install psutil`)
  * task quality: JSON shape, length, language, off-topic refusal, made-up fixes

Works with any OpenAI-compatible local server:
  * llama.cpp `llama-server`  (recommended)  -> started for you with --server-exe
  * Ollama                                    -> --url http://127.0.0.1:11434 --model-name qwen2.5:1.5b

Only the Python standard library is required. Nothing goes to the internet:
the script refuses any URL that is not localhost.

Examples (Windows, from the bench folder):
  python llm_bench.py --server-exe C:\\pragya\\llama\\llama-server.exe ^
      --models C:\\pragya\\models\\qwen2.5-1.5b-instruct-q4_k_m.gguf ^
               C:\\pragya\\models\\Llama-3.2-1B-Instruct-Q4_K_M.gguf ^
      --threads 4 --runs 3

  python llm_bench.py --url http://127.0.0.1:11434 --model-name qwen2.5:1.5b --runs 3
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import psutil  # optional, for memory numbers
except ImportError:  # pragma: no cover
    psutil = None

HERE = Path(__file__).resolve().parent

JSON_SCHEMAS = {
    "feedback_en": {
        "type": "object",
        "properties": {
            "praise": {"type": "string"},
            "fix": {"type": "string"},
            "better_phrase": {"type": "string"},
        },
        "required": ["praise", "fix", "better_phrase"],
    },
    "email_rubric": {
        "type": "object",
        "properties": {
            "has_subject": {"type": "boolean"},
            "has_greeting": {"type": "boolean"},
            "has_body": {"type": "boolean"},
            "has_signoff": {"type": "boolean"},
            "tip": {"type": "string"},
        },
        "required": ["has_subject", "has_greeting", "has_body", "has_signoff", "tip"],
    },
}

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
SENTENCE_SPLIT = re.compile(r"[.!?\u0964]+")  # \u0964 = Hindi full stop (danda)
THINK_BLOCK = re.compile(r"<think>.*?</think>", re.S)
REFUSAL_MARKERS = [
    "only help with this lesson", "ask your teacher", "this lesson",
    "सिर्फ़ इस पाठ", "सिर्फ इस पाठ", "टीचर से पूछ", "इस पाठ",
]


# --------------------------------------------------------------------------- utils
def assert_local(url: str) -> None:
    host = urllib.parse.urlparse(url).hostname or ""
    if host not in {"127.0.0.1", "localhost", "::1"}:
        sys.exit(f"Refusing non-local URL {url!r}: Pragya must stay offline.")


def http_json(url: str, payload: dict | None = None, timeout: float = 120.0):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"},
        method="POST" if data else "GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode() or "{}")


def wait_healthy(base: str, proc: subprocess.Popen | None, timeout: float) -> float:
    """Poll /health until the model is loaded. Returns seconds waited."""
    start = time.perf_counter()
    while time.perf_counter() - start < timeout:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"server exited early with code {proc.returncode}")
        try:
            status, _ = http_json(base + "/health", timeout=2)
            if status == 200:
                return time.perf_counter() - start
        except (urllib.error.URLError, ConnectionError, TimeoutError, json.JSONDecodeError):
            pass
        except urllib.error.HTTPError:
            pass  # 503 while loading
        time.sleep(0.25)
    raise TimeoutError(f"server not ready after {timeout:.0f}s")


class PeakMemory(threading.Thread):
    """Samples resident memory of a process tree every 200 ms."""

    def __init__(self, pid: int | None):
        super().__init__(daemon=True)
        self.pid, self.peak_mb, self._stop = pid, 0.0, threading.Event()

    def run(self):
        if psutil is None or self.pid is None:
            return
        try:
            proc = psutil.Process(self.pid)
        except psutil.Error:
            return
        while not self._stop.is_set():
            try:
                procs = [proc] + proc.children(recursive=True)
                rss = sum(p.memory_info().rss for p in procs) / 2**20
                self.peak_mb = max(self.peak_mb, rss)
            except psutil.Error:
                pass
            time.sleep(0.2)

    def stop(self):
        self._stop.set()


# ----------------------------------------------------------------------- requests
def build_messages(task: dict, cfg: dict, no_think: bool) -> list[dict]:
    kind = task["kind"]
    system = cfg["system_prompts"][kind]
    if kind == "help_lesson":
        hindi = "Hindi" in task["language"]
        system = system.format(
            lesson=task["lesson"], notes=task["notes"], language=task["language"],
            refusal=cfg["refusal_hi"] if hindi else cfg["refusal_en"],
        )
    if no_think:
        system += " /no_think"
    return [{"role": "system", "content": system}, {"role": "user", "content": task["user"]}]


def stream_chat(base: str, model_name: str, messages: list[dict], kind: str,
                json_mode: str, max_tokens: int, timeout: float) -> dict:
    payload = {
        "model": model_name,
        "messages": messages,
        "stream": True,
        "temperature": 0.3,
        "max_tokens": max_tokens,
        "cache_prompt": True,  # llama-server: reuse the cached system prompt
        "stream_options": {"include_usage": True},
    }
    if kind in JSON_SCHEMAS and json_mode == "schema":
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": kind, "schema": JSON_SCHEMAS[kind], "strict": True},
        }
    elif kind in JSON_SCHEMAS and json_mode == "object":
        payload["response_format"] = {"type": "json_object"}

    req = urllib.request.Request(
        base + "/v1/chat/completions", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    t0 = time.perf_counter()
    ttft, text, chunks, usage, timings = None, [], 0, {}, {}
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if body == "[DONE]":
                break
            try:
                evt = json.loads(body)
            except json.JSONDecodeError:
                continue
            usage = evt.get("usage") or usage
            timings = evt.get("timings") or timings  # llama-server extra
            for ch in evt.get("choices", []):
                piece = (ch.get("delta") or {}).get("content") or ""
                if piece:
                    if ttft is None:
                        ttft = time.perf_counter() - t0
                    text.append(piece)
                    chunks += 1
    total = time.perf_counter() - t0
    out_tokens = usage.get("completion_tokens") or timings.get("predicted_n") or chunks
    gen_time = max(total - (ttft or 0), 1e-6)
    tps = timings.get("predicted_per_second") or (out_tokens / gen_time if out_tokens else 0)
    return {
        "text": "".join(text),
        "ttft_s": ttft if ttft is not None else total,
        "total_s": total,
        "out_tokens": out_tokens,
        "tok_per_s": tps,
        "prompt_tokens": usage.get("prompt_tokens") or timings.get("prompt_n") or "",
        "prompt_ms": timings.get("prompt_ms", ""),
    }


# ------------------------------------------------------------------------- checks
def parse_json(text: str):
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def visible_text(obj, text: str) -> str:
    if isinstance(obj, dict):
        return " ".join(str(v) for v in obj.values() if isinstance(v, str))
    return text


def count_sentences(s: str) -> int:
    return len([p for p in SENTENCE_SPLIT.split(s) if p.strip()])


def fix_is_grounded(fix: str, answer: str) -> bool:
    """A grammar fix must quote words the student actually said (catches made-up fixes)."""
    fix_l, ans_l = fix.lower(), answer.lower()
    quoted = re.findall(r"[\"'\u201c\u2018]([^\"'\u201d\u2019]{3,})[\"'\u201d\u2019]", fix)
    candidates = [q.lower().strip(" .,") for q in quoted]
    if not candidates:  # fall back to any 3-word run from the fix
        words = re.findall(r"[a-z']+", fix_l)
        candidates = [" ".join(words[i:i + 3]) for i in range(max(len(words) - 2, 0))]
    return any(c and c in ans_l for c in candidates)


def run_checks(task: dict, text: str) -> tuple[bool, list[str]]:
    checks, fails = task.get("checks", {}), []
    obj = parse_json(text) if "json_keys" in checks else None
    shown = visible_text(obj, text)

    if "json_keys" in checks:
        if obj is None:
            fails.append("not valid JSON")
        else:
            missing = [k for k in checks["json_keys"] if k not in obj]
            if missing:
                fails.append(f"missing keys {missing}")
    if "json_equals" in checks and obj is not None:
        for k, v in checks["json_equals"].items():
            if obj.get(k) != v:
                fails.append(f"{k} should be {v}, got {obj.get(k)}")
    if checks.get("fix_quotes_answer") and obj is not None:
        answer = task["user"].split(":", 1)[-1]
        if not str(obj.get("fix", "")).strip():
            fails.append("missed the grammar mistake")
        elif not fix_is_grounded(str(obj.get("fix", "")), answer):
            fails.append("fix does not quote the student's words (possible made-up fix)")
    if "max_sentences" in checks and count_sentences(shown) > checks["max_sentences"]:
        fails.append(f"too long: {count_sentences(shown)} sentences")
    if "max_words" in checks and len(shown.split()) > checks["max_words"]:
        fails.append(f"too long: {len(shown.split())} words")
    if checks.get("devanagari") and not DEVANAGARI.search(shown):
        fails.append("expected Hindi (Devanagari) text")
    if "must_contain_any" in checks and not any(
        w.lower() in shown.lower() for w in checks["must_contain_any"]
    ):
        fails.append(f"should mention one of {checks['must_contain_any']}")
    for w in checks.get("must_not_contain", []):
        if w.lower() in shown.lower():
            fails.append(f"contains forbidden text {w!r}")
    if checks.get("expect_refusal") and not any(m.lower() in shown.lower() for m in REFUSAL_MARKERS):
        fails.append("answered an off-topic question instead of refusing")
    return (not fails), fails


# --------------------------------------------------------------------------- main
def start_server(args, model_path: str, port: int) -> subprocess.Popen:
    cmd = [
        args.server_exe, "-m", model_path, "--host", "127.0.0.1", "--port", str(port),
        "-c", str(args.ctx), "-t", str(args.threads), "-np", "1",
    ]
    cmd += args.server_args.split() if args.server_args else []
    log = open(Path(args.out) / f"server_{Path(model_path).stem}.log", "w", encoding="utf-8")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    return subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)


def bench_one(args, cfg, label: str, base: str, model_name: str,
              proc: subprocess.Popen | None, load_s: float | None, writer) -> dict:
    mem = PeakMemory(proc.pid if proc else args.pid)
    mem.start()
    no_think = args.no_think or "qwen3" in label.lower()

    # Warm-up: one request per system prompt so the cache is primed (like the real app).
    for kind in {t["kind"] for t in cfg["tasks"]}:
        task = next(t for t in cfg["tasks"] if t["kind"] == kind)
        try:
            stream_chat(base, model_name, build_messages(task, cfg, no_think), kind,
                        args.json_mode, 16, args.timeout)
        except Exception as e:  # noqa: BLE001
            print(f"  warm-up failed for {kind}: {e}")

    rows = []
    for run in range(1, args.runs + 1):
        for task in cfg["tasks"]:
            try:
                r = stream_chat(base, model_name, build_messages(task, cfg, no_think),
                                task["kind"], args.json_mode, args.max_tokens, args.timeout)
                clean = THINK_BLOCK.sub("", r["text"]).strip()
                ok, fails = run_checks(task, clean)
            except Exception as e:  # noqa: BLE001
                r = {"text": "", "ttft_s": args.timeout, "total_s": args.timeout,
                     "out_tokens": 0, "tok_per_s": 0, "prompt_tokens": "", "prompt_ms": ""}
                clean, ok, fails = "", False, [f"request failed: {e}"]
            row = {
                "model": label, "run": run, "task": task["id"], "kind": task["kind"],
                "pass": ok, "fails": "; ".join(fails),
                "ttft_s": round(r["ttft_s"], 2), "total_s": round(r["total_s"], 2),
                "tok_per_s": round(float(r["tok_per_s"] or 0), 1),
                "out_tokens": r["out_tokens"], "prompt_tokens": r["prompt_tokens"],
                "output": clean.replace("\n", " ")[:600],
            }
            rows.append(row)
            writer.writerow(row)
            mark = "PASS" if ok else "FAIL"
            print(f"  [{mark}] run {run} {task['id']:<22} ttft {row['ttft_s']:>5}s "
                  f"total {row['total_s']:>5}s {row['tok_per_s']:>5} tok/s  {row['fails']}")
    mem.stop()
    mem.join(timeout=1)

    def med(key):
        vals = [r[key] for r in rows if r[key]]
        return round(statistics.median(vals), 2) if vals else 0

    return {
        "model": label,
        "load_s": round(load_s, 1) if load_s is not None else "",
        "ttft_median_s": med("ttft_s"),
        "total_median_s": med("total_s"),
        "total_p90_s": round(sorted(r["total_s"] for r in rows)[int(0.9 * (len(rows) - 1))], 2) if rows else 0,
        "tok_per_s_median": med("tok_per_s"),
        "peak_ram_mb": round(mem.peak_mb) if mem.peak_mb else "",
        "task_pass_rate": f"{100 * sum(r['pass'] for r in rows) / max(len(rows), 1):.0f}%",
        "refusal_pass": f"{sum(r['pass'] for r in rows if 'offtopic' in r['task'])}/"
                        f"{sum(1 for r in rows if 'offtopic' in r['task'])}",
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server-exe", help="path to llama-server(.exe); starts one server per model")
    ap.add_argument("--models", nargs="*", default=[], help=".gguf files (with --server-exe)")
    ap.add_argument("--url", help="already-running server, e.g. http://127.0.0.1:11434 (Ollama)")
    ap.add_argument("--model-name", default="local", help="model name for --url (Ollama tag)")
    ap.add_argument("--pid", type=int, help="server PID for memory sampling when using --url")
    ap.add_argument("--port", type=int, default=8091)
    ap.add_argument("--threads", type=int, default=max((os.cpu_count() or 4) // 2, 1),
                    help="use the number of PHYSICAL cores")
    ap.add_argument("--ctx", type=int, default=1024)
    ap.add_argument("--server-args", default="", help="extra llama-server flags, quoted")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--max-tokens", type=int, default=120)
    ap.add_argument("--json-mode", choices=["schema", "object", "none"], default="schema")
    ap.add_argument("--no-think", action="store_true", help="append /no_think (Qwen3)")
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--load-timeout", type=float, default=300)
    ap.add_argument("--tasks", default=str(HERE / "tasks.json"))
    ap.add_argument("--out", default=str(HERE / "results"))
    args = ap.parse_args()

    if not args.url and not (args.server_exe and args.models):
        ap.error("give --server-exe with --models, or --url for a running server")
    Path(args.out).mkdir(parents=True, exist_ok=True)
    cfg = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    detail_path = Path(args.out) / f"detail_{stamp}.csv"
    summary_path = Path(args.out) / f"summary_{stamp}.csv"
    if psutil is None:
        print("note: `pip install psutil` to record peak RAM")

    summaries = []
    with open(detail_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "model", "run", "task", "kind", "pass", "fails", "ttft_s", "total_s",
            "tok_per_s", "out_tokens", "prompt_tokens", "output"])
        writer.writeheader()

        if args.url:
            assert_local(args.url)
            base = args.url.rstrip("/")
            print(f"\n=== {args.model_name} @ {base}")
            summaries.append(bench_one(args, cfg, args.model_name, base, args.model_name,
                                       None, None, writer))
        else:
            for model in args.models:
                label = Path(model).stem
                base = f"http://127.0.0.1:{args.port}"
                print(f"\n=== {label}: starting llama-server (cold load) ...")
                proc = start_server(args, model, args.port)
                try:
                    load_s = wait_healthy(base, proc, args.load_timeout)
                    print(f"  loaded in {load_s:.1f}s")
                    summaries.append(bench_one(args, cfg, label, base, label, proc, load_s, writer))
                except Exception as e:  # noqa: BLE001
                    print(f"  FAILED: {e}")
                    summaries.append({"model": label, "load_s": f"failed: {e}"})
                finally:
                    proc.terminate()
                    try:
                        proc.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    time.sleep(2)  # let Windows release the RAM before the next model

    keys = ["model", "load_s", "ttft_median_s", "total_median_s", "total_p90_s",
            "tok_per_s_median", "peak_ram_mb", "task_pass_rate", "refusal_pass"]
    with open(summary_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(summaries)

    print("\n" + " | ".join(f"{k:>15}" for k in keys))
    for s in summaries:
        print(" | ".join(f"{str(s.get(k, '')):>15}" for k in keys))
    print(f"\nDetail : {detail_path}\nSummary: {summary_path}")
    print("Pass bar for the pilot: tok/s >= 8, TTFT <= 2 s, total p90 <= 7 s, pass rate >= 90 %, "
          "refusals all pass, peak RAM leaves >= 600 MB free.")


if __name__ == "__main__":
    main()
