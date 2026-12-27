#!/usr/bin/env python3
import hashlib
import hmac
import itertools
import json
import struct
import os

CHAL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Salt_Lake_Cipher.json")
CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "salt_lake_pages.json")

with open(CHAL_PATH) as f:
    DATA = json.load(f)

def canonical_json(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True, sort_keys=True).encode("ascii")

def decrypt_page(prev_result, sealed_entry):
    key = hashlib.sha256(canonical_json(prev_result)).digest()
    nonce = bytes.fromhex(sealed_entry["nonce"])
    ct = bytes.fromhex(sealed_entry["ciphertext"])
    stream = bytearray()
    ctr = 0
    while len(stream) < len(ct):
        blk = hmac.new(key, nonce + struct.pack(">I", ctr), hashlib.sha256).digest()
        stream.extend(blk)
        ctr += 1
    pt = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
    dig = hashlib.sha256(pt).hexdigest()
    if dig != sealed_entry["digest"]:
        raise ValueError(f"Digest mismatch on page {sealed_entry['number']}: got {dig}, want {sealed_entry['digest']}")
    return pt.decode("utf-8")

# --- GF(p) linear algebra helpers ---
def rref_mod(mat, p):
    m = len(mat)
    n = len(mat[0])
    A = [[x % p for x in row] for row in mat]
    pivots = []
    r = 0
    for c in range(n):
        piv = None
        for i in range(r, m):
            if A[i][c] != 0:
                piv = i
                break
        if piv is None:
            continue
        A[r], A[piv] = A[piv], A[r]
        inv = pow(A[r][c], p - 2, p)
        A[r] = [(x * inv) % p for x in A[r]]
        for i in range(m):
            if i != r and A[i][c] != 0:
                f = A[i][c]
                A[i] = [(A[i][j] - f * A[r][j]) % p for j in range(n)]
        pivots.append(c)
        r += 1
        if r == m:
            break
    return A, pivots

def nullspace_mod(mat, p):
    A, pivots = rref_mod(mat, p)
    n = len(mat[0])
    piv_set = set(pivots)
    free_cols = [c for c in range(n) if c not in piv_set]
    basis = []
    for fc in free_cols:
        vec = [0] * n
        vec[fc] = 1
        for r, pc in enumerate(pivots):
            vec[pc] = (-A[r][fc]) % p
        basis.append(vec)
    return basis

def matmul_mod(X, Y, p):
    n = len(X)
    return [[sum(X[i][k] * Y[k][j] for k in range(n)) % p for j in range(n)] for i in range(n)]

def det3_mod(M, p):
    a, b, c = M[0]
    d, e, f = M[1]
    g, h, i = M[2]
    return (a*(e*i - f*h) - b*(d*i - f*g) + c*(d*h - e*g)) % p

def solve_A01(obs):
    p = obs["p"]
    pairs = obs["pairs"]
    # For each pair (A, B), build 9 linear equations for B*S - S*A = 0
    pair_eqs = []
    for A, B in pairs:
        eqs = []
        for i in range(3):
            for j in range(3):
                row = [0] * 9
                for k in range(3):
                    # B[i][k] * S[k][j]
                    row[k * 3 + j] = (row[k * 3 + j] + B[i][k]) % p
                    # - S[i][k] * A[k][j]
                    row[i * 3 + k] = (row[i * 3 + k] - A[k][j]) % p
                eqs.append(row)
        pair_eqs.append(eqs)

    for subset in itertools.combinations(range(len(pairs)), 5):
        mat = []
        for idx in subset:
            mat.extend(pair_eqs[idx])
        ns = nullspace_mod(mat, p)
        if len(ns) == 1:
            v = ns[0]
            if v[0] == 0:
                continue
            inv0 = pow(v[0], p - 2, p)
            v = [(x * inv0) % p for x in v]
            S = [v[0:3], v[3:6], v[6:9]]
            if det3_mod(S, p) == 0:
                continue
            # Check how many pairs obey B*S == S*A
            matches = sum(1 for A, B in pairs if matmul_mod(B, S, p) == matmul_mod(S, A, p))
            if matches == 5:
                return v
    raise RuntimeError("No solution found for A01")

def solve_A02(obs):
    Ps = obs["P"]
    Qs = obs["Q"]
    n = len(Ps[0])
    # Try mapping 0 -> y for y in 0..n-1, propagate via BFS
    for y0 in range(n):
        S = [-1] * n
        used = [False] * n
        S[0] = y0
        used[y0] = True
        queue = [0]
        ok = True
        while queue and ok:
            x = queue.pop()
            sx = S[x]
            for P, Q in zip(Ps, Qs):
                nx = P[x]
                nsx = Q[sx]
                if S[nx] == -1:
                    if used[nsx]:
                        ok = False
                        break
                    S[nx] = nsx
                    used[nsx] = True
                    queue.append(nx)
                elif S[nx] != nsx:
                    ok = False
                    break
        if ok and all(v != -1 for v in S):
            if all(Q[S[x]] == S[P[x]] for P, Q in zip(Ps, Qs) for x in range(n)):
                return S
    raise RuntimeError("No solution found for A02")

def poly_divmod_mod(num, den, p):
    # constant-first
    num = list(num)
    while len(num) > 1 and num[-1] % p == 0:
        num.pop()
    den = list(den)
    while len(den) > 1 and den[-1] % p == 0:
        den.pop()
    if len(num) < len(den):
        return [0], [c % p for c in num]
    inv_lead = pow(den[-1], p - 2, p)
    q = [0] * (len(num) - len(den) + 1)
    r = [c % p for c in num]
    dlen = len(den)
    for i in range(len(num) - dlen, -1, -1):
        coeff = (r[i + dlen - 1] * inv_lead) % p
        q[i] = coeff
        if coeff:
            for j in range(dlen):
                r[i + j] = (r[i + j] - coeff * den[j]) % p
    while len(r) > 1 and r[-1] == 0:
        r.pop()
    while len(q) > 1 and q[-1] == 0:
        q.pop()
    return q, r

def poly_eval_mod(coeffs, x, p):
    acc = 0
    for c in reversed(coeffs):
        acc = (acc * x + c) % p
    return acc

