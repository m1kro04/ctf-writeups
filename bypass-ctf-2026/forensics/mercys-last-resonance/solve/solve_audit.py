import os
import json, hashlib, hmac, struct
from fractions import Fraction

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fitted_banks.json")) as f:
    banks = json.load(f)

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sealed_audit_plain.bin")) as f:
    audit = json.load(f)

rows = audit['rows']
spans = [r['right_bank'] - r['left_bank'] for r in rows]
print("Number of rows:", len(rows), "min/max span (right - left):", min(spans), max(spans))
pairs = sorted(set((r['left_bank'], r['right_bank']) for r in rows))
print("Unique bank pairs:", len(pairs), "max span pairs:", [p for p in pairs if p[1] - p[0] == max(spans)])

# Sort the 8 coefficient vectors lexicographically per bank
sorted_coeffs = [sorted(b['coeffs']) for b in banks]

# Check that all 8 vectors per bank are distinct and form a perfect matching under intersection register
def poly_from_roots_16u(g, roots):
    p = [g]
    for r in roots:
        np_ = [0] * (len(p) + 1)
        for i, c in enumerate(p):
            np_[i] += -r * c
            np_[i + 1] += 16 * c
        p = np_
    return p

def compute_area_ticks(g, roots):
    p = [Fraction(g)]
    for r in roots:
        np_ = [Fraction(0)] * (len(p) + 1)
        for i, c in enumerate(p):
            np_[i] += -r * c
            np_[i + 1] += c
        p = np_
    def F(x):
        x = Fraction(x)
        return sum(c * (x ** (i + 1)) / (i + 1) for i, c in enumerate(p))
    val = sum(abs(F(r2) - F(r1)) for r1, r2 in zip(roots[:-1], roots[1:])) * 12
    assert val.denominator == 1
    return int(val)

lookup_Q = {tuple(poly_from_roots_16u(g, [r1, r2])): (g, [r1, r2])
            for r1 in range(1, 5) for r2 in range(12, 16) for g in range(3, 10)}
lookup_CR = {tuple(poly_from_roots_16u(g, [r1, r2, r3])): (g, [r1, r2, r3])
             for r1 in range(1, 5) for r2 in range(5, 12) for r3 in range(12, 16) for g in range(1, 4)}

partners = [{} for _ in range(24)]
for binfo in banks:
    b = binfo['bank']
    mode = binfo['mode']
    rho = binfo['rho']
    cs = sorted_coeffs[b]
    assert len(set(tuple(c) for c in cs)) == 8
    lookup = lookup_Q if mode == 'Q' else lookup_CR
    for i in range(8):
        for j in range(i + 1, 8):
            d1 = tuple(cs[i][k] - cs[j][k] for k in range(len(cs[i])))
            d2 = tuple(-x for x in d1)
            hit = lookup.get(d1) or lookup.get(d2)
            if hit is not None:
                g, roots = hit
                src = roots[0] - 1
                dst = roots[-1] - 12
                tag = (g - 3) if mode == 'Q' else (roots[1] - 5)
                area = compute_area_ticks(g, roots)
                assert i not in partners[b] and j not in partners[b], f"Non-matching in bank {b}"
                partners[b][i] = (j, src, dst, tag, g, area)
                partners[b][j] = (i, src, dst, tag, g, area)
    assert len(partners[b]) == 8, f"Not a perfect matching in bank {b}: {len(partners[b])}"
print("All 24 banks have exact perfect matchings of their 8 equations!")

# Precompute pairwise disagreement costs cost[(u, v)][i][j] for u < v
def proj(coeffs, x, m):
    d = len(coeffs) - 1
    acc = 0
    for k, ck in enumerate(coeffs):
        acc += ck * (x ** k) * (16 ** (d - k))
    return acc % m

def apply_op(op, x, y, m):
    if op == 'sum':
        return (x + y) % m
    elif op == 'difference':
        return (x - y) % m
    elif op == 'product':
        return (x * y) % m
    elif op == 'sum_twice':
        return (x + 2 * y) % m
    else:
        raise ValueError(op)

