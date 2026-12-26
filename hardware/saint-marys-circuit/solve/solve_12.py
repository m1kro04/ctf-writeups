from collections import Counter
import json
import os
import struct
import zlib
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_12")

# --- Puzzle 0: Trellis Echo ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0_files = {x["name"]: x["json"] for x in json.load(f)}

cap0 = p0_files["capture.json"]
exp0 = p0_files["known-experiments.json"]
mem = exp0["memory"]
nch = exp0["output_channels"]
train0 = exp0["training"]

# Build list of (x5, out_bits_3) across all training sequences
tx_samples = []
for tr in train0:
    inp = tr["input"]
    out = tr["output"]
    st = 0
    for i, ch in enumerate(inp):
        b = int(ch)
        x = (st << 1) | b
        o = [int(out[3 * i + c]) for c in range(nch)]
        tx_samples.append((x, o))
        st = x & ((1 << mem) - 1)

masks = []
pols = []
for c in range(nch):
    best = None
    for m in range(1, 32):
        for pol in (0, 1):
            errs = sum(1 for x, o in tx_samples if (((x & m).bit_count() & 1) ^ pol) != o[c])
            if best is None or errs < best[0]:
                best = (errs, m, pol)
    print(f"Channel {c}: mask={best[1]} pol={best[2]} (errs={best[0]}/{len(tx_samples)})")
    masks.append(best[1])
    pols.append(best[2])

# Viterbi decode capture.json
enc = cap0["encoded"]
n_steps = len(enc) // nch
payload_bits_count = cap0["payload_bytes"] * 8
tail_bits = cap0["tail_bits"]
assert n_steps == payload_bits_count + tail_bits

# Precompute emissions for x in 0..31
emit = []
for x in range(32):
    emit.append(tuple(((x & masks[c]).bit_count() & 1) ^ pols[c] for c in range(nch)))

INF = 10**9
dp = [INF] * 16
dp[0] = 0
back = []

for step in range(n_steps):
    obs = (int(enc[3 * step]), int(enc[3 * step + 1]), int(enc[3 * step + 2]))
    ndp = [INF] * 16
    bptr = [None] * 16
    allowed_bits = (0,) if step >= payload_bits_count else (0, 1)
    for st in range(16):
        if dp[st] == INF:
            continue
        for b in allowed_bits:
            x = (st << 1) | b
            em = emit[x]
            cost = dp[st] + (em[0] != obs[0]) + (em[1] != obs[1]) + (em[2] != obs[2])
            nst = x & 15
            if cost < ndp[nst]:
                ndp[nst] = cost
                bptr[nst] = (st, b)
    dp = ndp
    back.append(bptr)

print(f"Viterbi min errors at terminal state 0: {dp[0]}")
bits_dec = []
cur = 0
for step in range(n_steps - 1, -1, -1):
    prev_st, b = back[step][cur]
    bits_dec.append(b)
    cur = prev_st
bits_dec.reverse()
payload_bits = bits_dec[:payload_bits_count]

msg0 = None
for order in ("msb", "lsb"):
    bs = bytearray()
    for i in range(0, payload_bits_count, 8):
        val = 0
        for j in range(8):
            if order == "msb":
                val = (val << 1) | payload_bits[i + j]
            else:
                val |= payload_bits[i + j] << j
        bs.append(val)
    body = bytes(bs[:-4])
    (crc_exp,) = struct.unpack(">I", bs[-4:])
    crc_got = zlib.crc32(body) & 0xffffffff
    print(f"P0 bit order {order}: crc_got={crc_got:#x}, crc_exp={crc_exp:#x}, match={crc_got==crc_exp}")
    if crc_got == crc_exp:
        msg0 = body.decode("ascii")

assert msg0 is not None
ans0 = f"{msg0}|{','.join(map(str, masks))}|{''.join(map(str, pols))}"
print("P0 ans:", ans0)

# --- Puzzle 1: Black Pendulum: Phantom Clock ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

impulses = p1["impulses"]
T = len(impulses)
fx = p1["final_position"]
fv_lo, fv_hi = p1["final_velocity_bounds"]
ix_lo, ix_hi = p1["initial_x_bounds"]
iv_lo, iv_hi = p1["initial_v_bounds"]
d_lo, d_hi = p1["divisors"]
k_lo, k_hi = p1["clock_shifts"]
gains = p1["gain_options"]
b_lo, b_hi = p1["bias_bounds"]
corrupt_cnt = p1["corrupt_count"]
readings = p1["readings"]
expected_good = len(readings) - corrupt_cnt

# Rewind all (d, final_v)
cands = []
for d in range(d_lo, d_hi + 1):
    for fv in range(fv_lo, fv_hi + 1):
        x, v = fx, fv
        # rewind
        for t in range(T - 1, -1, -1):
            x = x - v
            v = v - impulses[t] + (x // d)
        if ix_lo <= x <= ix_hi and iv_lo <= v <= iv_hi:
            cands.append((x, v, d, fv))

print(f"P1 trajectories landing in initial bounds: {len(cands)}")

p1_matches = []
for ix, iv, d, fv in cands:
    # Simulate forward, recording x_after[t] (0-indexed: after tick t)
    x, v = ix, iv
    x_after = []
    for t in range(T):
        v = v + impulses[t] - (x // d)
        x = x + v
        x_after.append(x)
    assert x == fx and v == fv

    # Check both 0-based physical tick indexing (x_after[tick+k]) and 1-based (x_after[tick+k-1])
    for idx_mode, offset in [("0-based", 0), ("1-based", -1)]:
        for k in range(k_lo, k_hi + 1):
            for gain in gains:
                biases = Counter()
                for r in readings:
                    pt = r["tick"] + k + offset
                    if 0 <= pt < T:
                        biases[r["sensor"] - gain * x_after[pt]] += 1
                bias, cnt = biases.most_common(1)[0]
                if cnt == expected_good and b_lo <= bias <= b_hi:
                    bad_ticks = sorted(
                        r["tick"] for r in readings
                        if gain * x_after[r["tick"] + k + offset] + bias != r["sensor"]
                    )
                    ans1 = f"{ix},{iv},{d},{fv},{k},{gain},{bias}|{','.join(map(str, bad_ticks))}"
                    print(f"P1 MATCH ({idx_mode}): {ans1}")
                    p1_matches.append((idx_mode, ans1))

assert len(p1_matches) >= 1
for idx_mode, ans1 in p1_matches:
    try:
        print(f"Trying P1 ({idx_mode})...")
        submit_answer(12, f"{ans0}\n{ans1}")
        break
    except Exception as ex:
        print(f"  failed: {ex}")
