import os
import json
import math
from math import gcd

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

def rref_mod(mat, p):
    M = [[x % p for x in row] for row in mat]
    nrows, ncols = len(M), len(M[0])
    pivots = []
    r = 0
    for c in range(ncols):
        piv = None
        for i in range(r, nrows):
            if M[i][c] != 0:
                piv = i
                break
        if piv is None:
            continue
        M[r], M[piv] = M[piv], M[r]
        inv = pow(M[r][c], -1, p)
        M[r] = [(x * inv) % p for x in M[r]]
        for i in range(nrows):
            if i != r and M[i][c] != 0:
                f = M[i][c]
                row_r = M[r]
                row_i = M[i]
                M[i] = [(row_i[j] - f * row_r[j]) % p for j in range(ncols)]
        pivots.append(c)
        r += 1
    return M, pivots

def left_nullspace_mod(mat, p):
    # mat is m x n, want basis of {w : w @ mat = 0 mod p} = right nullspace of mat^T
    nrows, ncols = len(mat), len(mat[0])
    mt = [[mat[r][c] % p for r in range(nrows)] for c in range(ncols)]
    R, pivs = rref_mod(mt, p)
    piv_set = set(pivs)
    free = [c for c in range(nrows) if c not in piv_set]
    W = []
    for f in free:
        vec = [0] * nrows
        vec[f] = 1
        for row_idx, pcol in enumerate(pivs):
            vec[pcol] = (-R[row_idx][f]) % p
        W.append(vec)
    return W

def build_basis(num_caps=12, out_path=None):
    with open(f"{BASE_DIR}/recovered_signal.json") as f:
        data = json.load(f)
    caps = data["captures"][:num_caps]
    M = 144
    qs = [cap[0] for cap in caps]
    Q_all = 1
    for q in qs:
        Q_all *= q

    # CRT idempotents
    idemp = []
    for q in qs:
        Qi = Q_all // q
        inv = pow(Qi, -1, q)
        idemp.append((Qi * inv) % Q_all)

    # Build G_i (144 x 56) for each capture i, and CRT them into G_crt (144 x 56)
    G_crt = [[0] * 56 for _ in range(M)]
    W_list = []
    for i, (q, rows) in enumerate(caps):
        row_map = {r[0]: r for r in rows}
        omitted = sorted(set(range(M)) - set(row_map.keys()))
        assert len(omitted) == 12
        # Build G_i (144 x 56)
        G_i = [[0] * 56 for _ in range(M)]
        for t in range(M):
            if t in row_map:
                _, g, a, b = row_map[t]
                inv_g = pow(g, -1, q)
                for c in range(38):
                    G_i[t][c] = (a[c] * inv_g) % q
                for c in range(6):
                    G_i[t][38 + c] = (b[c] * inv_g) % q
        for idx, t in enumerate(omitted):
            G_i[t][44 + idx] = 1

        # Also build W_i (88 x 144) for verification
        W_i = left_nullspace_mod(G_i, q)
        assert len(W_i) == 88, f"Expected 88, got {len(W_i)}"
        W_list.append((q, W_i))

        e = idemp[i]
        for t in range(M):
            for c in range(56):
                if G_i[t][c]:
                    G_crt[t][c] = (G_crt[t][c] + e * G_i[t][c]) % Q_all

    # Compute upper-triangular HNF of rows: [G_crt^T ; Q_all * I_144]
    # H[j] has pivot at column j, H[j][k] = 0 for k < j
    H = [[0] * M for _ in range(M)]
    for j in range(M):
        H[j][j] = Q_all

    # Insert the 56 columns of G_crt as row vectors
    for c in range(56):
        v = [G_crt[t][c] % Q_all for t in range(M)]
        for j in range(M):
            if v[j] == 0:
                continue
            hj = H[j][j]
            vj = v[j]
            g, a, b = egcd(hj, vj)
            u = hj // g
            w = vj // g
            # New H[j] = a * H[j] + b * v
            # New v    = -w * H[j] + u * v (so v[j] becomes 0)
            row_h = H[j]
            new_h = [0] * M
            new_v = [0] * M
            new_h[j] = g
            for k in range(j + 1, M):
                hk = row_h[k]
                vk = v[k]
                new_h[k] = (a * hk + b * vk) % Q_all
                new_v[k] = (-w * hk + u * vk) % Q_all
            H[j] = new_h
            v = new_v

    # Reduce off-diagonal entries of H modulo diagonal entries H[k][k] (symmetric mod or positive mod)
    for j in range(M - 1, -1, -1):
        for k in range(j + 1, M):
            dk = H[k][k]
            # Use centered reduction for smaller initial basis norms
            q_div = (H[j][k] + dk // 2) // dk
            if q_div != 0:
                row_k = H[k]
                row_j = H[j]
                for l in range(k, M):
                    row_j[l] -= q_div * row_k[l]

    # Verify determinant == Q_all^88
    det = 1
    for j in range(M):
        det *= H[j][j]
    assert det == Q_all ** 88, f"Det mismatch! log2(det)={det.bit_length()}, expected={(Q_all**88).bit_length()}"
    print(f"HNF built successfully! num_caps={num_caps}, Q bits={Q_all.bit_length()}, det == Q^88 verified!")

    # Verify every row of H satisfies W_i @ row == 0 mod q_i
    for idx, (q, W_i) in enumerate(W_list):
        for r_idx, row in enumerate(H):
            row_mod = [x % q for x in row]
            for w in W_i:
                s = sum(a * b for a, b in zip(w, row_mod)) % q
                assert s == 0, f"Failed check cap={idx}, row={r_idx}"
    print(f"All 144 basis rows verified orthogonal to W_i for all {num_caps} captures!")

    # Count diagonal entry sizes
    diag_bits = [H[j][j].bit_length() for j in range(M)]
    print(f"Diagonal bit lengths: min={min(diag_bits)}, max={max(diag_bits)}, count(==1)={sum(1 for j in range(M) if H[j][j]==1)}")

    if out_path:
        with open(out_path, "w") as f:
            f.write(f"{M} {M}\n")
            for row in H:
                f.write(" ".join(str(x) for x in row) + "\n")
        print(f"Wrote basis to {out_path}")

if __name__ == "__main__":
    build_basis(12, f"{BASE_DIR}/basis_12.txt")
