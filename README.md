# Qwen4-35B-A3B on one 16 GB card — 1M context + vision, ~294 tok/s

A complete, receipts-backed serving recipe for running Qwen4-35B-A3B (MoE, 35B
total / ~3B active, native vision, 1M native context) on a single 16 GB RTX 40-class
GPU: **1,048,576-token context, image understanding, ~294 tok/s chat decode**.

Everything here is assembled from public parts (Alibaba's model, a community pack,
the MIT-licensed Basalt-RTX40 engine fork) — the *recipe*, *benchmarks* and *ops
notes* are what this repo adds. All numbers below were measured on one RTX 4080
16 GB and every claim links to a raw file in `results/`.

Our other repo, [strata-sm89-sdraft](https://github.com/MrFadiAi/strata-sm89-sdraft),
covers the Muse-Glimmer engine work with exact sampled speculative drafting.

> Mirrors: GitHub (this repo) · [Hugging Face](https://huggingface.co/MrFadiAi/qwen4-35b-a3b-16gb-recipe) ·
> Muse repo also on [Hugging Face](https://huggingface.co/MrFadiAi/strata-sm89-sdraft)

## The parts (all public)

| Part | What | Source |
|---|---|---|
| Model | Qwen4-35B-A3B — MoE, 35B total / ~3B active, native vision, 1M native context | Alibaba, Apache 2.0 |
| Pack | `Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt` (26.56 GiB, 3.0 bpw, keeps the vision tower) | community pack (florian862-art on HF) |
| Engine | Basalt-RTX40 fork v0.3.19 (upgraded from v0.3.12 after a same-harness A/B) | github.com/FahadAlAlawi/basalt-RTX40 (MIT) |
| Drafter | `--drafter dflash2` (built in) | ships with the engine |

## Get it running (from-zero guide)

**[docs/SETUP.md](docs/SETUP.md)** walks a fresh Windows box through every step:
engine download + install, the cuBLAS-13 DLL gotcha, the pack download command,
first launch, and verification. Ready-made files:

- `examples/serve-1m.cmd` — the launcher (edit two paths, run)
- `examples/basalt_swift_config.json` — the relaxed 262K variant, config-json style
- `scripts/watchdog.vbs` — 5-minute keep-alive watchdog template (simple)
- `swift42/swift_watchdog.ps1` — the watchdog we actually run: scheduled task, checks the
  HTTP port (not just the process) and never double-launches during model load
- `scripts/run_needle.py` — verify 1M recall yourself with the exact needle test below

## The live configuration (one line, that's the whole secret)

```
basalt.exe serve <pack>.basalt
  --kv nvfp4 --max-context 1048576 --kv-resident 20480
  --ple-io direct --drafter dflash2 --vision dynamic
  --allowed-host <your-hostname> --allowed-host <your-hostname:port>
  --port 8080 --reasoning-effort xhigh --alias <your-alias>
```

- `--kv-resident 20480` streams the KV overflow to pinned RAM — required at 1M on a
  16 GB card; dropping it makes the KV pool fully VRAM-resident (fine ≤ 262K).
- `--vision` needs a VALUE on v0.3.19+ (`off|dynamic|cpu|<gpu#>`); bare `--vision` errors.
- `--allowed-host` (repeatable) is what lets a reverse-proxied hostname reach the
  server without tripping its DNS-rebinding protection. Localhost works without it.
- Load: ~40-50 s. Footprint: ~15.3 GiB VRAM, ~3.4 GiB RAM floor — **this config is
  RAM-tight**; the engine self-guards at 2 GiB free and will exit under memory
  pressure from unrelated heavy work (we watched it happen during a big
  compile/publish session on the same box). Keep ~5 GiB RAM headroom or run the
  262K variant (`--max-context 262144`, no `--kv-resident`) which is more relaxed.

## Numbers (same box, official fork harness, 3 passes, warm averages)

Engine upgrade v0.3.12 → v0.3.19 on this exact pack (`results/basalt_upgrade/`):

| Metric | v0.3.12 | v0.3.19 | Δ |
|---|---|---|---|
| Prompt read 32K | 9,208.6 tok/s | 9,873.5 | +7.2% |
| Chat decode | 240.2 ±9.5 | 270.3 ±15.5 | +12.5% |
| Structured/JSON | 535.3 ±8.2 | 601.8 ±5.9 | +12.4% |
| Prose decode | 195.3 ±5.3 | 220.8 ±10.9 | +13.1% |

Probe4 chat mix at 1M context (`results/probes/probe_stq_1m.json`): essay 161.8 /
code 212.2 / list 370.6 / math 433.5 → mean **294.5 tok/s**.

Deep recall at 1M: needle 3/3 FOUND at 27,066 / 54,123 / 107,079 prompt tokens.
Vision end-to-end through a reverse proxy: correct description of a drawn test
image (shapes, colors, embedded text) in ~1 s.

## Context scaling measured: 128K / 512K / 1M — full suite (2026-12-29)

The production config above was pushed through the same needle protocol as the Muse repo
(hidden codes at 10% + 90% depth, unique document per size = cold prefill):

| Context | TTFT | Decode at full ctx | VRAM peak | Recall |
|---|---|---|---|---|
| 128K | **15.3 s** | 244 tok/s | 15.3 GB | ✅ |
| 512K | **2 m 03 s** | 178 tok/s | 15.3 GB | ✅ |
| 1M | **2 m 12 s** (reproduced twice) | 130 tok/s | 15.3 GB (zero growth) | ✅ |

Decode degrades gracefully 294 → 244 → 178 → 130 tok/s as the context fills — no collapse.
The memory story: NVFP4 KV ≈ 2 KB/token → 1M tokens ≈ 2 GB of KV, pinned in RAM by
`--kv-resident 20480`; VRAM never grows. Full method, harness, and raw receipts in
[docs/CONTEXT-SCALING.md](docs/CONTEXT-SCALING.md). Head-to-head with Muse — speed, quality,
memory, and every Muse engine we measured — in one page:
[docs/swift-vs-muse.html](docs/swift-vs-muse.html).

## Can it be made smarter with settings alone? (Swift42 index, 2026-12-30)

The vendor anchor for this model family is 35.7 on the Artificial Analysis Intelligence
Index (Terminal-Bench 4.1: 32.8). We can't run their harness, so we built the same spirit
locally — **Swift42**, an 80-item battery across terminal (agent loop on real bash), coding
(subprocess-graded), math (brute-force-locked keys), instruction-following and knowledge,
every grader machine-checked both ways. Then we swept serving settings against it, paired,
zero downtime:

| Config | Change vs production defaults | INDEX (0–100) |
|---|---|---|
| **baseline** | *(temp 1.0, top_p 0.95, top_k 20, effort xhigh)* | **92.0** |
| + coaching system prompt | temp 0.6 | 89.1 |
| temp 0.3 | | 88.7 |
| temp 0.6 | | 88.1 |
| effort high | | 87.7 (2.1× faster) |

**Every sampling change made it worse — the served defaults are already right.** Raising the
client request to `max_tokens 65536` (the wrapper caps thinking at 75% of it) measured 94.0
once — but a 12-run flip-proof (`runs/flip_proof.log`) showed the two hardest math items are
variance-dominated, not budget-blocked: the model's thinking simply expands to fill whatever
budget it gets, and pass/fail is decided by whether the enumeration converges before the cap.
div7sum20 passes ~half the time at **either** budget (2/3 at 24.5k, 2/4 at 49k); twinprimes
never converged in a single pass, 0/8, near-misses every time. **So the honest claims are:
(1) keep the served defaults — every sampling alternative lost; (2) bigger requests are safe
headroom, not a quality win; (3) single-run index deltas within ±2 points are noise on this
80-item battery.** A "discipline" system prompt measured **worse** (88.7 — it broke three
coding items and moved nothing). The one real quality lever found: a **self-check second
pass on math** — the model re-reads its own solution and re-checks the arithmetic — moved
the two hardest items from **4/16 combined to 6/8** (div7sum20 4/8→4/4, twinprimes 0/8→2/4,
its first-ever passes; p≈0.03), at ~2.3× wall time on hard items only.
Full method, receipts, and the harness to reproduce: [docs/SWIFT42.md](docs/SWIFT42.md) +
`swift42/`, dashboard: [`swift42/swift42_dashboard.html`](swift42/swift42_dashboard.html).

## Ops notes we learned the hard way

- Rollbacks: keep the previous engine directory intact; repointing the launcher is a
  30-second rollback. (v0.3.16 was benched and rolled back — zero gain on this pack;
  v0.3.18/19's Ada tuning DID transfer, +12.5% decode. Pack-specific claims need a
  pack-specific bench: the vendor's "+5.9%" was understated for us.)
- Run the server detached with captured output + a watchdog that revives it
  (`scripts/watchdog.vbs` template, or our production version `swift42/swift_watchdog.ps1`
  as a 5-minute scheduled task — it checks the HTTP port, not just the process, and skips
  relaunch while the engine is still loading).
  Console-window servers die with the window — and engines can also exit silently under
  memory pressure with no log line at all (happened once, the watchdog is the fix).
- Where did the engine gains come from without any pack change? Upstream Ada/sm_89
  tuning (W4A4 INT8 prefill path, adaptive draft-expert cache) — i.e. engine updates
  can be free speed on old hardware; re-bench after every update.
