"""Knowledge suite: 16 four-option MCQs (hard science/engineering, no current events).
Selftest verifies structure and that the answer key letters are consistent.
"""
from runner import chat
import json, re

QUESTIONS = [
    ("Which physical phenomenon primarily limits the maximum clock frequency of a modern CPU?",
     ["Thermal noise in wires", "Gate propagation delay through critical paths",
      "Quantum tunneling in transistors", "Capacitive coupling to ground"], "B"),
    ("In a transformer model, what does 'GQA' (grouped-query attention) trade off?",
     ["Accuracy of positional encoding for KV cache memory",
      "Attention quality for inference memory and bandwidth",
      "Embedding size for context length", "Layer count for parameter count"], "B"),
    ("What is the time complexity of computing the n-th Fibonacci number with fast matrix "
     "exponentiation (arithmetic on numbers treated as O(1))?",
     ["O(n)", "O(log n)", "O(n log n)", "O(n^1.585)"], "B"),
    ("Which statement about NVFP4 (4-bit floating point, 2023+ spec) is correct?",
     ["It has 2 exponent bits and a shared per-64-block scale",
      "It has 4 exponent bits and no block scaling",
      "It encodes exactly the same dynamic range as FP8 E4M3",
      "It is exclusively a weights-only format with no arithmetic support"], "A"),
    ("A PID controller with integral gain set too high typically produces:",
     ["Steady-state offset", "Oscillation and overshoot", "Slower rise time only",
      "Deadband nonlinearity"], "B"),
    ("In IPv6, what does the prefix /64 conventionally designate?",
     ["A single host", "A single subnet (link)", "An entire autonomous system",
      "A multicast scope"], "B"),
    ("Which algorithm finds the diameter of a tree (unweighted) with exactly two BFS passes?",
     ["Dijkstra", "Double-BFS heuristic (BFS from any node, then BFS from the farthest)",
      "Floyd-Warshall", "Kruskal"], "B"),
    ("What does the 'A3B' in 'Qwen4-35B-A3B' denote?",
     ["Activation budget: ~3B parameters active per token", "3 attention heads per layer",
      "3-bit activations", "Third-generation architecture, revision B"], "A"),
    ("Why does speculative decoding preserve output distribution quality?",
     ["Draft tokens are re-scored by the target model and rejected to match its distribution",
      "The draft model is fine-tuned on the target's outputs",
      "Temperature is lowered during verification",
      "Only prompt tokens are drafted"], "A"),
    ("In statistics, what does a Type II error mean?",
     ["Rejecting a true null hypothesis", "Failing to reject a false null hypothesis",
      "Using the wrong test statistic", "Multiple-testing inflation"], "B"),
    ("Which one of these is NOT a valid way to reduce KV-cache size in inference?",
     ["Multi-query attention", "KV cache quantization to 4 bits",
      "Increasing the number of KV heads per layer", "Sliding-window attention"], "C"),
    ("The Monty Hall problem: after you pick door 1 and the host (who knows) opens door 3 "
     "revealing a goat, what is the probability door 2 has the car?",
     ["1/2", "1/3", "2/3", "3/4"], "C"),
    ("In digital electronics, why do metastability failures occur in flip-flops?",
     ["Excessive supply voltage", "Input changes violate setup/hold windows, leaving the "
      "output in an indeterminate state", "CMOS leakage at high temperature",
      "Clock jitter below 1 ps"], "B"),
    ("What is the expected number of rolls of a fair six-sided die until the first 6 appears?",
     ["3", "6", "5", "36"], "B"),
    ("Which property makes AES-256's key schedule resistant to related-key attacks in "
     "practice, compared to AES-128's?",
     ["More rounds with key-dependent constants and rotations",
      "Larger S-boxes", "Cipher feedback mode", "Randomized padding"], "A"),
    ("In OS memory management, what is the main cost of TLB misses for huge pages missing?",
     ["A page-table walk possibly touching multiple memory levels",
      "A disk write-back", "A context switch", "An interrupt to the hypervisor"], "A"),
    ("Why is FP32 accumulation used for FP16/BF16 tensor-core matmuls?",
     ["To keep the accumulation of many products from losing precision",
      "Because tensor cores cannot store FP16 results",
      "To double the memory bandwidth of the L2 cache",
      "It is only a software convention with no numerical reason"], "A"),
    ("In Mixture-of-Experts models, the purpose of top-k expert routing is:",
     ["To improve attention diversity", "To cap per-token compute by activating only k experts",
      "To reduce the number of parameters", "To eliminate the need for a softmax"], "B"),
    ("The acceptance rate of speculative decoding tokens depends primarily on:",
     ["How closely the draft model's distribution matches the target model's",
      "The GPU's memory bandwidth alone", "The KV cache dtype",
      "The temperature being exactly zero"], "A"),
    ("How long is a SHA-256 digest?",
     ["128 bits", "160 bits", "256 bits", "512 bits"], "C"),
    ("The security of RSA rests on the difficulty of:",
     ["Computing discrete logarithms modulo a prime",
      "Finding collisions in a hash function",
      "Factoring the product of two large primes",
      "Solving systems of quadratic equations"], "C"),
    ("The bandwidth-delay product of a network path determines:",
     ["The number of hops possible", "The optimal TCP window size to saturate the path",
      "The MTU", "The TCP congestion control algorithm choice"], "B"),
    ("'p95 latency = 250 ms' for a service means:",
     ["The average of the worst 5% of requests is 250 ms",
      "95% of requests complete in 250 ms or less",
      "The 95th request of each second took 250 ms",
      "The service was down 5% of the time"], "B"),
    ("Why does int8 quantization of a neural network typically need a calibration dataset?",
     ["To choose per-tensor/per-channel scales that cover the activation value ranges",
      "To train the quantized model from scratch",
      "To convert weights to floating point", "To satisfy licensing requirements"], "A"),
]

def selftest():
    ok = True
    letters = set()
    for q, opts, key in QUESTIONS:
        if len(opts) != 4:
            print(f"  knowledge/{q[:30]}: needs 4 options"); ok = False
        if key not in "ABCD" or key not in [chr(65 + i) for i in range(len(opts))]:
            print(f"  knowledge/{q[:30]}: bad key {key}"); ok = False
        letters.add(key)
    if len(letters) < 3:
        print("  knowledge: answer letters suspiciously uniform")
    return ok

ITEMS = []

def _make(qid, q, opts, key):
    def fn(config):
        import configs as C
        cfg = C.get(config)
        body = q + "\n\n" + "\n".join(f"{chr(65+i)}. {o}" for i, o in enumerate(opts)) + \
            "\n\nReply with ONLY the letter of the correct option wrapped in \\boxed{}."
        msgs = []
        if cfg.get("system"):
            msgs.append({"role": "system", "content": cfg["system"]})
        msgs.append({"role": "user", "content": body})
        r = chat(msgs, temperature=cfg["temperature"], top_p=cfg["top_p"], effort=cfg["effort"],
                 max_tokens=8192)
        m = re.findall(r"\\boxed{\s*([ABCD])\s*}", r["content"])
        got = m[-1] if m else ""
        return {"pass": got == key, "answer": got or r["content"][:60], "key": key,
                "reasoning_tokens": r["reasoning_tokens"], "completion_tokens": r["completion_tokens"],
                "seconds": r["seconds"]}
    return {"id": "k" + str(qid + 1), "fn": fn}

ITEMS = [_make(i, *x) for i, x in enumerate(QUESTIONS)]

if __name__ == "__main__":
    print(selftest())
