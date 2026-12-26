import json
import os
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_02.json")) as f:
    p2 = json.load(f)

data = p2["evidence"][0]["json"]
N = data["size"]
quads = data["quadrants"]  # TL, TR, BL, BR
diags = data["diagonals"]  # main (r==c), anti (r+c==N-1)

def gen_patterns_fixed(runs, length):
    # Generate all bitmasks of length `length` matching `runs`
    # Bit c represents cell c (0..length-1)
    k = len(runs)
    # suffix_min[i] = min cells needed for runs[i:]
    suffix_min = [0] * (k + 1)
    for i in range(k - 1, -1, -1):
        suffix_min[i] = runs[i] + (1 + suffix_min[i + 1] if i + 1 < k else 0)
    res = []
    def rec(idx, pos, mask):
        if idx == k:
            res.append(mask)
            return
        rlen = runs[idx]
        max_start = length - suffix_min[idx]
        run_bits = ((1 << rlen) - 1)
        for st in range(pos, max_start + 1):
            rec(idx + 1, st + rlen + 1, mask | (run_bits << st))
    rec(0, 0, 0)
    return res

def gen_line_candidates(line_spec):
    runs = line_spec["runs"]
    total = line_spec["total"]
    null_idxs = [i for i, x in enumerate(runs) if x is None]
    known_sum = sum(x for x in runs if x is not None)
    rem = total - known_sum
    if len(null_idxs) == 0:
        assert rem == 0
        return gen_patterns_fixed(runs, N)
    elif len(null_idxs) == 1:
        r = list(runs)
        r[null_idxs[0]] = rem
        return gen_patterns_fixed(r, N)
    elif len(null_idxs) == 2:
        i0, i1 = null_idxs
        pats = []
        for a in range(1, rem):
            b = rem - a
            r = list(runs)
            r[i0] = a
            r[i1] = b
            # Quick feasibility check: sum(r) + len(r) - 1 <= N
            if total + len(r) - 1 <= N:
                pats.extend(gen_patterns_fixed(r, N))
        return sorted(set(pats))
    else:
        raise ValueError(f"Unexpected nulls: {len(null_idxs)}")

row_cands = [gen_line_candidates(r) for r in data["rows"]]
col_cands = [gen_line_candidates(c) for c in data["columns"]]
print("Initial row cand counts:", [len(x) for x in row_cands])
print("Initial col cand counts:", [len(x) for x in col_cands])

