"""Paired per-item comparison between two configs + token/time stats."""
import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
SUITES = ["terminal", "coding", "math", "ifbench", "knowledge"]

def load(config):
    path = os.path.join(BASE, "runs", config + ".jsonl")
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    out[(r["suite"], r["item"])] = r
                except Exception:
                    pass
    return out

def stats(config):
    d = load(config)
    per = {}
    for s in SUITES:
        items = [v for (su, it), v in d.items() if su == s]
        if not items: continue
        per[s] = {
            "pass": sum(1 for v in items if v.get("pass") is True),
            "n": len(items),
            "think": sum(v.get("reasoning_tokens", 0) for v in items),
            "out": sum(v.get("completion_tokens", 0) for v in items),
            "wall": sum(v.get("wall_s", 0) or 0 for v in items),
        }
    idx = (sum(100.0 * per[s]["pass"] / per[s]["n"] for s in per) / len(per)) if len(per) == len(SUITES) else None
    return per, idx

def compare(a, b):
    da, db = load(a), load(b)
    print(f"== paired {a} (A) vs {b} (B) — flips where outcomes differ ==")
    for s in SUITES:
        keys = sorted(k[1] for k in da if k[0] == s and k in db)
        if not keys: continue
        flips_better, flips_worse = [], []
        for it in keys:
            ra, rb = da[(s, it)], db[(s, it)]
            pa, pb = ra.get("pass"), rb.get("pass")
            if pa is True and pb is False: flips_worse.append(it)
            if pa is False and pb is True: flips_better.append(it)
        print(f"  {s:<10} A->B better: {flips_better or '-'} | worse: {flips_worse or '-'}")
    for c in (a, b):
        per, idx = stats(c)
        line = f"  {c:<10} "
        for s in SUITES:
            if s in per:
                line += f"{s}={per[s]['pass']}/{per[s]['n']} "
        print(line + f"INDEX={'?' if idx is None else idx}")

if __name__ == "__main__":
    compare(sys.argv[1], sys.argv[2])
    for c in sys.argv[1:]:
        per, idx = stats(c)
        think = sum(p["think"] for p in per.values())
        wall = sum(p["wall"] for p in per.values())
        print(f"{c}: index={idx} think_tokens={think} wall={wall:.0f}s")
