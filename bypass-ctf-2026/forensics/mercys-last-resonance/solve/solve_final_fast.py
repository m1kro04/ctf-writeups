import os
import json, hashlib, hmac, struct, time
from fractions import Fraction
from decimal import Decimal, getcontext

getcontext().prec = 100

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fitted_banks.json")) as f:
    banks = json.load(f)

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "polarity_ledger.bin")) as f:
    ledger = json.load(f)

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

entries = []
for binfo in banks:
    b = binfo['bank']
    mode = binfo['mode']
    rho = binfo['rho']
    coeffs = binfo['coeffs']
    lookup = lookup_Q if mode == 'Q' else lookup_CR
    edges = []
    for i in range(8):
        for j in range(i + 1, 8):
            d1 = tuple(coeffs[i][k] - coeffs[j][k] for k in range(len(coeffs[i])))
            d2 = tuple(-x for x in d1)
            hit = lookup.get(d1) or lookup.get(d2)
            if hit is not None:
                g, roots = hit
                c_lo, c_hi = (coeffs[i], coeffs[j]) if coeffs[i] < coeffs[j] else (coeffs[j], coeffs[i])
                src = roots[0] - 1
                dst = roots[-1] - 12
                tag = (g - 3) if mode == 'Q' else (roots[1] - 5)
                area = compute_area_ticks(g, roots)
                rec = [b, mode, rho, c_lo, c_hi, src, dst, tag, g, area]
                edges.append(rec)
    edges.sort()
    entries.extend(edges[:(3 if b <= 7 else 2)])

weights = [int.from_bytes(hashlib.sha256(json.dumps(e, separators=(',', ':'), ensure_ascii=True).encode('ascii')).digest()[:24], 'big') for e in entries]
target = int(ledger['checksum_decimal'])

# Fast C-Decimal GSO LLL with exact integer basis B!
def lll_decimal(basis, delta=Decimal('0.99')):
    B = [list(row) for row in basis]
    m = len(B)
    n = len(B[0])
    half = Decimal('0.5')

    # Maintain exact Gram matrix G[i][j] = dot(B[i], B[j]) as Python ints (fast!)
    # and compute Cholesky / GSO in Decimal (100 digits precision, C-accelerated!)
    def dot_int(u, v):
        return sum(a * b for a, b in zip(u, v))

    G = [[dot_int(B[i], B[j]) for j in range(m)] for i in range(m)]
    mu = [[Decimal(0)] * m for _ in range(m)]
    B_norm = [Decimal(0)] * m

    def update_gso(start_i):
        for i in range(start_i, m):
            Gi = G[i]
            mui = mu[i]
            for j in range(i):
                s = Decimal(Gi[j])
                muj = mu[j]
                for l in range(j):
                    s -= mui[l] * muj[l] * B_norm[l]
                mui[j] = s / B_norm[j]
            s = Decimal(Gi[i])
            for l in range(i):
                s -= mui[l] * mui[l] * B_norm[l]
            B_norm[i] = s

    def update_gso_row(i):
        Gi = G[i]
        mui = mu[i]
        for j in range(i):
            s = Decimal(Gi[j])
            muj = mu[j]
            for l in range(j):
                s -= mui[l] * muj[l] * B_norm[l]
            mui[j] = s / B_norm[j]
        s = Decimal(Gi[i])
        for l in range(i):
            s -= mui[l] * mui[l] * B_norm[l]
        B_norm[i] = s

    update_gso(0)
    k = 1
    swaps = 0
    while k < m:
        # Size reduce row k against j = k-1 down to 0
        # Wait: standard LLL reduces k-1 first, checks Lovasz, then reduces k-2..0
        for j in range(k - 1, -1, -1):
            val = mu[k][j]
            if val > half or val < -half:
                q = int((val + half).to_integral_value(rounding='ROUND_FLOOR'))
                if q != 0:
                    Bk = B[k]
                    Bj = B[j]
                    for c in range(n):
                        Bk[c] -= q * Bj[c]
                    # Update Gram matrix row/col k
                    Gk = G[k]
                    Gj = G[j]
                    q2 = q * q
                    q2gjj = q2 * Gj[j]
                    gkk_new = Gk[k] - 2 * q * Gk[j] + q2gjj
                    for i in range(m):
                        if i != k:
                            v = Gk[i] - q * Gj[i]
                            Gk[i] = v
                            G[i][k] = v
                    Gk[k] = gkk_new
                    # Update mu[k][0..j]
                    muk = mu[k]
                    muj = mu[j]
                    qd = Decimal(q)
                    for l in range(j):
                        muk[l] -= qd * muj[l]
                    muk[j] -= qd
        # Recompute GSO row k for cleanliness before Lovasz? Not needed if prec=100, let's check Lovasz
        if B_norm[k] >= (delta - mu[k][k - 1] * mu[k][k - 1]) * B_norm[k - 1]:
            k += 1
        else:
            # Swap k and k-1
            B[k], B[k - 1] = B[k - 1], B[k]
            G[k], G[k - 1] = G[k - 1], G[k]
            for i in range(m):
                G[i][k], G[i][k - 1] = G[i][k - 1], G[i][k]
            # Fast GSO swap update
            nu = mu[k][k - 1]
            alpha = B_norm[k] + nu * nu * B_norm[k - 1]
            beta = B_norm[k - 1] / alpha
            mu[k][k - 1] = nu * beta
            B_norm[k] = B_norm[k] * beta
            B_norm[k - 1] = alpha
            mu[k][:k - 1], mu[k - 1][:k - 1] = mu[k - 1][:k - 1], mu[k][:k - 1]
            for i in range(k + 1, m):
                xi = mu[i][k]
                mu[i][k] = mu[i][k - 1] - nu * xi
                mu[i][k - 1] = mu[k][k - 1] * mu[i][k] + xi
            swaps += 1
            if swaps % 500 == 0:
                update_gso(0)
            k = max(k - 1, 1)
    print(f"LLL finished in {swaps} swaps.")
    return B

