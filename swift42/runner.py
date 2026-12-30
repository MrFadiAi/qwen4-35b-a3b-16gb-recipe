#!/usr/bin/env python3
"""Swift42 — local intelligence-index harness for Swift (Qwen4-35B-A3B via Basalt-RTX40).

Index = mean of 5 suite scores (0-100): terminal, coding, math, ifbench, knowledge.

Usage:
  python runner.py --config baseline            # runs all suites, config from configs.py
  python runner.py --config baseline --suite terminal,coding
  python runner.py --configs baseline,b060,b030 # sequential full runs
  python runner.py --selftest                   # graders only, no model calls
  python runner.py --report                     # print index table from runs/*.jsonl

Every item appends one JSONL line to runs/<config>.jsonl as it completes (resume-safe:
existing (config,suite,item) lines are skipped). One item = one grading decision.
"""
import argparse, json, os, re, subprocess, sys, time, urllib.request, urllib.error

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
URL = os.environ.get("SWIFT42_URL", "http://127.0.0.1:8080/v1/chat/completions")
MODEL = os.environ.get("SWIFT42_MODEL", "Swift-Qwen4-35B-A3B")

def chat(messages, *, temperature=1.0, top_p=0.95, effort="xhigh", max_tokens=32768,
         tools=None, timeout=1800):
    """One completion. Returns dict with content, reasoning, usage, timings."""
    body = {
        "model": MODEL,
        "messages": messages,
        "temperature": temperature,
        "top_p": top_p,
        "reasoning_effort": effort,
        "max_tokens": max_tokens,
    }
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read())
    msg = data["choices"][0]["message"]
    u = data.get("usage", {})
    return {
        "content": msg.get("content") or "",
        "reasoning": msg.get("reasoning_content") or "",
        "finish": data["choices"][0].get("finish_reason"),
        "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0),
        "completion_tokens": u.get("completion_tokens", 0),
        "prompt_tokens": u.get("prompt_tokens", 0),
        "seconds": round(time.time() - t0, 1),
        "tool_calls": msg.get("tool_calls"),
    }

def extract_final(text):
    """Terminal marker: model must start its last message with FINAL: to finish."""
    return text.strip().startswith("FINAL:")

def extract_code(text, lang="python", symbol=None):
    """Take the LAST fenced code block that defines `symbol` (models often add demo
    fences after the solution); falls back to the last fence."""
    fences = []
    cur = []
    in_fence = False
    for line in text.splitlines():
        s = line.strip()
        if not in_fence and s.startswith("```"):
            in_fence = True
            cur = []
            continue
        if in_fence and s.startswith("```"):
            fences.append("\n".join(cur))
            in_fence = False
            continue
        if in_fence:
            cur.append(line)
    if in_fence and cur:
        fences.append("\n".join(cur))
    if not fences:
        return None
    if symbol:
        defining = [f for f in fences if re.search(rf"(?:def|class)\s+{re.escape(symbol)}\b", f)]
        if defining:
            return defining[-1]
    return fences[-1]

def extract_answer(text):
    """Math answer: prefer \\boxed{...}, else 'Answer: X', else last integer/fraction."""
    import re
    m = re.findall(r"\\boxed\{([^{}]+)\}", text)
    if m:
        return m[-1].strip()
    m = re.findall(r"(?:final answer|answer)\s*(?:is|:)\s*\(?\s*([\-0-9\./]+)", text, re.I)
    if m:
        return m[-1].strip().rstrip(".")
    m = re.findall(r"([\-0-9]+\.[0-9]+|[\-0-9]+)", text)
    return m[-1] if m else text.strip()[:32]

def run_suite(name, config, items, results, log):
    """items: list of dicts {id, fn(result_store, cfg) -> record}."""
    out_path = os.path.join(BASE, "runs", config + ".jsonl")
    done = set()
    if os.path.exists(out_path):
        with open(out_path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    if r.get("suite") == name:
                        done.add(r.get("item"))
                except Exception:
                    pass
    for it in items:
        if it["id"] in done:
            log(f"  [{name}/{it['id']}] already done, skip")
            continue
        t0 = time.time()
        try:
            rec = it["fn"](config)
        except Exception as e:
            import traceback
            rec = {"error": repr(e), "traceback": traceback.format_exc()[-600:]}
        rec.update({"suite": name, "item": it["id"], "config": config,
                    "wall_s": round(time.time() - t0, 1)})
        with open(out_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        results.append(rec)
        passed = rec.get("pass", None)
        log(f"  [{name}/{it['id']}] {'PASS' if passed else ('FAIL' if passed is False else 'ERR ' + str(rec.get('error'))[:80])} "
            f"({rec.get('wall_s')}s, think={rec.get('reasoning_tokens', 0)}, out={rec.get('completion_tokens', 0)})")

def log(msg):
    print(msg, flush=True)

def load_suite(name):
    mod = __import__(f"suites.{name}", fromlist=["*"])
    return mod

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", default="baseline")
    ap.add_argument("--suite", default="terminal,coding,math,ifbench,knowledge")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    import configs

    if args.selftest:
        ok = True
        for name in args.suite.split(","):
            m = load_suite(name)
            if hasattr(m, "selftest"):
                log(f"selftest {name} ...")
                ok = m.selftest() and ok
        print("SELFTEST", "OK" if ok else "FAILED")
        sys.exit(0 if ok else 1)

    if args.report:
        configs.report(args.configs.split(","))
        sys.exit(0)

    for config in args.configs.split(","):
        cfg = configs.get(config)
        print(f"\n=== RUN {config} : {cfg} ===", flush=True)
        for name in args.suite.split(","):
            m = load_suite(name)
            if hasattr(m, "set_config"):
                m.set_config(configs.get(config))
            t0 = time.time()
            recs = []
            print(f"[suite {name}] {len(m.ITEMS)} items", flush=True)
            run_suite(name, config, m.ITEMS, recs, log)
            n_pass = sum(1 for r in recs if r.get("pass") is True)
            n_tot = len(recs)
            print(f"[suite {name}] score {n_pass}/{n_tot} in {round(time.time()-t0)}s", flush=True)

if __name__ == "__main__":
    main()
