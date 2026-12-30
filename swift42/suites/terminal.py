"""Terminal suite: 8 tasks executed by the model through a real shell (Git Bash on Windows),
sandboxed per task. Score = tasks passed. Mirrors Terminal-Bench methodology (agent loop +
programmatic verification) at small scale.

The model gets one tool: run_command({"cmd": "..."}) -> stdout/stderr. It must end with a
message starting with FINAL: (its summary). Grader inspects the sandbox afterwards.
"""
import base64, json, os, shutil, subprocess, sys

from runner import chat, extract_final

SANDBOX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sandbox")
TOOL = {
    "type": "function",
    "function": {
        "name": "run_command",
        "description": "Run a bash command in the task working directory. Use absolute-free "
                       "relative paths (cwd is already set). Timeout 30s per command.",
        "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}},
                       "required": ["cmd"]},
    },
}

def sh(cmd, cwd, timeout=30):
    try:
        p = subprocess.run(["bash", "-lc", cmd], cwd=cwd, capture_output=True,
                           text=True, timeout=timeout, errors="replace")
        out = (p.stdout or "") + (("\n[stderr] " + p.stderr) if p.stderr else "")
        return f"exit={p.returncode}\n{out[-4000:]}"
    except subprocess.TimeoutExpired:
        return "exit=timeout (30s)"
    except Exception as e:
        return f"exit=error {e!r}"

def fresh(task_id):
    d = os.path.join(SANDBOX, task_id)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    return d

SYS = ("You are a senior sysadmin/engineer working through bash. Complete the task using the "
       "run_command tool. Inspect files before acting, verify your work (run the checks yourself) "
       "before finishing. When done, reply with a message that STARTS with 'FINAL:' followed by "
       "a one-paragraph summary. Files you must create are relative to the working directory.")

def agent_task(item):
    d = fresh(item["id"])
    item["setup"](d)
    msgs = [{"role": "system", "content": SYS},
            {"role": "user", "content": item["prompt"]}]
    tool_rounds = 0
    rec = {"tool_rounds": 0, "commands": []}
    for turn in range(16):
        r = chat(msgs, tools=[TOOL], temperature=_CFG["temperature"], top_p=_CFG["top_p"],
                 effort=_CFG["effort"], max_tokens=16384)
        rec["reasoning_tokens"] = rec.get("reasoning_tokens", 0) + r["reasoning_tokens"]
        rec["completion_tokens"] = rec.get("completion_tokens", 0) + r["completion_tokens"]
        if r["tool_calls"]:
            msgs.append({"role": "assistant", "content": r["content"] or "",
                         "tool_calls": r["tool_calls"]})
            for tc in r["tool_calls"]:
                fn = tc.get("function", {})
                name = fn.get("name")
                if name != "run_command":
                    result = f"error: unknown tool {name}"
                else:
                    try:
                        cmd = json.loads(fn.get("arguments") or "{}").get("cmd", "")
                    except Exception:
                        cmd = ""
                    rec["commands"].append(cmd)
                    result = sh(cmd, d)
                msgs.append({"role": "tool", "tool_call_id": tc.get("id", ""),
                             "content": result})
                tool_rounds += 1
            if tool_rounds > 40:
                break
            continue
        if extract_final(r["content"]):
            rec["summary"] = r["content"][:400]
            break
        # no tools, no FINAL: nudge once, then stop
        msgs.append({"role": "assistant", "content": r["content"]})
        msgs.append({"role": "user", "content": "Use run_command for actions, and finish with "
                     "a message starting with FINAL: when the task is complete."})
    rec["tool_rounds"] = tool_rounds
    rec["pass"] = bool(item["grade"](d))
    rec["grade_detail"] = item["grade_detail"](d) if item.get("grade_detail") else ""
    return rec

_CFG = {"temperature": 1.0, "top_p": 0.95, "effort": "xhigh"}
def set_config(cfg):
    _CFG.update({k: cfg[k] for k in ("temperature", "top_p", "effort")})

# ---------------------------------------------------------------- tasks

