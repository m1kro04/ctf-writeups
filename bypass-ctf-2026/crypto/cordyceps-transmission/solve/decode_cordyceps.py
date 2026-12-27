import os, sys, struct, json, hashlib, hmac, zlib
from collections import Counter

SCRATCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH)
import solvers

data = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Cordyceps_Transmission.dat"), "rb").read()
assert data[:4] == b"SPC9"
jlen = struct.unpack("<I", data[4:8])[0]
hdr = json.loads(data[8:8+jlen].decode("utf-8"))
ct = data[8+jlen:]

def popc(x): return x.bit_count()

def clmul(a, b):
    res = 0
    while b:
        if b & 1: res ^= a
        a <<= 1; b >>= 1
    return res

def pack_msgs(msgs, mbits, pad_bits):
    bits = []
    for m in msgs:
        for i in range(mbits - 1, -1, -1):
            bits.append((m >> i) & 1)
    if pad_bits:
        bits = bits[:-pad_bits]
    assert len(bits) % 8 == 0
    out = bytearray()
    for i in range(0, len(bits), 8):
        v = 0
        for j in range(8): v = (v << 1) | bits[i+j]
        out.append(v)
    return bytes(out)

def decode_nearest(words, codewords, max_err):
    msgs = []
    for w in words:
        best_d = 999
        best_m = None
        ties = 0
        for m, cw in enumerate(codewords):
            d = popc(w ^ cw)
            if d < best_d:
                best_d, best_m, ties = d, m, 1
            elif d == best_d:
                ties += 1
        assert best_d <= max_err and ties == 1, f"decode fail w={w} d={best_d} ties={ties}"
        msgs.append(best_m)
    return msgs

all_bytes = bytearray()

