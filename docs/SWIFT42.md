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

### Bigger thinking budget: one measured 94.0, then the flip-proof kept us honest

The wrapper caps thinking at 75% of the client's `max_tokens` (32768 → 24,576 thinking
tokens). Two of baseline's math fails died at exactly that ceiling, and raising the request
to `max_tokens 65536` (49k thinking cap) — same sampling, same server, zero downtime —
measured **94.0**:

| Config | terminal | coding | math | ifbench | knowledge | **INDEX** |
|---|---|---|---|---|---|---|
| **prod42** = defaults + `max_tokens 65536` | 100 | 100 | **95** | 75 | 100 | **94.0** |
| baseline (defaults, 32768) | 100 | 100 | 85 | 75 | 100 | 92.0 |

Then we did what one run can't: sampled the two ceiling items 3× per budget
(`prove_flip.py`, receipts in `runs/flip_proof.log`). Result — **the budget is not the
lever**:

- `math/div7sum20`: 2/3 PASS at 24.5k, 2/4 PASS at 49k — a coin flip at **either** budget;
  nearly every run ends AT the cap
- `math/twinprimes`: **0/8 across every config and budget** — near-misses every time
  (123/157/124/130/166/371 vs the true 126); it never converges
- the model's thinking expands to fill whatever budget it gets; pass/fail is decided by
  whether the enumeration converges before the cutoff, not by the budget size

**The honest claims:** (1) keep the served defaults — every sampling alternative lost;
(2) bigger requests are safe headroom (and coding went 14/14 under them after rerunning 4
items that hit an intermittent empty-response server quirk — see `diag_empty.py`), not a
proven quality win; (3) single-run index deltas within **±2 points are noise** on this
battery — given the observed per-item rates, prod42's expected index is ≈ 92.5 (mode 92.0,
range 92–94): the measured 94.0 was the favorable tail, not a guaranteed level.
The prod42 receipts are a documented composite (`make_prod42.py`): math+coding from
the bigbudget run (the only suites whose caps scale with the client's max_tokens — terminal
16,384/turn, ifbench 4,096 and knowledge 8,192 are fixed, so for them the two configs are
identical conditions), and every record keeps its true origin config in `runs/prod42.jsonl`.

### Where the remaining points live

- `math/twinprimes` — never converges in a single pass (0/8 at any budget; near-misses
  every time) — **but see the self-check result below**.
- `ifbench/fivesent`, `ifbench/reverse` — failed in every run: strict sentence counting and
  character-level reversal are systematic weaknesses of this model family, worth 2.5 index
  points each (ifbench has only 8 items) — the biggest single lever left. Notably, `reverse`'s
  reversal itself is usually **correct** — the model wraps it in markdown decoration and
  fails on formatting, the exact skill ifbench measures.

### Measured negative: a "discipline" system prompt hurts more than it helps

`iprompt` = prod42 recipe + a serving-layer instruction-discipline prompt (re-read
constraints, count carefully, work character-by-character). Result: **INDEX 88.7 — coding
collapsed to 11/14** (calculator, num2words, wordbreak all newly failing) while the target
suite didn't move (ifbench 6/8, unchanged). A documented negative: generic discipline
prompting damages code generation and buys nothing on instruction following.

### The real win: a self-check second pass on math

`selfcheck` = prod42 recipe + a second pass where the model re-reads its own solution and
re-checks the arithmetic (`suites/math.py`, `cfg selfcheck`). Full math suite: **19/20** —

- `math/div7sum20`: **PASS** (86,305 thinking tokens across both passes, 321 s)
- `math/twinprimes`: **PASS** — first time ever, after 0/8 single-pass (89,864 tokens, 279 s)
- `math/knightpaths`: FAIL (fast wrong approach; verification can't fix a bad plan)

The second pass effectively doubles the thinking room **and** lets the model catch its own
enumeration slips — the exact failure mode the near-miss answers showed (123/157/124 vs 126).
Rep-sampled (`prove_selfcheck.py`, receipts `runs/selfcheck_proof.log`): on the two hardest
items combined, single-pass **4/16 (25%) → self-check 6/8 (75%)** — div7sum20 4/8→4/4,
twinprimes 0/8→2/4 (its first-ever passes). One-tailed Fisher p≈0.03: a real signal, small
sample. Cost: ~2.3× wall time on hard items (5–6 min each); easy items barely notice —
so the sensible serving pattern is self-check on hard math only, or let the caller opt in.

## Files

- `runner.py` — harness core (chat → grade → append-jsonl, resume-safe: one config = one
  `runs/<config>.jsonl`, `(suite,item)` skip logic so interrupted sweeps resume)
- `configs.py` — sweep arms + the report table (`python -I configs.py baseline,b060,...`)
- `analyze.py` — paired per-item flip comparison between two configs
- `prove_flip.py`, `prove_selfcheck.py` — repeat-sampling proofs (the rigor behind the claims)
- `diag_empty.py` — the controlled A/B that cleared max_tokens in the empty-response investigation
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
