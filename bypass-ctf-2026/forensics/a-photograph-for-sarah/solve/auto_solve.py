import base64
import hashlib
import heapq
import io
import itertools
import json
import os
import random
import struct
import subprocess
import wave
import zlib
from collections import Counter, defaultdict, deque
from fractions import Fraction
from functools import lru_cache
import numpy as np
from PIL import Image
from scipy.optimize import milp, LinearConstraint, Bounds, linprog
from sarah_helper import load_meta, decrypt_page, PAGES_DIR, OUT_DIR

# --- Shared linear algebra helpers ---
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

def inv_matrix_mod(mat, mod):
    n = len(mat)
    M = [list(mat[i]) + [1 if i == j else 0 for j in range(n)] for i in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % mod != 0:
                piv = r
                break
        assert piv is not None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, mod)
        for j in range(2 * n):
            M[col][j] = (M[col][j] * inv) % mod
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                for j in range(2 * n):
                    M[r][j] = (M[r][j] - f * M[col][j]) % mod
    return [M[i][n:] for i in range(n)]

def solve_gf2_k(row_masks, rhs_bits, K):
    pivots = {}
    for m, b in zip(row_masks, rhs_bits):
        r = m | (b << K)
        while True:
            lhs = r & ((1 << K) - 1)
            if lhs == 0:
                if (r >> K) != 0:
                    return None
                break
            p = lhs.bit_length() - 1
            if p in pivots:
                r ^= pivots[p]
            else:
                pivots[p] = r
                break
    if len(pivots) < K:
        return None
    sol = 0
    for p in range(K):
        r = pivots[p]
        val = (r >> K) & 1
        val ^= ((r & ((1 << p) - 1)) & sol).bit_count() & 1
        if val:
            sol |= (1 << p)
    return sol

# --- Individual puzzle solvers ---

