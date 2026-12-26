import json, sys, hashlib, random
import sympy
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(17)

# --- Record 0: Root Register ---
def solve_rec0(data):
    j = data[0]["json"]
    p = j["p"]
    coeffs = j["coefficients"] # constant-first, monic at end
    x = sympy.Symbol("x")
    poly = sympy.Poly(list(reversed(coeffs)), x, modulus=p)
    facs = poly.factor_list()[1]
    roots = []
    for f, mult in facs:
        assert f.degree() == 1 and mult == 1
        # x + c0 = 0 => root = (-c0) % p
        c0 = int(f.all_coeffs()[1])
        roots.append((-c0) % p)
    roots.sort()
    assert len(roots) == 9
    ans = ",".join(map(str, roots))
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Frozen Recurrence ---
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

def solve_rec1(data):
    j = data[0]["json"]
    p = j["modulus"]
    k = j["order"]
    traces = j["traces"]

    # Equation for trace[k] = sum_{i=0..k-1} c[i] * trace[k - 1 - i] (newest first!)
    rng = random.Random(42)
    coeffs = None
    for trial in range(5000):
        sub = rng.sample(traces, k)
        A = [[tr[k - 1 - i] for i in range(k)] for tr in sub]
        b = [tr[k] for tr in sub]
        cand = gauss_mod_p(A, b, p)
        if cand is None:
            continue
        # Verify EVERY trace has EXACTLY 1 altered observation in tr[k:]
        ok = True
        for tr in traces:
            buf = list(tr[:k])
            mism = 0
            for step in range(k, len(tr)):
                nxt = sum(cand[i] * buf[-1 - i] for i in range(k)) % p
                if nxt != tr[step]:
                    mism += 1
                    if mism > 1:
                        break
                buf.append(nxt)
            if mism != 1:
                ok = False
                break
        if ok:
            coeffs = cand
            print(f"Rec1 found at trial {trial}: coeffs={coeffs}")
            break
    assert coeffs is not None

    buf = list(j["terminal_seed"])
    fc = []
    for _ in range(j["forecast_count"]):
        nxt = sum(coeffs[i] * buf[-1 - i] for i in range(k)) % p
        buf.append(nxt)
        fc.append(nxt)
    ans = ",".join(map(str, coeffs)) + "|" + ",".join(map(str, fc))
    print("Rec1 ans:", ans[:120], "...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(17, [a0, a1])
