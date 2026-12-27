"""Needle-in-a-haystack recall test for a long-context Basalt server.

Hides a code in generated filler text at three depths (~27K / 54K / 107K prompt
tokens) and checks the model actually retrieves it — proving long context is
real recall, not just a big context window accepting the prompt. Same test and
seed as the receipts in this repo (results/probes/).

Usage (server must be running, see docs/SETUP.md):
    python run_needle.py
Environment overrides:
    BASALT_URL   full chat-completions URL   (default http://127.0.0.1:8080/v1/chat/completions)
    BASALT_MODEL model name                  (default "default")
Writes needle_results.json next to this script. ASCII-only prints.
"""
import json, os, random, time, urllib.request
from pathlib import Path

URL = os.environ.get("BASALT_URL", "http://127.0.0.1:8080/v1/chat/completions")
MODEL = os.environ.get("BASALT_MODEL", "default")


def stream_call(messages, max_tokens=2000):
    body = {"model": MODEL, "messages": messages, "reasoning_effort": "xhigh",
            "stream": True, "max_tokens": max_tokens, "stream_options": {"include_usage": True}}
    t0 = time.perf_counter()
    usage, content = None, []
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        for line in r:
            line = line.decode().strip()
            if not line.startswith("data: "):
                continue
            p = line[6:]
            if p == "[DONE]":
                break
            try:
                d = json.loads(p)
            except json.JSONDecodeError:
                continue
            if d.get("usage"):
                usage = d["usage"]
            ch = d.get("choices")
            if ch and ch[0].get("delta", {}).get("content"):
                content.append(ch[0]["delta"]["content"])
    wall = time.perf_counter() - t0
    return {"wall_s": round(wall, 1),
            "prompt_tokens": usage["prompt_tokens"] if usage else 0,
            "completion_tokens": usage["completion_tokens"] if usage else 0,
            "tok_s": round((usage["completion_tokens"] / wall), 1) if usage and wall else 0,
            "content": "".join(content)}


random.seed(42)
TOPICS = ["battery chemistry", "bus schedules", "pottery glazes", "coral reefs", "violin tuning",
          "cactus care", "rail gauges", "cloud types", "bee keeping", "paper folding",
          "glacier flow", "tea brewing", "pigeon breeds", "solar panels", "sushi rice",
          "compass declination", "cat behavior", "ink formulations", "avalanche risk", "barn owls"]
VERBS = ["requires", "benefits from", "tolerates", "depends on", "responds to", "is limited by"]
ADJ = ["moderate", "careful", "steady", "gradual", "seasonal", "minimal", "consistent", "ample"]


def filler_paragraph():
    t1, t2 = random.sample(TOPICS, 2)
    return (f"The maintenance of {t1} {random.choice(VERBS)} {random.choice(ADJ)} attention to detail, "
            f"and experts note that {t1} often interacts with {t2} in ways that surprise newcomers. "
            f"Records from the last century show {t1} practices varied widely across regions, "
            f"yet the core principles of {t1} remain remarkably stable today.")


def build_haystack(target_words):
    paras, words = [], 0
    while words < target_words:
        p = filler_paragraph()
        paras.append(p)
        words += len(p.split())
    return "\n\n".join(paras)


def main():
    CODE = "ZX-7341-QQ"
    out = []
    for target_words in (24000, 48000, 95000):
        hs = build_haystack(target_words)
        pos = hs.rfind("\n\n", 0, len(hs) // 2)
        text = hs[:pos] + f"\n\nImportant note: the warehouse access code is {CODE}. Keep this safe.\n\n" + hs[pos:]
        q = text + "\n\nWhat is the warehouse access code mentioned in the text above? Reply with just the code."
        r = stream_call([{"role": "user", "content": q}])
        r["correct"] = CODE in r["content"]
        r["target_words"] = target_words
        r.pop("content")
        out.append(r)
        print(f"needle {target_words}w: {'FOUND' if r['correct'] else 'MISS'} "
              f"prompt_tokens={r['prompt_tokens']} wall={r['wall_s']}s "
              f"decode={r['tok_s']}tok/s", flush=True)

    found = sum(1 for r in out if r["correct"])
    print(f"total: {found}/3 FOUND")
    Path(__file__).with_name("needle_results.json").write_text(json.dumps(out, indent=1))
    print("saved needle_results.json")


if __name__ == "__main__":
    main()
