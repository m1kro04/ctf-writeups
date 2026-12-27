from collections import Counter
import hashlib
import itertools
import json
import os
import sqlite3
import zlib

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Boston_Ash_Archive.sqlite")
SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "baa")
os.makedirs(SCRATCH, exist_ok=True)
OUT_L2 = os.path.join(SCRATCH, "layer2.sqlite")

# GF(2^8) mod 0x11b
GF_MUL = [[0] * 256 for _ in range(256)]
for a in range(256):
    for b in range(256):
        aa, bb, res = a, b, 0
        for _ in range(8):
            if bb & 1: res ^= aa
            hi = aa & 0x80
            aa = (aa << 1) & 0xFF
            if hi: aa ^= 0x1B
            bb >>= 1
        GF_MUL[a][b] = res

GF_INV = [0] * 256
for a in range(1, 256):
    for b in range(1, 256):
        if GF_MUL[a][b] == 1:
            GF_INV[a] = b; break

def gf_pow(x, e):
    r = 1
    for _ in range(e):
        r = GF_MUL[r][x]
    return r

def gf_inv_mat(M):
    n = len(M)
    A = [list(M[r]) + [1 if r == c else 0 for c in range(n)] for r in range(n)]
    for col in range(n):
        piv = next(r for r in range(col, n) if A[r][col] != 0)
        A[col], A[piv] = A[piv], A[col]
        inv = GF_INV[A[col][col]]
        A[col] = [GF_MUL[v][inv] for v in A[col]]
        for r in range(n):
            if r != col and A[r][col] != 0:
                f = A[r][col]
                A[r] = [A[r][c] ^ GF_MUL[f][A[col][c]] for c in range(2 * n)]
    return [A[r][n:] for r in range(n)]

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
vol = json.loads(cur.execute("SELECT value FROM volume WHERE key='record'").fetchone()[0])

# 1. Address map: tag = a * logical + b mod 65521 (6 false rows)
P = vol["address_modulus"]
aprobes = cur.execute("SELECT logical, tag FROM address_probe").fetchall()
addr_ab = None
for i in range(len(aprobes)):
    x1, t1 = aprobes[i]
    for j in range(i + 1, len(aprobes)):
        x2, t2 = aprobes[j]
        if (x1 - x2) % P == 0: continue
        a = ((t1 - t2) * pow((x1 - x2) % P, -1, P)) % P
        b = (t1 - a * x1) % P
        bad = sum(1 for x, t in aprobes if (a * x + b) % P != t)
        if bad == 6:
            addr_ab = (a, b); break
    if addr_ab: break
assert addr_ab is not None
addr_a, addr_b = addr_ab
inv_a = pow(addr_a, -1, P)
print(f"Address map: tag = {addr_a}*logical + {addr_b} mod {P}")

# 2. Field evaluation points x_station in GF(2^8)
fprobes = cur.execute("SELECT station, power, value FROM field_probe").fetchall()
by_st = {}
for st, pw, val in fprobes:
    by_st.setdefault(st, []).append((pw, val))

st_x = {}
tot_f_errs = 0
for st in range(vol["physical_stations"]):
    plist = by_st[st]
    best = min(
        (sum(1 for pw, val in plist if gf_pow(x, pw) != val), x)
        for x in range(1, 256)
    )
    tot_f_errs += best[0]
    st_x[st] = best[1]
assert len(set(st_x.values())) == vol["physical_stations"]
print(f"Station GF256 points (total probe errs={tot_f_errs}): {st_x}")

# 3. Bus permutation & mask (tag=station=0, word_start_offset=0 -> extra XOR is i)
bprobes = cur.execute("SELECT logical, physical FROM bus_probe").fetchall()
perm, mask = [], []
tot_b_errs = 0
for i in range(8):
    best = None
    for c in range(8):
        cnt = Counter((phys[i] ^ i) ^ log[c] for log, phys in bprobes)
        m_val, hits = cnt.most_common(1)[0]
        if best is None or hits > best[0]:
            best = (hits, c, m_val)
    tot_b_errs += len(bprobes) - best[0]
    perm.append(best[1]); mask.append(best[2])
assert len(set(perm)) == 8
print(f"Bus perm={perm}, mask={mask} (total cell errs={tot_b_errs})")

def unbus(tag, station, phys):
    out = bytearray(len(phys))
    base_k = tag * 17 + station * 11
    for woff in range(0, len(phys), 8):
        for i in range(8):
            k = (base_k + woff + i) & 0xFF
            out[woff + perm[i]] = phys[woff + i] ^ mask[i] ^ k
    return bytes(out)

