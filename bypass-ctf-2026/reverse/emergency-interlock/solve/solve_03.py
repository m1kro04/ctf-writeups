import itertools
import json
import os
import zlib
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_03.json")) as f:
    p3 = json.load(f)

data = p3["evidence"][0]["json"]
partial = data["partial_lengths"]
erased = data["erased_length_multiset"]
lanes = data["lanes"]
tx_str = data["transmitted_bits"]
windows = data["burst_windows"]
blens = data["burst_lengths"]
pt_len = data["plaintext_length"]
target_crc = data["crc32"]

N = len(tx_str)
print(f"N={N}, lanes={lanes}, pt_len={pt_len}, windows={windows}")

# Compute deinterleave map: deinterleave[orig_pos] = tx_pos
lane_offsets = []
offset = 0
for lane in range(lanes):
    cnt = (N - 1 - lane) // lanes + 1 if lane < N else 0
    lane_offsets.append(offset)
    offset += cnt
assert offset == N

# orig_pos -> tx_pos
orig_to_tx = [lane_offsets[i % lanes] + (i // lanes) for i in range(N)]
# tx_pos -> orig_pos
tx_to_orig = [0] * N
for orig_pos, tx_pos in enumerate(orig_to_tx):
    tx_to_orig[tx_pos] = orig_pos

base_bits = [int(c) for c in tx_str]
base_deint = [base_bits[orig_to_tx[i]] for i in range(N)]

missing_syms = sorted(k for k, v in partial.items() if v is None)
print("Missing syms:", missing_syms)

def build_huffman_trie(lengths):
    items = sorted(lengths.items(), key=lambda kv: (kv[1], ord(kv[0])))
    code = 0
    prev_len = 0
    # Build trie as flat array of nodes: node -> [left_child, right_child, sym_or_None]
    # Or simple nested dicts/lists for fast traversal
    trie = [None, None, None]
    for sym, L in items:
        if prev_len > 0:
            code <<= (L - prev_len)
        prev_len = L
        node = trie
        for shift in range(L - 1, -1, -1):
            b = (code >> shift) & 1
            if node[b] is None:
                node[b] = [None, None, None]
            node = node[b]
        node[2] = sym
        code += 1
    return trie

# Precompute all bursts in each window as (start, length, list_of_orig_positions)
win_bursts = []
for s_min, s_max in windows:
    bursts = []
    for L in blens:
        for st in range(s_min, s_max - L + 1):
            origs = [tx_to_orig[p] for p in range(st, st + L)]
            bursts.append((st, L, origs))
    win_bursts.append(bursts)

print("Burst counts:", [len(b) for b in win_bursts])

# Try all permutations of erased lengths
unique_perms = sorted(set(itertools.permutations(erased)))
solutions = []

# Pre-build tries for all 24 permutations
tries = []
for perm in unique_perms:
    lengths = dict(partial)
    for sym, L in zip(missing_syms, perm):
        lengths[sym] = L
    # Verify Kraft sum == 1
    kraft = sum(1 << (16 - L) for L in lengths.values())
    assert kraft == (1 << 16), f"Kraft fail: {kraft}"
    tries.append((perm, build_huffman_trie(lengths)))

# Optimization: check which orig_pos is the minimum affected position across all bursts!
min_orig = min(min(o for _, _, origs in bs for o in origs) for bs in win_bursts)
print("Min affected orig_pos:", min_orig)

# For each trie, we can decode prefix up to min_orig once? Wait: 24 * 48 * 48 = 55k is already fast,
# let's optimize by decoding with fast loop, stopping early if > pt_len symbols!
buf = list(base_deint)
for perm, trie in tries:
    # Pre-decode prefix up to min_orig
    # Actually let's find how far we can decode before hitting min_orig
    pref_chars = []
    pos = 0
    pref_pos = 0
    while pos < min_orig:
        node = trie
        start_pos = pos
        while node[2] is None:
            if pos >= min_orig:
                pos = start_pos
                break
            node = node[buf[pos]]
            pos += 1
        else:
            pref_chars.append(node[2])
            pref_pos = pos
            continue
        break
    pref_str = "".join(pref_chars)
    pref_cnt = len(pref_chars)

    for st0, L0, origs0 in win_bursts[0]:
        for o in origs0:
            buf[o] ^= 1
        for st1, L1, origs1 in win_bursts[1]:
            for o in origs1:
                buf[o] ^= 1

            # Decode from pref_pos
            pos = pref_pos
            out = []
            cnt = pref_cnt
            ok = True
            while pos < N:
                if cnt >= pt_len:
                    ok = False
                    break
                node = trie
                while node[2] is None:
                    if pos >= N:
                        ok = False
                        break
                    node = node[buf[pos]]
                    pos += 1
                    if node is None:
                        ok = False
                        break
                if not ok:
                    break
                out.append(node[2])
                cnt += 1
            if ok and cnt == pt_len:
                pt = pref_str + "".join(out)
                if (zlib.crc32(pt.encode("ascii")) & 0xFFFFFFFF) == target_crc:
                    solutions.append((pt, (st0, L0), (st1, L1), perm))

            for o in origs1:
                buf[o] ^= 1
        for o in origs0:
            buf[o] ^= 1

print("Solutions found:", len(solutions))
for sol in solutions:
    print("SOL:", sol)

assert len(solutions) == 1
pt, b0, b1, perm = solutions[0]
ans = (
    f"{pt}|{b0[0]}:{b0[1]},{b1[0]}:{b1[1]}|"
    + ",".join(f"{sym}:{L}" for sym, L in zip(missing_syms, perm))
)
print("Page 3 answer:", ans)
p4_str = decrypt_page(notes, 4, ans)
with open(os.path.join(PAGES_DIR, "page_04.json"), "w") as f:
    f.write(p4_str)
print("\n=== PAGE 4 ===")
print(p4_str[:4000])
