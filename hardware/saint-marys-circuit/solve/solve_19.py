from collections import Counter
import hashlib
import json
import os
import random
import zlib
import numpy as np
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_19")

# --- Puzzle 0: Network Projection ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

nodes = p0["nodes"]
N = len(nodes)
max_corrupt = p0["max_corrupt_per_channel"]

# Recover export permutation from label_calibration
perm_counts = Counter()
for can, exp in p0["label_calibration"]:
    if set(can) == set(exp) and len(set(can)) == N:
        perm = tuple(can.index(v) for v in exp)
        perm_counts[perm] += 1
export_order, cnt = perm_counts.most_common(1)[0]
print(f"P0 export perm count: {cnt}/{len(p0['label_calibration'])}")

# Unpermute probe measurements
X_all = np.array([pt["probe"] for pt in p0["probe_tests"]], dtype=float)
Y_all = np.zeros((len(p0["probe_tests"]), N), dtype=float)
for idx, pt in enumerate(p0["probe_tests"]):
    m = pt["measured"]
    for slot, can_i in enumerate(export_order):
        Y_all[idx, can_i] = m[slot]

rng = random.Random(19)
adj = np.zeros((N, N), dtype=int)
num_tests = len(p0["probe_tests"])

for v in range(N):
    cols = [u for u in range(N) if u != v]
    Xv = X_all[:, cols]
    yv = Y_all[:, v]
    found = None
    for _ in range(5000):
        idxs = rng.sample(range(num_tests), N - 1)
        try:
            sol = np.linalg.solve(Xv[idxs], yv[idxs])
        except np.linalg.LinAlgError:
            continue
        si = np.rint(sol).astype(int)
        if np.max(np.abs(sol - si)) > 1e-4:
            continue
        if np.min(si) < 0 or np.max(si) > 1:
            continue
        preds = Xv @ si
        errs = int(np.sum(np.rint(preds).astype(int) != yv.astype(int)))
        if errs <= max_corrupt:
            found = (si, errs)
            break
    assert found is not None, f"Failed vertex {v}"
    for u, val in zip(cols, found[0]):
        adj[v, u] = val

# Verify symmetry and zero diagonal
assert np.array_equal(adj, adj.T), "Adjacency matrix not symmetric!"
assert np.all(np.diag(adj) == 0)

edges = []
for i in range(N):
    for j in range(i + 1, N):
        if adj[i, j]:
            edges.append(f"{nodes[i]}>{nodes[j]}")
edges.sort()
print(f"P0 recovered {len(edges)} edges!")
ans0 = f"{','.join(edges)}|{','.join(map(str, export_order))}"

# --- Puzzle 1: State Echo ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1_files = {x["name"]: x["json"] for x in json.load(f)}

ct = p1_files["compound-traces.json"]
rec = p1_files["recording.json"]
states = sorted(ct["states"])
inputs = list(ct["input_symbols"])
traces = ct["traces"]

# Step 1: Recover exact first emission out[(s, c)]
out_map = {}
for tr in traces:
    k = (tr["start"], tr["inputs"][0])
    v = tr["outputs"][0]
    if k in out_map:
        assert out_map[k] == v, f"Conflict on first emission {k}: {out_map[k]} vs {v}"
    else:
        out_map[k] = v

assert len(out_map) == len(states) * len(inputs)
# Check output signatures are distinct
sigs = {s: tuple(out_map[(s, c)] for c in inputs) for s in states}
assert len(set(sigs.values())) == len(states)
print("P1 recovered all 44 first emissions, all 11 state signatures distinct!")

# Step 2: Recover next_state[(s, c)] using second emissions across all traces starting with (s, c)
next_map = {}
for s in states:
    for c in inputs:
        rel = [tr for tr in traces if tr["start"] == s and tr["inputs"][0] == c and len(tr["inputs"]) >= 2]
        scores = []
        for ns in states:
            matches = sum(1 for tr in rel if out_map[(ns, tr["inputs"][1])] == tr["outputs"][1])
            scores.append((matches, ns))
        scores.sort(reverse=True)
        assert scores[0][0] > scores[1][0], f"Tie for ({s}, {c}): {scores[:2]}"
        next_map[(s, c)] = scores[0][1]

# Step 3: Verify entire transition table on all 704 traces!
bad_second = 0
for tr in traces:
    cur = tr["start"]
    for idx, (ch, obs_y) in enumerate(zip(tr["inputs"], tr["outputs"])):
        exp_y = out_map[(cur, ch)]
        if exp_y != obs_y:
            assert idx == 1, f"Unexpected mismatch at idx {idx} in trace {tr}"
            bad_second += 1
        cur = next_map[(cur, ch)]
    assert cur == tr["end"], f"End state mismatch on trace {tr}"
print(f"P1 verified all {len(traces)} traces! (corrupted 2nd emissions: {bad_second})")

# Step 4: Decode recording.json
rev_out = {(s, out_map[(s, c)]): (c, next_map[(s, c)]) for s in states for c in inputs}
cur = rec["initial"]
dec_inps = []
for y in rec["encoded"]:
    ch, nxt = rev_out[(cur, y)]
    dec_inps.append(ch)
    cur = nxt
assert cur == rec["terminal"], f"Terminal state {cur} != {rec['terminal']}"
inp_str = "".join(dec_inps)
crc1 = zlib.crc32(inp_str.encode("ascii")) & 0xffffffff
print(f"P1 decoded len={len(inp_str)}, crc match: {crc1 == rec['crc32']}")
assert crc1 == rec["crc32"]

# Serialize transition table
rows_ser = []
for s in states:
    for c in inputs:
        rows_ser.append(f"{s},{c},{out_map[(s, c)]},{next_map[(s, c)]}")
table_str = "\n".join(rows_ser)
table_sha = hashlib.sha256(table_str.encode("utf-8")).hexdigest()
ans1 = f"{inp_str}|{table_sha}"
print("P1 ans:", ans1[:80], "...", table_sha)

submit_answer(19, f"{ans0}\n{ans1}")
