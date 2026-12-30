"""Coding suite: 8 LiveCodeBench-style problems, single-shot. Model writes a python solution
in a ```python fence; harness extracts the LAST fence, runs a hidden test battery in a
subprocess. Score = problems whose tests all pass.
"""
import json, os, subprocess, sys

from runner import chat, extract_code

HARNESS = '''
import sys, json
sys.setrecursionlimit(100000)
{code}

results = []
tests = json.loads(sys.argv[1])
for t in tests:
    args = t["args"]
    try:
        got = {call}
    except Exception as e:
        results.append({{"id": t["id"], "ok": False, "err": repr(e)[:200]}})
        continue
    ok = got == t["want"]
    results.append({{"id": t["id"], "ok": ok, "got": repr(got)[:120] if not ok else ""}})
fails = [r for r in results if not r["ok"]]
print("RESULT " + json.dumps({{"n": len(results), "fails": fails}}))
'''

def make_item(pid, problem, tests, reference, sig_call):
    def fn(config):
        import configs as C
        cfg = C.get(config)
        msgs = []
        if cfg.get("system"):
            msgs.append({"role": "system", "content": cfg["system"]})
        msgs.append({"role": "user", "content": problem +
                     "\n\nWrite a complete Python 3 solution as a single ```python code block. "
                     "Include the exact function/class signature shown. No I/O, no main block."})
        r = chat(msgs, temperature=cfg["temperature"], top_p=cfg["top_p"], effort=cfg["effort"],
                 max_tokens=cfg.get("max_tokens", 32768))
        import re as _re
        m = _re.match(r"(\w+)\s*\(", sig_call)
        code = extract_code(r["content"], "python", symbol=m.group(1) if m else None)
        if code is None:
            return {"pass": False, "reason": "no code fence", "reasoning_tokens": r["reasoning_tokens"],
                    "completion_tokens": r["completion_tokens"], "seconds": r["seconds"]}
        harness = HARNESS.format(code=code, call=sig_call)
        import tempfile
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sandbox")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"_run_{pid}.py")
        with open(p, "w", newline="\n") as f:
            f.write(harness)
        try:
            proc = subprocess.run([sys.executable, "-I", p, json.dumps(tests)],
                                  capture_output=True, text=True, timeout=60)
            out = proc.stdout
        except subprocess.TimeoutExpired:
            return {"pass": False, "reason": "timeout", "reasoning_tokens": r["reasoning_tokens"],
                    "completion_tokens": r["completion_tokens"], "seconds": r["seconds"]}
        finally:
            try: os.remove(p)
            except OSError: pass
        line = [l for l in out.splitlines() if l.startswith("RESULT ")]
        if not line:
            return {"pass": False, "reason": "crash: " + (proc.stderr or out)[-300:],
                    "reasoning_tokens": r["reasoning_tokens"], "completion_tokens": r["completion_tokens"],
                    "seconds": r["seconds"]}
        res = json.loads(line[0][7:])
        return {"pass": res["fails"] == [], "fails": [f["id"] for f in res["fails"]],
                "n_tests": res["n"], "reasoning_tokens": r["reasoning_tokens"],
                "completion_tokens": r["completion_tokens"], "seconds": r["seconds"]}
    return {"id": pid, "fn": fn}

P1 = ("# Longest valid parentheses\n\nGiven a string s containing just '(' and ')' (and possibly "
      "nothing else), find the length of the longest valid (well-formed) parentheses substring.\n\n"
      "def longest_valid_parentheses(s: str) -> int:")
T1 = [{"id": "t1", "args": ["(()"], "want": 2}, {"id": "t2", "args": [")()())"], "want": 4},
      {"id": "t3", "args": [""], "want": 0}, {"id": "t4", "args": ["()"], "want": 2},
      {"id": "t5", "args": ["()(())"], "want": 6}, {"id": "t6", "args": ["((()))())()"], "want": 8},
      {"id": "t7", "args": ["((((((("], "want": 0}, {"id": "t8", "args": ["()(()())"], "want": 8}]