def solve_A03(obs):
    p = obs["p"]
    samples = obs["samples"]
    degF = 15
    e = 7
    # Berlekamp-Welch: Q(x_i) - y_i * E(x_i) = 0, deg Q <= 22, E monic deg 7
    # Unknowns: Q_0..Q_22 (23), E_0..E_6 (7) -> 30 unknowns, RHS = y_i * x_i^7
    mat = []
    for x, y in samples:
        row = []
        xp = 1
        for _ in range(degF + e + 1):
            row.append(xp)
            xp = (xp * x) % p
        xp = 1
        for _ in range(e):
            row.append((-y * xp) % p)
            xp = (xp * x) % p
        rhs = (y * xp) % p
        row.append(rhs)
        mat.append(row)
    A, pivots = rref_mod(mat, p)
    # Last column is rhs
    n_vars = degF + e + 1 + e
    sol = [0] * n_vars
    for r, pc in enumerate(pivots):
        if pc < n_vars:
            sol[pc] = A[r][n_vars]
    Q = sol[:degF + e + 1]
    E = sol[degF + e + 1:] + [1]
    F, rem = poly_divmod_mod(Q, E, p)
    assert rem == [0], f"Nonzero remainder: {rem}"
    assert len(F) == degF + 1, f"Wrong degree F: {len(F)-1}"
    # Verify exact 7 errors
    errs = sum(1 for x, y in samples if poly_eval_mod(F, x, p) != y)
    assert errs == 7, f"Expected 7 errors, got {errs}"

    g5 = F[15]
    inv_g5 = pow(g5, p - 2, p)
    inv5 = pow(5, p - 2, p)
    h2 = (F[14] * inv_g5 * inv5) % p
    h1 = ((F[13] * inv_g5 - 10 * h2 * h2) * inv5) % p
    h = [0, h1, h2, 1]
    # Repeated division by h to get g_0..g_5
    g = []
    cur = list(F)
    for _ in range(6):
        q, r = poly_divmod_mod(cur, h, p)
        assert len(r) == 1, f"Decomposition failed, rem={r}"
        g.append(r[0])
        cur = q
    assert cur == [0]
    # Verify g(h(x)) == F(x) on samples
    for x, y in samples:
        val = poly_eval_mod(g, poly_eval_mod(h, x, p), p)
        assert val == poly_eval_mod(F, x, p)
    return [h, g]

def solve_A04(obs):
    p = obs["p"]
    rows = obs["rows"]
    deg = 11
    nvars = deg + 1
    # Build equation pairs for each row
    row_eqs = []
    for x, y, yp in rows:
        eq1 = [pow(x, k, p) for k in range(nvars)] + [y % p]
        eq2 = [0] + [(k * pow(x, k - 1, p)) % p for k in range(1, nvars)] + [yp % p]
        row_eqs.append((eq1, eq2))

    # Try dropping 3 rows (286 combinations)
    for bad in itertools.combinations(range(len(rows)), 3):
        bad_set = set(bad)
        # Solve using first 6 good rows (12 equations, 12 unknowns)
        good = [i for i in range(len(rows)) if i not in bad_set]
        mat = []
        for idx in good[:6]:
            mat.append(row_eqs[idx][0])
            mat.append(row_eqs[idx][1])
        A, pivots = rref_mod(mat, p)
        if len(pivots) != nvars or nvars in pivots:
            continue
        coeffs = [A[r][nvars] for r in range(nvars)]
        # Verify on all rows
        def eval_p(c, x):
            return sum(c[k] * pow(x, k, p) for k in range(nvars)) % p
        def eval_dp(c, x):
            return sum(k * c[k] * pow(x, k - 1, p) for k in range(1, nvars)) % p
        bad_found = [i for i, (x, y, yp) in enumerate(rows) if eval_p(coeffs, x) != y or eval_dp(coeffs, x) != yp]
        if len(bad_found) == 3:
            return coeffs
    raise RuntimeError("No solution for A04")

def solve_A05(obs):
    p = obs["p"]
    ps = obs["traces"]
    n = len(ps)
    e = [0] * (n + 1)
    e[0] = 1
    for k in range(1, n + 1):
        s = 0
        for i in range(1, k + 1):
            term = (e[k - i] * ps[i - 1]) % p
            if (i - 1) % 2 == 1:
                s = (s - term) % p
            else:
                s = (s + term) % p
        e[k] = (s * pow(k, p - 2, p)) % p
    # Characteristic poly: sum_{k=0}^n (-1)^k e_k x^{n-k}
    # Evaluate with Horner
    coeffs_hi_first = [((-e[k]) % p if k % 2 == 1 else e[k]) for k in range(n + 1)]
    roots = []
    for x in range(1, 20000):
        acc = 0
        for c in coeffs_hi_first:
            acc = (acc * x + c) % p
        if acc == 0:
            roots.append(x)
    assert len(roots) == n, f"Expected {n} roots, got {len(roots)}"
    # Verify power sums
    for k in range(1, n + 1):
        assert sum(pow(r, k, p) for r in roots) % p == ps[k - 1]
    return sorted(roots)

def solve_A06(obs):
    from sympy.ntheory.residue_ntheory import sqrt_mod
    from sympy.ntheory.modular import crt
    rows = obs["rows"]
    ps = [r[0] for r in rows]
    roots_per_p = [sqrt_mod(r[1], r[0], all_roots=True) for r in rows]
    cm = obs["check_modulus"]
    chk = obs["check"]
    sols = []
    for combo in itertools.product(*roots_per_p):
        N, _ = crt(ps, list(combo))
        N = int(N)
        if N % cm == chk:
            sols.append(N)
    assert len(sols) == 1, f"Expected 1 sol, got {sols}"
    return sols[0]

def solve_A07(obs):
    import math
    p = obs["p"]
    g = obs["g"]
    m = math.isqrt(p) + 1
    table = {}
    cur = 1
    for j in range(m):
        table[cur] = j
        cur = (cur * g) % p
    inv_gm = pow(cur, p - 2, p)
    res = []
    for y in obs["witnesses"]:
        gamma = y
        found = None
        for i in range(m + 1):
            if gamma in table:
                found = i * m + table[gamma]
                break
            gamma = (gamma * inv_gm) % p
        assert found is not None and pow(g, found, p) == y
        res.append(found % (p - 1))
    return res

def solve_A08(obs):
    p = obs["p"]
    A = obs["A"]
    B = obs["B"]
    C = obs["C"]
    n = len(A)
    mat = []
    for i in range(n):
        for j in range(n):
            row = [0] * (n * n + 1)
            for k in range(n):
                row[k * n + j] = (row[k * n + j] + A[i][k]) % p
                row[i * n + k] = (row[i * n + k] - B[k][j]) % p
            row[n * n] = C[i][j] % p
            mat.append(row)
    R, pivots = rref_mod(mat, p)
    assert len(pivots) == n * n
    x = [R[r][n * n] for r in range(n * n)]
    X = [x[i*n:(i+1)*n] for i in range(n)]
    AX = matmul_mod(A, X, p)
    XB = matmul_mod(X, B, p)
    for i in range(n):
        for j in range(n):
            assert (AX[i][j] - XB[i][j]) % p == C[i][j] % p
    return x