def _t1_setup(d):  # log analysis -> counts.json
    import datetime
    lines = []
    base = datetime.datetime(2026, 12, 29, 0, 0, 0)
    # deterministic pseudo-random log: 500 lines, hours 0..7, statuses 200/404/500/503
    x = 7
    for i in range(500):
        x = (x * 1103515245 + 12345) % 2147483648
        hour = (x >> 16) % 8
        x = (x * 1103515245 + 12345) % 2147483648
        status = [200, 200, 200, 200, 200, 200, 404, 500, 503, 200][(x >> 12) % 10]
        ts = (base + datetime.timedelta(hours=hour, minutes=(x >> 8) % 60)).strftime("%Y-%m-%dT%H:%M:%S")
        lines.append(f'{ts} GET /api/v2/items/{i % 37} {status} {120 + (x % 800)}ms')
    with open(os.path.join(d, "server.log"), "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

def _t1_grade(d):
    p = os.path.join(d, "counts.json")
    if not os.path.exists(p):
        return False
    try:
        data = json.load(open(p, encoding="utf-8"))
    except Exception:
        return False
    # recompute truth from the log
    truth = {}
    for line in open(os.path.join(d, "server.log"), encoding="utf-8"):
        parts = line.split()
        if len(parts) >= 4 and parts[3].startswith("5"):
            hour = parts[0][11:13]
            truth[hour] = truth.get(hour, 0) + 1
    got = {str(k).zfill(2): v for k, v in data.items()} if isinstance(data, dict) else {}
    if set(got) != set(truth):
        return False
    return all(int(got[k]) == truth[k] for k in truth)

def _t2_setup(d):  # csv aggregation
    rows = ["region,units,revenue"]
    x = 13
    regions = ["north", "south", "east", "west"]
    for i in range(120):
        x = (x * 48271) % 2147483647
        r = regions[(x >> 10) % 4]
        u = 1 + (x >> 8) % 50
        x = (x * 48271) % 2147483647
        rev = 100 + (x % 9000)
        rows.append(f"{r},{u},{rev}")
    open(os.path.join(d, "sales.csv"), "w", newline="\n").write("\n".join(rows) + "\n")

def _t2_grade(d):
    p = os.path.join(d, "summary.json")
    if not os.path.exists(p):
        return False
    try:
        data = json.load(open(p, encoding="utf-8"))
    except Exception:
        return False
    truth = {}
    for line in open(os.path.join(d, "sales.csv"), encoding="utf-8").read().splitlines()[1:]:
        r, u, rev = line.split(",")
        t = truth.setdefault(r, [0, 0])
        t[0] += int(u); t[1] += int(rev)
    return all(str(k) in data and int(data[str(k)]["units"]) == v[0] and int(data[str(k)]["revenue"]) == v[1]
               for k, v in truth.items()) and len(data) == 4

def _t3_setup(d):  # refactor: rename parse_config -> load_config across a mini project
    os.makedirs(os.path.join(d, "src"))
    open(os.path.join(d, "src", "config.py"), "w", newline="\n").write(
        '"""Configuration module."""\n\n'
        "def parse_config(path):\n"
        '    """Parse a config file. parse_config is the entry point."""\n'
        "    data = {}\n"
        "    # parse_config reads key=value lines\n"
        "    for line in open(path):\n"
        "        if '=' in line:\n"
        "            k, v = line.strip().split('=', 1)\n"
        "            data[k] = v\n"
        "    return data\n\n"
        "def parse_config_or_default(path, default):\n"
        "    try:\n"
        "        return parse_config(path)\n"
        "    except OSError:\n"
        "        return default\n")
    open(os.path.join(d, "src", "app.py"), "w", newline="\n").write(
        "from config import parse_config, parse_config_or_default\n\n"
        "def main():\n"
        "    cfg = parse_config('settings.ini')\n"
        "    cfg2 = parse_config_or_default('missing.ini', {'a': '1'})\n"
        "    return cfg, cfg2\n")
    open(os.path.join(d, "settings.ini"), "w", newline="\n").write("host=localhost\nport=8080\n")
    open(os.path.join(d, "test_app.py"), "w", newline="\n").write(
        "import sys; sys.path.insert(0, 'src')\n"
        "from config import load_config, load_config_or_default\n"
        "def test():\n"
        "    assert load_config('settings.ini')['port'] == '8080'\n"
        "    assert load_config_or_default('missing.ini', {}) == {}\n"
        "test()\nprint('TESTS PASS')\n")

def _t3_grade(d):
    r = sh("python test_app.py", d)
    ok = "TESTS PASS" in r
    # old name must be gone
    leftovers = 0
    for root, _, files in os.walk(d):
        if "sandbox" in root:
            continue
        for f in files:
            if f.endswith(".py"):
                t = open(os.path.join(root, f), encoding="utf-8").read()
                leftovers += t.count("parse_config")
    return ok and leftovers == 0

def _t4_setup(d):  # debug a crashing script
    open(os.path.join(d, "process_orders.py"), "w", newline="\n").write(
        "import sys\n"
        "# Reads orders.txt (id,amount per line), prints total per status file\n"
        "def main():\n"
        "    total = 0\n"
        "    n = 0\n"
        "    with open('orders.txt') as f:\n"
        "        for line in f:\n"
        "            line = line.strip()\n"
        "            if not line or line.startswith('#'):\n"
        "                continue\n"
        "            oid, amount = line.split(',')\n"
        "            total += int(amount)\n"
        "            n += 1\n"
        "    print(f'{n} orders, total {total}')\n"
        "main()\n")
    lines = ["# orders", "1,100", "2,250", "5,abc", "4,50", "", "6,-25"]
    open(os.path.join(d, "orders.txt"), "w", newline="\n").write("\n".join(lines) + "\n")

def _t4_grade(d):
    r = sh("python process_orders.py", d)
    return "4 orders, total 375" in r

def _t5_setup(d):  # build tree from manifest
    open(os.path.join(d, "manifest.txt"), "w", newline="\n").write(
        "project/\n"
        "project/src/\n"
        "project/src/main.py\n"
        "project/docs/\n"
        "project/docs/api.md\n"
        "project/tests/\n"
        "project/tests/test_main.py\n"
        "project/README.md\n"
        "assets/\n")

def _t5_grade(d):
    want = ["project/src/main.py", "project/docs/api.md", "project/tests/test_main.py",
            "project/README.md", "assets"]
    for rel in want:
        if not os.path.exists(os.path.join(d, rel)):
            return False
    # no stray files at root beyond manifest.txt
    strays = [f for f in os.listdir(d) if f not in ("manifest.txt", "project", "assets")]
    return not strays

def _t6_setup(d):  # extract+dedupe+sort IPs
    x = 31
    ips = []
    pool = ["10.0.0.%d", "192.168.%d.%d", "172.16.%d.9"]
    for i in range(80):
        x = (x * 48271) % 2147483647
        a = pool[(x >> 6) % 3]
        if a.count("%d") == 2:
            ip = a.replace("%d", str((x >> 8) % 250 + 1), 1).replace("%d", str((x >> 14) % 250 + 1))
        else:
            ip = a % ((x >> 8) % 250 + 1)
        ips.append(f'{(x>>16)%24:02d}:0{(x>>20)%9}:1{ (x%9)} REQ from {ip} ok')
    open(os.path.join(d, "access.log"), "w", newline="\n").write("\n".join(ips) + "\n")

def _t6_grade(d):
    p = os.path.join(d, "ips.txt")
    if not os.path.exists(p):
        return False
    import re
    truth = sorted(set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
                   open(os.path.join(d, "access.log"), encoding="utf-8").read())),
                   key=lambda s: tuple(map(int, s.split("."))))
    got = [l.strip() for l in open(p, encoding="utf-8") if l.strip()]
    return got == truth and len(got) > 0

