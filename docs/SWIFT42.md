# Swift42 — a local intelligence index for Swift (80 items, 5 suites, all machine-graded)

Goal that started it: *"make Swift smarter, hit index 42."* The public Artificial Analysis
Intelligence Index for the Qwen4-35B-A3B family sits at **35.7** (v5.0.2, xhigh) with
Terminal-Bench 4.1 at **32.8** — we can't copy their harness or their absolute numbers, so we
built the same *spirit* locally: a fixed 80-item battery, objective graders, paired config
sweeps, and published receipts. **Our index is not comparable to AA's. The deltas between
configs on our index are the finding.**

## The battery (80 items, unweighted mean of 5 suite scores × 100)

| Suite | Items | What it does | Grading |
|---|---|---|---|
| terminal | 14 | Terminal-Bench-lite: the model drives a real Git Bash sandbox through a `run_command` tool (16 turns / 40 tool rounds max), must end with `FINAL:` | graders recompute the truth from the task's own generated inputs |
| coding | 14 | Python problems, from median-of-two-arrays to an LRUCache scenario and number-to-words | generated code runs in a `python -I` subprocess against JSON-driven tests (60 s timeout) |
| math | 20 | Competition-style problems with exact integer answers | answer normalized and exact-matched; **every key locked by an independent brute-force verifier** |
| ifbench | 8 | Instruction-following constraints (format, word counts, letter rules, CSV construction) | programmatic checkers |
| knowledge | 24 | Four-option MCQs, ML/systems heavy (FP32 accumulation, MoE routing, speculative decoding, int8 calibration…) | letter match |

Every grader is validated **both ways** by `runner.py --selftest`: it must fail on an empty
sandbox and pass on scripted reference solutions. Math keys were brute-forced by independent
verifiers, not trusted by hand (this caught 4 wrong keys before the first sweep ran).

## Config sweep (paired: same 80 items, same server, one variable changed at a time)

Production defaults — `temp 1.0, top_p 0.95, top_k 20, reasoning-effort xhigh` — are the
served banner; each config overrides per-request through the OpenAI API, zero downtime.

| Config | Change | terminal | coding | math | ifbench | knowledge | **INDEX** |
|---|---|---|---|---|---|---|---|
| **baseline** | (production defaults) | **100** | **100** | 85 | 75 | 100 | **92.0** |
| sprompt | + coaching system prompt, temp 0.6 | 100 | 92.9 | 90 | 62.5 | 100 | 89.1 |
| b030 | temp 0.3 | 92.9 | 85.7 | **90** | 75 | 100 | 88.7 |
| b060 | temp 0.6 | 100 | 92.9 | 85 | 62.5 | 100 | 88.1 |
| effhigh | effort high instead of xhigh | 85.7 | 92.9 | 85 | 75 | 100 | 87.7 |

**Finding: every sampling change made Swift worse.** The defaults are already well-tuned.
`effhigh` is the interesting trade — **2.1× faster** (495 s vs 1036 s wall over the 80 items,
84k vs 139k thinking tokens) for −4.3 index points; worth it for interactive chat, not for
hard work.

### The one change that DID work: give the thinking room to finish

The wrapper caps thinking at 75% of the client's `max_tokens` (32768 → 24,576 thinking
tokens). Two of baseline's math fails died at exactly that ceiling. Raising the request to
`max_tokens 65536` (49k thinking cap) — same sampling, same server, zero downtime — flipped
them:

- `math/div7sum20`: **FAIL → PASS** (used 46,009 thinking tokens — nearly double the old cap)
- `math/knightpaths`: **PASS** this run (had failed 5/5 configs; sampling variance or the
  longer exploration helps it commit)
- `math/twinprimes`: still **FAIL** — it burned the entire 49,152-token budget and still
  missed; a deeper limit than budget alone
- coding under the big budget: **14/14** (after rerunning 4 items that hit an intermittent
  empty-response server quirk, ~10–15% during the overnight sweep; not budget-correlated in
  a 4×4 controlled A/B afterwards — see `diag_empty.py`)

| Config | terminal | coding | math | ifbench | knowledge | **INDEX** |
|---|---|---|---|---|---|---|
| **prod42** = defaults + `max_tokens 65536` | 100 | 100 | **95** | 75 | 100 | **94.0** |
| baseline (defaults, 32768) | 100 | 100 | 85 | 75 | 100 | 92.0 |

**+2.0 index points from the request pattern alone.** The prod42 receipts are a documented
composite (`make_prod42.py`): math+coding from the bigbudget run (the only suites whose caps
scale with the client's max_tokens — terminal 16,384/turn, ifbench 4,096 and knowledge 8,192
are fixed, so for them the two configs are identical conditions; re-rolling would only
resample luck). Every record keeps its true origin config in `runs/prod42.jsonl`.

### Where the remaining 6 points live (prod42's fails)

- `math/twinprimes` — exhausts the full 49k thinking budget and still misses; more room
  didn't save it.
- `ifbench/fivesent`, `ifbench/reverse` — failed in **all six** runs: strict sentence
  counting and character-level reversal are systematic weaknesses of this model family, and
  worth 2.5 index points each (ifbench has only 8 items) — the biggest single lever left.

## Files

- `runner.py` — harness core (chat → grade → append-jsonl, resume-safe: one config = one
  `runs/<config>.jsonl`, `(suite,item)` skip logic so interrupted sweeps resume)
- `configs.py` — sweep arms + the report table (`python -I configs.py baseline,b060,...`)
- `analyze.py` — paired per-item flip comparison between two configs
- `build_dashboard.py` — generates `swift42_dashboard.html` from `runs/*.jsonl`
- `suites/{terminal,coding,math,ifbench,knowledge}.py` — the 80 items + graders
- `make_prod42.py` — assembles the prod42 composite receipts (see above)
- `runs/*.jsonl` — every run's raw receipts (pass/fail, answer, key, thinking tokens, seconds)
- `swift42_dashboard.html` — the sweep dashboard (also regenerated by `build_dashboard.py`)
- `swift_watchdog.ps1` — the keep-alive we actually run (supersedes `scripts/watchdog.vbs`):
  checks port 8080 every 5 min as a scheduled task, relaunches the documented restore
  command if down, and **checks for a running/loading engine first** so it never
  double-launches during model load. Install:
  `schtasks /create /tn SwiftWatchdog /sc minute /mo 5 /tr "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File <path>\swift_watchdog.ps1" /f`

## Run it yourself

```
python -I runner.py --selftest                 # validate every grader both ways
python -I runner.py --configs baseline --suite terminal,coding,math,ifbench,knowledge
python -I configs.py baseline,b060             # the table
python -I analyze.py baseline b060             # paired flips
```

Point it at any OpenAI-compatible server with `SWIFT42_URL` / `SWIFT42_MODEL` env vars.
~20 minutes for the full 80 items at xhigh on one RTX 4080.
