import json, sys, zlib, random
from collections import Counter
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(23)

# --- Record 0: Scarred Inscription ---
def edit_dist(a, b):
    la, lb = len(a), len(b)
    dp = list(range(lb + 1))
    for i in range(1, la + 1):
        ndp = [i] + [0] * lb
        ai = a[i - 1]
        for j in range(1, lb + 1):
            cost = 0 if ai == b[j - 1] else 1
            ndp[j] = min(dp[j] + 1, ndp[j - 1] + 1, dp[j - 1] + cost)
        dp = ndp
    return dp[lb]

def align_copy(copy, cand):
    # copy has len L+1 (1 ins) or L-1 (1 del) relative to cand of len L
    L = len(cand)
    if len(copy) == L + 1:
        # Try deleting each position p in 0..L
        best = None
        for p in range(L + 1):
            s = copy[:p] + copy[p+1:]
            d = sum(1 for a, b in zip(s, cand) if a != b)
            if best is None or d < best[0]:
                best = (d, s)
        return best[1]
    elif len(copy) == L - 1:
        # Try inserting cand[p] at each position p in 0..L-1 (use None as wildcard for voting)
        best = None
        for p in range(L):
            # copy[:p] aligns to cand[:p], copy[p:] aligns to cand[p+1:]
            d = sum(1 for a, b in zip(copy[:p], cand[:p]) if a != b) + \
                sum(1 for a, b in zip(copy[p:], cand[p+1:]) if a != b)
            if best is None or d < best[0]:
                best = (d, list(copy[:p]) + [None] + list(copy[p:]))
        return best[1]
    else:
        raise ValueError(f"Unexpected len {len(copy)} vs {L}")

def reconstruct_record(copies, L, target_crc, alphabet):
    # Initial guess: first half from left, second half from right
    cand = []
    for i in range(L):
        if i < L // 2:
            c = Counter(s[i] for s in copies)
        else:
            c = Counter(s[len(s) - L + i] for s in copies)
        cand.append(c.most_common(1)[0][0])
    cand = "".join(cand)

    for _ in range(10):
        aligned = [align_copy(s, cand) for s in copies]
        ncand = []
        for i in range(L):
            c = Counter(a[i] for a in aligned if a[i] is not None)
            ncand.append(c.most_common(1)[0][0])
        ncand = "".join(ncand)
        if ncand == cand:
            break
        cand = ncand

    def check(s):
        if (zlib.crc32(s.encode("ascii")) & 0xffffffff) != target_crc:
            return False
        return all(edit_dist(s, c) <= 2 for c in copies)

    if check(cand):
        return cand
    # Fallback: try 1-char substitutions
    for i in range(L):
        for ch in alphabet:
            s = cand[:i] + ch + cand[i+1:]
            if check(s):
                return s
    raise ValueError(f"Failed to reconstruct cand={cand}")

def solve_rec0(data):
    j = data[0]["json"]
    L = j["original_length"]
    alpha = j["alphabet"]
    recs_sorted = sorted(j["records"], key=lambda r: r["index"])
    out = []
    for r in recs_sorted:
        s = reconstruct_record(r["copies"], L, r["crc32"], alpha)
        out.append(s)
    ans = "".join(out)
    print("Rec0 ans head:", ans[:100], "len:", len(ans))
    return ans

# --- Record 1: Binary Lattice ---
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
    traces = j["traces"]
    max_f = j["max_faults_per_output_bit"]
    # Augment each input x with constant bit 1 at bit position W
    xs_aug = [(x | (1 << W)) for x, y in traces]
    ys = [y for x, y in traces]
    N = len(traces)

    rng = random.Random(42)
    A_rows = []
    b_vec = 0
    for out_bit in range(W):
        ybits = [(y >> out_bit) & 1 for y in ys]
        found = None
        for _ in range(5000):
            idxs = rng.sample(range(N), W + 1)
            sol = gf2_solve_square([xs_aug[i] for i in idxs], [ybits[i] for i in idxs], W + 1)
            if sol is None:
                continue
            mism = 0
            for i in range(N):
                pred = (xs_aug[i] & sol).bit_count() & 1
                if pred != ybits[i]:
                    mism += 1
                    if mism > max_f:
                        break
            if mism <= max_f:
                found = sol
                break
        assert found is not None, f"Failed for out_bit {out_bit}"
        A_rows.append(found & ((1 << W) - 1))
        if (found >> W) & 1:
            b_vec |= (1 << out_bit)

    # Invert A over GF(2): solve A x = y ^ b for each capture y
    # Precompute A_inv rows
    A_inv_rows = [0] * W
    for col in range(W):
        # solve A x = e_col -> gives column col of A_inv
        rhs = [1 if r == col else 0 for r in range(W)]
        x = gf2_solve_square(A_rows, rhs, W)
        assert x is not None
        for r in range(W):
            if (x >> r) & 1:
                A_inv_rows[r] |= (1 << col)

    out_hex = []
    for y in j["capture"]:
        yb = y ^ b_vec
        x = 0
        for r in range(W):
            if (A_inv_rows[r] & yb).bit_count() & 1:
                x |= (1 << r)
        # Verify forward
        chk = b_vec
        for r in range(W):
            if (A_rows[r] & x).bit_count() & 1:
                chk ^= (1 << r)
        assert chk == y
        out_hex.append(f"{x:05x}")
    ans = ",".join(out_hex)
    print("Rec1 ans head:", ans[:100], "...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(23, [a0, a1])
