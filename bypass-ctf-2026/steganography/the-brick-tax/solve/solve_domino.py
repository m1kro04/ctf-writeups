import os
import hashlib
import hmac
import json
import struct
import zlib
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "brick"))

base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brick")
c = np.load(f"{base}/comb.npy")
wall_data = json.load(open(f"{base}/wall_solution.json"))
sol = wall_data["grid"]
rec = wall_data["receipt"]

y0, x0 = 72, 56
raw_stones = [c[y0+24*r:y0+24*(r+1), x0+24*col:x0+24*(col+1)] for r in range(10) for col in range(10)]

def d4_transforms(arr):
    res = []
    for k in range(4):
        r = np.rot90(arr, k)
        res.append(r)
        res.append(np.fliplr(r))
    return res

def hamming_encode(val11):
    bits = [0] * 16
    data_pos = [3,5,6,7,9,10,11,12,13,14,15]
    for i, pos in enumerate(data_pos):
        bits[pos] = (val11 >> i) & 1
    for p in [1, 2, 4, 8]:
        par = 0
        for pos in range(1, 16):
            if pos != p and (pos & p):
                par ^= bits[pos]
        bits[p] = par
    return np.array(bits[1:], dtype=np.int16)

codebook = [0, 3, 5, 6, 8, 11, 13, 14, 17]
cb_cws = {v: hamming_encode(v) for v in codebook}
cb_val_to_idx = {v: i for i, v in enumerate(codebook)}

stones = []
for idx, st in enumerate(raw_stones):
    frame = np.concatenate([st[2, 2:22], st[21, 2:22], st[2:22, 2], st[2:22, 21]])
    bg = int(np.bincount(frame).argmax())
    edges_all = np.concatenate([st[0, :], st[23, :], st[:, 0], st[:, 23]])
    dot = [int(v) for v in np.unique(edges_all) if v != bg][0]
    tr = [t for t in d4_transforms(st) if t[22, 1] == bg and t[22, 22] == dot][0]
    c3, c2, c1, c0 = int(tr[1,1]), int(tr[1,22]), int(tr[22,22]), int(tr[22,1])
    inv_map = np.zeros(4, dtype=np.int16)
    inv_map[c0] = 0; inv_map[c1] = 1; inv_map[c2] = 2; inv_map[c3] = 3
    can = inv_map[tr]
    edge_vecs = [can[0, 4:19], can[4:19, 0], can[23, 4:19], can[4:19, 23]] # N, W, S, E
    cands = [frozenset(v for v, cw in cb_cws.items() if int(np.sum(ev != cw)) <= 2) for ev in edge_vecs]
    core = can[4:20, 4:20].flatten()
    b = bytearray()
    for i in range(0, 256, 4):
        b.append((int(core[i]) << 6) | (int(core[i+1]) << 4) | (int(core[i+2]) << 2) | int(core[i+3]))
    ser = struct.unpack(">H", b[:2])[0]
    costs = struct.unpack(">4H", b[2:10]) # top, left, bottom, right
    stones.append({"idx": idx, "cands": cands, "ser": ser, "costs": costs})

# Verify uniqueness of all 180 internal seams!
edges = [] # (r, c, dir_str, r2, c2, ser1, ser2, seam_cb_val, seam_idx, cost)
ambig = 0
for r in range(10):
    for col in range(10):
        s1 = stones[sol[r][col]]
        # Right edge
        if col < 9:
            s2 = stones[sol[r][col + 1]]
            inter = (s1["cands"][3] & s2["cands"][1]) - {0}
            if len(inter) != 1:
                ambig += 1
                print(f"Ambiguous R seam at ({r},{col}): {inter}")
            val = next(iter(inter))
            cost = s1["costs"][3] + s2["costs"][1]
            edges.append((r, col, "R", r, col + 1, s1["ser"], s2["ser"], val, cb_val_to_idx[val], cost))
        # Down edge
        if r < 9:
            s2 = stones[sol[r + 1][col]]
            inter = (s1["cands"][2] & s2["cands"][0]) - {0}
            if len(inter) != 1:
                ambig += 1
                print(f"Ambiguous D seam at ({r},{col}): {inter}")
            val = next(iter(inter))
            cost = s1["costs"][2] + s2["costs"][0]
            edges.append((r, col, "D", r + 1, col, s1["ser"], s2["ser"], val, cb_val_to_idx[val], cost))