R1 = '''def longest_valid_parentheses(s: str) -> int:
    best = 0; stack = [-1]
    for i, c in enumerate(s):
        if c == '(': stack.append(i)
        else:
            stack.pop()
            if not stack: stack.append(i)
            else: best = max(best, i - stack[-1])
    return best'''

P2 = ("# Minimum window substring\n\nGiven strings s and t, return the minimum contiguous "
      "substring of s such that every character in t (including duplicates) is included in the "
      "window. If there is no such substring, return the empty string.\n\n"
      "def min_window(s: str, t: str) -> str:")
T2 = [{"id": "t1", "args": ["ADOBECODEBANC", "ABC"], "want": "BANC"},
      {"id": "t2", "args": ["a", "a"], "want": "a"},
      {"id": "t3", "args": ["a", "aa"], "want": ""},
      {"id": "t4", "args": ["aa", "aa"], "want": "aa"},
      {"id": "t5", "args": ["ab", "b"], "want": "b"},
      {"id": "t6", "args": ["bba", "ab"], "want": "ba"},
      {"id": "t7", "args": ["abc", "xyz"], "want": ""}]
R2 = '''def min_window(s: str, t: str) -> str:
    from collections import Counter
    need = Counter(t); missing = len(t); best = (float('inf'), 0, 0); l = 0
    for r, c in enumerate(s):
        if need[c] > 0: missing -= 1
        need[c] -= 1
        if missing == 0:
            while need[s[l]] < 0:
                need[s[l]] += 1; l += 1
            if r - l + 1 < best[0]: best = (r - l + 1, l, r + 1)
    return s[best[1]:best[2]]'''

P3 = ("# LRU cache\n\nDesign a data structure that follows the rules of a Least Recently Used "
      "cache. Implement the LRUCache class: LRUCache(capacity) initializes with positive capacity; "
      "get(key) returns the value or -1 if missing; put(key, value) inserts/updates, evicting the "
      "least recently used key when capacity is exceeded. Both get and put count as usage.\n\n"
      "class LRUCache:\n    def __init__(self, capacity: int): ...\n"
      "    def get(self, key: int) -> int: ...\n    def put(self, key: int, value: int) -> None: ...")
T3 = [{"id": "t1", "args": [], "want": [None, 1, -1, -1, 2, -1]}]
# special harness: class-based, driven by a scenario below
R3 = '''class LRUCache:
    def __init__(self, capacity: int):
        self.cap = capacity
        self.d = {}  # OrderedDict-like via dict (python dicts keep insertion order)
    def get(self, key: int) -> int:
        if key not in self.d: return -1
        v = self.d.pop(key); self.d[key] = v; return v
    def put(self, key: int, value: int) -> None:
        if key in self.d: self.d.pop(key)
        elif len(self.d) >= self.cap:
            self.d.pop(next(iter(self.d)))
        self.d[key] = value'''

def run_p3(code):
    scenario = '''
import json
ops = [("put",1,1),("put",2,2),("get",1),("put",3,3),("get",2),("put",4,4),("get",1),("get",3),("get",4)]
c = LRUCache(2); out = []
for op in ops:
    if op[0] == "put": c.put(op[1], op[2]); out.append(None)
    else: out.append(c.get(op[1]))
print("RESULT " + json.dumps({"n": 1, "fails": [] if out == [None, None, 1, None, -1, None, -1, 3, 4] else [{"id":"seq","got":out}]}))
'''
    return scenario

P4 = ("# Edit distance\n\nGiven two strings word1 and word2, return the minimum number of "
      "operations (insert a character, delete a character, replace a character) to convert "
      "word1 to word2.\n\ndef edit_distance(word1: str, word2: str) -> int:")
T4 = [{"id": "t1", "args": ["horse", "ros"], "want": 3},
      {"id": "t2", "args": ["intention", "execution"], "want": 5},
      {"id": "t3", "args": ["", "abc"], "want": 3},
      {"id": "t4", "args": ["abc", ""], "want": 3},
      {"id": "t5", "args": ["same", "same"], "want": 0},
      {"id": "t6", "args": ["a", "b"], "want": 1},
      {"id": "t7", "args": ["kitten", "sitting"], "want": 3}]
