"""Build the prod42 composite run: production defaults + max_tokens 65536 request pattern.

The thinking ceiling only binds math and coding (they read cfg max_tokens); terminal (16384
per turn), ifbench (4096) and knowledge (8192) use fixed per-suite caps, so for those suites
"baseline" and "prod42" are the same conditions — re-rolling would only resample luck.

prod42.jsonl = bigbudget records for math+coding  +  baseline records for the other suites.
Every record keeps its true "config" field, so receipts stay honest.
"""
import json, os

BASE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(BASE, "runs")
BIG = {"math", "coding"}

def load(cfg):
    d = {}
    with open(os.path.join(RUNS, cfg + ".jsonl"), encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            d[(r["suite"], r["item"])] = r
    return d

bb, base = load("bigbudget"), load("baseline")
out = []
for (suite, item), r in sorted(bb.items()):
    if suite in BIG:
        out.append(r)
for (suite, item), r in sorted(base.items()):
    if suite not in BIG:
        out.append(r)

seen = set()
with open(os.path.join(RUNS, "prod42.jsonl"), "w", encoding="utf-8", newline="\n") as f:
    for r in out:
        k = (r["suite"], r["item"])
        if k in seen:
            print("DUP", k)
            continue
        seen.add(k)
        f.write(json.dumps(r) + "\n")
print(f"prod42.jsonl written: {len(seen)} records (expected 80)")
missing = {"terminal", "coding", "math", "ifbench", "knowledge"} - {s for s, _ in seen}
if missing:
    print("MISSING SUITES:", missing)
