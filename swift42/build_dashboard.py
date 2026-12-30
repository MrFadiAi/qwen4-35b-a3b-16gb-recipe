"""Build swift42_dashboard.html from runs/*.jsonl. Run after sweeps complete:
python -I build_dashboard.py [config1 config2 ...]   (default: all CONFIGS with data)
"""
import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
SUITES = ["terminal", "coding", "math", "ifbench", "knowledge"]
SUITE_LABELS = {
    "terminal": "Terminal (agent + shell)",
    "coding": "Coding (hidden tests)",
    "math": "Math (brute-force keys)",
    "ifbench": "Instruction following",
    "knowledge": "Knowledge (MCQ)",
}
# validated dark categorical slots 1-8 (dataviz palette.md — adjacent-pair gates pass for bars)
COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
SURFACE = "#191919"
TEXT1, TEXT2 = "#efefef", "#9c9c9c"
GRID = "#2e2e2e"

def load(config):
    path = os.path.join(BASE, "runs", config + ".jsonl")
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    out[(r["suite"], r["item"])] = r
                except Exception:
                    pass
    return out

def stats(config):
    d = load(config)
    per, meta = {}, {"think": 0, "wall": 0}
    for s in SUITES:
        items = [v for (su, _), v in d.items() if su == s]
        if items:
            per[s] = (100.0 * sum(1 for v in items if v.get("pass") is True) / len(items),
                      sum(1 for v in items if v.get("pass") is True), len(items))
            meta["think"] += sum(v.get("reasoning_tokens", 0) for v in items)
            meta["wall"] += sum(v.get("wall_s", 0) or 0 for v in items)
    idx = round(sum(v[0] for v in per.values()) / len(per), 1) if len(per) == len(SUITES) else None
    return per, idx, meta

def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")