def solve_A09(obs):
    p = obs["p"]
    probes = obs["probes"]
    steps = obs["steps"]
    target = obs["target"]

    def apply_mat(M, x):
        a, b = M[0]
        c, d = M[1]
        if x == p:
            num, den = a, c
        else:
            num = (a * x + b) % p
            den = (c * x + d) % p
        if den == 0:
            return p
        return (num * pow(den, p - 2, p)) % p

    def probe_eq(x, y):
        # (a*x + b) / (c*x + d) = y
        if x == p and y == p:
            return [0, 0, 1, 0] # c = 0
        elif x == p:
            return [1, 0, (-y) % p, 0] # a - y*c = 0
        elif y == p:
            return [0, 0, x % p, 1] # c*x + d = 0
        else:
            return [x % p, 1, (-x * y) % p, (-y) % p]

    M = None
    for trip in itertools.combinations(range(len(probes)), 3):
        mat = [probe_eq(*probes[i]) for i in trip]
        ns = nullspace_mod(mat, p)
        if len(ns) != 1:
            continue
        a, b, c, d = ns[0]
        if (a * d - b * c) % p == 0:
            continue
        cand = [[a, b], [c, d]]
        hits = sum(1 for x, y in probes if apply_mat(cand, x) == y)
        if hits == 10:
            M = cand
            break
    assert M is not None

    # Matrix exponentiation M^steps mod p
    def matpow(base, exp):
        res = [[1, 0], [0, 1]]
        b = [row[:] for row in base]
        e = exp
        while e > 0:
            if e & 1:
                res = matmul_mod(res, b, p)
            b = matmul_mod(b, b, p)
            e >>= 1
        return res

    Ms = matpow(M, steps)
    return [apply_mat(Ms, x) for x in target]

def solve_A10(obs):
    p = obs["p"]
    a = obs["a"]
    G = tuple(obs["G"])
    targets = {tuple(pt) if pt is not None else None: i for i, pt in enumerate(obs["points"])}
    res = [None] * len(obs["points"])

    def ec_add(P, Q):
        if P is None: return Q
        if Q is None: return P
        x1, y1 = P
        x2, y2 = Q
        if x1 == x2:
            if (y1 + y2) % p == 0:
                return None
            lam = ((3 * x1 * x1 + a) * pow(2 * y1, p - 2, p)) % p
        else:
            lam = ((y2 - y1) * pow((x2 - x1) % p, p - 2, p)) % p
        x3 = (lam * lam - x1 - x2) % p
        y3 = (lam * (x1 - x3) - y1) % p
        return (x3, y3)

    cur = None
    for k in range(16000):
        if cur in targets:
            res[targets[cur]] = k
        cur = ec_add(cur, G)
    assert all(v is not None for v in res), f"Missing: {res}"
    return res

def solve_A11(obs):
    p = obs["p"]
    a = [c % p for c in obs["A"]]
    b = [c % p for c in obs["B"]]
    while not (len(b) == 1 and b[0] == 0):
        _, r = poly_divmod_mod(a, b, p)
        a, b = b, r
    inv = pow(a[-1], p - 2, p)
    return [(c * inv) % p for c in a]

def solve_A12(obs):
    p = obs["p"]
    nl = nullspace_mod(obs["left"], p)
    nr = nullspace_mod(obs["right"], p)
    W = nl + nr
    inter = nullspace_mod(W, p)
    R, pivots = rref_mod(inter, p)
    return R[:len(pivots)]

def det_and_inv_mod(M, p):
    n = len(M)
    A = [row[:] + [1 if i == j else 0 for j in range(n)] for i, row in enumerate(M)]
    det = 1
    for c in range(n):
        piv = None
        for r in range(c, n):
            if A[r][c] % p != 0:
                piv = r
                break
        if piv is None:
            return 0, None
        if piv != c:
            A[c], A[piv] = A[piv], A[c]
            det = (-det) % p
        val = A[c][c] % p
        det = (det * val) % p
        inv = pow(val, p - 2, p)
        A[c] = [(x * inv) % p for x in A[c]]
        for r in range(n):
            if r != c and A[r][c] != 0:
                f = A[r][c]
                A[r] = [(A[r][j] - f * A[c][j]) % p for j in range(2 * n)]
    invM = [row[n:] for row in A]
    return det, invM

def solve_A13(obs):
    p = obs["p"]
    probes = obs["probes"]
    n = 4
    mat = []
    for M, d_mx in probes:
        detM, invM = det_and_inv_mod(M, p)
        # det(M+X) - det(M) = det(M) * sum_{i,j} invM[j][i] * X[i][j]
        rhs = (d_mx - detM) % p
        row = []
        for i in range(n):
            for j in range(n):
                row.append((detM * invM[j][i]) % p)
        row.append(rhs)
        mat.append(row)
    R, pivots = rref_mod(mat, p)
    assert len(pivots) == n * n
    x = [R[r][n * n] for r in range(n * n)]
    X = [x[i*n:(i+1)*n] for i in range(n)]
    # Verify det(M+X) == d_mx
    for M, d_mx in probes:
        MX = [[(M[i][j] + X[i][j]) % p for j in range(n)] for i in range(n)]
        d, _ = det_and_inv_mod(MX, p)
        assert d == d_mx % p
    return x

def solve_A14(obs):
    p = obs["p"]
    d = obs["d"]
    rows = obs["rows"]
    degP = 6
    e = 3

    def add(u, v): return ((u[0] + v[0]) % p, (u[1] + v[1]) % p)
    def sub(u, v): return ((u[0] - v[0]) % p, (u[1] - v[1]) % p)
    def neg(u): return ((-u[0]) % p, (-u[1]) % p)
    def mul(u, v): return ((u[0]*v[0] + d*u[1]*v[1]) % p, (u[0]*v[1] + u[1]*v[0]) % p)
    def inv(u):
        norm = (u[0]*u[0] - d*u[1]*u[1]) % p
        inorm = pow(norm, p - 2, p)
        return ((u[0]*inorm) % p, (-u[1]*inorm) % p)

    ZERO = (0, 0)
    ONE = (1, 0)

    # Berlekamp-Welch over F_{p^2}: Q(x_i) - y_i * E(x_i) = 0, deg Q <= 9, E monic deg 3
    nvars = (degP + e + 1) + e
    mat = []
    for x_l, y_l in rows:
        x = (x_l[0] % p, x_l[1] % p)
        y = (y_l[0] % p, y_l[1] % p)
        row = []
        xp = ONE
        for _ in range(degP + e + 1):
            row.append(xp)
            xp = mul(xp, x)
        xp = ONE
        for _ in range(e):
            row.append(neg(mul(y, xp)))
            xp = mul(xp, x)
        row.append(mul(y, xp))
        mat.append(row)

    # RREF over F_{p^2}
    m = len(mat)
    ncols = nvars + 1
    r = 0
    pivots = []
    for c in range(nvars):
        piv = None
        for i in range(r, m):
            if mat[i][c] != ZERO:
                piv = i
                break
        if piv is None:
            continue
        mat[r], mat[piv] = mat[piv], mat[r]
        iv = inv(mat[r][c])
        mat[r] = [mul(x, iv) for x in mat[r]]
        for i in range(m):
            if i != r and mat[i][c] != ZERO:
                f = mat[i][c]
                mat[i] = [sub(mat[i][j], mul(f, mat[r][j])) for j in range(ncols)]
        pivots.append(c)
        r += 1
    assert len(pivots) == nvars
    sol = [mat[i][nvars] for i in range(nvars)]
    Q = sol[:degP + e + 1]
    E = sol[degP + e + 1:] + [ONE]

    # Poly divmod over F_{p^2}
    num = list(Q)
    while len(num) > 1 and num[-1] == ZERO: num.pop()
    den = list(E)
    while len(den) > 1 and den[-1] == ZERO: den.pop()
    inv_lead = inv(den[-1])
    q = [ZERO] * (len(num) - len(den) + 1)
    rem = list(num)
    for i in range(len(num) - len(den), -1, -1):
        coeff = mul(rem[i + len(den) - 1], inv_lead)
        q[i] = coeff
        if coeff != ZERO:
            for j in range(len(den)):
                rem[i + j] = sub(rem[i + j], mul(coeff, den[j]))
    assert all(x == ZERO for x in rem)
    while len(q) < degP + 1:
        q.append(ZERO)
    # Verify exact 3 errors
    def eval_p2(poly, x):
        acc = ZERO
        for c in reversed(poly):
            acc = add(mul(acc, x), c)
        return acc
    errs = sum(1 for xl, yl in rows if eval_p2(q, tuple(xl)) != tuple(yl))
    assert errs == 3, f"Expected 3 errors, got {errs}"
    return [[c[0], c[1]] for c in q]

