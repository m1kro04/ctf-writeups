import os
import json, hashlib, hmac, struct
from fractions import Fraction

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sec1_payload.bin")) as f:
    spec = json.load(f)

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fitted_banks.json")) as f:
    banks = json.load(f)

def poly_from_roots_16u(g, roots):
    # g * prod(16*u - r), ascending powers of u
    p = [g]
    for r in roots:
        np_ = [0] * (len(p) + 1)
        for i, c in enumerate(p):
            np_[i] += -r * c
            np_[i + 1] += 16 * c
        p = np_
    return p

def compute_area_ticks(g, roots):
    # D(x) = g * prod(x - r) in ascending powers of x
    p = [Fraction(g)]
    for r in roots:
        np_ = [Fraction(0)] * (len(p) + 1)
        for i, c in enumerate(p):
            np_[i] += -r * c
            np_[i + 1] += c
        p = np_
    # Antiderivative F(x)
    def F(x):
        x = Fraction(x)
        s = Fraction(0)
        for i, c in enumerate(p):
            s += c * (x ** (i + 1)) / (i + 1)
        return s
    total = Fraction(0)
    for r1, r2 in zip(roots[:-1], roots[1:]):
        total += abs(F(r2) - F(r1))
    val = total * 12
    assert val.denominator == 1, f"Non-integer area_ticks: {val}"
    return int(val)

# Precompute lookup tables for Q and C/R
lookup_Q = {}
for r1 in range(1, 5):
    for r2 in range(12, 16):
        for g in range(3, 10):
            poly = tuple(poly_from_roots_16u(g, [r1, r2]))
            assert poly not in lookup_Q
            lookup_Q[poly] = (g, [r1, r2])

lookup_CR = {}
for r1 in range(1, 5):
    for r2 in range(5, 12):
        for r3 in range(12, 16):
            for g in range(1, 4):
                poly = tuple(poly_from_roots_16u(g, [r1, r2, r3]))
                assert poly not in lookup_CR
                lookup_CR[poly] = (g, [r1, r2, r3])

bank_edges = []
for binfo in banks:
    b = binfo['bank']
    mode = binfo['mode']
    rho = binfo['rho']
    coeffs = binfo['coeffs']
    lookup = lookup_Q if mode == 'Q' else lookup_CR
    edges = []
    for i in range(8):
        for j in range(i + 1, 8):
            diff1 = tuple(coeffs[i][k] - coeffs[j][k] for k in range(len(coeffs[i])))
            diff2 = tuple(-x for x in diff1)
            hit = None
            if diff1 in lookup:
                hit = lookup[diff1]
            elif diff2 in lookup:
                hit = lookup[diff2]
            if hit is not None:
                g, roots = hit
                c_lo, c_hi = (coeffs[i], coeffs[j]) if coeffs[i] < coeffs[j] else (coeffs[j], coeffs[i])
                src = roots[0] - 1
                dst = roots[-1] - 12
                tag = (g - 3) if mode == 'Q' else (roots[1] - 5)
                area_ticks = compute_area_ticks(g, roots)
                rec = [b, mode, rho, c_lo, c_hi, src, dst, tag, g, area_ticks]
                edges.append(rec)
    print(f"Bank {b:2d} ({mode}, rho={rho}): {len(edges)} edges -> " +
          ", ".join(f"({e[5]}->{e[6]}, tag={e[7]}, g={e[8]}, area={e[9]})" for e in edges))
    assert len(edges) == 4, f"Expected 4 edges in bank {b}, got {len(edges)}"
    bank_edges.append(edges)

# Solve route from bank 0 (src==2) to bank 23 (dst==1)!
# Meet-in-the-middle or DFS! With 4 edges per bank and node continuity (src==prev_dst),
# how many valid paths even exist from src=2 to dst=1? Let's count via DP first!
paths_by_node = {2: [[]]}
for b in range(24):
    nxt = {}
    for node, plist in paths_by_node.items():
        for ei, e in enumerate(bank_edges[b]):
            if e[5] == node:
                dst = e[6]
                nxt.setdefault(dst, [])
                for p in plist:
                    nxt[dst].append(p + [ei])
    paths_by_node = nxt
    total_p = sum(len(v) for v in paths_by_node.values())
    if b in (5, 11, 17, 23) or total_p > 500000:
        print(f"After bank {b:2d}: total paths = {total_p}")
        if total_p > 500000:
            break