R4 = '''def edit_distance(word1: str, word2: str) -> int:
    m, n = len(word1), len(word2)
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev = dp[0]; dp[0] = i
        for j in range(1, n + 1):
            cur = dp[j]
            dp[j] = min(dp[j] + 1, dp[j-1] + 1, prev + (word1[i-1] != word2[j-1]))
            prev = cur
    return dp[n]'''

P5 = ("# Merge intervals\n\nGiven an array of intervals where intervals[i] = [start_i, end_i], "
      "merge all overlapping intervals and return an array of the non-overlapping intervals that "
      "cover all the input intervals, sorted by start.\n\n"
      "def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:")
T5 = [{"id": "t1", "args": [[[1,3],[2,6],[8,10],[15,18]]], "want": [[1,6],[8,10],[15,18]]},
      {"id": "t2", "args": [[[1,4],[4,5]]], "want": [[1,5]]},
      {"id": "t3", "args": [[]], "want": []},
      {"id": "t4", "args": [[[1,4],[0,4]]], "want": [[0,4]]},
      {"id": "t5", "args": [[[1,4],[2,3]]], "want": [[1,4]]},
      {"id": "t6", "args": [[[5,6],[1,2]]], "want": [[1,2],[5,6]]}]
R5 = '''def merge_intervals(intervals):
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]: out[-1][1] = max(out[-1][1], e)
        else: out.append([s, e])
    return out'''

P6 = ("# Decode ways\n\nA message with letters A-Z encoded to numbers: 'A'->1 ... 'Z'->26. "
      "Given a string s containing only digits, return the number of ways to decode it. "
      "'0' cannot stand alone; '06' is not valid ('6' != '06'). If no valid decoding exists, "
      "return 0.\n\ndef decode_ways(s: str) -> int:")
T6 = [{"id": "t1", "args": ["12"], "want": 2}, {"id": "t2", "args": ["226"], "want": 3},
      {"id": "t3", "args": ["06"], "want": 0}, {"id": "t4", "args": ["0"], "want": 0},
      {"id": "t5", "args": ["10"], "want": 1}, {"id": "t6", "args": ["27"], "want": 1},
      {"id": "t7", "args": ["11106"], "want": 2}, {"id": "t8", "args": ["1111"], "want": 5}]
R6 = '''def decode_ways(s: str) -> int:
    if not s or s[0] == '0': return 0
    a, b = 1, 1  # ways up to i-2, i-1
    for i in range(1, len(s)):
        c = 0
        if s[i] != '0': c += b
        if 10 <= int(s[i-1:i+1]) <= 26: c += a
        a, b = b, c
    return b'''

P7 = ("# Sliding window maximum\n\nGiven an array nums and an integer k, return the max value "
      "in every contiguous window of size k.\n\ndef max_sliding_window(nums: list[int], k: int) -> list[int]:")
T7 = [{"id": "t1", "args": [[1,3,-1,-3,5,3,6,7], 3], "want": [3,3,5,5,6,7]},
      {"id": "t2", "args": [[1], 1], "want": [1]},
      {"id": "t3", "args": [[9,8,7,6], 2], "want": [9,8,7]},
      {"id": "t4", "args": [[2,1,3], 3], "want": [3]},
      {"id": "t5", "args": [[4,4,4], 2], "want": [4,4]}]
R7 = '''def max_sliding_window(nums, k):
    from collections import deque
    q = deque(); out = []
    for i, n in enumerate(nums):
        while q and nums[q[-1]] <= n: q.pop()
        q.append(i)
        if q[0] <= i - k: q.popleft()
        if i >= k - 1: out.append(nums[q[0]])
    return out'''

P8 = ("# Word break\n\nGiven a string s and a dictionary of strings wordDict, return true if s "
      "can be segmented into a space-separated sequence of one or more dictionary words. Words "
      "in the dictionary can be reused.\n\ndef word_break(s: str, wordDict: list[str]) -> bool:")