def solve_A15(obs):
    p = obs["p"]
    A = obs["A"]
    B = obs["B"]
    n = len(A)
    # Modulus M(t) = t^17 - t - 1 => t^17 = t + 1
    def mul_t(poly):
        top = poly[-1]
        res = [0] + poly[:-1]
        res[0] = (res[0] + top) % p
        res[1] = (res[1] + top) % p
        return res
    cols = []
    cur = [c % p for c in A]
    for _ in range(n):
        cols.append(cur)
        cur = mul_t(cur)
    mat = [[cols[j][i] for j in range(n)] + [B[i] % p] for i in range(n)]
    R, pivots = rref_mod(mat, p)
    assert len(pivots) == n
    return [R[i][n] for i in range(n)]

def solve_A16(obs):
    p = obs["p"]
    rows = obs["rows"]
    # Unknowns: P0..P4 (5), Q1..Q3 (3); Q0 = 1
    # Eq1: P(x) - y*(1 + Q1*x + Q2*x^2 + Q3*x^3) = 0  => P(x) - y*Q1*x - y*Q2*x^2 - y*Q3*x^3 = y
    # Eq2: P'(x) - y*(Q1 + 2*Q2*x + 3*Q3*x^2) - yp*(1 + Q1*x + Q2*x^2 + Q3*x^3) = 0
    #   => P'(x) - (y + yp*x)*Q1 - (2*y*x + yp*x^2)*Q2 - (3*y*x^2 + yp*x^3)*Q3 = yp
    row_eqs = []
    for x, y, yp in rows:
        eq1 = [pow(x, k, p) for k in range(5)] + [(-y * pow(x, k, p)) % p for k in range(1, 4)] + [y % p]
        eq2 = [0] + [(k * pow(x, k - 1, p)) % p for k in range(1, 5)]
        for k in range(1, 4):
            c = (-y * k * pow(x, k - 1, p) - yp * pow(x, k, p)) % p
            eq2.append(c)
        eq2.append(yp % p)
        row_eqs.append((eq1, eq2))

    def eval_poly(c, x):
        return sum(c[k] * pow(x, k, p) for k in range(len(c))) % p
    def eval_dpoly(c, x):
        return sum(k * c[k] * pow(x, k - 1, p) for k in range(1, len(c))) % p

    for quad in itertools.combinations(range(len(rows)), 4):
        mat = []
        for idx in quad:
            mat.append(row_eqs[idx][0])
            mat.append(row_eqs[idx][1])
        R, pivots = rref_mod(mat, p)
        if len(pivots) != 8 or 8 in pivots:
            continue
        sol = [R[i][8] for i in range(8)]
        P = sol[:5]
        Q = [1] + sol[5:]
        # Verify on all 20 rows
        good = 0
        for x, y, yp in rows:
            qv = eval_poly(Q, x)
            if qv == 0:
                continue
            pv = eval_poly(P, x)
            dpv = eval_dpoly(P, x)
            dqv = eval_dpoly(Q, x)
            invq = pow(qv, p - 2, p)
            fy = (pv * invq) % p
            fyp = ((dpv * qv - pv * dqv) * invq * invq) % p
            if fy == y and fyp == yp:
                good += 1
        if good == 16:
            return [P, Q]
    raise RuntimeError("No solution for A16")

def solve_A17(obs):
    p = obs["p"]
    rows = obs["rows"]
    # H * u ~ v, H[2][2] = 1 -> 8 unknowns h0..h7, h8=1
    row_eqs = []
    for u, v in rows:
        ux, uy, uz = u
        vx, vy, vz = v
        # vz*(h0*ux + h1*uy + h2*uz) - vx*(h6*ux + h7*uy + 1*uz) = 0
        e1 = [(vz*ux)%p, (vz*uy)%p, (vz*uz)%p, 0, 0, 0, (-vx*ux)%p, (-vx*uy)%p, (vx*uz)%p]
        # vz*(h3*ux + h4*uy + h5*uz) - vy*(h6*ux + h7*uy + 1*uz) = 0
        e2 = [0, 0, 0, (vz*ux)%p, (vz*uy)%p, (vz*uz)%p, (-vy*ux)%p, (-vy*uy)%p, (vy*uz)%p]
        row_eqs.append((e1, e2))

    for quad in itertools.combinations(range(len(rows)), 4):
        mat = []
        for idx in quad:
            mat.append(row_eqs[idx][0])
            mat.append(row_eqs[idx][1])
        R, pivots = rref_mod(mat, p)
        if len(pivots) != 8 or 8 in pivots:
            continue
        h = [R[i][8] for i in range(8)] + [1]
        H = [h[0:3], h[3:6], h[6:9]]
        if det3_mod(H, p) == 0:
            continue
        good = 0
        for u, v in rows:
            w = [sum(H[r][c] * u[c] for c in range(3)) % p for r in range(3)]
            if w == [0, 0, 0]:
                continue
            # Check w proportional to v: cross product == 0
            c0 = (w[1]*v[2] - w[2]*v[1]) % p
            c1 = (w[2]*v[0] - w[0]*v[2]) % p
            c2 = (w[0]*v[1] - w[1]*v[0]) % p
            if c0 == 0 and c1 == 0 and c2 == 0:
                good += 1
        if good == len(rows) - 7:
            return h
    raise RuntimeError("No solution for A17")

def solve_A18(obs):
    p = obs["p"]
    F = obs["F"]
    N = obs["truncation"]

    def poly_mul_trunc(a, b, n):
        res = [0] * n
        for i, ai in enumerate(a):
            if ai == 0: continue
            for j in range(min(len(b), n - i)):
                res[i + j] = (res[i + j] + ai * b[j]) % p
        return res

    def compose_trunc(F, G, n):
        res = [0] * n
        gp = [0] * n
        gp[0] = 1
        for fk in F[:n]:
            if fk:
                for i in range(n):
                    res[i] = (res[i] + fk * gp[i]) % p
            gp = poly_mul_trunc(gp, G, n)
        return res

    inv_f1 = pow(F[1], p - 2, p)
    G = [0] * N
    G[1] = inv_f1
    for k in range(2, N):
        comp = compose_trunc(F, G, k + 1)
        G[k] = (-comp[k] * inv_f1) % p
    # Verify
    check = compose_trunc(F, G, N)
    assert check == [0, 1] + [0] * (N - 2)
    return G

