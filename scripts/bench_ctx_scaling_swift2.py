"""Swift context-scaling bench v2 — fixes v1's cache artifacts.
- Per-size unique prompt seed: no shared prefix between sizes => every size is a cold prefill
  (v1 reused seed 42, so the 1M prompt was a strict extension of the 512K prompt's KV).
- Second request per size: long generation at full context => real decode tok/s at full ctx.
- Warm-cache probe: re-fire v1's 512K (seed 42) prompt first; near-instant TTFT proves
  cross-request KV reuse (which v1's cached_tokens:0 field hid).
Decode computed as completion_tokens/(total-ttft) — the wrapper sends no timings dict."""
import json, time, threading, ctypes, os, random, urllib.request, subprocess

PORT = 8080
URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"
MODEL = "Swift-Qwen4-35B-A3B"
OUT_DIR = r"D:\SynologyDrive\Ai\This_PC\scripts\tundra_attack\logs"
SIZES = [("128K", 131072), ("512K", 524288), ("1M", 1048576)]
OUT_TOKENS = int(os.environ.get("BENCH_OUT_TOKENS", 1200))

class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

def sys_ram_gb():
    m = MEMORYSTATUSEX(); m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    total = m.ullTotalPhys / 2**30; avail = m.ullAvailPhys / 2**30
    return round(total - avail, 2), round(total, 2)

def engine_ws_gb():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-Process basalt -ErrorAction SilentlyContinue | "
                            "Measure-Object WorkingSet64 -Sum).Sum / 1GB"],
                           capture_output=True, text=True, timeout=10)
        return round(float(r.stdout.strip() or 0), 2)
    except Exception:
        return 0.0

def vram_used_mib():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10)
        return int(r.stdout.strip().splitlines()[0])
    except Exception:
        return 0

class Sampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop = False
        self.vram_peak = 0; self.ram_peak = 0.0; self.ws_peak = 0.0
    def run(self):
        while not self.stop:
            self.vram_peak = max(self.vram_peak, vram_used_mib())
            used, _ = sys_ram_gb(); self.ram_peak = max(self.ram_peak, used)
            self.ws_peak = max(self.ws_peak, engine_ws_gb())
            time.sleep(2)

SENT_TEMPLATES = [
    "The {a} keeper wrote {b} entries about the {c} before dawn.",
    "Across the {a} plateau, surveyors measured {b} stone rows near the {c}.",
    "Every {a} in the archive carried a stamp from the {c} registry of {b}.",
    "A quiet {c} formed above the {a} while the clerks tallied {b} pages.",
    "The guild of {a} smiths debated the {c} ledger for {b} nights.",
    "Somewhere past the {a} ford, a {c} carried {b} sacks of dried {c}.",
    "In spring the {a} council repainted the {c} markers and filed {b} maps.",
    "Between the {a} and the {c} stood a fence with {b} iron rings.",
]
WORDS_A = ["mill", "harbor", "orchard", "granary", "bell", "tanner", "cooper", "weaver", "ferry", "kiln"]
WORDS_C = ["boundary", "ledger", "harvest", "archive", "causeway", "granite", "winter", "harbor", "meadow", "linden"]

def make_prompt(target_chars, tag, seed):
    rng = random.Random(seed)
    parts = []
    n = 0
    while n < target_chars:
        t = rng.choice(SENT_TEMPLATES)
        s = t.format(a=rng.choice(WORDS_A), b=rng.randint(12, 480), c=rng.choice(WORDS_C))
        parts.append(s); n += len(s) + 1
    text = " ".join(parts)[:target_chars]
    lo = int(target_chars * 0.10)
    hi = int(target_chars * 0.90)
    text = text[:lo] + f" [ARCHIVE NOTE {tag}: the first access code is CODE-{tag}-A.] " + text[lo:hi] + \
        f" [ARCHIVE NOTE {tag}: the second access code is CODE-{tag}-B.] " + text[hi:]
    question = (f"Two archive notes above mention access codes with tag {tag}. "
                "State both codes exactly, in order, then stop.")
    return text, question, (f"CODE-{tag}-A", f"CODE-{tag}-B")