T8 = [{"id": "t1", "args": ["leetcode", ["leet","code"]], "want": True},
      {"id": "t2", "args": ["applepenapple", ["apple","pen"]], "want": True},
      {"id": "t3", "args": ["catsandog", ["cats","dog","sand","and","cat"]], "want": False},
      {"id": "t4", "args": ["", ["a"]], "want": True},
      {"id": "t5", "args": ["a", []], "want": False},
      {"id": "t6", "args": ["aaaaaaaab", ["a","aa","aaa"]], "want": False},
      {"id": "t7", "args": ["ab", ["a","b"]], "want": True}]
R8 = '''def word_break(s, wordDict):
    words = set(wordDict); n = len(s); dp = [False]*(n+1); dp[0] = True
    for i in range(1, n+1):
        for j in range(i):
            if dp[j] and s[j:i] in words: dp[i] = True; break
    return dp[n]'''

def _selftest_run(code, tests, call):
    harness = HARNESS.format(code=code, call=call)
    import tempfile
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sandbox")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "_selftest_coding.py")
    with open(p, "w", newline="\n") as f:
        f.write(harness)
    proc = subprocess.run([sys.executable, "-I", p, json.dumps(tests)],
                          capture_output=True, text=True, timeout=60)
    os.remove(p)
    line = [l for l in proc.stdout.splitlines() if l.startswith("RESULT ")]
    return json.loads(line[0][7:]) if line else {"n": 0, "fails": [{"id": "harness"}]}

PROBLEMS = [
    ("longestparen", P1, T1, R1, "longest_valid_parentheses(*args)"),
    ("minwindow", P2, T2, R2, "min_window(*args)"),
    ("editdistance", P4, T4, R4, "edit_distance(*args)"),
    ("mergeintervals", P5, T5, R5, "merge_intervals(*args)"),
    ("decodeways", P6, T6, R6, "decode_ways(*args)"),
    ("slidewinmax", P7, T7, R7, "max_sliding_window(*args)"),
    ("wordbreak", P8, T8, R8, "word_break(*args)"),
]

def selftest():
    ok = True
    for pid, prob, tests, ref, call in PROBLEMS + HARD_PROBLEMS:
        res = _selftest_run(ref, tests, call)
        if res["fails"]:
            print(f"  coding/{pid}: reference solution FAILS: {res['fails'][:2]}")
            ok = False
    # LRUCache scenario
    res = _selftest_run(R3 + "\n" + run_p3(R3), [], "0 if not tests else tests[0]['args']")
    if res["fails"]:
        print(f"  coding/lrucache: reference FAILS: {res['fails'][:2]}")
        ok = False
    # graders must fail a deliberately broken solution (last one suffices as spot check)
    broken = R1.replace("i - stack[-1]", "i - stack[-1] + 1")
    res = _selftest_run(broken, T1, "longest_valid_parentheses(*args)")
    if res["fails"] == []:
        print("  coding: grader accepted a broken solution!")
        ok = False
    return ok

