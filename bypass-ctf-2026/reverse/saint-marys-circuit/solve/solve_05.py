import json
import os
import struct
import zlib
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_05")

# --- Puzzle 0: Sheared Codebook ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0_files = {x["name"]: x["json"] for x in json.load(f)}

cap = p0_files["capture.json"]
cal = p0_files["codebook-calibration.json"]

def hamming74_encode(nibble):
    # 1-indexed pos 1,2,4 parity; pos 3,5,6,7 nibble MSB-first
    d3 = (nibble >> 3) & 1
    d5 = (nibble >> 2) & 1
    d6 = (nibble >> 1) & 1
    d7 = (nibble >> 0) & 1
    p1 = d3 ^ d5 ^ d7
    p2 = d3 ^ d6 ^ d7
    p4 = d5 ^ d6 ^ d7
    return [p1, p2, d3, p4, d5, d6, d7]

def hamming74_decode(bits):
    # bits is list of 7 ints (0-indexed pos 0..6 -> 1-indexed 1..7)
    b = list(bits)
    s1 = b[0] ^ b[2] ^ b[4] ^ b[6]
    s2 = b[1] ^ b[2] ^ b[5] ^ b[6]
    s4 = b[3] ^ b[4] ^ b[5] ^ b[6]
    syn = s1 + 2 * s2 + 4 * s4
    if syn:
        b[syn - 1] ^= 1
    return (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6], syn

train = cal["training"]
canon_train = [hamming74_encode(nib) for nib, _ in train]

export_canon = []
pol_export = []
for e in range(7):
    best = None
    for c in range(7):
        for p in (0, 1):
            errs = sum(1 for (nib, obs), can in zip(train, canon_train) if obs[e] != (can[c] ^ p))
            if best is None or errs < best[0]:
                best = (errs, c, p)
    print(f"Exported bit {e} <- Canon bit {best[1]} ^ {best[2]} (errs={best[0]}/{len(train)})")
    export_canon.append(best[1])
    pol_export.append(best[2])

assert len(set(export_canon)) == 7
# Verify every training sample has <= 1 error
max_err = max(
    sum(1 for e in range(7) if obs[e] != (can[export_canon[e]] ^ pol_export[e]))
    for (nib, obs), can in zip(train, canon_train)
)
print("Max bit errors per training sample:", max_err)
assert max_err <= 1

# Reassemble capture planes
tag_to_plane = {item["tag"]: item["actual_plane"] for item in cal["plane_tags"]}
wc = cap["word_count"]
bits_str = cap["bits"]
assert len(bits_str) == 7 * wc

plane_bits = {}
for idx, tag in enumerate(cap["planes"]):
    ap = tag_to_plane[tag]
    plane_bits[ap] = [int(ch) for ch in bits_str[idx * wc : (idx + 1) * wc]]

nibbles = []
corrected = 0
for w in range(wc):
    obs_w = [plane_bits[e][w] for e in range(7)]
    can_w = [0] * 7
    for e in range(7):
        can_w[export_canon[e]] = obs_w[e] ^ pol_export[e]
    nib, syn = hamming74_decode(can_w)
    if syn:
        corrected += 1
    nibbles.append(nib)

print(f"Decoded {len(nibbles)} nibbles (corrected {corrected} words)")

# Pack nibbles into bytes (test high-first vs low-first)
for order in ("hi_first", "lo_first"):
    raw = bytearray()
    for i in range(0, len(nibbles), 2):
        if order == "hi_first":
            raw.append((nibbles[i] << 4) | nibbles[i + 1])
        else:
            raw.append((nibbles[i + 1] << 4) | nibbles[i])
    msg_b = bytes(raw[:-4])
    (crc_exp,) = struct.unpack(">I", raw[-4:])
    crc_got = zlib.crc32(msg_b) & 0xffffffff
    print(f"Order {order}: crc_got={crc_got:#x}, crc_exp={crc_exp:#x}, match={crc_got==crc_exp}")
    if crc_got == crc_exp:
        msg0 = msg_b.decode("ascii")
        print("Recovered msg0:", msg0)

# Note: check whether polarity bits are in exported order or canonical order
pol_exp_str = "".join(map(str, pol_export))
pol_can = [0] * 7
for e in range(7):
    pol_can[export_canon[e]] = pol_export[e]
pol_can_str = "".join(map(str, pol_can))

ans0_exp = f"{msg0}|{','.join(map(str, export_canon))}|{pol_exp_str}"
ans0_can = f"{msg0}|{','.join(map(str, export_canon))}|{pol_can_str}"
print("P0 candidate (exp pol):", ans0_exp)

# --- Puzzle 1: Latent Channel ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

states = p1["states"]
S = len(states)
T_cost = p1["transition_cost"]
E_cost = p1["emission_cost"]
start = p1["start"]
terminal = p1["terminal"]
obs = p1["observations"]

# DP: dp[s] = (cost, path_tuple)
dp = []
for j in range(S):
    dp.append((T_cost[start][j] + E_cost[j][obs[0]], (j,)))

for o in obs[1:]:
    ndp = []
    for j in range(S):
        em = E_cost[j][o]
        best = None
        for i in range(S):
            cand = (dp[i][0] + T_cost[i][j] + em, dp[i][1] + (j,))
            if best is None or cand < best:
                best = cand
        ndp.append(best)
    dp = ndp

opt_cost, opt_path = dp[terminal]
path_str = "".join(states[s] for s in opt_path)
ans1 = f"{opt_cost}|{path_str}"
print("P1 ans:", ans1)

try:
    submit_answer(5, f"{ans0_exp}\n{ans1}")
except Exception as ex:
    print("Exported polarity failed:", ex)
    submit_answer(5, f"{ans0_can}\n{ans1}")
