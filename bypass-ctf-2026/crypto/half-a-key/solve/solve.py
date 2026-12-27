#!/usr/bin/env python3
"""Half a key (Bypass CTF 2026, 150 pts) — Coppersmith partial-prime RSA-1024 + AES-128-CTR."""
import json
import os
from Crypto.Cipher import AES
from Crypto.Util import Counter
from sympy import Poly, ZZ, symbols
import mpmath

mpmath.mp.dps = 1400


def lll_mp(basis, delta=mpmath.mpf("0.99")):
    """High-precision LLL via mpmath (handles 4096-bit Coppersmith lattices cleanly)."""
    B = [list(map(int, row)) for row in basis]
    n, m = len(B), len(B[0])

    def gs():
        Bstar = [[mpmath.mpf(0)] * m for _ in range(n)]
        mu = [[mpmath.mpf(0)] * n for _ in range(n)]
        norms = [mpmath.mpf(0)] * n
        for i in range(n):
            v = [mpmath.mpf(x) for x in B[i]]
            for j in range(i):
                if norms[j] != 0:
                    mu[i][j] = sum(B[i][k] * Bstar[j][k] for k in range(m)) / norms[j]
                    for k in range(m):
                        v[k] -= mu[i][j] * Bstar[j][k]
            Bstar[i] = v
            norms[i] = sum(x * x for x in v)
        return Bstar, mu, norms

    Bstar, mu, norms = gs()
    k = 1
    while k < n:
        for j in range(k - 1, -1, -1):
            if abs(mu[k][j]) > mpmath.mpf("0.5"):
                q = int(mpmath.nint(mu[k][j]))
                if q != 0:
                    B[k] = [B[k][i] - q * B[j][i] for i in range(m)]
                    Bstar, mu, norms = gs()
        if norms[k] >= (delta - mu[k][k - 1] ** 2) * norms[k - 1]:
            k += 1
        else:
            B[k], B[k - 1] = B[k - 1], B[k]
            Bstar, mu, norms = gs()
            k = max(k - 1, 1)
    return B


def find_integer_roots_mp(coeffs_desc):
    """Find integer roots of a polynomial using mpmath.polyroots (never factors huge constant terms)."""
    with mpmath.workdps(300):
        roots = mpmath.polyroots([mpmath.mpf(c) for c in coeffs_desc], maxsteps=200, extraprec=200)
        out = []
        for r in roots:
            if abs(r.imag) < mpmath.mpf("1e-20"):
                cand = int(mpmath.nint(r.real))
                val = 0
                for c in coeffs_desc:
                    val = val * cand + c
                if val == 0:
                    out.append(cand)
        return out


def coppersmith_low_bits(N, p_high, unknown_bits, m=4, t=4):
    X = 1 << unknown_bits
    x = symbols("x")
    f = Poly(x + p_high, x, domain=ZZ)
    dim = m + t
    basis = [Poly((N ** (m - k)) * (f ** k), x, domain=ZZ) for k in range(m)]
    basis += [Poly((f ** m) * (x ** i), x, domain=ZZ) for i in range(t)]

    rows = []
    for poly in basis:
        coeffs = poly.all_coeffs()[::-1]
        rows.append([int(coeffs[j]) * (X ** j) if j < len(coeffs) else 0 for j in range(dim)])

    red = lll_mp(rows)
    for row in red:
        coeffs = [row[j] // (X ** j) for j in range(dim)]
        while len(coeffs) > 1 and coeffs[-1] == 0:
            coeffs.pop()
        if len(coeffs) <= 1:
            continue
        for r_val in find_integer_roots_mp(coeffs[::-1]):
            p = p_high + r_val
            if p > 1 and N % p == 0:
                return p
    raise RuntimeError("Coppersmith did not find factor p")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    data = json.load(open(os.path.join(here, "..", "challenge", "leak.json")))
    N = data["N"]
    p_high = data["p_high_bits_known"]
    unknown_bits = data["unknown_bits"]
    fc = bytes.fromhex(data["flag_ciphertext"])

    p = coppersmith_low_bits(N, p_high, unknown_bits, m=4, t=4)
    q = N // p
    assert p * q == N
    print(f"p = {p}")
    print(f"q = {q}")

    key = p.to_bytes(64, "big")[:16]
    ctr = Counter.new(128, initial_value=0)
    pt = AES.new(key, AES.MODE_CTR, counter=ctr).decrypt(fc)
    print("Flag:", pt.decode("ascii"))


if __name__ == "__main__":
    main()
