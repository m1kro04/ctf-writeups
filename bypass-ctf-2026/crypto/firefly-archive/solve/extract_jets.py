import os
import sys, json, math, random
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "firefly_archive"))
from jet_spec import K, P, DEGREE, LINES, POINTS

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "instance.json")) as f:
    inst = json.load(f)

def extract_moments(coeffs):
    M = {}
    for a, b, c in coeffs:
        trinom = (math.comb(DEGREE, a) * math.comb(DEGREE - a, b)) % P
        M[(a, b)] = (c * pow(trinom, -1, P)) % P
    return M

# Monomials of degree <= 12
monoms = [(a, b) for d in range(13) for a in range(d + 1) for b in [d - a]]
assert len(monoms) == 91

def build_mult_matrices(coeffs):
    M = extract_moments(coeffs)
    n = len(monoms)
    H = [[M[(a1 + a2, b1 + b2)] for (a2, b2) in monoms] for (a1, b1) in monoms]
    # Find pivot rows/cols via Gaussian elimination on H
    # Since H is symmetric, pivot columns = pivot rows!
    A = [row[:] for row in H]
    piv_cols = []
    r_idx = 0
    for col in range(n):
        piv = next((r for r in range(r_idx, n) if A[r][col] != 0), None)
        if piv is None:
            continue
        A[r_idx], A[piv] = A[piv], A[r_idx]
        inv = pow(A[r_idx][col], -1, P)
        row_p = [(v * inv) % P for v in A[r_idx]]
        A[r_idx] = row_p
        for r in range(r_idx + 1, n):
            f = A[r][col]
            if f:
                A[r] = [(A[r][c] - f * row_p[c]) % P for c in range(n)]
        piv_cols.append(col)
        r_idx += 1
    rank = len(piv_cols)
    print('Hankel rank:', rank)
    assert rank == 63, f'Expected rank 63, got {rank}'
    B = [monoms[c] for c in piv_cols]
    # Build 63x63 H_B, HX_B, HY_B
    HB = [[M[(a1 + a2, b1 + b2)] for (a2, b2) in B] for (a1, b1) in B]
    HXB = [[M[(a1 + a2 + 1, b1 + b2)] for (a2, b2) in B] for (a1, b1) in B]
    HYB = [[M[(a1 + a2, b1 + b2 + 1)] for (a2, b2) in B] for (a1, b1) in B]
    # Invert HB simultaneously with [HXB | HYB]
    aug = [HB[i][:] + HXB[i][:] + HYB[i][:] for i in range(63)]
    for col in range(63):
        piv = next((r for r in range(col, 63) if aug[r][col] != 0), None)
        assert piv is not None
        aug[col], aug[piv] = aug[piv], aug[col]
        inv = pow(aug[col][col], -1, P)
        row_p = [(v * inv) % P for v in aug[col]]
        aug[col] = row_p
        for r in range(63):
            if r != col:
                f = aug[r][col]
                if f:
                    aug[r] = [(aug[r][c] - f * row_p[c]) % P for c in range(189)]
    MX = [row[63:126] for row in aug]
    MY = [row[126:189] for row in aug]
    # Verify MX and MY commute!
    for i in range(63):
        for j in range(63):
            xy = sum(MX[i][k] * MY[k][j] for k in range(63)) % P
            yx = sum(MY[i][k] * MX[k][j] for k in range(63)) % P
            assert xy == yx, 'MX and MY do not commute!'
    print('MX and MY commute!')
    return MX, MY

def matvec_p(M, v):
    return [sum(M[i][j] * v[j] for j in range(len(v))) % P for i in range(len(M))]

def solve_p(A, b):
    n = len(b)
    M = [A[i][:] + [b[i] % P] for i in range(n)]
    for col in range(n):
        piv = next((r for r in range(col, n) if M[r][col] != 0), None)
        assert piv is not None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, P)
        rp = [(v * inv) % P for v in M[col]]
        M[col] = rp
        for r in range(n):
            if r != col:
                f = M[r][col]
                if f:
                    M[r] = [(M[r][c] - f * rp[c]) % P for c in range(n + 1)]
    return [M[i][n] for i in range(n)]