print(f"Total edges: {len(edges)}, ambiguous internal seams: {ambig}")

def decrypt_check(chosen_edges, use_index):
    # Sort in row-major order of top/left endpoints!
    # Wait: each cell can only be top/left of at most ONE domino (since cells are covered once),
    # so sorting by (r, c) is unique!
    chosen_sorted = sorted(chosen_edges, key=lambda e: (e[0], e[1]))
    arr = []
    for e in chosen_sorted:
        r, col, dstr, r2, c2, ser1, ser2, val, sidx, cost = e
        sid = sidx if use_index else val
        arr.append([r, col, dstr, ser1, ser2, sid])
    mat = json.dumps(arr, separators=(",", ":")).encode("ascii")
    key = hashlib.sha256(mat).digest()
    ct = bytes.fromhex(rec["sealed"]["ciphertext"])
    exp_sha = rec["sealed"]["sha256"]
    stream = bytearray()
    ctr = 0
    while len(stream) < len(ct):
        stream.extend(hmac.digest(key, struct.pack(">I", ctr), "sha256"))
        ctr += 1
    pt = bytes(a ^ b for a, b in zip(ct, stream))
    got_sha = hashlib.sha256(pt).hexdigest()
    print(f"  use_index={use_index}: pt_sha256={got_sha} (match={got_sha == exp_sha})")
    if got_sha == exp_sha:
        decomp = zlib.decompress(pt)
        print("  DECRYPTED & DECOMPRESSED PAYLOAD:")
        print(decomp.decode("utf-8", errors="replace"))
        return True
    return False

for use_index in [True, False]:
    print(f"\n=== Solving MILP with seam_id = {'codebook index (1..8)' if use_index else 'codebook value (3..17)'} ===")
    n_e = len(edges)
    # Variables: x_0..x_{179} (binary), k11 (int >= 0), k7 (int >= 0)
    n_v = n_e + 2
    c_obj = np.zeros(n_v)
    for i, e in enumerate(edges):
        c_obj[i] = e[9]

    # Constraints:
    # 0..99: each cell covered exactly once
    # 100: sum vertical == 24
    # 101: sum seam_contrib - 11*k11 == 7
    # 102: sum stamp_contrib - 7*k7 == 3
    A = np.zeros((103, n_v))
    b_eq = np.zeros(103)
    for r in range(10):
        for col in range(10):
            b_eq[r * 10 + col] = 1
    for i, e in enumerate(edges):
        r, col, dstr, r2, c2, ser1, ser2, val, sidx, cost = e
        A[r * 10 + col, i] = 1
        A[r2 * 10 + c2, i] = 1
        if dstr == "D":
            A[100, i] = 1
        sid = sidx if use_index else val
        seam_contrib = (sid * (r + 1) + 3 * (col + 1) + (7 if dstr == "D" else 1)) % 11
        stamp_contrib = ((ser1 ^ ser2) + sid * (col + 1) + 7 * r) % 7
        A[101, i] = seam_contrib
        A[102, i] = stamp_contrib

    b_eq[100] = 24
    A[101, n_e] = -11
    b_eq[101] = 7
    A[102, n_e + 1] = -7
    b_eq[102] = 3

    integrality = np.ones(n_v, dtype=int)
    lb = np.zeros(n_v)
    ub = np.ones(n_v)
    ub[n_e] = 500
    ub[n_e + 1] = 500

    res = milp(c=c_obj, integrality=integrality, bounds=Bounds(lb, ub), constraints=LinearConstraint(A, b_eq, b_eq))
    print(f"MILP status={res.status} ({res.message}), fun={res.fun}, expected minimum_cost={rec['minimum_cost']}")
    if res.success:
        chosen = [edges[i] for i in range(n_e) if res.x[i] > 0.5]
        tot_cost = sum(e[9] for e in chosen)
        print(f"  Chosen dominoes: {len(chosen)}, exact total cost: {tot_cost}")
        if decrypt_check(chosen, use_index):
            break