def solve_A19(obs):
    from sympy.ntheory.residue_ntheory import sqrt_mod
    p = obs["p"]
    M = obs["M"]
    n = len(M)
    eigs = obs["eigenvalues"]
    # Smaller nonnegative modular square root for each eigenvalue
    sq_eigs = [min(sqrt_mod(ev, p, all_roots=True)) for ev in eigs]
    # Build polynomial P(x) of deg < n with P(eigs[i]) = sq_eigs[i]
    mat = [[pow(ev, k, p) for k in range(n)] + [sq] for ev, sq in zip(eigs, sq_eigs)]
    R, pivots = rref_mod(mat, p)
    assert len(pivots) == n
    coeffs = [R[i][n] for i in range(n)]
    # Evaluate S = sum coeffs[k] * M^k
    S = [[0] * n for _ in range(n)]
    Mp = [[1 if i == j else 0 for j in range(n)] for i in range(n)]
    for ck in coeffs:
        for i in range(n):
            for j in range(n):
                S[i][j] = (S[i][j] + ck * Mp[i][j]) % p
        Mp = matmul_mod(Mp, M, p)
    assert matmul_mod(S, S, p) == [[x % p for x in row] for row in M]
    assert matmul_mod(S, M, p) == matmul_mod(M, S, p)
    return [x for row in S for x in row]

def solve_A20(obs):
    from collections import Counter
    rem = Counter(obs["pair_sums"])
    xs = [obs["minimum"]]
    while rem:
        mn = min(rem)
        xk = mn - xs[0]
        for prev in xs:
            s = prev + xk
            assert rem[s] > 0, f"Missing sum {s}"
            rem[s] -= 1
            if rem[s] == 0:
                del rem[s]
        xs.append(xk)
    assert len(xs) == 9
    assert xs[-1] == obs["maximum"]
    assert sum(xs) == obs["total"]
    assert xs == sorted(set(xs))
    return xs

def solve_A21(obs):
    p = obs["p"]
    A, B, U, V = obs["A"], obs["B"], obs["U"], obs["V"]
    _, invA = det_and_inv_mod(A, p)
    _, invB = det_and_inv_mod(B, p)
    X = matmul_mod(matmul_mod(invA, U, p), invB, p)
    assert matmul_mod(matmul_mod(B, X, p), A, p) == [[x % p for x in row] for row in V]
    return [x for row in X for x in row]

def solve_A22(obs):
    from sympy.ntheory.modular import crt
    qs = []
    rems = []
    for p, q, g, y in obs["rows"]:
        cur = 1
        found = None
        for r in range(q):
            if cur == y:
                found = r
                break
            cur = (cur * g) % p
        assert found is not None
        qs.append(q)
        rems.append(found)
    N, _ = crt(qs, rems)
    return int(N)

def solve_A23(obs):
    import sympy as sp
    p = obs["p"]
    x = sp.Symbol("x")
    poly = sp.Poly(list(reversed(obs["polynomial"])), x, modulus=p)
    _, factors = poly.factor_list()
    out = []
    for f, mult in factors:
        assert mult == 1 and f.degree() == 2
        coeffs_hi = [int(c) % p for c in f.all_coeffs()]
        out.append(list(reversed(coeffs_hi)))
    assert len(out) == 7
    out.sort()
    return out

def solve_A24(obs):
    p = obs["p"]
    rows = obs["rows"]
    deg = 7
    # Interpolate A exactly from first 8 rows
    matA = [[pow(r[0], j, p) for j in range(deg + 1)] + [r[1] % p] for r in rows[:deg + 1]]
    RA, pivA = rref_mod(matA, p)
    assert len(pivA) == deg + 1
    A = [RA[i][deg + 1] for i in range(deg + 1)]
    for x, a_val, _ in rows:
        assert poly_eval_mod(A, x, p) == a_val % p

    # Berlekamp-Welch for C = B + k*A, deg <= 7, e = 6 errors
    e = 6
    nvars = (deg + e + 1) + e
    mat = []
    for x, _, c_val in rows:
        row = [pow(x, j, p) for j in range(deg + e + 1)]
        row += [(-c_val * pow(x, j, p)) % p for j in range(e)]
        row.append((c_val * pow(x, e, p)) % p)
        mat.append(row)
    RC, pivC = rref_mod(mat, p)
    assert len(pivC) == nvars
    sol = [RC[i][nvars] for i in range(nvars)]
    Q = sol[:deg + e + 1]
    E = sol[deg + e + 1:] + [1]
    C, rem = poly_divmod_mod(Q, E, p)
    assert rem == [0]
    while len(C) < deg + 1:
        C.append(0)
    errs = sum(1 for x, _, c_val in rows if poly_eval_mod(C, x, p) != c_val % p)
    assert errs == 6

    idx, b_idx = obs["B_anchor"]
    k = ((C[idx] - b_idx) * pow(A[idx], p - 2, p)) % p
    B = [(C[i] - k * A[i]) % p for i in range(deg + 1)]
    assert B[idx] == b_idx
    return [k, A, B]

def berlekamp_welch(points, deg, e, p):
    nvars = (deg + e + 1) + e
    mat = []
    for x, y in points:
        row = [pow(x, j, p) for j in range(deg + e + 1)]
        row += [(-y * pow(x, j, p)) % p for j in range(e)]
        row.append((y * pow(x, e, p)) % p)
        mat.append(row)
    R, piv = rref_mod(mat, p)
    # Free variables can occur if actual errors < e, handle by nullspace/taking first valid or exact e
    # If rank == nvars, unique solution
    if len(piv) == nvars:
        sol = [R[i][nvars] for i in range(nvars)]
    else:
        # Take particular solution (free vars = 0)
        sol = [0] * nvars
        for r, pc in enumerate(piv):
            if pc < nvars:
                sol[pc] = R[r][nvars]
    Q = sol[:deg + e + 1]
    E = sol[deg + e + 1:] + [1]
    F, rem = poly_divmod_mod(Q, E, p)
    assert rem == [0], f"BW failed rem={rem}"
    while len(F) < deg + 1:
        F.append(0)
    return F

