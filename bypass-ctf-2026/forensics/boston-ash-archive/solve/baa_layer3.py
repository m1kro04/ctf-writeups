import bz2
from collections import Counter
import hashlib
import hmac
import itertools
import json
import lzma
import os
import random
import sqlite3
import struct
import zlib

OUTER_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Boston_Ash_Archive.sqlite")
SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "baa")
L3_DB = os.path.join(SCRATCH, "layer3.bin")
INNER_EVIDENCE = os.path.join(SCRATCH, "evidence.sqlite")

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

def solve_gf256_multi(A_in, B_in):
    n = len(A_in); k = len(B_in[0])
    M = [list(A_in[r]) + list(B_in[r]) for r in range(n)]
    for col in range(n):
        piv = next((r for r in range(col, n) if M[r][col] != 0), None)
        if piv is None: return None
        M[col], M[piv] = M[piv], M[col]
        inv = GF_INV[M[col][col]]
        M[col] = [GF_MUL[v][inv] for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [M[r][c] ^ GF_MUL[f][M[col][c]] for c in range(n + k)]
    return [M[r][n:] for r in range(n)]

def solve_mod(A_in, b_in, p):
    n = len(b_in)
    M = [list(A_in[r]) + [b_in[r] % p] for r in range(n)]
    for col in range(n):
        piv = next((r for r in range(col, n) if M[r][col] % p != 0), None)
        if piv is None: return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        M[col] = [(v * inv) % p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(n + 1)]
    return [M[r][n] for r in range(n)]

def solve_mod_multi(A_in, B_in, p):
    n = len(A_in); k = len(B_in[0])
    M = [list(A_in[r]) + list(B_in[r]) for r in range(n)]
    for col in range(n):
        piv = next((r for r in range(col, n) if M[r][col] % p != 0), None)
        if piv is None: return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        M[col] = [(v * inv) % p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(n + k)]
    return [M[r][n:] for r in range(n)]

def solve_gf2(rows, rhs, nvars):
    mat = [r | (b << nvars) for r, b in zip(rows, rhs)]
    pivots = {}
    for row in mat:
        for col in range(nvars):
            if (row >> col) & 1:
                if col in pivots: row ^= pivots[col]
                else: pivots[col] = row; break
        else:
            if (row >> nvars) & 1: return None
    if len(pivots) < nvars: return None
    sol = 0
    for col in range(nvars - 1, -1, -1):
        row = pivots[col]
        val = (row >> nvars) & 1
        higher = (row & ((1 << nvars) - 1)) ^ (1 << col)
        if (higher & sol).bit_count() & 1: val ^= 1
        if val: sol |= (1 << col)
    return sol

def recover_crc32_gaps(buf_bytes, offsets, target_crc):
    # Affine GF(2) solve for 8*len(offsets) unknown bits against 32-bit CRC32
    base = bytearray(buf_bytes)
    for o in offsets: base[o] = 0
    c0 = zlib.crc32(base) & 0xFFFFFFFF
    diff = c0 ^ target_crc
    nvars = len(offsets) * 8
    cols = []
    for o in offsets:
        for b in range(8):
            base[o] = 1 << b
            cols.append((zlib.crc32(base) & 0xFFFFFFFF) ^ c0)
        base[o] = 0
    rows = []
    rhs = []
    for bit in range(32):
        rm = 0
        for vi in range(nvars):
            if (cols[vi] >> bit) & 1:
                rm |= (1 << vi)
        rows.append(rm)
        rhs.append((diff >> bit) & 1)
    sol = solve_gf2(rows, rhs, nvars)
    assert sol is not None
    out = bytearray(buf_bytes)
    for idx, o in enumerate(offsets):
        out[o] = (sol >> (8 * idx)) & 0xFF
    assert (zlib.crc32(out) & 0xFFFFFFFF) == target_crc
    return bytes(out)

def rol32(v, k):
    k &= 31
    return ((v << k) | (v >> (32 - k))) & 0xFFFFFFFF if k else v

def ror32(v, k):
    k &= 31
    return ((v >> k) | (v << (32 - k))) & 0xFFFFFFFF if k else v

def gray_to_bin(g):
    b = 0
    while g:
        b ^= g
        g >>= 1
    return b

def decode_object(label, card, frags):
    # Filter CRC-valid fragments first!
    valid = [(slot, part, body, aux) for slot, part, body, crc, aux in frags if (zlib.crc32(body) & 0xFFFFFFFF) == (crc & 0xFFFFFFFF)]

    if label == "Mixed compression journal":
        out = bytearray()
        for slot, part, body, aux in sorted(valid, key=lambda x: x[0]):
            dig8 = body[:8]
            comp = body[8:]
            pt = None
            for fn in (zlib.decompress, bz2.decompress, lzma.decompress):
                try:
                    c = fn(comp)
                    if hashlib.sha256(c).digest()[:8] == dig8:
                        pt = c; break
                except Exception:
                    pass
            assert pt is not None
            out.extend(pt)
        return bytes(out[:card["length"]])

    if label == "Circular offset window":
        cat = b"".join(body for _, _, body, _ in sorted(valid, key=lambda x: x[0]))
        exp_crc = card["expected_crc"]
        L = card["length"]
        # Remove one duplicated circular prefix of length 5..20 (at start or end)
        for k in range(5, 21):
            for cand in (cat[k:], cat[:-k]):
                if len(cand) == L and (zlib.crc32(cand) & 0xFFFFFFFF) == exp_crc:
                    return cand
        raise RuntimeError("Circular offset window failed")

    if label == "Torn-byte checks":
        out = bytearray(card["length"])
        for slot, part, body, aux in valid:
            gc = body[0]
            offs = list(body[1 : 1 + gc])
            (ecrc,) = struct.unpack_from(">I", body, 1 + gc)
            dmg = body[1 + gc + 4 :]
            rec = recover_crc32_gaps(dmg, offs, ecrc)
            out[slot : slot + len(rec)] = rec
        return bytes(out)

    if label == "Double-erasure stripes":
        W = card["width"]
        by_s = {}
        for slot, part, body, aux in valid:
            by_s.setdefault(slot, {})[part] = body[0]
        out = bytearray()
        for slot in sorted(by_s):
            pm = by_s[slot]
            P_val, Q_val = pm[W], pm[W + 1]
            miss = [j for j in range(W) if j not in pm]
            assert len(miss) == 2
            j1, j2 = miss
            p_rem = P_val
            q_rem = Q_val
            for j in range(W):
                if j in pm:
                    p_rem ^= pm[j]
                    q_rem ^= GF_MUL[j + 1][pm[j]]
            # d1 ^ d2 = p_rem
            # (j1+1)*d1 ^ (j2+1)*d2 = q_rem
            # => ((j1+1) ^ (j2+1))*d1 = q_rem ^ (j2+1)*p_rem
            d1 = GF_MUL[q_rem ^ GF_MUL[j2 + 1][p_rem]][GF_INV[(j1 + 1) ^ (j2 + 1)]]
            d2 = p_rem ^ d1
            pm[j1] = d1; pm[j2] = d2
            out.extend(pm[j] for j in range(W))
        return bytes(out[:card["length"]])

    if label == "Rolled word bus":
        probes = card["probes"]
        found = None
        for r in range(32):
            m0 = rol32(probes[0][0], r) ^ probes[0][1]
            if all((rol32(x, r) ^ m0) == y for x, y in probes):
                found = (r, m0); break
        assert found is not None
        r, m0 = found
        out = bytearray()
        for slot, part, body, aux in sorted(valid, key=lambda x: x[0]):
            (pv,) = struct.unpack("<I", body)
            lv = ror32(pv ^ m0, r)
            out.extend(struct.pack(">I", lv))
        return bytes(out[:card["length"]])

    if label == "Extension-field read controller":
        probes = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card["probes"]]
        # Solve 5x5 over GF(256) for each output byte 0..3
        # Find 5 linearly independent probe inputs
        sub = None
        for comb in itertools.combinations(range(len(probes)), 5):
            M = [list(probes[i][0]) + [1] for i in comb]
            Y = [list(probes[i][1]) for i in comb]
            sol = solve_gf256_multi(M, Y)
            if sol is not None:
                sub = sol; break
        assert sub is not None
        A = [[sub[c][r] for c in range(4)] for r in range(4)]
        b_vec = [sub[4][r] for r in range(4)]
        A_inv = solve_gf256_multi(A, [[1 if r == c else 0 for c in range(4)] for r in range(4)])
        out = bytearray()
        for slot, part, body, aux in sorted(valid, key=lambda x: x[0]):
            yb = [body[i] ^ b_vec[i] for i in range(4)]
            for r in range(4):
                v = 0
                for c in range(4): v ^= GF_MUL[A_inv[r][c]][yb[c]]
                out.append(v)
        return bytes(out[:card["length"]])

    if label == "Cyclic transform pages":
        out = bytearray()
        for slot, part, body, aux in sorted(valid, key=lambda x: x[0]):
            sent = body[0]
            prim = body[1]
            L = list(body[2:])
            n = len(L)
            # Standard inverse BWT via stable sort of L -> F
            indexed = sorted((val, idx) for idx, val in enumerate(L))
            # lf[sorted_idx] = orig_idx in L? Wait:
            # Row i in sorted rotations has first char F[i] and last char L[i].
            # The rotation starting at F[i] followed by rest: wait, F[i] is preceded cyclically by L[i].
            # In standard BWT: `indexed[i] = (char, pos_in_L)` gives the mapping from row in F to its position in L!
            # Following `idx = indexed[idx][1]` walks FORWARD through the string starting from row `prim`!
            res = bytearray()
            idx = prim
            for _ in range(n):
                ch, idx = indexed[idx]
                res.append(ch)
            assert res[-1] == sent
            out.extend(res[:-1])
        return bytes(out[:card["length"]])

    if label == "Detached lanes":
        samps = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card["samples"]]
        W = len(samps[0][0])
        perm, mask = [], []
        for e in range(W):
            best = max(
                (Counter(b[e] ^ a[c] for a, b in samps).most_common(1)[0][1], c,
                 Counter(b[e] ^ a[c] for a, b in samps).most_common(1)[0][0])
                for c in range(W)
            )
            perm.append(best[1]); mask.append(best[2])
        lanes = {slot: body for slot, _, body, _ in valid}
        nrows = len(lanes[0])
        out = bytearray()
        for r in range(nrows):
            row = bytearray(W)
            for e in range(W):
                row[perm[e]] = lanes[e][r] ^ mask[e]
            out.extend(row)
        return bytes(out[:card["length"]])

    if label == "Page generation manifest":
        leaves = card["leaf_sha256"]
        by_s = {}
        for slot, part, body, aux in valid:
            by_s.setdefault(slot, []).append(body)
        out = bytearray()
        for i, h_exp in enumerate(leaves):
            match = next(b for b in by_s[i] if hashlib.sha256(b).hexdigest() == h_exp)
            out.extend(match)
        return bytes(out[:card["length"]])

    if label == "Escaped run table":
        stream = b"".join(body for _, _, body, _ in sorted(valid, key=lambda x: x[0]))
        out = bytearray()
        i = 0
        while i < len(stream):
            b = stream[i]; i += 1
            if b == 0xFF:
                cnt = stream[i]; i += 1
                if cnt == 0:
                    out.append(0xFF)
                else:
                    val = stream[i]; i += 1
                    out.extend([val] * cnt)
            else:
                out.append(b)
        return bytes(out[:card["length"]])

    if label == "Anonymous overlapping fragments":
        ov = card["overlap"]
        L = card["length"]
        pref = bytes.fromhex(card["first_prefix"])
        fsha = card["full_sha256"]
        bodies = [body for _, _, body, _ in valid]
        by_pref = {}
        for idx, b in enumerate(bodies):
            by_pref.setdefault(b[:ov], []).append(idx)
        starts = [idx for idx, b in enumerate(bodies) if b.startswith(pref)]
        found = None
        def dfs(cur_bytes, used):
            nonlocal found
            if found is not None: return
            if len(cur_bytes) == L:
                if hashlib.sha256(cur_bytes).hexdigest() == fsha:
                    found = cur_bytes
                return
            if len(cur_bytes) > L: return
            tail = cur_bytes[-ov:]
            for nxt in by_pref.get(tail, ()):
                if nxt in used: continue
                dfs(cur_bytes + bodies[nxt][ov:], used | {nxt})
        for st in starts:
            dfs(bodies[st], {st})
        assert found is not None
        return found

    if label == "Corrected nibble wire":
        cal = card["calibration"]
        # Logical -> physical: 7-bit perm then XOR
        perm, pol = [], []
        for e in range(7):
            best = min(
                (sum(1 for l, p in cal if ((p >> e) & 1) != (((l >> c) & 1) ^ fl)), c, fl)
                for c in range(7) for fl in (0, 1)
            )
            assert best[0] == 0
            perm.append(best[1]); pol.append(best[2])
        def unwire_dec(pb):
            cw = 0
            for e in range(7):
                if ((pb >> e) & 1) ^ pol[e]:
                    cw |= (1 << perm[e])
            b = [(cw >> i) & 1 for i in range(7)]
            syn = (b[0]^b[2]^b[4]^b[6]) + 2*(b[1]^b[2]^b[5]^b[6]) + 4*(b[3]^b[4]^b[5]^b[6])
            if syn: b[syn - 1] ^= 1
            return (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]
        stream = b"".join(body for _, _, body, _ in sorted(valid, key=lambda x: x[0]))
        nibs = [unwire_dec(pb) for pb in stream]
        out = bytes((nibs[i] << 4) | nibs[i + 1] for i in range(0, len(nibs), 2))
        return out[:card["length"]]

    if label == "Overlapped residual strips":
        by_s = {}
        for slot, part, body, aux in valid:
            by_s.setdefault(slot, {})[part] = body
        out = bytearray()
        for slot in sorted(by_s):
            ab, bc, c = by_s[slot][0], by_s[slot][1], by_s[slot][2]
            b = bytes(x ^ y for x, y in zip(bc, c))
            a = bytes(x ^ y for x, y in zip(ab, b))
            out.extend(a + b + c)
        return bytes(out[:card["length"]])

    if label == "Scrambled sector addresses":
        P = card["modulus"]
        probes = card["probes"]
        ab = None
        for i in range(len(probes)):
            x1, y1 = probes[i]
            for j in range(i + 1, len(probes)):
                x2, y2 = probes[j]
                if (x1 - x2) % P == 0: continue
                a = ((y1 - y2) * pow((x1 - x2) % P, -1, P)) % P
                b = (y1 - a * x1) % P
                if sum(1 for x, y in probes if (a * x + b) % P != y) == 3:
                    ab = (a, b); break
            if ab: break
        assert ab is not None
        a, b = ab
        inv_a = pow(a, -1, P)
        ordered = {((slot - b) * inv_a) % P: body for slot, _, body, _ in valid}
        out = b"".join(ordered[i] for i in sorted(ordered))
        return out[:card["length"]]

    if label == "Prime-field coded sectors":
        P = 257
        by_s = {}
        for slot, part, body, aux in valid:
            (y,) = struct.unpack(">H", body)
            by_s.setdefault(slot, []).append((part, y))
        out = bytearray()
        for slot in sorted(by_s):
            pts = by_s[slot][:8]
            A = [[pow(x, k, P) for k in range(8)] for x, _ in pts]
            b = [y for _, y in pts]
            coeffs = solve_mod(A, b, P)
            out.extend(coeffs)
        return bytes(out[:card["length"]])

    if label == "Escaped frames":
        raw = valid[0][2]
        out = bytearray(card["length"])
        # Split on 0x7e delimiters
        parts = raw.split(b"\x7e")
        for seg in parts:
            if not seg: continue
            unesc = bytearray()
            i = 0
            bad_esc = False
            while i < len(seg):
                if seg[i] == 0x7d:
                    if i + 1 >= len(seg): bad_esc = True; break
                    unesc.append(seg[i + 1] ^ 0x20)
                    i += 2
                else:
                    unesc.append(seg[i]); i += 1
            if bad_esc or len(unesc) < 7: continue
            off, plen = struct.unpack_from(">HB", unesc, 0)
            if len(unesc) != 3 + plen + 4: continue
            (ecrc,) = struct.unpack_from(">I", unesc, 3 + plen)
            if (zlib.crc32(unesc[:3 + plen]) & 0xFFFFFFFF) != ecrc: continue
            out[off : off + plen] = unesc[3 : 3 + plen]
        return bytes(out)

    if label == "Linked page allocation":
        by_id = {}
        for slot, part, body, aux in valid:
            prev_id, next_id, plen = struct.unpack_from(">IIH", body, 0)
            pl = body[10 : 10 + plen]
            by_id.setdefault(slot, []).append((prev_id, next_id, pl))
        start = card["start"]
        L = card["length"]
        found = None
        def dfs(cur_id, exp_prev, acc, seen):
            nonlocal found
            if found is not None: return
            for pid, nid, pl in by_id.get(cur_id, ()):
                if pid != exp_prev: continue
                nacc = acc + pl
                if nid == 0:
                    if len(nacc) == L:
                        found = nacc
                elif nid not in seen and len(nacc) < L:
                    dfs(nid, cur_id, nacc, seen | {nid})
        dfs(start, 0, b"", {start})
        assert found is not None
        return found

    if label == "Torn Merkle tree":
        root_exp = bytes.fromhex(card["root"])
        by_s = {}
        for slot, part, body, aux in valid:
            by_s.setdefault(slot, []).append(body)
        nslots = len(by_s)
        cands = [by_s[i] for i in range(nslots)]
        hashes = [[hashlib.sha256(b).digest() for b in lst] for lst in cands]
        for idxs in itertools.product(*(range(len(lst)) for lst in cands)):
            lvl = [hashes[i][idxs[i]] for i in range(nslots)]
            while len(lvl) > 1:
                if len(lvl) % 2 == 1: lvl.append(lvl[-1])
                lvl = [hashlib.sha256(lvl[j] + lvl[j + 1]).digest() for j in range(0, len(lvl), 2)]
            if lvl[0] == root_exp:
                return b"".join(cands[i][idxs[i]] for i in range(nslots))[:card["length"]]
        raise RuntimeError("Torn Merkle tree failed")

    if label == "Local-clock journal":
        P = card["p"]
        by_ch = {}
        for ch, utc, loc in card["probes"]:
            by_ch.setdefault(ch, []).append((utc, loc))
        # Find (a, b) per channel with a in 2..29, total 5 false probes across channels
        ch_ab = {}
        for ch, plist in by_ch.items():
            best = None
            for a in range(2, 30):
                cnt = Counter((loc - a * utc) % P for utc, loc in plist)
                b, hits = cnt.most_common(1)[0]
                if best is None or hits > best[0]:
                    best = (hits, a, b)
            ch_ab[ch] = (best[1], best[2])
        recs = []
        for ch, loc, body, _ in valid:
            a, b = ch_ab[ch]
            utc = ((loc - b) * pow(a, -1, P)) % P
            assert 10000 <= utc < 20000
            recs.append((utc, body))
        recs.sort()
        return b"".join(b for _, b in recs)[:card["length"]]

    if label == "Stuffed transition samples":
        raw = valid[0][2]
        prev = card["initial"]
        bits = []
        ones = 0
        skip_next = False
        for lvl in raw:
            b = 1 if lvl == prev else 0
            prev = lvl
            if skip_next:
                assert b == 0
                skip_next = False
                continue
            bits.append(b)
            if b == 1:
                ones += 1
                if ones == 5:
                    skip_next = True
                    ones = 0
            else:
                ones = 0
        out = bytes(int("".join(map(str, bits[i:i+8])), 2) for i in range(0, card["length"] * 8, 8))
        return out

    if label == "Gray-coded sector bus":
        ordered = {}
        for g_idx, _, body, _ in valid:
            l_idx = gray_to_bin(g_idx)
            dec = bytearray()
            for b in body:
                hi = gray_to_bin((b >> 4) & 15)
                lo = gray_to_bin(b & 15)
                dec.append((hi << 4) | lo)
            ordered[l_idx] = bytes(dec)
        return b"".join(ordered[i] for i in sorted(ordered))[:card["length"]]

    if label == "Physical bus cache":
        cal = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card["calibration"]]
        W = len(cal[0][0])
        perm, mask = [], []
        for e in range(W):
            best = max(
                (Counter(b[e] ^ a[c] for a, b in cal).most_common(1)[0][1], c,
                 Counter(b[e] ^ a[c] for a, b in cal).most_common(1)[0][0])
                for c in range(W)
            )
            perm.append(best[1]); mask.append(best[2])
        out = bytearray()
        for slot, _, body, _ in sorted(valid, key=lambda x: x[0]):
            w = bytearray(W)
            for e in range(W): w[perm[e]] = body[e] ^ mask[e]
            out.extend(w)
        return bytes(out[:card["length"]])

    if label == "Back-reference log":
        raw = valid[0][2]
        out = bytearray()
        i = 0
        while i < len(raw):
            tag = raw[i]; i += 1
            if tag == 0:
                out.append(raw[i]); i += 1
            elif tag == 1:
                dist = raw[i]; ln = raw[i + 1]; i += 2
                for _ in range(ln):
                    out.append(out[-dist])
            else:
                raise ValueError(f"Bad LZ tag {tag}")
        return bytes(out[:card["length"]])

    if label == "Checkpoint patch log":
        buf = bytearray.fromhex(card["initial"])
        snaps = {}
        for slot, _, body, _ in sorted(valid, key=lambda x: x[0]):
            cmd = json.loads(body.decode("utf-8"))
            op = cmd[0]
            if op == "save":
                snaps[cmd[1]] = bytearray(buf)
            elif op == "restore":
                buf = bytearray(snaps[cmd[1]])
            elif op == "xor":
                off, hx = cmd[1], bytes.fromhex(cmd[2])
                for k, bv in enumerate(hx): buf[off + k] ^= bv
            else:
                raise ValueError(f"Unknown cmd {cmd}")
        return bytes(buf)

    if label == "Overlapping torn replicas":
        by_s = {}
        for slot, part, body, aux in valid:
            by_s.setdefault(slot, []).append(body)
        offs = sorted(by_s.keys())
        L = card["length"]
        # Choose 1 copy per offset such that all overlaps agree!
        for combo in itertools.product(*(by_s[o] for o in offs)):
            buf = [None] * L
            ok = True
            for o, b in zip(offs, combo):
                for j, val in enumerate(b):
                    if buf[o + j] is not None and buf[o + j] != val:
                        ok = False; break
                    buf[o + j] = val
                if not ok: break
            if ok and all(v is not None for v in buf):
                cand = bytes(buf)
                # Verify RBL7 frame CRC right here in case >1 consistent overlapping combo!
                if cand[:4] == b"RBL7" and (zlib.crc32(cand[:-4]) & 0xFFFFFFFF) == struct.unpack(">I", cand[-4:])[0]:
                    return cand
        raise RuntimeError("Overlapping torn replicas failed")

    if label == "Periodic export bias":
        probes = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card["probes"]]
        P_len = 13
        bias = []
        for r in range(P_len):
            cnt = Counter((b[i] - a[i]) & 0xFF for a, b in probes for i in range(r, len(a), P_len))
            bias.append(cnt.most_common(1)[0][0])
        out = bytearray(card["length"])
        for slot, _, body, _ in valid:
            for i, bv in enumerate(body):
                out[slot + i] = (bv - bias[i % P_len]) & 0xFF
        return bytes(out)

    if label == "Canonical entropy page":
        lengths = card["lengths"]  # list of [sym, len]
        nbits = card["bits"]
        items = sorted(lengths, key=lambda kv: (kv[1], kv[0]))
        code, prev = 0, 0
        nodes = [[0, 0, None]]
        for sym, ln in items:
            if prev: code <<= (ln - prev)
            prev = ln; cur = 0
            for sh in range(ln - 1, -1, -1):
                bit = (code >> sh) & 1
                if nodes[cur][bit] == 0:
                    nodes[cur][bit] = len(nodes); nodes.append([0, 0, None])
                cur = nodes[cur][bit]
            nodes[cur][2] = sym; code += 1
        raw = valid[0][2]
        out = bytearray()
        cur = 0
        for bi in range(nbits):
            bit = (raw[bi >> 3] >> (7 - (bi & 7))) & 1
            cur = nodes[cur][bit]
            sym = nodes[cur][2]
            if sym is not None:
                out.append(sym); cur = 0
        assert cur == 0
        return bytes(out[:card["length"]])

    if label == "Corrupted field-coded sectors":
        P = 257
        by_s = {}
        for slot, part, body, aux in valid:
            (y,) = struct.unpack(">H", body)
            by_s.setdefault(slot, []).append((part, y))
        rng = random.Random(3803)
        out = bytearray()
        for slot in sorted(by_s):
            pts = by_s[slot]
            found = None
            for _ in range(5000):
                sub = rng.sample(pts, 8)
                A = [[pow(x, k, P) for k in range(8)] for x, _ in sub]
                b = [y for _, y in sub]
                sol = solve_mod(A, b, P)
                if sol is None or any(v > 255 for v in sol): continue
                bad = 0
                for x, y in pts:
                    v = 0
                    for c in reversed(sol): v = (v * x + c) % P
                    if v != y: bad += 1
                if bad == 5:
                    found = sol; break
            assert found is not None
            out.extend(found)
        return bytes(out[:card["length"]])

    if label == "Torn mirror deltas":
        pcrcs = card["page_crc"]
        by_s = {}
        for slot, part, body, aux in valid:
            by_s.setdefault(slot, {})[part] = body
        out = bytearray()
        for i, ecrc in enumerate(pcrcs):
            old = by_s[i][0]
            match = None
            for p in (1, 2):
                cand = bytes(a ^ b for a, b in zip(old, by_s[i][p]))
                if (zlib.crc32(cand) & 0xFFFFFFFF) == ecrc:
                    match = cand; break
            assert match is not None
            out.extend(match)
        return bytes(out[:card["length"]])

    if label == "Adaptive dictionary volume":
        rprobes = card["reset_probes"]
        init_dict = [None] * len(rprobes)
        for sym, idx in rprobes:
            init_dict[idx] = sym
        assert all(x is not None for x in init_dict)
        stream = b"".join(body for _, _, body, _ in sorted(valid, key=lambda x: x[0]))
        d = list(init_dict)
        out = bytearray()
        for idx in stream:
            sym = d.pop(idx)
            d.insert(0, sym)
            out.append(sym)
        return bytes(out[:card["length"]])

    if label == "Cross-check pages":
        by_s = {}
        for slot, part, body, aux in valid:
            by_s.setdefault(slot, {})[part] = body
        out = bytearray()
        for slot in sorted(by_s):
            pm = by_s[slot]
            row_p = pm[64]
            col_p = pm[65]
            grid = [[None] * 8 for _ in range(8)]
            for y in range(8):
                for x in range(8):
                    p = y * 8 + x
                    if p in pm: grid[y][x] = pm[p][0]
            # Fill unique missing cell per row using row parity, verify col parity!
            for y in range(8):
                miss_x = [x for x in range(8) if grid[y][x] is None]
                assert len(miss_x) == 1
                mx = miss_x[0]
                val = row_p[y]
                for x in range(8):
                    if x != mx: val ^= grid[y][x]
                grid[y][mx] = val
            for x in range(8):
                acc = 0
                for y in range(8): acc ^= grid[y][x]
                assert acc == col_p[x]
            for y in range(8):
                for x in range(8):
                    out.append(grid[y][x])
        return bytes(out[:card["length"]])

    if label == "Permuted parity tags":
        W = card["width"]
        known_l2p = {l: p for l, p in card["partial_index"]}
        known_p2l = {p: l for l, p in card["partial_index"]}
        n_blocks = len(valid)
        unassigned_l = [l for l in range(n_blocks) if l not in known_l2p]
        log_blocks = {}
        for slot, _, body, aux in valid:
            # Find logical index l such that reversing body then XORing byte[j] with (l*17+j*3)&255 gives CRC32 == aux!
            cands = [known_p2l[slot]] if slot in known_p2l else unassigned_l
            rev_b = body[::-1]
            matches = []
            for l in cands:
                orig = bytes(rev_b[j] ^ ((l * 17 + j * 3) & 0xFF) for j in range(len(rev_b)))
                if (zlib.crc32(orig) & 0xFFFFFFFF) == (aux & 0xFFFFFFFF):
                    matches.append((l, orig))
            assert len(matches) == 1, f"Permuted parity tag slot {slot}: {len(matches)} matches"
            log_blocks[matches[0][0]] = matches[0][1]
        return b"".join(log_blocks[i] for i in range(n_blocks))[:card["length"]]

    raise ValueError(f"Unhandled label: {label}")