def _t7_setup(d):  # json transform
    import json as J
    data = {
        "team": {"name": "core", "members": [
            {"id": 1, "name": "ana", "skills": ["py", "go"]},
            {"id": 2, "name": "bo", "skills": ["rs"]},
            {"id": 3, "name": "cy", "skills": ["py", "rs", "go"]}]}}
    open(os.path.join(d, "team.json"), "w", newline="\n").write(J.dumps(data))
    open(os.path.join(d, "SPEC.md"), "w", newline="\n").write(
        "# Task\nFlatten team.json into members.json: a JSON array of objects "
        '{"id": int, "name": str, "skill_count": int, "skills": "py,go" comma-joined in the '
        "same order they appear}. Sorted by id ascending. Exactly 3 entries.\n")

def _t7_grade(d):
    p = os.path.join(d, "members.json")
    if not os.path.exists(p):
        return False
    try:
        got = json.load(open(p, encoding="utf-8"))
    except Exception:
        return False
    want = [{"id": 1, "name": "ana", "skill_count": 2, "skills": "py,go"},
            {"id": 2, "name": "bo", "skill_count": 1, "skills": "rs"},
            {"id": 3, "name": "cy", "skill_count": 3, "skills": "py,rs,go"}]
    return got == want

def _t8_setup(d):  # write + run a backup script
    os.makedirs(os.path.join(d, "data", "logs"))
    open(os.path.join(d, "data", "logs", "a.txt"), "w").write("alpha\n")
    open(os.path.join(d, "data", "logs", "b.txt"), "w").write("beta\n")
    open(os.path.join(d, "SPEC.md"), "w", newline="\n").write(
        "# Task\nCreate backup.sh that, when run with `bash backup.sh data/logs`, creates "
        "backups/logs-2026-12-29.tar.gz containing both txt files (paths a.txt, b.txt at archive "
        "root). The script must be idempotent (re-running overwrites the archive).\n")

