import base64
from collections import Counter
import itertools
import json
import os
import random
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_20")

# --- Puzzle 0: Field of Mirrors ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0_files = {x["name"]: x["json"] for x in json.load(f)}

bench = p0_files["bench.json"]
mirrors = p0_files["mirrors.json"]

def is_prime(n):
    if n < 2: return False
    if n % 2 == 0: return n == 2
    d = 3
    while d * d <= n:
        if n % d == 0: return False
        d += 2
    return True

# 1. Recover prime
p_lo, p_hi = bench["prime_interval"]
reg_tests = bench["register_tests"]
reg_faults = bench["register_faults"]
primes_found = []
for p in range(p_lo, p_hi + 1):
    if not is_prime(p):
        continue
    bad = sum(1 for a, b, c, res in reg_tests if (a * b + c) % p != res)
    if bad == reg_faults:
        primes_found.append(p)
print("P0 primes found:", primes_found)
assert len(primes_found) == 1
P = primes_found[0]

# 2. Recover tag_calibration: tag = (gain * x + bias) % P
tag_cal = bench["tag_calibration"]
tag_faults = bench["tag_faults"]
gb_found = None
for i in range(len(tag_cal)):
    x1, t1 = tag_cal[i]
    for j in range(i + 1, len(tag_cal)):
        x2, t2 = tag_cal[j]
        if x1 == x2: continue
        g = ((t1 - t2) * pow((x1 - x2) % P, -1, P)) % P
        if g == 0: continue
        b = (t1 - g * x1) % P
        bad = sum(1 for x, t in tag_cal if (g * x + b) % P != t)
        if bad == tag_faults:
            gb_found = (g, b)
            break
    if gb_found:
        break
assert gb_found is not None
gain, bias = gb_found
print(f"P0 recovered: prime={P}, gain={gain}, bias={bias}")

inv_gain = pow(gain, -1, P)
m_rows = []
for r in mirrors["rows"]:
    x = ((r["tag"] - bias) * inv_gain) % P
    m_rows.append((x, r["pair"]))

deg = mirrors["degree"]
bad_cnt = mirrors["corrupted_pairs"]

def solve_mod(A_in, b_in, p):
    n = len(b_in)
    M = [list(A_in[r]) + [b_in[r] % p] for r in range(n)]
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
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(n + 1)]
    return [M[r][n] for r in range(n)]

def eval_poly(coeffs, x, p):
    v = 0
    for c in reversed(coeffs):
        v = (v * x + c) % p
    return v

def poly_mul(a, b, p):
    res = [0] * (len(a) + len(b) - 1)
    for i, ai in enumerate(a):
        for j, bj in enumerate(b):
            res[i + j] = (res[i + j] + ai * bj) % p
    return res