# LRUCache handled specially: build its test list as scenario via wrapper
def _lru_fn(config):
    import configs as C
    cfg = C.get(config)
    msgs = []
    if cfg.get("system"):
        msgs.append({"role": "system", "content": cfg["system"]})
    msgs.append({"role": "user", "content": P3 +
                 "\n\nWrite a complete Python 3 solution as a single ```python code block. "
                 "Include the exact class signature shown. No I/O, no main block."})
    r = chat(msgs, temperature=cfg["temperature"], top_p=cfg["top_p"], effort=cfg["effort"],
             max_tokens=32768)
    code = extract_code(r["content"], "python", symbol="LRUCache")
    if code is None:
        return {"pass": False, "reason": "no code fence", "reasoning_tokens": r["reasoning_tokens"],
                "completion_tokens": r["completion_tokens"], "seconds": r["seconds"]}
    full = code + "\n" + run_p3(code)
    import tempfile
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sandbox")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "_run_lru.py")
    with open(p, "w", newline="\n") as f:
        f.write(full)
    try:
        proc = subprocess.run([sys.executable, "-I", p], capture_output=True, text=True, timeout=60)
        out = proc.stdout
    except subprocess.TimeoutExpired:
        return {"pass": False, "reason": "timeout", "reasoning_tokens": r["reasoning_tokens"],
                "completion_tokens": r["completion_tokens"], "seconds": r["seconds"]}
    finally:
        try: os.remove(p)
        except OSError: pass
    line = [l for l in out.splitlines() if l.startswith("RESULT ")]
    if not line:
        return {"pass": False, "reason": "crash: " + (proc.stderr or out)[-300:],
                "reasoning_tokens": r["reasoning_tokens"], "completion_tokens": r["completion_tokens"],
                "seconds": r["seconds"]}
    res = json.loads(line[0][7:])
    return {"pass": res["fails"] == [], "fails": [f["id"] for f in res["fails"]],
            "reasoning_tokens": r["reasoning_tokens"], "completion_tokens": r["completion_tokens"],
            "seconds": r["seconds"]}

ITEMS = [make_item(*p) for p in PROBLEMS] + [{"id": "lrucache", "fn": _lru_fn}]

# ---------------- HARD tier ----------------

HP1 = ("# Median of two sorted arrays\n\nGiven two sorted arrays nums1 and nums2 of sizes m and "
      "n, return the median of the two sorted arrays (a float). The overall run time must be "
      "O(log(m+n)) — a correct O(m+n) merge is accepted here, but it MUST be correct on all edge "
      "cases including one empty array and duplicate values.\n\n"
      "def find_median_sorted_arrays(nums1: list[int], nums2: list[int]) -> float:")
HT1 = [{"id": "t1", "args": [[1,3],[2]], "want": 2.0},
       {"id": "t2", "args": [[1,2],[3,4]], "want": 2.5},
       {"id": "t3", "args": [[],[1]], "want": 1.0},
       {"id": "t4", "args": [[2,2,2,2],[2,2,2]], "want": 2.0},
       {"id": "t5", "args": [[1,2,3,4,5,6,7,8],[1,2,3,4]], "want": 3.5},
       {"id": "t6", "args": [[0,0],[0,0]], "want": 0.0},
       {"id": "t7", "args": [[-5,-1,4],[2,3,10,11]], "want": 3.0}]
HR1 = '''def find_median_sorted_arrays(a, b):
    if len(a) > len(b): a, b = b, a
    m, n = len(a), len(b)
    if m == 0:
        v = (b[(n-1)//2] + b[n//2]) / 2
        return v
    lo, hi, half = 0, m, (m + n + 1) // 2
    while True:
        i = (lo + hi) // 2
        j = half - i
        aL = a[i-1] if i > 0 else float('-inf')
        aR = a[i] if i < m else float('inf')
        bL = b[j-1] if j > 0 else float('-inf')
        bR = b[j] if j < n else float('inf')
        if aL <= bR and bL <= aR:
            if (m + n) % 2: return float(max(aL, bL))
            return (max(aL, bL) + min(aR, bR)) / 2
        elif aL > bR: hi = i - 1
        else: lo = i + 1'''

HP2 = ("# Regular expression matching\n\nImplement regex matching with support for '.' (matches "
      "any single character) and '*' (zero or more of the preceding element). The match must "
      "cover the ENTIRE input string. Return True/False.\n\n"
      "def is_match(s: str, p: str) -> bool:")
HT2 = [{"id": "t1", "args": ["aa", "a"], "want": False},
       {"id": "t2", "args": ["aa", "a*"], "want": True},
       {"id": "t3", "args": ["ab", ".*"], "want": True},
       {"id": "t4", "args": ["aab", "c*a*b"], "want": True},
       {"id": "t5", "args": ["mississippi", "mis*is*p*."], "want": False},
       {"id": "t6", "args": ["", ".*"], "want": True},
       {"id": "t7", "args": ["", ""], "want": True},
       {"id": "t8", "args": ["ab", ".*c"], "want": False},
       {"id": "t9", "args": ["aaa", "a*a"], "want": True},
       {"id": "t10", "args": ["aaa", "ab*a*c*a"], "want": True}]