for ri, r in enumerate(hdr["records"]):
    mode = r["mode"]
    if mode == "Extended Hamming":
        cws = []
        for m in range(16):
            d0, d1, d2, d3 = (m>>0)&1, (m>>1)&1, (m>>2)&1, (m>>3)&1
            p1 = d0 ^ d1 ^ d3
            p2 = d0 ^ d2 ^ d3
            p4 = d1 ^ d2 ^ d3
            cw7 = (p1<<0) | (p2<<1) | (d0<<2) | (p4<<3) | (d1<<4) | (d2<<5) | (d3<<6)
            p8 = popc(cw7) & 1
            cws.append(cw7 | (p8 << 7))
        msgs = decode_nearest(r["words"], cws, r["max_errors"])
        b = pack_msgs(msgs, r["message_bits"], r["pad_bits"])
    elif mode in ("Binary BCH-like cyclic", "Binary Golay"):
        gen = r["generator"]
        cws = [clmul(m, gen) for m in range(1 << r["message_bits"])]
        msgs = decode_nearest(r["words"], cws, r["max_errors"])
        b = pack_msgs(msgs, r["message_bits"], r["pad_bits"])
    elif mode == "Reed Muller first order":
        cws = []
        for m in range(1 << r["message_bits"]):
            a = m & 31
            c = (m >> 5) & 1
            cw = 0
            for x in range(32):
                bit = (popc(a & x) & 1) ^ c
                cw |= bit << x
            cws.append(cw)
        msgs = decode_nearest(r["words"], cws, r["max_errors"])
        b = pack_msgs(msgs, r["message_bits"], r["pad_bits"])
    elif mode == "Unstructured binary linear code":
        basis = r["basis"]
        cws = []
        for m in range(1 << r["message_bits"]):
            cw = 0
            for i in range(r["message_bits"]):
                if (m >> i) & 1: cw ^= basis[i]
            cws.append(cw)
        msgs = decode_nearest(r["words"], cws, r["max_errors"])
        b = pack_msgs(msgs, r["message_bits"], r["pad_bits"])
    elif mode == "Convolutional transmission":
        bits = r["bits"]
        assert len(bits) % 2 == 0
        steps = len(bits) // 2
        # DP: state -> (cost, bitstring)
        dp = {0: (0, "")}
        for t in range(steps):
            o0, o1 = bits[2*t], bits[2*t+1]
            ndp = {}
            allowed = (0,) if t >= steps - 2 else (0, 1)
            for st, (cost, path) in dp.items():
                for v in allowed:
                    z = ((st << 1) | v) & 7
                    e0 = popc(z & 7) & 1
                    e1 = popc(z & 5) & 1
                    nc = cost + (e0 != o0) + (e1 != o1)
                    ns = z & 3
                    cand = (nc, path + str(v))
                    if ns not in ndp or cand < ndp[ns]:
                        ndp[ns] = cand
            dp = ndp
        cost, path = dp[0]
        print(f"  Convolutional cost={cost}, len={len(path)}")
        data_bits = path[:-2]
        assert len(data_bits) % 8 == 0
        b = bytes(int(data_bits[i:i+8], 2) for i in range(0, len(data_bits), 8))
    elif mode == "Prime-field evaluation code":
        xs = [x for x, y in r["rows"]]
        ys = [y for x, y in r["rows"]]
        poly = solvers.bw_decode(xs, ys, 13, 5, 257)
        while len(poly) < 14: poly.append(0)
        assert poly is not None and len(poly) == 14 and all(0 <= c <= 255 for c in poly)
        b = bytes(poly)
    elif mode == "Quaternary majority":
        digs = []
        for w in r["words"]:
            val, cnt = Counter(w).most_common(1)[0]
            assert cnt >= 5
            digs.append(val)
        assert len(digs) % 4 == 0
        b = bytes((digs[i]<<6)|(digs[i+1]<<4)|(digs[i+2]<<2)|digs[i+3] for i in range(0, len(digs), 4))
    elif mode == "Product parity tiles":
        out = bytearray()
        for tile in r["tiles"]:
            g = [row[:] for row in tile]
            br = [i for i in range(5) if sum(g[i]) % 2 == 1]
            bc = [j for j in range(5) if sum(g[i][j] for i in range(5)) % 2 == 1]
            assert len(br) == len(bc) <= 1
            if br:
                g[br[0]][bc[0]] ^= 1
            val = 0
            for i in range(4):
                for j in range(4):
                    val = (val << 1) | g[i][j]
            out.extend(struct.pack(">H", val))
        b = bytes(out)
    elif mode == "Canonical prefix stream":
        lens = r["lengths"]
        items = sorted((l, sym) for sym, l in enumerate(lens) if l > 0)
        code = 0
        prev_l = 0
        cmap = {}
        for l, sym in items:
            code <<= (l - prev_l)
            cmap[format(code, f"0{l}b")] = sym
            code += 1
            prev_l = l
        s = r["bits"]
        pos = 0
        nibs = []
        while pos < len(s):
            cur = ""
            while cur not in cmap:
                cur += s[pos]; pos += 1
            nibs.append(cmap[cur])
        assert len(nibs) % 2 == 0
        b = bytes((nibs[i]<<4)|nibs[i+1] for i in range(0, len(nibs), 2))
    elif mode == "Punctured parity projection":
        out = bytearray()
        for row in r["rows"]:
            masks = row["masks"]
            pres = row["present"]
            cands = [x for x in range(256) if all((popc(x & masks[idx]) & 1) == bit for idx, bit in pres)]
            assert len(cands) == 1, f"cands={cands}"
            out.append(cands[0])
        b = bytes(out)
    else:
        raise ValueError(mode)
    print(f"rec {ri:2d} ({mode}): {len(b)} bytes -> {b.hex()}")
    all_bytes.extend(b)

token = all_bytes.hex()
print("TOKEN:", token, "len:", len(token))
arc = hdr["archive"]
key = hashlib.sha256(token.encode("ascii")).digest()
nonce = bytes.fromhex(arc["nonce"])
stream = bytearray()
ctr = 0
while len(stream) < len(ct):
    stream.extend(hmac.new(key, nonce + struct.pack(">I", ctr), hashlib.sha256).digest())
    ctr += 1
pt_comp = bytes(a ^ b for a, b in zip(ct, stream))
pt = zlib.decompress(pt_comp)
print("Decrypted inner len:", len(pt), "expected:", arc["bytes"])
h = hashlib.sha256(pt).hexdigest()
print("SHA256:", h, "match:", h == arc["sha256"])
assert h == arc["sha256"]
out_path = os.path.join(SCRATCH, "cordyceps_inner.bin")
with open(out_path, "wb") as f:
    f.write(pt)
print("Saved to", out_path)
print("Inner head:", pt[:250])