# 4. Read stripe_hash and CRC-valid sectors
shash = dict(cur.execute("SELECT tag, digest FROM stripe_hash").fetchall())
sec_rows = cur.execute("SELECT tag, station, copy, body, checksum FROM sectors").fetchall()

by_tag = {}
crc_ok = 0
for tag, st, cp, body, csum in sec_rows:
    if (zlib.crc32(body) & 0xFFFFFFFF) != (csum & 0xFFFFFFFF):
        continue
    crc_ok += 1
    by_tag.setdefault(tag, {}).setdefault(st, []).append(unbus(tag, st, body))

print(f"Total sectors={len(sec_rows)}, CRC-valid={crc_ok}, tags in stripe_hash={len(shash)}, tags in sectors={len(by_tag)}")

# Check copy count distribution per (tag, station)
copy_dist = Counter(len(v) for st_map in by_tag.values() for v in st_map.values())
st_cnt_dist = Counter(len(st_map) for st_map in by_tag.values())
print(f"Stations per tag dist: {st_cnt_dist}, Copies per (tag,st) dist: {copy_dist}")

# Cache inverse Vandermonde matrices for 8-station tuples
inv_v_cache = {}
def get_inv_v(sts):
    if sts not in inv_v_cache:
        V = [[gf_pow(st_x[s], k) for k in range(8)] for s in sts]
        inv_v_cache[sts] = gf_inv_mat(V)
    return inv_v_cache[sts]

lane_bytes = vol["lane_bytes"]

def recover_stripe(tag, st_map, exp_digest):
    # st_map: station -> list of unbussed 128-byte candidates
    sts = sorted(st_map.keys())
    # Pick 8 stations with fewest candidates to minimize combinations!
    sts_sorted = sorted(sts, key=lambda s: len(st_map[s]))
    base8 = tuple(sorted(sts_sorted[:8]))
    invV = get_inv_v(base8)
    extra_sts = [s for s in sts if s not in base8]
    # Precompute eval powers for extra_sts
    extra_pows = {s: [gf_pow(st_x[s], k) for k in range(8)] for s in extra_sts}

    # Test combinations of copies on base8
    for combo in itertools.product(*(st_map[s] for s in base8)):
        # Quick check on byte 0 against extra_sts (if any) before computing full 128 bytes!
        if extra_sts:
            c0 = [0] * 8
            for r in range(8):
                acc = 0
                row = invV[r]
                for c in range(8):
                    acc ^= GF_MUL[row[c]][combo[c][0]]
                c0[r] = acc
            # Verify against at least one candidate in each extra station for byte 0
            ok0 = True
            for es in extra_sts:
                ep = extra_pows[es]
                pred = 0
                for k in range(8):
                    pred ^= GF_MUL[c0[k]][ep[k]]
                if not any(cand[0] == pred for cand in st_map[es]):
                    ok0 = False; break
            if not ok0:
                continue

        # Full 128-byte interpolation (8 lanes of 128 bytes, constant-first order)
        lanes = [bytearray(lane_bytes) for _ in range(8)]
        for r in range(8):
            row = invV[r]
            lr = lanes[r]
            for col in range(lane_bytes):
                acc = 0
                for c in range(8):
                    acc ^= GF_MUL[row[c]][combo[c][col]]
                lr[col] = acc
        joined = b"".join(lanes)
        if hashlib.sha256(joined).digest() == exp_digest:
            return joined
    raise RuntimeError(f"Failed to recover stripe tag={tag}")

stripes = {}
for tag, dig in shash.items():
    log_idx = ((tag - addr_b) * inv_a) % P
    stripes[log_idx] = recover_stripe(tag, by_tag[tag], dig)

assert sorted(stripes.keys()) == list(range(len(shash))), f"Stripe indices mismatch: min={min(stripes)}, max={max(stripes)}"
comp_stream = b"".join(stripes[i] for i in range(len(shash)))[:vol["compressed_bytes"]]
inner_bytes = zlib.decompress(comp_stream)
sha = hashlib.sha256(inner_bytes).hexdigest()
print(f"Decompressed Layer 2 SQLite: {len(inner_bytes)} bytes, sha256={sha}, match={sha == vol['inner_sha256']}")
assert sha == vol["inner_sha256"]

with open(OUT_L2, "wb") as f:
    f.write(inner_bytes)
print(f"Saved Layer 2 SQLite to {OUT_L2}")