ALL_MASK = (1 << N) - 1
HALF_LO = (1 << (N // 2)) - 1
HALF_HI = ALL_MASK ^ HALF_LO

def propagate(rc, cc):
    rc = [list(x) for x in rc]
    cc = [list(x) for x in cc]
    # Maintain row_ones[r], row_zeros[r]
    changed = True
    while changed:
        changed = False
        # Compute forced bits per row
        r_one = [0] * N
        r_zero = [0] * N
        for r in range(N):
            cands = rc[r]
            if not cands:
                return None
            o = ALL_MASK
            z = ALL_MASK
            for p in cands:
                o &= p
                z &= (~p & ALL_MASK)
            r_one[r] = o
            r_zero[r] = z

        # Filter columns using row forced bits
        for c in range(N):
            bit = 1 << c
            req1 = 0
            req0 = 0
            for r in range(N):
                if r_one[r] & bit:
                    req1 |= (1 << r)
                if r_zero[r] & bit:
                    req0 |= (1 << r)
            if req1 & req0:
                return None
            cands = cc[c]
            ncands = [p for p in cands if (p & req1) == req1 and (p & req0) == 0]
            if len(ncands) != len(cands):
                if not ncands:
                    return None
                cc[c] = ncands
                changed = True

        # Compute forced bits per col
        c_one = [0] * N
        c_zero = [0] * N
        for c in range(N):
            cands = cc[c]
            if not cands:
                return None
            o = ALL_MASK
            z = ALL_MASK
            for p in cands:
                o &= p
                z &= (~p & ALL_MASK)
            c_one[c] = o
            c_zero[c] = z

        # Filter rows using col forced bits
        for r in range(N):
            bit = 1 << r
            req1 = 0
            req0 = 0
            for c in range(N):
                if c_one[c] & bit:
                    req1 |= (1 << c)
                if c_zero[c] & bit:
                    req0 |= (1 << c)
            if req1 & req0:
                return None
            cands = rc[r]
            ncands = [p for p in cands if (p & req1) == req1 and (p & req0) == 0]
            if len(ncands) != len(cands):
                if not ncands:
                    return None
                rc[r] = ncands
                changed = True

        # Check quadrant & diagonal feasibility bounds
        # TL: r in 0..11, c in 0..11 (HALF_LO)
        # TR: r in 0..11, c in 12..23 (HALF_HI)
        # BL: r in 12..23, c in 0..11 (HALF_LO)
        # BR: r in 12..23, c in 12..23 (HALF_HI)
        for qi, (r0, r1, cmask) in enumerate([
            (0, N // 2, HALF_LO),
            (0, N // 2, HALF_HI),
            (N // 2, N, HALF_LO),
            (N // 2, N, HALF_HI),
        ]):
            lo = sum(min((p & cmask).bit_count() for p in rc[r]) for r in range(r0, r1))
            hi = sum(max((p & cmask).bit_count() for p in rc[r]) for r in range(r0, r1))
            if not (lo <= quads[qi] <= hi):
                return None
            # Also prune single-row candidates that exceed remaining slack
            for r in range(r0, r1):
                r_lo = min((p & cmask).bit_count() for p in rc[r])
                r_hi = max((p & cmask).bit_count() for p in rc[r])
                other_lo = lo - r_lo
                other_hi = hi - r_hi
                nc = [p for p in rc[r] if other_lo + (p & cmask).bit_count() <= quads[qi] <= other_hi + (p & cmask).bit_count()]
                if len(nc) != len(rc[r]):
                    if not nc:
                        return None
                    rc[r] = nc
                    changed = True

        # Diagonals
        d_main_lo = sum(1 for r in range(N) if all((p >> r) & 1 for p in rc[r]))
        d_main_hi = sum(1 for r in range(N) if any((p >> r) & 1 for p in rc[r]))
        if not (d_main_lo <= diags[0] <= d_main_hi):
            return None
        d_anti_lo = sum(1 for r in range(N) if all((p >> (N - 1 - r)) & 1 for p in rc[r]))
        d_anti_hi = sum(1 for r in range(N) if any((p >> (N - 1 - r)) & 1 for p in rc[r]))
        if not (d_anti_lo <= diags[1] <= d_anti_hi):
            return None
        if d_main_lo == diags[0] and d_main_hi > diags[0]:
            for r in range(N):
                if not all((p >> r) & 1 for p in rc[r]):
                    nc = [p for p in rc[r] if not ((p >> r) & 1)]
                    if len(nc) != len(rc[r]):
                        rc[r] = nc
                        changed = True
        elif d_main_hi == diags[0] and d_main_lo < diags[0]:
            for r in range(N):
                if any((p >> r) & 1 for p in rc[r]) and not all((p >> r) & 1 for p in rc[r]):
                    nc = [p for p in rc[r] if ((p >> r) & 1)]
                    if len(nc) != len(rc[r]):
                        rc[r] = nc
                        changed = True
        if d_anti_lo == diags[1] and d_anti_hi > diags[1]:
            for r in range(N):
                if not all((p >> (N - 1 - r)) & 1 for p in rc[r]):
                    nc = [p for p in rc[r] if not ((p >> (N - 1 - r)) & 1)]
                    if len(nc) != len(rc[r]):
                        rc[r] = nc
                        changed = True
        elif d_anti_hi == diags[1] and d_anti_lo < diags[1]:
            for r in range(N):
                if any((p >> (N - 1 - r)) & 1 for p in rc[r]) and not all((p >> (N - 1 - r)) & 1 for p in rc[r]):
                    nc = [p for p in rc[r] if ((p >> (N - 1 - r)) & 1)]
                    if len(nc) != len(rc[r]):
                        rc[r] = nc
                        changed = True

    return rc, cc

sols = []
def solve(rc, cc):
    res = propagate(rc, cc)
    if res is None:
        return
    rc, cc = res
    # Find line with smallest count > 1
    best = None
    for r in range(N):
        if len(rc[r]) > 1:
            if best is None or len(rc[r]) < best[0]:
                best = (len(rc[r]), "r", r)
    for c in range(N):
        if len(cc[c]) > 1:
            if best is None or len(cc[c]) < best[0]:
                best = (len(cc[c]), "c", c)
    if best is None:
        # Solved! Verify everything
        rows_pat = [rc[r][0] for r in range(N)]
        q_chk = [
            sum((rows_pat[r] & HALF_LO).bit_count() for r in range(0, N // 2)),
            sum((rows_pat[r] & HALF_HI).bit_count() for r in range(0, N // 2)),
            sum((rows_pat[r] & HALF_LO).bit_count() for r in range(N // 2, N)),
            sum((rows_pat[r] & HALF_HI).bit_count() for r in range(N // 2, N)),
        ]
        d_chk = [
            sum((rows_pat[r] >> r) & 1 for r in range(N)),
            sum((rows_pat[r] >> (N - 1 - r)) & 1 for r in range(N)),
        ]
        if q_chk == quads and d_chk == diags:
            sols.append(rows_pat)
        return
    _, kind, idx = best
    if kind == "r":
        for p in rc[idx]:
            nrc = list(rc)
            nrc[idx] = [p]
            solve(nrc, cc)
    else:
        for p in cc[idx]:
            ncc = list(cc)
            ncc[idx] = [p]
            solve(rc, ncc)

res0 = propagate(row_cands, col_cands)
print("After initial propagation:")
print("  rows:", [len(x) for x in res0[0]])
print("  cols:", [len(x) for x in res0[1]])

solve(res0[0], res0[1])
print("Total solutions:", len(sols))
assert len(sols) == 1
board = sols[0]
ans = "".join(str((board[r] >> c) & 1) for r in range(N) for c in range(N))
assert len(ans) == 576
print("Page 2 answer:", ans[:100] + "...")
p3_str = decrypt_page(notebook, pages, 3, ans)
with open(os.path.join(PAGES_DIR, "page_03.json"), "w") as f:
    f.write(p3_str)
print("\n=== PAGE 3 ===")
print(p3_str[:4000])
