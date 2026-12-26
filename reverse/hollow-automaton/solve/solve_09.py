import json, sys, base64, struct, zlib, hashlib, random
from collections import Counter, defaultdict
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(9)

# --- Record 0: Textile Codec ---
def inv_bwt_all_rows(last_col):
    # Standard inverse BWT: returns the cyclic permutation next_idx; each primary row r reconstructs a string
    n = len(last_col)
    # LF mapping: stable sort of last_col
    order = sorted(range(n), key=lambda i: (last_col[i], i))
    # T[i] = order[i] maps first-col position i to last-col position
    # Wait: for row r in sorted rotation matrix:
    # row r starts with F[r], ends with L[r].
    # The rotation shifted left by 1 has L[r] moved to end -> wait:
    # In standard BWT:
    # sorted rotations M[0..n-1]. F[i] = M[i][0], L[i] = M[i][n-1].
    # If M[i] = s_0 s_1 ... s_{n-1}, then M[order[i]] = s_{n-1} s_0 ... s_{n-2} (wait no: F[i] == L[order[i]]).
    # Actually: if order[j] = i, then L[i] is the j-th char in F.
    # Walking forward: start at row r; emit F[r], then next row is where F[r] appears in L? No:
    # M[r][0] = F[r]. Rotating left puts M[r][1] at position 0.
    # Conversely, M[order[r]] ends with L[order[r]] = F[r], so rotating M[order[r]] left gives M[r]?!
    # Wait: if M[i] ends with c = L[i], rotating RIGHT by 1 gives c + M[i][:-1], which is row rank_in_F(i) = LF[i]!
    # So LF[i] is the row BEFORE i (shifted right by 1), meaning walking forward = inverse of LF = order!
    # Wait: let's verify with a quick test!
    # Suppose s = "banana". Rotations sorted:
    # 0: abanan (L=n)
    # 1: anaban (L=n)
    # 2: ananab (L=b)
    # 3: banana (L=a) <- primary row r=3
    # 4: nabana (L=a)
    # 5: nanaba (L=a)
    # L = [n, n, b, a, a, a]
    # order (indices sorted by (L[i], i)): [3, 4, 5, 2, 0, 1]
    # Start at cur = order[3] = 2 -> L[2]='b', next cur = order[2] = 5 -> L[5]='a', order[5]=1 -> 'n', order[1]=4 -> 'a', order[4]=0 -> 'n', order[0]=3 -> 'a' => "banana"!
    # YES! Walking `cur = order[cur]; emit L[cur]` n times from cur=r reconstructs row r!
    # Wait: let's check starting at cur=r: first char emitted is L[order[r]] = F[r] = M[r][0]!
    # Wait: what if `order` has multiple cycles (not a single n-cycle)? A valid BWT of a primitive string (non-periodic) has a single cycle, or for periodic strings? Even easier: just walk `cur = order[cur]` n times from each r in 0..n-1 and check `cur == r`!
    res = []
    for r in range(n):
        cur = r
        out = bytearray(n)
        for k in range(n):
            cur = order[cur]
            out[k] = last_col[cur]
        if cur == r:
            res.append((r, bytes(out)))
    return res

