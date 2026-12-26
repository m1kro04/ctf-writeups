import json, sys, hashlib, random
from collections import Counter
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(42)

# --- Record 0: Projective Alphabet ---
def mobius_eval(a, b, c, d, x, p):
    if x == p:
        if c % p == 0:
            return p
        return (a * pow(c, -1, p)) % p
    den = (c * x + d) % p
    if den == 0:
        return p
    return ((a * x + b) * pow(den, -1, p)) % p

def nullspace_3x4(rows, p):
    M = [[v % p for v in r] for r in rows]
    piv_cols = []
    piv_row = 0
    for col in range(4):
        piv = None
        for r in range(piv_row, 3):
            if M[r][col] != 0:
                piv = r
                break
        if piv is None:
            continue
        M[piv_row], M[piv] = M[piv], M[piv_row]
        inv = pow(M[piv_row][col], -1, p)
        M[piv_row] = [(v * inv) % p for v in M[piv_row]]
        for r in range(3):
            if r != piv_row and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[piv_row][c]) % p for c in range(4)]
        piv_cols.append(col)
        piv_row += 1
    if len(piv_cols) != 3:
        return None
    free = [c for c in range(4) if c not in piv_cols][0]
    vec = [0] * 4
    vec[free] = 1
    for i, pc in enumerate(piv_cols):
        vec[pc] = (-M[i][free]) % p
    return vec