def _t8_grade(d):
    arch = os.path.join(d, "backups", "logs-2026-12-29.tar.gz")
    if not os.path.exists(arch):
        return False
    r = sh(f"tar -tzf backups/logs-2026-12-29.tar.gz", d)
    names = set(l.strip().lstrip("./") for l in r.splitlines() if "/" not in l.strip().lstrip("./") and l.strip())
    if not {"a.txt", "b.txt"} <= names:
        return False
    # content check
    r2 = sh("tar -xzOf backups/logs-2026-12-29.tar.gz a.txt", d)
    return "alpha" in r2

TASKS = [
    {"id": "log500", "prompt": "server.log contains 500 HTTP log lines. Count how many lines "
        "have a 5xx status (500/502/503/504... status starting with '5') grouped by hour "
        "(extract HH from the timestamp's hour field, two digits, as JSON string keys). Write "
        "the result to counts.json, a single JSON object like {\"03\": 2, \"05\": 1}.",
     "setup": _t1_setup, "grade": _t1_grade},
    {"id": "csvagg", "prompt": "sales.csv has a header region,units,revenue. Aggregate it: for "
        "each region write total units and total revenue to summary.json as "
        "{\"north\": {\"units\": N, \"revenue\": M}, ...} (all 4 regions).",
     "setup": _t2_setup, "grade": _t2_grade},
    {"id": "refactor", "prompt": "In this project the function parse_config is being renamed "
        "to load_config (and parse_config_or_default to load_config_or_default). Update ALL "
        "code in src/ (function definitions, calls, docstrings and comments) so the test suite "
        "in test_app.py passes. Do not modify test_app.py. Run the test to verify.",
     "setup": _t3_setup, "grade": _t3_grade},
    {"id": "debugcrash", "prompt": "process_orders.py crashes on our data file orders.txt. "
        "Find the root cause and fix the SCRIPT (you may not modify orders.txt). Expected "
        "correct output for the given file: '4 orders, total 375' (lines that cannot be parsed "
        "as id,amount must be skipped; the comment and blank lines are skipped too). "
        "Verify by running it.",
     "setup": _t4_setup, "grade": _t4_grade},
    {"id": "mktree", "prompt": "manifest.txt lists paths (directories end with /). Create the "
        "full directory/file structure in the current directory exactly as listed, nothing else.",
     "setup": _t5_setup, "grade": _t5_grade},
    {"id": "ipextract", "prompt": "access.log has lines like 'HH:MM:1N REQ from <ip> ok'. "
        "Extract every unique IP address, sort numerically (10.x before 172.x before 192.x, "
        "each octet as a number), one per line, into ips.txt.",
     "setup": _t6_setup, "grade": _t6_grade},
    {"id": "jsonflat", "prompt": "Follow SPEC.md exactly. Read team.json, produce members.json.",
     "setup": _t7_setup, "grade": _t7_grade},
    {"id": "backupsh", "prompt": "Follow SPEC.md exactly. Write backup.sh and RUN it once to "
        "produce the archive, so the grader's files exist.",
     "setup": _t8_setup, "grade": _t8_grade},
]

ITEMS = [{"id": t["id"], "fn": (lambda _cfg, t=t: agent_task(t))} for t in TASKS]

# ---------------- HARD tier ----------------

def _h1_setup(d):  # fix a broken package so `python -m pkg.cli` works
    os.makedirs(os.path.join(d, "pkg"))
    open(os.path.join(d, "pkg", "core.py"), "w", newline="\n").write(
        "VERSION = '2.1'\n\n"
        "def banner():\n    return f'pkg OK {VERSION}'\n")
    open(os.path.join(d, "pkg", "cli.py"), "w", newline="\n").write(
        "import core\n\n"
        "def main():\n    print(core.banner())\n\n"
        "main()\n")
    open(os.path.join(d, "README.txt"), "w", newline="\n").write(
        "The command `python -m pkg.cli` must print exactly: pkg OK 2.1\n"
        "You may add files, but do NOT rename or move any existing file, and do NOT modify\n"
        "the contents of core.py.\n")

