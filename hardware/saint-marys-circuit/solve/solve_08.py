from collections import Counter
import json
import os
import random
import zlib
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_08")

# --- Puzzle 0: Reversible Loom ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

W = p0["width"]
MASK = (1 << W) - 1
cal0 = p0["calibration"]

def apply_rule(B, rule, lr_standard=True):
    # lr_standard=True: bit indices increase left-to-right (bit 0 first) -> left=(i-1)%W, right=(i+1)%W
    out = 0
    for i in range(W):
        if lr_standard:
            l = (B >> ((i - 1) % W)) & 1
            c = (B >> i) & 1
            r = (B >> ((i + 1) % W)) & 1
        else:
            l = (B >> ((i + 1) % W)) & 1
            c = (B >> i) & 1
            r = (B >> ((i - 1) % W)) & 1
        if (rule >> (4 * l + 2 * c + r)) & 1:
            out |= (1 << i)
    return out

def rot_int_left(x, r):
    # standard integer bit-left rotation: bit i moves to (i+r)%W
    r %= W
    return ((x << r) | (x >> (W - r))) & MASK if r else x

def rot_list_left(x, r):
    # bit-list left rotation (bit 0 first on left): bit (i+r)%W moves to i
    r %= W
    return ((x >> r) | (x << (W - r))) & MASK if r else x

def step_fwd(A, B, steps, rule, lr_standard):
    for _ in range(steps):
        A, B = B, A ^ apply_rule(B, rule, lr_standard)
    return A, B

def step_inv(A, B, steps, rule, lr_standard):
    for _ in range(steps):
        A, B = B ^ apply_rule(A, rule, lr_standard), A
    return A, B

# Test both lr_standard and both rotation definitions
p0_candidates = []
for lr_std in (True, False):
    for rot_name, rot_fn, unrot_fn in [
        ("list_left", rot_list_left, rot_int_left),
        ("int_left", rot_int_left, rot_list_left),
    ]:
        # Find rule and r using cal[1] (2 steps) first, then verify all
        c_test = min(cal0, key=lambda x: x["steps"])
        for rule in range(256):
            A, B = step_fwd(c_test["initial"][0], c_test["initial"][1], c_test["steps"], rule, lr_std)
            for r in range(W):
                if rot_fn(A, r) == c_test["exported"][0] and rot_fn(B, r) == c_test["exported"][1]:
                    # Verify all calibration entries
                    ok = True
                    for c_item in cal0:
                        Ai, Bi = step_fwd(c_item["initial"][0], c_item["initial"][1], c_item["steps"], rule, lr_std)
                        if rot_fn(Ai, r) != c_item["exported"][0] or rot_fn(Bi, r) != c_item["exported"][1]:
                            ok = False
                            break
                    if ok:
                        tA = unrot_fn(p0["exported_terminal"][0], r)
                        tB = unrot_fn(p0["exported_terminal"][1], r)
                        iA, iB = step_inv(tA, tB, p0["main_steps"], rule, lr_std)
                        ans = f"{rule},{r},{iA},{iB}"
                        print(f"P0 match ({lr_std=}, {rot_name}): rule={rule}, r={r}, init=({iA}, {iB})")
                        p0_candidates.append((lr_std, rot_name, ans))

# --- Puzzle 1: Prism Matrix ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1_files = {x["name"]: x["json"] for x in json.load(f)}

cal1 = p1_files["calibration.json"]
cap1 = p1_files["capture.json"]
MOD = cal1["modulus"]
D = 6

# Recover channel permutation from channel_labels
perm_counts = Counter()
for cl in cal1["channel_labels"]:
    can = cl["canonical"]
    exp = cl["exported"]
    if set(can) == set(exp) and len(set(can)) == D:
        p = tuple(can.index(v) for v in exp)
        perm_counts[p] += 1
perm, pcnt = perm_counts.most_common(1)[0]
print(f"P1 export perm: {perm} (count {pcnt}/{len(cal1['channel_labels'])})")

def unpermute(exp_vec):
    can = [0] * D
    for e, c in enumerate(perm):
        can[c] = exp_vec[e]
    return can

samples = [(s["id"], s["stimulus"], unpermute(s["exported"])) for s in cal1["samples"]]

def solve_mod_multi(A_in, B_in, p):
    # A_in is n x n, B_in is n x k
    n = len(A_in)
    k = len(B_in[0])
    M = [list(A_in[r]) + list(B_in[r]) for r in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % p != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        M[col] = [(v * inv) % p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(n + k)]
    return [M[r][n:] for r in range(n)]

rng = random.Random(99)
aff = None
for _ in range(10000):
    sub = rng.sample(samples, D + 1)
    X = [s[1] + [1] for s in sub]
    Y = [s[2] for s in sub]
    sol = solve_mod_multi(X, Y, MOD)
    if sol is None:
        continue
    # sol is (D+1) x D: row r of A is [sol[c][r] for c in range(D)], b[r] = sol[D][r]
    A_rows = [[sol[c][r] for c in range(D)] for r in range(D)]
    b_vec = [sol[D][r] for r in range(D)]
    bad_ids = []
    for sid, x, y in samples:
        pred = [(sum(A_rows[r][c] * x[c] for c in range(D)) + b_vec[r]) % MOD for r in range(D)]
        if pred != y:
            bad_ids.append(sid)
    if len(bad_ids) == cal1["sample_faults"]:
        aff = (A_rows, b_vec, sorted(bad_ids))
        break

assert aff is not None
A_rows, b_vec, bad_ids = aff
print("P1 bad_ids:", bad_ids)

# Invert A_rows mod MOD
I_mat = [[1 if r == c else 0 for c in range(D)] for r in range(D)]
A_inv = solve_mod_multi(A_rows, I_mat, MOD)
assert A_inv is not None

alpha = cap1["alphabet"]
prev_fb = cap1["initial_feedback"]
pt_chars = []
for blk in cap1["blocks"]:
    y_can = unpermute(blk)
    yb = [(y_can[i] - b_vec[i]) % MOD for i in range(D)]
    inp = [sum(A_inv[r][c] * yb[c] for c in range(D)) % MOD for r in range(D)]
    pt = [(inp[i] - prev_fb[i]) % MOD for i in range(D)]
    pt_chars.extend(alpha[v] for v in pt)
    prev_fb = y_can

pt_str = "".join(pt_chars)
crc = zlib.crc32(pt_str.encode("ascii")) & 0xffffffff
print(f"P1 plaintext: {pt_str}, crc match: {crc == cap1['crc32']}")
assert crc == cap1["crc32"]

ans1 = f"{pt_str}|{','.join(bad_ids)}"

# Try p0 candidates
for lr_std, rot_name, ans0 in p0_candidates:
    try:
        print(f"Trying {lr_std=}, {rot_name}...")
        submit_answer(8, f"{ans0}\n{ans1}")
        break
    except Exception as ex:
        print(f"  failed: {ex}")
