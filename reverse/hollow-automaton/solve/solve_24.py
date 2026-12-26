import json, sys, hashlib, random, zlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(24)

# --- Record 0: Carry Cipher ---
def solve_rec0(data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    # From probe 0:
    # t=0: a*x0 + b + S0 = y0
    # t=1: a*x1 + b + 3*S0 = y1 - (5*x0 + y0)
    # From probe 1:
    # t=0: a*x0' + b + S0 = y0'
    # => a*(x0 - x0') = y0 - y0' (mod p)!
    xs0, ys0 = probes[0]
    xs1, ys1 = probes[1]
    a = ((ys0[0] - ys1[0]) * pow((xs0[0] - xs1[0]) % p, -1, p)) % p
    # Now b + S0 = (ys0[0] - a*xs0[0]) % p
    # and b + 3*S0 = (ys0[1] - a*xs0[1] - 5*xs0[0] - ys0[0]) % p
    r0 = (ys0[0] - a * xs0[0]) % p
    r1 = (ys0[1] - a * xs0[1] - 5 * xs0[0] - ys0[0]) % p
    S0 = ((r1 - r0) * pow(2, -1, p)) % p
    b = (r0 - S0) % p
    print(f"Rec0 a={a}, b={b}, S0={S0}")
    # Verify all probes
    for xs, ys in probes:
        S = S0
        for x, y in zip(xs, ys):
            assert (a * x + b + S) % p == y
            S = (3 * S + 5 * x + y) % p

    inv_a = pow(a, -1, p)
    S = S0
    out = []
    for y in j["target"]:
        x = ((y - b - S) * inv_a) % p
        out.append(chr(x))
        S = (3 * S + 5 * x + y) % p
    ans = "".join(out)
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Nonlinear Parity ---
def gf2_solve_square(rows, rhs, nvars):
    M = [(r | (b << nvars)) for r, b in zip(rows, rhs)]
    for col in range(nvars):
        piv = None
        for r in range(col, nvars):
            if (M[r] >> col) & 1:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        pv = M[col]
        for r in range(nvars):
            if r != col and ((M[r] >> col) & 1):
                M[r] ^= pv
    sol = 0
    for col in range(nvars):
        if (M[col] >> nvars) & 1:
            sol |= (1 << col)
    return sol

def solve_rec1(data):
    j = data[0]["json"]
    W = j["width"]
    exs = j["examples"]
    pairs = [(a, b) for a in range(W) for b in range(a + 1, W)]
    nvars = 1 + W + len(pairs) # 37

    def feat(x):
        m = 1
        for k in range(W):
            if (x >> k) & 1:
                m |= (1 << (1 + k))
        for pi, (a, b) in enumerate(pairs):
            if ((x >> a) & 1) and ((x >> b) & 1):
                m |= (1 << (1 + W + pi))
        return m

    all_feats = [feat(x) for x in range(256)]
    ex_feats = [all_feats[x] for x, y in exs]
    ex_ys = [y for x, y in exs]
    N = len(exs)

    rng = random.Random(42)
    anfs = []
    for bit in range(W):
        ybits = [(y >> bit) & 1 for y in ex_ys]
        best = None
        for _ in range(3000):
            idxs = rng.sample(range(N), nvars)
            sol = gf2_solve_square([ex_feats[i] for i in idxs], [ybits[i] for i in idxs], nvars)
            if sol is None:
                continue
            mism = sum(1 for i in range(N) if ((ex_feats[i] & sol).bit_count() & 1) != ybits[i])
            if best is None or mism < best[0]:
                best = (mism, sol)
            if mism <= 10:
                break
        print(f"Rec1 bit {bit}: mism={best[0]}/{N}")
        anfs.append(best[1])

    # Build full permutation 0..255
    perm = []
    for x in range(256):
        fx = all_feats[x]
        y = 0
        for bit in range(W):
            if (fx & anfs[bit]).bit_count() & 1:
                y |= (1 << bit)
        perm.append(y)
    assert sorted(perm) == list(range(256)), "Not a bijection!"
    # Verify every example differs in at most 1 bit!
    diffs = [(perm[x] ^ y).bit_count() for x, y in exs]
    print("Rec1 max bit diff in examples:", max(diffs), "corrupted examples:", sum(1 for d in diffs if d > 0))
    assert max(diffs) <= 1

    inv = [0] * 256
    for x, y in enumerate(perm):
        inv[y] = x
    pt = bytes(inv[c] for c in j["ciphertext"])
    assert (zlib.crc32(pt) & 0xffffffff) == j["crc32"]
    msg = pt.decode("ascii")
    ans = f"{msg}|{bytes(perm).hex()}"
    print("Rec1 msg:", msg)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(24, [a0, a1])