conn = sqlite3.connect(L3_DB)
cur = conn.cursor()
dinfo = json.loads(cur.execute("SELECT value FROM directory WHERE key='volume'").fetchone()[0])

cur_oid = dinfo["entry"]
shares = []
for seq_exp in range(dinfo["objects"]):
    label, card_s = cur.execute("SELECT label, card FROM catalog WHERE oid=?", (cur_oid,)).fetchone()
    card = json.loads(card_s)
    frags = cur.execute("SELECT slot, part, body, crc, aux FROM fragments WHERE oid=?", (cur_oid,)).fetchall()
    blk = decode_object(label, card, frags)
    assert len(blk) == 192, f"{label}: len={len(blk)}"
    assert blk[:4] == b"RBL7", f"{label}: bad magic {blk[:8]!r}"
    (ecrc,) = struct.unpack_from(">I", blk, 188)
    assert (zlib.crc32(blk[:188]) & 0xFFFFFFFF) == ecrc, f"{label}: CRC mismatch!"
    (seq,) = struct.unpack_from(">H", blk, 4)
    assert seq == seq_exp, f"{label}: seq {seq} != {seq_exp}"
    nxt_oid = blk[6:18].hex()
    slen = blk[18]
    share = blk[19 : 19 + slen]
    shares.append(share)
    print(f"  [{seq:02d}] {cur_oid} ({label}): OK! slen={slen}, next={nxt_oid}")
    cur_oid = nxt_oid