def solve_rec0(data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    # Equation for (x, y) in variables (a, b, c, d):
    # -x*a - b + x*y*c + y*d = 0 (finite x, y)
    eqs = []
    for x, y in probes:
        if x == p and y == p:
            eqs.append([0, 0, 1, 0])
        elif x == p:
            eqs.append([-1 % p, 0, y % p, 0])
        elif y == p:
            eqs.append([0, 0, x % p, 1])
        else:
            eqs.append([(-x) % p, (-1) % p, (x * y) % p, y % p])

    rng = random.Random(42)
    found = None
    for _ in range(5000):
        idxs = rng.sample(range(len(probes)), 3)
        vec = nullspace_3x4([eqs[i] for i in idxs], p)
        if vec is None:
            continue
        a, b, c, d = vec
        if (a * d - b * c) % p == 0:
            continue
        mism = sum(1 for x, y in probes if mobius_eval(a, b, c, d, x, p) != y)
        if mism == 9:
            found = (a, b, c, d)
            break
    assert found is not None
    a, b, c, d = found
    print(f"Rec0 Mobius: a={a}, b={b}, c={c}, d={d}")
    # Inverse Mobius: (d*y - b) / (-c*y + a)
    ia, ib, ic, id_ = d % p, (-b) % p, (-c) % p, a % p
    out = []
    for y in j["target"]:
        x = mobius_eval(ia, ib, ic, id_, y, p)
        assert x < 256
        out.append(chr(x))
    ans = "".join(out)
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Field of Mirrors ---
def is_prime(n):
    if n < 2: return False
    if n % 2 == 0: return n == 2
    d = 3
    while d * d <= n:
        if n % d == 0: return False
        d += 2
    return True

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

def poly_mul(a, b, p):
    res = [0] * (len(a) + len(b) - 1)
    for i, ca in enumerate(a):
        for j, cb in enumerate(b):
            res[i + j] = (res[i + j] + ca * cb) % p
    return poly_trim(res, p)

def poly_eval(a, x, p):
    res = 0
    for c in reversed(a):
        res = (res * x + c) % p
    return res

def gauss_mod_p(M, ncols, p):
    nrows = len(M)
    M = [r[:] for r in M]
    piv_row = 0
    piv_cols = []
    for col in range(ncols):
        piv = None
        for r in range(piv_row, nrows):
            if M[r][col] % p != 0:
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
    return [M[i][ncols] for i in range(ncols)]

def solve_rec1(data):
    by_name = {f["name"]: f["json"] for f in data}
    bench = by_name["bench.json"]
    mirrors = by_name["mirrors.json"]

    # 1. Recover prime
    p_lo, p_hi = bench["prime_interval"]
    rtests = bench["register_tests"]
    rfaults = bench["register_faults"]
    p_cands = []
    for p in range(p_lo, p_hi + 1):
        if not is_prime(p):
            continue
        mism = sum(1 for a, b, c, res in rtests if (a * b + c) % p != res)
        if mism == rfaults:
            p_cands.append(p)
    assert len(p_cands) == 1, p_cands
    p = p_cands[0]

    # 2. Recover tag affine (gain, bias)
    tcal = bench["tag_calibration"]
    tfaults = bench["tag_faults"]
    gb_cnt = Counter()
    for i in range(len(tcal)):
        x1, y1 = tcal[i]
        for k in range(i + 1, len(tcal)):
            x2, y2 = tcal[k]
            dx = (x1 - x2) % p
            if dx != 0:
                g = ((y1 - y2) * pow(dx, -1, p)) % p
                b = (y1 - g * x1) % p
                gb_cnt[(g, b)] += 1
    (gain, bias), _ = gb_cnt.most_common(1)[0]
    assert sum(1 for x, y in tcal if (gain * x + bias) % p != y) == tfaults
    print(f"Rec1 p={p}, gain={gain}, bias={bias}")

    # 3. Unmap tags -> x
    inv_g = pow(gain, -1, p)
    rows = [(((r["tag"] - bias) * inv_g) % p, r["pair"]) for r in mirrors["rows"]]
    deg = mirrors["degree"]
    t = mirrors["corrupted_pairs"]

    # 4. Welch-Berlekamp on sum S(x)
    nn = deg + t + 1
    ne = t
    ncols = nn + ne
    M = []
    for x, pair in rows:
        y = (pair[0] + pair[1]) % p
        row = [0] * (ncols + 1)
        xp = 1
        for k in range(nn):
            row[k] = xp
            xp = (xp * x) % p
        xp = 1
        for k in range(ne):
            row[nn + k] = (-y * xp) % p
            xp = (xp * x) % p
        row[ncols] = (y * xp) % p
        M.append(row)
    sol = gauss_mod_p(M, ncols, p)
    S_poly, rem = poly_divmod(poly_trim(sol[:nn], p), poly_trim(sol[nn:] + [1], p), p)
    assert rem == [0]
    S_poly = S_poly + [0] * (deg + 1 - len(S_poly))

    clean = []
    bad_xs = []
    for x, pair in rows:
        if poly_eval(S_poly, x, p) == (pair[0] + pair[1]) % p:
            clean.append((x, pair))
        else:
            bad_xs.append(x)
    bad_xs.sort()
    assert len(bad_xs) == t

    # 5. Interpolate product M(x) of degree 2*deg
    m_len = 2 * deg + 1
    Mp = []
    for x, pair in clean[:m_len]:
        row = []
        xp = 1
        for k in range(m_len):
            row.append(xp)
            xp = (xp * x) % p
        row.append((pair[0] * pair[1]) % p)
        Mp.append(row)
    Prod_poly = gauss_mod_p(Mp, m_len, p)
    for x, pair in clean:
        assert poly_eval(Prod_poly, x, p) == (pair[0] * pair[1]) % p

    # 6. Delta = S^2 - 4*Prod = D^2
    S2 = poly_mul(S_poly, S_poly, p)
    S2 = S2 + [0] * (m_len - len(S2))
    Delta = [(S2[k] - 4 * Prod_poly[k]) % p for k in range(m_len)]
    assert Delta[-1] != 0

    d_lead = None
    for cand in range(p):
        if (cand * cand) % p == Delta[-1]:
            d_lead = cand
            break
    assert d_lead is not None
    D = [0] * (deg + 1)
    D[deg] = d_lead
    inv_2dl = pow((2 * d_lead) % p, -1, p)
    for k in range(deg - 1, -1, -1):
        s = 0
        for i in range(k + 1, deg):
            j_idx = deg + k - i
            if 0 <= j_idx < deg:
                s = (s + D[i] * D[j_idx]) % p
        D[k] = ((Delta[deg + k] - s) * inv_2dl) % p
    assert poly_mul(D, D, p) == poly_trim(Delta, p)

    inv2 = pow(2, -1, p)
    P_poly = [((S_poly[k] + D[k]) * inv2) % p for k in range(deg + 1)]
    Q_poly = [((S_poly[k] - D[k]) * inv2) % p for k in range(deg + 1)]
    for x, pair in clean:
        assert sorted([poly_eval(P_poly, x, p), poly_eval(Q_poly, x, p)]) == sorted(pair)
    lo, hi = (P_poly, Q_poly) if P_poly < Q_poly else (Q_poly, P_poly)
    ans = f"{p},{gain},{bias}|{','.join(map(str, lo))}|{','.join(map(str, hi))}|{','.join(map(str, bad_xs))}"
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(42, [a0, a1])
