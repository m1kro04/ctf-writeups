import hashlib
import itertools
import json
import os
import random
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_03")

# --- Puzzle 0: Halfword Machine ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

probes = p0["probes"]
prog = p0["program"]
term = p0["terminal"]
nreg = len(term)
opcodes = sorted({ins[0] for _, instrs, _ in probes for ins in instrs} | {ins[0] for ins in prog})
print("P0 opcodes:", opcodes)
assert len(opcodes) == 7

def rol16(v, k):
    k &= 15
    return ((v << k) | (v >> (16 - k))) & 0xFFFF if k else v

def ror16(v, k):
    k &= 15
    return ((v >> k) | (v << (16 - k))) & 0xFFFF if k else v

def run_hw(regs, instrs, opmap):
    r = list(regs)
    for op, a, b in instrs:
        nm = opmap[op]
        if nm == "XOR":
            r[a] ^= b
        elif nm == "ADD":
            r[a] = (r[a] + b) & 0xFFFF
        elif nm == "ROT":
            r[a] = rol16(r[a], b)
        elif nm == "SWAP":
            if b >= nreg: return None
            r[a], r[b] = r[b], r[a]
        elif nm == "MIX":
            if b >= nreg or a == b: return None
            r[a] = (r[a] + r[b]) & 0xFFFF
        elif nm == "MUL":
            r[a] = (r[a] * ((2 * b + 1) & 0xFFFF)) & 0xFFFF
        elif nm == "ANDXOR":
            if b >= nreg or a == b: return None
            r[a] ^= (r[b] & 0xFFF0)
    return r

def inv_hw(regs, instrs, opmap):
    r = list(regs)
    for op, a, b in reversed(instrs):
        nm = opmap[op]
        if nm == "XOR":
            r[a] ^= b
        elif nm == "ADD":
            r[a] = (r[a] - b) & 0xFFFF
        elif nm == "ROT":
            r[a] = ror16(r[a], b)
        elif nm == "SWAP":
            r[a], r[b] = r[b], r[a]
        elif nm == "MIX":
            r[a] = (r[a] - r[b]) & 0xFFFF
        elif nm == "MUL":
            r[a] = (r[a] * pow((2 * b + 1) & 0xFFFF, -1, 65536)) & 0xFFFF
        elif nm == "ANDXOR":
            r[a] ^= (r[b] & 0xFFF0)
    return r

OPNAMES = ["XOR", "ADD", "ROT", "SWAP", "MIX", "MUL", "ANDXOR"]
found_map = None
for perm in itertools.permutations(OPNAMES):
    mp = dict(zip(opcodes, perm))
    if all(run_hw(bef, instrs, mp) == aft for bef, instrs, aft in probes):
        found_map = mp
        break

assert found_map is not None
print("Found P0 opmap:", found_map)
init_regs = inv_hw(term, prog, found_map)
assert run_hw(init_regs, prog, found_map) == term
ans0 = ",".join(map(str, init_regs))
h0 = hashlib.sha256(ans0.encode("utf-8")).hexdigest()
print("P0 ans:", ans0, "sha256 match:", h0 == p0["answer_sha256"])
assert h0 == p0["answer_sha256"]

# --- Puzzle 1: Binary Lattice ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

W = p1["width"]
traces = p1["traces"]
max_f = p1["max_faults_per_output_bit"]
xs = [t[0] for t in traces]
ys = [t[1] for t in traces]
# Augmented input vector: bit 0..W-1 are x bits, bit W is 1 (constant)
aug_xs = [x | (1 << W) for x in xs]

def solve_gf2(rows, rhs, nvars):
    # rows is list of int bitmasks of length nvars; rhs is list of 0/1
    mat = [r | (b << nvars) for r, b in zip(rows, rhs)]
    pivots = {}
    for row in mat:
        for col in range(nvars):
            if (row >> col) & 1:
                if col in pivots:
                    row ^= pivots[col]
                else:
                    pivots[col] = row
                    break
        else:
            if (row >> nvars) & 1:
                return None  # inconsistent
    if len(pivots) < nvars:
        return None
    # back-substitute
    sol = 0
    for col in range(nvars - 1, -1, -1):
        row = pivots[col]
        val = (row >> nvars) & 1
        higher = (row & ((1 << nvars) - 1)) ^ (1 << col)
        if bin(higher & sol).count("1") & 1:
            val ^= 1
        if val:
            sol |= (1 << col)
    return sol

rng = random.Random(123)
A_rows = []
c_vec = 0
n_tr = len(traces)
for bit in range(W):
    y_bits = [(y >> bit) & 1 for y in ys]
    found = None
    for attempt in range(5000):
        idxs = rng.sample(range(n_tr), W + 1)
        sol = solve_gf2([aug_xs[i] for i in idxs], [y_bits[i] for i in idxs], W + 1)
        if sol is None:
            continue
        errs = sum(1 for i in range(n_tr) if (bin(aug_xs[i] & sol).count("1") & 1) != y_bits[i])
        if errs <= max_f:
            found = (sol, errs)
            break
    assert found is not None, f"Failed on output bit {bit}"
    sol, errs = found
    row_mask = sol & ((1 << W) - 1)
    const_bit = (sol >> W) & 1
    A_rows.append(row_mask)
    if const_bit:
        c_vec |= (1 << bit)
    print(f"Bit {bit:2d}: mask={row_mask:05x} const={const_bit} errs={errs}")

# Invert A over GF(2): solve A * x = y ^ c for each y
# Let's compute A_inv rows via Gauss-Jordan
mat = [A_rows[i] | (1 << (W + i)) for i in range(W)]
for col in range(W):
    piv = None
    for r in range(col, W):
        if (mat[r] >> col) & 1:
            piv = r
            break
    assert piv is not None, "Singular matrix!"
    mat[col], mat[piv] = mat[piv], mat[col]
    for r in range(W):
        if r != col and ((mat[r] >> col) & 1):
            mat[r] ^= mat[col]

A_inv = [mat[i] >> W for i in range(W)]

def apply_mat(rows, v):
    out = 0
    for i, r in enumerate(rows):
        if bin(r & v).count("1") & 1:
            out |= (1 << i)
    return out

# Verify A_inv * A == I
for i in range(W):
    assert apply_mat(A_inv, apply_mat(A_rows, 1 << i)) == (1 << i)

recovered = [apply_mat(A_inv, y ^ c_vec) for y in p1["capture"]]
ans1 = ",".join(f"{x:05x}" for x in recovered)
print("P1 ans:", ans1[:100], "...")

submit_answer(3, f"{ans0}\n{ans1}")