def solve_rec0(data):
    by_name = {f["name"]: f for f in data}
    card = by_name["archive-card.json"]["json"]
    cal = by_name["codec-calibration.json"]["json"]

    # Recover initial MTF table
    N_chars = len(cal["possible_characters"])
    mtf_init = [None] * N_chars
    for w in cal["witnesses"]:
        idx = w["index"]
        c = Counter(w["observations"])
        val, cnt = c.most_common(1)[0]
        assert cnt >= 3, (idx, c)
        mtf_init[idx] = val
    assert sorted(mtf_init) == sorted(cal["possible_characters"])

    def decode_weave(raw):
        if len(raw) < 7:
            return None
        crc, uncomp_len, prev_low = struct.unpack(">IHB", raw[:7])
        stream = raw[7:]
        if len(stream) % 2 != 0:
            return None
        # RLE decode
        mtf_indices = []
        for i in range(0, len(stream), 2):
            cnt, idx = stream[i], stream[i+1]
            if cnt == 0 or idx >= N_chars:
                return None
            mtf_indices.extend([idx] * cnt)
        if len(mtf_indices) != uncomp_len:
            return None
        # MTF decode
        tbl = list(mtf_init)
        bwt = bytearray()
        for idx in mtf_indices:
            ch = tbl.pop(idx)
            tbl.insert(0, ch)
            bwt.append(ch)
        # Inverse BWT for all primary rows
        matches = []
        for r, pt in inv_bwt_all_rows(bwt):
            if (zlib.crc32(pt) & 0xffffffff) == crc:
                # check format DD|<66 chars>
                try:
                    s = pt.decode("ascii")
                except UnicodeDecodeError:
                    continue
                if len(s) == 69 and s[2] == "|" and s[:2].isdigit():
                    matches.append((int(s[:2]), s[3:], crc, prev_low))
        return matches

    by_chunk = defaultdict(list)
    for f in data:
        if f["name"].startswith("weaves/"):
            raw = base64.b64decode(f["base64"])
            ms = decode_weave(raw)
            if ms:
                for m in ms:
                    if m not in by_chunk[m[0]]:
                        by_chunk[m[0]].append(m)

    parts = card["parts"]
    print("Rec0 valid candidates per chunk:", [(i, len(by_chunk[i])) for i in range(parts)])

    # Chain chunks 0..parts-1:
    # prev_low for chunk i == (crc of chunk i-1) & 0xff (and chunk parts-1 has crc == terminal_crc32)
    term_crc = card["terminal_crc32"]
    target_sha = card["archive_sha256"]

    sols = []
    chosen = [None] * parts
    def dfs(idx, prev_crc_low):
        if idx == parts:
            msg = "".join(chosen)
            if hashlib.sha256(msg.encode("ascii")).hexdigest() == target_sha:
                sols.append(msg)
            return
        for cidx, text, crc, pl in by_chunk[idx]:
            if idx > 0 and pl != prev_crc_low:
                continue
            if idx == parts - 1 and crc != term_crc:
                continue
            chosen[idx] = text
            dfs(idx + 1, crc & 0xff)

    dfs(0, None)
    print("Rec0 archive solutions:", len(sols))
    assert len(sols) == 1
    print("Rec0 ans head:", sols[0][:100], "len:", len(sols[0]))
    return sols[0]

# --- Record 1: Projection Calc ---
def solve_rec1(data):
    j = data[0]["json"]
    W, H = j["width"], j["height"]
    N = W * H
    max_c = j["max_cell"]
    faults = j["faults"]
    ms = j["measurements"]

    # Build exact equations from row and column totals
    eq_A = []
    eq_b = []
    for r in range(H):
        row = [0]*N
        for c in range(W):
            row[r*W + c] = 1
        eq_A.append(row)
        eq_b.append(j["row_totals"][r])
    for c in range(W - 1): # W-1 col equations are independent of row totals
        row = [0]*N
        for r in range(H):
            row[r*W + c] = 1
        eq_A.append(row)
        eq_b.append(j["column_totals"][c])

    M_A = np.array([m["mask"] for m in ms], dtype=np.float64)
    M_b = np.array([m["reading"] for m in ms], dtype=np.float64)
    base_A = np.array(eq_A, dtype=np.float64)
    base_b = np.array(eq_b, dtype=np.float64)
    need = N - len(eq_A)

    rng = random.Random(42)
    found = None
    for trial in range(20000):
        idxs = rng.sample(range(len(ms)), need)
        A = np.vstack([base_A, M_A[idxs]])
        b = np.concatenate([base_b, M_b[idxs]])
        try:
            x = np.linalg.solve(A, b)
        except np.linalg.LinAlgError:
            continue
        xr = np.rint(x).astype(int)
        if np.all((xr >= 0) & (xr <= max_c)):
            # Verify all row and col totals
            grid = xr.reshape((H, W))
            if list(grid.sum(axis=1)) != j["row_totals"]:
                continue
            if list(grid.sum(axis=0)) != j["column_totals"]:
                continue
            pred = M_A @ xr
            bad = [ms[i]["id"] for i in range(len(ms)) if abs(pred[i] - M_b[i]) > 1e-6]
            if len(bad) == faults:
                found = (xr, sorted(bad), trial)
                break
    assert found is not None
    xr, bad, trial = found
    print(f"Rec1 found at trial {trial}: bad={bad}")
    ans = "".join(map(str, xr)) + "|" + ",".join(bad)
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(9, [a0, a1])
