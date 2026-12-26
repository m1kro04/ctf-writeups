import hashlib
import itertools
import json
import os
import zlib
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_10")

# --- Puzzle 0: Broken Telegraph: Lost Codebook ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

partial = p0["partial_lengths"]
erased_chars = sorted(ch for ch, l in partial.items() if l is None)
erased_lens = p0["erased_length_multiset"]
lanes = p0["lanes"]
tx_bits = [int(c) for c in p0["transmitted_bits"]]
N = len(tx_bits)
pt_len = p0["plaintext_length"]
target_crc = p0["crc32"]

# Map transmitted index -> raw index
# lane k gets raw positions i where i % lanes == k
lane_to_raw = []
for k in range(lanes):
    for raw_i in range(k, N, lanes):
        lane_to_raw.append(raw_i)
assert len(lane_to_raw) == N

base_raw = [0] * N
for tx_i, b in enumerate(tx_bits):
    base_raw[lane_to_raw[tx_i]] = b

def build_huffman_table(lengths):
    # order by (code length, ASCII character)
    items = sorted(lengths.items(), key=lambda kv: (kv[1], kv[0]))
    code = 0
    prev_len = 0
    # Build binary trie as flat array or dict: (length, code) -> char
    # Since max length is 9, let's build a fast trie: nodes[node] = [left, right, char]
    nodes = [[0, 0, None]]
    for ch, length in items:
        if prev_len:
            code <<= (length - prev_len)
        prev_len = length
        # Insert code of `length` bits MSB-first
        cur = 0
        for shift in range(length - 1, -1, -1):
            bit = (code >> shift) & 1
            nxt = nodes[cur][bit]
            if nxt == 0:
                nxt = len(nodes)
                nodes.append([0, 0, None])
                nodes[cur][bit] = nxt
            cur = nxt
        nodes[cur][2] = ch
        code += 1
    return nodes

def decode_raw(raw_bits, nodes, expected_len):
    out = []
    cur = 0
    for b in raw_bits:
        cur = nodes[cur][b]
        if cur == 0:
            return None
        ch = nodes[cur][2]
        if ch is not None:
            out.append(ch)
            cur = 0
            if len(out) > expected_len:
                return None
    if cur != 0 or len(out) != expected_len:
        return None
    return "".join(out)

# Precompute burst options for each window as list of (start, blen, raw_indices)
win_opts = []
for w_start, w_end in p0["burst_windows"]:
    opts = []
    for blen in p0["burst_lengths"]:
        for s in range(w_start, w_end - blen + 1):
            r_idxs = [lane_to_raw[tx_i] for tx_i in range(s, s + blen)]
            opts.append((s, blen, r_idxs))
    win_opts.append(opts)

print(f"Search space: {len(set(itertools.permutations(erased_lens)))} * {len(win_opts[0])} * {len(win_opts[1])}")

# Check Kraft sum sanity
kraft = sum(2 ** (9 - l) for l in partial.values() if l is not None) + sum(2 ** (9 - l) for l in erased_lens)
print(f"Kraft sum * 512 = {kraft} (expected 512)")

found0 = None
raw_buf = list(base_raw)
for perm in set(itertools.permutations(erased_lens)):
    lengths = dict(partial)
    for ch, l in zip(erased_chars, perm):
        lengths[ch] = l
    nodes = build_huffman_table(lengths)
    # Test first burst + second burst
    # Quick optimization: notice window 1 maps to raw pos ~66..134, window 0 maps to raw pos ~156..224!
    # So we can even filter on prefix before min(raw_idxs) if needed, or just loop directly!
    for s0, l0, r0 in win_opts[0]:
        for ri in r0: raw_buf[ri] ^= 1
        for s1, l1, r1 in win_opts[1]:
            for ri in r1: raw_buf[ri] ^= 1
            msg = decode_raw(raw_buf, nodes, pt_len)
            if msg is not None:
                crc = zlib.crc32(msg.encode("ascii")) & 0xffffffff
                if crc == target_crc:
                    found0 = (msg, (s0, l0), (s1, l1), list(zip(erased_chars, perm)))
                    print("FOUND P0:", found0)
            for ri in r1: raw_buf[ri] ^= 1
        for ri in r0: raw_buf[ri] ^= 1
    if found0:
        break

assert found0 is not None
msg0, b0, b1, missing_pairs = found0
ans0 = (
    msg0
    + "|"
    + f"{b0[0]}:{b0[1]},{b1[0]}:{b1[1]}"
    + "|"
    + ",".join(f"{ch}:{l}" for ch, l in sorted(missing_pairs))
)
print("P0 ans:", ans0)

# --- Puzzle 1: Feedback Cell ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

P1 = p1["p"]
probes1 = p1["probes"]
# Solve for (a, b) with consensus
best_ab = None
for i in range(len(probes1)):
    s1, x1, n1 = probes1[i]
    for j in range(i + 1, len(probes1)):
        s2, x2, n2 = probes1[j]
        det = (s1 * x2 - s2 * x1) % P1
        if det == 0:
            continue
        inv_det = pow(det, -1, P1)
        a = ((n1 * x2 - n2 * x1) * inv_det) % P1
        b = ((s1 * n2 - s2 * n1) * inv_det) % P1
        matches = sum(1 for s, x, ns in probes1 if (a * s + b * x) % P1 == ns)
        if best_ab is None or matches > best_ab[0]:
            best_ab = (matches, a, b)
        if matches == len(probes1):
            break
    if best_ab and best_ab[0] == len(probes1):
        break

matches, a, b = best_ab
print(f"P1 recovered: a={a}, b={b} ({matches}/{len(probes1)} matches)")

S = p1["terminal"]
inv_a = pow(a, -1, P1)
for inp in reversed(p1["inputs"]):
    S = ((S - b * inp) * inv_a) % P1

# Verify forward
chk = S
for inp in p1["inputs"]:
    chk = (a * chk + b * inp) % P1
assert chk == p1["terminal"]

ans1 = str(S)
h1 = hashlib.sha256(ans1.encode("utf-8")).hexdigest()
print("P1 ans:", ans1, "sha256 match:", h1 == p1["answer_sha256"])
assert h1 == p1["answer_sha256"]

submit_answer(10, f"{ans0}\n{ans1}")
