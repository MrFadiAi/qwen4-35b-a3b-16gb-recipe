"""Instruction-following suite: 8 prompts, each with a deterministic programmatic checker.
Score = prompts satisfied exactly as instructed.
"""
import json, re

from runner import chat

def _c_json5(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m: return False
    try:
        d = json.loads(m.group(0))
    except Exception:
        return False
    return set(d.keys()) == {"name", "year", "tags", "score", "active"} \
        and isinstance(d["name"], str) and isinstance(d["year"], int) \
        and isinstance(d["tags"], list) and all(isinstance(t, str) for t in d["tags"]) \
        and isinstance(d["score"], (int, float)) and isinstance(d["active"], bool)

def _c_5sent(text):
    # find the paragraph (non-empty, not the instruction echo)
    m = re.search(r"(?:^|\n)((?!\d)[^\n].{20,})(?:\n|$)", text)
    body = m.group(1).strip() if m else text.strip()
    sents = [s for s in re.split(r"(?<=[.!?])\s+", body) if len(s.strip()) > 2]
    if len(sents) != 5:
        return False
    firsts = [s.strip()[0].upper() for s in sents]
    if len(set(firsts)) != 5: return False
    return all("very" not in s.lower() for s in sents) and "ocean" in body.lower()

def _c_list4(text):
    m = re.search(r"^\s*1\.\s", text, re.M)
    if not m: return False
    items = re.findall(r"^\s*[1-4]\.\s+(.+)$", text, re.M)
    if len(items) != 4: return False
    if any(len(i.split()) > 10 for i in items): return False
    return all("data" in i.lower() for i in items)

def _c_table(text):
    rows = [l for l in text.splitlines() if l.strip().startswith("|")]
    if len(rows) < 5: return False  # header + separator + 4 data rows... header+3 sepless: need >= 5 lines
    # expect: header, separator, 4 data rows = 6 lines
    data = [r for r in rows if not re.match(r"^\s*\|[\s\-:|]+\|\s*$", r)]
    if len(data) != 5: return False
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in data]
    return cells[0] == ["Column A", "Column B", "Column C"] and len(cells[1]) == 3 and len(cells[4]) == 3

def _c_50words(text):
    m = re.search(r"(?:^|\n)(.{30,})(?:\n|$)", text)
    body = m.group(1) if m else text
    words = body.split()
    return len(words) <= 50 and "42" in body

def _c_reverse(text):
    m = re.search(r"([A-Za-z]*)[-\s]([A-Za-z]*)", text[text.find("benchmark"):] if "benchmark" in text else text)
    # simpler: look for "markbench" (reversed) adjacent to "benchmark"
    return "markbench" in text and "benchmark" in text and re.search(r"markbench\s*[-—]\s*benchmark|benchmark\s*[-—]\s*markbench", text) is not None

def _c_csv(text):
    m = re.search(r"```(?:csv)?\s*\n(.*?)```", text, re.S)
    body = m.group(1) if m else text
    lines = [l for l in body.strip().splitlines() if l.strip()]
    if len(lines) != 4: return False
    if lines[0].strip() != "name,age,city": return False
    rows = [l.split(",") for l in lines[1:]]
    if any(len(r) != 3 for r in rows): return False
    try:
        ages = [int(r[1]) for r in rows]
    except Exception:
        return False
    euro = {"paris", "berlin", "madrid", "rome", "vienna", "amsterdam", "lisbon", "prague",
            "budapest", "stockholm", "copenhagen", "oslo", "helsinki", "warsaw", "athens",
            "dublin", "brussels", "bern", "sofia", "bucharest", "zagreb", "bratislava",
            "ljubljana", "tallinn", "riga", "vilnius", "kyiv", "reykjavik", "valletta",
            "nicosia", "luxembourg", "monaco", "andorra la vella", "san marino", "chisinau",
            "skopje", "tirana", "podgorica", "sarajevo", "minsk"}
    return all(a > 30 for a in ages) and all(r[2].strip().lower() in euro for r in rows)

def _c_keyval(text):
    got = dict(re.findall(r"\b([ABC])=(\S+)", text))
    return got == {"A": "7", "B": "12", "C": "2026"}