def solve_affine_ab(ev):
    cal = ev["calibration.json"]
    perm_counts = Counter()
    for pair in cal["feature_pairs"]:
        can, sb = pair["canonical"], pair["sensor_b"]
        if len(set(can)) == len(can) and set(can) == set(sb):
            perm_counts[tuple(can.index(v) for v in sb)] += 1
    perm = perm_counts.most_common(1)[0][0]
    q = cal["quantum"]
    gc = cal["gain_calibration"]
    gb = [(g, b) for g in cal["gain_options"] for b in range(cal["bias_bounds"][0], cal["bias_bounds"][1] + 1)
          if sum(1 for row in gc if ((g * row["level"] + b) // q) * q != row["reading"]) == cal["gain_faults"]]
    assert len(gb) == 1
    gain, bias = gb[0]

    rows_a = ev["instrument-a.json"]["rows"]
    bad_a_target = ev["instrument-a.json"]["bad_count"]
    rows_b = ev["instrument-b.json"]["rows"]
    bad_b_target = ev["instrument-b.json"]["bad_count"]
    inv_perm = [0] * 8
    for b_idx, can_idx in enumerate(perm):
        inv_perm[can_idx] = b_idx

    XA = np.array([[1] + r["features"] for r in rows_a], dtype=np.float64)
    XA_int = np.array([[1] + r["features"] for r in rows_a], dtype=np.int64)
    yA = np.array([r["reading"] for r in rows_a], dtype=np.int64)
    XB = np.array([[1] + [r["features"][inv_perm[c]] for c in range(8)] for r in rows_b], dtype=np.int64)
    yB = np.array([r["reading"] for r in rows_b], dtype=np.int64)

    random.seed(42)
    seen = set()
    found = None
    for _ in range(100000):
        idxs = random.sample(range(len(rows_a)), 9)
        try:
            sol = np.linalg.solve(XA[idxs], yA[idxs])
        except np.linalg.LinAlgError:
            continue
        c = np.rint(sol).astype(np.int64)
        if np.any(np.abs(sol - c) > 1e-4) or np.any(c < -27) or np.any(c > 27):
            continue
        ct = tuple(int(v) for v in c)
        if ct in seen:
            continue
        seen.add(ct)
        if int(np.sum((XA_int @ c) != yA)) == bad_a_target:
            if int(np.sum((((gain * (XB @ c) + bias) // q) * q) != yB)) == bad_b_target:
                found = c
                break
    assert found is not None
    rej_a = [r["id"] for r, p in zip(rows_a, XA_int @ found) if p != r["reading"]]
    rej_b = [r["id"] for r, p in zip(rows_b, ((gain * (XB @ found) + bias) // q) * q) if p != r["reading"]]
    return ",".join(str(int(v)) for v in found) + "|" + ",".join(str(v) for v in perm) + f"|{gain},{bias}|" + ",".join(sorted(rej_a + rej_b))

def solve_labyrinth(ev):
    data = ev["labyrinth.json"]
    grid, time_limit = data["rows"], data["time_limit"]
    R, C = len(grid), len(grid[0])
    start = goal = None
    for r in range(R):
        for c in range(C):
            if grid[r][c] == "S": start = (r, c)
            elif grid[r][c] == "X": goal = (r, c)
    KEY_IDX = {"a": 0, "b": 1, "c": 2}
    DOOR_IDX = {"A": 0, "B": 1, "C": 2}
    SW_BIT = {"1": 1, "2": 2, "3": 4, "4": 8}
    POW3 = (1, 3, 9)
    MOVES = [("D", 1, 0), ("L", 0, -1), ("R", 0, 1), ("U", -1, 0), ("W", 0, 0)]
    def pack(r, c, kd, sw, tm):
        return ((((r * C + c) * 27 + kd) * 16 + sw) * 5 + tm)
    sr, sc = start
    best_t = {pack(sr, sc, 0, 0, 0): 0}
    best_p = {pack(sr, sc, 0, 0, 0): ""}
    pq = [(0, "", sr, sc, 0, 0)]
    while pq:
        t, path, r, c, kd, sw = heapq.heappop(pq)
        if t > time_limit: break
        st = pack(r, c, kd, sw, t % 5)
        if best_t.get(st, 10**9) < t or (best_t.get(st) == t and best_p[st] < path): continue
        if (r, c) == goal:
            return f"{t}|{path}"
        for ch, dr, dc in MOVES:
            if ch == "W":
                nt = t + 1
                if nt > time_limit: continue
                nst = pack(r, c, kd, sw, nt % 5)
                np_ = path + "W"
                bt = best_t.get(nst)
                if bt is None or nt < bt or (nt == bt and np_ < best_p[nst]):
                    best_t[nst], best_p[nst] = nt, np_
                    heapq.heappush(pq, (nt, np_, r, c, kd, sw))
                continue
            nr, nc = r + dr, c + dc
            cell = grid[nr][nc]
            if cell == "#": continue
            nt = t + (3 if cell == "~" else 1)
            if nt > time_limit: continue
            nkd, nsw = kd, sw
            if cell == "!":
                if sw != 15: continue
            elif cell == "%":
                if (sw & 5) != 5: continue
            elif cell == "?":
                if (nt % 5) not in (0, 1): continue
            elif cell == "X":
                if kd != 26 or sw != 15: continue
            elif cell in KEY_IDX:
                idx = KEY_IDX[cell]
                if (kd // POW3[idx]) % 3 == 0: nkd = kd + POW3[idx]
            elif cell in DOOR_IDX:
                idx = DOOR_IDX[cell]
                val = (kd // POW3[idx]) % 3
                if val == 0: continue
                elif val == 1: nkd = kd + POW3[idx]
            elif cell in SW_BIT:
                nsw = sw ^ SW_BIT[cell]
            nst = pack(nr, nc, nkd, nsw, nt % 5)
            np_ = path + ch
            bt = best_t.get(nst)
            if bt is None or nt < bt or (nt == bt and np_ < best_p[nst]):
                best_t[nst], best_p[nst] = nt, np_
                heapq.heappush(pq, (nt, np_, nr, nc, nkd, nsw))
    raise RuntimeError("Labyrinth failed")

def solve_telegraph(ev):
    data = ev["telegraph.json"]
    partial, erased, lanes = data["partial_lengths"], data["erased_length_multiset"], data["lanes"]
    tx_str, windows, blens = data["transmitted_bits"], data["burst_windows"], data["burst_lengths"]
    pt_len, target_crc = data["plaintext_length"], data["crc32"]
    N = len(tx_str)
    lane_offsets, offset = [], 0
    for lane in range(lanes):
        cnt = (N - 1 - lane) // lanes + 1 if lane < N else 0
        lane_offsets.append(offset)
        offset += cnt
    orig_to_tx = [lane_offsets[i % lanes] + (i // lanes) for i in range(N)]
    tx_to_orig = [0] * N
    for o, t in enumerate(orig_to_tx): tx_to_orig[t] = o
    base_bits = [int(c) for c in tx_str]
    base_deint = [base_bits[orig_to_tx[i]] for i in range(N)]
    missing_syms = sorted(k for k, v in partial.items() if v is None)
    def build_trie(lengths):
        items = sorted(lengths.items(), key=lambda kv: (kv[1], ord(kv[0])))
        code, prev_len = 0, 0
        trie = [None, None, None]
        for sym, L in items:
            if prev_len > 0: code <<= (L - prev_len)
            prev_len = L
            node = trie
            for shift in range(L - 1, -1, -1):
                b = (code >> shift) & 1
                if node[b] is None: node[b] = [None, None, None]
                node = node[b]
            node[2] = sym
            code += 1
        return trie
    win_bursts = [[(st, L, [tx_to_orig[p] for p in range(st, st + L)]) for L in blens for st in range(s_min, s_max - L + 1)] for s_min, s_max in windows]
    min_orig = min(min(o for _, _, origs in bs for o in origs) for bs in win_bursts)
    tries = []
    for perm in sorted(set(itertools.permutations(erased))):
        lengths = dict(partial)
        for sym, L in zip(missing_syms, perm): lengths[sym] = L
        tries.append((perm, build_trie(lengths)))
    buf = list(base_deint)
    for perm, trie in tries:
        pref_chars, pos, pref_pos = [], 0, 0
        while pos < min_orig:
            node, sp = trie, pos
            while node[2] is None:
                if pos >= min_orig: pos = sp; break
                node = node[buf[pos]]; pos += 1
            else:
                pref_chars.append(node[2]); pref_pos = pos; continue
            break
        pref_str, pref_cnt = "".join(pref_chars), len(pref_chars)
        for st0, L0, o0 in win_bursts[0]:
            for o in o0: buf[o] ^= 1
            for st1, L1, o1 in win_bursts[1]:
                for o in o1: buf[o] ^= 1
                pos, out, cnt, ok = pref_pos, [], pref_cnt, True
                while pos < N:
                    if cnt >= pt_len: ok = False; break
                    node = trie
                    while node[2] is None:
                        if pos >= N: ok = False; break
                        node = node[buf[pos]]; pos += 1
                        if node is None: ok = False; break
                    if not ok: break
                    out.append(node[2]); cnt += 1
                if ok and cnt == pt_len:
                    pt = pref_str + "".join(out)
                    if (zlib.crc32(pt.encode("ascii")) & 0xFFFFFFFF) == target_crc:
                        return f"{pt}|{st0}:{L0},{st1}:{L1}|" + ",".join(f"{s}:{L}" for s, L in zip(missing_syms, perm))
                for o in o1: buf[o] ^= 1
            for o in o0: buf[o] ^= 1
    raise RuntimeError("Telegraph failed")

def exec_vm7(opname, r, a, b):
    if opname == "XOR": r[a] ^= b
    elif opname == "ADD": r[a] = (r[a] + b) & 0xFF
    elif opname == "ROL": s = b & 7; v = r[a]; r[a] = ((v << s) | (v >> (8 - s))) & 0xFF
    elif opname == "SWAP": r[a], r[b] = r[b], r[a]
    elif opname == "MIX": r[a] = (r[a] + r[b]) & 0xFF
    elif opname == "MUL": r[a] = (r[a] * (b | 1)) & 0xFF
    elif opname == "XORMIX": r[a] ^= r[b]

def inv_vm7(opname, r, a, b):
    if opname == "XOR": r[a] ^= b
    elif opname == "ADD": r[a] = (r[a] - b) & 0xFF
    elif opname == "ROL": s = b & 7; v = r[a]; r[a] = ((v >> s) | (v << (8 - s))) & 0xFF
    elif opname == "SWAP": r[a], r[b] = r[b], r[a]
    elif opname == "MIX": r[a] = (r[a] - r[b]) & 0xFF
    elif opname == "MUL": r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xFF
    elif opname == "XORMIX": r[a] ^= r[b]

def solve_vm_plain(ev):
    cal, prog = ev["calibration.json"], ev["program.json"]
    NREG = cal["registers"]
    traces = cal["compound_traces"]
    possible = [set(range(NREG)) for _ in range(NREG)]
    opcodes = set()
    for tr in traces:
        before, after = bytes.fromhex(tr["before"]), bytes.fromhex(tr["exported_after"])
        touched = set()
        for op, a, b in tr["instructions"]:
            opcodes.add(op); touched.add(a)
            if 0 <= b < NREG: touched.add(b)
        for slot in range(NREG):
            for i in list(possible[slot]):
                if i not in touched and after[slot] != before[i]: possible[slot].remove(i)
    export_perm = [next(iter(s)) for s in possible]
    inv_export = [0] * NREG
    for s, c in enumerate(export_perm): inv_export[c] = s
    opcodes = sorted(opcodes)
    parsed = [(list(bytes.fromhex(tr["before"])), tr["instructions"], [bytes.fromhex(tr["exported_after"])[inv_export[i]] for i in range(NREG)]) for tr in traces]
    reg_reg = {"SWAP", "MIX", "XORMIX"}
    non_reg = {op for _, ins, _ in parsed for op, a, b in ins if b >= NREG or b == a} | {op for op, a, b in prog["instructions"] if b >= NREG or b == a}
    opmap = None
    for perm_names in itertools.permutations(["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]):
        om = dict(zip(opcodes, perm_names))
        if any(om[op] in reg_reg for op in non_reg): continue
        ok = True
        for bef, ins, ca in parsed:
            r = list(bef)
            for op, a, b in ins: exec_vm7(om[op], r, a, b)
            if r != ca: ok = False; break
        if ok: opmap = om; break
    assert opmap is not None
    exp_term = bytes.fromhex(prog["exported_terminal"])
    r = [exp_term[inv_export[i]] for i in range(NREG)]
    for op, a, b in reversed(prog["instructions"]): inv_vm7(opmap[op], r, a, b)
    return bytes(r).hex() + "|" + ",".join(map(str, export_perm)) + "|" + ",".join(f"{op}:{opmap[op]}" for op in sorted(opmap))

def solve_vm_packed(ev, raw_ev):
    asm = ev["assembler-fixtures.json"]
    fixtures, faults_target = asm["fixtures"], asm["faults"]
    field_order = masks = None
    for order in itertools.permutations([0, 1, 2]):
        ms = [Counter(bytes.fromhex(fx["packed"])[j] ^ fx["logical"][order[j]] for fx in fixtures).most_common(1)[0][0] for j in range(3)]
        if sum(1 for fx in fixtures if bytes.fromhex(fx["packed"]) != bytes(fx["logical"][order[j]] ^ ms[j] for j in range(3))) == faults_target:
            field_order, masks = order, ms; break
    assert field_order is not None
    def unpack_bytes(raw):
        out = []
        for i in range(0, len(raw), 3):
            vals = [0, 0, 0]
            for j in range(3): vals[field_order[j]] = raw[i + j] ^ masks[j]
            out.append(tuple(vals))
        return out
    ct = ev["compound-traces.json"]
    NREG = ct["registers"]
    possible = [set(range(NREG)) for _ in range(NREG)]
    opcodes = set()
    unpacked = []
    for tr in ct["traces"]:
        bef, aft, ins = list(bytes.fromhex(tr["before"])), bytes.fromhex(tr["exported_after"]), unpack_bytes(bytes.fromhex(tr["packed_stream"]))
        unpacked.append((bef, ins, aft))
        touched = set()
        for op, a, b in ins:
            opcodes.add(op); touched.add(a)
            if 0 <= b < NREG: touched.add(b)
        for slot in range(NREG):
            for i in list(possible[slot]):
                if i not in touched and aft[slot] != bef[i]: possible[slot].remove(i)
    export_perm = [next(iter(s)) for s in possible]
    inv_export = [0] * NREG
    for s, c in enumerate(export_perm): inv_export[c] = s
    opcodes = sorted(opcodes)
    parsed = [(bef, ins, [aft[inv_export[i]] for i in range(NREG)]) for bef, ins, aft in unpacked]
    prog_instrs = unpack_bytes(base64.b64decode(raw_ev["program.bin"]["base64"]))
    exp_term = bytes.fromhex(ev["terminal.json"]["exported"])
    reg_reg = {"SWAP", "MIX", "XORMIX"}
    non_reg = {op for _, ins, _ in parsed for op, a, b in ins if b >= NREG or b == a} | {op for op, a, b in prog_instrs if b >= NREG or b == a}
    opmap = None
    for perm_names in itertools.permutations(["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]):
        om = dict(zip(opcodes, perm_names))
        if any(om[op] in reg_reg for op in non_reg): continue
        ok = True
        for bef, ins, ca in parsed:
            r = list(bef)
            for op, a, b in ins: exec_vm7(om[op], r, a, b)
            if r != ca: ok = False; break
        if ok: opmap = om; break
    assert opmap is not None
    r = [exp_term[inv_export[i]] for i in range(NREG)]
    for op, a, b in reversed(prog_instrs): inv_vm7(opmap[op], r, a, b)
    return bytes(r).hex() + "|" + ",".join(map(str, field_order)) + "|" + ",".join(map(str, masks)) + "|" + ",".join(map(str, export_perm)) + "|" + ",".join(f"{op}:{opmap[op]}" for op in sorted(opmap))

def solve_mealy(ev):
    ct, rec = ev["compound-traces.json"], ev["recording.json"]
    states, alphabet, traces = sorted(ct["states"]), ct["input_symbols"], ct["traces"]
    out_table = {}
    for tr in traces: out_table[(tr["start"], tr["inputs"][0])] = tr["outputs"][0]
    by_first = defaultdict(list)
    for tr in traces: by_first[(tr["start"], tr["inputs"][0])].append(tr)
    next_table = {}
    for s in states:
        for ch in alphabet:
            trs = by_first[(s, ch)]
            best_ns = max(states, key=lambda ns: sum(1 for tr in trs if out_table[(ns, tr["inputs"][1])] == tr["outputs"][1]))
            next_table[(s, ch)] = best_ns
    cur, decoded = rec["initial"], []
    for y in rec["encoded"]:
        ch = [c for c in alphabet if out_table[(cur, c)] == y][0]
        decoded.append(ch); cur = next_table[(cur, ch)]
    assert cur == rec["terminal"]
    inp_stream = "".join(decoded)
    assert (zlib.crc32(inp_stream.encode()) & 0xFFFFFFFF) == rec["crc32"]
    table_str = "\n".join(f"{s},{ch},{out_table[(s,ch)]},{next_table[(s,ch)]}" for s in states for ch in alphabet)
    return f"{inp_stream}|{hashlib.sha256(table_str.encode()).hexdigest()}"

def solve_fir(ev):
    cal, ring = ev["impulse-calibration.json"], ev["shuffled-ring.json"]
    trials = cal["trials"]
    K = cal["kernel_length"]
    X = np.array([t[0][1:] + [1] for t in trials], dtype=np.float64)
    X_int = np.array([t[0][1:] + [1] for t in trials], dtype=np.int64)
    y = np.array([t[1] - t[0][0] for t in trials], dtype=np.int64)
    cmin, cmax = cal["coefficient_range"]
    bmin, bmax = cal["bias_range"]
    faults_target = cal["faults"]
    random.seed(1)
    found = bias = None
    for _ in range(10000):
        idxs = random.sample(range(len(trials)), K)
        try: sol = np.linalg.solve(X[idxs], y[idxs])
        except np.linalg.LinAlgError: continue
        v = np.rint(sol).astype(np.int64)
        if np.any(np.abs(sol - v) > 1e-4): continue
        if np.any(v[:K-1] < cmin) or np.any(v[:K-1] > cmax) or v[K-1] < bmin or v[K-1] > bmax: continue
        if int(np.sum((X_int @ v) != y)) == faults_target:
            found = [1] + [int(x) for x in v[:K-1]]; bias = int(v[K-1]); break
    assert found is not None
    hist, samples, target_crc = ring["history_oldest_first"], ring["samples"], ring["message_crc32"]
    for rot in range(len(samples)):
        seq = samples[rot:] + samples[:rot]
        buf = list(hist)
        ok = True
        for yv in seq:
            xv = yv - bias - sum(found[k] * buf[-k] for k in range(1, K))
            if not (0 <= xv <= 127): ok = False; break
            buf.append(xv)
        if ok:
            mb = bytes(buf[K-1:])
            if (zlib.crc32(mb) & 0xFFFFFFFF) == target_crc:
                return f"{mb.decode('ascii')}|" + ",".join(map(str, found + [bias]))
    raise RuntimeError("FIR failed")

def solve_loom(ev):
    data = ev["loom.json"]
    W = data["width"]
    MASK = (1 << W) - 1
    def rol(x, k): k %= W; return ((x << k) | (x >> (W - k))) & MASK
    def ror(x, k): k %= W; return ((x >> k) | (x << (W - k))) & MASK
    def appF(x, rule):
        L, C, R = rol(x, 1), x, ror(x, 1)
        nL, nC, nR = MASK ^ L, MASK ^ C, MASK ^ R
        out = 0
        if rule & 1: out |= nL & nC & nR
        if rule & 2: out |= nL & nC & R
        if rule & 4: out |= nL & C & nR
        if rule & 8: out |= nL & C & R
        if rule & 16: out |= L & nC & nR
        if rule & 32: out |= L & nC & R
        if rule & 64: out |= L & C & nR
        if rule & 128: out |= L & C & R
        return out
    cal = data["calibration"]
    found = None
    for rule in range(256):
        A, B = cal[0]["initial"]
        for _ in range(cal[0]["steps"]): A, B = B, A ^ appF(B, rule)
        tA, tB = cal[0]["exported"]
        k = next((kk for kk in range(W) if rol(A, kk) == tA and rol(B, kk) == tB), None)
        if k is None: continue
        ok = True
        for item in cal[1:]:
            a, b = item["initial"]
            for _ in range(item["steps"]): a, b = b, a ^ appF(b, rule)
            if rol(a, k) != item["exported"][0] or rol(b, k) != item["exported"][1]: ok = False; break
        if ok: found = (rule, k); break
    assert found is not None
    rule, k = found
    A, B = ror(data["exported_terminal"][0], k), ror(data["exported_terminal"][1], k)
    for _ in range(data["main_steps"]): A, B = B ^ appF(A, rule), A
    return f"{rule},{k},{A},{B}"

def solve_projection(ev):
    data = ev["projection.json"]
    W, H, max_cell = data["width"], data["height"], data["max_cell"]
    N = W * H
    meas = data["measurements"]
    M = len(meas)
    faults_target = data["faults"]
    A_rc, b_rc = [], []
    for r in range(H):
        row = [0] * N
        for c in range(W): row[r * W + c] = 1
        A_rc.append(row); b_rc.append(data["row_totals"][r])
    for c in range(W):
        row = [0] * N
        for r in range(H): row[r * W + c] = 1
        A_rc.append(row); b_rc.append(data["column_totals"][c])
    A_rc, b_rc = np.array(A_rc, dtype=float), np.array(b_rc, dtype=float)
    A_m, y_m = np.array([m["mask"] for m in meas], dtype=float), np.array([m["reading"] for m in meas], dtype=float)
    res = linprog(np.concatenate([np.zeros(N), np.ones(M)]),
                  A_ub=np.vstack([np.hstack([A_m, -np.eye(M)]), np.hstack([-A_m, -np.eye(M)])]),
                  b_ub=np.concatenate([y_m, -y_m]),
                  A_eq=np.hstack([A_rc, np.zeros((H + W, M))]), b_eq=b_rc,
                  bounds=[(0, max_cell)] * N + [(0, None)] * M, method="highs")
    x = np.rint(res.x[:N]).astype(int)
    preds = A_m.astype(int) @ x
    bad_ids = sorted(meas[i]["id"] for i in range(M) if preds[i] != meas[i]["reading"])
    if len(bad_ids) != faults_target or not np.all(A_rc.astype(int) @ x == b_rc.astype(int)):
        BIGM = 300.0
        A_cons = np.vstack([
            np.hstack([A_rc, np.zeros((H + W, M))]),
            np.hstack([A_m, -BIGM * np.eye(M)]),
            np.hstack([A_m, BIGM * np.eye(M)]),
            np.hstack([np.zeros((1, N)), np.ones((1, M))]),
        ])
        mres = milp(c=np.concatenate([np.zeros(N), np.ones(M)]), integrality=np.ones(N + M, dtype=int),
                    bounds=Bounds(np.zeros(N + M), np.concatenate([np.full(N, max_cell), np.ones(M)])),
                    constraints=LinearConstraint(A_cons, np.concatenate([b_rc, np.full(M, -np.inf), y_m, [faults_target]]),
                                                 np.concatenate([b_rc, y_m, np.full(M, np.inf), [faults_target]])))
        assert mres.success
        x = np.rint(mres.x[:N]).astype(int)
        preds = A_m.astype(int) @ x
        bad_ids = sorted(meas[i]["id"] for i in range(M) if preds[i] != meas[i]["reading"])
    assert len(bad_ids) == faults_target
    return "".join(str(int(v)) for v in x) + "|" + ",".join(bad_ids)

def solve_parity_card(ev):
    data = ev["parity-card.json"]
    W = data["width"]
    N = W * W
    known = {int(k): v for k, v in data["known"].items()}
    unknowns = [i for i in range(N) if i not in known]
    unk_idx = {c: i for i, c in enumerate(unknowns)}
    K = len(unknowns)
    masks, rhss = [], []
    for eq in data["parities"]:
        m, rhs = 0, eq["parity"]
        for c in eq["cells"]:
            if c in known: rhs ^= known[c]
            else: m |= (1 << unk_idx[c])
        masks.append(m); rhss.append(rhs)
    sol = solve_gf2_k(masks, rhss, K)
    assert sol is not None
    return "".join(str(known[i] if i in known else ((sol >> unk_idx[i]) & 1)) for i in range(N))

def solve_logic_samples(ev):
    data = ev["logic-samples.json"]
    examples, ct, target_crc = data["examples"], data["ciphertext"], data["crc32"]
    def mon_mask(x):
        bits = [(x >> i) & 1 for i in range(8)]
        m, idx = 1, 1
        for i in range(8):
            if bits[i]: m |= (1 << idx)
            idx += 1
        for i in range(8):
            for j in range(i + 1, 8):
                if bits[i] and bits[j]: m |= (1 << idx)
                idx += 1
        return m
    K = 37
    all_masks = [mon_mask(x) for x in range(256)]
    ex_masks = [all_masks[x] for x, _ in examples]
    random.seed(123)
    bit_anfs = []
    for bit in range(8):
        ys = [(y >> bit) & 1 for _, y in examples]
        best_sol, best_err = None, 10**9
        for _ in range(500):
            idxs = random.sample(range(len(examples)), K)
            sol = solve_gf2_k([ex_masks[i] for i in idxs], [ys[i] for i in idxs], K)
            if sol is None: continue
            err = sum(1 for i in range(len(examples)) if ((ex_masks[i] & sol).bit_count() & 1) != ys[i])
            if err < best_err:
                best_err, best_sol = err, sol
                if err <= 10: break
        bit_anfs.append(best_sol)
    perm = [sum((1 << b) for b in range(8) if (all_masks[x] & bit_anfs[b]).bit_count() & 1) for x in range(256)]
    assert len(set(perm)) == 256
    inv_perm = [0] * 256
    for x, y in enumerate(perm): inv_perm[y] = x
    pt = bytes(inv_perm[c] for c in ct)
    assert (zlib.crc32(pt) & 0xFFFFFFFF) == target_crc
    return pt.decode("ascii") + "|" + bytes(perm).hex()

def solve_fractional(ev):
    data = ev["fractional.json"]
    P, dp, dq, faults_target, rows = data["prime"], data["numerator_degree"], data["denominator_degree"], data["faults"], data["rows"]
    K = dp + 1 + dq
    lin_A, lin_b = [], []
    for x, y in rows:
        xp = [pow(x, i, P) for i in range(max(dp, dq) + 1)]
        lin_A.append(xp[:dp+1] + [(-y * xp[j]) % P for j in range(dq)])
        lin_b.append((y * xp[dq]) % P)
    def eval_p(cs, x):
        r = 0
        for c in reversed(cs): r = (r * x + c) % P
        return r
    random.seed(7)
    for _ in range(5000):
        idxs = random.sample(range(len(rows)), K)
        sol = solve_mod([lin_A[i] for i in idxs], [lin_b[i] for i in idxs], P)
        if sol is None or sol[dp] == 0: continue
        num, den = sol[:dp+1], sol[dp+1:] + [1]
        bad_x, bad_den = [], False
        for x, y in rows:
            qv = eval_p(den, x)
            if qv == 0: bad_den = True; break
            if (eval_p(num, x) * pow(qv, -1, P)) % P != y: bad_x.append(x)
        if not bad_den and len(bad_x) == faults_target:
            return ",".join(map(str, num)) + "|" + ",".join(map(str, den)) + "|" + ",".join(map(str, sorted(bad_x)))
    raise RuntimeError("Fractional failed")

def solve_f31_cbc(ev):
    cal, cap = ev["calibration.json"], ev["capture.json"]
    P = cal["modulus"]
    perm = Counter(tuple(cl["canonical"].index(v) for v in cl["exported"]) for cl in cal["channel_labels"]
                   if len(set(cl["canonical"])) == 6 and set(cl["canonical"]) == set(cl["exported"])).most_common(1)[0][0]
    inv_perm = [0] * 6
    for s, c in enumerate(perm): inv_perm[c] = s
    unp = lambda v: [v[inv_perm[c]] for c in range(6)]
    samples = cal["samples"]
    faults_target = cal["sample_faults"]
    X = [s["stimulus"] + [1] for s in samples]
    Y = [unp(s["exported"]) for s in samples]
    random.seed(42)
    M_mat = b_vec = bad_ids = None
    for _ in range(5000):
        idxs = random.sample(range(len(samples)), 7)
        A7 = [X[i] for i in idxs]
        rows_Mb = []
        for ch in range(6):
            sol = solve_mod(A7, [Y[i][ch] for i in idxs], P)
            if sol is None: rows_Mb = None; break
            rows_Mb.append(sol)
        if rows_Mb is None: continue
        bids = [samples[si]["id"] for si in range(len(samples))
                if [sum(rows_Mb[ch][k] * X[si][k] for k in range(7)) % P for ch in range(6)] != Y[si]]
        if len(bids) == faults_target:
            M_mat = [r[:6] for r in rows_Mb]; b_vec = [r[6] for r in rows_Mb]; bad_ids = sorted(bids); break
    assert M_mat is not None
    M_inv = inv_matrix_mod(M_mat, P)
    alphabet, prev_can = cap["alphabet"], cap["initial_feedback"]
    chars = []
    for blk in cap["blocks"]:
        co = unp(blk)
        diff = [(co[i] - b_vec[i]) % P for i in range(6)]
        inp = [sum(M_inv[i][j] * diff[j] for j in range(6)) % P for i in range(6)]
        for i in range(6): chars.append(alphabet[(inp[i] - prev_can[i]) % P])
        prev_can = co
    pt = "".join(chars)
    assert (zlib.crc32(pt.encode()) & 0xFFFFFFFF) == cap["crc32"]
    return f"{pt}|" + ",".join(bad_ids)

def solve_recurrence(ev):
    data = ev["recurrence.json"]
    P, K, traces = data["modulus"], data["order"], data["traces"]
    A_all = [list(reversed(tr[:K])) for tr in traces]
    b_all = [tr[K] for tr in traces]
    random.seed(1)
    found = None
    for _ in range(500):
        idxs = random.sample(range(len(traces)), K)
        c = solve_mod([A_all[i] for i in idxs], [b_all[i] for i in idxs], P)
        if c is None: continue
        ok = True
        for tr in traces:
            seq = list(tr[:K])
            for _ in range(len(tr) - K): seq.append(sum(c[j] * seq[-1-j] for j in range(K)) % P)
            if sum(1 for a, b in zip(seq[K:], tr[K:]) if a != b) != 1: ok = False; break
        if ok: found = c; break
    assert found is not None
    seq = list(data["terminal_seed"])
    for _ in range(data["forecast_count"]): seq.append(sum(found[j] * seq[-1-j] for j in range(K)) % P)
    return ",".join(map(str, found)) + "|" + ",".join(map(str, seq[K:]))

def solve_dual_tone(ev, raw_ev):
    card = ev["terminal-card.json"]
    def rw(b64):
        with wave.open(io.BytesIO(base64.b64decode(b64)), "rb") as w:
            return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64)
    sr, tr = rw(raw_ev["training.wav"]["base64"])
    _, rec = rw(raw_ev["recording.wav"]["base64"])
    L_tr = len(tr) // len(card["training_symbols"])
    factor = L_tr / card["nominal_training_samples"]
    cands = card["nominal_frequency_candidates"]
    actual_cands = [f / factor for f in cands]
    def f_en(seg):
        t = np.arange(len(seg), dtype=np.float64) / sr
        sw = seg * np.hanning(len(seg))
        return np.array([np.dot(sw, np.cos(2*np.pi*f*t))**2 + np.dot(sw, np.sin(2*np.pi*f*t))**2 for f in actual_cands])
    codebook = {}
    for i, sym in enumerate(card["training_symbols"]):
        top2 = sorted(int(k) for k in np.argsort(f_en(tr[i*L_tr:(i+1)*L_tr]))[-2:])
        codebook[sym] = (cands[top2[0]], cands[top2[1]])
    pair_to_sym = {v: k for k, v in codebook.items()}
    alphabet, sync, plen = card["alphabet"], card["sync"], card["payload_symbols"]
    total_syms = len(sync) + plen + 7
    nz = np.nonzero(rec != 0)[0]
    first_nz = int(nz[0])
    for start_idx in range(max(0, first_nz - 5), first_nz + 3):
        for delta in card["actual_duration_delta_candidates"]:
            for d0, d1 in [(L_tr, L_tr + delta), (L_tr + delta, L_tr)]:
                pos, syms, ok = start_idx, [], True
                for idx in range(total_syms):
                    dur = d0 if idx % 2 == 0 else d1
                    seg = rec[pos:pos+dur]; pos += dur
                    if len(seg) < dur: ok = False; break
                    top2 = sorted(int(k) for k in np.argsort(f_en(seg))[-2:])
                    pair = (cands[top2[0]], cands[top2[1]])
                    if pair not in pair_to_sym: ok = False; break
                    syms.append(pair_to_sym[pair])
                if not ok: continue
                s = "".join(syms)
                if s.startswith(sync):
                    msg, crc_s = s[len(sync):len(sync)+plen], s[len(sync)+plen:]
                    crc_v = 0
                    for ch in crc_s: crc_v = crc_v * 32 + alphabet.index(ch)
                    if crc_v == (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF):
                        return f"{msg}|" + ",".join(f"{codebook[ch][0]}/{codebook[ch][1]}" for ch in alphabet)
    raise RuntimeError("Dual tone failed")

def solve_nonogram(ev):
    data = ev["damaged-clues.json"]
    N, quads, diags = data["size"], data["quadrants"], data["diagonals"]
    def gen_fixed(runs):
        k = len(runs)
        smin = [0] * (k + 1)
        for i in range(k - 1, -1, -1): smin[i] = runs[i] + (1 + smin[i+1] if i+1 < k else 0)
        res = []
        def rec(idx, pos, mask):
            if idx == k: res.append(mask); return
            rl = runs[idx]; rb = (1 << rl) - 1
            for st in range(pos, N - smin[idx] + 1): rec(idx + 1, st + rl + 1, mask | (rb << st))
        rec(0, 0, 0); return res
    def gen_cands(spec):
        runs, tot = spec["runs"], spec["total"]
        nulls = [i for i, x in enumerate(runs) if x is None]
        rem = tot - sum(x for x in runs if x is not None)
        if not nulls: return gen_fixed(runs)
        if len(nulls) == 1: r = list(runs); r[nulls[0]] = rem; return gen_fixed(r)
        i0, i1 = nulls; pats = []
        for a in range(1, rem):
            r = list(runs); r[i0], r[i1] = a, rem - a
            if tot + len(r) - 1 <= N: pats.extend(gen_fixed(r))
        return sorted(set(pats))
    rc0, cc0 = [gen_cands(r) for r in data["rows"]], [gen_cands(c) for c in data["columns"]]
    ALL = (1 << N) - 1; HLO = (1 << (N // 2)) - 1; HHI = ALL ^ HLO
    def prop(rc, cc):
        rc, cc = [list(x) for x in rc], [list(x) for x in cc]
        chg = True
        while chg:
            chg = False
            ro, rz = [ALL]*N, [ALL]*N
            for r in range(N):
                if not rc[r]: return None
                o = z = ALL
                for p in rc[r]: o &= p; z &= (~p & ALL)
                ro[r], rz[r] = o, z
            for c in range(N):
                bit = 1 << c; r1 = r0 = 0
                for r in range(N):
                    if ro[r] & bit: r1 |= 1 << r
                    if rz[r] & bit: r0 |= 1 << r
                if r1 & r0: return None
                nc = [p for p in cc[c] if (p & r1) == r1 and (p & r0) == 0]
                if len(nc) != len(cc[c]):
                    if not nc: return None
                    cc[c] = nc; chg = True
            co, cz = [ALL]*N, [ALL]*N
            for c in range(N):
                if not cc[c]: return None
                o = z = ALL
                for p in cc[c]: o &= p; z &= (~p & ALL)
                co[c], cz[c] = o, z
            for r in range(N):
                bit = 1 << r; r1 = r0 = 0
                for c in range(N):
                    if co[c] & bit: r1 |= 1 << c
                    if cz[c] & bit: r0 |= 1 << c
                if r1 & r0: return None
                nc = [p for p in rc[r] if (p & r1) == r1 and (p & r0) == 0]
                if len(nc) != len(rc[r]):
                    if not nc: return None
                    rc[r] = nc; chg = True
            for qi, (r0, r1, cm) in enumerate([(0, N//2, HLO), (0, N//2, HHI), (N//2, N, HLO), (N//2, N, HHI)]):
                lo = sum(min((p & cm).bit_count() for p in rc[r]) for r in range(r0, r1))
                hi = sum(max((p & cm).bit_count() for p in rc[r]) for r in range(r0, r1))
                if not (lo <= quads[qi] <= hi): return None
        return rc, cc
    sols = []
    def bt(rc, cc):
        res = prop(rc, cc)
        if res is None: return
        rc, cc = res
        best = None
        for r in range(N):
            if len(rc[r]) > 1 and (best is None or len(rc[r]) < best[0]): best = (len(rc[r]), "r", r)
        for c in range(N):
            if len(cc[c]) > 1 and (best is None or len(cc[c]) < best[0]): best = (len(cc[c]), "c", c)
        if best is None:
            rp = [rc[r][0] for r in range(N)]
            qc = [sum((rp[r] & HLO).bit_count() for r in range(0, N//2)), sum((rp[r] & HHI).bit_count() for r in range(0, N//2)),
                  sum((rp[r] & HLO).bit_count() for r in range(N//2, N)), sum((rp[r] & HHI).bit_count() for r in range(N//2, N))]
            dc = [sum((rp[r] >> r) & 1 for r in range(N)), sum((rp[r] >> (N-1-r)) & 1 for r in range(N))]
            if qc == quads and dc == diags: sols.append(rp)
            return
        _, kind, idx = best
        if kind == "r":
            for p in rc[idx]: nrc = list(rc); nrc[idx] = [p]; bt(nrc, cc)
        else:
            for p in cc[idx]: ncc = list(cc); ncc[idx] = [p]; bt(rc, ncc)
    bt(rc0, cc0)
    assert len(sols) == 1
    return "".join(str((sols[0][r] >> c) & 1) for r in range(N) for c in range(N))

def solve_cages(ev):
    data = ev["cages.json"]
    N = data["size"]
    NV = N * N * N
    vid = lambda cell, d: cell * N + (d - 1)
    A_rows, b_vals = [], []
    for cell in range(N * N):
        row = np.zeros(NV)
        for d in range(1, N + 1): row[vid(cell, d)] = 1.0
        A_rows.append(row); b_vals.append(1.0)
    for r in range(N):
        for d in range(1, N + 1):
            row = np.zeros(NV)
            for c in range(N): row[vid(r * N + c, d)] = 1.0
            A_rows.append(row); b_vals.append(1.0)
    for c in range(N):
        for d in range(1, N + 1):
            row = np.zeros(NV)
            for r in range(N): row[vid(r * N + c, d)] = 1.0
            A_rows.append(row); b_vals.append(1.0)
    for cg in data["cages"]:
        row = np.zeros(NV)
        for cell in cg["cells"]:
            for d in range(1, N + 1): row[vid(cell, d)] = float(d)
        A_rows.append(row); b_vals.append(float(cg["sum"]))
    lb, ub = np.zeros(NV), np.ones(NV)
    for cell, d in data["givens"]: lb[vid(cell, d)] = 1.0
    res = milp(c=np.zeros(NV), integrality=np.ones(NV, dtype=int), bounds=Bounds(lb, ub), constraints=LinearConstraint(np.array(A_rows), np.array(b_vals), np.array(b_vals)))
    assert res.success
    x = np.rint(res.x).astype(int)
    return "".join(str(next(d for d in range(1, N + 1) if x[vid(cell, d)] == 1)) for cell in range(N * N))

def solve_foundry(ev):
    data = ev["foundry.json"]
    W, H = data["width"], data["height"]
    holes = {tuple(h) for h in data["holes"]}
    pieces = data["pieces"]
    anchors = {k: tuple(v) for k, v in data["anchors"].items()}
    def orients(cells):
        oset = set()
        for refl in (1, -1):
            cur = [(x, y * refl) for x, y in cells]
            for _ in range(4):
                mnx, mny = min(x for x, _ in cur), min(y for _, y in cur)
                oset.add(tuple(sorted((x - mnx, y - mny) for x, y in cur)))
                cur = [(-y, x) for x, y in cur]
        return sorted(oset)
    cbit = lambda x, y: 1 << (y * W + x)
    valid = {(x, y) for x in range(W) for y in range(H)} - holes
    full_mask = sum(cbit(x, y) for x, y in valid)
    placements = {}
    for pid, cells in pieces.items():
        ax, ay = anchors[pid]
        others = {anchors[q] for q in pieces if q != pid}
        seen, plist = set(), []
        for ori in orients(cells):
            for ox, oy in ori:
                placed = [(x + ax - ox, y + ay - oy) for x, y in ori]
                if all((px, py) in valid and (px, py) not in others for px, py in placed):
                    m = sum(cbit(px, py) for px, py in placed)
                    if m not in seen: seen.add(m); plist.append((m, tuple(placed)))
        placements[pid] = plist
    pids = sorted(pieces.keys())
    sols = []
    def bt(rem, cov, chosen):
        if not rem:
            if cov == full_mask: sols.append(dict(chosen))
            return
        best_p = best_o = None
        uc = cov
        for pid in rem:
            opts = [pl for pl in placements[pid] if (pl[0] & cov) == 0]
            if not opts: return
            for m, _ in opts: uc |= m
            if best_o is None or len(opts) < len(best_o): best_p, best_o = pid, opts
        if uc != full_mask: return
        nrem = [p for p in rem if p != best_p]
        for m, cells in best_o:
            chosen[best_p] = cells; bt(nrem, cov | m, chosen); del chosen[best_p]
    bt(pids, 0, {})
    assert len(sols) == 1
    sol = sols[0]
    return "|".join(pid + ":" + ",".join(f"{x}.{y}" for x, y in sorted(sol[pid], key=lambda p: (p[1], p[0]))) for pid in pids)

def solve_beacon3d(ev):
    rc, br = ev["relative-control.json"], ev["beacon-ranges.json"]
    OCT = []
    for perm in itertools.permutations([0, 1, 2]):
        for signs in itertools.product([-1, 1], repeat=3):
            M = np.zeros((3, 3), dtype=np.int64)
            for r in range(3): M[r, perm[r]] = signs[r]
            OCT.append(M)
    by_pair = defaultdict(list)
    for t in rc["ties"]: by_pair[(t["a"], t["b"])].append(t)
    ratios = sorted({Fraction(sb, sa) for sa in rc["scales"] for sb in rc["scales"]})
    adj, bad_ctrl = defaultdict(list), []
    for (fa, fb), tlist in by_pair.items():
        found = None
        for R in OCT:
            for rat in ratios:
                den, num = rat.denominator, rat.numerator
                votes = Counter(tuple(int(x) for x in (den * np.array(t["a_local"]) - num * (R @ np.array(t["b_local"])))) for t in tlist)
                bd, cnt = votes.most_common(1)[0]
                if cnt == rc["genuine_per_pair"]:
                    bad = [t["id"] for t in tlist if tuple(int(x) for x in (den * np.array(t["a_local"]) - num * (R @ np.array(t["b_local"])))) != bd]
                    found = (rat, R, [Fraction(x, den) for x in bd], bad); break
            if found: break
        assert found is not None
        rat, R, dab, bad = found
        bad_ctrl.extend(bad)
        adj[fa].append((fb, rat, R, dab))
        Rinv, rat_inv = R.T, Fraction(1) / rat
        dba = [sum(Fraction(-int(Rinv[i, j])) * dab[j] for j in range(3)) * rat_inv for i in range(3)]
        adj[fb].append((fa, rat_inv, Rinv, dba))
    frames_tf = {"F0": (Fraction(1), np.eye(3, dtype=np.int64), [Fraction(0)] * 3)}
    q = deque(["F0"])
    while q:
        fa = q.popleft()
        sa, Ra, ta = frames_tf[fa]
        for fb, rat, Rab, dab in adj[fa]:
            if fb not in frames_tf:
                frames_tf[fb] = (sa * rat, Ra @ Rab, [ta[i] + sa * sum(Fraction(int(Ra[i, j])) * dab[j] for j in range(3)) for i in range(3)])
                q.append(fb)
    stations = []
    for st in br["stations"]:
        s, R, t = frames_tf[st["frame"]]
        g = int(s) * (R @ np.array(st["local"], dtype=np.int64)) + np.array([int(x) for x in t], dtype=np.int64)
        stations.append((st["id"], g, st["squared_range"]))
    bmin, bmax = br["bounds"]
    random.seed(42)
    beacons = {}
    for _ in range(30000):
        s0, s1, s2, s3 = random.sample(stations, 4)
        p0, d0 = s0[1], s0[2]
        A = np.array([2.0 * (p0 - sk[1]) for sk in (s1, s2, s3)])
        rhs = np.array([float(sk[2] - d0 - int(np.dot(sk[1], sk[1])) + int(np.dot(p0, p0))) for sk in (s1, s2, s3)])
        try: sol = np.linalg.solve(A, rhs)
        except np.linalg.LinAlgError: continue
        p = tuple(int(round(v)) for v in sol)
        if any(abs(sol[i] - p[i]) > 1e-3 for i in range(3)) or p in beacons or not all(bmin <= v <= bmax for v in p): continue
        pv = np.array(p, dtype=np.int64)
        m = [sid for sid, g, d2 in stations if int(np.sum((pv - g)**2)) == d2]
        if len(m) == br["genuine_ranges"]:
            bad_r = sorted({s[0] for s in stations} - set(m))
            return f"{p[0]},{p[1]},{p[2]}|" + ",".join(sorted(bad_ctrl)) + "|" + ",".join(bad_r)
        if len(m) >= 10: beacons[p] = m
    raise RuntimeError("Beacon3D failed")

def solve_inventory(ev):
    data = ev["inventory.json"]
    by_cls = defaultdict(list)
    for it in data["items"]: by_cls[it["class"]].append(it)
    cc = data["class_counts"]
    cl = [[(sum(x["mass"] for x in c), sum(x["flux"] for x in c), tuple(x["id"] for x in c))
           for c in itertools.combinations(by_cls[k], cc[k])] for k in range(len(cc))]
    # Split classes roughly balanced
    lmap = defaultdict(list)
    for m0, f0, i0 in cl[0]:
        for m1, f1, i1 in cl[1]:
            for m2, f2, i2 in cl[2]:
                lmap[(m0+m1+m2, f0+f1+f2)].append(i0+i1+i2)
    tm, tf = data["total_mass"], data["total_flux"]
    for m3, f3, i3 in cl[3]:
        for m4, f4, i4 in cl[4]:
            need = (tm - m3 - m4, tf - f3 - f4)
            if need in lmap:
                return ",".join(sorted(lmap[need][0] + i3 + i4))
    raise RuntimeError("Inventory failed")

def solve_gate_network(ev):
    ge, net = ev["gate-experiments.json"], ev["network.json"]
    p_lo, p_hi = ge["period_range"]
    gate_sched = {}
    for g in ge["gates"]:
        obs, flt = g["observations"], g["faults"]
        ms = [(p, a, s) for p in range(p_lo, p_hi + 1) for a in range(p) for s in range(1, p)
              if sum(1 for t, v in obs if (1 if (t - a) % p < s else 0) != v) == flt]
        assert len(ms) == 1
        gate_sched[g["gate"]] = ms[0]
    def next_dep(t, tag):
        p, a, s = gate_sched[tag]
        rem = (t - a) % p
        return t if rem < s else t + (p - rem)
    nodes, edges = net["nodes"], net["edges"]
    start, end = nodes[0], nodes[-1]
    cp0, cp1 = net["checkpoints"]
    max_e, max_r, deadline = net["energy"], net["risk"], net["deadline"]
    pcol, pdisc, cfee = net["permit_color"], net["permit_discount"], net["change_fee"]
    adj, rev = defaultdict(list), defaultdict(list)
    for eid, u, v, toll, dur, en, rk, col, gate in edges:
        adj[u].append((eid, v, toll, dur, en, rk, col, gate))
        rev[v].append((u, dur, en, rk))
    def rd(idx):
        dist, pq = {end: 0}, [(0, end)]
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist[u]: continue
            for prev, dur, en, rk in rev[u]:
                nd = d + (dur, en, rk)[idx]
                if nd < dist.get(prev, 10**9): dist[prev] = nd; heapq.heappush(pq, (nd, prev))
        return dist
    mt, me, mr = rd(0), rd(1), rd(2)
    icp = (1 if start == cp0 else 0) | (2 if start == cp1 else 0)
    pq = [(0, 0, (start,), "", start, icp, 0, -1, 0, 0, 0)]
    pareto = defaultdict(list)
    best_sol = None
    while pq:
        cost, t, path, ve, u, cpm, colm, lc, vu, en, rk = heapq.heappop(pq)
        if best_sol is not None and (cost > best_sol[0] or (cost == best_sol[0] and t > best_sol[1])): break
        key = (u, cpm, colm, lc, vu)
        if any(e0 <= en and r0 <= rk and ((c0 < cost and t0 <= t) or (c0 == cost and t0 == t)) for c0, t0, e0, r0 in pareto[key]): continue
        pareto[key].append((cost, t, en, rk))
        if u == end and cpm == 3 and colm == 15 and vu == 1:
            cand = (cost, t, path, ve)
            if best_sol is None or cand < best_sol: best_sol = cand
            continue
        for eid, v, toll, dur, de, dr, col, gate in adj[u]:
            ne, nr = en + de, rk + dr
            if ne + me.get(v, 10**9) > max_e or nr + mr.get(v, 10**9) > max_r: continue
            nt = next_dep(t, gate) + dur
            if nt + mt.get(v, 10**9) > deadline: continue
            fee = cfee if (lc != -1 and col != lc) else 0
            ncp = cpm | (1 if v == cp0 else 0) | (2 if v == cp1 else 0)
            ncm = colm | (1 << col)
            npath = path + (v,)
            nc1 = cost + toll + fee
            if best_sol is None or nc1 <= best_sol[0]:
                heapq.heappush(pq, (nc1, nt, npath, ve, v, ncp, ncm, col, vu, ne, nr))
            if (cpm & 1) and vu == 0 and col == pcol:
                nc2 = cost + max(0, toll - pdisc) + fee
                if best_sol is None or nc2 <= best_sol[0]:
                    heapq.heappush(pq, (nc2, nt, npath, eid, v, ncp, ncm, col, 1, ne, nr))
    cost, arr, path, ve = best_sol
    ss = ";".join(f"{tag}:{gate_sched[tag][0]},{gate_sched[tag][1]},{gate_sched[tag][2]}" for tag in sorted(gate_sched))
    return f"{ss}|{'>'.join(path)}|{ve}|{cost}|{arr}"

def solve_graph_probes(ev):
    data = ev["network.json"]
    nodes, lcal, probes = data["nodes"], data["label_calibration"], data["probe_tests"]
    N, M = len(nodes), len(probes)
    perm = Counter(tuple(c.index(v) for v in e) for c, e in lcal if len(set(c)) == N and set(c) == set(e)).most_common(1)[0][0]
    inv_p = [0] * N
    for s, c in enumerate(perm): inv_p[c] = s
    X = np.array([p["probe"] for p in probes], dtype=float)
    Y = np.array([[p["measured"][inv_p[c]] for c in range(N)] for p in probes], dtype=float)
    c_lp = np.concatenate([np.zeros(N), np.ones(M)])
    A_ub = np.vstack([np.hstack([X, -np.eye(M)]), np.hstack([-X, -np.eye(M)])])
    adj = np.zeros((N, N), dtype=int)
    for i in range(N):
        yi = Y[:, i]
        res = linprog(c_lp, A_ub=A_ub, b_ub=np.concatenate([yi, -yi]),
                      bounds=[(0, 0) if j == i else (0, 1) for j in range(N)] + [(0, None)] * M, method="highs")
        adj[i] = np.rint(res.x[:N]).astype(int)
    assert np.array_equal(adj, adj.T)
    edges = sorted(f"{nodes[i]}>{nodes[j]}" for i in range(N) for j in range(i + 1, N) if adj[i, j] == 1)
    return ",".join(edges) + "|" + ",".join(map(str, perm))

def solve_partition(ev):
    data = ev["partition.json"]
    N, L, edges, quotas = data["vertices"], data["left_size"], data["edges"], data["quotas"]
    prev_edges = [[] for _ in range(N)]
    for u, v, w in edges:
        if u > v: u, v = v, u
        prev_edges[v].append((u, w))
    q_masks, q_needs = [], []
    for q in quotas:
        m = sum(1 << v for v in q["vertices"])
        q_masks.append(m); q_needs.append(q["left_count"] - (m & 1))
    NQ = len(quotas)
    rem_q = [[0] * (N + 1) for _ in range(NQ)]
    for qi in range(NQ):
        for v in range(N - 1, -1, -1): rem_q[qi][v] = rem_q[qi][v + 1] + ((q_masks[qi] >> v) & 1)
    best = [10**18, []]
    def dfs(v, mask, ln, cc, qrn):
        if cc > best[0]: return
        if v == N:
            if ln == 0 and all(x == 0 for x in qrn):
                vec = tuple(i for i in range(N) if (mask >> i) & 1)
                if cc < best[0]: best[0] = cc; best[1] = [vec]
                elif cc == best[0]: best[1].append(vec)
            return
        rv = N - v
        if ln < 0 or ln > rv: return
        for qi in range(NQ):
            if qrn[qi] < 0 or qrn[qi] > rem_q[qi][v]: return
        c1 = c0 = cc
        for u, w in prev_edges[v]:
            if (mask >> u) & 1: c0 += w
            else: c1 += w
        if ln > 0: dfs(v + 1, mask | (1 << v), ln - 1, c1, [qrn[qi] - ((q_masks[qi] >> v) & 1) for qi in range(NQ)])
        if ln <= rv - 1: dfs(v + 1, mask, ln, c0, qrn)
    dfs(1, 1, L - 1, 0, q_needs)
    best[1].sort()
    return f"{best[0]}|" + ",".join(map(str, best[1][0]))

def solve_clouds(ev):
    data = ev["clouds.json"]
    G = [tuple(p) for p in data["global"]]
    Gs = set(G)
    out = []
    for sc in data["scans"]:
        L = sc["points"]
        found = None
        for p0, p1, p2 in itertools.permutations([0, 1, 2]):
            for s0, s1, s2 in itertools.product([-1, 1], repeat=3):
                rl = [(s0*pt[p0], s1*pt[p1], s2*pt[p2]) for pt in L]
                votes = Counter((gx-rx, gy-ry, gz-rz) for gx, gy, gz in G for rx, ry, rz in rl)
                bt, cnt = votes.most_common(1)[0]
                if cnt == 21 and len({(rx+bt[0], ry+bt[1], rz+bt[2]) for rx, ry, rz in rl} & Gs) == 21:
                    found = (p0, p1, p2, s0, s1, s2, bt[0], bt[1], bt[2]); break
            if found: break
        assert found is not None
        out.append((sc["id"], f"{sc['id']}:" + ",".join(map(str, found))))
    out.sort()
    return ";".join(s for _, s in out)

def solve_preferences(ev):
    data = ev["preferences.json"]
    Lp, Rp, costs = data["left_preferences"], data["right_preferences"], data["costs"]
    N = len(Lp)
    rL = [[0]*N for _ in range(N)]; rR = [[0]*N for _ in range(N)]
    for i in range(N):
        for rk, j in enumerate(Lp[i]): rL[i][j] = rk
        for rk, j in enumerate(Rp[i]): rR[i][j] = rk
    mL = [-1] * N; sols = []
    def bt(i, used):
        if i == N: sols.append((sum(costs[l][mL[l]] for l in range(N)), tuple(mL))); return
        for j in range(N):
            if (used >> j) & 1: continue
            ok = True
            for i2 in range(i):
                j2 = mL[i2]
                if (rL[i2][j] < rL[i2][j2] and rR[j][i2] < rR[j][i]) or (rL[i][j2] < rL[i][j] and rR[j2][i] < rR[j2][i2]):
                    ok = False; break
            if ok: mL[i] = j; bt(i + 1, used | (1 << j)); mL[i] = -1
    bt(0, 0); sols.sort()
    return f"{sols[0][0]}|" + ",".join(map(str, sols[0][1]))

def solve_itinerary(ev):
    data = ev["itinerary.json"]
    costs, prec = data["costs"], data["precedence"]
    N = len(costs)
    prereq = [0] * N
    for a, b in prec: prereq[b] |= 1 << a
    FULL = ((1 << N) - 1) ^ (1 << (N - 1))
    INF = 10**15
    @lru_cache(maxsize=None)
    def dp(mask, u):
        if mask == FULL: return costs[u][N-1] if costs[u][N-1] is not None else INF
        best, row = INF, costs[u]
        for v in range(1, N - 1):
            bit = 1 << v
            if not (mask & bit) and row[v] is not None and (mask & prereq[v]) == prereq[v]:
                c = row[v] + dp(mask | bit, v)
                if c < best: best = c
        return best
    opt = dp(1, 0)
    seq, mask, u = [0], 1, 0
    while mask != FULL:
        co, row = dp(mask, u), costs[u]
        for v in range(1, N - 1):
            bit = 1 << v
            if not (mask & bit) and row[v] is not None and (mask & prereq[v]) == prereq[v] and row[v] + dp(mask | bit, v) == co:
                seq.append(v); mask |= bit; u = v; break
    seq.append(N - 1)
    return f"{opt}|" + ",".join(map(str, seq))

def solve_spectrum(ev):
    data = ev["spectrum-graph.json"]
    edges, costs = data["edges"], data["costs"]
    N, K = len(costs), len(costs[0])
    NV = N * K
    vid = lambda v, c: v * K + c
    c_obj = np.array([costs[v][c] for v in range(N) for c in range(K)], dtype=float)
    A_eq = np.zeros((N, NV))
    for v in range(N):
        for c in range(K): A_eq[v, vid(v, c)] = 1.0
    A_ub = np.zeros((len(edges) * K, NV))
    for ei, (u, v) in enumerate(edges):
        for c in range(K): A_ub[ei*K+c, vid(u, c)] = 1.0; A_ub[ei*K+c, vid(v, c)] = 1.0
    cons = [LinearConstraint(A_eq, np.ones(N), np.ones(N)), LinearConstraint(A_ub, -np.inf, np.ones(len(edges)*K))]
    res = milp(c=c_obj, integrality=np.ones(NV, dtype=int), bounds=Bounds(0, 1), constraints=cons)
    opt = int(round(res.fun))
    x = np.rint(res.x).astype(int)
    vec = [next(c for c in range(K) if x[vid(v, c)] == 1) for v in range(N)]
    cons_opt = cons + [LinearConstraint(c_obj.reshape(1, -1), opt, opt)]
    res2 = milp(c=np.zeros(NV), integrality=np.ones(NV, dtype=int), bounds=Bounds(0, 1),
                constraints=cons_opt + [LinearConstraint(x.astype(float).reshape(1, -1), -np.inf, N - 1)])
    if res2.success:
        lb, ub, vec = np.zeros(NV), np.ones(NV), []
        for v in range(N):
            for c in range(K):
                lb[vid(v, c)] = 1.0
                if milp(c=np.zeros(NV), integrality=np.ones(NV, dtype=int), bounds=Bounds(lb, ub), constraints=cons_opt).success:
                    vec.append(c); break
                lb[vid(v, c)] = 0.0; ub[vid(v, c)] = 0.0
    return f"{opt}|" + "".join(map(str, vec))

def solve_beacon2d(ev):
    cp, sv = ev["control-points.json"], ev["surveys.json"]
    D4 = [(p, s) for p in itertools.permutations([0, 1]) for s in itertools.product([-1, 1], repeat=2)]
    by_fr = defaultdict(list)
    for t in cp["ties"]: by_fr[t["frame"]].append(t)
    ftf, bad_ctrl = {}, []
    for fr, tl in sorted(by_fr.items()):
        for perm, (sx, sy) in D4:
            for sc in cp["scales"]:
                votes = Counter((t["global"][0] - sc*sx*t["local"][perm[0]], t["global"][1] - sc*sy*t["local"][perm[1]]) for t in tl)
                bt, cnt = votes.most_common(1)[0]
                if cnt == cp["valid_per_frame"]:
                    ftf[fr] = (perm, (sx, sy), sc, bt); break
            if fr in ftf: break
        perm, (sx, sy), sc, (tx, ty) = ftf[fr]
        for t in tl:
            if [sc*sx*t["local"][perm[0]] + tx, sc*sy*t["local"][perm[1]] + ty] != t["global"]: bad_ctrl.append(t["id"])
    stations = []
    for st in sv["stations"]:
        perm, (sx, sy), sc, (tx, ty) = ftf[st["frame"]]
        stations.append((st["id"], sc*sx*st["local"][perm[0]] + tx, sc*sy*st["local"][perm[1]] + ty, st["square_range"]))
    lim = sv.get("limit", 2048)
    target_n = sv.get("valid_ranges", sv.get("genuine_ranges"))
    random.seed(1)
    seen = set()
    for _ in range(50000):
        s0, s1, s2 = random.sample(stations, 3)
        _, x0, y0, d0 = s0; _, x1, y1, d1 = s1; _, x2, y2, d2 = s2
        a00, a01, a10, a11 = 2*(x0-x1), 2*(y0-y1), 2*(x0-x2), 2*(y0-y2)
        det = a00*a11 - a01*a10
        if det == 0: continue
        r0 = d1 - d0 - (x1*x1 + y1*y1) + (x0*x0 + y0*y0)
        r1 = d2 - d0 - (x2*x2 + y2*y2) + (x0*x0 + y0*y0)
        px, py = (r0*a11 - r1*a01) / det, (a00*r1 - a10*r0) / det
        ix, iy = int(round(px)), int(round(py))
        if abs(px-ix) > 1e-3 or abs(py-iy) > 1e-3 or abs(ix) > lim or abs(iy) > lim or (ix, iy) in seen: continue
        seen.add((ix, iy))
        m = [sid for sid, gx, gy, d2 in stations if (ix-gx)**2 + (iy-gy)**2 == d2]
        if len(m) == target_n:
            return f"{ix},{iy}|" + ",".join(sorted(bad_ctrl)) + "|" + ",".join(sorted({s[0] for s in stations} - set(m)))
    raise RuntimeError("Beacon2D failed")

def solve_ultrametric(ev):
    data = ev["echo-ranges.json"]
    leaves = sorted(data["leaves"])
    by_p = defaultdict(list)
    for u, v, d in data["replicates"]:
        if u > v: u, v = v, u
        by_p[(u, v)].append(d)
    dist = {}
    for (u, v), vals in by_p.items():
        mode = Counter(vals).most_common(1)[0][0]
        dist[(u, v)] = dist[(v, u)] = mode
    clusters = {l: [l] for l in leaves}
    merges = []
    while len(clusters) > 1:
        cids = list(clusters.keys())
        bh, bp = 10**18, None
        for i in range(len(cids)):
            for j in range(i + 1, len(cids)):
                h = dist[(clusters[cids[i]][0], clusters[cids[j]][0])]
                if h < bh: bh, bp = h, (cids[i], cids[j])
        c1, c2 = bp
        m = sorted(clusters[c1] + clusters[c2])
        merges.append((bh, m))
        del clusters[c1]; del clusters[c2]; clusters[m[0]] = m
    return ";".join(f"{h}:" + ",".join(cl) for h, cl in merges)

def solve_reservoir(ev):
    data = ev["reservoir.json"]
    N, edges, demand = data["nodes"], data["edges"], data["demand"]
    adj, orig_refs = [[] for _ in range(N)], []
    for idx, (pid, u, v, cap, cost) in enumerate(edges):
        fwd = [v, cap, cost, len(adj[v]), idx]
        bwd = [u, 0, -cost, len(adj[u]), -1]
        adj[u].append(fwd); adj[v].append(bwd)
        orig_refs.append((pid, u, cap, cost, fwd))
    S, T, INF, flow, tcost = 0, N - 1, 10**30, 0, 0
    while flow < demand:
        dist, parent, in_q = [INF]*N, [None]*N, [False]*N
        dist[S] = 0; q = [S]; in_q[S] = True; head = 0
        while head < len(q):
            u = q[head]; head += 1; in_q[u] = False
            for ei, (v, cap, cost, _, _) in enumerate(adj[u]):
                if cap > 0 and dist[u] + cost < dist[v]:
                    dist[v] = dist[u] + cost; parent[v] = (u, ei)
                    if not in_q[v]: q.append(v); in_q[v] = True
        add, v = demand - flow, T
        while v != S: u, ei = parent[v]; add = min(add, adj[u][ei][1]); v = u
        v = T
        while v != S:
            u, ei = parent[v]; e = adj[u][ei]; e[1] -= add; adj[v][e[3]][1] += add; v = u
        flow += add; tcost += add * dist[T]
    pos = sorted((pid, cap - fwd[1]) for pid, u, cap, cost, fwd in orig_refs if cap - fwd[1] > 0)
    return f"{tcost}|" + ",".join(f"{pid}:{amt}" for pid, amt in pos)

def solve_mural(ev, raw_ev):
    card = ev["mural-card.json"]
    N = card["size"]
    anchor = card["anchor"]
    thresh = card["threshold"]

    # Load all tiles -> 4 clockwise non-corner edges (T=0, R=1, B=2, L=3), shape (22, 3) int32
    tids = sorted(name.split("/")[1].split(".")[0] for name in raw_ev if name.startswith("tiles/"))
    NT = len(tids)
    tid_idx = {t: i for i, t in enumerate(tids)}

    edges = []  # edges[ti][side] -> np.ndarray (22, 3) int32
    is_dark = []  # is_dark[ti][side] -> bool
    for t in tids:
        raw = base64.b64decode(raw_ev[f"tiles/{t}.ppm"]["base64"])
        im = Image.open(io.BytesIO(raw))
        arr = np.array(im, dtype=np.int32)  # (H, W, 3)
        H, W, _ = arr.shape
        assert H == W == 24
        eT = arr[0, 1:23, :]
        eR = arr[1:23, 23, :]
        eB = arr[23, 22:0:-1, :]
        eL = arr[22:0:-1, 0, :]
        te = [eT, eR, eB, eL]
        edges.append(te)
        is_dark.append([bool(np.all(e <= 6)) for e in te])

    # Precompute compatibility between (t1, orig_s1) and (t2, orig_s2) for non-dark edges
    # compat[t1*4 + s1] = set of (t2*4 + s2)
    flat_edges = np.array([edges[ti][s] for ti in range(NT) for s in range(4)], dtype=np.int32)  # (4*NT, 22, 3)
    flat_edges_rev = flat_edges[:, ::-1, :]
    flat_dark = [is_dark[ti][s] for ti in range(NT) for s in range(4)]

    # Pairwise L1 distance between flat_edges[a] and flat_edges_rev[b]
    # shape (4*NT, 4*NT)
    M = 4 * NT
    dists = np.sum(np.abs(flat_edges[:, None, :, :] - flat_edges_rev[None, :, :, :]), axis=(2, 3))

    # Build oriented states: state = (ti, k) where final side S uses orig side (S - k) % 4
    # Classify states by (T_dark, R_dark, B_dark, L_dark)
    states_by_sig = defaultdict(list)
    for ti in range(NT):
        for k in range(4):
            sig = tuple(is_dark[ti][(S - k) % 4] for S in range(4))
            states_by_sig[sig].append((ti, k))

    # Required dark signature per cell (r, c)
    def cell_sig(r, c):
        return (r == 0, c == N - 1, r == N - 1, c == 0)

    # For fast lookup: right_compat[(ti1, k1)] -> list of (ti2, k2) matching side R(1) to L(3)
    # down_compat[(ti1, k1)] -> list of (ti2, k2) matching side B(2) to T(0)
    # Better: precompute bitmask/boolean matrix on valid oriented states!
    # Also filter anchor at (0, 0)
    cell_cands = [[None] * N for _ in range(N)]
    for r in range(N):
        for c in range(N):
            sig = cell_sig(r, c)
            cands = list(states_by_sig[sig])
            if (r, c) == (0, 0):
                cands = [(ti, k) for ti, k in cands if ti == tid_idx[anchor]]
                assert len(cands) == 1
            else:
                cands = [(ti, k) for ti, k in cands if ti != tid_idx[anchor]]
            cell_cands[r][c] = cands

    # Compatibility helper
    def h_ok(st1, st2):
        ti1, k1 = st1
        ti2, k2 = st2
        if ti1 == ti2: return False
        s1 = (1 - k1) % 4  # Right of st1
        s2 = (3 - k2) % 4  # Left of st2
        return int(dists[ti1 * 4 + s1, ti2 * 4 + s2]) <= thresh

    def v_ok(st1, st2):
        ti1, k1 = st1
        ti2, k2 = st2
        if ti1 == ti2: return False
        s1 = (2 - k1) % 4  # Bottom of st1
        s2 = (0 - k2) % 4  # Top of st2
        return int(dists[ti1 * 4 + s1, ti2 * 4 + s2]) <= thresh

    # Arc consistency (AC-3) pruning on cell_cands
    def ac3(cands_grid, used_mask):
        grid = [[[(ti, k) for ti, k in cands_grid[r][c] if not ((used_mask >> ti) & 1)] if len(cands_grid[r][c]) > 1 else list(cands_grid[r][c])
                 for c in range(N)] for r in range(N)]
        q = deque([(r, c) for r in range(N) for c in range(N)])
        in_q = {(r, c) for r in range(N) for c in range(N)}
        while q:
            r, c = q.popleft()
            in_q.discard((r, c))
            if not grid[r][c]:
                return None
            # Check neighbors
            for dr, dc, fn, rev in [(0, 1, h_ok, False), (0, -1, h_ok, True), (1, 0, v_ok, False), (-1, 0, v_ok, True)]:
                nr, nc = r + dr, c + dc
                if 0 <= nr < N and 0 <= nc < N:
                    old_n = grid[nr][nc]
                    if rev:
                        new_n = [st_n for st_n in old_n if any(fn(st_n, st_c) for st_c in grid[r][c])]
                    else:
                        new_n = [st_n for st_n in old_n if any(fn(st_c, st_n) for st_c in grid[r][c])]
                    if len(new_n) != len(old_n):
                        if not new_n:
                            return None
                        grid[nr][nc] = new_n
                        if (nr, nc) not in in_q:
                            q.append((nr, nc))
                            in_q.add((nr, nc))
        # Also propagate singleton tiles
        changed = True
        while changed:
            changed = False
            for r in range(N):
                for c in range(N):
                    if len(grid[r][c]) == 1:
                        ti = grid[r][c][0][0]
                        if not ((used_mask >> ti) & 1):
                            used_mask |= (1 << ti)
                            for rr in range(N):
                                for cc in range(N):
                                    if (rr, cc) != (r, c):
                                        ng = [st for st in grid[rr][cc] if st[0] != ti]
                                        if len(ng) != len(grid[rr][cc]):
                                            if not ng: return None
                                            grid[rr][cc] = ng
                                            changed = True
            if changed:
                res = ac3(grid, used_mask)
                return res
        return grid, used_mask

    sols = []
    def bt(cands_grid, used_mask):
        res = ac3(cands_grid, used_mask)
        if res is None:
            return
        grid, used_mask = res
        # Find cell with smallest len > 1
        best = None
        for r in range(N):
            for c in range(N):
                L = len(grid[r][c])
                if L > 1 and (best is None or L < best[0]):
                    best = (L, r, c)
        if best is None:
            # Verify all 49 tiles used
            used_t = {grid[r][c][0][0] for r in range(N) for c in range(N)}
            if len(used_t) == NT:
                sols.append([[grid[r][c][0] for c in range(N)] for r in range(N)])
            return
        _, r, c = best
        for st in grid[r][c]:
            ng = [list(row) for row in grid]
            ng[r][c] = [st]
            bt(ng, used_mask)

    bt(cell_cands, 0)
    assert len(sols) == 1, f"Mural sols={len(sols)}"
    sol = sols[0]
    return ",".join(f"{tids[sol[r][c][0]]}:{sol[r][c][1]}" for r in range(N) for c in range(N))

def solve_binary_cal(ev):
    data = ev["binary-calibration.json"]
    W = data["width"]
    traces = data["traces"]
    cap = data["capture"]
    max_f = data["max_faults_per_output_bit"]
    K = W + 1
    x_masks = [x | (1 << W) for x, _ in traces]
    random.seed(7)
    rows_M = []
    c_bits = 0
    for bit in range(W):
        ys = [(y >> bit) & 1 for _, y in traces]
        best_s, best_e = None, 10**9
        for _ in range(1000):
            idxs = random.sample(range(len(traces)), K)
            sol = solve_gf2_k([x_masks[i] for i in idxs], [ys[i] for i in idxs], K)
            if sol is None: continue
            err = sum(1 for i in range(len(traces)) if ((x_masks[i] & sol).bit_count() & 1) != ys[i])
            if err < best_e:
                best_e, best_s = err, sol
                if err <= max_f: break
        assert best_s is not None and best_e <= max_f, f"bit {bit}: err={best_e}"
        rows_M.append(best_s & ((1 << W) - 1))
        if (best_s >> W) & 1:
            c_bits |= (1 << bit)
    # Invert W x W GF(2) matrix
    aug = [rows_M[r] | (1 << (W + r)) for r in range(W)]
    for col in range(W):
        piv = next(r for r in range(col, W) if (aug[r] >> col) & 1)
        aug[col], aug[piv] = aug[piv], aug[col]
        for r in range(W):
            if r != col and ((aug[r] >> col) & 1):
                aug[r] ^= aug[col]
    inv_M = [aug[r] >> W for r in range(W)]
    out = []
    for y in cap:
        yc = y ^ c_bits
        x = sum((1 << i) for i in range(W) if (inv_M[i] & yc).bit_count() & 1)
        out.append(f"{x:05x}")
    return ",".join(out)

def solve_observations(ev, desc):
    obs = ev["observations.json"]
    keys = set(obs.keys())
    # 0. Row-masked boustrophedon pixel grid
    if "rows" in keys and "indices" in keys and "alphabet" in keys:
        rows, idxs, alpha, ans_sha = obs["rows"], obs["indices"], obs["alphabet"], obs["answer_sha256"]
        w = obs["width"]
        h = len(rows)
        nalpha = len(alpha)
        for xor_c in range(nalpha):
            for rev_parity in (1, 0, -1):
                for op in ("xor", "sub", "add"):
                    grid = [None] * h
                    for y, pix, sm in rows:
                        m = sm ^ xor_c
                        row = list(reversed(pix)) if (rev_parity >= 0 and y % 2 == rev_parity) else list(pix)
                        if op == "xor":
                            grid[y] = [p ^ m for p in row]
                        elif op == "sub":
                            grid[y] = [(p - m) % nalpha for p in row]
                        else:
                            grid[y] = [(p + m) % nalpha for p in row]
                    flat_rm = [grid[y][x] for y in range(h) for x in range(w)]
                    flat_cm = [grid[y][x] for x in range(w) for y in range(h)]
                    for flat in (flat_rm, flat_cm):
                        if all(0 <= flat[i] < nalpha for i in idxs):
                            cand = "".join(alpha[flat[i]] for i in idxs)
                            if hashlib.sha256(cand.encode()).hexdigest() == ans_sha:
                                return cand
        raise RuntimeError("Row grid observations failed")
    # 0b. Reference scanline + shifted scan + mirror decoy
    if "scans" in keys and "alphabet" in keys:
        scans, alpha = obs["scans"], obs["alphabet"]
        w = obs["width"]
        ans_sha = obs.get("answer_sha256")
        nalpha = len(alpha)
        for sign in (1, -1):
            chars = []
            for ref, s1, s2 in scans:
                best = None
                for s in (s1, s2):
                    for sym in range(nalpha):
                        sh = sym + 1
                        diff = sum(1 for x in range(w) if s[x] != ref[(x + sign * sh) % w])
                        if best is None or diff < best[0]:
                            best = (diff, sym)
                chars.append(alpha[best[1]])
            cand = "".join(chars)
            if ans_sha is None or hashlib.sha256(cand.encode()).hexdigest() == ans_sha:
                return cand
        raise RuntimeError("Scan shift observations failed")
    # 0c. RGB raster + ordered fiducials LSB parity
    if "rgb" in keys and "fiducials" in keys:
        w, h = obs["width"], obs["height"]
        raw = base64.b64decode(obs["rgb"])
        fids = obs["fiducials"]
        ans_sha = obs["answer_sha256"]
        for swap_xy in (False, True):
            for inv_bit in (0, 1):
                for msb_first in (True, False):
                    bits = []
                    for a, b in fids:
                        x, y = (b, a) if swap_xy else (a, b)
                        off = (y * w + x) * 3
                        r, g, bl = raw[off], raw[off + 1], raw[off + 2]
                        bits.append(((r ^ g ^ bl) & 1) ^ inv_bit)
                    out = bytearray()
                    for i in range(0, len(bits), 8):
                        v = 0
                        for k in range(8):
                            if msb_first:
                                v = (v << 1) | bits[i + k]
                            else:
                                v |= (bits[i + k] << k)
                        out.append(v)
                    try:
                        cand = out.decode("ascii")
                    except UnicodeDecodeError:
                        continue
                    if hashlib.sha256(cand.encode()).hexdigest() == ans_sha:
                        return cand
        raise RuntimeError("RGB fiducials observations failed")
    # 1. Street offsets
    if "constraints" in keys:
        cons, ans_sha = obs["constraints"], obs["answer_sha256"]
        sts = sorted({x for a, b, _ in cons for x in (a, b)})
        si = {s: i for i, s in enumerate(sts)}
        N, M = len(sts), len(cons)
        A_ub, b_ub = np.zeros((2*M, N+M)), np.zeros(2*M)
        for k, (a, b, d) in enumerate(cons):
            ia, ib = si[a], si[b]
            A_ub[k, ib] = 1; A_ub[k, ia] = -1; A_ub[k, N+k] = -1; b_ub[k] = d
            A_ub[M+k, ib] = -1; A_ub[M+k, ia] = 1; A_ub[M+k, N+k] = -1; b_ub[M+k] = -d
        res = linprog(np.concatenate([np.zeros(N), np.ones(M)]), A_ub=A_ub, b_ub=b_ub,
                      bounds=[(0, 0)] + [(None, None)]*(N-1) + [(0, None)]*M, method="highs")
        p = np.rint(res.x[:N]).astype(int)
        asc = [sts[i] for i in np.argsort(p)]
        for cand in (",".join(asc), ",".join(reversed(asc))):
            if hashlib.sha256(cand.encode()).hexdigest() == ans_sha: return cand
        raise RuntimeError("Street offsets failed")
    # 2. 34-bit MITM subset sum
    if "weights" in keys and "sum" in keys and "check" in keys:
        W, tsum, tchk, ans_sha = obs["weights"], obs["sum"], obs["check"], obs["answer_sha256"]
        N = len(W); HALF = N // 2; cubes = [(i + 1)**3 for i in range(N)]
        # Parse target k from desc
        import re
        m_k = re.search(r"exactly (\d+) set bits", desc)
        target_k = int(m_k.group(1)) if m_k else 15
        def build_half(arr_w, arr_c):
            sz = 1 << len(arr_w)
            ws, cs, ks = [0]*sz, [0]*sz, [0]*sz
            for b in range(len(arr_w)):
                bit, wb, cb = 1 << b, arr_w[b], arr_c[b]
                for m in range(bit):
                    ws[m|bit] = ws[m] + wb; cs[m|bit] = cs[m] + cb; ks[m|bit] = ks[m] + 1
            return ws, cs, ks
        wL, cL, kL = build_half(W[:HALF], cubes[:HALF])
        lmap = {(kL[m], wL[m], cL[m]): m for m in range(1 << HALF) if kL[m] <= target_k}
        wR, cR, kR = build_half(W[HALF:], cubes[HALF:])
        for m in range(1 << (N - HALF)):
            nk = target_k - kR[m]
            if 0 <= nk <= HALF:
                key = (nk, tsum - wR[m], tchk - cR[m])
                if key in lmap:
                    fm = lmap[key] | (m << HALF)
                    ans = ",".join(str(i) for i in range(N) if (fm >> i) & 1)
                    if hashlib.sha256(ans.encode()).hexdigest() == ans_sha: return ans
        raise RuntimeError("MITM weights failed")
    # 3. 4-byte VM (assembly, traces, program, terminal)
    if "assembly" in keys and "traces" in keys:
        assembly, traces = obs["assembly"], obs["traces"]
        order = masks = None
        for ord_ in itertools.permutations([0, 1, 2, 3]):
            ms = [Counter(ph[j] ^ lg[ord_[j]] for lg, ph in assembly).most_common(1)[0][0] for j in range(4)]
            bad = [sum(1 for x, y in zip([lg[ord_[j]] ^ ms[j] for j in range(4)], ph) if x != y) for lg, ph in assembly]
            if all(d in (0, 1) for d in bad) and sum(1 for d in bad if d == 1) <= 10:
                order, masks = ord_, ms; break
        def unpack(ins):
            v = [0]*4
            for j in range(4): v[order[j]] = ins[j] ^ masks[j]
            return tuple(v)
        opcodes = sorted({unpack(ins)[0] for _, ins_l, _ in traces for ins in ins_l})
        def ex4(nm, r, a, b, c):
            if nm == "XOR3": r[a] ^= (r[b] ^ r[c])
            elif nm == "ADDSUB": r[a] = (r[a] + r[b] - r[c]) & 0xFF
            elif nm == "ROL": s = r[b] & 7; v = r[a]; r[a] = ((v << s) | (v >> (8 - s))) & 0xFF
            elif nm == "SWAP": r[a], r[b] = r[b], r[a]
        def iv4(nm, r, a, b, c):
            if nm == "XOR3": r[a] ^= (r[b] ^ r[c])
            elif nm == "ADDSUB": r[a] = (r[a] - r[b] + r[c]) & 0xFF
            elif nm == "ROL": s = r[b] & 7; v = r[a]; r[a] = ((v >> s) | (v << (8 - s))) & 0xFF
            elif nm == "SWAP": r[a], r[b] = r[b], r[a]
        opmap = None
        for perm in itertools.permutations(["XOR3", "ADDSUB", "ROL", "SWAP"]):
            om = dict(zip(opcodes, perm))
            ok = True
            for bef, ins_l, aft in traces:
                r = list(bef)
                for ins in ins_l: op, a, b, c = unpack(ins); ex4(om[op], r, a, b, c)
                if r != aft: ok = False; break
            if ok: opmap = om; break
        r = list(obs["terminal"])
        for ins in reversed(obs["program"]): op, a, b, c = unpack(ins); iv4(opmap[op], r, a, b, c)
        ans = bytes(r).hex()
        assert hashlib.sha256(ans.encode()).hexdigest() == obs["answer_sha256"]
        return ans
    # 4. 32-bit affine GF(2) permutation (probes, target, answer_sha256)
    if "target" in keys and "probes" in keys:
        probes, target, ans_sha = obs["probes"], obs["target"], obs["answer_sha256"]
        K = 33
        x_masks = [x | (1 << 32) for x, _ in probes]
        random.seed(99)
        rows_M, c_bits = [], 0
        for bit in range(32):
            ys = [(y >> bit) & 1 for _, y in probes]
            best_s, best_e = None, 10**9
            for _ in range(500):
                idxs = random.sample(range(len(probes)), K)
                sol = solve_gf2_k([x_masks[i] for i in idxs], [ys[i] for i in idxs], K)
                if sol is None: continue
                err = sum(1 for i in range(len(probes)) if ((x_masks[i] & sol).bit_count() & 1) != ys[i])
                if err < best_e: best_e, best_s = err, sol
                if err <= 3: break
            rows_M.append(best_s & ((1 << 32) - 1))
            if (best_s >> 32) & 1: c_bits |= (1 << bit)
        aug = [rows_M[r] | (1 << (32 + r)) for r in range(32)]
        for col in range(32):
            piv = next(r for r in range(col, 32) if (aug[r] >> col) & 1)
            aug[col], aug[piv] = aug[piv], aug[col]
            for r in range(32):
                if r != col and ((aug[r] >> col) & 1): aug[r] ^= aug[col]
        inv_M = [aug[r] >> 32 for r in range(32)]
        out = bytearray()
        for y in target:
            yc = y ^ c_bits
            x = sum((1 << i) for i in range(32) if (inv_M[i] & yc).bit_count() & 1)
            out.extend(struct.pack("<I", x))
        ans = out.decode("ascii")
        assert hashlib.sha256(ans.encode()).hexdigest() == ans_sha
        return ans
    # 5. Affine cell update machine or 1D affine bijection
    if "p" in keys and "probes" in keys and "program" in keys:
        P, probes, prog, term, ans_sha = obs["p"], obs["probes"], obs["program"], obs["terminal"], obs["answer_sha256"]
        if isinstance(term, int):
            by_l = defaultdict(list)
            for lbl, x, y in probes: by_l[lbl].append((x, y))
            maps = {}
            for lbl, pts in by_l.items():
                votes = Counter()
                for i in range(len(pts)):
                    for j in range(i + 1, len(pts)):
                        x1, y1 = pts[i]; x2, y2 = pts[j]
                        if x1 == x2: continue
                        a = ((y2 - y1) * pow((x2 - x1) % P, -1, P)) % P
                        votes[(a, (y1 - a * x1) % P)] += 1
                maps[lbl] = votes.most_common(1)[0][0]
            cur = term
            for lbl in reversed(prog): a, b = maps[lbl]; cur = ((cur - b) * pow(a, -1, P)) % P
            ans = str(cur)
            assert hashlib.sha256(ans.encode()).hexdigest() == ans_sha
            return ans
        else:
            N = len(term)
            by_l = defaultdict(list)
            for lbl, bef, aft in probes: by_l[lbl].append((bef, aft))
            rules = {}
            for lbl, pl in by_l.items():
                i = Counter(idx for bef, aft in pl for idx in range(N) if bef[idx] != aft[idx]).most_common(1)[0][0]
                best = None
                for j in range(N):
                    if j == i: continue
                    votes = Counter()
                    for p1 in range(len(pl)):
                        b1, a1 = pl[p1]; x1, d1 = b1[j], (a1[i] - b1[i]) % P
                        for p2 in range(p1 + 1, len(pl)):
                            b2, a2 = pl[p2]; x2, d2 = b2[j], (a2[i] - b2[i]) % P
                            if x1 == x2: continue
                            a = ((d2 - d1) * pow((x2 - x1) % P, -1, P)) % P
                            if a: votes[(a, (d1 - a * x1) % P)] += 1
                    if votes:
                        a, b = votes.most_common(1)[0][0]
                        ex = sum(1 for bef, aft in pl if [((bef[k] + a*bef[j] + b) % P if k == i else bef[k]) for k in range(N)] == aft)
                        if best is None or ex > best[0]: best = (ex, j, a, b)
                _, j, a, b = best
                rules[lbl] = (i, j, a, b)
            cur = list(term)
            for lbl in reversed(prog): i, j, a, b = rules[lbl]; cur[i] = (cur[i] - a * cur[j] - b) % P
            ans = ",".join(map(str, cur))
            assert hashlib.sha256(ans.encode()).hexdigest() == ans_sha
            return ans
    # 6. Sparse quadratic polynomial over F_p (e.g. F257)
    if "p" in keys and "probes" in keys and "answer_sha256" in keys and isinstance(obs["probes"][0][0], list):
        P, probes, ans_sha = obs["p"], obs["probes"], obs["answer_sha256"]
        nvars = len(probes[0][0])
        K = 1 + nvars + nvars * (nvars - 1) // 2
        mat = []
        ys = []
        for xs, y in probes:
            row = [1] + list(xs) + [(xs[i]*xs[j]) % P for i in range(nvars) for j in range(i+1, nvars)]
            mat.append(row); ys.append(y % P)
        # Use fast C RANSAC helper
        dat_path = os.path.join(OUT_DIR, "quad_data.txt")
        with open(dat_path, "w") as f:
            f.write(f"{len(probes)} {K} {P} {1+nvars}\n")
            for r, y in zip(mat, ys): f.write(" ".join(map(str, r)) + f" {y}\n")
        c_path = os.path.join(OUT_DIR, "quad_solve.c")
        bin_path = os.path.join(OUT_DIR, "quad_solve")
        with open(c_path, "w") as f:
            f.write(r"""
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
static int inv_tbl[1024], A_all[256][64], Y_all[256], N, K, P, CSTART;
static uint64_t rng_state = 0x9e3779b97f4a7c15ULL;
static inline uint64_t xorshift64(void){ uint64_t x=rng_state; x^=x<<13; x^=x>>7; x^=x<<17; return rng_state=x; }
int main(int argc, char **argv){
    FILE *f=fopen(argv[1],"r"); fscanf(f,"%d %d %d %d",&N,&K,&P,&CSTART);
    for(int i=0;i<N;i++){ for(int j=0;j<K;j++) fscanf(f,"%d",&A_all[i][j]); fscanf(f,"%d",&Y_all[i]); }
    fclose(f);
    for(int a=1;a<P;a++) for(int b=1;b<P;b++) if((a*b)%P==1){ inv_tbl[a]=b; break; }
    int perm[256], M[64][65], sol[64];
    for(int i=0;i<N;i++) perm[i]=i;
    int best_bad=N;
    for(long long it=0;it<2000000;it++){
        for(int i=0;i<K;i++){
            int j=i+(int)(xorshift64()%(N-i)); int t=perm[i]; perm[i]=perm[j]; perm[j]=t;
            int idx=perm[i]; for(int c=0;c<K;c++) M[i][c]=A_all[idx][c]; M[i][K]=Y_all[idx];
        }
        int ok=1;
        for(int col=0;col<K;col++){
            int piv=-1; for(int r=col;r<K;r++) if(M[r][col]){ piv=r; break; }
            if(piv<0){ ok=0; break; }
            if(piv!=col) for(int c=col;c<=K;c++){ int t=M[col][c]; M[col][c]=M[piv][c]; M[piv][c]=t; }
            int iv=inv_tbl[M[col][col]];
            for(int c=col;c<=K;c++) M[col][c]=(M[col][c]*iv)%P;
            for(int r=col+1;r<K;r++){
                int fv=M[r][col]; if(!fv) continue;
                for(int c=col;c<=K;c++){ int v=(M[r][c]-fv*M[col][c])%P; if(v<0) v+=P; M[r][c]=v; }
            }
        }
        if(!ok) continue;
        for(int r=K-1;r>=0;r--){
            int v=M[r][K]; for(int c=r+1;c<K;c++) v-=M[r][c]*sol[c];
            v%=P; if(v<0) v+=P; sol[r]=v;
        }
        int bad=0;
        for(int i=0;i<N;i++){
            int s=0; for(int c=0;c<K;c++) s+=A_all[i][c]*sol[c];
            if(s%P!=Y_all[i]){ bad++; if(bad>25) break; }
        }
        if(bad<=25){
            printf("FOUND %d:", bad);
            for(int c=0;c<K;c++) printf(" %d", sol[c]);
            printf("\n");
            return 0;
        }
    }
    return 2;
}
""")
        subprocess.run(["gcc", "-O3", c_path, "-o", bin_path], check=True)
        out = subprocess.check_output([bin_path, dat_path], text=True).strip()
        coeffs = [int(x) for x in out.split(":")[1].split()]
        ans = ",".join(map(str, coeffs))
        assert hashlib.sha256(ans.encode()).hexdigest() == ans_sha
        return ans
    return None

def solve_rack_shards(ev, raw_ev):
    card = ev["rack-card.json"]
    P = card["field"]
    deg = card["degree"]
    tag_len = card["classification_tag_bytes"]
    ncols = card["value_columns"]
    n_corrupt = card["corrupt_per_group"]
    k = deg + 1

    groups = defaultdict(list)
    for name, e in raw_ev.items():
        if name == "rack-card.json":
            continue
        raw = base64.b64decode(e["base64"])
        tag = raw[:tag_len]
        x = raw[tag_len]
        vals = struct.unpack(f">{ncols}H", raw[tag_len + 1 : tag_len + 1 + 2 * ncols])
        groups[tag].append((name, x, vals))

    chunks = {}
    bad_names = []
    for tag, items in groups.items():
        m = len(items)
        found = None
        for bad_idx in itertools.combinations(range(m), n_corrupt):
            bad_set = set(bad_idx)
            clean = [items[i] for i in range(m) if i not in bad_set]
            base = clean[:k]
            rest = clean[k:]
            V = [[pow(it[1], d, P) for d in range(k)] for it in base]
            Vinv = inv_matrix_mod(V, P)
            y0 = [it[2][0] for it in base]
            c0 = [sum(Vinv[r][j] * y0[j] for j in range(k)) % P for r in range(k)]
            ok = True
            for it in rest:
                xv = it[1]
                val = 0
                xp = 1
                for coeff in c0:
                    val = (val + coeff * xp) % P
                    xp = (xp * xv) % P
                if val != it[2][0]:
                    ok = False
                    break
            if not ok:
                continue
            C = [[0] * ncols for _ in range(k)]
            for col in range(ncols):
                yc = [it[2][col] for it in base]
                cc = [sum(Vinv[r][j] * yc[j] for j in range(k)) % P for r in range(k)]
                for r in range(k):
                    C[r][col] = cc[r]
                for it in rest:
                    xv = it[1]
                    val = 0
                    xp = 1
                    for coeff in cc:
                        val = (val + coeff * xp) % P
                        xp = (xp * xv) % P
                    if val != it[2][col]:
                        ok = False
                        break
                if not ok:
                    break
                for bi in bad_idx:
                    it = items[bi]
                    xv = it[1]
                    val = 0
                    xp = 1
                    for coeff in cc:
                        val = (val + coeff * xp) % P
                        xp = (xp * xv) % P
                    if val == it[2][col]:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                continue
            if any(C[r][col] >= 256 for r in range(k) for col in range(ncols)):
                continue
            frame = bytes(C[r][col] for r in range(k) for col in range(ncols))
            cidx = frame[0]
            clen = frame[1]
            if 2 + clen + 4 > len(frame):
                continue
            crc_exp = struct.unpack(">I", frame[2 + clen : 6 + clen])[0]
            crc_got = zlib.crc32(frame[: 2 + clen]) & 0xFFFFFFFF
            if crc_got != crc_exp:
                continue
            if any(b != 0 for b in frame[6 + clen :]):
                continue
            text = frame[2 : 2 + clen].decode("ascii")
            found = (cidx, text, [items[bi][0] for bi in bad_idx])
            break
        assert found is not None, f"Failed group {tag}"
        cidx, text, bnames = found
        chunks[cidx] = text
        bad_names.extend(bnames)

    full_text = "".join(chunks[i] for i in sorted(chunks))
    return [
        full_text + "|" + ",".join(sorted(os.path.splitext(os.path.basename(n))[0] for n in bad_names)),
        full_text + "|" + ",".join(sorted(os.path.basename(n) for n in bad_names)),
        full_text + "|" + ",".join(sorted(bad_names)),
    ]

def solve_interaction_samples(ev):
    data = ev["samples.json"]
    nf = data["features"]
    bound = data["bound"]
    n_bad = data["corrupt_rows"]
    rows = data["rows"]
    n = len(rows)
    y = np.array([r["output"] for r in rows], dtype=np.int64)
    feats = [r["features"] for r in rows]
    ids = [r["id"] for r in rows]

    rng = random.Random(42)
    for a in range(nf):
        for b in range(a + 1, nf):
            X = np.array([[1] + f + [f[a] * f[b]] for f in feats], dtype=np.float64)
            X_int = np.array([[1] + f + [f[a] * f[b]] for f in feats], dtype=np.int64)
            k = nf + 2
            # Try L1 regression first (minimizing sum |y - X w| via linprog)
            # Variables: w (k), t (n) >= 0; X w - t <= y, -X w - t <= -y
            c_obj = np.concatenate([np.zeros(k), np.ones(n)])
            A_ub = np.vstack([
                np.hstack([X, -np.eye(n)]),
                np.hstack([-X, -np.eye(n)]),
            ])
            b_ub = np.concatenate([y.astype(np.float64), -y.astype(np.float64)])
            bounds = [(-bound, bound)] * k + [(0, None)] * n
            res = linprog(c_obj, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")
            cand_ws = []
            if res.success:
                w0 = np.rint(res.x[:k]).astype(np.int64)
                cand_ws.append(w0)
            for w in cand_ws:
                if w[-1] != 0 and np.all(np.abs(w) <= bound):
                    pred = X_int @ w
                    bad_idx = [i for i in range(n) if pred[i] != y[i]]
                    if len(bad_idx) == n_bad:
                        bad_ids = sorted(ids[i] for i in bad_idx)
                        return f"{a},{b}|{','.join(map(str, w.tolist()))}|{','.join(bad_ids)}"
            # Fallback: RANSAC sampling k rows
            for _ in range(1500):
                idxs = rng.sample(range(n), k)
                subX = X[idxs]
                try:
                    w_f = np.linalg.solve(subX, y[idxs].astype(np.float64))
                except np.linalg.LinAlgError:
                    continue
                w = np.rint(w_f).astype(np.int64)
                if w[-1] == 0 or np.any(np.abs(w) > bound):
                    continue
                pred = X_int @ w
                bad_idx = [i for i in range(n) if pred[i] != y[i]]
                if len(bad_idx) == n_bad:
                    bad_ids = sorted(ids[i] for i in bad_idx)
                    return f"{a},{b}|{','.join(map(str, w.tolist()))}|{','.join(bad_ids)}"
    raise RuntimeError("No interaction model found")

def solve_register_match(ev):
    left_recs = ev["left-register.json"]["records"]
    right_data = ev["right-register.json"]
    right_recs = right_data["records"]
    cal = right_data["calibration"]
    cal_faults = right_data["calibration_faults"]
    rec_faults = right_data["record_faults_per_signature"]
    d = len(left_recs[0]["signature"])

    # Determine (perm[j], sign[j], offset[j]) for each output axis j
    found_tf = None
    for perm in itertools.permutations(range(d)):
        # For each output axis j, find best (sign, offset)
        axis_opts = []
        ok_perm = True
        for j in range(d):
            i = perm[j]
            best = None
            for s in (-1, 1):
                cnt = Counter(v[j] - s * u[i] for u, v in cal)
                off, votes = cnt.most_common(1)[0]
                if best is None or votes > best[0]:
                    best = (votes, s, off)
            if best[0] < len(cal) - cal_faults:
                ok_perm = False
                break
            axis_opts.append((best[1], best[2]))
        if not ok_perm:
            continue
        exact_cal = sum(
            1 for u, v in cal
            if all(axis_opts[j][0] * u[perm[j]] + axis_opts[j][1] == v[j] for j in range(d))
        )
        if exact_cal >= len(cal) - cal_faults:
            found_tf = (perm, [x[0] for x in axis_opts], [x[1] for x in axis_opts])
            break
    assert found_tf is not None, "Could not infer axis transform"
    perm, signs, offsets = found_tf

    pairs = []
    used_right = set()
    for lr in left_recs:
        u = lr["signature"]
        t = [signs[j] * u[perm[j]] + offsets[j] for j in range(d)]
        matches = []
        for rr in right_recs:
            v = rr["signature"]
            diff = sum(1 for j in range(d) if t[j] != v[j])
            if diff <= rec_faults:
                matches.append(rr["id"])
        assert len(matches) == 1, f"Non-unique match for {lr['id']}: {matches}"
        rid = matches[0]
        assert rid not in used_right
        used_right.add(rid)
        pairs.append((lr["id"], rid))

    pairs.sort(key=lambda x: x[0])
    return ",".join(f"{l}:{r}" for l, r in pairs)

def solve_qap_placement(ev):
    data = ev["placement.json"]
    dist = data["distance"]
    place = data["placement"]
    inter = data["interaction"]
    n = len(place)
    dat_path = os.path.join(OUT_DIR, "qap_data.txt")
    c_path = os.path.join(OUT_DIR, "qap_solve.c")
    bin_path = os.path.join(OUT_DIR, "qap_solve")
    with open(dat_path, "w") as f:
        f.write(f"{n}\n")
        for row in dist:
            f.write(" ".join(map(str, row)) + "\n")
        for row in place:
            f.write(" ".join("-1" if v is None else str(v) for v in row) + "\n")
        for row in inter:
            f.write(" ".join(map(str, row)) + "\n")
    with open(c_path, "w") as f:
        f.write(r"""
#include <stdio.h>
#include <stdlib.h>
#include <limits.h>

static int N;
static int dist[16][16], place[16][16], inter[16][16];
static int ord[16], assign_site[16], best_assign[16];
static int best_cost = INT_MAX, best_cnt = 0;

static void dfs(int depth, int used_mask, int cur_cost) {
    if (cur_cost > best_cost) return;
    if (depth == N) {
        if (cur_cost < best_cost) {
            best_cost = cur_cost;
            best_cnt = 1;
            for (int i = 0; i < N; i++) best_assign[ord[i]] = assign_site[i];
        } else if (cur_cost == best_cost) {
            best_cnt++;
        }
        return;
    }
    /* Compute admissible lower bound for remaining instruments */
    int lb = cur_cost;
    for (int d = depth; d < N; d++) {
        int u = ord[d];
        int mn = INT_MAX;
        for (int s = 0; s < N; s++) {
            if ((used_mask & (1 << s)) || place[u][s] < 0) continue;
            int c = place[u][s];
            for (int p = 0; p < depth; p++) {
                int w = inter[u][ord[p]];
                if (w) c += w * dist[s][assign_site[p]];
            }
            if (c < mn) mn = c;
        }
        if (mn == INT_MAX) return;
        lb += mn;
        if (lb > best_cost) return;
    }
    int u = ord[depth];
    /* Order candidate sites by immediate incremental cost */
    int cands[16], costs[16], nc = 0;
    for (int s = 0; s < N; s++) {
        if ((used_mask & (1 << s)) || place[u][s] < 0) continue;
        int c = place[u][s];
        for (int p = 0; p < depth; p++) {
            int w = inter[u][ord[p]];
            if (w) c += w * dist[s][assign_site[p]];
        }
        cands[nc] = s;
        costs[nc] = c;
        nc++;
    }
    for (int i = 0; i < nc; i++) {
        for (int j = i + 1; j < nc; j++) {
            if (costs[j] < costs[i]) {
                int t = costs[i]; costs[i] = costs[j]; costs[j] = t;
                t = cands[i]; cands[i] = cands[j]; cands[j] = t;
            }
        }
    }
    for (int i = 0; i < nc; i++) {
        assign_site[depth] = cands[i];
        dfs(depth + 1, used_mask | (1 << cands[i]), cur_cost + costs[i]);
    }
}

int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "r");
    fscanf(f, "%d", &N);
    for (int i = 0; i < N; i++) for (int j = 0; j < N; j++) fscanf(f, "%d", &dist[i][j]);
    for (int i = 0; i < N; i++) for (int j = 0; j < N; j++) fscanf(f, "%d", &place[i][j]);
    for (int i = 0; i < N; i++) for (int j = 0; j < N; j++) fscanf(f, "%d", &inter[i][j]);
    fclose(f);
    int deg[16];
    for (int i = 0; i < N; i++) {
        ord[i] = i;
        int cnt = 0;
        for (int s = 0; s < N; s++) if (place[i][s] >= 0) cnt++;
        deg[i] = cnt;
    }
    for (int i = 0; i < N; i++) {
        for (int j = i + 1; j < N; j++) {
            if (deg[ord[j]] < deg[ord[i]]) {
                int t = ord[i]; ord[i] = ord[j]; ord[j] = t;
            }
        }
    }
    dfs(0, 0, 0);
    printf("%d %d", best_cost, best_cnt);
    for (int i = 0; i < N; i++) printf(" %d", best_assign[i]);
    printf("\n");
    return 0;
}
""")
    subprocess.run(["gcc", "-O3", c_path, "-o", bin_path], check=True)
    out = subprocess.check_output([bin_path, dat_path], text=True).strip()
    parts = [int(x) for x in out.split()]
    best_cost, best_cnt = parts[0], parts[1]
    assign = parts[2:]
    assert best_cnt == 1, f"Non-unique optimum: {best_cnt}"
    # Double check cost in Python
    chk = sum(place[i][assign[i]] for i in range(n))
    for i in range(n):
        for j in range(i + 1, n):
            chk += inter[i][j] * dist[assign[i]][assign[j]]
    assert chk == best_cost
    return ",".join(map(str, assign)) + f"|{best_cost}"

def solve_ppm_film(ev, raw_ev, desc):
    import re
    card = ev["card.json"]
    w, h = card["width"], card["height"]
    size = card["size"]
    sha = card["archive_sha256"]
    shifts = card["row_left_shifts"]
    protos = [(c["nibble"], sorted(c["samples"])[len(c["samples"]) // 2]) for c in card["calibration"]]
    img = Image.open(io.BytesIO(base64.b64decode(raw_ev["film.ppm"]["base64"])))
    arr = np.array(img)
    assert arr.shape[0] == h and arr.shape[1] == w
    reds = arr[:, :, 0].astype(int)

    def map_red(v):
        return min(protos, key=lambda p: abs(v - p[1]))[0]

    for sign in (-1, 1):
        nibs = []
        for y in range(h):
            s = shifts[y] % w
            row = reds[y]
            for x in range(w):
                orig_val = row[(x + sign * s) % w]
                nibs.append(map_red(int(orig_val)))
        raw_bytes = bytes((nibs[2 * i] << 4) | nibs[2 * i + 1] for i in range(size))
        if hashlib.sha256(raw_bytes).hexdigest() == sha:
            m = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", desc)
            ln, off = int(m.group(1)), int(m.group(2))
            return raw_bytes[off : off + ln].decode("ascii")
    raise RuntimeError("PPM film sha256 mismatch")

def solve_phase_mesh(ev):
    data = ev["phase-mesh.json"]
    P = data["modulus"]
    anchor_node, anchor_val = data["anchor"]
    nodes = data["nodes"]
    n = len(nodes)
    idx = {nm: i for i, nm in enumerate(nodes)}
    d = [[None] * n for _ in range(n)]
    for i in range(n):
        d[i][i] = 0
    readings = data["readings"]
    for r in readings:
        ia, ib, dv = idx[r["a"]], idx[r["b"]], r["delta"] % P
        d[ia][ib] = dv
        d[ib][ia] = (-dv) % P

    # Initialize phases relative to anchor via 2-hop voting
    root = idx[anchor_node]
    rel = [0] * n
    for v in range(n):
        if v == root:
            continue
        votes = Counter()
        if d[root][v] is not None:
            votes[d[root][v]] += 1
        for w in range(n):
            if w != root and w != v and d[root][w] is not None and d[w][v] is not None:
                votes[(d[root][w] + d[w][v]) % P] += 1
        rel[v] = votes.most_common(1)[0][0]

    # Refine via iterative majority voting over all incident edges
    for _ in range(10):
        changed = False
        new_rel = list(rel)
        for v in range(n):
            votes = Counter((rel[u] + d[u][v]) % P for u in range(n) if u != v and d[u][v] is not None)
            best_val = votes.most_common(1)[0][0]
            if best_val != rel[v]:
                new_rel[v] = best_val
                changed = True
        rel = new_rel
        if not changed:
            break

    shift = (anchor_val - rel[root]) % P
    phase = [(x + shift) % P for x in rel]
    assert phase[root] == anchor_val

    # Verify unambiguous majority at every node
    for v in range(n):
        votes = Counter((phase[u] + d[u][v]) % P for u in range(n) if u != v and d[u][v] is not None)
        top2 = votes.most_common(2)
        assert top2[0][0] == phase[v] and (len(top2) == 1 or top2[0][1] > top2[1][1] * 2), f"Ambiguous node {nodes[v]}: {top2}"

    bad_ids = sorted(
        r["id"] for r in readings
        if (phase[idx[r["b"]]] - phase[idx[r["a"]]]) % P != r["delta"] % P
    )
    return ",".join(map(str, phase)) + "|" + ",".join(bad_ids)

def solve_inscriptions(ev):
    data = ev["inscriptions.json"]
    alpha = data["alphabet"]
    L = data["original_length"]
    recs = data["records"]

    def edit_dist(a, b):
        la, lb = len(a), len(b)
        dp = list(range(lb + 1))
        for i in range(1, la + 1):
            ndp = [i] + [0] * lb
            ca = a[i - 1]
            for j in range(1, lb + 1):
                cost = 0 if ca == b[j - 1] else 1
                ndp[j] = min(dp[j] + 1, ndp[j - 1] + 1, dp[j - 1] + cost)
            dp = ndp
        return dp[lb]

    def check_cand(s, copies, crc):
        if (zlib.crc32(s.encode("ascii")) & 0xFFFFFFFF) != crc:
            return False
        return all(edit_dist(s, c) <= 2 for c in copies)

    out = {}
    for rec in recs:
        idx = rec["index"]
        copies = rec["copies"]
        crc = rec["crc32"]
        # Initial estimate: left half from prefix, right half from suffix
        S = []
        for i in range(L):
            if i < L // 2:
                cnt = Counter(c[i] for c in copies if i < len(c))
            else:
                cnt = Counter(c[len(c) - (L - i)] for c in copies if len(c) - (L - i) >= 0)
            S.append(cnt.most_common(1)[0][0])

        # Iterative alignment + consensus
        for _ in range(8):
            aligned = []
            for c in copies:
                if len(c) == L + 1:
                    best = None
                    for p in range(L + 1):
                        cand = c[:p] + c[p + 1 :]
                        d = sum(1 for i in range(L) if cand[i] != S[i])
                        if best is None or d < best[0]:
                            best = (d, cand)
                    aligned.append(best[1])
                elif len(c) == L - 1:
                    best = None
                    for p in range(L):
                        d = sum(1 for i in range(p) if c[i] != S[i]) + sum(1 for i in range(p, L - 1) if c[i] != S[i + 1])
                        if best is None or d < best[0]:
                            best = (d, c[:p] + "?" + c[p:])
                    aligned.append(best[1])
                else:
                    aligned.append(c[:L].ljust(L, "?"))
            new_S = []
            for i in range(L):
                cnt = Counter(a[i] for a in aligned if a[i] != "?")
                new_S.append(cnt.most_common(1)[0][0])
            if new_S == S:
                break
            S = new_S

        cand = "".join(S)
        found = None
        if check_cand(cand, copies, crc):
            found = cand
        else:
            # Try single-character repairs
            for i in range(L):
                for ch in alpha:
                    if ch == S[i]:
                        continue
                    t = cand[:i] + ch + cand[i + 1 :]
                    if check_cand(t, copies, crc):
                        found = t
                        break
                if found:
                    break
        if found is None:
            # Try 2-character repairs on uncertain positions
            pos_opts = []
            for i in range(L):
                cnt = Counter(a[i] for a in aligned if a[i] != "?")
                if cnt.most_common(1)[0][1] < len(copies) - 2:
                    pos_opts.append(i)
            for i, j in itertools.combinations(pos_opts, 2):
                for c1 in alpha:
                    for c2 in alpha:
                        t = list(S)
                        t[i] = c1
                        t[j] = c2
                        ts = "".join(t)
                        if check_cand(ts, copies, crc):
                            found = ts
                            break
                    if found:
                        break
                if found:
                    break
        assert found is not None, f"Failed inscription {idx}, consensus={cand}"
        out[idx] = found

    return "".join(out[i] for i in sorted(out))

def dispatch(page_obj):
    raw_ev = {e["name"]: e for e in page_obj["evidence"]}
    ev = {e["name"]: e["json"] for e in page_obj["evidence"] if "json" in e}
    names = set(raw_ev.keys())
    desc = page_obj["description"]

    if "rack-card.json" in names:
        return "rack_shards", solve_rack_shards(ev, raw_ev)
    if names == {"samples.json"} and "rows" in ev["samples.json"] and "corrupt_rows" in ev["samples.json"]:
        return "interaction_samples", solve_interaction_samples(ev)
    if names == {"left-register.json", "right-register.json"}:
        return "register_match", solve_register_match(ev)
    if names == {"placement.json"}:
        return "qap_placement", solve_qap_placement(ev)
    if names == {"card.json", "film.ppm"}:
        return "ppm_film", solve_ppm_film(ev, raw_ev, desc)
    if names == {"phase-mesh.json"}:
        return "phase_mesh", solve_phase_mesh(ev)
    if names == {"inscriptions.json"}:
        return "inscriptions", solve_inscriptions(ev)

    if names == {"calibration.json", "instrument-a.json", "instrument-b.json"}:
        return "affine_ab", solve_affine_ab(ev)
    if names == {"labyrinth.json"}:
        return "labyrinth", solve_labyrinth(ev)
    if names == {"telegraph.json"}:
        return "telegraph", solve_telegraph(ev)
    if names == {"calibration.json", "program.json"}:
        return "vm_plain", solve_vm_plain(ev)
    if names == {"assembler-fixtures.json", "compound-traces.json", "program.bin", "terminal.json"}:
        return "vm_packed", solve_vm_packed(ev, raw_ev)
    if names == {"compound-traces.json", "recording.json"}:
        return "mealy", solve_mealy(ev)
    if names == {"impulse-calibration.json", "shuffled-ring.json"}:
        return "fir", solve_fir(ev)
    if names == {"loom.json"}:
        return "loom", solve_loom(ev)
    if names == {"projection.json"}:
        return "projection", solve_projection(ev)
    if names == {"parity-card.json"}:
        return "parity_card", solve_parity_card(ev)
    if names == {"logic-samples.json"}:
        return "logic_samples", solve_logic_samples(ev)
    if names == {"fractional.json"}:
        return "fractional", solve_fractional(ev)
    if names == {"calibration.json", "capture.json"}:
        return "f31_cbc", solve_f31_cbc(ev)
    if names == {"recurrence.json"}:
        return "recurrence", solve_recurrence(ev)
    if names == {"recording.wav", "terminal-card.json", "training.wav"}:
        return "dual_tone", solve_dual_tone(ev, raw_ev)
    if names == {"damaged-clues.json"}:
        return "nonogram", solve_nonogram(ev)
    if names == {"cages.json"}:
        return "cages", solve_cages(ev)
    if names == {"foundry.json"}:
        return "foundry", solve_foundry(ev)
    if names == {"beacon-ranges.json", "relative-control.json"}:
        return "beacon3d", solve_beacon3d(ev)
    if names == {"inventory.json"}:
        return "inventory", solve_inventory(ev)
    if names == {"gate-experiments.json", "network.json"}:
        return "gate_network", solve_gate_network(ev)
    if names == {"network.json"}:
        return "graph_probes", solve_graph_probes(ev)
    if names == {"partition.json"}:
        return "partition", solve_partition(ev)
    if names == {"clouds.json"}:
        return "clouds", solve_clouds(ev)
    if names == {"preferences.json"}:
        return "preferences", solve_preferences(ev)
    if names == {"itinerary.json"}:
        return "itinerary", solve_itinerary(ev)
    if names == {"spectrum-graph.json"}:
        return "spectrum", solve_spectrum(ev)
    if names == {"control-points.json", "surveys.json"}:
        return "beacon2d", solve_beacon2d(ev)
    if names == {"echo-ranges.json"}:
        return "ultrametric", solve_ultrametric(ev)
    if names == {"reservoir.json"}:
        return "reservoir", solve_reservoir(ev)
    if "mural-card.json" in names:
        return "mural", solve_mural(ev, raw_ev)
    if names == {"binary-calibration.json"}:
        return "binary_cal", solve_binary_cal(ev)
    if names == {"observations.json"}:
        ans = solve_observations(ev, desc)
        if ans is not None:
            return "observations", ans
    return None, None

if __name__ == "__main__":
    meta, nb, pages = load_meta()
    # Find highest unlocked page in PAGES_DIR
    cur_p = 1
    while os.path.exists(os.path.join(PAGES_DIR, f"page_{cur_p+1:02d}.json")):
        cur_p += 1
    print(f"Starting from page {cur_p}...")
    while cur_p <= 20:
        with open(os.path.join(PAGES_DIR, f"page_{cur_p:02d}.json")) as f:
            pobj = json.load(f)
        kind, ans = dispatch(pobj)
        if ans is None:
            print(f"\n=== UNHANDLED PAGE {cur_p} ===")
            print("Description:", pobj["description"])
            for e in pobj["evidence"]:
                print("Evidence:", e["name"], list(e.keys()), (f"b64 len={len(e['base64'])}" if "base64" in e else str(e.get("json"))[:1200]))
            break
        cands = ans if isinstance(ans, list) else [ans]
        nxt_str = None
        used_ans = None
        last_err = None
        for cand in cands:
            try:
                nxt_str = decrypt_page(nb, pages, cur_p + 1, cand)
                used_ans = cand
                break
            except Exception as ex:
                last_err = ex
        if nxt_str is None:
            raise last_err
        print(f"Page {cur_p:2d} [{kind}]: ans={used_ans[:90]}{'...' if len(used_ans)>90 else ''}")
        if cur_p + 1 == 21:
            print("\n=== PAGE 21 (FINAL FLAG) ===")
            print(nxt_str)
            break
        with open(os.path.join(PAGES_DIR, f"page_{cur_p+1:02d}.json"), "w") as f:
            f.write(nxt_str)
        cur_p += 1