def solve_A25(obs):
    p = obs["p"]
    rows = obs["rows"]
    # Recover e1 (deg<=3) and e2 (deg<=6) with BW (e=4)
    e1 = berlekamp_welch([(r[0], r[1]) for r in rows], 3, 4, p)
    e2 = berlekamp_welch([(r[0], r[2]) for r in rows], 6, 4, p)
    good_rows = [r for r in rows if poly_eval_mod(e1, r[0], p) == r[1] and poly_eval_mod(e2, r[0], p) == r[2]]
    assert len(good_rows) == len(rows) - 4, f"Expected {len(rows)-4} good rows, got {len(good_rows)}"
    # Interpolate e3 (deg <= 9) from good_rows
    mat3 = [[pow(r[0], j, p) for j in range(10)] + [r[3] % p] for r in good_rows[:10]]
    R3, piv3 = rref_mod(mat3, p)
    assert len(piv3) == 10
    e3 = [R3[i][10] for i in range(10)]
    for r in good_rows:
        assert poly_eval_mod(e3, r[0], p) == r[3]

    # Find 3 distinct roots at x=0: t^3 - e1[0]*t^2 + e2[0]*t - e3[0] = 0 mod p
    c0s = [t for t in range(p) if (t**3 - e1[0]*t**2 + e2[0]*t - e3[0]) % p == 0]
    assert len(c0s) == 3, f"Expected 3 distinct constants, got {c0s}"

    def poly_mul_t(a, b, n):
        res = [0] * n
        for i in range(min(len(a), n)):
            for j in range(min(len(b), n - i)):
                res[i + j] = (res[i + j] + a[i] * b[j]) % p
        return res

    def eval_H(f, n):
        # f^3 - e1*f^2 + e2*f - e3 mod x^n
        f2 = poly_mul_t(f, f, n)
        f3 = poly_mul_t(f2, f, n)
        e1f2 = poly_mul_t(e1, f2, n)
        e2f = poly_mul_t(e2, f, n)
        return [(f3[i] - e1f2[i] + e2f[i] - (e3[i] if i < len(e3) else 0)) % p for i in range(n)]

    polys = []
    for c0 in sorted(c0s):
        f = [c0, 0, 0, 0]
        deriv0 = (3 * c0 * c0 - 2 * e1[0] * c0 + e2[0]) % p
        inv_d = pow(deriv0, p - 2, p)
        for k in range(1, 4):
            val = eval_H(f, k + 1)[k]
            f[k] = (-val * inv_d) % p
        polys.append(f)

    # Verify against all rows
    errs = 0
    for x, y1, y2, y3 in rows:
        vs = [poly_eval_mod(f, x, p) for f in polys]
        s1 = sum(vs) % p
        s2 = (vs[0]*vs[1] + vs[0]*vs[2] + vs[1]*vs[2]) % p
        s3 = (vs[0]*vs[1]*vs[2]) % p
        if (s1, s2, s3) != (y1, y2, y3):
            errs += 1
    assert errs == 4
    return polys

def solve_A26(obs):
    p = obs["p"]
    P = obs["P"]
    Q = obs["Q"]
    sols = []
    for s in range(p):
        if all(poly_eval_mod(P, (t + s) % p, p) == poly_eval_mod(Q, t, p) for t in range(len(P) + 2)):
            sols.append(s)
    assert len(sols) == 1
    s = sols[0]
    return [s, poly_eval_mod(P, s, p), poly_eval_mod(P, (2 * s) % p, p), poly_eval_mod(Q, 1, p)]

def solve_A27(obs):
    p = obs["p"]
    F = [c % p for c in obs["F"]]
    Q = obs["Q"]
    R = obs["R"]
    n = max(len(Q), len(R))
    QR = [((Q[i] if i < len(Q) else 0) - (R[i] if i < len(R) else 0)) % p for i in range(n)]
    a, b = F, QR
    while not (len(b) == 1 and b[0] == 0):
        _, r = poly_divmod_mod(a, b, p)
        a, b = b, r
    inv = pow(a[-1], p - 2, p)
    G = [(c * inv) % p for c in a]
    assert len(G) == 5, f"Expected deg 4, got {G}"
    return G

def solve_A28(obs):
    import random
    p = obs["p"]
    A, B, C, D = obs["A"], obs["B"], obs["C"], obs["D"]
    n = len(A)
    # Solve C * X = D column by column to parametrize X = X0 + sum t_m * B_m
    # Each column j: C * x_j = d_j
    col_part = []
    col_null = nullspace_mod(C, p)
    k_null = len(col_null)
    for j in range(n):
        mat = [C[i][:] + [D[i][j] % p] for i in range(n)]
        R, piv = rref_mod(mat, p)
        x0 = [0] * n
        for r, pc in enumerate(piv):
            if pc < n:
                x0[pc] = R[r][n]
        col_part.append(x0)
    X0 = [[col_part[j][i] for j in range(n)] for i in range(n)]
    # Verify C * X0 == D
    assert matmul_mod(C, X0, p) == [[x % p for x in row] for row in D]
    # Basis matrices for homogeneous solutions: for each col j in 0..n-1 and each null vec u in col_null
    basis_AXA = []
    basis_X = []
    for j in range(n):
        for u in col_null:
            E = [[u[i] if c == j else 0 for c in range(n)] for i in range(n)]
            basis_X.append(E)
            basis_AXA.append(matmul_mod(matmul_mod(A, E, p), A, p))
    dim = len(basis_X)
    AX0A = matmul_mod(matmul_mod(A, X0, p), A, p)
    # Build 36 equations in `dim` unknowns
    eqs = []
    for i in range(n):
        for j in range(n):
            row = [basis_AXA[m][i][j] for m in range(dim)] + [(B[i][j] - AX0A[i][j]) % p]
            eqs.append(row)
    if dim == 0:
        X_sol = X0
    else:
        rng = random.Random(42)
        X_sol = None
        for _ in range(5000):
            idxs = rng.sample(range(n * n), dim)
            sub = [eqs[i] for i in idxs]
            R, piv = rref_mod(sub, p)
            if len(piv) != dim or dim in piv:
                continue
            ts = [R[i][dim] for i in range(dim)]
            # Count satisfied equations
            errs = 0
            for row in eqs:
                lhs = sum(row[m] * ts[m] for m in range(dim)) % p
                if lhs != row[dim]:
                    errs += 1
            if errs == 7:
                X_sol = [[(X0[i][j] + sum(ts[m] * basis_X[m][i][j] for m in range(dim))) % p for j in range(n)] for i in range(n)]
                break
    assert X_sol is not None, f"Failed A28 with dim={dim}"
    assert matmul_mod(C, X_sol, p) == [[x % p for x in row] for row in D]
    AXA = matmul_mod(matmul_mod(A, X_sol, p), A, p)
    diff = sum(1 for i in range(n) for j in range(n) if AXA[i][j] != B[i][j] % p)
    assert diff == 7
    # Check digest format: try 2D vs row-major flat using page 29 sealed entry
    sealed29 = DATA["sealed_experiments"][27]
    for cand in [X_sol, [x for row in X_sol for x in row]]:
        try:
            decrypt_page(cand, sealed29)
            return cand
        except ValueError:
            pass
    raise RuntimeError("Neither 2D nor flat matched digest!")

def solve_A29(obs):
    p = obs["p"]
    A, B = obs["A"], obs["B"]
    n = len(A)
    diagA = {A[i][i]: i for i in range(n)}
    assert len(diagA) == n
    perm = [diagA[B[i][i]] for i in range(n)]
    # S[i][perm[i]] = w[i], w[0] = 1
    # B[i][j] = w[i] * A[perm[i]][perm[j]] * inv(w[j])
    # => w[j] = w[0] * A[perm[0]][perm[j]] * inv(B[0][j])
    w = [1] + [(A[perm[0]][perm[j]] * pow(B[0][j], p - 2, p)) % p for j in range(1, n)]
    # Verify B * S == S * A
    S = [[w[i] if c == perm[i] else 0 for c in range(n)] for i in range(n)]
    assert matmul_mod(B, S, p) == matmul_mod(S, A, p)
    return [perm, w]

