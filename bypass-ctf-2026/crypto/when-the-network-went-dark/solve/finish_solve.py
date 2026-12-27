import os
import hashlib
import hmac
import json
import math
from fractions import Fraction
from itertools import permutations
import subprocess

BASE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wtnwd")

def egcd(a, b):
    old_r, r = a, b
    old_s, s = 1, 0
    old_t, t = 0, 1
    while r != 0:
        q = old_r // r
        old_r, r = r, old_r - q * r
        old_s, s = s, old_s - q * s
        old_t, t = t, old_t - q * t
    if old_r < 0:
        return -old_r, -old_s, -old_t
    return old_r, old_s, old_t

def solve_linear_mod(A, B, p):
    # A is m x n, B is m x c; solve A X = B mod p (overdetermined, full column rank n)
    m = len(A)
    n = len(A[0])
    c = len(B[0])
    M = [([x % p for x in A[i]] + [x % p for x in B[i]]) for i in range(m)]
    r = 0
    for col in range(n):
        piv = None
        for i in range(r, m):
            if M[i][col] != 0:
                piv = i
                break
        if piv is None:
            raise ValueError(f"Singular at col {col} mod {p}")
        M[r], M[piv] = M[piv], M[r]
        inv = pow(M[r][col], -1, p)
        M[r] = [(x * inv) % p for x in M[r]]
        for i in range(m):
            if i != r and M[i][col] != 0:
                f = M[i][col]
                rr = M[r]
                ri = M[i]
                M[i] = [(ri[j] - f * rr[j]) % p for j in range(n + c)]
        r += 1
    # Verify remaining rows are zero in B part
    for i in range(n, m):
        for j in range(n, n + c):
            if M[i][j] != 0:
                raise ValueError(f"Inconsistent system at row {i}, col {j-n} mod {p}: residual={M[i][j]}")
    X = [[M[i][n + j] for j in range(c)] for i in range(n)]
    return X

def invert_matrix_frac(mat):
    n = len(mat)
    M = [[Fraction(mat[i][j]) for j in range(n)] + [Fraction(1 if i == j else 0) for j in range(n)] for i in range(n)]
    for col in range(n):
        piv = None
        for i in range(col, n):
            if M[i][col] != 0:
                piv = i
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = Fraction(1, 1) / M[col][col]
        M[col] = [x * inv for x in M[col]]
        for i in range(n):
            if i != col and M[i][col] != 0:
                f = M[i][col]
                rc = M[col]
                ri = M[i]
                M[i] = [ri[j] - f * rc[j] for j in range(2 * n)]
    return [row[n:] for row in M]

def row_hnf_int(rows, ncols):
    # Compute exact upper-triangular HNF of integer rows (full column rank ncols)
    H = [[0] * ncols for _ in range(ncols)]
    for v_in in rows:
        v = list(v_in)
        for j in range(ncols):
            if v[j] == 0:
                continue
            if H[j][j] == 0:
                if v[j] < 0:
                    v = [-x for x in v]
                H[j] = v
                break
            g, a, b = egcd(H[j][j], v[j])
            u = H[j][j] // g
            w = v[j] // g
            row_h = H[j]
            new_h = [0] * ncols
            new_v = [0] * ncols
            new_h[j] = g
            for k in range(j + 1, ncols):
                new_h[k] = a * row_h[k] + b * v[k]
                new_v[k] = -w * row_h[k] + u * v[k]
            H[j] = new_h
            v = new_v
    # Reduce above diagonal
    for j in range(ncols - 1, -1, -1):
        for k in range(j + 1, ncols):
            dk = H[k][k]
            q_div = H[j][k] // dk
            if q_div != 0:
                for l in range(k, ncols):
                    H[j][l] -= q_div * H[k][l]
    return H

def canonical_strain(values):
    sign = next((1 if v > 0 else -1 for v in values if v), 1)
    return [sign * v for v in values]

