import json, sys, hashlib, itertools, zlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(14)

def gauss_mod_p(A, b, p):
    # A: m x n, b: m
    m = len(A)
    n = len(A[0])
    M = [list(A[r]) + [b[r] % p] for r in range(m)]
    piv_row = 0
    for col in range(n):
        piv = None
        for r in range(piv_row, m):
            if M[r][col] % p != 0:
                piv = r
                break
        assert piv is not None, f"Singular at col {col}"
        M[piv_row], M[piv] = M[piv], M[piv_row]
        inv = pow(M[piv_row][col], -1, p)
        M[piv_row] = [(v * inv) % p for v in M[piv_row]]
        for r in range(m):
            if r != piv_row and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[piv_row][c]) % p for c in range(n + 1)]
        piv_row += 1
    for r in range(piv_row, m):
        assert M[r][n] % p == 0
    return [M[i][n] for i in range(n)]

# --- Record 0: Circular Multiplication ---
def solve_rec0(data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    N = len(probes[0][0])
    # y[i] = sum_j k[j] * x[(i - j) % N] mod p
    A = []
    b = []
    for x, y in probes:
        for i in range(N):
            A.append([x[(i - k) % N] % p for k in range(N)])
            b.append(y[i] % p)
    kern = gauss_mod_p(A, b, p)
    print("Rec0 kernel:", kern)

    # Build circulant matrix K where (K x)[i] = sum_j kern[j] x[(i-j)%N]
    K = [[kern[(i - c) % N] for c in range(N)] for i in range(N)]
    out = bytearray()
    for y in j["target"]:
        x = gauss_mod_p(K, y, p)
        out.extend(x)
    ans = out.rstrip(b"\x00").decode("ascii")
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Postfix Scriptorium ---
def eval_postfix(expr, omap):
    st = []
    for tok in expr:
        if isinstance(tok, int):
            st.append(tok & 0xff)
        else:
            b = st.pop()
            a = st.pop()
            op = omap[tok]
            if op == "ADD":
                res = (a + b) & 0xff
            elif op == "SUB":
                res = (a - b) & 0xff
            elif op == "MUL":
                res = (a * b) & 0xff
            elif op == "XOR":
                res = a ^ b
            elif op == "ROL":
                r = b & 7
                res = ((a << r) | (a >> (8 - r))) & 0xff if r else a
            elif op == "MIX":
                res = (3 * a + 5 * b) & 0xff
            st.append(res)
    assert len(st) == 1
    return st[0]

def solve_rec1(data):
    j = data[0]["json"]
    tags = j["operators"]
    faults = j["faults"]
    cal = j["calibration"]
    op_names = ["ADD", "SUB", "MUL", "XOR", "ROL", "MIX"]
    matches = []
    for perm in itertools.permutations(op_names):
        omap = dict(zip(tags, perm))
        mism = 0
        for row in cal:
            if eval_postfix(row["expression"], omap) != row["result"]:
                mism += 1
                if mism > faults:
                    break
        if mism == faults:
            matches.append(omap)
    assert len(matches) == 1, f"Found {len(matches)} matches"
    omap = matches[0]
    print("Rec1 omap:", omap)
    msg_bytes = bytes(eval_postfix(expr, omap) for expr in j["program"])
    assert (zlib.crc32(msg_bytes) & 0xffffffff) == j["crc32"]
    msg = msg_bytes.decode("ascii")
    tag_str = ",".join(f"{t}:{omap[t]}" for t in sorted(tags))
    ans = f"{msg}|{tag_str}"
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(14, [a0, a1])