def solve_A30(obs):
    p = obs["p"]
    rows = obs["rows"]
    fr = obs["first_relabel"]
    mat = [[pow(r[0], j, p) for j in range(4)] + [r[1] % p] for r in rows[:4]]
    R, piv = rref_mod(mat, p)
    assert len(piv) == 4
    F = [R[i][4] for i in range(4)]
    for x, y, _ in rows:
        assert poly_eval_mod(F, x, p) == y % p
    x0 = rows[0][0]
    sols = []
    for a in range(p):
        b = (fr - a * x0) % p
        if all(poly_eval_mod(F, (a * x + b) % p, p) == z % p for x, _, z in rows):
            sols.append((a, b))
    assert len(sols) == 1, f"sols={sols}"
    a, b = sols[0]
    return [a, b, F]

def solve_A31(obs):
    p = obs["p"]
    rows = obs["rows"]
    right = obs["right"]
    n = len(rows[0])
    mat = [r[:] + [b % p] for r, b in zip(rows, right)]
    R, piv = rref_mod(mat, p)
    assert len(piv) == n
    return [R[i][n] for i in range(n)]

def solve_A32(obs):
    p = obs["p"]
    rows = obs["rows"]
    F = berlekamp_welch(rows, 7, 6, p)
    bad = [i for i, (x, y) in enumerate(rows) if poly_eval_mod(F, x, p) != y % p]
    assert len(bad) == 6
    return [F, bad]

def solve_A33(obs):
    p = obs["p"]
    items = obs["items"]
    moments = obs["moments"]
    sols = []
    for comb in itertools.combinations(range(len(items)), len(moments)):
        if all(sum(pow(items[i], k + 1, p) for i in comb) % p == moments[k] for k in range(len(moments))):
            sols.append(list(comb))
    assert len(sols) == 1
    return sols[0]

def solve_A34(obs):
    p = obs["p"]
    h = obs["h"]
    y = obs["y"]
    n = len(h)
    mat = [[h[(i - j) % n] % p for j in range(n)] + [y[i] % p] for i in range(n)]
    R, piv = rref_mod(mat, p)
    assert len(piv) == n
    return [R[i][n] for i in range(n)]

def solve_A35(obs):
    p = obs["p"]
    m = obs["moments"]
    s = obs["support_size"]
    # Hankel system: sum_{r=0}^{s-1} c_r * m[k+r] = -m[k+s] for k=0..s-1
    mat = [[m[k + r] % p for r in range(s)] + [(-m[k + s]) % p] for k in range(s)]
    R, piv = rref_mod(mat, p)
    assert len(piv) == s
    L = [R[i][s] for i in range(s)] + [1]
    xs = [x for x in range(p) if poly_eval_mod(L, x, p) == 0]
    assert len(xs) == s, f"Expected {s} roots, got {xs}"
    # Vandermonde for weights
    vmat = [[pow(xs[j], k, p) for j in range(s)] + [m[k] % p] for k in range(s)]
    RV, pivV = rref_mod(vmat, p)
    assert len(pivV) == s
    ws = [RV[i][s] for i in range(s)]
    # Verify all moments
    for k in range(len(m)):
        assert sum(ws[j] * pow(xs[j], k, p) for j in range(s)) % p == m[k] % p
    return sorted([[xs[j], ws[j]] for j in range(s)])

def solve_A36(obs):
    p = obs["p"]
    states = obs["states"]
    n = len(states[0])
    M = []
    for i in range(n):
        mat = [states[t][:] + [states[t + 1][i] % p] for t in range(len(states) - 1)]
        R, piv = rref_mod(mat, p)
        assert len(piv) == n
        M.append([R[k][n] for k in range(n)])
    # Verify all transitions
    for t in range(len(states) - 1):
        nxt = [sum(M[i][j] * states[t][j] for j in range(n)) % p for i in range(n)]
        assert nxt == [x % p for x in states[t + 1]]
    return [x for row in M for x in row]

def solve_A37(obs):
    p = obs["p"]
    S = obs["S"]
    T = obs["T"]
    A0 = obs["A0"] % p
    B0 = (S[0] - A0) % p
    assert (A0 * B0) % p == T[0] % p
    inv_diff = pow((B0 - A0) % p, p - 2, p)
    n = len(S)
    A = [A0] + [0] * (n - 1)
    B = [B0] + [0] * (n - 1)
    for k in range(1, n):
        cross = sum(A[i] * B[k - i] for i in range(1, k)) % p
        rhs = (T[k] - cross - A0 * S[k]) % p
        A[k] = (rhs * inv_diff) % p
        B[k] = (S[k] - A[k]) % p
    # Verify A*B == T
    prod = [0] * (2 * n - 1)
    for i in range(n):
        for j in range(n):
            prod[i + j] = (prod[i + j] + A[i] * B[j]) % p
    assert prod == [x % p for x in T]
    return [A, B]

def solve_A38(obs):
    p = obs["p"]
    P = obs["P"]
    Q = obs["Q"]
    s = (Q[1] * pow(P[1], p - 2, p)) % p
    for k in range(len(P)):
        assert (P[k] * pow(s, k, p)) % p == Q[k] % p
    return [s, [poly_eval_mod(P, (s * i) % p, p) for i in range(1, 8)]]

def solve_A39(obs):
    p = obs["p"]
    vals = obs["values"]
    t = obs["t"]
    ws = obs["weights"]
    n = len(vals)
    mat = [[pow(x, k, p) for k in range(n)] + [vals[x] % p] for x in range(n)]
    R, piv = rref_mod(mat, p)
    assert len(piv) == n
    c = [R[i][n] for i in range(n)]
    pt = poly_eval_mod(c, t, p)
    dpt = sum(k * c[k] * pow(t, k - 1, p) for k in range(1, n)) % p
    dot = sum(ws[i] * c[i] for i in range(n)) % p
    return [pt, dpt, dot]

def solve_A40(obs):
    p = obs["p"]
    A, B, C = obs["A"], obs["B"], obs["C"]
    n = len(A)
    mat = []
    for i in range(n):
        for j in range(n):
            row = [0] * (n * n + 1)
            for k in range(n):
                row[k * n + j] = (row[k * n + j] + A[i][k]) % p
                row[i * n + k] = (row[i * n + k] + B[k][j]) % p
            row[n * n] = C[i][j] % p
            mat.append(row)
    R, piv = rref_mod(mat, p)
    assert len(piv) == n * n
    flat = [R[i][n * n] for i in range(n * n)]
    X = [flat[i*n:(i+1)*n] for i in range(n)]
    AX = matmul_mod(A, X, p)
    XB = matmul_mod(X, B, p)
    for i in range(n):
        for j in range(n):
            assert (AX[i][j] + XB[i][j]) % p == C[i][j] % p
    sealed41 = DATA["sealed_experiments"][39]
    for cand in [X, flat]:
        try:
            decrypt_page(cand, sealed41)
            return cand
        except ValueError:
            pass
    raise RuntimeError("Neither 2D nor flat matched A40")

