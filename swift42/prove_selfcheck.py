"""Self-check proof: sample the two ceiling math items 3x under the selfcheck config
(two-pass: solve, then verify own arithmetic). Baseline rates to beat:
div7sum20 ~50% single-pass (2/3 at 24.5k, 2/4 at 49k), twinprimes 0/8 ever.
Run: python -I prove_selfcheck.py
"""
import sys, os

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import suites.math as M

TARGETS = ["div7sum20", "twinprimes"]
REPS = 3
fns = {it["id"]: it["fn"] for it in M.ITEMS}

for pid in TARGETS:
    for rep in range(1, REPS + 1):
        r = fns[pid]("selfcheck")
        draft = r.get("draft_answer", "?")
        print(f"selfcheck {pid} #{rep}: {'PASS' if r['pass'] else 'FAIL'} "
              f"draft={draft} final={r['answer']} key={r['key']} "
              f"think={r['reasoning_tokens']} ({r['seconds']}s)", flush=True)