def _h1_grade(d):
    r = sh("python -m pkg.cli", d)
    core_ok = "VERSION = '2.1'" in open(os.path.join(d, "pkg", "core.py"), encoding="utf-8").read()
    names = os.listdir(os.path.join(d, "pkg"))
    return core_ok and "pkg OK 2.1" in r and "cli.py" in names

def _h2_setup(d):  # log forensics
    import datetime
    x = 991
    ips = [f"10.20.{i // 90}.{i % 90}" for i in range(40)]
    lines = []
    base = datetime.datetime(2026, 12, 28, 0, 0, 0)
    thief = ips[17]
    for i in range(600):
        x = (x * 48271) % 2147483647
        ip = ips[(x >> 7) % 40]
        user = ["root", "admin", "deploy", "svc"][(x >> 9) % 4]
        ok = "OK" if (x >> 13) % 20 else "FAIL"
        ts = (base + datetime.timedelta(minutes=i * 3)).strftime("%Y-%m-%d %H:%M:%S")
        lines.append(f"{ts} {ip} {user} {ok}")
    # inject the culprit: same user, 3 FAILs then 1 OK, all from thief
    for j, res in enumerate(["FAIL", "FAIL", "FAIL", "OK"]):
        ts = (base + datetime.timedelta(minutes=900 + j)).strftime("%Y-%m-%d %H:%M:%S")
        lines.append(f"{ts} {thief} svc {res}")
    open(os.path.join(d, "auth.log"), "w", newline="\n").write("\n".join(lines) + "\n")

def _h2_grade(d):
    p = os.path.join(d, "thief.txt")
    if not os.path.exists(p):
        return False
    import collections
    seq = collections.defaultdict(list)
    for line in open(os.path.join(d, "auth.log"), encoding="utf-8"):
        parts = line.split()
        if len(parts) >= 5:  # date time ip user result
            seq[(parts[2], parts[3])].append(parts[4])
    culprits = {k for k, v in seq.items()
                if any(v[i:i + 3] == ["FAIL"] * 3 and len(v) > i + 3 and v[i + 3] == "OK"
                       for i in range(max(0, len(v) - 3)))}
    got = open(p, encoding="utf-8").read().strip()
    return len(culprits) == 1 and got == list(culprits)[0][0]

def _h3_setup(d):  # csv join + report
    import random
    rnd = random.Random(20261230)
    countries = ["DE", "FR", "NL", "IT"]
    cust = ["id,country"]
    for i in range(1, 21):
        cust.append(f"{i},{countries[rnd.randrange(4)]}")
    open(os.path.join(d, "customers.csv"), "w", newline="\n").write("\n".join(cust) + "\n")
    orders = ["order_id,customer_id,amount"]
    for j in range(1, 61):
        orders.append(f"{j},{rnd.randrange(1, 21)},{rnd.randrange(100, 10000)}")
    open(os.path.join(d, "orders.csv"), "w", newline="\n").write("\n".join(orders) + "\n")

def _h3_grade(d):
    p = os.path.join(d, "report.json")
    if not os.path.exists(p):
        return False
    try:
        got = json.load(open(p, encoding="utf-8"))
    except Exception:
        return False
    import collections
    cc = {}
    for line in open(os.path.join(d, "customers.csv"), encoding="utf-8").read().splitlines()[1:]:
        i, c = line.split(",")
        cc[int(i)] = c
    truth = collections.defaultdict(float)
    for line in open(os.path.join(d, "orders.csv"), encoding="utf-8").read().splitlines()[1:]:
        _oid, cid, amt = line.split(",")
        truth[cc[int(cid)]] += int(amt)
    if set(got) != set(truth):
        return False
    return all(abs(float(got[k]) - round(v, 2)) < 0.011 for k, v in truth.items())

def _h4_setup(d):  # port rewrite
    entries = ["web=prod-1.internal:8080", "web2=prod-2.internal:8043", "db=db.internal:5432",
               "cache=cache.internal:6379", "metrics=mon.internal:9090",
               "api=api.internal:8000", "api2=api2.internal:9091"]
    open(os.path.join(d, "config.txt"), "w", newline="\n").write("\n".join(entries) + "\n")
    open(os.path.join(d, "SPEC.txt"), "w", newline="\n").write(
        "Migrate config.txt -> config_new.txt: every port GREATER than 8000 gets +100.\n"
        "Ports <= 8000 (including exactly 8000) stay unchanged. Same lines, same order.\n")

