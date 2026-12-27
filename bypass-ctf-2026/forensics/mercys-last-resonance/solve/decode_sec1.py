import os
import numpy as np
import wave, zlib

P = 257

def modinv(a):
    return pow(int(a) % P, P - 2, P)

def poly_trim(a):
    a = [x % P for x in a]
    while len(a) > 1 and a[-1] == 0:
        a.pop()
    return a

def poly_divmod(num, den):
    num = [x % P for x in num]
    den = poly_trim(den)
    if den == [0]:
        raise ZeroDivisionError
    while len(num) > 1 and num[-1] == 0:
        num.pop()
    if len(num) < len(den):
        return [0], num
    inv_lead = modinv(den[-1])
    q = [0] * (len(num) - len(den) + 1)
    r = list(num)
    for i in range(len(num) - len(den), -1, -1):
        coef = (r[i + len(den) - 1] * inv_lead) % P
        q[i] = coef
        if coef:
            for j, dj in enumerate(den):
                r[i + j] = (r[i + j] - coef * dj) % P
    return poly_trim(q), poly_trim(r)

def poly_eval(poly, x):
    acc = 0
    for c in reversed(poly):
        acc = (acc * x + c) % P
    return acc

def nullspace_vector(mat):
    # mat is m x n over GF(P), m < n
    m = len(mat)
    n = len(mat[0])
    A = [list(row) for row in mat]
    pivots = []
    r = 0
    for c in range(n):
        if r >= m:
            break
        piv = None
        for i in range(r, m):
            if A[i][c] != 0:
                piv = i
                break
        if piv is None:
            continue
        A[r], A[piv] = A[piv], A[r]
        inv = modinv(A[r][c])
        row_r = A[r]
        for j in range(c, n):
            row_r[j] = (row_r[j] * inv) % P
        for i in range(m):
            if i != r and A[i][c] != 0:
                f = A[i][c]
                row_i = A[i]
                for j in range(c, n):
                    row_i[j] = (row_i[j] - f * row_r[j]) % P
        pivots.append(c)
        r += 1
    pivot_set = set(pivots)
    free_cols = [c for c in range(n) if c not in pivot_set]
    assert free_cols, "No free column!"
    fc = free_cols[-1]
    vec = [0] * n
    vec[fc] = 1
    for idx, pc in enumerate(pivots):
        vec[pc] = (-A[idx][fc]) % P
    return vec

# Precompute powers of x=1..32 up to deg 27
XS = list(range(1, 33))
XPOW = [[pow(x, d, P) for d in range(28)] for x in XS]

def bw_decode(ys):
    # Q(x) of deg <= 27 (28 coeffs: 0..27), E(x) of deg <= 4 (5 coeffs: 0..4)
    # Q(x_i) - y_i * E(x_i) = 0
    mat = []
    for i, y in enumerate(ys):
        y = int(y)
        xp = XPOW[i]
        row = xp[:28] + [(-y * xp[j]) % P for j in range(5)]
        mat.append(row)
    vec = nullspace_vector(mat)
    Q = vec[:28]
    E = vec[28:]
    poly, rem = poly_divmod(Q, E)
    assert rem == [0], f"Nonzero remainder: {rem}"
    assert len(poly) <= 24, f"Degree too high: {len(poly)-1}"
    coeffs = poly + [0] * (24 - len(poly))
    errs = sum(1 for x, y in zip(XS, ys) if poly_eval(coeffs, x) != int(y))
    assert errs <= 4, f"Too many errors: {errs}"
    return coeffs, errs

def main():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Mercys_Last_Resonance.wav")
    with wave.open(path, 'rb') as w:
        raw = w.readframes(w.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2).astype(np.float64)
    z = samples[:3292800, 0] + 1j * samples[:3292800, 1]

    N = 96
    fs = 24000.0
    n = np.arange(N, dtype=np.float64)
    templates = np.zeros((257, N), dtype=np.complex128)
    for sym in range(257):
        a = sym // 17
        b = sym % 17
        phi = (2 * np.pi / fs) * ((700.0 + 320.0 * a) * n + (250.0 * b / N) * (n * (n - 1) / 2.0))
        templates[sym] = np.exp(-1j * phi)

    pages_z = z.reshape(980, 35, 96)
    pilot_tmpl = templates[256]
    corr_pos = np.abs(pages_z[:, 0, :] @ pilot_tmpl)
    corr_neg = np.abs(np.conj(pages_z[:, 0, :]) @ pilot_tmpl)
    inverted = corr_neg > corr_pos
    pages_oriented = np.where(inverted[:, None, None], np.conj(pages_z), pages_z)

    scores = np.abs(np.einsum('psn,kn->psk', pages_oriented, templates))
    syms = np.argmax(scores, axis=2)

    pages_out = {}
    err_hist = {}
    for p in range(980):
        idx = int(syms[p, 1]) + 257 * int(syms[p, 2])
        ys = syms[p, 3:]
        coeffs, errs = bw_decode(ys)
        assert all(0 <= c < 256 for c in coeffs), f"Page {idx} coeff >= 256: {coeffs}"
        pages_out[idx] = bytes(coeffs)
        err_hist[errs] = err_hist.get(errs, 0) + 1

    print("Error count histogram:", sorted(err_hist.items()))
    stream = b"".join(pages_out[i] for i in range(980))
    print("Total stream len:", len(stream), "Trimming to 23514")
    comp = stream[:23514]
    print("Trailing 6 bytes:", stream[23514:])
    decomp = zlib.decompress(comp)
    print("Decompressed len:", len(decomp))
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sec1_payload.bin")
    with open(out_path, 'wb') as f:
        f.write(decomp)
    print("First 1000 bytes:")
    print(decomp[:1000])

if __name__ == '__main__':
    main()
