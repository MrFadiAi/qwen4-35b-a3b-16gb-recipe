"""Sweep configs + index report. Each config: sampling + effort + optional system prompt."""

import json, os, glob

CONFIGS = {
    # A — exactly what production serves today (wrapper banner defaults)
    "baseline": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "effort": "xhigh",
                 "system": None},
    # B — Qwen thinking-mode recommended sampling
    "b060": {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "effort": "xhigh",
             "system": None},
    # C — cool sampling for exactness
    "b030": {"temperature": 0.3, "top_p": 0.95, "top_k": 20, "effort": "xhigh",
             "system": None},
    # D — best temp + expert system prompt (filled after B/C; pre-set to 0.6)
    "sprompt": {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "effort": "xhigh",
                "system": ("You are an expert software engineer and systems administrator. "
                           "Reason carefully before answering. For code: handle edge cases, "
                           "prefer simple correct solutions over clever fragile ones. For math: "
                           "check your arithmetic twice. For terminal work: inspect before acting, "
                           "verify your changes after making them.")},
    # E — effort=high instead of xhigh (speed check)
    "effhigh": {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "effort": "high",
                "system": None},
    # F — same sampling as baseline, doubled budget (wrapper caps thinking at 75%
    #     of max_tokens: 32768->24.5k cap; 65536->49k cap). Tests whether ceiling
    #     exhaustion on hard items is costing us points.
    "bigbudget": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "effort": "xhigh",
                  "system": None, "max_tokens": 65536},
    # G/H — flip-proof arms: the two ceiling items sampled 3x per budget
    "ce32": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "effort": "xhigh",
             "system": None, "max_tokens": 32768},
    "ce64": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "effort": "xhigh",
             "system": None, "max_tokens": 65536},
    # I — prod42 recipe + serving-layer instruction-discipline prompt (documented
    #     as a serving choice, not the raw model; the prompt is in the receipts)
    "iprompt": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "effort": "xhigh",
                "system": ("Follow the user's formatting and counting constraints exactly. "
                           "Before answering, re-read the request's constraints and check your "
                           "draft against each one. For character-level manipulation (reversing, "
                           "spelling), work through the text one character at a time."),
                "max_tokens": 65536},
    # J — prod42 recipe + self-verification second pass on math
    "selfcheck": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "effort": "xhigh",
                  "system": None, "max_tokens": 65536, "selfcheck": True},
}

def get(name):
    return CONFIGS[name]

SUITES = ["terminal", "coding", "math", "ifbench", "knowledge"]

def score_run(config):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runs", config + ".jsonl")
    per = {}
    if not os.path.exists(path):
        return per
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            s = r.get("suite")
            per.setdefault(s, [0, 0])
            per[s][1] += 1
            if r.get("pass") is True:
                per[s][0] += 1
    return per

def report(names):
    print(f"{'config':<10} " + " ".join(f"{s:>10}" for s in SUITES) + f" {'INDEX':>8}")
    for c in names:
        per = score_run(c)
        cells, vals, wt = [], [], []
        for s in SUITES:
            if s in per and per[s][1] > 0:
                v = 100.0 * per[s][0] / per[s][1]
                cells.append(f"{per[s][0]}/{per[s][1]}={v:5.1f}")
                vals.append(v)
                wt.append(per[s][1])
            else:
                cells.append(f"{'—':>10}")
        idx = round(sum(vals) / len(vals), 1) if len(vals) == len(SUITES) else (
            round(sum(vals) / len(vals), 1) if vals else float("nan"))
        print(f"{c:<10} " + " ".join(f"{c_:>10}" for c_ in cells) + f" {idx:>8}"
              + ("" if len(vals) == len(SUITES) else "  (partial)"))

if __name__ == "__main__":
    import sys
    report(sys.argv[1].split(",") if len(sys.argv) > 1 else list(CONFIGS))