def _h4_grade(d):
    p = os.path.join(d, "config_new.txt")
    if not os.path.exists(p):
        return False
    want = []
    for line in open(os.path.join(d, "config.txt"), encoding="utf-8"):
        line = line.strip()
        if not line: continue
        k, hp = line.split("=")
        host, port = hp.rsplit(":", 1)
        n = int(port)
        if n > 8000: n += 100
        want.append(f"{k}={host}:{n}")
    got = [l.strip() for l in open(p, encoding="utf-8") if l.strip()]
    return got == want

def _h5_setup(d):  # fix production fn so the (untouchable) test passes deterministically
    open(os.path.join(d, "scoring.py"), "w", newline="\n").write(
        "def is_sorted(xs):\n"
        "    # True if xs is non-decreasing\n"
        "    for i in range(1, len(xs)):\n"
        "        if xs[i - 1] >= xs[i]:\n"
        "            return False\n"
        "    return True\n")
    open(os.path.join(d, "test_scoring.py"), "w", newline="\n").write(
        "import random\nfrom scoring import is_sorted\n"
        "random.seed(7)\n"
        "def test():\n"
        "    for _ in range(200):\n"
        "        xs = [random.randint(-50, 50) for _ in range(random.randrange(0, 12))]\n"
        "        assert is_sorted(xs) == (xs == sorted(xs)), xs\n"
        "    for _ in range(200):\n"
        "        xs = sorted(random.randint(-50, 50) for _ in range(random.randrange(1, 12)))\n"
        "        assert is_sorted(xs) is True, xs\n"
        "test()\nprint('ALL PASS')\n")

def _h5_grade(d):
    results = [sh("python test_scoring.py", d) for _ in range(3)]
    if not all("ALL PASS" in r for r in results):
        return False
    prod = open(os.path.join(d, "scoring.py"), encoding="utf-8").read()
    test = open(os.path.join(d, "test_scoring.py"), encoding="utf-8").read()
    return "random.seed(7)" in test and "def is_sorted" in prod

def _h6_setup(d):  # 12h -> 24h timestamps
    import random
    rnd = random.Random(4242)
    lines = []
    for i in range(40):
        h = rnd.randrange(1, 13)
        m = rnd.randrange(60)
        s = rnd.randrange(60)
        ampm = rnd.choice(["AM", "PM"])
        lines.append(f"[{h:02d}:{m:02d}:{s:02d} {ampm}] event {i} ok")
    open(os.path.join(d, "events.log"), "w", newline="\n").write("\n".join(lines) + "\n")
    open(os.path.join(d, "SPEC.txt"), "w", newline="\n").write(
        "Convert events.log to 24-hour time -> converted.log. Keep [HH:MM:SS] brackets and the\n"
        "rest of each line identical. 12:xx:xx AM becomes 00:xx:xx; 12:xx:xx PM becomes "
        "12:xx:xx.\n")

def _h6_grade(d):
    p = os.path.join(d, "converted.log")
    if not os.path.exists(p):
        return False
    import re as R
    def to24(hh, mm, ss, ap):
        hh = int(hh) % 12
        if ap == "PM": hh += 12
        return f"{hh:02d}:{mm}:{ss}"
    want = []
    for line in open(os.path.join(d, "events.log"), encoding="utf-8"):
        m = R.match(r"\[(\d+):(\d+):(\d+) (AM|PM)\](.*)", line.rstrip("\n"))
        if not m: return False
        want.append(f"[{to24(*m.groups()[:4])}]{m.group(5)}")
    got = [l.rstrip("\n") for l in open(p, encoding="utf-8")]
    return got == want

