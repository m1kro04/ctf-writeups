import json, sys, hashlib, zlib
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(29)

# --- Record 0: Unglossed Register ---
def solve_rec0(data):
    by_name = {f["name"]: f["json"] for f in data}
    lex = by_name["compound-lexicon.json"]
    long_ins = by_name["long-inscription.json"]
    syms = list(lex["symbols"])
    sidx = {s: i for i, s in enumerate(syms)}
    N = len(syms)

    # Solve exact lengths via least squares / integer linear system
    A = []
    b = []
    for ex in lex["examples"]:
        row = [0] * N
        for ch in ex["gloss"]:
            row[sidx[ch]] += 1
        A.append(row)
        b.append(len(ex["encoded"]))
    A = np.array(A, dtype=np.float64)
    b = np.array(b, dtype=np.float64)
    lens_f, _, rank, _ = np.linalg.lstsq(A, b, rcond=None)
    assert rank == N, f"Rank {rank} < {N}"
    lens = [int(round(x)) for x in lens_f]
    for ex in lex["examples"]:
        assert sum(lens[sidx[ch]] for ch in ex["gloss"]) == len(ex["encoded"])
        assert all(lex["minimum_lexeme_length"] <= l <= lex["maximum_lexeme_length"] for l in lens)

    # Extract lexemes
    sym_to_lex = {}
    for ex in lex["examples"]:
        g = ex["gloss"]
        enc = ex["encoded"]
        pos = 0
        for ch in g:
            ln = lens[sidx[ch]]
            sub = enc[pos:pos+ln]
            pos += ln
            if ch in sym_to_lex:
                assert sym_to_lex[ch] == sub
            sym_to_lex[ch] = sub
    assert len(sym_to_lex) == N

    # Verify prefix-free
    lex_to_sym = {v: k for k, v in sym_to_lex.items()}
    assert len(lex_to_sym) == N
    for a in lex_to_sym:
        for b_s in lex_to_sym:
            if a != b_s:
                assert not b_s.startswith(a)

    # Decode long_inscription
    enc = long_ins["encoded"]
    pos = 0
    out = []
    while pos < len(enc):
        matched = None
        for ln in range(lex["minimum_lexeme_length"], lex["maximum_lexeme_length"] + 1):
            sub = enc[pos:pos+ln]
            if sub in lex_to_sym:
                matched = (lex_to_sym[sub], ln)
                break
        assert matched is not None, f"Stuck at pos {pos}: {enc[pos:pos+10]}"
        out.append(matched[0])
        pos += matched[1]
    msg = "".join(out)
    assert len(msg) == long_ins["symbol_count"]
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == long_ins["crc32"]
    ans = msg + "|" + ",".join(sym_to_lex[s] for s in syms)
    print("Rec0 ans head:", ans[:100], "...")
    return ans

# --- Record 1: Split Codeword ---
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

def poly_eval(a, x, p):
    res = 0
    for c in reversed(a):
        res = (res * x + c) % p
    return res

def solve_rec1(data):
    j = data[0]["json"]
    p = j["p"]
    obs = j["observations"]
    deg = 9
    t = 5
    # Q(x) = P(x)*E(x) monic of degree 14; E(x) monic of degree 5
    # Q_rest(x) + x^14 - y*(E_rest(x) + x^5) = 0
    # => Q_rest(x) - y*E_rest(x) = y*x^5 - x^14
    nq = deg + t # 14
    ne = t       # 5
    ncols = nq + ne
    M = []
    for x, y in obs:
        row = [0] * (ncols + 1)
        xp = 1
        for k in range(nq):
            row[k] = xp
            xp = (xp * x) % p
        x14 = xp
        xp = 1
        for k in range(ne):
            row[nq + k] = (-y * xp) % p
            xp = (xp * x) % p
        x5 = xp
        row[ncols] = (y * x5 - x14) % p
        M.append(row)

    # Gauss mod p
    nrows = len(M)
    piv_row = 0
    for col in range(ncols):
        piv = None
        for r in range(piv_row, nrows):
            if M[r][col] % p != 0:
                piv = r
                break
        assert piv is not None
        M[piv_row], M[piv] = M[piv], M[piv_row]
        inv = pow(M[piv_row][col], -1, p)
        M[piv_row] = [(v * inv) % p for v in M[piv_row]]
        for r in range(nrows):
            if r != piv_row and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[piv_row][c]) % p for c in range(ncols + 1)]
        piv_row += 1

    sol = [M[i][ncols] for i in range(ncols)]
    Q = sol[:nq] + [1]
    E = sol[nq:] + [1]
    P_poly, rem = poly_divmod(Q, E, p)
    assert rem == [0] and len(P_poly) == deg + 1 and P_poly[-1] == 1
    mism = sum(1 for x, y in obs if poly_eval(P_poly, x, p) != y)
    assert mism == t
    roots = [x for x in range(p) if poly_eval(P_poly, x, p) == 0]
    assert len(roots) == deg
    ans = ",".join(map(str, roots))
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(29, [a0, a1])