HR2 = '''def is_match(s, p):
    m, n = len(s), len(p)
    dp = [[False]*(n+1) for _ in range(m+1)]
    dp[0][0] = True
    for j in range(1, n+1):
        if p[j-1] == '*': dp[0][j] = dp[0][j-2]
    for i in range(1, m+1):
        for j in range(1, n+1):
            if p[j-1] == '*':
                dp[i][j] = dp[i][j-2] or (dp[i-1][j] and (p[j-2] == s[i-1] or p[j-2] == '.'))
            else:
                dp[i][j] = dp[i-1][j-1] and (p[j-1] == s[i-1] or p[j-1] == '.')
    return dp[m][n]'''

HP3 = ("# Trapping rain water\n\nGiven n non-negative integers representing an elevation map "
      "where the width of each bar is 1, compute how much water it can trap after raining.\n\n"
      "def trap_rain_water(height: list[int]) -> int:")
HT3 = [{"id": "t1", "args": [[0,1,0,2,1,0,1,3,2,1,2,1]], "want": 6},
       {"id": "t2", "args": [[4,2,0,3,2,5]], "want": 9},
       {"id": "t3", "args": [[]], "want": 0},
       {"id": "t4", "args": [[1,2,3,4,5]], "want": 0},
       {"id": "t5", "args": [[5,4,3,2,1]], "want": 0},
       {"id": "t6", "args": [[2,0,2]], "want": 2},
       {"id": "t7", "args": [[9,0,0,9]], "want": 18},
       {"id": "t8", "args": [[3,0,0,2,0,4]], "want": 10}]
HR3 = '''def trap_rain_water(h):
    if not h: return 0
    l, r, lm, rm, w = 0, len(h)-1, h[0], h[-1], 0
    while l < r:
        if lm <= rm:
            l += 1; lm = max(lm, h[l]); w += lm - h[l]
        else:
            r -= 1; rm = max(rm, h[r]); w += rm - h[r]
    return w'''

HP4 = ("# Largest rectangle in histogram\n\nGiven an array of integers heights representing the "
      "histogram's bar heights (width 1 each), return the area of the largest rectangle that can "
      "be formed within the histogram.\n\n"
      "def largest_rectangle(heights: list[int]) -> int:")
HT4 = [{"id": "t1", "args": [[2,1,5,6,2,3]], "want": 10},
       {"id": "t2", "args": [[2,4]], "want": 4},
       {"id": "t3", "args": [[]], "want": 0},
       {"id": "t4", "args": [[5,5,5,5]], "want": 20},
       {"id": "t5", "args": [[1,2,3,4,5,6]], "want": 12},
       {"id": "t6", "args": [[6,2,5,4,5,1,6]], "want": 12},
       {"id": "t7", "args": [[0,0,0]], "want": 0}]
HR4 = '''def largest_rectangle(h):
    stack, best = [], 0
    for i, x in enumerate(h + [0]):
        while stack and h[stack[-1]] >= x:
            hh = h[stack.pop()]
            w = i if not stack else i - stack[-1] - 1
            best = max(best, hh * w)
        stack.append(i)
    return best'''

HP5 = ("# Basic calculator\n\nGiven a string expression s consisting of non-negative integers, "
      "'+', '-', '*', '/', '(', ')', and spaces, evaluate it. Division truncates toward zero. "
      "Operator precedence must be respected; parentheses may nest.\n\n"
      "def calculate(s: str) -> int:")