# Polynomial ops over F_p (or K)
def p_trim(a, zero=0):
    a = list(a)
    while len(a) > 1 and a[-1] == zero: a.pop()
    return a

def p_mod_K(a, b):
    a = p_trim(a, K(0)); b = p_trim(b, K(0))
    inv_l = b[-1].inverse()
    while len(a) >= len(b) and not (len(a) == 1 and not a[0]):
        sh = len(a) - len(b)
        c = a[-1] * inv_l
        for i in range(len(b)):
            a[sh + i] = a[sh + i] - c * b[i]
        a = p_trim(a, K(0))
    return a

def p_div_K(a, b):
    a = p_trim(a, K(0)); b = p_trim(b, K(0))
    inv_l = b[-1].inverse()
    q = [K(0)] * max(1, len(a) - len(b) + 1)
    while len(a) >= len(b) and not (len(a) == 1 and not a[0]):
        sh = len(a) - len(b)
        c = a[-1] * inv_l
        q[sh] = c
        for i in range(len(b)):
            a[sh + i] = a[sh + i] - c * b[i]
        a = p_trim(a, K(0))
    return p_trim(q, K(0)), a

def p_mul_K(a, b, mod=None):
    res = [K(0)] * (len(a) + len(b) - 1)
    for i, ai in enumerate(a):
        if not ai: continue
        for j, bj in enumerate(b):
            if bj: res[i + j] = res[i + j] + ai * bj
    res = p_trim(res, K(0))
    return p_mod_K(res, mod) if mod is not None else res

def p_pow_K(base, exp, mod):
    res = [K(1)]
    b = p_mod_K(base, mod)
    while exp > 0:
        if exp & 1: res = p_mul_K(res, b, mod)
        b = p_mul_K(b, b, mod)
        exp >>= 1
    return res

def p_gcd_K(a, b):
    a = p_trim(a, K(0)); b = p_trim(b, K(0))
    while not (len(b) == 1 and not b[0]):
        a, b = b, p_mod_K(a, b)
    inv_l = a[-1].inverse()
    return [c * inv_l for c in a]

def p_deriv_K(a):
    return p_trim([a[i] * K(i) for i in range(1, len(a))], K(0))

def find_roots_K(f):
    f = p_trim(f, K(0))
    deg = len(f) - 1
    if deg == 0: return []
    if deg == 1:
        return [(-f[0]) / f[1]]
    exp = (P * P - 1) // 2
    while True:
        a = K(random.randrange(P), random.randrange(P))
        h = p_pow_K([a, K(1)], exp, f)
        h[0] = h[0] - K(1)
        g = p_gcd_K(f, h)
        if 0 < len(g) - 1 < deg:
            q, rem = p_div_K(f, g)
            assert rem == [K(0)]
            return find_roots_K(g) + find_roots_K(q)