def mod_sqrt(a, p):
    a %= p
    if a == 0: return 0
    assert pow(a, (p - 1) // 2, p) == 1
    q = p - 1
    s = 0
    while q % 2 == 0:
        q //= 2
        s += 1
    z = 2
    while pow(z, (p - 1) // 2, p) != p - 1:
        z += 1
    m = s
    c = pow(z, q, p)
    t = pow(a, q, p)
    r = pow(a, (q + 1) // 2, p)
    while t != 1:
        i = 1
        tmp = (t * t) % p
        while tmp != 1:
            tmp = (tmp * tmp) % p
            i += 1
        b = pow(c, 1 << (m - i - 1), p)
        m = i
        c = (b * b) % p
        t = (t * c) % p
        r = (r * b) % p
    return r

rng = random.Random(20)
S_poly = None
good_rows = None
bad_rows = None
for _ in range(10000):
    sub = rng.sample(m_rows, deg + 1)
    A = [[pow(x, k, P) for k in range(deg + 1)] for x, _ in sub]
    b = [(pair[0] + pair[1]) % P for _, pair in sub]
    sol = solve_mod(A, b, P)
    if sol is None:
        continue
    good = [r for r in m_rows if eval_poly(sol, r[0], P) == (r[1][0] + r[1][1]) % P]
    bad = [r for r in m_rows if eval_poly(sol, r[0], P) != (r[1][0] + r[1][1]) % P]
    if len(bad) == bad_cnt:
        S_poly = sol
        good_rows = good
        bad_rows = bad
        break

assert S_poly is not None
print(f"P0 S(x) recovered: good={len(good_rows)}, bad={len(bad_rows)}")

m_deg = 2 * deg
sub_m = good_rows[:m_deg + 1]
A_m = [[pow(x, k, P) for k in range(m_deg + 1)] for x, _ in sub_m]
b_m = [(pair[0] * pair[1]) % P for _, pair in sub_m]
M_poly = solve_mod(A_m, b_m, P)
assert M_poly is not None
for x, pair in good_rows:
    assert eval_poly(M_poly, x, P) == (pair[0] * pair[1]) % P
for x, pair in bad_rows:
    assert eval_poly(M_poly, x, P) != (pair[0] * pair[1]) % P

S2 = poly_mul(S_poly, S_poly, P)
Delta = [(S2[i] - 4 * M_poly[i]) % P for i in range(m_deg + 1)]
assert Delta[m_deg] != 0
D_poly = [0] * (deg + 1)
D_poly[deg] = mod_sqrt(Delta[m_deg], P)
inv_2d = pow((2 * D_poly[deg]) % P, -1, P)
for k in range(deg - 1, -1, -1):
    acc = 0
    for i in range(k + 1, deg):
        j = deg + k - i
        acc = (acc + D_poly[i] * D_poly[j]) % P
    D_poly[k] = ((Delta[deg + k] - acc) * inv_2d) % P
assert poly_mul(D_poly, D_poly, P) == Delta

inv2 = pow(2, -1, P)
P_poly = [((S_poly[i] + D_poly[i]) * inv2) % P for i in range(deg + 1)]
Q_poly = [((S_poly[i] - D_poly[i]) * inv2) % P for i in range(deg + 1)]
assert P_poly[deg] != 0 and Q_poly[deg] != 0 and P_poly[deg] != Q_poly[deg]
for x, pair in good_rows:
    assert sorted([eval_poly(P_poly, x, P), eval_poly(Q_poly, x, P)]) == sorted(pair)

small_poly, large_poly = sorted([P_poly, Q_poly])
bad_xs = sorted(x for x, _ in bad_rows)
ans0 = (
    f"{P},{gain},{bias}|"
    + ",".join(map(str, small_poly))
    + "|"
    + ",".join(map(str, large_poly))
    + "|"
    + ",".join(map(str, bad_xs))
)
print("P0 ans:", ans0)

# --- Puzzle 1: Packed Oracle ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1_items = {x["name"]: x for x in json.load(f)}

asm = p1_items["assembler-fixtures.json"]["json"]
ct1 = p1_items["compound-traces.json"]["json"]
prog_bin = base64.b64decode(p1_items["program.bin"]["base64"])
term_exp = bytes.fromhex(p1_items["terminal.json"]["json"]["exported"])

# 1. Recover 3-byte field order and masks
fixtures = [(fx["logical"], bytes.fromhex(fx["packed"])) for fx in asm["fixtures"]]
best_pack = None
for perm in itertools.permutations([0, 1, 2]):
    # For each serialized byte slot s, find most common mask
    masks = []
    for s in range(3):
        cnt = Counter(pk[s] ^ log[perm[s]] for log, pk in fixtures)
        masks.append(cnt.most_common(1)[0][0])
    good_fx = sum(
        1 for log, pk in fixtures
        if all((log[perm[s]] ^ masks[s]) == pk[s] for s in range(3))
    )
    if best_pack is None or good_fx > best_pack[0]:
        best_pack = (good_fx, list(perm), masks)

good_fx, field_order, field_masks = best_pack
print(f"P1 packing: field_order={field_order}, masks={field_masks}, good={good_fx}/{len(fixtures)} (expected {len(fixtures)-asm['faults']})")
assert good_fx == len(fixtures) - asm["faults"]

def unpack_stream(raw_bytes):
    assert len(raw_bytes) % 3 == 0
    out = []
    for i in range(0, len(raw_bytes), 3):
        log = [0, 0, 0]
        for s in range(3):
            log[field_order[s]] = raw_bytes[i + s] ^ field_masks[s]
        out.append(tuple(log))
    return out

# 2. Recover register export order from compound traces
nreg = ct1["registers"]
traces1 = ct1["traces"]
export_order = []
for slot in range(nreg):
    scores = []
    for canon in range(nreg):
        m = sum(
            1 for tr in traces1
            if bytes.fromhex(tr["before"])[canon] == bytes.fromhex(tr["exported_after"])[slot]
        )
        scores.append((m, canon))
    scores.sort(reverse=True)
    export_order.append(scores[0][1])
assert len(set(export_order)) == nreg
print("P1 export_order:", export_order)

def unscramble(exp_b):
    out = bytearray(nreg)
    for slot, can in enumerate(export_order):
        out[can] = exp_b[slot]
    return bytes(out)

parsed_traces = [
    (bytes.fromhex(tr["before"]), unpack_stream(bytes.fromhex(tr["packed_stream"])), unscramble(bytes.fromhex(tr["exported_after"])))
    for tr in traces1
]
prog_ins = unpack_stream(prog_bin)
opcodes = sorted({ins[0] for _, instrs, _ in parsed_traces for ins in instrs} | {ins[0] for ins in prog_ins})
print("P1 opcodes:", opcodes, "prog len:", len(prog_ins))
assert len(opcodes) == 7

def rol8(v, k):
    k &= 7
    return ((v << k) | (v >> (8 - k))) & 0xFF if k else v

def ror8(v, k):
    k &= 7
    return ((v >> k) | (v << (8 - k))) & 0xFF if k else v

def run_vm(regs, instrs, opmap):
    r = list(regs)
    for op, a, b in instrs:
        nm = opmap[op]
        if nm == "XOR":
            r[a] ^= b
        elif nm == "ADD":
            r[a] = (r[a] + b) & 0xFF
        elif nm == "ROL":
            r[a] = rol8(r[a], b)
        elif nm == "SWAP":
            if b >= nreg or a == b: return None
            r[a], r[b] = r[b], r[a]
        elif nm == "MIX":
            if b >= nreg or a == b: return None
            r[a] = (r[a] + r[b]) & 0xFF
        elif nm == "MUL":
            r[a] = (r[a] * (b | 1)) & 0xFF
        elif nm == "XORMIX":
            if b >= nreg or a == b: return None
            r[a] ^= r[b]
    return bytes(r)

def inv_vm(regs, instrs, opmap):
    r = list(regs)
    for op, a, b in reversed(instrs):
        nm = opmap[op]
        if nm == "XOR":
            r[a] ^= b
        elif nm == "ADD":
            r[a] = (r[a] - b) & 0xFF
        elif nm == "ROL":
            r[a] = ror8(r[a], b)
        elif nm == "SWAP":
            r[a], r[b] = r[b], r[a]
        elif nm == "MIX":
            r[a] = (r[a] - r[b]) & 0xFF
        elif nm == "MUL":
            r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xFF
        elif nm == "XORMIX":
            r[a] ^= r[b]
    return bytes(r)

found_opmap = None
for perm in itertools.permutations(["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]):
    mp = dict(zip(opcodes, perm))
    ok = True
    for bef, instrs, aft in parsed_traces:
        if run_vm(bef, instrs, mp) != aft:
            ok = False
            break
    if ok:
        found_opmap = mp
        break

assert found_opmap is not None
print("P1 opmap:", found_opmap)

term_canon = unscramble(term_exp)
init_canon = inv_vm(term_canon, prog_ins, found_opmap)
assert run_vm(init_canon, prog_ins, found_opmap) == term_canon

ans1 = (
    init_canon.hex()
    + "|"
    + ",".join(map(str, field_order))
    + "|"
    + ",".join(map(str, field_masks))
    + "|"
    + ",".join(map(str, export_order))
    + "|"
    + ",".join(f"{op}:{found_opmap[op]}" for op in sorted(opcodes))
)
print("P1 ans:", ans1)

submit_answer(20, f"{ans0}\n{ans1}")