# Wait: if total paths is small enough we can check directly; otherwise use meet-in-the-middle!
if len(paths_by_node.get(1, [])) > 0 and sum(len(v) for v in paths_by_node.values()) <= 500000:
    valid_paths = paths_by_node[1]
    print(f"Total node-continuous paths 2 -> ... -> 1: {len(valid_paths)}")
    matches = []
    for path in valid_paths:
        s1 = 0
        s2 = 0
        for b, ei in enumerate(path):
            e = bank_edges[b][ei]
            src, dst, tag, g, area = e[5], e[6], e[7], e[8], e[9]
            s1 += area
            s2 += (b + 1) * (area + 19 * tag + 7 * g + 11 * src + 13 * dst)
        if s1 % 65521 == 18769 and s2 % 65519 == 31463:
            matches.append(path)
    print(f"Paths matching both checksums: {len(matches)}")
else:
    # Meet-in-the-middle split at bank 12
    print("Using meet-in-the-middle...")
    left = {2: [(0, 0, [])]}
    for b in range(12):
        nxt = {}
        for node, lst in left.items():
            for ei, e in enumerate(bank_edges[b]):
                if e[5] == node:
                    src, dst, tag, g, area = e[5], e[6], e[7], e[8], e[9]
                    da = area
                    db = (b + 1) * (area + 19 * tag + 7 * g + 11 * src + 13 * dst)
                    nxt.setdefault(dst, [])
                    for s1, s2, p in lst:
                        nxt[dst].append(((s1 + da) % 65521, (s2 + db) % 65519, p + [ei]))
        left = nxt
    print("Left half counts:", {k: len(v) for k, v in left.items()})
    # Build hash map per mid node: (s1, s2) -> list of left paths
    left_map = {}
    for mid, lst in left.items():
        mp = {}
        for s1, s2, p in lst:
            mp.setdefault((s1, s2), []).append(p)
        left_map[mid] = mp

    right = {1: [(0, 0, [])]}
    for b in range(23, 11, -1):
        nxt = {}
        for node, lst in right.items():
            for ei, e in enumerate(bank_edges[b]):
                if e[6] == node:
                    src, dst, tag, g, area = e[5], e[6], e[7], e[8], e[9]
                    da = area
                    db = (b + 1) * (area + 19 * tag + 7 * g + 11 * src + 13 * dst)
                    nxt.setdefault(src, [])
                    for s1, s2, p in lst:
                        nxt[src].append(((s1 + da) % 65521, (s2 + db) % 65519, [ei] + p))
        right = nxt
    print("Right half counts:", {k: len(v) for k, v in right.items()})

    matches = []
    for mid, lst in right.items():
        mp = left_map.get(mid, {})
        for r1, r2, rp in lst:
            need = ((18769 - r1) % 65521, (31463 - r2) % 65519)
            if need in mp:
                for lp in mp[need]:
                    matches.append(lp + rp)
    print(f"Paths matching both checksums: {len(matches)}")

ct = bytes.fromhex(spec['sealed_audit']['ciphertext_hex'])
target_sha = spec['sealed_audit']['plaintext_sha256']

for idx, path in enumerate(matches):
    material = [bank_edges[b][ei] for b, ei in enumerate(path)]
    ser = json.dumps(material, separators=(',', ':'), ensure_ascii=True).encode('ascii')
    key = hashlib.sha256(ser).digest()
    # Generate HMAC-SHA256 CTR stream
    blocks = []
    n_blocks = (len(ct) + 31) // 32
    for ctr in range(n_blocks):
        blocks.append(hmac.new(key, struct.pack('>I', ctr), hashlib.sha256).digest())
    stream = b"".join(blocks)[:len(ct)]
    pt = bytes(a ^ b for a, b in zip(ct, stream))
    sha = hashlib.sha256(pt).hexdigest()
    print(f"Match {idx}: sha256={sha} (expected {target_sha}) -> {'MATCH!!' if sha == target_sha else 'no'}")
    if sha == target_sha:
        out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sealed_audit_plain.bin")
        with open(out_path, 'wb') as f:
            f.write(pt)
        print("Decrypted length:", len(pt))
        print("First 2000 bytes:")
        print(pt[:2000].decode('utf-8', errors='replace'))