def stream_ask(messages, max_tokens, temperature=0.2):
    body = json.dumps({"model": MODEL, "messages": messages,
                       "max_tokens": max_tokens, "temperature": temperature, "stream": True}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    t0 = time.time()
    ttft = None; answer = ""; chunks = 0
    final_line = None
    with urllib.request.urlopen(req, timeout=7200) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                obj = json.loads(payload)
            except Exception:
                continue
            chunks += 1
            if obj.get("choices"):
                delta = obj["choices"][0].get("delta") or {}
                piece = (delta.get("content") or "") or (delta.get("reasoning_content") or "")
                answer += piece
                if ttft is None and piece:
                    ttft = time.time() - t0
            if obj.get("usage"):
                final_line = obj
    total = time.time() - t0
    return ttft, total, final_line, chunks, answer

def run_one(label, text, question, max_tokens, gen_question=None, tag_seed=None):
    """needle request (+ optional long-generation request on the same warm context)."""
    out = {}
    s = Sampler(); s.start()
    ttft, total, fin, _c, answer = stream_ask(
        [{"role": "user", "content": text + "\n\n" + question}], max_tokens)
    s.stop = True; s.join()
    u = (fin or {}).get("usage", {})
    out_n = u.get("completion_tokens") or 0
    dec = out_n / (total - ttft) if (ttft and total > ttft and out_n) else None
    codes = tuple()
    import re
    m = re.search(r"CODE-([A-Za-z0-9]+)-A", answer)
    if m: codes = tuple(sorted(set(re.findall(r"CODE-" + re.escape(m.group(1)) + r"-[AB]\b", answer))))
    rec = {
        "label": label, "kind": "needle",
        "prompt_tokens": u.get("prompt_tokens"),
        "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"),
        "out_tokens": out_n,
        "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
        "ttft_s": round(ttft, 2) if ttft else None,
        "total_s": round(total, 2),
        "decode_tok_s": round(dec, 2) if dec else None,
        "prefill_tok_s": round(u.get("prompt_tokens") / ttft, 1) if (ttft and u.get("prompt_tokens")) else None,
        "vram_peak_mib": s.vram_peak, "ram_used_peak_gb": s.ram_peak, "engine_ws_peak_gb": s.ws_peak,
        "codes_found": list(codes), "codes_ok": len(codes) >= 2,
        "answer_head": answer[:400],
    }
    # long-generation request on the same (now warm) context -> decode at full ctx
    if gen_question:
        s2 = Sampler(); s2.start()
        gttft, gtotal, gfin, _c2, ganswer = stream_ask(
            [{"role": "user", "content": text + "\n\n" + gen_question}], max_tokens, temperature=0.8)
        s2.stop = True; s2.join()
        gu = (gfin or {}).get("usage", {})
        gout = gu.get("completion_tokens") or 0
        gdec = gout / (gtotal - gttft) if (gttft and gtotal > gttft and gout) else None
        rec["gen"] = {
            "prompt_tokens": gu.get("prompt_tokens"),
            "cached_tokens": (gu.get("prompt_tokens_details") or {}).get("cached_tokens"),
            "out_tokens": gout,
            "ttft_s": round(gttft, 2) if gttft else None,
            "total_s": round(gtotal, 2),
            "decode_tok_s": round(gdec, 2) if gdec else None,
            "vram_peak_mib": s2.vram_peak, "ram_used_peak_gb": s2.ram_peak, "engine_ws_peak_gb": s2.ws_peak,
            "answer_head": ganswer[:300],
        }
    return rec

GEN_Q = ("Now ignore the codes question. Write a detailed 600-word report on how this archive "
         "organizes its records, citing at least four specific numbers that appear in the notes above.")

def main():
    used0, total_ram = sys_ram_gb()
    print(f"system RAM in use at start: {used0} GB / {total_ram} GB", flush=True)
    results = []

    # --- warm-cache probe: v1's exact 512K seed-42 prompt should be fully cached now ---
    text, q, codes = make_prompt(int(524288 * 3.979 * 0.985), "512K", 42)
    rec = run_one("warm512K-probe", text, q, 400)
    results.append(rec)
    print(f"[warm512K-probe] ttft={rec['ttft_s']}s cached={rec['cached_tokens']} "
          f"prompt={rec['prompt_tokens']} codes_ok={rec['codes_ok']}", flush=True)
    json.dump(results, open(os.path.join(OUT_DIR, "swift_ctxscale2_results.json"), "w"), indent=1)

    for label, target in SIZES:
        seed = 70000 + target  # unique per size -> cold prefix
        text, q, codes = make_prompt(int(target * 3.979 * 0.985), label, seed)
        rec = run_one(label, text, q, OUT_TOKENS, gen_question=GEN_Q)
        rec["kind"] = "needle+gen"
        results.append(rec)
        g = rec.get("gen") or {}
        print(f"[{label}] prompt={rec['prompt_tokens']} cached={rec['cached_tokens']} "
              f"ttft={rec['ttft_s']}s prefill={rec['prefill_tok_s']}tok/s out={rec['out_tokens']} "
              f"decode={rec['decode_tok_s']}tok/s codes_ok={rec['codes_ok']} | "
              f"gen: ttft={g.get('ttft_s')}s cached={g.get('cached_tokens')} out={g.get('out_tokens')} "
              f"decode={g.get('decode_tok_s')}tok/s vram={g.get('vram_peak_mib')} ram={g.get('ram_used_peak_gb')}", flush=True)
        json.dump(results, open(os.path.join(OUT_DIR, "swift_ctxscale2_results.json"), "w"), indent=1)
        json.dump({"label": label, "needle_answer": rec["answer_head"], "gen_answer": (rec.get("gen") or {}).get("answer_head")},
                  open(os.path.join(OUT_DIR, f"swift2_{label}_answers.json"), "w"))
    print("BENCH_DONE", flush=True)

if __name__ == "__main__":
    main()
