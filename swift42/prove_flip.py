"""Flip-proof: sample the two ceiling math items 3x per budget (24,576 vs 49,152 thinking cap).

div7sum20 and twinprimes both died at exactly the 75% ceiling under max_tokens 32768 in every
config; div7sum20 passed at 65536. One flip = weak evidence. This samples each item 3x at each
budget for a 6-run-per-item comparison.
Run: python -I prove_flip.py   (append output to runs/flip_proof.log for receipts)
"""
import sys, os

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import suites.math as M

TARGETS = ["div7sum20", "twinprimes"]
REPS = 3
fns = {it["id"]: it["fn"] for it in M.ITEMS}

for cfgname in ("ce32", "ce64"):
    for pid in TARGETS:
        for rep in range(1, REPS + 1):
            r = fns[pid](cfgname)
            print(f"{cfgname} {pid} #{rep}: {'PASS' if r['pass'] else 'FAIL'} "
                  f"answer={r['answer']} key={r['key']} think={r['reasoning_tokens']} "
                  f"({r['seconds']}s)", flush=True)
