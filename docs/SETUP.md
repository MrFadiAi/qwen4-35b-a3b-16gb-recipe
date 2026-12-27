# From-zero setup — Windows, one 16 GB RTX 40 card

Everything needed to go from a fresh Windows box to the exact 1M-context + vision
server this repo's numbers were measured on. Hands-on time is ~30 minutes plus
download time (~28 GB pack, ~106 MB engine).

Target: **NVIDIA RTX 40-series GPU with 16 GB VRAM** (RTX 4080 measured here).
32 GB system RAM strongly recommended — the 1M config streams KV overflow into
pinned RAM and wants ~5 GiB free while running. ~30 GB free disk.

## 0. Install uv

The engine manages its Python bits with [uv](https://docs.astral.sh/uv/); no
system Python needed.

```powershell
winget install astral-sh.uv
```

Open a **new** terminal afterwards and check `uv --version`.

## 1. Download and install the engine (Basalt-RTX40 v0.3.19)

```powershell
# https://github.com/FahadAlAlawi/basalt-RTX40 (MIT) — v0.3.19 windows-x64 asset:
#   https://github.com/FahadAlAlawi/Basalt-RTX40/releases/download/Basalt-RTX40-v0.3.19/basalt-rtx40-v0.3.19-windows-x64.zip
```

Download the zip (≈106 MB), **Extract All**, and open a terminal in the folder
that contains `bin`, `serve`, `pyproject.toml` and `uv.lock` together. Then:

```powershell
uv sync                       # creates .venv — leave it in place
.\bin\basalt.exe doctor       # should pass all checks
```

Newer releases are fine too — but **re-run your own benchmark after any engine
upgrade** (pack-specific claims need a pack-specific bench; see
`results/basalt_upgrade/` for how much a free engine update moved this pack).

## 2. cuBLAS 13 DLLs — the one gotcha the engine leaves to you

`basalt.exe doctor` failing on a missing cuBLAS DLL is expected on a fresh
machine. Two small pip packages supply the exact DLLs; then their folder must be
on `PATH` **for every terminal/launcher that starts the engine**:

```powershell
pip install --user nvidia-cublas-cu13 nvidia-cuda-nvrtc-cu13
```

Add to PATH (GUI: Start → "Edit the system environment variables" →
Environment Variables → user `Path` → New):

```
%APPDATA%\Python\Python312\site-packages\nvidia\cu13\bin\x86_64
```

Reopen terminals after changing PATH. `examples/serve-1m.cmd` also prepends this
folder itself, so the launcher works even in a terminal without the change.

## 3. Download the pack

The pack used for every number in this repo (3.0 bpw, keeps the vision tower,
Apache 2.0, from florian862-art on Hugging Face):

```powershell
uv tool run --from huggingface-hub hf download florian862-art/Qwen4-35B-A3B-STQ-Basalt Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt --local-dir C:\models
```

Verify the download (compare with the `.sha256` file next to it on HF):

```powershell
certutil -hashfile C:\models\Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt SHA256
```

Other variants in the same repo, for other cards (same flags, slower/less
capable on smaller cards — only the 16 GB variant is receipts-backed here):

| File | Size | Card |
|---|---|---|
| `Qwen4-35B-A3B-STQ-2.000bpw-6GB-8GB.basalt` | 22.8 GiB | 6-8 GB |
| `Qwen4-35B-A3B-STQ-2.500bpw-8GB.basalt` | 24.7 GiB | 8 GB |
| `Qwen4-35B-A3B-STQ-2.750bpw-12GB.basalt` | 25.6 GiB | 12 GB |
| `Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt` | 26.6 GiB | **16 GB (this repo)** |
| `Qwen4-35B-A3B-STQ-4.000bpw-24GB.basalt` | 30.3 GiB | 24 GB |

## 4. First launch

Edit `examples/serve-1m.cmd`: fix the engine folder path and the pack path to
match your machine, and set `--allowed-host` only if you reach the server
through a proxy/hostname (localhost needs nothing — drop both flags). Then:

```powershell
.\examples\serve-1m.cmd
```

Load takes ~40-50 s. Check it came up:

```powershell
curl http://127.0.0.1:8080/v1/models
```

`http://127.0.0.1:8080` in a browser also shows the engine's built-in web
console. Output is captured to `swift_1m.log` next to the launcher.

The command line, flag by flag, is documented in the README ("The live
configuration"). The relaxed 262K variant (no KV streaming, lower RAM pressure)
is `examples/basalt_swift_config.json` + any config-json launch.

## 5. Verify it's the real thing

Long-context recall — hides a code in filler text at three depths (~27K / 54K /
107K prompt tokens) and checks the model actually finds it:

```powershell
python scripts\run_needle.py        # expect: FOUND x3
```

Then sanity-check speed and vision against the README numbers: chat decode
should land near ~270-300 tok/s on the same card class, and sending an image
through `/v1/chat/completions` (image_url with a data URL or file) should
return a real description.

## 6. Keep it alive (production)

- Start the server detached with output captured (`examples/serve-1m.cmd` does
  this via its log redirect) — a console-window server dies with the window.
- Put a watchdog in `shell:startup` (copy `scripts/watchdog.vbs`, edit the
  launcher path inside first). It checks every 5 minutes whether the engine is
  alive and relaunches it if not, then waits 2 minutes for the model to load.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `doctor` / launch: missing cuBLAS DLL | Step 2 — PATH entry, then reopen terminal |
| Launch errors on `--vision` | v0.3.18+ needs a value: `--vision dynamic` (bare flag errors) |
| 403 through a reverse proxy/hostname | `--allowed-host <host>` (repeatable; add once with `:port` too) — DNS-rebinding protection |
| Engine exits on its own under load | RAM guard at 2 GiB free — free up RAM or run the 262K variant |
| VRAM won't fit on a smaller card | Use a smaller pack variant (table above); flags unchanged |
| Want remote access from other devices | Only through a VPN/tunnel you control (Tailscale/WireGuard etc.) — never port-forward the raw port to the internet |

## Rollback and upgrades

Keep the previous engine directory intact; repointing the launcher path is a
30-second rollback. When you try a newer engine, re-run the same benchmark on
the same pack before trusting it — see `results/basalt_upgrade/` for the
harness and the A/B this repo recorded (v0.3.12 → v0.3.19: +12.5% decode for
free, but an intermediate release gave zero on this pack).
