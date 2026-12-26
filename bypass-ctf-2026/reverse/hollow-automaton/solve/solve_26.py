import json, sys, hashlib, random
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(26)

def gauss_mod_p(A, b, p):
    n = len(A)
    M = [list(A[r]) + [b[r] % p] for r in range(n)]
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
    return [M[i][n] for i in range(n)]

# --- Record 0: Composite Register ---
def solve_rec0(data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    d = len(probes[0][0])
    N = len(probes)
    rng = random.Random(42)
    A = []
    b_vec = []
    for coord in range(d):
        found = None
        for _ in range(5000):
            idxs = rng.sample(range(N), d + 1)
            M = [list(probes[i][0]) + [1] for i in idxs]
            rhs = [probes[i][1][coord] for i in idxs]
            sol = gauss_mod_p(M, rhs, p)
            if sol is None:
                continue
            mism = 0
            for x, y in probes:
                pred = (sum(sol[k] * x[k] for k in range(d)) + sol[d]) % p
                if pred != y[coord]:
                    mism += 1
                    if mism > 5:
                        break
            if mism <= 5:
                found = sol
                break
        assert found is not None
        A.append(found[:d])
        b_vec.append(found[d])

    # Verify total corrupted probes == 5 and each has 1 erroneous cell
    bad_probes = 0
    for x, y in probes:
        pred = [(sum(A[r][c] * x[c] for c in range(d)) + b_vec[r]) % p for r in range(d)]
        diffs = sum(1 for a, b in zip(pred, y) if a != b)
        if diffs > 0:
            assert diffs == 1
            bad_probes += 1
    assert bad_probes == 5

    raw = bytearray()
    for y in j["target"]:
        rhs = [(y[r] - b_vec[r]) % p for r in range(d)]
        x = gauss_mod_p(A, rhs, p)
        assert x is not None
        raw.extend(x)
    ans = raw.rstrip(b"\x00").decode("ascii")
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Congruence Matrix ---
def solve_rec1(data):
    j = data[0]["json"]
    rng = random.Random(42)
    mod_sols = []
    for tbl in j["tables"]:
        p = tbl["p"]
        rows = tbl["rows"]
        N = len(rows)
        found = None
        for _ in range(5000):
            idxs = rng.sample(range(N), 5)
            A = [rows[i][:5] for i in idxs]
            b = [rows[i][5] for i in idxs]
            sol = gauss_mod_p(A, b, p)
            if sol is None:
                continue
            mism = sum(1 for r in rows if sum(r[k] * sol[k] for k in range(5)) % p != r[5])
            if mism == 3:
                found = sol
                break
        assert found is not None, f"Failed for p={p}"
        mod_sols.append((p, found))

    # CRT for each of the 5 integers
    vals = []
    for k in range(5):
        x = 0
        M = 1
        for p, sol in mod_sols:
            t = ((sol[k] - x) * pow(M, -1, p)) % p
            x += M * t
            M *= p
        vals.append(x)
    ans = ",".join(map(str, vals))
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(26, [a0, a1])