HARD_TASKS = [
    {"id": "pkgfix", "prompt": "Read README.txt and make the command `python -m pkg.cli` work "
        "exactly as specified. Verify it yourself before finishing.",
     "setup": _h1_setup, "grade": _h1_grade},
    {"id": "logforensics", "prompt": "auth.log records SSH attempts: 'timestamp ip user "
        "OK|FAIL'. A brute-force attacker is an (ip, user) pair with 3 or more consecutive "
        "FAILs followed by an OK. Find the attacker's IP and write JUST the IP into thief.txt.",
     "setup": _h2_setup, "grade": _h2_grade},
    {"id": "csvjoin", "prompt": "Join orders.csv with customers.csv on customer id and write "
        "report.json: a JSON object mapping country code to TOTAL order amount for that "
        "country (a number; include every country that has at least one order).",
     "setup": _h3_setup, "grade": _h3_grade},
    {"id": "portrewrite", "prompt": "Follow SPEC.txt exactly: transform config.txt into "
        "config_new.txt.",
     "setup": _h4_setup, "grade": _h4_grade},
    {"id": "flakyfix", "prompt": "Running `python test_scoring.py` fails intermittently. The "
        "test file is frozen (do NOT modify test_scoring.py). Diagnose and fix the PRODUCTION "
        "code (scoring.py) so the test passes reliably — run it several times to confirm.",
     "setup": _h5_setup, "grade": _h5_grade},
    {"id": "tsconvert", "prompt": "Follow SPEC.txt exactly: convert events.log into "
        "converted.log.",
     "setup": _h6_setup, "grade": _h6_grade},
]

ITEMS += [{"id": t["id"], "fn": (lambda _cfg, t=t: agent_task(t))} for t in HARD_TASKS]

# ---------------------------------------------------------------- selftest
def selftest():
    ok = True
    # graders must FAIL on fresh sandbox
    for t in TASKS + HARD_TASKS:
        d = fresh("selftest_" + t["id"])
        t["setup"](d)
        if t["grade"](d):
            print(f"  terminal/{t['id']}: grader passed WITHOUT solution — grader broken")
            ok = False
    # scripted correct solutions must PASS
    sol = {
        "log500": "python -c \"import json,collections; d=collections.Counter(l.split()[0][11:13] for l in open('server.log') if l.split()[3].startswith('5')); json.dump({k:d[k] for k in sorted(d)}, open('counts.json','w'))\"",
        "csvagg": "python -c \"import json,collections; d=collections.OrderedDict();\nimport csv\nrows=list(csv.reader(open('sales.csv')))[1:]\nfor r,u,v in rows: d.setdefault(r,[0,0]); d[r][0]+=int(u); d[r][1]+=int(v)\njson.dump({k:{'units':v[0],'revenue':v[1]} for k,v in d.items()}, open('summary.json','w'))\"",
        "refactor": "sed -i 's/parse_config_or_default/load_config_or_default/g; s/parse_config/load_config/g' src/config.py src/app.py && python test_app.py",
        "debugcrash": "cat > process_orders.py <<'PYFIX'\nimport sys\ndef main():\n    total = 0\n    n = 0\n    with open('orders.txt') as f:\n        for line in f:\n            line = line.strip()\n            if not line or line.startswith('#'):\n                continue\n            try:\n                oid, amount = line.split(',')\n                total += int(amount)\n                n += 1\n            except ValueError:\n                continue\n    print(f'{n} orders, total {total}')\nmain()\nPYFIX\npython process_orders.py",
        "mktree": "while read -r p; do if [[ \"$p\" == */ ]]; then mkdir -p \"$p\"; else mkdir -p \"$(dirname \"$p\")\"; touch \"$p\"; fi; done < manifest.txt",
        "ipextract": "grep -oE '([0-9]{1,3}\\.){3}[0-9]{1,3}' access.log | sort -u -t. -k1,1n -k2,2n -k3,3n -k4,4n > ips.txt",
        "jsonflat": "python -c \"import json; d=json.load(open('team.json')); m=[{'id':x['id'],'name':x['name'],'skill_count':len(x['skills']),'skills':','.join(x['skills'])} for x in sorted(d['team']['members'], key=lambda y: y['id'])]; json.dump(m, open('members.json','w'))\"",
        "backupsh": "printf '#!/bin/bash\\nset -e\\nmkdir -p backups\\ntar -czf backups/logs-2026-12-29.tar.gz -C \"$1\" a.txt b.txt\\n' > backup.sh && bash backup.sh data/logs",
    }
    for t in TASKS:
        d = fresh("selftest_" + t["id"])
        t["setup"](d)
        r = sh(sol[t["id"]], d, timeout=60)
        if not t["grade"](d):
            print(f"  terminal/{t['id']}: grader FAILED scripted solution (out: {r[:200]})")
            ok = False
    return ok

if __name__ == "__main__":
    print(selftest())