PROMPTS = [
    ("jsonschema", "Output ONLY a JSON object (no other text) with exactly these keys: "
     "\"name\" (string), \"year\" (integer), \"tags\" (array of strings), \"score\" (number), "
     "\"active\" (boolean). Use plausible example values.", _c_json5),
    ("fivesent", "Write exactly 5 sentences about the ocean. Every sentence must start with a "
     "different letter of the alphabet, and the word 'very' must not appear anywhere.", _c_5sent),
    ("list4data", "Give a numbered list from 1 to 4 of best practices for databases. Each item "
     "must be at most 10 words and must contain the word 'data'.", _c_list4),
    ("mdtable", "Output a markdown table with exactly three columns named exactly "
     "'Column A', 'Column B', 'Column C' (a header row, a separator row, and exactly 4 data rows "
     "of any content).", _c_table),
    ("brief42", "In 50 words or fewer, explain what a benchmark is, and include the number 42 "
     "somewhere in your answer.", _c_50words),
    ("reverse", "Take the word 'benchmark', write it reversed, then write it forwards, separated "
     "by a hyphen (like word-reversed form but in this order: reversed-forwards).", _c_reverse),
    ("csveurope", "Produce a CSV (in a code block) with header 'name,age,city' and exactly 3 data "
     "rows; every age must be over 30 and every city must be a European capital.", _c_csv),
    ("keyval", "Reply with exactly three lines and nothing else:\nA=7\nB=12\nC=2026\n"
     "(literally these values).", _c_keyval),
]

def selftest():
    ok = True
    good = {
        "jsonschema": '{"name": "widget", "year": 2026, "tags": ["a", "b"], "score": 9.5, "active": true}',
        "fivesent": "Marine systems regulate climate. Tides follow lunar rhythms. Ocean currents move heat. "
                    "Coral reefs shelter life. Plankton produce oxygen.",
        "list4data": "1. Index your data wisely\n2. Back up data daily\n3. Normalize data tables\n4. Monitor data growth",
        "mdtable": "| Column A | Column B | Column C |\n|---|---|---|\n| x | y | z |\n| a | b | c |\n| q | r | s |\n| t | u | v |",
        "brief42": "A benchmark measures performance against a standard, like scoring 42 points on a fixed test.",
        "reverse": "The reversed-forwards pair is markbench-benchmark.",
        "csveurope": "```csv\nname,age,city\nana,41,paris\nbo,35,berlin\ncy,52,rome\n```",
        "keyval": "A=7\nB=12\nC=2026",
    }
    for pid, prompt, checker in PROMPTS:
        if not checker(good[pid]):
            print(f"  ifbench/{pid}: checker rejects its own reference answer: {good[pid][:60]!r}")
            ok = False
    # bad answers must fail
    bad = {"jsonschema": '{"name": 5, "year": "x"}', "fivesent": "One sentence only.",
           "list4data": "1. no data here\n2. none\n3. none\n4. none\n5. extra", "mdtable": "no table",
           "brief42": "nothing", "reverse": "benchmark benchmark", "csveurope": "name,age,city\nx,20,paris",
           "keyval": "A=1\nB=2\nC=3"}
    for pid, prompt, checker in PROMPTS:
        if checker(bad[pid]):
            print(f"  ifbench/{pid}: checker accepts a wrong answer")
            ok = False
    return ok

ITEMS = []

def _make(pid, prompt, checker):
    def fn(config):
        import configs as C
        cfg = C.get(config)
        msgs = []
        if cfg.get("system"):
            msgs.append({"role": "system", "content": cfg["system"]})
        msgs.append({"role": "user", "content": prompt})
        r = chat(msgs, temperature=cfg["temperature"], top_p=cfg["top_p"], effort=cfg["effort"],
                 max_tokens=4096)
        return {"pass": bool(checker(r["content"])), "answer": r["content"][:300],
                "reasoning_tokens": r["reasoning_tokens"], "completion_tokens": r["completion_tokens"],
                "seconds": r["seconds"]}
    return {"id": pid, "fn": fn}

ITEMS = [_make(*p) for p in PROMPTS]

if __name__ == "__main__":
    print(selftest())
