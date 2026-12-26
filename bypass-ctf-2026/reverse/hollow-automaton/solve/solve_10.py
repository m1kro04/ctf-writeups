import json, sys, hashlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(10)

# --- Record 0: Two Half-Rounds ---
def solve_rec0(data):
    j = data[0]["json"]
    F = {}
    G = {}
    for x, y in j["probes"]:
        L, R = (x >> 4) & 0xf, x & 0xf
        L1, R1 = (y >> 4) & 0xf, y & 0xf
        fv = L ^ L1
        gv = R ^ R1
        if R in F: assert F[R] == fv
        F[R] = fv
        if L1 in G: assert G[L1] == gv
        G[L1] = gv
    assert len(F) == 16 and len(G) == 16
    out = []
    for y in j["target"]:
        L1, R1 = (y >> 4) & 0xf, y & 0xf
        R = R1 ^ G[L1]
        L = L1 ^ F[R]
        out.append(chr((L << 4) | R))
    ans = "".join(out)
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Rational Refraction (Welch-Berlekamp over F_p) ---
def poly_trim(a, p):
    a = [c % p for c in a]
    while len(a) > 1 and a[-1] == 0:
        a.pop()
    return a

def poly_divmod(a, b, p):
    a = poly_trim(a, p)
    b = poly_trim(b, p)
    da, db = len(a) - 1, len(b) - 1
    if da < db or (da == 0 and a[0] == 0):
        return [0], a
    inv_lb = pow(b[-1], -1, p)
    q = [0] * (da - db + 1)
    r = a[:]
    for k in range(da - db, -1, -1):
        coef = (r[k + db] * inv_lb) % p
        q[k] = coef
        if coef:
            for i in range(db + 1):
                r[k + i] = (r[k + i] - coef * b[i]) % p
    return poly_trim(q, p), poly_trim(r, p)

def poly_gcd(a, b, p):
    a = poly_trim(a, p)
    b = poly_trim(b, p)
    while not (len(b) == 1 and b[0] == 0):
        _, r = poly_divmod(a, b, p)
        a, b = b, r
    inv = pow(a[-1], -1, p)
    return [(c * inv) % p for c in a]

def poly_eval(a, x, p):
    res = 0
    for c in reversed(a):
        res = (res * x + c) % p
    return res

def solve_rec1(data):
    j = data[0]["json"]
    p = j["prime"]
    ndeg = j["numerator_degree"]
    ddeg = j["denominator_degree"]
    t = j["faults"]
    rows = j["rows"]

    # Q(x) = sum_{k=0}^{ndeg+t} q_k x^k
    # P(x) = sum_{k=0}^{ddeg+t-1} p_k x^k + x^{ddeg+t}
    # Equation: Q(x) - y * P(x) = 0  =>  sum q_k x^k - y * sum_{k<ddeg+t} p_k x^k = y * x^{ddeg+t}
    nq = ndeg + t + 1
    np_ = ddeg + t
    ncols = nq + np_
    M = []
    for x, y in rows:
        r = [0] * (ncols + 1)
        xp = 1
        for k in range(nq):
            r[k] = xp
            xp = (xp * x) % p
        xp = 1
        for k in range(np_):
            r[nq + k] = (-y * xp) % p
            xp = (xp * x) % p
        r[ncols] = (y * xp) % p
        M.append(r)

    # Gaussian elimination mod p
    nrows = len(M)
    piv_row = 0
    piv_cols = []
    for col in range(ncols):
        piv = None
        for r in range(piv_row, nrows):
            if M[r][col] != 0:
                piv = r
                break
        if piv is None:
            continue
        M[piv_row], M[piv] = M[piv], M[piv_row]
        inv = pow(M[piv_row][col], -1, p)
        M[piv_row] = [(v * inv) % p for v in M[piv_row]]
        for r in range(nrows):
            if r != piv_row and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[piv_row][c]) % p for c in range(ncols + 1)]
        piv_cols.append(col)
        piv_row += 1

    assert len(piv_cols) == ncols, f"Rank {len(piv_cols)} < {ncols}"
    sol = [M[i][ncols] for i in range(ncols)]
    Q = poly_trim(sol[:nq], p)
    P = poly_trim(sol[nq:] + [1], p)

    G = poly_gcd(Q, P, p)
    N_poly, rem1 = poly_divmod(Q, G, p)
    D_poly, rem2 = poly_divmod(P, G, p)
    assert rem1 == [0] and rem2 == [0]
    # Normalize D_poly to monic
    inv_ld = pow(D_poly[-1], -1, p)
    N_poly = [(c * inv_ld) % p for c in N_poly]
    D_poly = [(c * inv_ld) % p for c in D_poly]
    assert len(N_poly) - 1 == ndeg and len(D_poly) - 1 == ddeg and D_poly[-1] == 1

    bad_x = []
    for x, y in rows:
        num = poly_eval(N_poly, x, p)
        den = poly_eval(D_poly, x, p)
        assert den != 0
        if (num * pow(den, -1, p)) % p != y:
            bad_x.append(x)
    bad_x.sort()
    assert len(bad_x) == t, f"Expected {t} faults, got {len(bad_x)}"
    ans = ",".join(map(str, N_poly)) + "|" + ",".join(map(str, D_poly)) + "|" + ",".join(map(str, bad_x))
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(10, [a0, a1])