def extract_jets(coeffs, label):
    print(f'=== Extracting {label} ===')
    MX, MY = build_mult_matrices(coeffs)
    random.seed(42)
    v = [random.randrange(P) for _ in range(63)]
    kry = [v]
    for _ in range(63):
        kry.append(matvec_p(MX, kry[-1]))
    # Solve sum_{k=0}^{62} c_k kry[k] = -kry[63]
    A = [[kry[k][i] for k in range(63)] for i in range(63)]
    b = [(-kry[63][i]) % P for i in range(63)]
    c = solve_p(A, b)
    chi = [K(x) for x in c] + [K(1)] # deg 63 monic
    # Squarefree part g = chi / gcd(chi, chi')
    g1 = p_gcd_K(chi, p_deriv_K(chi))
    print('deg(gcd(chi, chi\')):', len(g1) - 1)
    assert len(g1) - 1 == 42
    rad, rem = p_div_K(chi, g1)
    assert rem == [K(0)] and len(rad) - 1 == 21
    # Also check g1 == rad^2
    assert p_mul_K(rad, rad) == g1
    xs = find_roots_K(rad)
    assert len(xs) == 21
    rat_cnt = sum(1 for x in xs if x.b == 0)
    print(f'Found 21 distinct x roots ({rat_cnt} rational)')

    # Recover (x, y, slope, curve) for each x_j
    jets = []
    for xj in xs:
        # Q_j(T) = chi(T) / (T - xj)^3
        f3 = p_mul_K(p_mul_K([-xj, K(1)], [-xj, K(1)]), [-xj, K(1)])
        Q, rem = p_div_K(chi, f3)
        assert rem == [K(0)] and len(Q) == 61
        # u0 = sum_{k=0}^{60} Q[k] * kry[k]
        u0 = [K(0)] * 63
        for k, qk in enumerate(Q):
            if not qk: continue
            vk = kry[k]
            for i in range(63):
                if vk[i]: u0[i] = u0[i] + qk * K(vk[i])
        def apply_NX(vec):
            # (MX - xj I) vec
            res = []
            for i in range(63):
                s = -xj * vec[i]
                row = MX[i]
                for j in range(63):
                    if row[j] and vec[j]:
                        s = s + K(row[j]) * vec[j]
                res.append(s)
            return res
        u1 = apply_NX(u0)
        u2 = apply_NX(u1)
        u3 = apply_NX(u2)
        assert all(not val for val in u3), 'Not in ker((MX-xI)^3)!'
        assert any(val for val in u2), 'Degenerate generator!'
        # z = MY * u0
        z = []
        for i in range(63):
            s = K(0)
            row = MY[i]
            for j in range(63):
                if row[j] and u0[j]:
                    s = s + K(row[j]) * u0[j]
            z.append(s)
        # Solve z = y*u0 + s*u1 + c*u2 using 3 independent rows
        # Find 3 rows with nonzero 3x3 det
        mat3 = None
        for r0 in range(63):
            if not u0[r0] and not u1[r0] and not u2[r0]: continue
            for r1 in range(r0 + 1, 63):
                for r2 in range(r1 + 1, 63):
                    rows3 = [(u0[r], u1[r], u2[r], z[r]) for r in (r0, r1, r2)]
                    # det
                    a,b_,c_ = rows3[0][:3]
                    d,e,f_ = rows3[1][:3]
                    g,h,k_ = rows3[2][:3]
                    det = a*(e*k_-f_*h) - b_*(d*k_-f_*g) + c_*(d*h-e*g)
                    if det:
                        mat3 = rows3
                        break
                if mat3: break
            if mat3: break
        assert mat3 is not None
        # Gaussian elim 3x3 over K
        M3 = [list(r) for r in mat3]
        for col in range(3):
            piv = next(r for r in range(col, 3) if M3[r][col])
            M3[col], M3[piv] = M3[piv], M3[col]
            inv = M3[col][col].inverse()
            M3[col] = [val * inv for val in M3[col]]
            for r in range(3):
                if r != col and M3[r][col]:
                    fac = M3[r][col]
                    M3[r] = [M3[r][cc] - fac * M3[col][cc] for cc in range(4)]
        yj, sj, cj = M3[0][3], M3[1][3], M3[2][3]
        # Verify on ALL 63 coordinates!
        for i in range(63):
            assert yj * u0[i] + sj * u1[i] + cj * u2[i] == z[i]
        jets.append((xj, yj, sj, cj))
    print(f'Successfully recovered and verified all 21 jets for {label}!')
    return jets

jets_v = extract_jets(inst['vellum'], 'vellum')
jets_g = extract_jets(inst['glass'], 'glass')

# Save recovered jets to scratch
def ser(jets):
    return [[[v.a, v.b] for v in j] for j in jets]
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jets.json"), 'w') as f:
    json.dump({'vellum': ser(jets_v), 'glass': ser(jets_g)}, f)
print('Saved jets.json!')
