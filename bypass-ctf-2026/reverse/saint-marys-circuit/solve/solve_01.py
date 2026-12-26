import itertools
import json
import os
import random
import zlib
import numpy as np
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_01")

# --- Puzzle 0: Postfix Scriptorium ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    d0 = json.load(f)[0]["json"]

OPS = {
    "ADD": lambda a, b: (a + b) & 0xFF,
    "SUB": lambda a, b: (a - b) & 0xFF,
    "MUL": lambda a, b: (a * b) & 0xFF,
    "XOR": lambda a, b: a ^ b,
    "ROL": lambda a, b: (((a << (b & 7)) | (a >> ((8 - (b & 7)) & 7))) & 0xFF) if (b & 7) else a,
    "MIX": lambda a, b: (3 * a + 5 * b) & 0xFF,
}

def eval_expr(expr, mapping):
    st = []
    for tok in expr:
        if isinstance(tok, int):
            st.append(tok)
        else:
            b = st.pop()
            a = st.pop()
            st.append(OPS[mapping[tok]](a, b))
    assert len(st) == 1
    return st[0]

tags = d0["operators"]
op_names = list(OPS.keys())
best_m0 = None
for perm in itertools.permutations(op_names):
    mp = dict(zip(tags, perm))
    mismatches = sum(1 for c in d0["calibration"] if eval_expr(c["expression"], mp) != c["result"])
    if mismatches == d0["faults"]:
        msg_bytes = bytes(eval_expr(e, mp) for e in d0["program"])
        crc = zlib.crc32(msg_bytes) & 0xffffffff
        if crc == d0["crc32"]:
            best_m0 = (mp, msg_bytes.decode("ascii"))
            break

assert best_m0 is not None
mp, msg0 = best_m0
pairs_str = ",".join(f"{t}:{mp[t]}" for t in sorted(tags))
ans0 = f"{msg0}|{pairs_str}"
print("Puzzle 0:", ans0)

# --- Puzzle 1: Resonance Kernel ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    d1_list = json.load(f)
cal1 = {x["name"]: x["json"] for x in d1_list}["impulse-calibration.json"]
ring1 = {x["name"]: x["json"] for x in d1_list}["shuffled-ring.json"]

trials = cal1["trials"]
# y - x[0] = sum_{i=1..8} c[i]*x[i] + bias
rng = random.Random(42)
kernel = None
for _ in range(10000):
    sub = rng.sample(trials, 9)
    A = np.array([[x[i] for i in range(1, 9)] + [1] for x, y in sub], dtype=float)
    b = np.array([y - x[0] for x, y in sub], dtype=float)
    if abs(np.linalg.det(A)) < 1e-6:
        continue
    sol = np.linalg.solve(A, b)
    cand = [int(round(v)) for v in sol]
    c = [1] + cand[:8]
    bias = cand[8]
    if not all(cal1["coefficient_range"][0] <= v <= cal1["coefficient_range"][1] for v in c):
        continue
    if not (cal1["bias_range"][0] <= bias <= cal1["bias_range"][1]):
        continue
    bad = sum(1 for x, y in trials if sum(ci * xi for ci, xi in zip(c, x)) + bias != y)
    if bad == cal1["faults"]:
        kernel = (c, bias)
        break

assert kernel is not None
c, bias = kernel
print("Recovered kernel:", c, "bias:", bias)

samples = ring1["samples"]
hist = ring1["history_oldest_first"]
msg1 = None
for rot in range(len(samples)):
    ys = samples[rot:] + samples[:rot]
    buf = list(hist)
    ok = True
    for y in ys:
        # buf[-1] is newest previous, buf[-8] is oldest
        pred = bias + sum(c[k] * buf[-k] for k in range(1, 9))
        x_cur = y - pred
        if not (0 <= x_cur <= 127):
            ok = False
            break
        buf.append(x_cur)
    if ok:
        cand_bytes = bytes(buf[8:])
        if (zlib.crc32(cand_bytes) & 0xffffffff) == ring1["message_crc32"]:
            msg1 = cand_bytes.decode("ascii")
            print(f"Found rotation {rot}: {msg1}")
            break

assert msg1 is not None
ans1 = f"{msg1}|{','.join(map(str, c + [bias]))}"
print("Puzzle 1:", ans1)

full_ans = f"{ans0}\n{ans1}"
submit_answer(1, full_ans)