def build(configs):
    data = {}
    for c in configs:
        per, idx, meta = stats(c)
        if per:
            data[c] = (per, idx, meta)
    configs = [c for c in configs if c in data]
    if not configs:
        print("no data yet"); return

    # ---------- grouped bar SVG (one axis, 5 groups x N series) ----------
    W, H = 860, 380
    ML, MR, MT, MB = 56, 16, 14, 66
    plotw, ploth = W - ML - MR, H - MT - MB
    ymax = 100.0
    def yv(v): return MT + ploth * (1 - v / ymax)
    ngrp = len(SUITES)
    nser = len(configs)
    gap_grp = 26
    grp_w = (plotw - gap_grp * (ngrp - 1)) / ngrp
    bar_w = grp_w / nser
    bar_gap = 2  # surface gap between adjacent fills
    bars, labels, ticks = [], [], []
    for gi, s in enumerate(SUITES):
        gx = ML + gi * (grp_w + gap_grp)
        for si, c in enumerate(configs):
            per, idx, meta = data[c]
            if s not in per:
                continue  # no bar for a suite this config didn't run
            v = per[s][0]
            bx = gx + si * bar_w + bar_gap / 2
            bw = bar_w - bar_gap
            bh = max(1.5, MT + ploth - yv(v))
            r = min(4, bw / 2)
            bars.append(f'<rect x="{bx:.1f}" y="{yv(v):.1f}" width="{bw:.1f}" height="{bh:.1f}" '
                        f'rx="{r:.1f}" fill="{COLORS[si % len(COLORS)]}" '
                        f'class="bar" data-tip="{esc(c)} / {esc(SUITE_LABELS[s])}: {v:.0f} '
                        f'({per[s][1] if s in per else 0}/{per[s][2] if s in per else 0})"/>')
        labels.append(f'<text x="{gx + grp_w/2:.1f}" y="{MT + ploth + 20}" text-anchor="middle" '
                      f'fill="{TEXT2}" font-size="12">{esc(SUITE_LABELS[s].split(" (")[0])}</text>')
    for t in range(0, 101, 25):
        ticks.append(f'<line x1="{ML}" y1="{yv(t):.1f}" x2="{ML + plotw}" y2="{yv(t):.1f}" '
                     f'stroke="{GRID}" stroke-width="1"/>'
                     f'<text x="{ML - 8}" y="{yv(t) + 4:.1f}" text-anchor="end" fill="{TEXT2}" '
                     f'font-size="11">{t}</text>')

    # ---------- tiles ----------
    tiles = []
    for si, c in enumerate(configs):
        per, idx, meta = data[c]
        tiles.append(f'''
      <div class="tile">
        <div class="tile-name"><span class="dot" style="background:{COLORS[si % len(COLORS)]}"></span>{esc(c)}</div>
        <div class="tile-idx">{idx if idx is not None else "…"}</div>
        <div class="tile-sub">Swift42 index</div>
        <div class="tile-meta">{meta['think']:,} think tok · {meta['wall']:.0f}s wall</div>
      </div>''')

    # ---------- table ----------
    rows = []
    head = "<tr><th>suite</th>" + "".join(f"<th>{esc(c)}</th>" for c in configs) + "</tr>"
    for s in SUITES:
        cells = []
        for c in configs:
            per = data[c][0]
            if s in per:
                cells.append(f"<td>{per[s][1]}/{per[s][2]} = {per[s][0]:.1f}</td>")
            else:
                cells.append("<td>—</td>")
        rows.append(f"<tr><td>{esc(SUITE_LABELS[s])}</td>{''.join(cells)}</tr>")
    foot_cells = []
    for c in configs:
        idx = data[c][1]
        foot_cells.append(f"<td><b>{idx if idx is not None else '…'}</b></td>")
    rows.append(f"<tr class='idxrow'><td><b>INDEX (mean)</b></td>{''.join(foot_cells)}</tr>")

    legend = "".join(
        f'<span class="lg"><span class="dot" style="background:{COLORS[i % len(COLORS)]}"></span>{esc(c)}</span>'
        for i, c in enumerate(configs))

    html = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Swift42 index — Swift serving-parameter sweep</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ background:{SURFACE}; color:{TEXT1};
        font: 14px/1.45 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        margin: 0; padding: 28px 34px; }}
  h1 {{ font-size: 19px; margin: 0 0 2px; }}
  h2 {{ font-size: 15px; color:{TEXT1}; margin: 26px 0 10px; }}
  .sub {{ color:{TEXT2}; font-size: 12.5px; margin-bottom: 18px; }}
  .tiles {{ display: flex; gap: 14px; flex-wrap: wrap; }}
  .tile {{ border: 1px solid {GRID}; border-radius: 10px; padding: 12px 18px; min-width: 150px; }}
  .tile-name {{ font-size: 13px; color:{TEXT1}; }}
  .dot {{ display: inline-block; width: 9px; height: 9px; border-radius: 3px; margin-right: 6px; }}
  .tile-idx {{ font-size: 34px; font-weight: 650; margin-top: 6px; }}
  .tile-sub {{ color:{TEXT2}; font-size: 11.5px; }}
  .tile-meta {{ color:{TEXT2}; font-size: 11.5px; margin-top: 6px; }}
  .legend {{ display:flex; gap: 18px; margin: 4px 0 8px; }}
  .lg {{ color:{TEXT2}; font-size: 12px; }}
  svg {{ display: block; }}
  .bar {{ opacity: 0.92; }}
  .bar:hover {{ opacity: 1; stroke: {TEXT1}; stroke-width: 1; }}
  #tip {{ position: fixed; background: #262626; color:{TEXT1}; border: 1px solid {GRID};
        padding: 6px 9px; border-radius: 6px; font-size: 12px; pointer-events: none;
        opacity: 0; transition: opacity .08s; max-width: 320px; }}
  table {{ border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ text-align: right; padding: 5px 12px; border-bottom: 1px solid {GRID}; }}
  th:first-child, td:first-child {{ text-align: left; }}
  th {{ color:{TEXT2}; font-weight: 500; }}
  tr.idxrow td {{ color:{TEXT1}; }}
  .note {{ color:{TEXT2}; font-size: 11.5px; max-width: 760px; }}
