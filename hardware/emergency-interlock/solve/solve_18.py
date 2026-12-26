import json
import os
import random
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_18.json")) as f:
    p18 = json.load(f)

data = p18["evidence"][0]["json"]
print("Keys:", list(data.keys()))
P = data["modulus"]
K = data["order"]
traces = data["traces"]
print(f"P={P}, K={K}, traces={len(traces)}, trace_len={len(traces[0])}")

def solve_mod(A, b, mod):
    n = len(b)
    M = [list(A[i]) + [b[i] % mod] for i in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % mod != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, mod)
        rc = M[col]
        for j in range(col, n + 1):
            rc[j] = (rc[j] * inv) % mod
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                rr = M[r]
                for j in range(col, n + 1):
                    rr[j] = (rr[j] - f * rc[j]) % mod
    return [M[i][n] for i in range(n)]

# Newest-first coefficients: s[t] = sum_{j=0..K-1} c[j] * s[t - 1 - j] mod P
# So for t = K, row is [s[K-1], s[K-2], ..., s[0]], rhs = s[K]
A_all = [list(reversed(tr[:K])) for tr in traces]
b_all = [tr[K] for tr in traces]

random.seed(1)
found = None
for it in range(500):
    idxs = random.sample(range(len(traces)), K)
    c = solve_mod([A_all[i] for i in idxs], [b_all[i] for i in idxs], P)
    if c is None:
        continue
    # Verify every trace has exactly 1 mismatch in indices K..len(tr)-1
    ok = True
    for tr in traces:
        seq = list(tr[:K])
        for step in range(len(tr) - K):
            nxt = sum(c[j] * seq[-1 - j] for j in range(K)) % P
            seq.append(nxt)
        mismatches = sum(1 for a, b in zip(seq[K:], tr[K:]) if a != b)
        if mismatches != 1:
            ok = False
            break
    if ok:
        found = c
        print(f"Found at iter {it}: c={c}")
        break

assert found is not None

# Forecast
new_seed = data["terminal_seed"]
n_fore = data["forecast_count"]
print("Seed:", new_seed, "n_fore:", n_fore)

seq = list(new_seed)
for _ in range(n_fore):
    nxt = sum(found[j] * seq[-1 - j] for j in range(K)) % P
    seq.append(nxt)
forecast = seq[K:]
assert len(forecast) == 32

ans = ",".join(str(x) for x in found) + "|" + ",".join(str(x) for x in forecast)
print("Page 18 answer:", ans)
p19_str = decrypt_page(notes, 19, ans)
with open(os.path.join(PAGES_DIR, "page_19.json"), "w") as f:
    f.write(p19_str)
print("\n=== PAGE 19 ===")
print(p19_str[:4000])