pair_cost = {}
for row in rows:
    lb, rb = row['left_bank'], row['right_bank']
    assert lb < rb
    lp, rp = row['left_point'], row['right_point']
    m = row['modulus']
    op = row['operation']
    w = row['weight']
    obs = row['observed']
    if (lb, rb) not in pair_cost:
        pair_cost[(lb, rb)] = [[0] * 8 for _ in range(8)]
    mat = pair_cost[(lb, rb)]
    lx = [proj(sorted_coeffs[lb][i], lp, m) for i in range(8)]
    ry = [proj(sorted_coeffs[rb][j], rp, m) for j in range(8)]
    for i in range(8):
        for j in range(8):
            if apply_op(op, lx[i], ry[j], m) != obs:
                mat[i][j] += w

# Check bandwidth!
bw = max(rb - lb for lb, rb in pair_cost)
print("Graph bandwidth:", bw)

if bw <= 3:
    # Exact DP over window of size bw!
    # State at step b (after choosing banks 0..b): tuple of last min(b+1, bw) choices
    # Track (min_cost, lex_best_seq)
    dp = {(): (0, ())}
    for b in range(24):
        new_dp = {}
        win_len = min(b, bw)
        # Edges ending at b: (u, b) with b - bw <= u < b
        inc = [(u, pair_cost[(u, b)]) for u in range(max(0, b - bw), b) if (u, b) in pair_cost]
        for state, (c_so_far, seq) in dp.items():
            for choice in range(8):
                add = 0
                for u, mat in inc:
                    # index of u in state: state holds banks [b - win_len .. b - 1]
                    u_choice = state[u - (b - win_len)]
                    add += mat[u_choice][choice]
                nc = c_so_far + add
                nseq = seq + (choice,)
                nstate = (state + (choice,))[-bw:]
                cur = new_dp.get(nstate)
                if cur is None or nc < cur[0] or (nc == cur[0] and nseq < cur[1]):
                    new_dp[nstate] = (nc, nseq)
        dp = new_dp
    best_cost, best_seq = min(dp.values())
    # Count how many sequences achieve best_cost? Also check second best!
    print(f"Minimum weighted disagreement: {best_cost} (expected {audit['minimum_weighted_disagreement']})")
    print(f"Best sequence: {best_seq}")
else:
    raise RuntimeError(f"Bandwidth {bw} > 3, need ILP/branch-and-bound!")

# Build terminal_material and decrypt sealed_polarity_ledger!
# [bank_index,mode,rho_quarters,chosen_coefficient_vector,its authenticated intersection partner vector,source,destination,tag,scale,area_ticks]
material = []
for b in range(24):
    ci = best_seq[b]
    pi, src, dst, tag, g, area = partners[b][ci]
    binfo = banks[b]
    rec = [b, binfo['mode'], binfo['rho'], sorted_coeffs[b][ci], sorted_coeffs[b][pi], src, dst, tag, g, area]
    material.append(rec)

ser = json.dumps(material, separators=(',', ':'), ensure_ascii=True).encode('ascii')
key = hashlib.sha256(ser).digest()
ct = bytes.fromhex(audit['sealed_polarity_ledger']['ciphertext_hex'])
target_sha = audit['sealed_polarity_ledger']['plaintext_sha256']

n_blocks = (len(ct) + 31) // 32
stream = b"".join(hmac.new(key, struct.pack('>I', ctr), hashlib.sha256).digest() for ctr in range(n_blocks))[:len(ct)]
pt = bytes(a ^ b for a, b in zip(ct, stream))
sha = hashlib.sha256(pt).hexdigest()
print(f"Polarity ledger sha256={sha} (expected {target_sha}) -> {'MATCH!!' if sha == target_sha else 'NO MATCH'}")
if sha == target_sha:
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "polarity_ledger.bin")
    with open(out_path, 'wb') as f:
        f.write(pt)
    print("Decrypted polarity ledger:")
    print(pt.decode('utf-8', errors='replace'))