def encode_key(matrices, strains):
    packed = json.dumps([matrices, sorted(strains)], separators=(",", ":")).encode()
    return hashlib.sha256(b"CORDYCEPS/2\x00" + packed).digest()

def main():
    with open(f"{BASE_DIR}/reduced_12.txt") as f:
        n, m = map(int, f.readline().split())
        B = [[int(x) for x in f.readline().split()] for _ in range(n)]
    B.sort(key=lambda row: sum(x * x for x in row))
    norms = [0.5 * math.log2(sum(x * x for x in row)) for row in B]
    print("First 20 log2 norms:", [round(x, 2) for x in norms[:20]])

    # U is 144 x 13 matrix whose columns are the first 13 short vectors
    K = 13
    U = [[B[c][r] for c in range(K)] for r in range(m)]

    # 1. Saturate col(U) in Z^144 FIRST (since U = H * M where M has rank 6 mod each q_i!)
    with open(f"{BASE_DIR}/recovered_signal.json") as f:
        data = json.load(f)
    caps = data["captures"]

    # Find 13 rows of U forming an invertible 13x13 matrix U0
    piv_rows = []
    P_check = 1000000007
    U_mod = [[x % P_check for x in row] for row in U]
    basis_mod = []
    for r in range(m):
        vec = U_mod[r][:]
        for pcol, brow in basis_mod:
            f = vec[pcol]
            if f:
                vec = [(vec[j] - f * brow[j]) % P_check for j in range(K)]
        pcol = next((j for j in range(K) if vec[j] != 0), None)
        if pcol is not None:
            inv = pow(vec[pcol], -1, P_check)
            vec = [(x * inv) % P_check for x in vec]
            basis_mod.append((pcol, vec))
            piv_rows.append(r)
            if len(piv_rows) == K:
                break
    assert len(piv_rows) == K
    print("Selected pivot rows for saturation:", piv_rows)

    U0 = [U[r] for r in piv_rows]
    U0_inv = invert_matrix_frac(U0)
    assert U0_inv is not None

    # Compute V = U @ U0_inv (144 x 13 rational matrix)
    V = []
    D = 1
    for r in range(m):
        row = []
        for c in range(K):
            val = sum(U[r][k] * U0_inv[k][c] for k in range(K))
            row.append(val)
            D = math.lcm(D, val.denominator)
        V.append(row)
    print(f"Saturation denominator D = {D} ({D.bit_length()} bits)")

    # DV = D * V (144 x 13 integer matrix)
    DV = [[int(V[r][c] * D) for c in range(K)] for r in range(m)]
    W_V = row_hnf_int(DV, K)
    print("HNF diagonal of DV:", [W_V[i][i] for i in range(K)])
    W_V_inv = invert_matrix_frac(W_V)
    # B_H = DV @ W_V_inv (144 x 13 exact integer basis of L_H = col(U) \cap Z^144)
    B_H = []
    for r in range(m):
        row = []
        for c in range(K):
            val = sum(DV[r][k] * W_V_inv[k][c] for k in range(K))
            assert val.denominator == 1, f"Non-integer entry in B_H: {val}"
            row.append(val.numerator)
        B_H.append(row)

    # 2. Verify B_H spans col(H) mod every q_i, and recover exact S_0..S_11!
    matrices = []
    for idx, (q, rows) in enumerate(caps):
        A_sys = []
        B_sys = []
        for t, g, a, b in rows:
            inv_g = pow(g, -1, q)
            a_t = [(x * inv_g) % q for x in a]
            b_t = [(x * inv_g) % q for x in b]
            h_t = [x % q for x in B_H[t]]
            A_sys.append(a_t + h_t)
            B_sys.append(b_t)
        X = solve_linear_mod(A_sys, B_sys, q)
        S_i = X[:38]
        matrices.append(S_i)
        print(f"Capture {idx:2d} (q={q}): EXACT ZERO RESIDUAL! Recovered S_{idx} (38x6)")

    # Transpose B_H to 13 x 144 and run lll_mpfr on it!
    with open(f"{BASE_DIR}/bh_in.txt", "w") as f:
        f.write(f"{K} {m}\n")
        for c in range(K):
            f.write(" ".join(str(B_H[r][c]) for r in range(m)) + "\n")
    subprocess.run([f"{BASE_DIR}/lll_fast", f"{BASE_DIR}/bh_in.txt", f"{BASE_DIR}/bh_out.txt", "0.99", "0"], check=True)

    with open(f"{BASE_DIR}/bh_out.txt") as f:
        kk, mm = map(int, f.readline().split())
        L_H = [[int(x) for x in f.readline().split()] for _ in range(kk)]

    print("\nReduced basis of 13-dim saturated lattice L_H:")
    candidates = []
    for i, row in enumerate(L_H):
        norm = math.sqrt(sum(x * x for x in row))
        max_abs = max(abs(x) for x in row)
        print(f"  vec {i:2d}: norm={norm:6.2f}, max_abs={max_abs}, vals_set={sorted(set(row))[:10]}")
        if max_abs <= 2:
            candidates.append(row)

    print(f"Found {len(candidates)} candidate strain vectors with max_abs <= 2")
    assert len(candidates) == 6, f"Expected 6 candidates, got {len(candidates)}"

    # Verify the 6 candidates form a 6-cycle and cubic inside L_H!
    # Check membership in L_H (equivalently col(V)): v in L_H iff v == V @ v[piv_rows]
    def in_col_H(vec):
        vp = [vec[r] for r in piv_rows]
        for r in range(m):
            val = sum(V[r][k] * vp[k] for k in range(K))
            if val != vec[r]:
                return False
        return True

    adj = [[False] * 6 for _ in range(6)]
    for i in range(6):
        for j in range(i + 1, 6):
            prod = [candidates[i][t] * candidates[j][t] for t in range(m)]
            if in_col_H(prod):
                adj[i][j] = adj[j][i] = True
                print(f"  Hadamard product z[{i}] * z[{j}] in col(H)!")

    # Verify each candidate has degree 2 in the adjacency graph (6-cycle)
    degs = [sum(row) for row in adj]
    print("6-cycle degrees:", degs)
    assert degs == [2, 2, 2, 2, 2, 2], f"Not a 6-cycle: {degs}"

    # Verify cubic product of one alternating triple is in col(H)
    # Find the 6-cycle order
    cycle = [0]
    while len(cycle) < 6:
        cur = cycle[-1]
        for nxt in range(6):
            if adj[cur][nxt] and nxt not in cycle:
                cycle.append(nxt)
                break
    for offset in (0, 1):
        a, b, c = cycle[offset], cycle[offset + 2], cycle[offset + 4]
        cube = [candidates[a][t] * candidates[b][t] * candidates[c][t] for t in range(m)]
        if in_col_H(cube):
            print(f"  Cubic product z[{a}] * z[{b}] * z[{c}] in col(H)! VERIFIED!")

    # Compute strains, key, verify HMAC, and decrypt flag!
    strains = [canonical_strain(v) for v in candidates]
    key = encode_key(matrices, strains)
    nonce_hex, ct_hex, tag_hex = data["transmission"]
    nonce = bytes.fromhex(nonce_hex)
    ct = bytes.fromhex(ct_hex)
    expected_tag = hmac.digest(key, b"verify\x00" + nonce + ct, "sha256").hex()
    print(f"\nComputed tag: {expected_tag}")
    print(f"Expected tag: {tag_hex}")
    assert expected_tag == tag_hex, "HMAC TAG MISMATCH!"
    stream = hashlib.shake_256(b"radio\x00" + key + nonce).digest(len(ct))
    flag = bytes(a ^ b for a, b in zip(ct, stream))
    print("\n=== DECRYPTED FLAG ===")
    print(flag.decode())

if __name__ == "__main__":
    main()