t0 = time.time()
n = len(weights)
solution_bits = None
for N_scale in [10, 64, 1024]:
    rows = []
    for i in range(n):
        row = [0] * (n + 1)
        row[i] = 2
        row[n] = N_scale * weights[i]
        rows.append(row)
    rows.append([1] * n + [N_scale * target])
    red = lll_decimal(rows)
    print(f"Elapsed: {time.time() - t0:.2f}s")
    for vec in red:
        if vec[n] == 0 and all(v in (-1, 1) for v in vec[:n]):
            b1 = [(v + 1) // 2 for v in vec[:n]]
            b2 = [(1 - v) // 2 for v in vec[:n]]
            if sum(b * w for b, w in zip(b1, weights)) == target:
                solution_bits = b1
                break
            if sum(b * w for b, w in zip(b2, weights)) == target:
                solution_bits = b2
                break
    if solution_bits is not None:
        print(f"SOLVED SUBSET SUM with N_scale={N_scale}!")
        print("Bits:", "".join(str(b) for b in solution_bits))
        break
    else:
        norms = sorted(sum(x*x for x in v) for v in red)
        print("Not found yet, smallest sq norms:", norms[:5])

assert solution_bits is not None

material = []
for e, bit in zip(entries, solution_bits):
    rec = list(e)
    if bit == 1:
        rec[3], rec[4] = rec[4], rec[3]
    material.append(rec)

ser = json.dumps(material, separators=(',', ':'), ensure_ascii=True).encode('ascii')
key = hashlib.sha256(ser).digest()
ct = bytes.fromhex(ledger['final_envelope']['ciphertext_hex'])
target_sha = ledger['final_envelope']['plaintext_sha256']

n_blocks = (len(ct) + 31) // 32
stream = b"".join(hmac.new(key, struct.pack('>I', ctr), hashlib.sha256).digest() for ctr in range(n_blocks))[:len(ct)]
pt = bytes(a ^ b for a, b in zip(ct, stream))
sha = hashlib.sha256(pt).hexdigest()
print(f"Final envelope sha256={sha} (expected {target_sha}) -> {'MATCH!!' if sha == target_sha else 'NO MATCH'}")
print("PLAINTEXT:", pt.decode('utf-8', errors='replace'))