def solve_A41(obs):
    p = obs["p"]
    A = obs["A"]
    out = obs["output"]
    n = len(A)
    AT = [[A[j][i] for j in range(n)] for i in range(n)]
    D = matmul_mod(A, AT, p)
    mat = [D[i][:] + [out[i] % p] for i in range(n)]
    R, piv = rref_mod(mat, p)
    assert len(piv) == n
    v = [R[i][n] for i in range(n)]
    q = sum(v[i] * out[i] for i in range(n)) % p
    sealed42 = DATA["sealed_experiments"][40]
    for cand in [[v, q], v + [q]]:
        try:
            decrypt_page(cand, sealed42)
            return cand
        except ValueError:
            pass
    raise RuntimeError("Neither format matched A41")

def solve_A42(obs):
    p = obs["p"]
    rows = obs["rows"]
    deg = 6
    mat = [[pow(r[0], k, p) for k in range(deg + 1)] + [r[1] % p] for r in rows[:deg + 1]]
    R, piv = rref_mod(mat, p)
    assert len(piv) == deg + 1
    F = [R[i][deg + 1] for i in range(deg + 1)]
    for x, y, _ in rows:
        assert poly_eval_mod(F, x, p) == y % p
    (x0, t0), (x1, t1) = obs["anchors"]
    b = ((t1 - t0) * pow((x1 - x0) % p, p - 2, p)) % p
    a = (t0 - b * x0) % p
    for x, _, z in rows:
        assert poly_eval_mod(F, (a + b * x) % p, p) == z % p
    qres = [poly_eval_mod(F, (a + b * q) % p, p) for q in obs["query"]]
    return [a, b, qres]

def solve_A43(obs):
    p = obs["p"]
    n = obs["positions"]
    mat = []
    for i, j, s in obs["rows"]:
        row = [0] * (n + 1)
        row[i] = (row[i] + 1) % p
        row[j] = (row[j] + 1) % p
        row[n] = s % p
        mat.append(row)
    R, piv = rref_mod(mat, p)
    assert len(piv) == n
    x = [R[i][n] for i in range(n)]
    for i, j, s in obs["rows"]:
        assert (x[i] + x[j]) % p == s % p
    return x

def solve_A44(obs):
    p = obs["p"]
    A, B, D = obs["A"], obs["B"], obs["D"]
    n = len(A)
    AB = matmul_mod(A, B, p)
    R = [[(D[i][j] - AB[i][j]) % p for j in range(n)] for i in range(n)]
    v = R[0][:]
    j0 = next(j for j in range(n) if v[j] != 0)
    inv_vj0 = pow(v[j0], p - 2, p)
    u = [(R[i][j0] * inv_vj0) % p for i in range(n)]
    assert u[0] == 1
    for i in range(n):
        for j in range(n):
            assert (u[i] * v[j]) % p == R[i][j]
    sealed45 = DATA["sealed_experiments"][43]
    for cand in [[u, v], u + v]:
        try:
            decrypt_page(cand, sealed45)
            return cand
        except ValueError:
            pass
    raise RuntimeError("Neither format matched A44")

SOLVERS = {
    "A01": solve_A01,
    "A02": solve_A02,
    "A03": solve_A03,
    "A04": solve_A04,
    "A05": solve_A05,
    "A06": solve_A06,
    "A07": solve_A07,
    "A08": solve_A08,
    "A09": solve_A09,
    "A10": solve_A10,
    "A11": solve_A11,
    "A12": solve_A12,
    "A13": solve_A13,
    "A14": solve_A14,
    "A15": solve_A15,
    "A16": solve_A16,
    "A17": solve_A17,
    "A18": solve_A18,
    "A19": solve_A19,
    "A20": solve_A20,
    "A21": solve_A21,
    "A22": solve_A22,
    "A23": solve_A23,
    "A24": solve_A24,
    "A25": solve_A25,
    "A26": solve_A26,
    "A27": solve_A27,
    "A28": solve_A28,
    "A29": solve_A29,
    "A30": solve_A30,
    "A31": solve_A31,
    "A32": solve_A32,
    "A33": solve_A33,
    "A34": solve_A34,
    "A35": solve_A35,
    "A36": solve_A36,
    "A37": solve_A37,
    "A38": solve_A38,
    "A39": solve_A39,
    "A40": solve_A40,
    "A41": solve_A41,
    "A42": solve_A42,
    "A43": solve_A43,
    "A44": solve_A44,
}

def main():
    cached = {}
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH) as f:
            cached = json.load(f).get("results", {})

    page = DATA["first_experiment"]
    pages = [page]
    results = dict(cached)
    for sealed in DATA["sealed_experiments"]:
        pid = page["id"]
        if pid in results:
            res = results[pid]
        elif pid in SOLVERS:
            res = SOLVERS[pid](page["observations"])
            results[pid] = res
            print(f"[NEW] Solved {pid} ({page['record']}): result={res}")
        else:
            print(f"\n=== NEED SOLVER FOR PAGE {sealed['number']-1} ({pid}: {page['record']}) ===")
            print("SPEC:", page["specification"])
            obs_str = json.dumps(page["observations"], separators=(",", ":"))
            if len(obs_str) > 3000:
                print("OBS (truncated):", obs_str[:3000], f"... (total len {len(obs_str)})")
            else:
                print("OBS:", obs_str)
            break
        pt = decrypt_page(res, sealed)
        try:
            page = json.loads(pt)
            pages.append(page)
        except json.JSONDecodeError:
            print(f"[FINAL TOKEN] {pt!r}")
            pages.append({"final_token": pt})
            # Decrypt sealed_archive!
            import base64, zlib
            arch = DATA["sealed_archive"]
            desc = arch["descriptor"]
            ct = base64.b64decode(arch["data"])
            nonce = bytes.fromhex(desc["nonce"])
            for tok in [pt.encode("ascii"), pt.strip().encode("ascii")]:
                key = hashlib.sha256(tok).digest()
                stream = bytearray()
                ctr = 0
                while len(stream) < len(ct):
                    stream.extend(hmac.new(key, nonce + struct.pack(">I", ctr), hashlib.sha256).digest())
                    ctr += 1
                raw_z = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
                try:
                    plain = zlib.decompress(raw_z)
                except Exception as ex:
                    print("zlib failed:", ex)
                    continue
                h = hashlib.sha256(plain).hexdigest()
                print(f"[ARCHIVE RESTORED] len={len(plain)} sha256={h} match={h == desc['sha256']}")
                out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "restored_salt_lake.json")
                with open(out_path, "wb") as outf:
                    outf.write(plain)
                print("Saved to:", out_path)
                break
            break
    else:
        print("All sealed experiments processed!")

    with open(CACHE_PATH, "w") as f:
        json.dump({"pages": pages, "results": results}, f, indent=2)

if __name__ == "__main__":
    main()
