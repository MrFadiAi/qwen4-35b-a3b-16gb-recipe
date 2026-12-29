# Context scaling: Swift (Qwen4-35B-A3B) on an RTX 4080 16 GB — 128K / 512K / 1M measured

**Date:** 2026-12-29 · **Server:** the live production configuration from this repo's README
(Basalt-RTX40 v0.3.19, `--max-context 1048576 --kv-resident 20480 --kv nvfp4 --ple-io direct --drafter dflash2`)
· Windows 11, driver 610.88, 32 GB RAM.

Interactive charts: [swift_ctx_dashboard.html](swift_ctx_dashboard.html) ·
unified Swift-vs-Muse comparison: [swift-vs-muse.html](swift-vs-muse.html).

## Method

Same needle protocol as the Muse repo's bench
([strata-sm89-sdraft/docs/CONTEXT-SCALING.md](https://github.com/MrFadiAi/strata-sm89-sdraft/blob/main/docs/CONTEXT-SCALING.md)),
run against the untouched production server:

- **Prompt:** a deterministic filler document with two hidden `CODE-<tag>-A/B` access codes at **10% and 90% depth**.
- **Every size uses a unique document** (unique RNG seed) so prefills are cold — a first pass that reused one seed
  showed cross-request prefix-timing artifacts and its TTFTs were discarded (its recall results stand). A warm-probe
  re-fire plus generation re-prefills confirmed the engine does **no cross-request KV reuse** (`cached_tokens: 0` is
  truthful).
- **TTFT** = first streamed token. **Decode** = completion tokens ÷ (total − TTFT), measured twice per size:
  on the short needle answer and on a 1,200-token generation after the full context is loaded.
- **VRAM/RAM** sampled every 2 s (nvidia-smi + `GlobalMemoryStatusEx`); peaks reported.

## Results (cold)

| Context | Prompt tokens | TTFT | Prefill rate | Decode (needle) | Decode (1,200-tok gen) | VRAM peak | RAM peak | Recall 10%/90% |
|---|---|---|---|---|---|---|---|---|
| **128K** | 127,726 | **15.3 s** | 8,335 tok/s | 311 tok/s | **244 tok/s** | 15.3 GB | 29.6 GB | ✅ |
| **512K** | 510,532 | **2 m 03 s** | 4,159 tok/s | 194 tok/s | **178 tok/s** | 15.3 GB | 29.2 GB | ✅ |
| **1M** | 1,020,790 | **2 m 12 s** | 7,733 tok/s | 214 tok/s | **130 tok/s** | 15.3 GB | 29.2 GB | ✅ |

RAM peaks are absolute on a 32 GB box (baseline 27.4–28.1 GB in use) — the engine adds **~1–2 GB total**.

## Findings

- **1M tokens read in 132 seconds** — reproduced at 131.85 s and 132.01 s across two independent runs.
- **No decode collapse:** chat decode degrades gracefully 294 → 244 → 178 → 130 tok/s as the context fills.
  Compare Muse on the same card: 164 → 84 → **2.7** tok/s with an 11 h 13 m prefill at 1M.
- **Why the memory doesn't explode:** NVFP4 KV is ≈ 2 KB/token — 1M tokens ≈ **2 GB of KV**, which fits pinned RAM
  (`--kv-resident 20480` streams the overflow). The VRAM pool stays flat at 15,290 MiB from 10K to 1M.
- **Prefill rate is non-monotonic** (512K slower per token than 1M) — reproducible engine behavior, ±12% run
  variance at 512K, not a cache effect.
- **Recall 4/4 sizes**, reasoning tiny (45–92 tokens): the model reads, finds, answers.
- **vs Muse (identical protocol, identical card):** 306× faster reading 1M, 48× faster decode at 1M, and Swift
  passes recall at every size while Muse fails at exactly 128K (non-monotonic quirk, reproduced with fp16 KV —
  not a KV-quant artifact). See the unified comparison: [swift-vs-muse.html](swift-vs-muse.html).

## Receipts

`results/ctx_scaling/` — v1 + v2 result JSONs, per-size raw usage, both run logs.
Harnesses: [`scripts/bench_ctx_scaling_swift.py`](../scripts/bench_ctx_scaling_swift.py) (v1) and
[`scripts/bench_ctx_scaling_swift2.py`](../scripts/bench_ctx_scaling_swift2.py) (v2, the clean one).