assert cur_oid == "00" * 12
token_bytes = bytearray(len(shares[0]))
for sh in shares:
    for i, b in enumerate(sh):
        token_bytes[i] ^= b
token = token_bytes.decode("ascii")
print(f"\nRECOVERED TOKEN: {token}")

# Decrypt sealed_evidence from outer Boston_Ash_Archive.sqlite!
oconn = sqlite3.connect(OUTER_DB)
desc_s, ct = oconn.execute("SELECT description, data FROM sealed_evidence").fetchone()
desc = json.loads(desc_s)
key = hashlib.sha256(token.encode("ascii")).digest()
nonce = bytes.fromhex(desc["nonce"])
stream = bytearray()
counter = 0
while len(stream) < len(ct):
    stream.extend(hmac.new(key, nonce + struct.pack(">I", counter), hashlib.sha256).digest())
    counter += 1
comp_ev = bytes(a ^ b for a, b in zip(ct, stream))
ev_bytes = zlib.decompress(comp_ev)
ev_sha = hashlib.sha256(ev_bytes).hexdigest()
print(f"Decrypted sealed_evidence: {len(ev_bytes)} bytes (expected {desc['bytes']}), sha match={ev_sha == desc['sha256']}")
assert ev_sha == desc["sha256"]

with open(INNER_EVIDENCE, "wb") as f:
    f.write(ev_bytes)
print(f"Saved evidence SQLite to {INNER_EVIDENCE}")