</style>
</head>
<body>
<h1>Swift42 index — Swift serving-parameter sweep</h1>
<div class="sub">One RTX 4080 · Swift (Qwen4-35B-A3B, Basalt-RTX40 wrapper) · 80 items across 5 suites,
every score programmatically verified · {esc(json.dumps({"configs": configs})) and ""}sweep of 2026-12-30</div>
<div class="tiles">{''.join(tiles)}</div>

<h2>Suite scores (0–100, % of items passed)</h2>
<div class="legend">{legend}</div>
<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img"
     aria-label="Suite scores per configuration">
  {''.join(ticks)}
  {''.join(bars)}
  {''.join(labels)}
</svg>
<div class="note" style="margin-top:8px">Bars are % of items passed per suite (n shown in tooltip
and table). INDEX = unweighted mean of the five suite scores — an AA-Intelligence-Index-style
composite measured on our own 80-item suite; absolute value is NOT comparable to Artificial
Analysis's published 35.7 for the base family, only the deltas between configs are the finding.</div>

<h2>Table view</h2>
<table>
  {head}
  {''.join(rows)}
</table>

<h2>Method (receipts)</h2>
<div class="note">
  <b>Terminal (14)</b> — model drives a real Git Bash sandbox through a run_command tool
  (agent loop, max 40 commands, must end with FINAL:); graders recompute ground truth from the
  generated inputs. <b>Coding (14)</b> — LiveCodeBench-style problems; last solution fence defining
  the required symbol is extracted and run against hidden tests. <b>Math (20)</b> — exact-integer
  problems; every answer key locked by an independent brute-force verifier. <b>Instruction
  following (8)</b> — programmatic format checkers (JSON schema, constraints, tables, CSV).
  <b>Knowledge (24)</b> — 4-option MCQ, letter-exact grading.<br><br>
  Configs: <b>baseline</b> = production defaults (temp 1.0, top_p 0.95, top_k 20, xhigh effort);
  <b>b060</b> = temp 0.6 (Qwen thinking-mode recommendation); <b>b030</b> = temp 0.3;
  <b>sprompt</b> = temp 0.6 + expert system prompt; <b>effhigh</b> = temp 0.6, effort high;
  <b>prod42</b> = the production recipe: defaults + clients send max_tokens 65536 (raises the
  wrapper's 75% thinking cap 24.5k → 49k). Composite receipts: math+coding from the bigbudget
  run (the only suites the budget binds — their caps scale with max_tokens), terminal/ifbench/
  knowledge from baseline (fixed per-suite caps, identical conditions). Each record keeps its
  true origin config in runs/prod42.jsonl.
  All served by the SAME production wrapper — no restarts, no downtime. Raw per-item receipts:
  runs/&lt;config&gt;.jsonl in the swift42 harness folder.
</div>
<script>
  const tip = document.getElementById('tip') || (() => {{
    const t = document.createElement('div'); t.id = 'tip'; document.body.appendChild(t); return t;
  }})();
  document.querySelectorAll('.bar').forEach(el => {{
    el.addEventListener('mousemove', e => {{
      tip.textContent = el.dataset.tip;
      tip.style.left = (e.clientX + 14) + 'px';
      tip.style.top = (e.clientY - 10) + 'px';
      tip.style.opacity = 1;
    }});
    el.addEventListener('mouseleave', () => tip.style.opacity = 0);
  }});
</script>
</body>
</html>'''
    out = os.path.join(BASE, "swift42_dashboard.html")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print("wrote", out, "for configs:", ", ".join(configs))

if __name__ == "__main__":
    args = sys.argv[1:] or ["baseline", "b060", "b030", "sprompt", "effhigh"]
    build(args)