HT5 = [{"id": "t1", "args": ["1 + 1"], "want": 2},
       {"id": "t2", "args": [" 2-1 + 2 "], "want": 3},
       {"id": "t3", "args": ["2*(3+4)"], "want": 14},
       {"id": "t4", "args": ["3+2*2"], "want": 7},
       {"id": "t5", "args": [" 3/2 "], "want": 1},
       {"id": "t6", "args": [" 3-2/2 "], "want": 2},
       {"id": "t7", "args": ["(1+(4+5+2)-3)+(6+8)"], "want": 23},
       {"id": "t8", "args": ["14-3/2"], "want": 13},
       {"id": "t9", "args": ["2*(5+5*2)/3+(6/2+8)"], "want": 21},
       {"id": "t10", "args": ["(2+6*3+5-(3*14/7+2)*5)+3"], "want": -12},
       {"id": "t11", "args": ["100/10*2"], "want": 20}]
HR5 = '''def calculate(s):
    def helper(it):
        stack = []
        num = 0
        sign = '+'
        while True:
            try:
                c = next(it)
            except StopIteration:
                c = None
            if c is None or c == ')':
                if sign == '+': stack.append(num)
                elif sign == '-': stack.append(-num)
                elif sign == '*': stack.append(stack.pop() * num)
                elif sign == '/': stack.append(int(stack.pop() / num))
                return sum(stack)
            if c.isdigit():
                num = num * 10 + int(c)
            elif c == '(':
                num = helper(it)
            elif c in '+-*/':
                if sign == '+': stack.append(num)
                elif sign == '-': stack.append(-num)
                elif sign == '*': stack.append(stack.pop() * num)
                elif sign == '/': stack.append(int(stack.pop() / num))
                sign = c
                num = 0
    return helper(iter(s.replace(' ', '')))'''

HP6 = ("# Integer to English words\n\nConvert a non-negative integer num to its English words "
      "representation, following standard rules: no 'and', words separated by single spaces "
      "(no hyphens), groups of thousand/million/billion. Zero is 'Zero'.\n\n"
      "def number_to_words(num: int) -> str:")
HT6 = [{"id": "t1", "args": [0], "want": "Zero"},
       {"id": "t2", "args": [5], "want": "Five"},
       {"id": "t3", "args": [15], "want": "Fifteen"},
       {"id": "t4", "args": [21], "want": "Twenty One"},
       {"id": "t5", "args": [105], "want": "One Hundred Five"},
       {"id": "t6", "args": [1234], "want": "One Thousand Two Hundred Thirty Four"},
       {"id": "t7", "args": [1000000], "want": "One Million"},
       {"id": "t8", "args": [1000010], "want": "One Million Ten"},
       {"id": "t9", "args": [1234567891], "want": "One Billion Two Hundred Thirty Four Million "
        "Five Hundred Sixty Seven Thousand Eight Hundred Ninety One"},
       {"id": "t10", "args": [20], "want": "Twenty"}]
HR6 = '''def number_to_words(num):
    ones = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
            "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
            "Seventeen", "Eighteen", "Nineteen"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
    def below100(n):
        if n < 20: return ones[n]
        t = tens[n // 10]
        o = ones[n % 10]
        return t + (" " + o if o else "")
    def below1000(n):
        h = n // 100
        rest = n % 100
        parts = []
        if h: parts.append(ones[h] + " Hundred")
        if rest: parts.append(below100(rest))
        return " ".join(parts)
    if num == 0: return "Zero"
    units = [(10**9, "Billion"), (10**6, "Million"), (10**3, "Thousand")]
    parts = []
    for value, name in units:
        if num >= value:
            q = num // value
            parts.append(below1000(q) + " " + name)
            num %= value
    if num: parts.append(below1000(num))
    return " ".join(parts)'''

HARD_PROBLEMS = [
    ("median2arrays", HP1, HT1, HR1, "find_median_sorted_arrays(*args)"),
    ("regexmatch", HP2, HT2, HR2, "is_match(*args)"),
    ("rainwater", HP3, HT3, HR3, "trap_rain_water(*args)"),
    ("histogram", HP4, HT4, HR4, "largest_rectangle(*args)"),
    ("calculator", HP5, HT5, HR5, "calculate(*args)"),
    ("num2words", HP6, HT6, HR6, "number_to_words(*args)"),
]

ITEMS += [make_item(*p) for p in HARD_PROBLEMS]

if __name__ == "__main__":
    print(selftest())
