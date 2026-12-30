"""Diagnose the empty-content coding failures: run one coding problem N times at each
max_tokens budget and report content lengths + extracted-code presence.
Run: python -I diag_empty.py
"""
import sys, os

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import suites.coding as C
from runner import chat

pid, prob, _, _, sig = [p for p in C.PROBLEMS if p[0] == "mergeintervals"][0]

msgs = [{"role": "user", "content": prob +
         "\n\nWrite a complete Python 3 solution as a single ```python code block. "
         "Include the exact function/class signature shown. No I/O, no main block."}]

for mt in (65536, 32768, 65536, 32768):
    r = chat(msgs, temperature=1.0, top_p=0.95, effort="xhigh", max_tokens=mt)
    code = C.extract_code(r["content"], "python", symbol=sig.split("(")[0])
    print(f"mt={mt}: think={r['reasoning_tokens']} out={r['completion_tokens']} "
          f"content_len={len(r['content'] or '')} code={'YES' if code else 'NO'} "
          f"finish={r['finish']}")
    if not (r['content'] or '').strip():
        print("   EMPTY CONTENT — reasoning chars:", len(r.get('reasoning') or ''))
