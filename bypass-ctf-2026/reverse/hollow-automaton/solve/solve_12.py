import json, sys, itertools, zlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(12)

# --- Record 0: Broken Telegraph: Lost Codebook ---
def build_huffman_trie(lengths_dict):
    # Canonical Huffman: order by (length, char)
    items = sorted(lengths_dict.items(), key=lambda kv: (kv[1], kv[0]))
    code = 0
    prev_len = 0
    # trie as list of [left, right, char]
    trie = [[-1, -1, None]]
    for ch, ln in items:
        if prev_len > 0:
            code <<= (ln - prev_len)
        node = 0
        for shift in range(ln - 1, -1, -1):
            bit = (code >> shift) & 1
            nxt = trie[node][bit]
            if nxt == -1:
                nxt = len(trie)
                trie.append([-1, -1, None])
                trie[node][bit] = nxt
            node = nxt
        trie[node][2] = ch
        code += 1
        prev_len = ln
    return trie

def solve_rec0(data):
    j = data[0]["json"]
    partial = j["partial_lengths"]
    missing_syms = sorted(k for k, v in partial.items() if v is None)
    multiset = j["erased_length_multiset"]
    lanes = j["lanes"]
    tx = [int(c) for c in j["transmitted_bits"]]
    N = len(tx)
    pt_len = j["plaintext_length"]
    target_crc = j["crc32"]
    w0, w1 = j["burst_windows"]
    blens = j["burst_lengths"]

    # Map transmitted index -> deinterleaved index
    lane_lens = [(N - 1 - l) // lanes + 1 for l in range(lanes)]
    lane_offs = [0]
    for l in lane_lens[:-1]:
        lane_offs.append(lane_offs[-1] + l)
    tx_to_raw = [0] * N
    for l in range(lanes):
        off = lane_offs[l]
        for k in range(lane_lens[l]):
            tx_to_raw[off + k] = k * lanes + l

    raw_base = [0] * N
    for i in range(N):
        raw_base[tx_to_raw[i]] = tx[i]

    def bursts_in(win):
        s, e = win
        out = []
        for bl in blens:
            for st in range(s, e - bl + 1):
                out.append((st, bl, [tx_to_raw[p] for p in range(st, st + bl)]))
        return out

    b0s = bursts_in(w0)
    b1s = bursts_in(w1)
    print(f"Rec0 N={N}, missing={missing_syms}, b0s={len(b0s)}, b1s={len(b1s)}")

    perms = sorted(set(itertools.permutations(multiset)))
    sols = []
    for perm in perms:
        ld = dict(partial)
        for sym, ln in zip(missing_syms, perm):
            ld[sym] = ln
        trie = build_huffman_trie(ld)
        # Pre-check fast decode helper
        for st0, bl0, pos0 in b0s:
            for p in pos0:
                raw_base[p] ^= 1
            for st1, bl1, pos1 in b1s:
                for p in pos1:
                    raw_base[p] ^= 1
                # Decode raw_base
                node = 0
                out = []
                ok = True
                for b in raw_base:
                    node = trie[node][b]
                    if node == -1:
                        ok = False
                        break
                    ch = trie[node][2]
                    if ch is not None:
                        out.append(ch)
                        node = 0
                        if len(out) > pt_len:
                            ok = False
                            break
                if ok and node == 0 and len(out) == pt_len:
                    pt = "".join(out)
                    if (zlib.crc32(pt.encode("ascii")) & 0xffffffff) == target_crc:
                        miss_str = ",".join(f"{sym}:{ln}" for sym, ln in zip(missing_syms, perm))
                        sols.append(f"{pt}|{st0}:{bl0},{st1}:{bl1}|{miss_str}")
                for p in pos1:
                    raw_base[p] ^= 1
            for p in pos0:
                raw_base[p] ^= 1

    print("Rec0 solutions found:", len(sols))
    assert len(sols) == 1
    print("Rec0 ans:", sols[0])
    return sols[0]

# --- Record 1: Trellis Echo ---
def solve_rec1(data):
    by_name = {f["name"]: f["json"] for f in data}
    cap = by_name["capture.json"]
    exp = by_name["known-experiments.json"]
    mem = exp["memory"]
    n_ch = exp["output_channels"]
    state_mask = (1 << mem) - 1

    # Infer (mask, polarity) for each channel
    masks = []
    pols = []
    for ch in range(n_ch):
        best = None
        for m in range(1, 1 << (mem + 1)):
            for pol in (0, 1):
                errs = 0
                tot = 0
                for tr in exp["training"]:
                    inp = tr["input"]
                    out = tr["output"]
                    h = 0
                    for i, bch in enumerate(inp):
                        b = int(bch)
                        x = (h << 1) | b
                        pred = (bin(x & m).count("1") & 1) ^ pol
                        if pred != int(out[i * n_ch + ch]):
                            errs += 1
                        h = x & state_mask
                        tot += 1
                if best is None or errs < best[0]:
                    best = (errs, m, pol, tot)
        errs, m, pol, tot = best
        print(f"Rec1 ch{ch}: mask={m} pol={pol} errs={errs}/{tot}")
        masks.append(m)
        pols.append(pol)

    # Precompute transition outputs for state h in 0..15, bit b in 0..1
    n_states = 1 << mem
    trans_out = [[None]*2 for _ in range(n_states)]
    trans_next = [[0]*2 for _ in range(n_states)]
    for h in range(n_states):
        for b in (0, 1):
            x = (h << 1) | b
            trans_next[h][b] = x & state_mask
            trans_out[h][b] = tuple(((bin(x & masks[c]).count("1") & 1) ^ pols[c]) for c in range(n_ch))

    enc = [int(c) for c in cap["encoded"]]
    n_steps = len(enc) // n_ch
    assert len(enc) == n_steps * n_ch
    tail = cap["tail_bits"]
    n_payload_bits = n_steps - tail
    assert n_payload_bits == cap["payload_bytes"] * 8

    # Viterbi decoding
    INF = 10**9
    dp = [INF] * n_states
    dp[0] = 0
    parent = [[None] * n_states for _ in range(n_steps)]

    for t in range(n_steps):
        obs = tuple(enc[t * n_ch : (t + 1) * n_ch])
        ndp = [INF] * n_states
        allowed_b = (0,) if t >= n_payload_bits else (0, 1)
        for h in range(n_states):
            if dp[h] == INF:
                continue
            for b in allowed_b:
                out = trans_out[h][b]
                cost = dp[h] + sum(1 for a, c in zip(obs, out) if a != c)
                nh = trans_next[h][b]
                if cost < ndp[nh]:
                    ndp[nh] = cost
                    parent[t][nh] = (h, b)
        dp = ndp

    print("Rec1 Viterbi final Hamming distance:", dp[0])
    bits = []
    cur = 0
    for t in range(n_steps - 1, -1, -1):
        prev_h, b = parent[t][cur]
        bits.append(b)
        cur = prev_h
    bits.reverse()
    pbits = bits[:n_payload_bits]

    # Try MSB-first then LSB-first byte packing
    msg = None
    for order in ("msb", "lsb"):
        bs = bytearray()
        for i in range(0, n_payload_bits, 8):
            val = 0
            for k in range(8):
                if order == "msb":
                    val = (val << 1) | pbits[i + k]
                else:
                    val |= (pbits[i + k] << k)
            bs.append(val)
        payload = bytes(bs[:-4])
        crc_s = int.from_bytes(bs[-4:], "big")
        if (zlib.crc32(payload) & 0xffffffff) == crc_s:
            msg = payload.decode("ascii")
            print(f"Rec1 decoded ({order}): {msg}")
            break
    assert msg is not None
    ans = f"{msg}|{','.join(map(str, masks))}|{''.join(map(str, pols))}"
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(12, [a0, a1])
