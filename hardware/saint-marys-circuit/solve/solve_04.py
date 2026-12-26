import hashlib
import itertools
import json
import os
import struct
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_04")

# --- Puzzle 0: Parity-Coupled Permutation ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

probes = p0["probes"]
N = len(probes)
W = 32

# Precompute bit vectors across N probes as N-bit integers!
xbits = [0] * W
ybits = [0] * W
for idx, (x, y) in enumerate(probes):
    for b in range(W):
        if (x >> b) & 1: xbits[b] |= (1 << idx)
        if (y >> b) & 1: ybits[b] |= (1 << idx)

# For each i in 1..31, find pair (u, v) minimizing mismatches with ybits[0] ^ ybits[i]
pairs = {}
for i in range(1, W):
    diff_y = ybits[0] ^ ybits[i]
    best = None
    for u in range(W):
        for v in range(u + 1, W):
            d = (xbits[u] ^ xbits[v]) ^ diff_y
            c1 = d.bit_count()
            c0 = N - c1
            # if c1 is small, d_const = 0; if c0 is small, d_const = 1
            err = min(c0, c1)
            const_diff = 0 if c1 < c0 else 1
            if best is None or err < best[0]:
                best = (err, u, v, const_diff)
    pairs[i] = best

# Common bit among all pairs[i] is pi[0]
s = {pairs[1][1], pairs[1][2]} & {pairs[2][1], pairs[2][2]}
assert len(s) == 1
pi0 = next(iter(s))
pi = [0] * W
pi[0] = pi0
rel_c = [0] * W  # c[i] ^ c[0]
for i in range(1, W):
    err, u, v, cd = pairs[i]
    assert err <= 17
    pi[i] = v if u == pi0 else u
    rel_c[i] = cd
assert len(set(pi)) == W
print("Recovered pi:", pi)

# Majority vote across all 32 output bits for each probe to get clean (<m, x> ^ c[0])
clean_par = []
for idx, (x, y) in enumerate(probes):
    votes = []
    for i in range(W):
        yi = (y >> i) & 1
        xpi = (x >> pi[i]) & 1
        votes.append(yi ^ xpi ^ rel_c[i])
    ones = sum(votes)
    assert ones <= 1 or ones >= 31, f"Probe {idx}: votes sum {ones}"
    clean_par.append(1 if ones > 16 else 0)

# Solve GF(2) linear system for (m, c0) of 33 variables
def solve_gf2(rows, rhs, nvars):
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
                return None
    assert len(pivots) == nvars
    sol = 0
    for col in range(nvars - 1, -1, -1):
        row = pivots[col]
        val = (row >> nvars) & 1
        higher = (row & ((1 << nvars) - 1)) ^ (1 << col)
        if (higher & sol).bit_count() & 1:
            val ^= 1
        if val:
            sol |= (1 << col)
    return sol

aug_xs = [x | (1 << W) for x, _ in probes]
sol = solve_gf2(aug_xs, clean_par, W + 1)
assert sol is not None
m_mask = sol & ((1 << W) - 1)
c0 = (sol >> W) & 1
c_vec = 0
for i in range(W):
    if rel_c[i] ^ c0:
        c_vec |= (1 << i)

# Verify fault count across probes
A_rows = [(1 << pi[i]) ^ m_mask for i in range(W)]
def apply_mat(rows, v):
    out = 0
    for i, r in enumerate(rows):
        if (r & v).bit_count() & 1:
            out |= (1 << i)
    return out

faulty_probes = 0
total_bit_faults = 0
for x, y in probes:
    pred = apply_mat(A_rows, x) ^ c_vec
    if pred != y:
        faulty_probes += 1
        total_bit_faults += (pred ^ y).bit_count()
print(f"m={m_mask:08x}, c={c_vec:08x}, faulty_probes={faulty_probes}, total_bit_faults={total_bit_faults}")

# Invert A_rows over GF(2)
mat = [A_rows[i] | (1 << (W + i)) for i in range(W)]
for col in range(W):
    piv = next(r for r in range(col, W) if (mat[r] >> col) & 1)
    mat[col], mat[piv] = mat[piv], mat[col]
    for r in range(W):
        if r != col and ((mat[r] >> col) & 1):
            mat[r] ^= mat[col]
A_inv = [mat[i] >> W for i in range(W)]

msg_bytes = bytearray()
for y in p0["target"]:
    x = apply_mat(A_inv, y ^ c_vec)
    msg_bytes.extend(struct.pack("<I", x))
ans0 = msg_bytes.decode("ascii")
h0 = hashlib.sha256(ans0.encode("utf-8")).hexdigest()
print("P0 ans:", ans0, "sha256 match:", h0 == p0["answer_sha256"])
assert h0 == p0["answer_sha256"]

# --- Puzzle 1: Predicate Machine ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

probes1 = p1["probes"]
prog1 = p1["program"]
term1 = p1["terminal"]
opcodes1 = sorted({ins[0] for _, instrs, _ in probes1 for ins in instrs} | {ins[0] for ins in prog1})
assert len(opcodes1) == 4

def run_pred(cells, instrs, opmap):
    c = list(cells)
    for op, a, b, d in instrs:
        m = opmap[op]
        if (c[b] % m) < (c[d] % m):
            c[a] = (c[a] + c[b]) & 0xFF
        else:
            c[a] ^= c[d]
    return c

def inv_pred(cells, instrs, opmap):
    c = list(cells)
    for op, a, b, d in reversed(instrs):
        m = opmap[op]
        if (c[b] % m) < (c[d] % m):
            c[a] = (c[a] - c[b]) & 0xFF
        else:
            c[a] ^= c[d]
    return c

found1 = None
for perm in itertools.permutations([3, 5, 7, 11]):
    mp = dict(zip(opcodes1, perm))
    if all(run_pred(bef, instrs, mp) == aft for bef, instrs, aft in probes1):
        found1 = mp
        break

assert found1 is not None
print("Found P1 opmap:", found1)
init1 = inv_pred(term1, prog1, found1)
assert run_pred(init1, prog1, found1) == term1
ans1 = bytes(init1).hex()
h1 = hashlib.sha256(ans1.encode("utf-8")).hexdigest()
print("P1 ans:", ans1, "sha256 match:", h1 == p1["answer_sha256"])
assert h1 == p1["answer_sha256"]

submit_answer(4, f"{ans0}\n{ans1}")
