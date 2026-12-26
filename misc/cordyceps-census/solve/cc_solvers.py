import base64
from collections import Counter
import hashlib
import heapq
import io
import itertools
import json
import math
import os
import random
import re
import struct
import wave
import zlib
import numpy as np

# ===================== Math / Linear Algebra Helpers =====================

def solve_mod(A_in, b_in, p):
    n = len(b_in)
    M = [list(A_in[r]) + [b_in[r] % p] for r in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % p != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        M[col] = [(v * inv) % p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(n + 1)]
    return [M[r][n] for r in range(n)]

def solve_mod_multi(A_in, B_in, p):
    n = len(A_in)
    k = len(B_in[0])
    M = [list(A_in[r]) + list(B_in[r]) for r in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % p != 0:
                piv = r
                break
        if piv is None:
            return None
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
                if col in pivots:
                    row ^= pivots[col]
                else:
                    pivots[col] = row
                    break
        else:
            if (row >> nvars) & 1:
                return None
    if len(pivots) < nvars:
        return None
    sol = 0
    for col in range(nvars - 1, -1, -1):
        row = pivots[col]
        val = (row >> nvars) & 1
        higher = (row & ((1 << nvars) - 1)) ^ (1 << col)
        if (higher & sol).bit_count() & 1:
            val ^= 1
        if val:
            sol |= (1 << col)
    return sol

def inv_gf2(A_rows, W):
    mat = [A_rows[i] | (1 << (W + i)) for i in range(W)]
    for col in range(W):
        piv = next(r for r in range(col, W) if (mat[r] >> col) & 1)
        mat[col], mat[piv] = mat[piv], mat[col]
        for r in range(W):
            if r != col and ((mat[r] >> col) & 1):
                mat[r] ^= mat[col]
    return [mat[i] >> W for i in range(W)]

def apply_gf2(rows, v):
    out = 0
    for i, r in enumerate(rows):
        if (r & v).bit_count() & 1:
            out |= (1 << i)
    return out

def eval_poly(coeffs, x, p):
    v = 0
    for c in reversed(coeffs):
        v = (v * x + c) % p
    return v

def poly_mul(a, b, p):
    res = [0] * (len(a) + len(b) - 1)
    for i, ai in enumerate(a):
        for j, bj in enumerate(b):
            res[i + j] = (res[i + j] + ai * bj) % p
    return res

def mod_sqrt(a, p):
    a %= p
    if a == 0:
        return 0
    assert pow(a, (p - 1) // 2, p) == 1
    q = p - 1
    s = 0
    while q % 2 == 0:
        q //= 2
        s += 1
    z = 2
    while pow(z, (p - 1) // 2, p) != p - 1:
        z += 1
    m = s
    c = pow(z, q, p)
    t = pow(a, q, p)
    r = pow(a, (q + 1) // 2, p)
    while t != 1:
        i = 1
        tmp = (t * t) % p
        while tmp != 1:
            tmp = (tmp * tmp) % p
            i += 1
        b = pow(c, 1 << (m - i - 1), p)
        m = i
        c = (b * b) % p
        t = (t * c) % p
        r = (r * b) % p
    return r

def is_prime(n):
    if n < 2: return False
    if n % 2 == 0: return n == 2
    d = 3
    while d * d <= n:
        if n % d == 0: return False
        d += 2
    return True

def rol8(v, k):
    k &= 7
    return ((v << k) | (v >> (8 - k))) & 0xFF if k else v

def ror8(v, k):
    k &= 7
    return ((v >> k) | (v << (8 - k))) & 0xFF if k else v

def rol16(v, k):
    k &= 15
    return ((v << k) | (v >> (16 - k))) & 0xFFFF if k else v

def ror16(v, k):
    k &= 15
    return ((v >> k) | (v << (16 - k))) & 0xFFFF if k else v

GF_MUL = [[0] * 256 for _ in range(256)]
for _a in range(256):
    for _b in range(256):
        aa, bb, res = _a, _b, 0
        for _ in range(8):
            if bb & 1:
                res ^= aa
            hi = aa & 0x80
            aa = (aa << 1) & 0xFF
            if hi:
                aa ^= 0x1B
            bb >>= 1
        GF_MUL[_a][_b] = res

GF_INV = [0] * 256
for _a in range(1, 256):
    for _b in range(1, 256):
        if GF_MUL[_a][_b] == 1:
            GF_INV[_a] = _b
            break

def solve_gf256_multi(A_in, B_in):
    n = len(A_in)
    k = len(B_in[0])
    M = [list(A_in[r]) + list(B_in[r]) for r in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = GF_INV[M[col][col]]
        M[col] = [GF_MUL[v][inv] for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [M[r][c] ^ GF_MUL[f][M[col][c]] for c in range(n + k)]
    return [M[r][n:] for r in range(n)]

def decode_bmp_bgr(b64_str):
    raw = base64.b64decode(b64_str)
    assert raw[:2] == b"BM"
    off = struct.unpack_from("<I", raw, 10)[0]
    w, h = struct.unpack_from("<ii", raw, 18)
    bpp = struct.unpack_from("<H", raw, 28)[0]
    assert bpp == 24
    top_down = h < 0
    h = abs(h)
    row_stride = (w * 3 + 3) & ~3
    img = np.zeros((h, w, 3), dtype=np.uint8)
    for r in range(h):
        src_r = r if top_down else (h - 1 - r)
        start = off + src_r * row_stride
        row_bytes = np.frombuffer(raw[start : start + w * 3], dtype=np.uint8)
        img[r] = row_bytes.reshape((w, 3))
    return img

def by_name(obs):
    return {x["name"]: x for x in obs}

def check_sha(ans, data):
    if "answer_sha256" in data:
        h = hashlib.sha256(ans.encode("utf-8")).hexdigest()
        assert h == data["answer_sha256"], f"SHA mismatch: got {h}, expected {data['answer_sha256']}"

SOLVERS = {}

def register(name):
    def dec(fn):
        SOLVERS[name] = fn
        return fn
    return dec

# ===================== Registered Solvers =====================

@register("Glass Orchard: False Plates")
def solve_glass_orchard(spec, obs):
    files = by_name(obs)
    card = files["plate-card.json"]["json"]
    f0, f1, f2 = [tuple(c) for c in card["fiducial_bgr"]]
    frame_bytes = card["frame_bytes"]
    combined_crc = card["combined_crc32"]

    plate_indices = sorted({
        int(m.group(1))
        for nm in files
        if (m := re.match(r"plate-(\d+)-reference\.bmp", nm))
    })

    parts = {0: [], 1: [], 2: []}
    for pi in plate_indices:
        ref = decode_bmp_bgr(files[f"plate-{pi}-reference.bmp"]["base64"])
        exp = decode_bmp_bgr(files[f"plate-{pi}-exposed.bmp"]["base64"])
        H, W, _ = ref.shape
        # Find exact BGR pixel coords (x, y)
        p0s = list(zip(*np.where((ref[:,:,0]==f0[0]) & (ref[:,:,1]==f0[1]) & (ref[:,:,2]==f0[2]))))
        p1s = set(zip(*np.where((ref[:,:,0]==f1[0]) & (ref[:,:,1]==f1[1]) & (ref[:,:,2]==f1[2]))))
        p2s = set(zip(*np.where((ref[:,:,0]==f2[0]) & (ref[:,:,1]==f2[1]) & (ref[:,:,2]==f2[2]))))
        # (r, c) -> y=r, x=c
        found_plate = []
        for y0, x0 in p0s:
            for y1, x1 in p1s:
                dx = x1 - x0
                dy = y1 - y0
                if not ((dx == 0 and dy != 0) or (dy == 0 and dx != 0)):
                    continue
                # perpendicular equal length vectors for (0,1)
                for vx2, vy2 in [(-dy, dx), (dy, -dx)]:
                    x2, y2 = x0 + vx2, y0 + vy2
                    if (y2, x2) not in p2s:
                        continue
                    # Check all logical cells 0..15, 0..15 in bounds
                    xs_end = [x0, x0 + 15 * dx, x0 + 15 * vx2, x0 + 15 * dx + 15 * vx2]
                    ys_end = [y0, y0 + 15 * dy, y0 + 15 * vy2, y0 + 15 * dy + 15 * vy2]
                    if min(xs_end) < 0 or max(xs_end) >= W or min(ys_end) < 0 or max(ys_end) >= H:
                        continue
                    for c_off in (0, 1, 2):
                        bits = []
                        for ly in range(1, 16):
                            for lx in range(1, 16):
                                px = x0 + lx * dx + ly * vx2
                                py = y0 + lx * dy + ly * vy2
                                ch = (lx + 2 * ly + c_off) % 3
                                bits.append((int(exp[py, px, ch]) ^ int(ref[py, px, ch])) & 1)
                        # Pack first frame_bytes*8 bits MSB-first
                        raw = bytearray()
                        for bi in range(0, frame_bytes * 8, 8):
                            val = 0
                            for k in range(8):
                                val = (val << 1) | bits[bi + k]
                            raw.append(val)
                        pidx = raw[0]
                        plen = raw[1]
                        if pidx in (0, 1, 2) and plen == 20:
                            body = bytes(raw[:22])
                            (crc_exp,) = struct.unpack(">I", raw[22:26])
                            if (zlib.crc32(body) & 0xffffffff) == crc_exp:
                                msg_part = bytes(raw[2:22])
                                if all(32 <= b <= 126 for b in msg_part):
                                    found_plate.append((pidx, msg_part.decode("ascii")))
        assert len(found_plate) >= 1, f"No valid frame on plate {pi}"
        for pidx, mp in set(found_plate):
            parts[pidx].append(mp)

    # Combine parts 0, 1, 2 to match combined_crc
    for a in parts[0]:
        for b in parts[1]:
            for c in parts[2]:
                full = a + b + c
                if (zlib.crc32(full.encode("ascii")) & 0xffffffff) == combined_crc:
                    return full
    raise RuntimeError("No combination matched combined_crc32")

@register("Overlapping Export")
def solve_overlapping_export(spec, obs):
    data = obs[0]["json"]
    m = re.search(r"(\d+)-cell source", spec)
    N = int(m.group(1))
    src = {}
    for start, rot, frag in data["records"]:
        L = len(frag)
        for j in range(L):
            val = frag[(j - rot) % L]
            idx = (start + j) % N
            if idx in src:
                assert src[idx] == val, f"Overlap conflict at {idx}: {src[idx]} vs {val}"
            else:
                src[idx] = val
    ans = ",".join(str(src[i]) for i in data["indices"])
    check_sha(ans, data)
    return ans

@register("Postfix Scriptorium")
def solve_postfix_scriptorium(spec, obs):
    d0 = obs[0]["json"]
    OPS = {
        "ADD": lambda a, b: (a + b) & 0xFF,
        "SUB": lambda a, b: (a - b) & 0xFF,
        "MUL": lambda a, b: (a * b) & 0xFF,
        "XOR": lambda a, b: a ^ b,
        "ROL": lambda a, b: rol8(a, b),
        "MIX": lambda a, b: (3 * a + 5 * b) & 0xFF,
    }
    def eval_expr(expr, mp):
        st = []
        for tok in expr:
            if isinstance(tok, int): st.append(tok)
            else:
                b = st.pop(); a = st.pop()
                st.append(OPS[mp[tok]](a, b))
        return st[0]
    tags = d0["operators"]
    for perm in itertools.permutations(OPS.keys()):
        mp = dict(zip(tags, perm))
        if sum(1 for c in d0["calibration"] if eval_expr(c["expression"], mp) != c["result"]) == d0["faults"]:
            msg_b = bytes(eval_expr(e, mp) for e in d0["program"])
            if (zlib.crc32(msg_b) & 0xffffffff) == d0["crc32"]:
                pairs = ",".join(f"{t}:{mp[t]}" for t in sorted(tags))
                return f"{msg_b.decode('ascii')}|{pairs}"
    raise RuntimeError("Postfix Scriptorium failed")

@register("Resonance Kernel")
def solve_resonance_kernel(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    cal = files["impulse-calibration.json"]
    ring = files["shuffled-ring.json"]
    K = cal["kernel_length"]
    trials = cal["trials"]
    rng = random.Random(42)
    kernel = None
    for _ in range(20000):
        sub = rng.sample(trials, K)
        A = np.array([[x[i] for i in range(1, K)] + [1] for x, y in sub], dtype=float)
        b = np.array([y - x[0] for x, y in sub], dtype=float)
        if abs(np.linalg.det(A)) < 1e-6: continue
        sol = np.linalg.solve(A, b)
        cand = [int(round(v)) for v in sol]
        c = [1] + cand[:K - 1]
        bias = cand[K - 1]
        if not all(cal["coefficient_range"][0] <= v <= cal["coefficient_range"][1] for v in c): continue
        if not (cal["bias_range"][0] <= bias <= cal["bias_range"][1]): continue
        if sum(1 for x, y in trials if sum(ci * xi for ci, xi in zip(c, x)) + bias != y) == cal["faults"]:
            kernel = (c, bias)
            break
    assert kernel is not None
    c, bias = kernel
    samples = ring["samples"]
    hist = ring["history_oldest_first"]
    hl = len(hist)
    for rot in range(len(samples)):
        ys = samples[rot:] + samples[:rot]
        buf = list(hist)
        ok = True
        for y in ys:
            x_cur = y - bias - sum(c[k] * buf[-k] for k in range(1, K))
            if not (0 <= x_cur <= 127):
                ok = False; break
            buf.append(x_cur)
        if ok:
            mb = bytes(buf[hl:])
            if (zlib.crc32(mb) & 0xffffffff) == ring["message_crc32"]:
                return f"{mb.decode('ascii')}|{','.join(map(str, c + [bias]))}"
    raise RuntimeError("Resonance Kernel failed")

@register("Clockwork Oracle: Scrambled Register Bus")
def solve_clockwork_oracle(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    cal = files["calibration.json"]
    prog = files["program.json"]
    nreg = cal["registers"]
    traces = cal["compound_traces"]
    export_order = []
    for slot in range(nreg):
        scores = sorted(
            ((sum(1 for tr in traces if bytes.fromhex(tr["before"])[c] == bytes.fromhex(tr["exported_after"])[slot]), c)
             for c in range(nreg)),
            reverse=True,
        )
        export_order.append(scores[0][1])
    def unscramble(eb):
        out = bytearray(nreg)
        for s, c in enumerate(export_order): out[c] = eb[s]
        return bytes(out)
    parsed = [(bytes.fromhex(tr["before"]), tr["instructions"], unscramble(bytes.fromhex(tr["exported_after"]))) for tr in traces]
    opcodes = sorted({ins[0] for _, ins_l, _ in parsed for ins in ins_l} | {ins[0] for ins in prog["instructions"]})
    def run_vm(regs, instrs, mp):
        r = list(regs)
        for op, a, b in instrs:
            nm = mp[op]
            if nm == "XOR": r[a] ^= b
            elif nm == "ADD": r[a] = (r[a] + b) & 0xFF
            elif nm == "ROL": r[a] = rol8(r[a], b)
            elif nm == "SWAP":
                if b >= nreg or a == b: return None
                r[a], r[b] = r[b], r[a]
            elif nm == "MIX":
                if b >= nreg or a == b: return None
                r[a] = (r[a] + r[b]) & 0xFF
            elif nm == "MUL": r[a] = (r[a] * (b | 1)) & 0xFF
            elif nm == "XORMIX":
                if b >= nreg or a == b: return None
                r[a] ^= r[b]
        return bytes(r)
    def inv_vm(regs, instrs, mp):
        r = list(regs)
        for op, a, b in reversed(instrs):
            nm = mp[op]
            if nm == "XOR": r[a] ^= b
            elif nm == "ADD": r[a] = (r[a] - b) & 0xFF
            elif nm == "ROL": r[a] = ror8(r[a], b)
            elif nm == "SWAP": r[a], r[b] = r[b], r[a]
            elif nm == "MIX": r[a] = (r[a] - r[b]) & 0xFF
            elif nm == "MUL": r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xFF
            elif nm == "XORMIX": r[a] ^= r[b]
        return bytes(r)
    found = None
    for perm in itertools.permutations(["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]):
        mp = dict(zip(opcodes, perm))
        if all(run_vm(bef, ins_l, mp) == aft for bef, ins_l, aft in parsed):
            found = mp; break
    assert found is not None
    tc = unscramble(bytes.fromhex(prog["exported_terminal"]))
    ic = inv_vm(tc, prog["instructions"], found)
    assert run_vm(ic, prog["instructions"], found) == tc
    return f"{ic.hex()}|{','.join(map(str, export_order))}|{','.join(f'{op}:{found[op]}' for op in sorted(opcodes))}"

@register("State Bus")
def solve_state_bus(spec, obs):
    p1 = obs[0]["json"]
    trans = {(s, out): (inp, ns) for s, inp, out, ns in p1["probes"]}
    cur = 0
    inps = []
    for out in p1["target"]:
        inp, cur = trans[(cur, out)]
        inps.append(str(inp))
    ans = "".join(inps)
    check_sha(ans, p1)
    return ans

@register("Halfword Machine")
def solve_halfword_machine(spec, obs):
    p0 = obs[0]["json"]
    probes, prog, term = p0["probes"], p0["program"], p0["terminal"]
    nreg = len(term)
    opcodes = sorted({ins[0] for _, il, _ in probes for ins in il} | {ins[0] for ins in prog})
    def run_hw(regs, instrs, mp):
        r = list(regs)
        for op, a, b in instrs:
            nm = mp[op]
            if nm == "XOR": r[a] ^= b
            elif nm == "ADD": r[a] = (r[a] + b) & 0xFFFF
            elif nm == "ROT": r[a] = rol16(r[a], b)
            elif nm == "SWAP":
                if b >= nreg: return None
                r[a], r[b] = r[b], r[a]
            elif nm == "MIX":
                if b >= nreg or a == b: return None
                r[a] = (r[a] + r[b]) & 0xFFFF
            elif nm == "MUL": r[a] = (r[a] * ((2 * b + 1) & 0xFFFF)) & 0xFFFF
            elif nm == "ANDXOR":
                if b >= nreg or a == b: return None
                r[a] ^= (r[b] & 0xFFF0)
        return r
    def inv_hw(regs, instrs, mp):
        r = list(regs)
        for op, a, b in reversed(instrs):
            nm = mp[op]
            if nm == "XOR": r[a] ^= b
            elif nm == "ADD": r[a] = (r[a] - b) & 0xFFFF
            elif nm == "ROT": r[a] = ror16(r[a], b)
            elif nm == "SWAP": r[a], r[b] = r[b], r[a]
            elif nm == "MIX": r[a] = (r[a] - r[b]) & 0xFFFF
            elif nm == "MUL": r[a] = (r[a] * pow((2 * b + 1) & 0xFFFF, -1, 65536)) & 0xFFFF
            elif nm == "ANDXOR": r[a] ^= (r[b] & 0xFFF0)
        return r
    found = None
    for perm in itertools.permutations(["XOR", "ADD", "ROT", "SWAP", "MIX", "MUL", "ANDXOR"]):
        mp = dict(zip(opcodes, perm))
        if all(run_hw(bef, il, mp) == aft for bef, il, aft in probes):
            found = mp; break
    assert found is not None
    init = inv_hw(term, prog, found)
    assert run_hw(init, prog, found) == term
    ans = ",".join(map(str, init))
    check_sha(ans, p0)
    return ans

@register("Binary Lattice")
def solve_binary_lattice(spec, obs):
    p1 = obs[0]["json"]
    W = p1["width"]
    traces = p1["traces"]
    max_f = p1["max_faults_per_output_bit"]
    aug_xs = [x | (1 << W) for x, _ in traces]
    ys = [y for _, y in traces]
    rng = random.Random(123)
    A_rows = []
    c_vec = 0
    for bit in range(W):
        y_bits = [(y >> bit) & 1 for y in ys]
        found = None
        for _ in range(10000):
            idxs = rng.sample(range(len(traces)), W + 1)
            sol = solve_gf2([aug_xs[i] for i in idxs], [y_bits[i] for i in idxs], W + 1)
            if sol is None: continue
            errs = sum(1 for i in range(len(traces)) if ((aug_xs[i] & sol).bit_count() & 1) != y_bits[i])
            if errs <= max_f:
                found = sol; break
        assert found is not None
        A_rows.append(found & ((1 << W) - 1))
        if (found >> W) & 1: c_vec |= (1 << bit)
    A_inv = inv_gf2(A_rows, W)
    hexw = (W + 3) // 4
    return ",".join(f"{apply_gf2(A_inv, y ^ c_vec):0{hexw}x}" for y in p1["capture"])

@register("Parity-Coupled Permutation")
def solve_parity_coupled_perm(spec, obs):
    p0 = obs[0]["json"]
    probes = p0["probes"]
    N = len(probes)
    W = 32
    xbits = [0] * W
    ybits = [0] * W
    for idx, (x, y) in enumerate(probes):
        for b in range(W):
            if (x >> b) & 1: xbits[b] |= (1 << idx)
            if (y >> b) & 1: ybits[b] |= (1 << idx)
    pairs = {}
    for i in range(1, W):
        diff_y = ybits[0] ^ ybits[i]
        best = None
        for u in range(W):
            for v in range(u + 1, W):
                c1 = ((xbits[u] ^ xbits[v]) ^ diff_y).bit_count()
                c0 = N - c1
                err = min(c0, c1)
                cd = 0 if c1 < c0 else 1
                if best is None or err < best[0]:
                    best = (err, u, v, cd)
        pairs[i] = best
    pi0 = next(iter({pairs[1][1], pairs[1][2]} & {pairs[2][1], pairs[2][2]}))
    pi = [0] * W; pi[0] = pi0
    rel_c = [0] * W
    for i in range(1, W):
        _, u, v, cd = pairs[i]
        pi[i] = v if u == pi0 else u
        rel_c[i] = cd
    clean_par = []
    for x, y in probes:
        ones = sum(((y >> i) & 1) ^ ((x >> pi[i]) & 1) ^ rel_c[i] for i in range(W))
        clean_par.append(1 if ones > W // 2 else 0)
    aug_xs = [x | (1 << W) for x, _ in probes]
    sol = solve_gf2(aug_xs, clean_par, W + 1)
    m_mask = sol & ((1 << W) - 1)
    c0 = (sol >> W) & 1
    c_vec = 0
    for i in range(W):
        if rel_c[i] ^ c0: c_vec |= (1 << i)
    A_inv = inv_gf2([(1 << pi[i]) ^ m_mask for i in range(W)], W)
    mb = bytearray()
    for y in p0["target"]:
        mb.extend(struct.pack("<I", apply_gf2(A_inv, y ^ c_vec)))
    ans = mb.decode("ascii")
    check_sha(ans, p0)
    return ans

@register("Predicate Machine")
def solve_predicate_machine(spec, obs):
    p1 = obs[0]["json"]
    probes, prog, term = p1["probes"], p1["program"], p1["terminal"]
    opcodes = sorted({ins[0] for _, il, _ in probes for ins in il} | {ins[0] for ins in prog})
    def run_p(cells, il, mp):
        c = list(cells)
        for op, a, b, d in il:
            m = mp[op]
            if (c[b] % m) < (c[d] % m): c[a] = (c[a] + c[b]) & 0xFF
            else: c[a] ^= c[d]
        return c
    def inv_p(cells, il, mp):
        c = list(cells)
        for op, a, b, d in reversed(il):
            m = mp[op]
            if (c[b] % m) < (c[d] % m): c[a] = (c[a] - c[b]) & 0xFF
            else: c[a] ^= c[d]
        return c
    found = None
    for perm in itertools.permutations([3, 5, 7, 11]):
        mp = dict(zip(opcodes, perm))
        if all(run_p(bef, il, mp) == aft for bef, il, aft in probes):
            found = mp; break
    assert found is not None
    init = inv_p(term, prog, found)
    ans = bytes(init).hex()
    check_sha(ans, p1)
    return ans

@register("Sheared Codebook")
def solve_sheared_codebook(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    cap, cal = files["capture.json"], files["codebook-calibration.json"]
    def h74_enc(n):
        d3, d5, d6, d7 = (n>>3)&1, (n>>2)&1, (n>>1)&1, n&1
        return [d3^d5^d7, d3^d6^d7, d3, d5^d6^d7, d5, d6, d7]
    def h74_dec(bits):
        b = list(bits)
        syn = (b[0]^b[2]^b[4]^b[6]) + 2*(b[1]^b[2]^b[5]^b[6]) + 4*(b[3]^b[4]^b[5]^b[6])
        if syn: b[syn-1] ^= 1
        return (b[2]<<3)|(b[4]<<2)|(b[5]<<1)|b[6]
    train = cal["training"]
    ct = [h74_enc(n) for n, _ in train]
    ec, pe = [], []
    for e in range(7):
        best = min(
            (sum(1 for (_, ob), cn in zip(train, ct) if ob[e] != (cn[c] ^ p)), c, p)
            for c in range(7) for p in (0, 1)
        )
        ec.append(best[1]); pe.append(best[2])
    t2p = {it["tag"]: it["actual_plane"] for it in cal["plane_tags"]}
    wc = cap["word_count"]; bs = cap["bits"]
    pb = {t2p[tag]: [int(ch) for ch in bs[i*wc:(i+1)*wc]] for i, tag in enumerate(cap["planes"])}
    nibs = []
    for w in range(wc):
        cw = [0]*7
        for e in range(7): cw[ec[e]] = pb[e][w] ^ pe[e]
        nibs.append(h74_dec(cw))
    raw = bytes((nibs[i]<<4)|nibs[i+1] for i in range(0, len(nibs), 2))
    msg_b = raw[:-4]
    assert (zlib.crc32(msg_b) & 0xffffffff) == struct.unpack(">I", raw[-4:])[0]
    return f"{msg_b.decode('ascii')}|{','.join(map(str, ec))}|{''.join(map(str, pe))}"

@register("Latent Channel")
def solve_latent_channel(spec, obs):
    p1 = obs[0]["json"]
    states, T_c, E_c, st, term, ob = p1["states"], p1["transition_cost"], p1["emission_cost"], p1["start"], p1["terminal"], p1["observations"]
    S = len(states)
    dp = [(T_c[st][j] + E_c[j][ob[0]], (j,)) for j in range(S)]
    for o in ob[1:]:
        dp = [min((dp[i][0] + T_c[i][j] + E_c[j][o], dp[i][1] + (j,)) for i in range(S)) for j in range(S)]
    cost, path = dp[term]
    return f"{cost}|{''.join(states[s] for s in path)}"

@register("Integer Lifts")
def solve_integer_lifts(spec, obs):
    p0 = obs[0]["json"]
    cells = [int(x) for x in p0["terminal"]]
    for i, j, c in reversed(p0["operations"]):
        cells[i] -= c * (cells[j] ** 2)
    ans = ",".join(map(str, cells))
    check_sha(ans, p0)
    return ans

@register("Composite Register")
def solve_composite_register(spec, obs):
    p1 = obs[0]["json"]
    P, probes = p1["p"], p1["probes"]
    N, D = len(probes), len(probes[0][0])
    rng = random.Random(77)
    A_rows, b_vec = [], []
    for k in range(D):
        found = None
        for _ in range(10000):
            idxs = rng.sample(range(N), D + 1)
            sol = solve_mod([probes[i][0] + [1] for i in idxs], [probes[i][1][k] for i in idxs], P)
            if sol is None: continue
            errs = sum(1 for x, y in probes if (sum(a*xi for a, xi in zip(sol[:D], x)) + sol[D]) % P != y[k])
            if errs <= max(10, N // 4):
                if found is None or errs < found[0]:
                    found = (errs, sol[:D], sol[D])
                if errs <= 5: break
        assert found is not None
        A_rows.append(found[1]); b_vec.append(found[2])
    I_m = [[1 if r == c else 0 for c in range(D)] for r in range(D)]
    A_inv = solve_mod_multi(A_rows, I_m, P)
    raw = []
    for y in p1["target"]:
        yb = [(y[i] - b_vec[i]) % P for i in range(D)]
        raw.extend(sum(A_inv[r][c] * yb[c] for c in range(D)) % P for r in range(D))
    while raw and raw[-1] == 0: raw.pop()
    ans = bytes(raw).decode("ascii")
    check_sha(ans, p1)
    return ans

@register("Feedback Alphabet")
def solve_feedback_alphabet(spec, obs):
    p0 = obs[0]["json"]
    P0 = 251
    probes = p0["probes"]
    best = None
    for period in range(5, 11):
        for a in range(P0):
            errs, ks = 0, []
            for r in range(period):
                vals = Counter((c[i] - m[i] - a * c[i-1]) % P0 for m, c in probes for i in range(1, len(m)) if i % period == r)
                tv, tc = vals.most_common(1)[0]
                ks.append(tv)
                errs += sum(vals.values()) - tc
                if best and errs >= best[0]: break
            if best is None or errs < best[0]:
                best = (errs, period, a, ks)
    _, period, a, ks = best
    aiv = Counter((c[0] - m[0] - ks[0]) % P0 for m, c in probes).most_common(1)[0][0]
    tgt = p0["target"]
    dec = [(tgt[0] - ks[0] - aiv) % P0] + [(tgt[i] - ks[i % period] - a * tgt[i-1]) % P0 for i in range(1, len(tgt))]
    ans = bytes(dec).decode("ascii")
    check_sha(ans, p0)
    return ans

@register("Noncommuting Operations")
def solve_noncommuting_ops(spec, obs):
    p1 = obs[0]["json"]
    P1 = p1["p"]
    by_ch = {}
    for ch, bef, aft in p1["probes"]:
        by_ch.setdefault(ch, []).append((bef, aft))
    ops = {}
    for ch, pl in by_ch.items():
        i = Counter(idx for b, a in pl for idx in range(len(b)) if b[idx] != a[idx]).most_common(1)[0][0]
        best = None
        for j in range(len(pl[0][0])):
            if j == i: continue
            tested = set()
            for idx1 in range(len(pl)):
                b1, a1 = pl[idx1]; d1 = (a1[i] - b1[i]) % P1
                for idx2 in range(idx1 + 1, len(pl)):
                    b2, a2 = pl[idx2]
                    if b1[j] == b2[j]: continue
                    d2 = (a2[i] - b2[i]) % P1
                    av = ((d1 - d2) * pow((b1[j] - b2[j]) % P1, -1, P1)) % P1
                    if av == 0: continue
                    bv = (d1 - av * b1[j]) % P1
                    if (av, bv) in tested: continue
                    tested.add((av, bv))
                    m = sum(1 for b, a in pl if all((a[k] == ((b[k] + av*b[j] + bv) % P1 if k == i else b[k])) for k in range(len(b))))
                    if best is None or m > best[0]:
                        best = (m, i, j, av, bv)
        ops[ch] = best[1:]
    cells = list(p1["terminal"])
    for ch in reversed(p1["program"]):
        i, j, av, bv = ops[ch]
        cells[i] = (cells[i] - av * cells[j] - bv) % P1
    ans = ",".join(map(str, cells))
    check_sha(ans, p1)
    return ans

@register("Reversible Loom")
def solve_reversible_loom(spec, obs):
    p0 = obs[0]["json"]
    W = p0["width"]; MASK = (1 << W) - 1; cal0 = p0["calibration"]
    def apply_rule(B, rule):
        out = 0
        for i in range(W):
            l = (B >> ((i - 1) % W)) & 1; c = (B >> i) & 1; r = (B >> ((i + 1) % W)) & 1
            if (rule >> (4 * l + 2 * c + r)) & 1: out |= (1 << i)
        return out
    def rot_l(x, r): r %= W; return ((x << r) | (x >> (W - r))) & MASK if r else x
    def rot_r(x, r): r %= W; return ((x >> r) | (x << (W - r))) & MASK if r else x
    def fwd(A, B, st, rule):
        for _ in range(st): A, B = B, A ^ apply_rule(B, rule)
        return A, B
    def inv(A, B, st, rule):
        for _ in range(st): A, B = B ^ apply_rule(A, rule), A
        return A, B
    ct = min(cal0, key=lambda x: x["steps"])
    for rule in range(256):
        A, B = fwd(ct["initial"][0], ct["initial"][1], ct["steps"], rule)
        for r in range(W):
            if rot_l(A, r) == ct["exported"][0] and rot_l(B, r) == ct["exported"][1]:
                if all(rot_l(fwd(ci["initial"][0], ci["initial"][1], ci["steps"], rule)[0], r) == ci["exported"][0] and
                       rot_l(fwd(ci["initial"][0], ci["initial"][1], ci["steps"], rule)[1], r) == ci["exported"][1]
                       for ci in cal0):
                    tA, tB = rot_r(p0["exported_terminal"][0], r), rot_r(p0["exported_terminal"][1], r)
                    iA, iB = inv(tA, tB, p0["main_steps"], rule)
                    return f"{rule},{r},{iA},{iB}"
    raise RuntimeError("Reversible Loom failed")

@register("Prism Matrix")
def solve_prism_matrix(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    cal, cap = files["calibration.json"], files["capture.json"]
    MOD = cal["modulus"]; D = len(cap["initial_feedback"])
    perm = Counter(tuple(cl["canonical"].index(v) for v in cl["exported"]) for cl in cal["channel_labels"] if set(cl["canonical"]) == set(cl["exported"]) and len(set(cl["canonical"])) == D).most_common(1)[0][0]
    def unp(ev):
        c = [0] * D
        for e, ci in enumerate(perm): c[ci] = ev[e]
        return c
    samples = [(s["id"], s["stimulus"], unp(s["exported"])) for s in cal["samples"]]
    rng = random.Random(99)
    aff = None
    for _ in range(10000):
        sub = rng.sample(samples, D + 1)
        sol = solve_mod_multi([s[1] + [1] for s in sub], [s[2] for s in sub], MOD)
        if sol is None: continue
        A = [[sol[c][r] for c in range(D)] for r in range(D)]
        b = [sol[D][r] for r in range(D)]
        bad = [sid for sid, x, y in samples if [(sum(A[r][c]*x[c] for c in range(D)) + b[r]) % MOD for r in range(D)] != y]
        if len(bad) == cal["sample_faults"]:
            aff = (A, b, sorted(bad)); break
    assert aff is not None
    A, b, bad = aff
    A_inv = solve_mod_multi(A, [[1 if r == c else 0 for c in range(D)] for r in range(D)], MOD)
    alpha, prev = cap["alphabet"], cap["initial_feedback"]
    pt_chars = []
    for blk in cap["blocks"]:
        yc = unp(blk)
        yb = [(yc[i] - b[i]) % MOD for i in range(D)]
        inp = [sum(A_inv[r][c] * yb[c] for c in range(D)) % MOD for r in range(D)]
        pt_chars.extend(alpha[(inp[i] - prev[i]) % MOD] for i in range(D))
        prev = yc
    pt = "".join(pt_chars)
    assert (zlib.crc32(pt.encode("ascii")) & 0xffffffff) == cap["crc32"]
    return f"{pt}|{','.join(bad)}"

@register("Masked Parity Volume")
def solve_masked_parity_vol(spec, obs):
    p0 = obs[0]["json"]
    probes = p0["probes"]; W = len(probes[0][0])
    perm, mask = [], []
    for e in range(W):
        best = max(((Counter(exp[e] ^ orig[c] for orig, exp in probes).most_common(1)[0][1], c, Counter(exp[e] ^ orig[c] for orig, exp in probes).most_common(1)[0][0]) for c in range(W)))
        perm.append(best[1]); mask.append(best[2])
    out = bytearray()
    for row in p0["target"]:
        can = [None] * W
        for e, v in enumerate(row):
            if v is not None: can[perm[e]] = v ^ mask[e]
        miss = can.index(None)
        xv = 0
        for v in can:
            if v is not None: xv ^= v
        can[miss] = xv
        out.extend(can[:-1])
    ans = out.decode("ascii")
    check_sha(ans, p0)
    return ans

@register("Physical Instruction Bus")
def solve_phys_instr_bus(spec, obs):
    p1 = obs[0]["json"]
    asm = p1["assembly"]
    perm, mask = [], []
    for e in range(4):
        best = max(((Counter(ph[e] ^ lg[l] for lg, ph in asm).most_common(1)[0][1], l, Counter(ph[e] ^ lg[l] for lg, ph in asm).most_common(1)[0][0]) for l in range(4)))
        perm.append(best[1]); mask.append(best[2])
    def dec(ph):
        lg = [0]*4
        for e in range(4): lg[perm[e]] = ph[e] ^ mask[e]
        return lg
    traces = [(b, [dec(i) for i in il], a) for b, il, a in p1["traces"]]
    prog = [dec(i) for i in p1["program"]]
    opcodes = sorted({i[0] for _, il, _ in traces for i in il} | {i[0] for i in prog})
    def run_v(regs, il, mp):
        r = list(regs)
        for op, a, b, c in il:
            nm = mp[op]
            if nm == "XOR3": r[a] ^= (r[b] ^ r[c])
            elif nm == "ADDSUB": r[a] = (r[a] + r[b] - r[c]) & 0xFF
            elif nm == "ROL": r[a] = rol8(r[a], r[b] & 7)
            elif nm == "SWAP": r[a], r[b] = r[b], r[a]
        return r
    def inv_v(regs, il, mp):
        r = list(regs)
        for op, a, b, c in reversed(il):
            nm = mp[op]
            if nm == "XOR3": r[a] ^= (r[b] ^ r[c])
            elif nm == "ADDSUB": r[a] = (r[a] - r[b] + r[c]) & 0xFF
            elif nm == "ROL": r[a] = ror8(r[a], r[b] & 7)
            elif nm == "SWAP": r[a], r[b] = r[b], r[a]
        return r
    found = next(dict(zip(opcodes, p)) for p in itertools.permutations(["XOR3", "ADDSUB", "ROL", "SWAP"]) if all(run_v(b, il, dict(zip(opcodes, p))) == a for b, il, a in traces))
    init = inv_v(p1["terminal"], prog, found)
    ans = bytes(init).hex()
    check_sha(ans, p1)
    return ans

@register("Broken Telegraph: Lost Codebook")
def solve_broken_telegraph(spec, obs):
    p0 = obs[0]["json"]
    partial, elens, lanes = p0["partial_lengths"], p0["erased_length_multiset"], p0["lanes"]
    echars = sorted(ch for ch, l in partial.items() if l is None)
    tx = [int(c) for c in p0["transmitted_bits"]]; N = len(tx)
    pt_len, tcrc = p0["plaintext_length"], p0["crc32"]
    l2r = [ri for k in range(lanes) for ri in range(k, N, lanes)]
    base = [0] * N
    for ti, b in enumerate(tx): base[l2r[ti]] = b
    def build_trie(lengths):
        items = sorted(lengths.items(), key=lambda kv: (kv[1], kv[0]))
        code, prev = 0, 0
        nodes = [[0, 0, None]]
        for ch, length in items:
            if prev: code <<= (length - prev)
            prev = length; cur = 0
            for sh in range(length - 1, -1, -1):
                bit = (code >> sh) & 1
                if nodes[cur][bit] == 0:
                    nodes[cur][bit] = len(nodes); nodes.append([0, 0, None])
                cur = nodes[cur][bit]
            nodes[cur][2] = ch; code += 1
        return nodes
    def dec_raw(rb, nodes):
        out, cur = [], 0
        for b in rb:
            cur = nodes[cur][b]
            if cur == 0: return None
            ch = nodes[cur][2]
            if ch is not None:
                out.append(ch); cur = 0
                if len(out) > pt_len: return None
        return "".join(out) if cur == 0 and len(out) == pt_len else None
    wopts = [[(s, bl, [l2r[ti] for ti in range(s, s + bl)]) for bl in p0["burst_lengths"] for s in range(ws, we - bl + 1)] for ws, we in p0["burst_windows"]]
    rb = list(base)
    for perm in set(itertools.permutations(elens)):
        lens = dict(partial)
        for ch, l in zip(echars, perm): lens[ch] = l
        nodes = build_trie(lens)
        for s0, l0, r0 in wopts[0]:
            for ri in r0: rb[ri] ^= 1
            for s1, l1, r1 in wopts[1]:
                for ri in r1: rb[ri] ^= 1
                msg = dec_raw(rb, nodes)
                if msg is not None and (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == tcrc:
                    mp_str = ",".join(f"{ch}:{l}" for ch, l in sorted(zip(echars, perm)))
                    return f"{msg}|{s0}:{l0},{s1}:{l1}|{mp_str}"
                for ri in r1: rb[ri] ^= 1
            for ri in r0: rb[ri] ^= 1
    raise RuntimeError("Broken Telegraph failed")

@register("Feedback Cell")
def solve_feedback_cell(spec, obs):
    p1 = obs[0]["json"]
    P1, probes = p1["p"], p1["probes"]
    best = None
    for i in range(len(probes)):
        s1, x1, n1 = probes[i]
        for j in range(i + 1, len(probes)):
            s2, x2, n2 = probes[j]
            det = (s1 * x2 - s2 * x1) % P1
            if det == 0: continue
            id_ = pow(det, -1, P1)
            a = ((n1 * x2 - n2 * x1) * id_) % P1
            b = ((s1 * n2 - s2 * n1) * id_) % P1
            m = sum(1 for s, x, ns in probes if (a * s + b * x) % P1 == ns)
            if best is None or m > best[0]: best = (m, a, b)
            if m == len(probes): break
        if best and best[0] == len(probes): break
    _, a, b = best
    S = p1["terminal"]; ia = pow(a, -1, P1)
    for inp in reversed(p1["inputs"]): S = ((S - b * inp) * ia) % P1
    ans = str(S)
    check_sha(ans, p1)
    return ans

@register("Rational Refraction")
def solve_rational_refraction(spec, obs):
    p0 = obs[0]["json"]
    P0, dn, dd, faults, rows = p0["prime"], p0["numerator_degree"], p0["denominator_degree"], p0["faults"], p0["rows"]
    nv = dn + 1 + dd
    rng = random.Random(11)
    for _ in range(20000):
        sub = rng.sample(rows, nv)
        A, b = [], []
        for x, y in sub:
            xp = [pow(x, k, P0) for k in range(max(dn, dd) + 1)]
            A.append([xp[k] for k in range(dn + 1)] + [(-y * xp[k]) % P0 for k in range(dd)])
            b.append((y * xp[dd]) % P0)
        sol = solve_mod(A, b, P0)
        if sol is None: continue
        nc, dc = sol[:dn + 1], sol[dn + 1:] + [1]
        if nc[-1] == 0: continue
        bad, ok = [], True
        for x, y in rows:
            dv = eval_poly(dc, x, P0)
            if dv == 0: ok = False; break
            if (eval_poly(nc, x, P0) * pow(dv, -1, P0)) % P0 != y: bad.append(x)
        if ok and len(bad) == faults:
            return f"{','.join(map(str, nc))}|{','.join(map(str, dc))}|{','.join(map(str, sorted(bad)))}"
    raise RuntimeError("Rational Refraction failed")

@register("Frozen Recurrence")
def solve_frozen_recurrence(spec, obs):
    p1 = obs[0]["json"]
    P1, K, traces, seed, fcnt = p1["modulus"], p1["order"], p1["traces"], p1["terminal_seed"], p1["forecast_count"]
    rng = random.Random(11)
    for _ in range(10000):
        sub = rng.sample(traces, K)
        coeffs = solve_mod([[tr[K - 1 - j] for j in range(K)] for tr in sub], [tr[K] for tr in sub], P1)
        if coeffs is None: continue
        ok = True
        for tr in traces:
            sim = list(tr[:K]); mm = 0
            for t in range(K, len(tr)):
                nxt = sum(coeffs[j] * sim[t - 1 - j] for j in range(K)) % P1
                sim.append(nxt)
                if nxt != tr[t]: mm += 1
            if mm != 1: ok = False; break
        if ok:
            sim = list(seed)
            for _ in range(fcnt): sim.append(sum(coeffs[j] * sim[-1 - j] for j in range(K)) % P1)
            return f"{','.join(map(str, coeffs))}|{','.join(map(str, sim[K:]))}"
    raise RuntimeError("Frozen Recurrence failed")

@register("Trellis Echo")
def solve_trellis_echo(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    cap, exp = files["capture.json"], files["known-experiments.json"]
    mem, nch = exp["memory"], exp["output_channels"]
    txs = []
    for tr in exp["training"]:
        st = 0
        for i, ch in enumerate(tr["input"]):
            x = (st << 1) | int(ch)
            txs.append((x, [int(tr["output"][nch*i + c]) for c in range(nch)]))
            st = x & ((1 << mem) - 1)
    masks, pols = [], []
    for c in range(nch):
        best = min((sum(1 for x, o in txs if (((x & m).bit_count() & 1) ^ p) != o[c]), m, p)
                   for m in range(1, 1 << (mem + 1)) for p in (0, 1))
        masks.append(best[1]); pols.append(best[2])
    enc = cap["encoded"]; nst = 1 << mem; n_steps = len(enc) // nch; pbits = cap["payload_bytes"] * 8
    emit = [tuple(((x & masks[c]).bit_count() & 1) ^ pols[c] for c in range(nch)) for x in range(1 << (mem + 1))]
    INF = 10**9; dp = [INF]*nst; dp[0] = 0; back = []
    for step in range(n_steps):
        ob_t = tuple(int(enc[nch*step + c]) for c in range(nch))
        ndp, bp = [INF]*nst, [None]*nst
        ab = (0,) if step >= pbits else (0, 1)
        for st in range(nst):
            if dp[st] == INF: continue
            for b in ab:
                x = (st << 1) | b; em = emit[x]
                cost = dp[st] + sum(em[c] != ob_t[c] for c in range(nch))
                ns = x & (nst - 1)
                if cost < ndp[ns]: ndp[ns] = cost; bp[ns] = (st, b)
        dp = ndp; back.append(bp)
    bits_d = []; cur = 0
    for step in range(n_steps - 1, -1, -1):
        ps, b = back[step][cur]; bits_d.append(b); cur = ps
    bits_d.reverse(); pb = bits_d[:pbits]
    bs = bytes(int("".join(map(str, pb[i:i+8])), 2) for i in range(0, pbits, 8))
    body = bs[:-4]
    assert (zlib.crc32(body) & 0xffffffff) == struct.unpack(">I", bs[-4:])[0]
    return f"{body.decode('ascii')}|{','.join(map(str, masks))}|{''.join(map(str, pols))}"

@register("Black Pendulum: Phantom Clock")
def solve_black_pendulum(spec, obs):
    p1 = obs[0]["json"]
    imp = p1["impulses"]; T = len(imp); fx = p1["final_position"]
    fv0, fv1 = p1["final_velocity_bounds"]; ix0, ix1 = p1["initial_x_bounds"]; iv0, iv1 = p1["initial_v_bounds"]
    d0, d1 = p1["divisors"]; k0, k1 = p1["clock_shifts"]; b0, b1 = p1["bias_bounds"]
    rds = p1["readings"]; eg = len(rds) - p1["corrupt_count"]
    for d in range(d0, d1 + 1):
        for fv in range(fv0, fv1 + 1):
            x, v = fx, fv
            for t in range(T - 1, -1, -1):
                x -= v; v = v - imp[t] + (x // d)
            if not (ix0 <= x <= ix1 and iv0 <= v <= iv1): continue
            ix, iv = x, v
            xa = []
            for t in range(T): v = v + imp[t] - (x // d); x += v; xa.append(x)
            for k in range(k0, k1 + 1):
                for g in p1["gain_options"]:
                    biases = Counter(r["sensor"] - g * xa[r["tick"] + k] for r in rds if 0 <= r["tick"] + k < T)
                    bias, cnt = biases.most_common(1)[0]
                    if cnt == eg and b0 <= bias <= b1:
                        bt = sorted(r["tick"] for r in rds if g * xa[r["tick"] + k] + bias != r["sensor"])
                        return f"{ix},{iv},{d},{fv},{k},{g},{bias}|{','.join(map(str, bt))}"
    raise RuntimeError("Black Pendulum failed")

@register("Circular Multiplication")
def solve_circular_mul(spec, obs):
    p0 = obs[0]["json"]
    P, probes = p0["p"], p0["probes"]; L = len(probes[0][0])
    kernel = None
    for x, y in probes:
        sol = solve_mod_multi([[x[(i - j) % L] for j in range(L)] for i in range(L)], [[v] for v in y], P)
        if sol is not None: kernel = [s[0] for s in sol]; break
    C = [[kernel[(i - c) % L] for c in range(L)] for i in range(L)]
    Ci = solve_mod_multi(C, [[1 if r == c else 0 for c in range(L)] for r in range(L)], P)
    raw = [sum(Ci[r][c] * y[c] for c in range(L)) % P for y in p0["target"] for r in range(L)]
    while raw and raw[-1] == 0: raw.pop()
    ans = bytes(raw).decode("ascii")
    check_sha(ans, p0)
    return ans

@register("Rotated Bit Bus")
def solve_rotated_bit_bus(spec, obs):
    p1 = obs[0]["json"]
    probes = p1["probes"]; W = 32
    perm, pol = [], []
    for e in range(W):
        best = min((sum(1 for x, y in probes if ((y >> e) & 1) != (((x >> c) & 1) ^ p)), c, p) for c in range(W) for p in (0, 1))
        perm.append(best[1]); pol.append(best[2])
    raw = bytearray()
    for y in p1["target"]:
        x = 0
        for e in range(W):
            if (((y >> e) & 1) ^ pol[e]): x |= (1 << perm[e])
        raw.extend(struct.pack("<I", x))
    ans = raw.decode("ascii")
    check_sha(ans, p1)
    return ans

@register("Locked Circuit: Clockwork Labyrinth")
def solve_clockwork_labyrinth(spec, obs):
    p0 = obs[0]["json"]
    grid = p0["rows"]; H, W = len(grid), len(grid[0]); TL = p0["time_limit"]
    spos = next((r, c) for r in range(H) for c in range(W) if grid[r][c] == "S")
    gpos = next((r, c) for r in range(H) for c in range(W) if grid[r][c] == "X")
    KI = {"a": 0, "b": 1, "c": 2}; DI = {"A": 0, "B": 1, "C": 2}; SW = {"1": 1, "2": 2, "3": 4, "4": 8}; P3 = (9, 3, 1)
    st0 = (spos[0], spos[1], 0, 0, 0); best = {st0: (0, "")}; pq = [(0, "", st0)]
    while pq:
        t, path, st = heapq.heappop(pq)
        if (t, path) != best[st]: continue
        r, c, kd, sw, _ = st
        if (r, c) == gpos: return f"{t}|{path}"
        if t + 1 <= TL:
            nst = (r, c, kd, sw, (t + 1) % 5); nc = (t + 1, path + "W")
            if nst not in best or nc < best[nst]: best[nst] = nc; heapq.heappush(pq, (nc[0], nc[1], nst))
        for cm, dr, dc in (("D", 1, 0), ("L", 0, -1), ("R", 0, 1), ("U", -1, 0)):
            nr, nc_ = r + dr, c + dc
            if not (0 <= nr < H and 0 <= nc_ < W): continue
            cell = grid[nr][nc_]
            if cell == "#": continue
            nt = t + (3 if cell == "~" else 1)
            if nt > TL: continue
            nkd, nsw = kd, sw
            if cell == "!" and sw != 15: continue
            elif cell == "%" and (sw & 5) != 5: continue
            elif cell == "?" and (nt % 5) not in (0, 1): continue
            elif cell == "X" and (kd != 26 or sw != 15): continue
            elif cell in KI:
                idx = KI[cell]
                if (kd // P3[idx]) % 3 == 0: nkd = kd + P3[idx]
            elif cell in DI:
                idx = DI[cell]; d = (kd // P3[idx]) % 3
                if d == 0: continue
                elif d == 1: nkd = kd + P3[idx]
            elif cell in SW: nsw = sw ^ SW[cell]
            nst = (nr, nc_, nkd, nsw, nt % 5); np_ = (nt, path + cm)
            if nst not in best or np_ < best[nst]: best[nst] = np_; heapq.heappush(pq, (np_[0], np_[1], nst))
    raise RuntimeError("Labyrinth failed")

@register("Unwritten Parities")
def solve_unwritten_parities(spec, obs):
    p1 = obs[0]["json"]
    N = p1["width"] * p1["width"]
    known = {int(k): int(v) for k, v in p1["known"].items()}
    unks = [i for i in range(N) if i not in known]
    ui = {c: i for i, c in enumerate(unks)}; U = len(unks)
    rows, rhs = [], []
    for eq in p1["parities"]:
        m, r = 0, eq["parity"]
        for c in eq["cells"]:
            if c in known: r ^= known[c]
            else: m |= (1 << ui[c])
        rows.append(m); rhs.append(r)
    sol = solve_gf2(rows, rhs, U)
    ans = "".join(str(known[i] if i in known else (sol >> ui[i]) & 1) for i in range(N))
    assert (zlib.crc32(ans.encode("ascii")) & 0xffffffff) == p1["checksum"]
    return ans

@register("Projection Calc")
def solve_projection_calc(spec, obs):
    p0 = obs[0]["json"]
    W, H = p0["width"], p0["height"]; N = W * H
    rt, ct, meas, faults = p0["row_totals"], p0["column_totals"], p0["measurements"], p0["faults"]
    At, bt = [], []
    for r in range(H):
        row = [0]*N
        for c in range(W): row[r*W + c] = 1
        At.append(row); bt.append(rt[r])
    for c in range(W - 1):
        row = [0]*N
        for r in range(H): row[r*W + c] = 1
        At.append(row); bt.append(ct[c])
    At, bt = np.array(At, float), np.array(bt, float)
    Ma = np.array([m["mask"] for m in meas], float)
    ya = np.array([m["reading"] for m in meas], float)
    rng = random.Random(15)
    for _ in range(10000):
        idxs = rng.sample(range(len(meas)), N - len(At))
        try: x = np.linalg.solve(np.vstack([At, Ma[idxs]]), np.concatenate([bt, ya[idxs]]))
        except np.linalg.LinAlgError: continue
        xi = np.rint(x).astype(int)
        if np.max(np.abs(x - xi)) > 1e-4 or np.min(xi) < 0 or np.max(xi) > p0["max_cell"]: continue
        g = xi.reshape((H, W))
        if list(g.sum(axis=1)) != rt or list(g.sum(axis=0)) != ct: continue
        preds = Ma @ xi
        bad = sorted(meas[i]["id"] for i in range(len(meas)) if int(round(preds[i])) != meas[i]["reading"])
        if len(bad) == faults:
            return f"{''.join(map(str, xi.tolist()))}|{','.join(bad)}"
    raise RuntimeError("Projection Calc failed")

@register("Parity Cathedral: Twin Choirs")
def solve_twin_choirs(spec, obs):
    p1 = obs[0]["json"]
    P, deg = p1["modulus"], p1["degree_each"]
    surv = [r for r in p1["rows"] if r.get("unordered_pair") is not None]
    rng = random.Random(15)
    S_p, good, bad = None, None, None
    for _ in range(10000):
        sub = rng.sample(surv, deg + 1)
        sol = solve_mod([[pow(r["x"], k, P) for k in range(deg + 1)] for r in sub],
                        [(r["unordered_pair"][0] + r["unordered_pair"][1]) % P for r in sub], P)
        if sol is None: continue
        g = [r for r in surv if eval_poly(sol, r["x"], P) == (r["unordered_pair"][0] + r["unordered_pair"][1]) % P]
        b = [r for r in surv if eval_poly(sol, r["x"], P) != (r["unordered_pair"][0] + r["unordered_pair"][1]) % P]
        if len(b) == p1["bad_pairs"]: S_p, good, bad = sol, g, b; break
    assert S_p is not None
    md = 2 * deg
    M_p = solve_mod([[pow(r["x"], k, P) for k in range(md + 1)] for r in good[:md+1]],
                    [(r["unordered_pair"][0] * r["unordered_pair"][1]) % P for r in good[:md+1]], P)
    S2 = poly_mul(S_p, S_p, P)
    Delta = [(S2[i] - 4 * M_p[i]) % P for i in range(md + 1)]
    D_p = [0] * (deg + 1); D_p[deg] = mod_sqrt(Delta[md], P); i2d = pow((2 * D_p[deg]) % P, -1, P)
    for k in range(deg - 1, -1, -1):
        acc = sum(D_p[i] * D_p[deg + k - i] for i in range(k + 1, deg)) % P
        D_p[k] = ((Delta[deg + k] - acc) * i2d) % P
    inv2 = pow(2, -1, P)
    Pp = [((S_p[i] + D_p[i]) * inv2) % P for i in range(deg + 1)]
    Qp = [((S_p[i] - D_p[i]) * inv2) % P for i in range(deg + 1)]
    sp, lp = sorted([Pp, Qp])
    return f"{','.join(map(str, sp))}|{','.join(map(str, lp))}|{','.join(map(str, sorted(r['x'] for r in bad)))}"

@register("Nonlinear Parity")
def solve_nonlinear_parity(spec, obs):
    p0 = obs[0]["json"]
    W, ex = p0["width"], p0["examples"]; N = len(ex)
    def fv(x):
        bs = [(x >> i) & 1 for i in range(W)]
        v, idx = 1, 1
        for i in range(W):
            if bs[i]: v |= (1 << idx)
            idx += 1
        for i in range(W):
            for j in range(i + 1, W):
                if bs[i] and bs[j]: v |= (1 << idx)
                idx += 1
        return v
    NV = 1 + W + W * (W - 1) // 2
    feats = [fv(x) for x, _ in ex]
    rng = random.Random(16)
    anf = []
    for k in range(W):
        yk = [(y >> k) & 1 for _, y in ex]
        best = None
        for _ in range(1000):
            idxs = rng.sample(range(N), NV)
            sol = solve_gf2([feats[i] for i in idxs], [yk[i] for i in idxs], NV)
            if sol is None: continue
            errs = sum(1 for i in range(N) if ((feats[i] & sol).bit_count() & 1) != yk[i])
            if best is None or errs < best[0]: best = (errs, sol)
            if errs <= 10: break
        anf.append(best[1])
    pt = [sum((1 << k) for k in range(W) if (fv(x) & anf[k]).bit_count() & 1) for x in range(256)]
    inv = [0] * 256
    for x, y in enumerate(pt): inv[y] = x
    mb = bytes(inv[c] for c in p0["ciphertext"])
    assert (zlib.crc32(mb) & 0xffffffff) == p0["crc32"]
    return f"{mb.decode('ascii')}|{bytes(pt).hex()}"

@register("Serial Operators")
def solve_serial_operators(spec, obs):
    p1 = obs[0]["json"]
    P1 = p1["p"]; by_ch = {}
    for ch, x, y in p1["probes"]: by_ch.setdefault(ch, []).append((x, y))
    ops = {}
    for ch, pl in by_ch.items():
        x1, y1 = pl[0]; x2, y2 = next((x, y) for x, y in pl[1:] if x != x1)
        a = ((y1 - y2) * pow((x1 - x2) % P1, -1, P1)) % P1
        b = (y1 - a * x1) % P1
        ops[ch] = (a, b)
    v = p1["terminal"]
    for ch in reversed(p1["program"]):
        a, b = ops[ch]; v = ((v - b) * pow(a, -1, P1)) % P1
    ans = str(v)
    check_sha(ans, p1)
    return ans

@register("Extension Field Bus")
def solve_ext_field_bus(spec, obs):
    p0 = obs[0]["json"]
    probes = p0["probes"]; N, D = len(probes), len(probes[0][0])
    rng = random.Random(17)
    A, b = [], []
    for k in range(D):
        found = None
        for _ in range(10000):
            idxs = rng.sample(range(N), D + 1)
            sol = solve_gf256_multi([probes[i][0] + [1] for i in idxs], [[probes[i][1][k]] for i in idxs])
            if sol is None: continue
            row = [sol[j][0] for j in range(D)]; bk = sol[D][0]
            errs = sum(1 for x, y in probes if (bk ^ sum(0 for _ in ()) ^ eval_gf_dot(row, x)) != y[k])
            if errs <= max(11, N // 3):
                if found is None or errs < found[0]: found = (errs, row, bk)
                if errs <= 5: break
        A.append(found[1]); b.append(found[2])
    A_inv = solve_gf256_multi(A, [[1 if r == c else 0 for c in range(D)] for r in range(D)])
    raw = []
    for y in p0["target"]:
        yb = [y[i] ^ b[i] for i in range(D)]
        raw.extend(eval_gf_dot(A_inv[r], yb) for r in range(D))
    while raw and raw[-1] == 0: raw.pop()
    ans = bytes(raw).decode("ascii")
    check_sha(ans, p0)
    return ans

def eval_gf_dot(row, x):
    v = 0
    for a, xi in zip(row, x): v ^= GF_MUL[a][xi]
    return v

@register("Phase Mesh")
def solve_phase_mesh(spec, obs):
    p1 = obs[0]["json"]
    P1 = p1["modulus"]; an, av = p1["anchor"]; nodes = p1["nodes"]; rds = p1["readings"]
    diff = {}
    for r in rds:
        a, b, d = r["a"], r["b"], r["delta"] % P1
        diff[(a, b)] = d; diff[(b, a)] = (-d) % P1
    phase = {an: av % P1}
    for v in nodes:
        if v == an: continue
        votes = Counter()
        if (an, v) in diff: votes[(av + diff[(an, v)]) % P1] += 1
        for u in nodes:
            if u != an and u != v and (an, u) in diff and (u, v) in diff:
                votes[(av + diff[(an, u)] + diff[(u, v)]) % P1] += 1
        phase[v] = votes.most_common(1)[0][0]
    for _ in range(5):
        ch = 0
        for v in nodes:
            if v == an: continue
            nv = Counter((phase[u] + diff[(u, v)]) % P1 for u in nodes if u != v and (u, v) in diff).most_common(1)[0][0]
            if nv != phase[v]: phase[v] = nv; ch += 1
        if not ch: break
    bad = sorted(r["id"] for r in rds if (phase[r["b"]] - phase[r["a"]]) % P1 != r["delta"] % P1)
    assert len(bad) == p1["faults"]
    return f"{','.join(str(phase[n]) for n in nodes)}|{','.join(bad)}"

@register("Carry Cipher")
def solve_carry_cipher(spec, obs):
    p0 = obs[0]["json"]
    P0, probes = p0["p"], p0["probes"]
    x0_1, y0_1 = probes[0][0][0], probes[0][1][0]
    x0_2, y0_2 = next((pr[0][0], pr[1][0]) for pr in probes[1:] if pr[0][0] != x0_1)
    a = ((y0_1 - y0_2) * pow((x0_1 - x0_2) % P0, -1, P0)) % P0
    c0 = (y0_1 - a * x0_1) % P0
    x0, y0 = probes[0][0][0], probes[0][1][0]; x1, y1 = probes[0][0][1], probes[0][1][1]
    c1 = (y1 - a * x1 - 5 * x0 - y0) % P0
    S0 = ((c1 - c0) * pow(2, -1, P0)) % P0; b = (c0 - S0) % P0
    ia = pow(a, -1, P0); S = S0; dec = []
    for y in p0["target"]:
        x = ((y - b - S) * ia) % P0; dec.append(x); S = (3 * S + 5 * x + y) % P0
    ans = bytes(dec).decode("ascii")
    check_sha(ans, p0)
    return ans

@register("Spectrum Card")
def solve_spectrum_card(spec, obs):
    items = by_name(obs); card = items["terminal-card.json"]["json"]
    def lw(b64):
        with wave.open(io.BytesIO(base64.b64decode(b64)), "rb") as w:
            return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float)
    sr, tsig = lw(items["training.wav"]["base64"])
    _, rsig = lw(items["recording.wav"]["base64"])
    tsyms = card["training_symbols"]; Tact = len(tsig) // len(tsyms); alpha = Tact / card["nominal_training_samples"]
    nfreqs = card["nominal_frequency_candidates"]; afreqs = [f / alpha for f in nfreqs]
    def energies(seg):
        t = np.arange(len(seg)) / sr; s = seg * np.hanning(len(seg))
        return np.array([np.dot(s, np.cos(2*np.pi*f*t))**2 + np.dot(s, np.sin(2*np.pi*f*t))**2 for f in afreqs])
    s2p, p2s = {}, {}
    for i, sym in enumerate(tsyms):
        en = energies(tsig[i*Tact:(i+1)*Tact]); t2 = np.argsort(en)[-2:]
        fp = tuple(sorted([nfreqs[t2[0]], nfreqs[t2[1]]]))
        s2p[sym] = fp; p2s[fp] = sym
    def clf(seg):
        en = energies(seg); t2 = np.argsort(en)[-2:]
        fp = tuple(sorted([nfreqs[t2[0]], nfreqs[t2[1]]]))
        if fp in p2s: return p2s[fp]
        return max(p2s.items(), key=lambda kv: en[nfreqs.index(kv[0][0])] + en[nfreqs.index(kv[0][1])])[1]
    sync, astr, plen = card["sync"], card["alphabet"], card["payload_symbols"]; tot = len(sync) + plen + 7
    slo, shi = card["start_interval"]
    env = np.convolve(np.abs(rsig[:shi+200]), np.ones(20)/20, mode="same")
    est = int(np.argmax(env > 300))
    for delta in card["actual_duration_delta_candidates"]:
        for d0, d1 in [(Tact, Tact+delta), (Tact+delta, Tact), (Tact-delta, Tact), (Tact, Tact-delta), (Tact-delta//2, Tact+delta//2), (Tact+delta//2, Tact-delta//2)]:
            tlen = sum(d0 if i%2==0 else d1 for i in range(tot))
            if est + tlen > len(rsig) + 60: continue
            for s0 in range(max(slo, est - 50), min(shi + 1, est + 51), 5):
                if s0 + tlen > len(rsig): continue
                pos, ok = s0, True
                for i in range(len(sync)):
                    dur = d0 if i%2==0 else d1; m = dur // 10
                    if clf(rsig[pos+m:pos+dur-m]) != sync[i]: ok = False; break
                    pos += dur
                if not ok: continue
                pos, dec = s0, []
                for i in range(tot):
                    dur = d0 if i%2==0 else d1; m = dur // 10
                    dec.append(clf(rsig[pos+m:pos+dur-m])); pos += dur
                ds = "".join(dec); msg = ds[len(sync):len(sync)+plen]
                cv = 0
                for ch in ds[len(sync)+plen:]: cv = cv * 32 + astr.index(ch)
                if cv == (zlib.crc32(msg.encode("ascii")) & 0xffffffff):
                    return f"{msg}|{','.join(f'{s2p[c][0]}/{s2p[c][1]}' for c in astr)}"
    raise RuntimeError("Spectrum Card failed")

@register("Network Projection")
def solve_network_projection(spec, obs):
    p0 = obs[0]["json"]
    nodes, mc = p0["nodes"], p0["max_corrupt_per_channel"]; N = len(nodes)
    eo = Counter(tuple(c.index(v) for v in e) for c, e in p0["label_calibration"] if set(c) == set(e) and len(set(c)) == N).most_common(1)[0][0]
    Xa = np.array([pt["probe"] for pt in p0["probe_tests"]], float)
    Ya = np.zeros((len(p0["probe_tests"]), N), float)
    for idx, pt in enumerate(p0["probe_tests"]):
        for slot, ci in enumerate(eo): Ya[idx, ci] = pt["measured"][slot]
    rng = random.Random(19); adj = np.zeros((N, N), int); nt = len(p0["probe_tests"])
    for v in range(N):
        cols = [u for u in range(N) if u != v]; Xv = Xa[:, cols]; yv = Ya[:, v]
        for _ in range(10000):
            idxs = rng.sample(range(nt), N - 1)
            try: sol = np.linalg.solve(Xv[idxs], yv[idxs])
            except np.linalg.LinAlgError: continue
            si = np.rint(sol).astype(int)
            if np.max(np.abs(sol - si)) > 1e-4 or np.min(si) < 0 or np.max(si) > 1: continue
            if int(np.sum(np.rint(Xv @ si).astype(int) != yv.astype(int))) <= mc:
                for u, val in zip(cols, si): adj[v, u] = val
                break
    edges = sorted(f"{nodes[i]}>{nodes[j]}" for i in range(N) for j in range(i + 1, N) if adj[i, j])
    return f"{','.join(edges)}|{','.join(map(str, eo))}"

@register("State Echo")
def solve_state_echo(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    ct, rec = files["compound-traces.json"], files["recording.json"]
    states, inputs, traces = sorted(ct["states"]), list(ct["input_symbols"]), ct["traces"]
    om = {(tr["start"], tr["inputs"][0]): tr["outputs"][0] for tr in traces}
    nm = {}
    for s in states:
        for c in inputs:
            rel = [tr for tr in traces if tr["start"] == s and tr["inputs"][0] == c and len(tr["inputs"]) >= 2]
            nm[(s, c)] = max(states, key=lambda ns: sum(1 for tr in rel if om[(ns, tr["inputs"][1])] == tr["outputs"][1]))
    rev = {(s, om[(s, c)]): (c, nm[(s, c)]) for s in states for c in inputs}
    cur, di = rec["initial"], []
    for y in rec["encoded"]:
        ch, cur = rev[(cur, y)]; di.append(ch)
    assert cur == rec["terminal"]
    istr = "".join(di)
    assert (zlib.crc32(istr.encode("ascii")) & 0xffffffff) == rec["crc32"]
    tstr = "\n".join(f"{s},{c},{om[(s, c)]},{nm[(s, c)]}" for s in states for c in inputs)
    return f"{istr}|{hashlib.sha256(tstr.encode('utf-8')).hexdigest()}"

@register("Field of Mirrors")
def solve_field_of_mirrors(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    bench, mirrors = files["bench.json"], files["mirrors.json"]
    p0, p1 = bench["prime_interval"]
    P = next(p for p in range(p0, p1 + 1) if is_prime(p) and sum(1 for a, b, c, r in bench["register_tests"] if (a*b + c) % p != r) == bench["register_faults"])
    tc = bench["tag_calibration"]
    gain = bias = None
    for i in range(len(tc)):
        x1, t1 = tc[i]
        for j in range(i + 1, len(tc)):
            x2, t2 = tc[j]
            if x1 == x2: continue
            g = ((t1 - t2) * pow((x1 - x2) % P, -1, P)) % P
            if g == 0: continue
            b = (t1 - g * x1) % P
            if sum(1 for x, t in tc if (g * x + b) % P != t) == bench["tag_faults"]:
                gain, bias = g, b; break
        if gain is not None: break
    ig = pow(gain, -1, P)
    rows = [(((r["tag"] - bias) * ig) % P, r["pair"]) for r in mirrors["rows"]]
    deg, bc = mirrors["degree"], mirrors["corrupted_pairs"]
    rng = random.Random(20)
    S_p = good = bad = None
    for _ in range(10000):
        sub = rng.sample(rows, deg + 1)
        sol = solve_mod([[pow(x, k, P) for k in range(deg + 1)] for x, _ in sub], [(pr[0] + pr[1]) % P for _, pr in sub], P)
        if sol is None: continue
        g = [r for r in rows if eval_poly(sol, r[0], P) == (r[1][0] + r[1][1]) % P]
        b = [r for r in rows if eval_poly(sol, r[0], P) != (r[1][0] + r[1][1]) % P]
        if len(b) == bc: S_p, good, bad = sol, g, b; break
    md = 2 * deg
    M_p = solve_mod([[pow(x, k, P) for k in range(md + 1)] for x, _ in good[:md+1]], [(pr[0] * pr[1]) % P for _, pr in good[:md+1]], P)
    S2 = poly_mul(S_p, S_p, P)
    Delta = [(S2[i] - 4 * M_p[i]) % P for i in range(md + 1)]
    D_p = [0] * (deg + 1); D_p[deg] = mod_sqrt(Delta[md], P); i2d = pow((2 * D_p[deg]) % P, -1, P)
    for k in range(deg - 1, -1, -1):
        acc = sum(D_p[i] * D_p[deg + k - i] for i in range(k + 1, deg)) % P
        D_p[k] = ((Delta[deg + k] - acc) * i2d) % P
    inv2 = pow(2, -1, P)
    sp, lp = sorted([[((S_p[i] + D_p[i]) * inv2) % P for i in range(deg + 1)], [((S_p[i] - D_p[i]) * inv2) % P for i in range(deg + 1)]])
    return f"{P},{gain},{bias}|{','.join(map(str, sp))}|{','.join(map(str, lp))}|{','.join(map(str, sorted(x for x, _ in bad)))}"

@register("Packed Oracle")
def solve_packed_oracle(spec, obs):
    items = by_name(obs)
    asm = items["assembler-fixtures.json"]["json"]
    ct1 = items["compound-traces.json"]["json"]
    pbin = base64.b64decode(items["program.bin"]["base64"])
    texp = bytes.fromhex(items["terminal.json"]["json"]["exported"])
    fxs = [(fx["logical"], bytes.fromhex(fx["packed"])) for fx in asm["fixtures"]]
    best_p = max(
        (sum(1 for lg, pk in fxs if all((lg[p[s]] ^ ms[s]) == pk[s] for s in range(3))), list(p), ms)
        for p in itertools.permutations([0, 1, 2])
        for ms in [[Counter(pk[s] ^ lg[p[s]] for lg, pk in fxs).most_common(1)[0][0] for s in range(3)]]
    )
    _, fo, fm = best_p
    def unpack(rb):
        out = []
        for i in range(0, len(rb), 3):
            lg = [0, 0, 0]
            for s in range(3): lg[fo[s]] = rb[i + s] ^ fm[s]
            out.append(tuple(lg))
        return out
    nreg = ct1["registers"]; trs = ct1["traces"]
    eo = [max(range(nreg), key=lambda c: sum(1 for tr in trs if bytes.fromhex(tr["before"])[c] == bytes.fromhex(tr["exported_after"])[sl])) for sl in range(nreg)]
    def unsc(eb):
        out = bytearray(nreg)
        for sl, c in enumerate(eo): out[c] = eb[sl]
        return bytes(out)
    ptrs = [(bytes.fromhex(tr["before"]), unpack(bytes.fromhex(tr["packed_stream"])), unsc(bytes.fromhex(tr["exported_after"]))) for tr in trs]
    pins = unpack(pbin)
    ops = sorted({i[0] for _, il, _ in ptrs for i in il} | {i[0] for i in pins})
    def run_vm(regs, il, mp):
        r = list(regs)
        for op, a, b in il:
            nm = mp[op]
            if nm == "XOR": r[a] ^= b
            elif nm == "ADD": r[a] = (r[a] + b) & 0xFF
            elif nm == "ROL": r[a] = rol8(r[a], b)
            elif nm == "SWAP":
                if b >= nreg or a == b: return None
                r[a], r[b] = r[b], r[a]
            elif nm == "MIX":
                if b >= nreg or a == b: return None
                r[a] = (r[a] + r[b]) & 0xFF
            elif nm == "MUL": r[a] = (r[a] * (b | 1)) & 0xFF
            elif nm == "XORMIX":
                if b >= nreg or a == b: return None
                r[a] ^= r[b]
        return bytes(r)
    def inv_vm(regs, il, mp):
        r = list(regs)
        for op, a, b in reversed(il):
            nm = mp[op]
            if nm == "XOR": r[a] ^= b
            elif nm == "ADD": r[a] = (r[a] - b) & 0xFF
            elif nm == "ROL": r[a] = ror8(r[a], b)
            elif nm == "SWAP": r[a], r[b] = r[b], r[a]
            elif nm == "MIX": r[a] = (r[a] - r[b]) & 0xFF
            elif nm == "MUL": r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xFF
            elif nm == "XORMIX": r[a] ^= r[b]
        return bytes(r)
    found = next(dict(zip(ops, p)) for p in itertools.permutations(["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]) if all(run_vm(b, il, dict(zip(ops, p))) == a for b, il, a in ptrs))
    tc = unsc(texp); ic = inv_vm(tc, pins, found)
    return f"{ic.hex()}|{','.join(map(str, fo))}|{','.join(map(str, fm))}|{','.join(map(str, eo))}|{','.join(f'{op}:{found[op]}' for op in sorted(ops))}"

@register("Ivory Mosaic: Missing Runs")
def solve_ivory_mosaic(spec, obs):
    data = obs[0]["json"]
    N = data["size"]
    half = N // 2
    q_targets = data["quadrants"]  # TL, TR, BL, BR
    d_targets = data["diagonals"]  # main (r==c), anti (r+c==N-1)

    def expand_runs(runs, total):
        nulls = [i for i, v in enumerate(runs) if v is None]
        known_sum = sum(v for v in runs if v is not None)
        rem = total - known_sum
        if not nulls:
            return [tuple(runs)]
        res = []
        def gen(idx, left, cur):
            if idx == len(nulls) - 1:
                if left >= 1:
                    cur[nulls[idx]] = left
                    res.append(tuple(cur))
                return
            for v in range(1, left - (len(nulls) - 1 - idx) + 1):
                cur[nulls[idx]] = v
                gen(idx + 1, left - v, cur)
        gen(0, rem, list(runs))
        return res

    row_cands = [expand_runs(r["runs"], r["total"]) for r in data["rows"]]
    col_cands = [expand_runs(c["runs"], c["total"]) for c in data["columns"]]

    def line_dp_single(runs, fixed0, fixed1):
        # fixed0: bitmask of cells forced to 0; fixed1: bitmask of cells forced to 1
        # Returns (possible, can0_mask, can1_mask)
        k = len(runs)
        if k == 0:
            if fixed1: return False, 0, 0
            return True, (1 << N) - 1, 0
        # Precompute prefix sums of forced-0 and forced-1 via bitmasks
        # fwd[j][i]: can place runs[0..j-1] inside cells 0..i-1, with cell i-1 empty if j < k?
        # Simpler: state (j, pos) where next run to place is j, starting at >= pos.
        # fwd[j] is bitmask of valid `pos` (0..N+1) from which runs[j..] can start (after placing 0..j-1 in 0..pos-1)
        # Wait: let's track placement of run j at start s (covering s..s+L-1, followed by gap at s+L if j < k-1)
        # A run of length L at start s is valid if no cell in [s, s+L-1] is in fixed0,
        # and if j < k-1, cell s+L is not in fixed1.
        # Between previous end e and start s (cells e..s-1), no cell can be in fixed1!
        # Let's compute fwd_start[j][s] = can runs[0..j-1] be placed before s (with gap before s) and run j placed at s?
        # And bwd_start[j][s] = can run j be placed at s and runs[j+1..k-1] placed after s+L (with gap)?
        run_valid = []
        for j, L in enumerate(runs):
            rm = (1 << L) - 1
            rv = []
            max_s = N - L
            for s in range(max_s + 1):
                seg = rm << s
                if (seg & fixed0) == 0:
                    if j < k - 1:
                        if ((fixed1 >> (s + L)) & 1) == 0:
                            rv.append(s)
                    else:
                        rv.append(s)
            run_valid.append(rv)

        # fwd[j][s]: reachable placing runs[0..j] with run j at s
        fwd = [set() for _ in range(k)]
        for s in run_valid[0]:
            # cells 0..s-1 must have no fixed1
            if (fixed1 & ((1 << s) - 1)) == 0:
                fwd[0].add(s)
        for j in range(1, k):
            if not fwd[j - 1]:
                return False, 0, 0
            prev_L = runs[j - 1]
            # For each s in run_valid[j], we need some p in fwd[j-1] with p + prev_L + 1 <= s
            # and no fixed1 in [p + prev_L, s - 1]
            # Note: cell p + prev_L is already checked not in fixed1.
            # So we need max_fixed1_before(s) < p + prev_L, i.e. p + prev_L >= last_fixed1_before(s) + 1
            prev_ends = sorted(p + prev_L + 1 for p in fwd[j - 1])
            for s in run_valid[j]:
                # Check if any pe in prev_ends has pe <= s and no fixed1 in [pe, s-1]
                # Equivalently, let gap_mask = ((1 << s) - 1) ^ ((1 << pe) - 1)
                for pe in prev_ends:
                    if pe > s:
                        break
                    if (fixed1 & (((1 << s) - 1) ^ ((1 << pe) - 1))) == 0:
                        fwd[j].add(s)
                        break

        if not fwd[k - 1]:
            return False, 0, 0

        # bwd[j]: set of s in fwd[j] that can complete runs[j..k-1]
        bwd = [set() for _ in range(k)]
        L_last = runs[k - 1]
        full_mask = (1 << N) - 1
        for s in fwd[k - 1]:
            tail_mask = full_mask ^ ((1 << (s + L_last)) - 1)
            if (fixed1 & tail_mask) == 0:
                bwd[k - 1].add(s)
        if not bwd[k - 1]:
            return False, 0, 0

        for j in range(k - 2, -1, -1):
            L = runs[j]
            nxt_starts = sorted(bwd[j + 1])
            for s in fwd[j]:
                pe = s + L + 1
                for ns in nxt_starts:
                    if ns < pe:
                        continue
                    if (fixed1 & (((1 << ns) - 1) ^ ((1 << pe) - 1))) == 0:
                        bwd[j].add(s)
                        break
            if not bwd[j]:
                return False, 0, 0

        # Now compute can1 and can0!
        # A cell c can be 1 iff there is some j and s in bwd[j] with s <= c < s + runs[j]
        can1 = 0
        for j, L in enumerate(runs):
            rm = (1 << L) - 1
            for s in bwd[j]:
                can1 |= (rm << s)

        # A cell c can be 0 iff:
        #  - c < max(bwd[0]) (before run 0), OR
        #  - c >= min(bwd[k-1]) + runs[k-1] (after last run), OR
        #  - there is some j (0..k-2) and valid transition s in bwd[j] -> ns in bwd[j+1] with s + runs[j] <= c < ns
        can0 = 0
        max_s0 = max(bwd[0])
        if max_s0 > 0:
            # Wait: any s in bwd[0] has no fixed1 in 0..s-1, so all cells < s can be 0!
            can0 |= (1 << max_s0) - 1
        min_end = min(bwd[k - 1]) + runs[k - 1]
        if min_end < N:
            can0 |= full_mask ^ ((1 << min_end) - 1)
        for j in range(k - 1):
            L = runs[j]
            nxt_starts = sorted(bwd[j + 1])
            for s in bwd[j]:
                e = s + L
                # find largest ns in nxt_starts that has no fixed1 in [e, ns-1]
                best_ns = -1
                for ns in nxt_starts:
                    if ns <= e:
                        continue
                    if (fixed1 & (((1 << ns) - 1) ^ ((1 << e) - 1))) == 0:
                        best_ns = ns
                if best_ns > e:
                    can0 |= ((1 << best_ns) - 1) ^ ((1 << e) - 1)
        return True, can0, can1

    def line_propagate(cands, fixed0, fixed1):
        tot_can0, tot_can1 = 0, 0
        surv = []
        for runs in cands:
            ok, c0, c1 = line_dp_single(runs, fixed0, fixed1)
            if ok:
                surv.append(runs)
                tot_can0 |= c0
                tot_can1 |= c1
        if not surv:
            return None, 0, 0
        new_fixed0 = (~tot_can1) & ((1 << N) - 1)
        new_fixed1 = (~tot_can0) & ((1 << N) - 1)
        return surv, new_fixed0, new_fixed1

    def check_global(r0, r1):
        # Check quadrants and diagonals bounds
        q_min = [0, 0, 0, 0]
        q_max = [0, 0, 0, 0]
        lo_mask = (1 << half) - 1
        hi_mask = ((1 << N) - 1) ^ lo_mask
        d0_min = d0_max = d1_min = d1_max = 0
        for r in range(N):
            qf = 0 if r < half else 2
            f1 = r1[r]; f0 = r0[r]; unk = ((1 << N) - 1) ^ (f1 | f0)
            q_min[qf] += (f1 & lo_mask).bit_count()
            q_max[qf] += ((f1 | unk) & lo_mask).bit_count()
            q_min[qf + 1] += (f1 & hi_mask).bit_count()
            q_max[qf + 1] += ((f1 | unk) & hi_mask).bit_count()
            if (f1 >> r) & 1: d0_min += 1; d0_max += 1
            elif not ((f0 >> r) & 1): d0_max += 1
            ac = N - 1 - r
            if (f1 >> ac) & 1: d1_min += 1; d1_max += 1
            elif not ((f0 >> ac) & 1): d1_max += 1
        for qi in range(4):
            if q_min[qi] > q_targets[qi] or q_max[qi] < q_targets[qi]:
                return False
        if d0_min > d_targets[0] or d0_max < d_targets[0]: return False
        if d1_min > d_targets[1] or d1_max < d_targets[1]: return False
        return True

    def propagate_all(r0, r1, rc, cc):
        r0, r1 = list(r0), list(r1)
        rc, cc = list(rc), list(cc)
        c0 = [0] * N; c1 = [0] * N
        for r in range(N):
            for c in range(N):
                if (r0[r] >> c) & 1: c0[c] |= (1 << r)
                if (r1[r] >> c) & 1: c1[c] |= (1 << r)

        dirty_r = set(range(N))
        dirty_c = set(range(N))
        while dirty_r or dirty_c:
            while dirty_r:
                r = dirty_r.pop()
                surv, nf0, nf1 = line_propagate(rc[r], r0[r], r1[r])
                if surv is None or (nf0 & nf1):
                    return None
                rc[r] = surv
                add0 = nf0 & ~r0[r]
                add1 = nf1 & ~r1[r]
                if add0 or add1:
                    r0[r] |= add0; r1[r] |= add1
                    if r0[r] & r1[r]: return None
                    m = add0
                    while m:
                        b = m & -m; c = b.bit_length() - 1; m ^= b
                        c0[c] |= (1 << r); dirty_c.add(c)
                    m = add1
                    while m:
                        b = m & -m; c = b.bit_length() - 1; m ^= b
                        c1[c] |= (1 << r); dirty_c.add(c)
            while dirty_c:
                c = dirty_c.pop()
                surv, nf0, nf1 = line_propagate(cc[c], c0[c], c1[c])
                if surv is None or (nf0 & nf1):
                    return None
                cc[c] = surv
                add0 = nf0 & ~c0[c]
                add1 = nf1 & ~c1[c]
                if add0 or add1:
                    c0[c] |= add0; c1[c] |= add1
                    if c0[c] & c1[c]: return None
                    m = add0
                    while m:
                        b = m & -m; r = b.bit_length() - 1; m ^= b
                        r0[r] |= (1 << c); dirty_r.add(r)
                    m = add1
                    while m:
                        b = m & -m; r = b.bit_length() - 1; m ^= b
                        r1[r] |= (1 << c); dirty_r.add(r)

            # Quadrant and diagonal forced deductions!
            if not check_global(r0, r1):
                return None
            # If any quadrant or diagonal hits its min or max bound, force remaining unknowns!
            lo_mask = (1 << half) - 1
            hi_mask = ((1 << N) - 1) ^ lo_mask
            for qi, (rs, cmask) in enumerate([(range(0, half), lo_mask), (range(0, half), hi_mask), (range(half, N), lo_mask), (range(half, N), hi_mask)]):
                mn = sum((r1[r] & cmask).bit_count() for r in rs)
                unks = [((~ (r0[r] | r1[r])) & cmask) for r in rs]
                uc = sum(u.bit_count() for u in unks)
                if uc > 0:
                    if mn == q_targets[qi]:
                        for r, u in zip(rs, unks):
                            if u:
                                r0[r] |= u; dirty_r.add(r)
                                m = u
                                while m:
                                    b = m & -m; c = b.bit_length() - 1; m ^= b
                                    c0[c] |= (1 << r); dirty_c.add(c)
                    elif mn + uc == q_targets[qi]:
                        for r, u in zip(rs, unks):
                            if u:
                                r1[r] |= u; dirty_r.add(r)
                                m = u
                                while m:
                                    b = m & -m; c = b.bit_length() - 1; m ^= b
                                    c1[c] |= (1 << r); dirty_c.add(c)
            for di, cells in enumerate([[(r, r) for r in range(N)], [(r, N - 1 - r) for r in range(N)]]):
                mn = sum(1 for r, c in cells if (r1[r] >> c) & 1)
                unk_cells = [(r, c) for r, c in cells if not (((r0[r] | r1[r]) >> c) & 1)]
                if unk_cells:
                    if mn == d_targets[di]:
                        for r, c in unk_cells:
                            r0[r] |= (1 << c); c0[c] |= (1 << r); dirty_r.add(r); dirty_c.add(c)
                    elif mn + len(unk_cells) == d_targets[di]:
                        for r, c in unk_cells:
                            r1[r] |= (1 << c); c1[c] |= (1 << r); dirty_r.add(r); dirty_c.add(c)
        return r0, r1, rc, cc

    def search(r0, r1, rc, cc):
        res = propagate_all(r0, r1, rc, cc)
        if res is None:
            return None
        r0, r1, rc, cc = res
        # Check if solved
        full = (1 << N) - 1
        unk_cells = []
        for r in range(N):
            u = full ^ (r0[r] | r1[r])
            if u:
                m = u
                while m:
                    b = m & -m; c = b.bit_length() - 1; m ^= b
                    unk_cells.append((r, c))
        if not unk_cells:
            return r1 if check_global(r0, r1) else None
        # Branch on a line with >1 candidate runs first if small, else an unknown cell in most constrained row/col
        # Pick unknown cell with fewest unknowns in its row+col
        r_unk = [((full ^ (r0[r] | r1[r])).bit_count()) for r in range(N)]
        c_unk = [sum(1 for r in range(N) if not (((r0[r] | r1[r]) >> c) & 1)) for c in range(N)]
        br, bc = min(unk_cells, key=lambda rc_p: min(r_unk[rc_p[0]], c_unk[rc_p[1]]))
        for val in (1, 0):
            nr0, nr1 = list(r0), list(r1)
            if val == 1: nr1[br] |= (1 << bc)
            else: nr0[br] |= (1 << bc)
            ans = search(nr0, nr1, rc, cc)
            if ans is not None:
                return ans
        return None

    sol_r1 = search([0] * N, [0] * N, row_cands, col_cands)
    assert sol_r1 is not None, "Nonogram unsolvable!"
    return "".join("1" if (sol_r1[r] >> c) & 1 else "0" for r in range(N) for c in range(N))

@register("Blackout Timetable")
def solve_blackout_timetable(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    ge = files["gate-experiments.json"]
    net = files["network.json"]
    p_lo, p_hi = ge["period_range"]

    sched = {}
    for g in ge["gates"]:
        gtag = g["gate"]
        gobs = g["observations"]
        gfaults = g["faults"]
        matches = []
        for p in range(p_lo, p_hi + 1):
            for a in range(p):
                for s in range(1, p):
                    bad = sum(1 for t, v in gobs if (1 if (t - a) % p < s else 0) != v)
                    if bad == gfaults:
                        matches.append((p, a, s))
        assert len(matches) == 1, f"Gate {gtag}: {len(matches)} matches {matches}"
        sched[gtag] = matches[0]

    def next_dep(t, gtag):
        p, a, s = sched[gtag]
        r = (t - a) % p
        if r < s:
            return t
        return t + (p - r)

    nodes = net["nodes"]
    start_node = nodes[0]
    end_node = nodes[-1]
    cp0, cp1 = net["checkpoints"]
    max_e = net["energy"]
    max_r = net["risk"]
    deadline = net["deadline"]
    p_col = net["permit_color"]
    p_disc = net["permit_discount"]
    chg_fee = net["change_fee"]

    adj = {n: [] for n in nodes}
    for eid, u, v, toll, dur, eng, rsk, col, gate in net["edges"]:
        adj[u].append((eid, v, toll, dur, eng, rsk, col, gate))

    # Dijkstra: priority (cost, time, node_seq, voucher_id)
    # State key: (node, cp_mask, col_mask, last_col, v_state)
    # Track dominated (e, r, t) per state with strictly smaller cost (or same cost & strictly smaller t)
    init_cp = (1 if start_node == cp0 else 0) | (2 if start_node == cp1 else 0)
    init_vs = 1 if start_node == cp0 else 0
    st0 = (start_node, init_cp, 0, -1, init_vs)
    pq = [(0, 0, (start_node,), "", 0, 0, st0)]
    # Store list of (cost, t, e, r) for popped states
    settled = {}

    best_goal = None
    while pq:
        cost, t, seq, vid, eng, rsk, st = heapq.heappop(pq)
        if best_goal is not None and (cost, t, seq, vid) > best_goal:
            break
        node, cpm, colm, lcol, vs = st

        # Check dominance against already settled labels for this exact state
        prev_list = settled.get(st)
        if prev_list:
            dom = False
            for pc, pt, pe, pr in prev_list:
                if pe <= eng and pr <= rsk and pt <= t:
                    if pc < cost or (pc == cost and pt < t):
                        dom = True
                        break
            if dom:
                continue
            prev_list.append((cost, t, eng, rsk))
        else:
            settled[st] = [(cost, t, eng, rsk)]

        if node == end_node and cpm == 3 and colm == 15 and vs == 2:
            cand = (cost, t, seq, vid)
            if best_goal is None or cand < best_goal:
                best_goal = cand
            continue

        for eid, v, toll, dur, de, dr, col, gate in adj[node]:
            ne = eng + de
            nr = rsk + dr
            if ne > max_e or nr > max_r:
                continue
            dep = next_dep(t, gate)
            nt = dep + dur
            if nt > deadline:
                continue
            fee = chg_fee if (lcol != -1 and col != lcol) else 0
            ncpm = cpm | (1 if v == cp0 else 0) | (2 if v == cp1 else 0)
            ncolm = colm | (1 << col)

            # Option 1: don't use voucher on this edge
            nvs1 = 1 if (vs == 0 and v == cp0) else vs
            nc1 = cost + toll + fee
            nst1 = (v, ncpm, ncolm, col, nvs1)
            if best_goal is None or nc1 <= best_goal[0]:
                heapq.heappush(pq, (nc1, nt, seq + (v,), vid, ne, nr, nst1))

            # Option 2: if holding voucher (vs == 1) and col == p_col, use it!
            if vs == 1 and col == p_col:
                ntoll = max(0, toll - p_disc)
                nc2 = cost + ntoll + fee
                nst2 = (v, ncpm, ncolm, col, 2)
                if best_goal is None or nc2 <= best_goal[0]:
                    heapq.heappush(pq, (nc2, nt, seq + (v,), eid, ne, nr, nst2))

    assert best_goal is not None, "No valid route found in Blackout Timetable!"
    cost, arrival, seq, vid = best_goal
    sched_str = ";".join(f"{tag}:{sched[tag][0]},{sched[tag][1]},{sched[tag][2]}" for tag in sorted(sched))
    route_str = ">".join(seq)
    return f"{sched_str}|{route_str}|{vid}|{cost}|{arrival}"

@register("Trajectory Forge")
def solve_trajectory_forge(spec, obs):
    data = obs[0]["json"]
    x0, y0 = data["anchored_position"]
    v_lo, v_hi = data["velocity_bounds"]
    a_lo, a_hi = data["acceleration_bounds"]
    frames = sorted(data["frames"], key=lambda f: f["tick"])
    pt_sets = [(f["tick"], set(tuple(p) for p in f["points"]), {p[0] for p in f["points"]}, {p[1] for p in f["points"]}) for f in frames]

    x_cands = []
    for vx in range(v_lo, v_hi + 1):
        for ax in range(a_lo, a_hi + 1):
            if all((x0 + vx * t + ax * t * (t - 1) // 2) in xs for t, _, xs, _ in pt_sets):
                x_cands.append((vx, ax))

    y_cands = []
    for vy in range(v_lo, v_hi + 1):
        for ay in range(a_lo, a_hi + 1):
            if all((y0 + vy * t + ay * t * (t - 1) // 2) in ys for t, _, _, ys in pt_sets):
                y_cands.append((vy, ay))

    matches = []
    for vx, ax in x_cands:
        for vy, ay in y_cands:
            coords = [(x0 + vx * t + ax * t * (t - 1) // 2, y0 + vy * t + ay * t * (t - 1) // 2) for t, _, _, _ in pt_sets]
            if all(c in pset for c, (_, pset, _, _) in zip(coords, pt_sets)):
                matches.append((vx, vy, ax, ay, coords))

    assert len(matches) == 1, f"Trajectory Forge: {len(matches)} matches"
    vx, vy, ax, ay, coords = matches[0]
    coords_str = ";".join(f"{x},{y}" for x, y in coords)
    return f"{x0},{y0},{vx},{vy},{ax},{ay}|{coords_str}"

@register("Unglossed Register")
def solve_unglossed_register(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    lex = files["compound-lexicon.json"]
    insc = files["long-inscription.json"]
    min_l = lex["minimum_lexeme_length"]
    max_l = lex["maximum_lexeme_length"]
    syms = list(lex["symbols"])
    examples = [(ex["gloss"], ex["encoded"]) for ex in lex["examples"]]

    # Candidate set for each symbol
    cands = {s: None for s in syms}
    for g, enc in examples:
        s0, s2 = g[0], g[-1]
        p_set = {enc[:L] for L in range(min_l, max_l + 1) if L <= len(enc)}
        sf_set = {enc[-L:] for L in range(min_l, max_l + 1) if L <= len(enc)}
        cands[s0] = p_set if cands[s0] is None else (cands[s0] & p_set)
        cands[s2] = sf_set if cands[s2] is None else (cands[s2] & sf_set)

    # Also collect possible middle substrings if any symbol still None
    for s in syms:
        if cands[s] is None:
            m_set = None
            for g, enc in examples:
                if g[1] == s:
                    opts = {enc[i:j] for i in range(min_l, len(enc)) for j in range(i + min_l, min(len(enc) - min_l, i + max_l) + 1)}
                    m_set = opts if m_set is None else (m_set & opts)
            cands[s] = m_set

    def propagate(cd):
        cd = {s: set(v) for s, v in cd.items()}
        changed = True
        while changed:
            changed = False
            # Prefix-free pruning for uniquely determined symbols
            fixed = {s: next(iter(v)) for s, v in cd.items() if len(v) == 1}
            for s, w in fixed.items():
                for s2 in syms:
                    if s2 == s: continue
                    rem = {w2 for w2 in cd[s2] if w2.startswith(w) or w.startswith(w2)}
                    if rem:
                        cd[s2] -= rem
                        if not cd[s2]: return None
                        changed = True
            # Example consistency
            for g, enc in examples:
                a, b, c = g[0], g[1], g[2]
                valid_a, valid_b, valid_c = set(), set(), set()
                for wa in cd[a]:
                    if not enc.startswith(wa): continue
                    la = len(wa)
                    for wc in cd[c]:
                        if not enc.endswith(wc): continue
                        lc = len(wc)
                        if la + lc >= len(enc): continue
                        wb = enc[la : len(enc) - lc]
                        if wb in cd[b]:
                            valid_a.add(wa); valid_b.add(wb); valid_c.add(wc)
                if not valid_a or not valid_b or not valid_c:
                    return None
                if len(valid_a) < len(cd[a]): cd[a] = valid_a; changed = True
                if len(valid_b) < len(cd[b]): cd[b] = valid_b; changed = True
                if len(valid_c) < len(cd[c]): cd[c] = valid_c; changed = True
        return cd

    def bt(cd):
        cd = propagate(cd)
        if cd is None: return None
        amb = [s for s in syms if len(cd[s]) > 1]
        if not amb:
            return {s: next(iter(cd[s])) for s in syms}
        s = min(amb, key=lambda x: len(cd[x]))
        for w in sorted(cd[s]):
            ncd = {k: set(v) for k, v in cd.items()}
            ncd[s] = {w}
            res = bt(ncd)
            if res is not None: return res
        return None

    lex_map = bt(cands)
    assert lex_map is not None
    rev_map = {w: s for s, w in lex_map.items()}
    enc_long = insc["encoded"]
    pos, out = 0, []
    while pos < len(enc_long):
        matched = False
        for L in range(min_l, max_l + 1):
            sub = enc_long[pos:pos + L]
            if sub in rev_map:
                out.append(rev_map[sub]); pos += L; matched = True; break
        assert matched, f"Decode failed at pos {pos}"
    msg = "".join(out)
    assert len(msg) == insc["symbol_count"]
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == insc["crc32"]
    return f"{msg}|{','.join(lex_map[s] for s in syms)}"

@register("Root Register")
def solve_root_register(spec, obs):
    data = obs[0]["json"]
    P = data["p"]
    coeffs = [c % P for c in data["coefficients"]]

    def poly_trim(a):
        a = list(a)
        while len(a) > 1 and a[-1] == 0: a.pop()
        return a

    def poly_monic(a):
        a = poly_trim(a)
        if a[-1] == 0: return a
        inv = pow(a[-1], -1, P)
        return [(c * inv) % P for c in a]

    def poly_mod(a, b):
        a = list(a)
        b = poly_trim(b)
        db = len(b) - 1
        inv_lb = pow(b[-1], -1, P)
        while len(a) - 1 >= db and not (len(a) == 1 and a[0] == 0):
            if a[-1] != 0:
                f = (a[-1] * inv_lb) % P
                shift = len(a) - 1 - db
                for i in range(db + 1):
                    a[shift + i] = (a[shift + i] - f * b[i]) % P
            a.pop()
        return poly_trim(a) if a else [0]

    def poly_div(a, b):
        a = list(a); b = poly_trim(b)
        db = len(b) - 1; inv_lb = pow(b[-1], -1, P)
        q = [0] * max(1, len(a) - db)
        while len(a) - 1 >= db and not (len(a) == 1 and a[0] == 0):
            if a[-1] != 0:
                f = (a[-1] * inv_lb) % P
                shift = len(a) - 1 - db
                q[shift] = f
                for i in range(db + 1):
                    a[shift + i] = (a[shift + i] - f * b[i]) % P
            a.pop()
        return poly_trim(q)

    def poly_gcd(a, b):
        a, b = poly_trim(a), poly_trim(b)
        while not (len(b) == 1 and b[0] == 0):
            a, b = b, poly_mod(a, b)
        return poly_monic(a)

    def poly_powmod(base, exp, modp):
        res = [1]
        b = poly_mod(base, modp)
        while exp > 0:
            if exp & 1:
                res = poly_mod(poly_mul(res, b, P), modp)
            b = poly_mod(poly_mul(b, b, P), modp)
            exp >>= 1
        return res

    rng = random.Random(4)
    roots = []
    def split(f):
        f = poly_monic(f)
        deg = len(f) - 1
        if deg == 0: return
        if deg == 1:
            roots.append((-f[0]) % P)
            return
        while True:
            a = rng.randrange(P)
            # check if -a is a root directly
            if eval_poly(f, (-a) % P, P) == 0:
                g = [a, 1]
            else:
                h = poly_powmod([a, 1], (P - 1) // 2, f)
                h[0] = (h[0] - 1) % P
                g = poly_gcd(f, h)
            if 0 < len(g) - 1 < deg:
                split(g)
                split(poly_div(f, g))
                return

    split(coeffs)
    roots.sort()
    assert len(roots) == len(coeffs) - 1
    for r in roots:
        assert eval_poly(coeffs, r, P) == 0
    ans = ",".join(map(str, roots))
    check_sha(ans, data)
    return ans

@register("Twofold Inventory")
def solve_twofold_inventory(spec, obs):
    data = obs[0]["json"]
    items = data["items"]
    tm = data["total_mass"]
    tf = data["total_flux"]
    cc = data["class_counts"]
    n_cls = len(cc)

    by_cls = [[] for _ in range(n_cls)]
    for it in items:
        by_cls[it["class"]].append((it["id"], it["mass"], it["flux"]))

    # Generate combinations per class
    cls_combos = []
    for c in range(n_cls):
        k = cc[c]
        combos = []
        for sub in itertools.combinations(by_cls[c], k):
            m = sum(x[1] for x in sub)
            f = sum(x[2] for x in sub)
            ids = tuple(x[0] for x in sub)
            combos.append((m, f, ids))
        cls_combos.append(combos)

    # Split classes into two balanced halves
    # Sort classes by combo count, assign greedily to smaller product side
    order = sorted(range(n_cls), key=lambda c: len(cls_combos[c]), reverse=True)
    left_c, right_c = [], []
    lp, rp = 1, 1
    for c in order:
        if lp <= rp:
            left_c.append(c); lp *= len(cls_combos[c])
        else:
            right_c.append(c); rp *= len(cls_combos[c])

    def build_half(c_list):
        cur = [(0, 0, ())]
        for c in c_list:
            nxt = []
            for m1, f1, ids1 in cur:
                for m2, f2, ids2 in cls_combos[c]:
                    nxt.append((m1 + m2, f1 + f2, ids1 + ids2))
            cur = nxt
        return cur

    left_h = build_half(left_c)
    right_h = build_half(right_c)
    if len(left_h) > len(right_h):
        left_h, right_h = right_h, left_h

    lookup = {}
    for m, f, ids in left_h:
        lookup[(m, f)] = ids

    matches = []
    for m, f, ids in right_h:
        need = (tm - m, tf - f)
        if need in lookup:
            matches.append(sorted(lookup[need] + ids))

    assert len(matches) == 1, f"Twofold Inventory: {len(matches)} matches"
    return ",".join(matches[0])

@register("Quiet Carrier: Overlapping Frames")
def solve_quiet_carrier(spec, obs):
    items = by_name(obs)
    rcv = items["receiver.json"]["json"]
    pilot = np.frombuffer(base64.b64decode(items["pilot.i16"]["base64"]), dtype="<i2").astype(float)
    cap = np.frombuffer(base64.b64decode(items["capture.i16"]["base64"]), dtype="<i2").astype(float)

    # 1. Infer (base, extra_period) from pilot.i16 (alternating signs per chip)
    best_timing = None
    for base in rcv["base_candidates"]:
        for ep in rcv["extra_period_candidates"]:
            # Build alternating sign template of length len(pilot)
            tmpl = []
            chip_idx = 1
            sign = 1.0
            while len(tmpl) < len(pilot):
                rep = base + (1 if chip_idx % ep == 0 else 0)
                tmpl.extend([sign] * rep)
                sign = -sign
                chip_idx += 1
            tmpl = np.array(tmpl[:len(pilot)], dtype=float)
            score = abs(float(np.dot(pilot, tmpl)))
            if best_timing is None or score > best_timing[0]:
                best_timing = (score, base, ep)
    _, base, ep = best_timing

    sync_bits = [int(c) for c in rcv["sync"]]
    sync_signs = [1.0 if b == 1 else -1.0 for b in sync_bits]
    n_sync = len(sync_bits)
    pbytes = rcv["payload_bytes"]
    n_words = pbytes * 2
    n_data_bits = n_words * 7
    total_bits = n_sync + n_data_bits
    chips_per_bit = len(rcv["chip_candidates"][0])
    total_chips = total_bits * chips_per_bit

    # Precompute sample span (start, end) of each bit b in 0..total_bits-1,
    # and repeat counts per chip within frame
    chip_reps = [base + (1 if k % ep == 0 else 0) for k in range(1, total_chips + 1)]
    bit_spans = []
    pos = 0
    for b in range(total_bits):
        b_start = pos
        for c in range(chips_per_bit):
            pos += chip_reps[b * chips_per_bit + c]
        bit_spans.append((b_start, pos))
    frame_samples = pos

    def build_bit_wave(code, b_idx):
        w = []
        off = b_idx * chips_per_bit
        for c in range(chips_per_bit):
            w.extend([float(code[c])] * chip_reps[off + c])
        return np.array(w, dtype=float)

    def h74_dec(bits):
        b = list(bits)
        syn = (b[0]^b[2]^b[4]^b[6]) + 2*(b[1]^b[2]^b[5]^b[6]) + 4*(b[3]^b[4]^b[5]^b[6])
        if syn: b[syn-1] ^= 1
        return (b[2]<<3)|(b[4]<<2)|(b[5]<<1)|b[6]

    s_lo, s_hi = rcv["start_interval"]
    # Correlate sync waveform for each candidate code across [s_lo, s_hi]
    peaks = []
    for ci, code in enumerate(rcv["chip_candidates"]):
        sync_wave = np.concatenate([sync_signs[b] * build_bit_wave(code, b) for b in range(n_sync)])
        sw_len = len(sync_wave)
        for s0 in range(s_lo, s_hi + 1):
            if s0 + frame_samples > len(cap):
                continue
            corr = float(np.dot(cap[s0 : s0 + sw_len], sync_wave))
            peaks.append((abs(corr), 1.0 if corr >= 0 else -1.0, ci, s0))

    peaks.sort(reverse=True)
    # Try top peaks (there are 2 frames, so genuine frame will be in top few peaks!)
    tried = set()
    for _, pol, ci, s0 in peaks[:40]:
        if (ci, s0, pol) in tried:
            continue
        tried.add((ci, s0, pol))
        code = rcv["chip_candidates"][ci]
        # Despread all bits
        dec_bits = []
        for b in range(total_bits):
            bs, be = bit_spans[b]
            w = build_bit_wave(code, b)
            val = pol * float(np.dot(cap[s0 + bs : s0 + be], w))
            dec_bits.append(1 if val >= 0 else 0)
        if dec_bits[:n_sync] != sync_bits:
            continue
        data_bits = dec_bits[n_sync:]
        # Deinterleave column-major: all first bits (n_words), all second bits, ..., all 7th bits
        nibs = []
        for w_idx in range(n_words):
            cw = [data_bits[plane * n_words + w_idx] for plane in range(7)]
            nibs.append(h74_dec(cw))
        raw = bytes((nibs[i] << 4) | nibs[i + 1] for i in range(0, len(nibs), 2))
        body = raw[:-4]
        (crc_exp,) = struct.unpack(">I", raw[-4:])
        if (zlib.crc32(body) & 0xffffffff) == crc_exp:
            return body.decode("ascii")

    raise RuntimeError("Quiet Carrier: no valid frame decoded")

@register("Reservoir Relay")
def solve_reservoir_relay(spec, obs):
    data = obs[0]["json"]
    N = data["nodes"]
    demand = data["demand"]
    src, sink = 0, N - 1

    # Residual graph: adj[u] = list of [v, cap, cost, rev_idx, eid, is_orig]
    adj = [[] for _ in range(N)]
    orig_refs = []
    for eid, u, v, cap, cost in data["edges"]:
        fwd_idx = len(adj[u])
        rev_idx = len(adj[v])
        adj[u].append([v, cap, cost, rev_idx, eid, True, cap])
        adj[v].append([u, 0, -cost, fwd_idx, eid, False, 0])
        orig_refs.append((u, fwd_idx))

    total_flow = 0
    total_cost = 0
    INF = 10**30
    while total_flow < demand:
        dist = [INF] * N
        parent = [None] * N
        in_q = [False] * N
        dist[src] = 0
        q = [src]
        in_q[src] = True
        head = 0
        while head < len(q):
            u = q[head]; head += 1; in_q[u] = False
            du = dist[u]
            for idx, e in enumerate(adj[u]):
                v, cap, cost = e[0], e[1], e[2]
                if cap > 0 and du + cost < dist[v]:
                    dist[v] = du + cost
                    parent[v] = (u, idx)
                    if not in_q[v]:
                        q.append(v); in_q[v] = True
        assert dist[sink] < INF, "Insufficient capacity in Reservoir Relay!"
        push = demand - total_flow
        v = sink
        while v != src:
            u, idx = parent[v]
            push = min(push, adj[u][idx][1])
            v = u
        v = sink
        while v != src:
            u, idx = parent[v]
            e = adj[u][idx]
            e[1] -= push
            adj[v][e[3]][1] += push
            v = u
        total_flow += push
        total_cost += push * dist[sink]

    used = []
    for u, idx in orig_refs:
        e = adj[u][idx]
        flow = e[6] - e[1]
        if flow > 0:
            used.append((e[4], flow))
    used.sort(key=lambda x: x[0])
    return f"{total_cost}|{','.join(f'{eid}:{fl}' for eid, fl in used)}"

@register("Shifted Scanlines")
def solve_shifted_scanlines(spec, obs):
    data = obs[0]["json"]
    alpha = data["alphabet"]
    W = data["width"]
    out = []
    for trip in data["scans"]:
        ref = trip[0]
        best = None
        for cand in trip[1:]:
            for sym_i in range(len(alpha)):
                sh = sym_i + 1
                diffs = sum(1 for j in range(W) if ref[(j + sh) % W] != cand[j])
                if best is None or diffs < best[0]:
                    best = (diffs, sym_i)
        out.append(alpha[best[1]])
    ans = "".join(out)
    check_sha(ans, data)
    return ans

@register("Erased Stripes")
def solve_erased_stripes(spec, obs):
    items = by_name(obs)
    card = items["card.json"]["json"]
    dl = card["data_lanes"]
    bb = card["block_bytes"]
    n_stripes = card["stripes"]
    stripes = [dict() for _ in range(n_stripes)]
    for nm, item in items.items():
        if nm == "card.json":
            continue
        raw = base64.b64decode(item["base64"])
        stripe_id, lane_id = struct.unpack_from(">HB", raw, 0)
        block = raw[3 : 3 + bb]
        (crc_exp,) = struct.unpack_from(">I", raw, 3 + bb)
        if (zlib.crc32(raw[: 3 + bb]) & 0xffffffff) != crc_exp:
            continue
        stripes[stripe_id][lane_id] = block

    stream = bytearray()
    for s in range(n_stripes):
        st = stripes[s]
        if len(st) == dl:
            miss = next(l for l in range(dl + 1) if l not in st)
            rec = bytearray(bb)
            for blk in st.values():
                for i in range(bb):
                    rec[i] ^= blk[i]
            st[miss] = bytes(rec)
        for l in range(dl):
            stream.extend(st[l])

    arch_bytes = bytes(stream[:card["size"]])
    assert hashlib.sha256(arch_bytes).hexdigest() == card["archive_sha256"]
    m = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    cnt, off = int(m.group(1)), int(m.group(2))
    return arch_bytes[off : off + cnt].decode("ascii")

@register("Adjacent Powers")
def solve_adjacent_powers(spec, obs):
    data = obs[0]["json"]
    inv_p = {v: u for _, u, v in data["probes"]}
    ans = ",".join(str(inv_p[t]) for t in data["target"])
    check_sha(ans, data)
    return ans

@register("Sequence Alignment")
def solve_sequence_alignment(spec, obs):
    data = obs[0]["json"]
    a = data["first"]; b = data["second"]
    sub, dele, ins = data["substitution"], data["deletion"], data["insertion"]
    n, m = len(a), len(b)
    INF = 10**18
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    dp[n][m] = 0
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m: continue
            best = INF
            if i < n:
                c = dele[a[i]] + dp[i + 1][j]
                if c < best: best = c
            if j < m:
                c = ins[b[j]] + dp[i][j + 1]
                if c < best: best = c
            if i < n and j < m:
                c = sub[a[i]][b[j]] + dp[i + 1][j + 1]
                if c < best: best = c
            dp[i][j] = best

    # Forward trace breaking ties in D < I < M order
    i = j = 0
    ops = []
    while i < n or j < m:
        cur = dp[i][j]
        if i < n and dele[a[i]] + dp[i + 1][j] == cur:
            ops.append("D"); i += 1
        elif j < m and ins[b[j]] + dp[i][j + 1] == cur:
            ops.append("I"); j += 1
        else:
            assert i < n and j < m and sub[a[i]][b[j]] + dp[i + 1][j + 1] == cur
            ops.append("M"); i += 1; j += 1
    return f"{dp[0][0]}|{''.join(ops)}"

@register("Stripe Morgue")
def solve_stripe_morgue(spec, obs):
    items = by_name(obs)
    card = items["rack-card.json"]["json"]
    P = card["field"]
    deg = card["degree"]
    tag_len = card["classification_tag_bytes"]
    ncols = card["value_columns"]
    corrupt_k = card["corrupt_per_group"]

    groups = {}
    for nm, item in items.items():
        if nm == "rack-card.json": continue
        sid = os.path.splitext(os.path.basename(nm))[0]
        raw = base64.b64decode(item["base64"])
        tag = raw[:tag_len].decode("ascii")
        x = raw[tag_len]
        vals = struct.unpack_from(f">{ncols}H", raw, tag_len + 1)
        groups.setdefault(tag, []).append((sid, x, vals))

    chunks = {}
    all_bad = []
    for tag, shards in groups.items():
        m = len(shards)
        found = None
        for bad_pair in itertools.combinations(range(m), corrupt_k):
            bad_set = set(bad_pair)
            good = [shards[i] for i in range(m) if i not in bad_set]
            # Interpolate degree `deg` on first deg+1 good shards for ALL ncols at once!
            sub = good[:deg + 1]
            V = [[pow(sh[1], k, P) for k in range(deg + 1)] for sh in sub]
            Y = [list(sh[2]) for sh in sub]
            sol = solve_mod_multi(V, Y, P)
            if sol is None: continue
            # sol is (deg+1) x ncols: row r is degree-r coeff across ncols
            # Verify on remaining good shards
            ok = True
            for sh in good[deg + 1:]:
                x = sh[1]
                for c in range(ncols):
                    # eval poly
                    v = 0
                    for r in range(deg, -1, -1):
                        v = (v * x + sol[r][c]) % P
                    if v != sh[2][c]:
                        ok = False; break
                if not ok: break
            if not ok: continue
            # Check all bad shards differ in every column & coeffs are bytes 0..255
            if any(sol[r][c] > 255 for r in range(deg + 1) for c in range(ncols)):
                continue
            frame = bytes(sol[r][c] for r in range(deg + 1) for c in range(ncols))
            cidx, clen = frame[0], frame[1]
            if 2 + clen + 4 > len(frame): continue
            body = frame[:2 + clen]
            (crc_exp,) = struct.unpack_from(">I", frame, 2 + clen)
            if (zlib.crc32(body) & 0xffffffff) != crc_exp: continue
            found = (cidx, frame[2 : 2 + clen].decode("ascii"), [shards[i][0] for i in bad_pair])
            break
        assert found is not None, f"Stripe Morgue failed on group {tag}"
        chunks[found[0]] = found[1]
        all_bad.extend(found[2])

    text = "".join(chunks[i] for i in sorted(chunks))
    all_bad.sort()
    return f"{text}|{','.join(all_bad)}"

@register("Fracture Plane")
def solve_fracture_plane(spec, obs):
    data = obs[0]["json"]
    N = data["vertices"]
    W = data["diagonal_cost"]
    INF = 10**18
    dp = [[0] * N for _ in range(N)]
    diags = [[() for _ in range(N)] for _ in range(N)]

    for length in range(2, N):
        for i in range(N - length):
            j = i + length
            best_c = INF
            best_d = None
            for k in range(i + 1, j):
                c = dp[i][k] + dp[k][j]
                extra = []
                if k - i >= 2:
                    c += W[i][k]
                    extra.append((i, k))
                if j - k >= 2:
                    c += W[k][j]
                    extra.append((k, j))
                if c < best_c:
                    best_c = c
                    best_d = tuple(sorted(diags[i][k] + diags[k][j] + tuple(extra)))
                elif c == best_c:
                    cand_d = tuple(sorted(diags[i][k] + diags[k][j] + tuple(extra)))
                    if cand_d < best_d:
                        best_d = cand_d
            dp[i][j] = best_c
            diags[i][j] = best_d

    assert len(diags[0][N - 1]) == N - 3
    d_str = ",".join(f"{u}-{v}" for u, v in diags[0][N - 1])
    return f"{dp[0][N - 1]}|{d_str}"

@register("Causal Order")
def solve_causal_order(spec, obs):
    import z3
    data = obs[0]["json"]
    events = data["events"]
    N = len(events)
    s = z3.Solver()
    pos = {e: z3.Int(f"p_{i}") for i, e in enumerate(events)}
    for e in events:
        s.add(pos[e] >= 0, pos[e] < N)
    s.add(z3.Distinct(*[pos[e] for e in events]))
    for u, v in data["precedence"]:
        s.add(pos[u] < pos[v])
    for grp in data["groups"]:
        ms = sorted(grp["members"])
        s.add(z3.Sum([pos[m] for m in ms]) == grp["slot_sum"])
        s.add(z3.Sum([(rank + 1) * pos[m] for rank, m in enumerate(ms)]) == grp["weighted"])

    while s.check() == z3.sat:
        m = s.model()
        order = [None] * N
        for e in events:
            order[m[pos[e]].as_long()] = e
        ans = ",".join(order)
        if (zlib.crc32(ans.encode("ascii")) & 0xffffffff) == data["order_crc32"]:
            return ans
        # Block this assignment
        s.add(z3.Or([pos[e] != m[pos[e]].as_long() for e in events]))
    raise RuntimeError("Causal Order failed")

@register("Cold Constellation: Twin Plates")
def solve_cold_constellation(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    cat = files["catalog.json"]["stars"]
    plate = files["plate.json"]

    id_to_xy = {sid: (float(x), float(y)) for sid, x, y in cat}
    cand_ids = plate["possible_fiducial_ids"]
    cand_xy = np.array([id_to_xy[sid] for sid in cand_ids], dtype=float)  # (M, 2)
    fids = np.array(plate["fiducials"], dtype=float)  # (5, 2)
    det = np.array(plate["detected_stars"], dtype=float)  # (D, 2)
    s_lo, s_hi = plate["scale_bounds"]
    tol = float(plate["matching_tolerance"])
    need_gen = plate["genuine_stars"]

    all_ids = [sid for sid, _, _ in cat]
    all_xy = np.array([[float(x), float(y)] for _, x, y in cat], dtype=float)

    def fit_sim(src_xy, dst_xy, refl):
        # dst_x = a*x - b*(refl*y) + tx
        # dst_y = b*x + a*(refl*y) + ty
        n = len(src_xy)
        A = np.zeros((2 * n, 4), dtype=float)
        b_vec = np.zeros(2 * n, dtype=float)
        for i in range(n):
            x, y = src_xy[i, 0], refl * src_xy[i, 1]
            A[2 * i] = [x, -y, 1.0, 0.0]
            b_vec[2 * i] = dst_xy[i, 0]
            A[2 * i + 1] = [y, x, 0.0, 1.0]
            b_vec[2 * i + 1] = dst_xy[i, 1]
        sol, _, _, _ = np.linalg.lstsq(A, b_vec, rcond=None)
        return sol  # a, b, tx, ty

    def apply_sim(xy, params, refl):
        a, b, tx, ty = params
        x = xy[:, 0]
        y = refl * xy[:, 1]
        return np.column_stack([a * x - b * y + tx, b * x + a * y + ty])

    F0, F1 = fids[0], fids[1]
    df = F1 - F0
    d_det = float(np.hypot(df[0], df[1]))
    zf_diff = complex(df[0], df[1])
    M = len(cand_ids)

    checked_fsets = set()
    for i in range(M):
        for j in range(M):
            if i == j: continue
            dx_c = cand_xy[j, 0] - cand_xy[i, 0]
            dy_c = cand_xy[j, 1] - cand_xy[i, 1]
            d_cat = math.hypot(dx_c, dy_c)
            if d_cat < 1e-6: continue
            sc = d_det / d_cat
            if not (s_lo - 0.05 <= sc <= s_hi + 0.05): continue
            for refl in (1.0, -1.0):
                zc_diff = complex(dx_c, refl * dy_c)
                rot_sc = zf_diff / zc_diff
                a, b = rot_sc.real, rot_sc.imag
                z0_c = complex(cand_xy[i, 0], refl * cand_xy[i, 1])
                t_c = complex(F0[0], F0[1]) - rot_sc * z0_c
                params = (a, b, t_c.real, t_c.imag)

                # Project all 60 candidate fiducial stars
                proj = apply_sim(cand_xy, params, refl)
                # Check if fids[2], fids[3], fids[4] each match a distinct candidate within loose tol (tol * 2.5)
                matched_idx = [i, j]
                ok = True
                for fk in range(2, len(fids)):
                    dists = np.hypot(proj[:, 0] - fids[fk, 0], proj[:, 1] - fids[fk, 1])
                    best_k = int(np.argmin(dists))
                    if dists[best_k] > tol * 3.0 or best_k in matched_idx:
                        ok = False; break
                    matched_idx.append(best_k)
                if not ok:
                    continue

                fkey = (refl, tuple(sorted(matched_idx)))
                if fkey in checked_fsets:
                    continue
                checked_fsets.add(fkey)

                # Refine fit on all 5 fiducials
                params = fit_sim(cand_xy[matched_idx], fids, refl)
                sc_ref = math.hypot(params[0], params[1])
                if not (s_lo <= sc_ref <= s_hi):
                    continue
                proj_f = apply_sim(cand_xy[matched_idx], params, refl)
                if np.max(np.hypot(proj_f[:, 0] - fids[:, 0], proj_f[:, 1] - fids[:, 1])) > tol:
                    continue

                fid_id_set = {cand_ids[k] for k in matched_idx}

                # Project all 1100 catalog stars and match against detected_stars
                for _iter in range(2):
                    proj_all = apply_sim(all_xy, params, refl)
                    # Compute pairwise distances (1100 x 98)
                    dmat = np.hypot(proj_all[:, 0:1] - det[None, :, 0], proj_all[:, 1:2] - det[None, :, 1])
                    min_det = np.argmin(dmat, axis=1)
                    min_dist = dmat[np.arange(len(all_ids)), min_det]
                    gen_pairs = []
                    for ci_all in range(len(all_ids)):
                        if all_ids[ci_all] in fid_id_set:
                            continue
                        if min_dist[ci_all] <= tol + (1.5 if _iter == 0 else 0.0):
                            gen_pairs.append((ci_all, int(min_det[ci_all]), float(min_dist[ci_all])))
                    if _iter == 0 and len(gen_pairs) >= need_gen:
                        # Refine with fiducials + matched detections
                        src_comb = np.vstack([cand_xy[matched_idx], all_xy[[g[0] for g in gen_pairs]]])
                        dst_comb = np.vstack([fids, det[[g[1] for g in gen_pairs]]])
                        params = fit_sim(src_comb, dst_comb, refl)

                # Final strict check within tol
                sc_fin = math.hypot(params[0], params[1])
                if not (s_lo <= sc_fin <= s_hi): continue
                proj_f = apply_sim(cand_xy[matched_idx], params, refl)
                if np.max(np.hypot(proj_f[:, 0] - fids[:, 0], proj_f[:, 1] - fids[:, 1])) > tol: continue
                proj_all = apply_sim(all_xy, params, refl)
                dmat = np.hypot(proj_all[:, 0:1] - det[None, :, 0], proj_all[:, 1:2] - det[None, :, 1])
                # Match unique stars
                matched_stars = []
                for ci_all in range(len(all_ids)):
                    if all_ids[ci_all] in fid_id_set: continue
                    if float(np.min(dmat[ci_all])) <= tol:
                        matched_stars.append(all_ids[ci_all])
                if len(matched_stars) == need_gen:
                    return f"{','.join(sorted(matched_stars))}|{','.join(sorted(fid_id_set))}"

    raise RuntimeError("Cold Constellation failed")

@register("Column Cipher")
def solve_column_cipher(spec, obs):
    data = obs[0]["json"]
    probes = data["probes"]
    # Detect block size from spec or target/probe lengths
    # "Every seven-symbol block" -> check gcd of probe lengths and target length
    # Wait: probe len = 42, target len = 35 -> block size = 7!
    m = re.search(r"Every (\w+)-symbol block", spec)
    words = {"four":4, "five":5, "six":6, "seven":7, "eight":8, "nine":9, "ten":10}
    B = int(m.group(1)) if m.group(1).isdigit() else words[m.group(1).lower()]

    blocks = []
    for p_in, p_out in probes:
        for i in range(0, len(p_in), B):
            blocks.append((p_in[i:i+B], p_out[i:i+B]))

    # Find consistent (e -> c) mapping
    perm = []
    sub_map = {}
    for e in range(B):
        cands = []
        for c in range(B):
            f_map, r_map = {}, {}
            ok = True
            for bi, bo in blocks:
                x, y = bi[c], bo[e]
                if (x in f_map and f_map[x] != y) or (y in r_map and r_map[y] != x):
                    ok = False; break
                f_map[x] = y; r_map[y] = x
            if ok:
                cands.append((c, f_map))
        assert len(cands) >= 1
        # If multiple cands for some slot, pick consistent with global sub_map across all slots
        perm.append(cands)

    # Backtrack across slots to ensure bijection on 0..B-1 and shared sub_map
    found = None
    def bt(e, used_c, g_fwd, g_rev, cur_p):
        nonlocal found
        if found is not None: return
        if e == B:
            found = (list(cur_p), dict(g_fwd), dict(g_rev))
            return
        for c, fm in perm[e]:
            if c in used_c: continue
            nf, nr = dict(g_fwd), dict(g_rev)
            ok = True
            for x, y in fm.items():
                if (x in nf and nf[x] != y) or (y in nr and nr[y] != x):
                    ok = False; break
                nf[x] = y; nr[y] = x
            if ok:
                bt(e + 1, used_c | {c}, nf, nr, cur_p + [c])

    bt(0, set(), {}, {}, [])
    assert found is not None
    p_order, fwd, rev = found
    tgt = data["target"]
    dec = []
    for i in range(0, len(tgt), B):
        blk = tgt[i:i+B]
        orig = [None] * B
        for e in range(B):
            orig[p_order[e]] = rev[blk[e]]
        dec.extend(orig)
    ans = "".join(dec[:data["length"]])
    check_sha(ans, data)
    return ans

@register("Anonymous Scans")
def solve_anonymous_scans(spec, obs):
    data = obs[0]["json"]
    glob = [tuple(p) for p in data["global"]]
    need = data["matching_points"]
    results = []
    for sc in sorted(data["scans"], key=lambda s: s["id"]):
        pts = sc["points"]
        matches = []
        for axes in itertools.permutations((0, 1, 2)):
            for signs in itertools.product((1, -1), repeat=3):
                rot = [(signs[0] * p[axes[0]], signs[1] * p[axes[1]], signs[2] * p[axes[2]]) for p in pts]
                cnt = Counter()
                for gx, gy, gz in glob:
                    for rx, ry, rz in rot:
                        cnt[(gx - rx, gy - ry, gz - rz)] += 1
                tr, c = cnt.most_common(1)[0]
                if c == need:
                    matches.append((axes, signs, tr))
        assert len(matches) == 1, f"Scan {sc['id']}: {len(matches)} matches"
        axes, signs, tr = matches[0]
        vals = list(axes) + list(signs) + list(tr)
        results.append(f"{sc['id']}:{','.join(map(str, vals))}")
    return ";".join(results)

@register("Drifted Public Clocks")
def solve_drifted_public_clocks(spec, obs):
    data = obs[0]["json"]
    by_ch = {}
    for ch, t, y in data["tie_points"]:
        by_ch.setdefault(ch, []).append((t, y))

    polys = {}
    for ch, pts in by_ch.items():
        best = None
        seen = set()
        for (t1, y1), (t2, y2), (t3, y3) in itertools.combinations(pts, 3):
            if t1 == t2 or t2 == t3 or t1 == t3: continue
            # Lagrange / Vandermonde exact integer solve
            # a = ((y2-y1)/(t2-t1) - (y3-y1)/(t3-t1)) / (t2-t3)
            # Clear denominators:
            # num_a = (y2-y1)*(t3-t1) - (y3-y1)*(t2-t1)
            # den_a = (t2-t1)*(t3-t1)*(t2-t3)
            num_a = (y2 - y1) * (t3 - t1) - (y3 - y1) * (t2 - t1)
            den_a = (t2 - t1) * (t3 - t1) * (t2 - t3)
            if num_a % den_a != 0: continue
            a = num_a // den_a
            if a <= 0: continue
            num_b = (y2 - y1) - a * (t2 * t2 - t1 * t1)
            if num_b % (t2 - t1) != 0: continue
            b = num_b // (t2 - t1)
            c = y1 - a * t1 * t1 - b * t1
            if (a, b, c) in seen: continue
            seen.add((a, b, c))
            m = sum(1 for t, y in pts if a * t * t + b * t + c == y)
            if best is None or m > best[0]:
                best = (m, a, b, c)
        assert best is not None
        polys[ch] = best[1:]

    out = []
    for ch, y in data["targets"]:
        a, b, c = polys[ch]
        disc = b * b - 4 * a * (c - y)
        assert disc >= 0
        s = math.isqrt(disc)
        assert s * s == disc
        roots = []
        for num in (-b + s, -b - s):
            if num % (2 * a) == 0:
                t = num // (2 * a)
                if 0 <= t < 100000:
                    roots.append(t)
        assert len(set(roots)) == 1
        out.append(str(roots[0]))
    ans = ",".join(out)
    check_sha(ans, data)
    return ans

@register("Last Logbook: Anonymous Media")
def solve_last_logbook(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    amber = files["amber.json"]["fragments"]
    obsidian = files["obsidian.json"]["fragments"]
    hdrs_d = files["headers.json"]

    # Recover clock offsets: corrected = raw + offset
    offs = {}
    for med in ("amber", "obsidian"):
        diffs = Counter(c["trusted"] - c["raw"] for c in hdrs_d["clock_calibration"] if c["medium"] == med)
        offs[med] = diffs.most_common(1)[0][0]

    # Index fragments by corrected time
    amb_by_t = {}
    for f in amber:
        amb_by_t.setdefault(f["raw_time"] + offs["amber"], []).append(f["fragment"])
    obs_by_t = {}
    for f in obsidian:
        obs_by_t.setdefault(f["raw_time"] + offs["obsidian"], []).append(f["fragment"])

    # Walk backwards from terminal to genesis (allow multiple headers with same digest just in case)
    by_digest = {}
    for h in hdrs_d["headers"]:
        by_digest.setdefault(h["digest"], []).append(h)

    n_rec = hdrs_d["records"]
    genesis = hdrs_d["genesis"]

    def match_payload(h):
        ht = h["time"]
        ac = [fr for dt in range(-2, 3) for fr in amb_by_t.get(ht + dt, ())]
        oc = [fr for dt in range(-2, 3) for fr in obs_by_t.get(ht + dt, ())]
        pref = f"{h['id']}|{h['sequence']}|{ht}|"
        suff = f"|{h['parent']}"
        dig = h["digest"]
        for a in ac:
            for o in oc:
                pl = a + o
                if hashlib.sha256((pref + pl + suff).encode("utf-8")).hexdigest() == dig:
                    return pl
        return None

    # DFS backwards from terminal
    def find_chain(dig, exp_seq):
        for h in by_digest.get(dig, ()):
            if h["sequence"] != exp_seq:
                continue
            pl = match_payload(h)
            if pl is None:
                continue
            if exp_seq == 0:
                if h["parent"] == genesis:
                    return [(h["id"], pl)]
            else:
                rest = find_chain(h["parent"], exp_seq - 1)
                if rest is not None:
                    return rest + [(h["id"], pl)]
        return None

    chain = find_chain(hdrs_d["terminal"], n_rec - 1)
    assert chain is not None and len(chain) == n_rec
    ids = ",".join(x[0] for x in chain)
    pl_sha = hashlib.sha256("".join(x[1] for x in chain).encode("utf-8")).hexdigest()
    return f"{ids}|{pl_sha}"

@register("Congruence Matrix")
def solve_congruence_matrix(spec, obs):
    data = obs[0]["json"]
    tables = data["tables"]
    D = len(tables[0]["rows"][0]) - 1
    # Check faults count from spec ("Exactly three rows per table are false")
    m_f = re.search(r"Exactly (\w+) rows per table are false", spec)
    words = {"one":1, "two":2, "three":3, "four":4, "five":5, "six":6}
    faults = int(m_f.group(1)) if m_f.group(1).isdigit() else words[m_f.group(1).lower()]

    rng = random.Random(14)
    mod_sols = []
    for tbl in tables:
        P = tbl["p"]
        rows = tbl["rows"]
        found = None
        for _ in range(5000):
            sub = rng.sample(rows, D)
            sol = solve_mod([r[:D] for r in sub], [r[D] for r in sub], P)
            if sol is None: continue
            bad = sum(1 for r in rows if sum(r[i] * sol[i] for i in range(D)) % P != r[D] % P)
            if bad == faults:
                found = sol; break
        assert found is not None, f"Congruence Matrix failed for p={P}"
        mod_sols.append((P, found))

    # CRT for each of the D variables
    res = []
    for idx in range(D):
        val, mod = 0, 1
        for P, sol in mod_sols:
            r = sol[idx]
            # val + k * mod == r (mod P)
            k = ((r - val) * pow(mod, -1, P)) % P
            val += k * mod
            mod *= P
        res.append(val)
    ans = ",".join(map(str, res))
    check_sha(ans, data)
    return ans

@register("Line of Sight")
def solve_line_of_sight(spec, obs):
    data = obs[0]["json"]
    rays = data["rays"]  # list of [rid, [px,py,pz], [dx,dy,dz]]
    cands = set()
    for i in range(len(rays)):
        _, p1, d1 = rays[i]
        for j in range(i + 1, len(rays)):
            _, p2, d2 = rays[j]
            # Solve p1 + t*d1 = p2 + s*d2 using any 2 independent axes
            for a, b in ((0, 1), (0, 2), (1, 2)):
                det = -d1[a] * d2[b] + d1[b] * d2[a]
                if det == 0: continue
                rx, ry = p2[a] - p1[a], p2[b] - p1[b]
                num_t = -rx * d2[b] + ry * d2[a]
                num_s = d1[a] * ry - d1[b] * rx
                # Check t > 0 and s > 0 (same sign as det)
                if (num_t * det) <= 0 or (num_s * det) <= 0:
                    break
                # Check exact integer intersection point
                if (num_t * d1[0]) % det != 0 or (num_t * d1[1]) % det != 0 or (num_t * d1[2]) % det != 0:
                    break
                X = (p1[0] + (num_t * d1[0]) // det,
                     p1[1] + (num_t * d1[1]) // det,
                     p1[2] + (num_t * d1[2]) // det)
                # Verify on ray 2 as well
                if all(p2[k] * det + num_s * d2[k] == X[k] * det for k in range(3)):
                    cands.add(X)
                break

    def on_ray(X, p, d):
        vx, vy, vz = X[0] - p[0], X[1] - p[1], X[2] - p[2]
        # Cross product == 0 and dot product > 0
        if vy * d[2] - vz * d[1] != 0: return False
        if vz * d[0] - vx * d[2] != 0: return False
        if vx * d[1] - vy * d[0] != 0: return False
        return vx * d[0] + vy * d[1] + vz * d[2] > 0

    best = None
    for X in cands:
        hits = [rid for rid, p, d in rays if on_ray(X, p, d)]
        if best is None or len(hits) > best[0]:
            best = (len(hits), X, set(hits))

    _, X, hit_set = best
    non_true = sorted(rid for rid, _, _ in rays if rid not in hit_set)
    ans = f"{X[0]},{X[1]},{X[2]}|{','.join(non_true)}"
    check_sha(ans, data)
    return ans

@register("Factory Interlock")
def solve_factory_interlock(spec, obs):
    data = obs[0]["json"]
    M = data["machines"]
    jobs = data["jobs"]
    J = len(jobs)
    lens = [len(j) for j in jobs]
    total_ops = sum(lens)

    # Precompute remaining job durations and remaining machine durations from op_idx tuple
    rem_job_dur = []
    for j in range(J):
        rj = [0] * (lens[j] + 1)
        for k in range(lens[j] - 1, -1, -1):
            rj[k] = rj[k + 1] + jobs[j][k][1]
        rem_job_dur.append(rj)

    rem_mach_by_job = []
    for j in range(J):
        rm = [[0] * M for _ in range(lens[j] + 1)]
        for k in range(lens[j] - 1, -1, -1):
            for m in range(M):
                rm[k][m] = rm[k + 1][m]
            rm[k][jobs[j][k][0]] += jobs[j][k][1]
        rem_mach_by_job.append(rm)

    def calc_lb(op_idx, j_rdy, m_rdy):
        lb = max(j_rdy[j] + rem_job_dur[j][op_idx[j]] for j in range(J))
        for m in range(M):
            v = m_rdy[m] + sum(rem_mach_by_job[j][op_idx[j]][m] for j in range(J))
            if v > lb:
                lb = v
        return lb

    st0 = ((0,) * J, (0,) * J, (0,) * M)
    lb0 = calc_lb(*st0)
    pq = [(lb0, (), st0)]
    seen = set()

    while pq:
        lb, seq, st = heapq.heappop(pq)
        if st in seen:
            continue
        seen.add(st)
        op_idx, j_rdy, m_rdy = st
        if len(seq) == total_ops:
            ms = max(j_rdy)
            assert ms == lb
            return f"{ms}|{','.join(map(str, seq))}"
        for j in range(J):
            k = op_idx[j]
            if k >= lens[j]:
                continue
            mach, dur = jobs[j][k]
            fin = max(j_rdy[j], m_rdy[mach]) + dur
            nop = op_idx[:j] + (k + 1,) + op_idx[j + 1:]
            njr = j_rdy[:j] + (fin,) + j_rdy[j + 1:]
            nmr = m_rdy[:mach] + (fin,) + m_rdy[mach + 1:]
            nst = (nop, njr, nmr)
            if nst not in seen:
                nlb = calc_lb(nop, njr, nmr)
                heapq.heappush(pq, (nlb, seq + (j,), nst))

    raise RuntimeError("Factory Interlock failed")

@register("Weighted Syntax")
def solve_weighted_syntax(spec, obs):
    data = obs[0]["json"]
    syms = data["symbols"]
    terms = data["terminals"]
    lc = data["leaf_costs"]
    rules = data["rules"]
    root = data["root"]
    N = len(terms)
    INF = 10**18

    # dp[i][j] = dict sym -> (cost, tree_str)
    dp = [[{} for _ in range(N + 1)] for _ in range(N + 1)]
    for i in range(N):
        t = terms[i]
        for s in syms:
            dp[i][i + 1][s] = (lc[s][t], f"{s}({t})")

    for length in range(2, N + 1):
        for i in range(N - length + 1):
            j = i + length
            cell = dp[i][j]
            for k in range(i + 1, j):
                left_d = dp[i][k]
                right_d = dp[k][j]
                if not left_d or not right_d: continue
                for p, l, r, w in rules:
                    if l not in left_d or r not in right_d: continue
                    cl, sl = left_d[l]
                    cr, sr = right_d[r]
                    nc = cl + cr + w
                    prev = cell.get(p)
                    if prev is None or nc < prev[0]:
                        cell[p] = (nc, f"{p}({sl},{sr})")
                    elif nc == prev[0]:
                        ns = f"{p}({sl},{sr})"
                        if ns < prev[1]:
                            cell[p] = (nc, ns)

    cost, tree = dp[0][N][root]
    return f"{cost}|{tree}"

@register("Mutual Preference")
def solve_mutual_preference(spec, obs):
    data = obs[0]["json"]
    lp = data["left_preferences"]
    rp = data["right_preferences"]
    costs = data["costs"]
    N = len(lp)

    l_rank = [[0] * N for _ in range(N)]
    r_rank = [[0] * N for _ in range(N)]
    for i in range(N):
        for rk, r in enumerate(lp[i]): l_rank[i][r] = rk
        for rk, l in enumerate(rp[i]): r_rank[i][l] = rk

    def gale_shapley(prop_pref, acc_rank):
        nxt = [0] * N
        acc_partner = [-1] * N
        free = list(range(N))
        while free:
            p = free.pop()
            a = prop_pref[p][nxt[p]]
            nxt[p] += 1
            cur = acc_partner[a]
            if cur == -1:
                acc_partner[a] = p
            elif acc_rank[a][p] < acc_rank[a][cur]:
                acc_partner[a] = p
                free.append(cur)
            else:
                free.append(p)
        prop_partner = [0] * N
        for a, p in enumerate(acc_partner):
            prop_partner[p] = a
        return prop_partner, acc_partner

    l_opt, _ = gale_shapley(lp, r_rank)
    _, l_pess = gale_shapley(rp, l_rank)

    # Valid partners for each left l: rank between l_rank[l][l_opt[l]] and l_rank[l][l_pess[l]]
    valid_r = []
    for l in range(N):
        lo = l_rank[l][l_opt[l]]
        hi = l_rank[l][l_pess[l]]
        valid_r.append([lp[l][rk] for rk in range(lo, hi + 1)])

    best = None
    match = [-1] * N
    used_r = [False] * N

    def bt(l, cur_cost):
        nonlocal best
        if best is not None and cur_cost > best[0]:
            return
        if l == N:
            cand = (cur_cost, tuple(match))
            if best is None or cand < best:
                best = cand
            return
        for r in valid_r[l]:
            if used_r[r]: continue
            ok = True
            for l2 in range(l):
                r2 = match[l2]
                # Check (l, r2) and (l2, r) blocking pairs
                if l_rank[l][r2] < l_rank[l][r] and r_rank[r2][l] < r_rank[r2][l2]:
                    ok = False; break
                if l_rank[l2][r] < l_rank[l2][r2] and r_rank[r][l2] < r_rank[r][l]:
                    ok = False; break
            if not ok: continue
            match[l] = r; used_r[r] = True
            bt(l + 1, cur_cost + costs[l][r])
            used_r[r] = False; match[l] = -1

    bt(0, 0)
    assert best is not None
    return f"{best[0]}|{','.join(map(str, best[1]))}"

@register("Anonymous Landmarks")
def solve_anonymous_landmarks(spec, obs):
    data = obs[0]["json"]
    base = data["base"]  # [label, x, y]
    plate = [tuple(p) for p in data["plate"]]
    plate_set = set(plate)

    best = None
    for swap in (False, True):
        for sx in (1, -1):
            for sy in (1, -1):
                for sc in (2, 3, 4, 5):
                    trans_b = []
                    for lbl, x, y in base:
                        bx, by = (y, x) if swap else (x, y)
                        trans_b.append((lbl, sc * sx * bx, sc * sy * by))
                    cnt = Counter()
                    for px, py in plate:
                        for _, tx, ty in trans_b:
                            cnt[(px - tx, py - ty)] += 1
                    (dx, dy), hits = cnt.most_common(1)[0]
                    if best is None or hits > best[0]:
                        labels = sorted(lbl for lbl, tx, ty in trans_b if (tx + dx, ty + dy) in plate_set)
                        best = (hits, labels)

    ans = ",".join(best[1])
    check_sha(ans, data)
    return ans

@register("Fractional Press")
def solve_fractional_press(spec, obs):
    data = obs[0]["json"]
    alpha = data["alphabet"]
    weights = data["weights"]
    length = data["length"]
    tag = int(data["tag_hex"], 16)
    denom = 1 << data["denominator_power"]
    W_tot = sum(weights)
    cum = [0]
    for w in weights:
        cum.append(cum[-1] + w)

    out = []
    for _ in range(length):
        v = tag * W_tot
        # Binary search for i such that cum[i]*denom <= v < cum[i+1]*denom
        lo, hi = 0, len(weights) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if cum[mid] * denom <= v:
                lo = mid
            else:
                hi = mid - 1
        i = lo
        assert cum[i] * denom <= v < cum[i + 1] * denom
        out.append(alpha[i])
        tag = v - cum[i] * denom
        denom = denom * weights[i]
        # Reduce fraction periodically to keep ints small
        if len(out) % 8 == 0:
            g = math.gcd(tag, denom)
            if g > 1:
                tag //= g
                denom //= g

    msg = "".join(out)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == data["crc32"]
    return msg

@register("Circular Bloom: Repeated Islands")
def solve_circular_bloom(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    sr = files["short-reads.json"]
    pr = files["paired-reads.json"]
    L = sr["length"]
    k = sr["k"]
    depth = sr["nominal_depth"]
    anchor = sr["anchor"]
    bridges = pr["bridges"]

    tr = str.maketrans("ACGT", "TGCA")
    def rc(s): return s.translate(tr)[::-1]
    def canon(s):
        r = rc(s)
        return s if s < r else r

    cnt = Counter(canon(r) for r in sr["reads"])
    mults = {ck: round(v / depth) for ck, v in cnt.items() if round(v / depth) > 0}
    assert sum(mults.values()) == L, f"Mult sum {sum(mults.values())} != {L}"

    # Build bridge constraints: for multiplicity-1 k-mers, seeing left at pos p forces right at pos p+d
    # Each bridge gives two orientations: (left, right, d) and (rc(right), rc(left), d)
    # If canon(left) has mult == 1, then if left appears in the forward sequence at pos p (and p+d+k <= cur),
    # then seq[p+d:p+d+k] MUST be right!
    forced_by_left = {}
    for br in bridges:
        bl, br_, bd = br["left"], br["right"], br["start_distance"]
        for a, b in ((bl, br_), (rc(br_), rc(bl))):
            if mults.get(canon(a), 0) == 1:
                forced_by_left.setdefault(a, []).append((b, bd))

    # Build adjacency from (k-1)-mer -> list of (next_base, k-mer, canon_kmer)
    adj = {}
    for ck in mults:
        for orient in (ck, rc(ck)):
            u = orient[:-1]
            adj.setdefault(u, set()).add((orient[-1], orient, ck))
    adj = {u: sorted(v) for u, v in adj.items()}

    # Start with anchor at pos 0 (uses 1 copy of canon(anchor))
    rem = dict(mults)
    rem[canon(anchor)] -= 1
    assert rem[canon(anchor)] >= 0

    # We need to pick L - 1 more bases so total k-mers = L,
    # and the final (k-1) bases of the cyclic extension equal anchor[:k-1]!
    # Actually: sequence of length L has k-mers starting at 0, 1, ..., L-1 (wrapping mod L).
    # Anchor is k-mer starting at 0 (bases 0..k-1).
    # Wait: choosing base at index `idx` (from k to L-1) adds k-mer ending at `idx` (starting at idx-k+1).
    # Then wrapping around adds the last k-1 k-mers starting at L-k+1 .. L-1!
    # So total bases in linear prefix before wrap = L, and k-mers generated by bases 0..L-1 are starting at 0..L-k (that's L-k+1 k-mers),
    # and the wrap k-mers are starting at L-k+1..L-1 (that's k-1 k-mers, whose bases are already fixed by prefix + anchor[:k-1]!).

    seq = list(anchor)  # length k, k-mers generated so far: 1 (at start=0)
    kmer_pos = {anchor: [0]}  # track positions of multiplicity-1 trigger k-mers? Or just check active constraints!
    # Even simpler: maintain pending_checks[target_end_idx] = list of (target_start, expected_kmer)
    # When we reach k-mer starting at p (when len(seq) == p + k):
    #   if kmer in forced_by_left: schedule check at start p + d (if p + d <= L - k)
    pending = {}
    if anchor in forced_by_left:
        for exp_b, bd in forced_by_left[anchor]:
            pending.setdefault(bd, []).append(exp_b)

    def check_all_bridges(circ_seq):
        s2 = circ_seq + circ_seq
        kmap = {}
        for i in range(L):
            kmap.setdefault(s2[i:i+k], []).append(i)
        for br in bridges:
            bl, br_, bd = br["left"], br["right"], br["start_distance"]
            ok = False
            for a, b in ((bl, br_), (rc(br_), rc(bl))):
                for i in kmap.get(a, ()):
                    if s2[i + bd : i + bd + k] == b:
                        ok = True; break
                if ok: break
            if not ok:
                return False
        return True

    solution = None

    def dfs(u):
        nonlocal solution
        if solution is not None:
            return
        # Undo log for forced deterministic steps
        undo_kmers = []
        undo_pending = []
        added_bases = 0

        while len(seq) < L:
            # Find available outgoing edges from u
            opts = [(ch, km, ck) for ch, km, ck in adj.get(u, ()) if rem[ck] > 0]
            if not opts:
                break
            if len(opts) > 1:
                # Branch!
                for ch, km, ck in opts:
                    start_p = len(seq) - k + 1
                    # Check pending constraint at start_p
                    exp_list = pending.get(start_p)
                    if exp_list and any(km != eb for eb in exp_list):
                        continue
                    rem[ck] -= 1
                    seq.append(ch)
                    added_p = []
                    if km in forced_by_left:
                        for eb, bd in forced_by_left[km]:
                            tp = start_p + bd
                            if tp <= L - k:
                                pending.setdefault(tp, []).append(eb)
                                added_p.append((tp, eb))
                    dfs(km[1:])
                    for tp, eb in added_p:
                        pending[tp].pop()
                        if not pending[tp]: del pending[tp]
                    seq.pop()
                    rem[ck] += 1
                    if solution is not None:
                        break
                break
            else:
                # Deterministic single edge!
                ch, km, ck = opts[0]
                start_p = len(seq) - k + 1
                exp_list = pending.get(start_p)
                if exp_list and any(km != eb for eb in exp_list):
                    break
                rem[ck] -= 1
                undo_kmers.append(ck)
                seq.append(ch)
                added_bases += 1
                if km in forced_by_left:
                    for eb, bd in forced_by_left[km]:
                        tp = start_p + bd
                        if tp <= L - k:
                            pending.setdefault(tp, []).append(eb)
                            undo_pending.append((tp, eb))
                u = km[1:]
        else:
            # len(seq) == L! Verify the k-1 wraparound k-mers consume all remaining rem!
            circ = "".join(seq)
            s2 = circ + circ[:k - 1]
            wrap_need = Counter(canon(s2[i:i+k]) for i in range(L - k + 1, L))
            if all(rem.get(ck, 0) == c for ck, c in wrap_need.items()) and sum(rem.values()) == k - 1:
                if check_all_bridges(circ):
                    solution = circ

        # Rollback deterministic steps
        for tp, eb in reversed(undo_pending):
            pending[tp].pop()
            if not pending[tp]: del pending[tp]
        for _ in range(added_bases):
            seq.pop()
        for ck in undo_kmers:
            rem[ck] += 1

    dfs(anchor[1:])
    assert solution is not None, "Circular Bloom failed!"
    return solution

@register("Exponent Ledger")
def solve_exponent_ledger(spec, obs):
    data = obs[0]["json"]
    P = data["p"]
    cal = data["calibration"]
    # Build discrete log tables per distinct base
    dlogs = {}
    exps = []
    for base, val in cal:
        if base not in dlogs:
            tbl = {}
            cur = 1
            for k in range(P - 1):
                tbl[cur] = k
                cur = (cur * base) % P
            dlogs[base] = tbl
        exps.append(dlogs[base][val])
    invs = [pow(e, -1, P - 1) for e in exps]
    C = len(exps)
    dec = [pow(y, invs[j % C], P) for j, y in enumerate(data["target"])]
    ans = bytes(dec).decode("ascii")
    check_sha(ans, data)
    return ans

@register("Subset Transcript")
def solve_subset_transcript(spec, obs):
    data = obs[0]["json"]
    ws = data["weights"]
    N = len(ws)
    target_w = data["sum"]
    target_c = data["check"]
    m_k = re.search(r"exactly (\d+) set bits", spec)
    K = int(m_k.group(1))
    cubes = [(i + 1) ** 3 for i in range(N)]

    half = N // 2
    # Build left half table: (cnt, w_sum, c_sum) -> bitmask
    # Iterative DP over half items
    left = [(0, 0, 0, 0)]  # (cnt, w, c, mask)
    for i in range(half):
        wi, ci, bit = ws[i], cubes[i], 1 << i
        left.extend((cnt + 1, w + wi, c + ci, m | bit) for cnt, w, c, m in list(left) if cnt < K)

    l_map = {}
    for cnt, w, c, m in left:
        l_map[(cnt, w, c)] = m

    right = [(0, 0, 0, 0)]
    for i in range(half, N):
        wi, ci, bit = ws[i], cubes[i], 1 << i
        right.extend((cnt + 1, w + wi, c + ci, m | bit) for cnt, w, c, m in list(right) if cnt < K)

    for cnt, w, c, m in right:
        need = (K - cnt, target_w - w, target_c - c)
        if need in l_map:
            full_mask = l_map[need] | m
            idxs = [i for i in range(N) if (full_mask >> i) & 1]
            ans = ",".join(map(str, idxs))
            check_sha(ans, data)
            return ans
    raise RuntimeError("Subset Transcript failed")

@register("Alias Notebooks")
def solve_alias_notebooks(spec, obs):
    from scipy.optimize import linear_sum_assignment
    data = obs[0]["json"]
    locs = data["locations"]
    aliases = data["aliases"]
    N = len(locs)
    cost = np.zeros((N, N), dtype=int)
    for i, (_, asig) in enumerate(aliases):
        for j, (_, lsig) in enumerate(locs):
            cost[i, j] = sum(1 for a, b in zip(asig, lsig) if a != b)
    r_ind, c_ind = linear_sum_assignment(cost)
    ans = ",".join(locs[c_ind[i]][0] for i in range(N))
    check_sha(ans, data)
    return ans

@register("Differential Stream")
def solve_differential_stream(spec, obs):
    items = by_name(obs)
    card = items["card.json"]["json"]
    valid = {}  # (seq, parent_crc) -> list of (crc, pt_bytes)
    for nm, item in items.items():
        if nm == "card.json": continue
        raw = base64.b64decode(item["base64"])
        if len(raw) < 12: continue
        seq, pcrc, plen, crc = struct.unpack_from(">HIHI", raw, 0)
        if len(raw) != 12 + plen: continue
        mask = (pcrc ^ (seq * 41)) & 0xFF
        pt = bytearray(plen)
        prev = 0
        for i in range(plen):
            p = raw[12 + i] ^ prev ^ mask
            pt[i] = p
            prev = p
        pt_b = bytes(pt)
        if (zlib.crc32(pt_b) & 0xffffffff) != crc:
            continue
        valid.setdefault((seq, pcrc), []).append((crc, pt_b))

    term_crc = card["terminal_crc"]
    exp_size = card["size"]
    exp_sha = card["archive_sha256"]

    found = None
    def dfs(seq, pcrc, acc):
        nonlocal found
        if found is not None: return
        for crc, pt_b in valid.get((seq, pcrc), ()):
            nacc = acc + pt_b
            if crc == term_crc and len(nacc) == exp_size and hashlib.sha256(nacc).hexdigest() == exp_sha:
                found = nacc; return
            if len(nacc) < exp_size:
                dfs(seq + 1, crc, nacc)

    dfs(0, 0, b"")
    assert found is not None, "Differential Stream failed!"
    m = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    cnt, off = int(m.group(1)), int(m.group(2))
    return found[off : off + cnt].decode("ascii")

@register("Residue Mirror")
def solve_residue_mirror(spec, obs):
    data = obs[0]["json"]
    rows = data["rows"]
    mods = []
    for p, rs, rp, a, b, qt, ct in rows:
        # Find roots of v^2 - rs*v + rp == 0 mod p that match both tags
        matches = []
        for v in range(p):
            if (v * v - rs * v + rp) % p == 0:
                if (a * v * v + b * v) % p == qt and (v * v * v + 3 * v + 5) % p == ct:
                    matches.append(v)
        if len(matches) == 1:
            mods.append((p, matches[0]))
    # CRT
    def crt_list(pairs):
        val, mod = 0, 1
        for p, r in pairs:
            k = ((r - val) * pow(mod, -1, p)) % p
            val += k * mod
            mod *= p
        return val

    # Check full CRT first, else try dropping 1 or 2 bad rows
    val = crt_list(mods)
    ans = str(val)
    if "answer_sha256" in data and hashlib.sha256(ans.encode()).hexdigest() == data["answer_sha256"]:
        return ans
    for drop in range(1, 4):
        for comb in itertools.combinations(mods, len(mods) - drop):
            v = crt_list(comb)
            a_s = str(v)
            if hashlib.sha256(a_s.encode()).hexdigest() == data["answer_sha256"]:
                return a_s
    raise RuntimeError("Residue Mirror failed")

@register("Polyform Foundry")
def solve_polyform_foundry(spec, obs):
    data = obs[0]["json"]
    W, H = data["width"], data["height"]
    holes = {tuple(h) for h in data["holes"]}
    pieces = data["pieces"]
    anchors = {pid: tuple(pt) for pid, pt in data["anchors"].items()}
    pids = sorted(pieces.keys())

    # Valid board cells
    board_cells = [(x, y) for y in range(H) for x in range(W) if (x, y) not in holes]
    cell_to_bit = {c: i for i, c in enumerate(board_cells)}
    full_mask = (1 << len(board_cells)) - 1
    anchor_set = set(anchors.values())

    def orientations(cells):
        res = set()
        for swap in (False, True):
            for sx in (1, -1):
                for sy in (1, -1):
                    tr = []
                    for x, y in cells:
                        nx, ny = (y, x) if swap else (x, y)
                        tr.append((sx * nx, sy * ny))
                    mx = min(p[0] for p in tr)
                    my = min(p[1] for p in tr)
                    res.add(tuple(sorted((p[0] - mx, p[1] - my) for p in tr)))
        return list(res)

    # Precompute valid placements (as bitmasks) for each piece
    # A placement for pid MUST cover anchors[pid] and MUST NOT cover any other piece's anchor!
    placements = {}
    for pid in pids:
        anc = anchors[pid]
        other_ancs = anchor_set - {anc}
        plist = []
        seen_m = set()
        for ori in orientations(pieces[pid]):
            for cx, cy in ori:
                dx, dy = anc[0] - cx, anc[1] - cy
                placed = [(x + dx, y + dy) for x, y in ori]
                if all(0 <= x < W and 0 <= y < H and (x, y) not in holes and (x, y) not in other_ancs for x, y in placed):
                    m = 0
                    for p in placed:
                        m |= (1 << cell_to_bit[p])
                    if m not in seen_m:
                        seen_m.add(m)
                        plist.append((m, sorted(placed, key=lambda xy: (xy[1], xy[0]))))
        placements[pid] = plist

    # Algorithm X / MRV backtracking: branch on piece or cell with fewest options!
    chosen = {}
    n_pieces = len(pids)
    p_masks = [[pl[0] for pl in placements[pid]] for pid in pids]

    def bt(used_mask, rem_pieces):
        if not rem_pieces:
            return used_mask == full_mask
        # Pick piece with fewest valid placements
        best_pi = None
        best_opts = None
        for pi in rem_pieces:
            opts = [idx for idx, m in enumerate(p_masks[pi]) if (m & used_mask) == 0]
            if not opts:
                return False
            if best_opts is None or len(opts) < len(best_opts):
                best_opts = opts
                best_pi = pi
                if len(opts) == 1:
                    break

        # Also check if any uncovered cell can be covered by 0 or 1 placement across rem_pieces
        if len(best_opts) > 1:
            uncov = full_mask ^ used_mask
            # Collect union of available masks
            cover_cnt = {}
            cover_opt = {}
            for pi in rem_pieces:
                for idx, m in enumerate(p_masks[pi]):
                    if (m & used_mask) == 0:
                        mm = m
                        while mm:
                            lsb = mm & -mm
                            mm ^= lsb
                            cover_cnt[lsb] = cover_cnt.get(lsb, 0) + 1
                            if cover_cnt[lsb] == 1:
                                cover_opt[lsb] = (pi, idx)
            # Check every uncovered cell has >= 1 coverer
            mm = uncov
            while mm:
                lsb = mm & -mm
                mm ^= lsb
                c = cover_cnt.get(lsb, 0)
                if c == 0:
                    return False
                if c == 1:
                    pi, idx = cover_opt[lsb]
                    chosen[pi] = idx
                    if bt(used_mask | p_masks[pi][idx], rem_pieces - {pi}):
                        return True
                    del chosen[pi]
                    return False

        nrem = rem_pieces - {best_pi}
        for idx in best_opts:
            chosen[best_pi] = idx
            if bt(used_mask | p_masks[best_pi][idx], nrem):
                return True
            del chosen[best_pi]
        return False

    ok = bt(0, set(range(n_pieces)))
    assert ok, "Polyform Foundry unsolvable!"
    parts = []
    for pi, pid in enumerate(pids):
        _, cells = placements[pid][chosen[pi]]
        parts.append(f"{pid}:{','.join(f'{x}.{y}' for x, y in cells)}")
    return "|".join(parts)

@register("Single-Pass Itinerary")
def solve_single_pass_itinerary(spec, obs):
    data = obs[0]["json"]
    costs = data["costs"]
    N = len(costs)
    prereq = [0] * N
    for a, b in data["precedence"]:
        prereq[b] |= (1 << a)

    # Nodes 1..N-2 are intermediate (M = N - 2 bits, shifted by 0..M-1 representing nodes 1..N-2)
    M = N - 2
    full_mid = (1 << M) - 1
    end = N - 1
    INF = 10**18

    # Forward DP? No, backward DP on (mid_mask, u) where u in 0..N-2!
    # Wait: mid_mask covers visited nodes among 1..N-2 (always includes 0 implicitly, excludes end).
    # dp[mid_mask][u] = min cost to complete from u (already visited {0} U mid_mask) to end.
    dp = [[INF] * (N - 1) for _ in range(1 << M)]
    # Base case: mid_mask == full_mid -> go directly to end
    for u in range(N - 1):
        if costs[u][end] is not None:
            dp[full_mid][u] = costs[u][end]

    # Precompute mid-bit prereq masks (node 0 is always visited, end is never a prereq for intermediate)
    mid_pre = [0] * N
    for v in range(N):
        mp = 0
        for a in range(1, N - 1):
            if (prereq[v] >> a) & 1:
                mp |= (1 << (a - 1))
        mid_pre[v] = mp

    for mask in range(full_mid - 1, -1, -1):
        # Compute which unvisited intermediate nodes v are legal next steps from mask
        avail = []
        for v in range(1, N - 1):
            bit = 1 << (v - 1)
            if not (mask & bit) and (mask & mid_pre[v]) == mid_pre[v]:
                avail.append((v, mask | bit))
        if not avail:
            continue
        row = dp[mask]
        # Only u = 0 (if mask == 0) or u in mask (1..N-2)
        if mask == 0:
            us = [0]
        else:
            us = [u for u in range(1, N - 1) if (mask >> (u - 1)) & 1]
        for u in us:
            cu = costs[u]
            best = INF
            for v, nmask in avail:
                w = cu[v]
                if w is not None:
                    cand = w + dp[nmask][v]
                    if cand < best:
                        best = cand
            row[u] = best

    opt = dp[0][0]
    assert opt < INF, "Single-Pass Itinerary unsolvable!"
    # Forward trace breaking ties numerically (smallest v first)
    path = [0]
    mask = 0
    u = 0
    while mask != full_mid:
        cur = dp[mask][u]
        found_v = None
        for v in range(1, N - 1):
            bit = 1 << (v - 1)
            if not (mask & bit) and (mask & mid_pre[v]) == mid_pre[v]:
                w = costs[u][v]
                if w is not None and w + dp[mask | bit][v] == cur:
                    found_v = v
                    mask |= bit
                    break
        assert found_v is not None
        path.append(found_v)
        u = found_v
    path.append(end)
    return f"{opt}|{','.join(map(str, path))}"

@register("Mixed Radix")
def solve_mixed_radix(spec, obs):
    data = obs[0]["json"]
    bases = data["bases"]
    K = len(bases)
    def to_mr(x):
        ds = []
        for b in bases:
            ds.append(x % b); x //= b
        return ds
    probes = [(to_mr(x), exp) for x, exp in data["probes"]]
    perm = []
    for e in range(K):
        c = next(c for c in range(K) if all(exp[e] == d[c] for d, exp in probes))
        perm.append(c)
    assert len(set(perm)) == K
    can = [0] * K
    for e, val in enumerate(data["target"]):
        can[perm[e]] = val
    res, mul = 0, 1
    for i in range(K):
        res += can[i] * mul
        mul *= bases[i]
    ans = str(res)
    check_sha(ans, data)
    return ans

@register("Walking Survey")
def solve_walking_survey(spec, obs):
    data = obs[0]["json"]
    grid = data["base"]
    H, W = len(grid), len(grid[0])
    moves = data["moves"]
    ob = data["observations"]
    dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    cands = []
    for dmap in itertools.permutations(dirs):
        for r0 in range(H):
            for c0 in range(W):
                r, c = r0, c0
                errs = 1 if grid[r][c] != ob[0] else 0
                ok = True
                for i, mv in enumerate(moves):
                    dr, dc = dmap[mv]
                    r += dr; c += dc
                    if not (0 <= r < H and 0 <= c < W):
                        ok = False; break
                    if grid[r][c] != ob[i + 1]:
                        errs += 1
                        if errs > 12:
                            ok = False; break
                if ok:
                    cands.append((errs, r0, c0, r, c))
    cands.sort()
    for errs, r0, c0, r1, c1 in cands[:20]:
        for ans in (f"{c0},{r0}|{c1},{r1}", f"{r0},{c0}|{r1},{c1}"):
            if hashlib.sha256(ans.encode()).hexdigest() == data["answer_sha256"]:
                return ans
    raise RuntimeError("Walking Survey failed")

@register("Relative Datum")
def solve_relative_datum(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    rc = files["relative-control.json"]
    br = files["beacon-ranges.json"]

    frames = rc["frames"]
    gframe = rc["global_frame"]
    scales = rc["scales"]
    need_ties = rc["genuine_per_pair"]

    # Group ties by unordered frame pair
    pair_ties = {}
    for t in rc["ties"]:
        a, b = t["a"], t["b"]
        pair_ties.setdefault((a, b), []).append((t["id"], t["a_local"], t["b_local"]))
        pair_ties.setdefault((b, a), []).append((t["id"], t["b_local"], t["a_local"]))

    def apply_tf(tf, pt):
        axes, signs, sc, off = tf
        return (
            sc * signs[0] * pt[axes[0]] + off[0],
            sc * signs[1] * pt[axes[1]] + off[1],
            sc * signs[2] * pt[axes[2]] + off[2],
        )

    all_rots = [(ax, sg) for ax in itertools.permutations((0, 1, 2)) for sg in itertools.product((1, -1), repeat=3)]

    tfs = {gframe: ((0, 1, 2), (1, 1, 1), 1, (0, 0, 0))}
    queue = [gframe]
    while queue:
        fa = queue.pop(0)
        tfa = tfs[fa]
        for fb in frames:
            if fb in tfs or (fa, fb) not in pair_ties:
                continue
            tlist = pair_ties[(fa, fb)]
            g_pts = [apply_tf(tfa, a_loc) for _, a_loc, _ in tlist]
            found_b = None
            for sc in scales:
                for ax, sg in all_rots:
                    cnt = Counter()
                    for (gx, gy, gz), (_, _, bl) in zip(g_pts, tlist):
                        rx = sc * sg[0] * bl[ax[0]]
                        ry = sc * sg[1] * bl[ax[1]]
                        rz = sc * sg[2] * bl[ax[2]]
                        cnt[(gx - rx, gy - ry, gz - rz)] += 1
                    off, hits = cnt.most_common(1)[0]
                    if hits == need_ties:
                        found_b = (ax, sg, sc, off)
                        break
                if found_b:
                    break
            if found_b:
                tfs[fb] = found_b
                queue.append(fb)

    assert len(tfs) == len(frames), f"Only recovered {len(tfs)}/{len(frames)} frames"

    bad_ties = sorted(
        t["id"] for t in rc["ties"]
        if apply_tf(tfs[t["a"]], t["a_local"]) != apply_tf(tfs[t["b"]], t["b_local"])
    )

    # Convert stations to global coords
    stations = [(s["id"], apply_tf(tfs[s["frame"]], s["local"]), s["squared_range"]) for s in br["stations"]]
    lo, hi = br["bounds"]
    need_gen = br["genuine_ranges"]

    # RANSAC trilateration to find ALL coherent beacons (true=17, false=15)
    rng = random.Random(26)
    beacons = {}  # X -> set of station IDs
    for _ in range(10000):
        sub = rng.sample(stations, 4)
        p0, r0 = sub[0][1], sub[0][2]
        n0 = p0[0]**2 + p0[1]**2 + p0[2]**2
        A = []
        b = []
        for k in range(1, 4):
            pk, rk = sub[k][1], sub[k][2]
            nk = pk[0]**2 + pk[1]**2 + pk[2]**2
            A.append([2 * (pk[0] - p0[0]), 2 * (pk[1] - p0[1]), 2 * (pk[2] - p0[2])])
            b.append(nk - n0 - (rk - r0))
        try:
            sol = np.linalg.solve(np.array(A, float), np.array(b, float))
        except np.linalg.LinAlgError:
            continue
        xi = tuple(int(round(v)) for v in sol)
        if xi in beacons:
            continue
        if not all(lo <= c <= hi for c in xi):
            continue
        hits = {sid for sid, p, r2 in stations if (xi[0]-p[0])**2 + (xi[1]-p[1])**2 + (xi[2]-p[2])**2 == r2}
        if len(hits) >= 10:
            beacons[xi] = hits
            if len(beacons) >= 2 and any(len(h) == need_gen for h in beacons.values()):
                break

    true_X, true_hits = next((x, h) for x, h in beacons.items() if len(h) == need_gen)
    bad_ranges = sorted(sid for sid, _, _ in stations if sid not in true_hits)
    return f"{true_X[0]},{true_X[1]},{true_X[2]}|{','.join(bad_ties)}|{','.join(bad_ranges)}"

@register("Matching Vault")
def solve_matching_vault(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    lr = files["left-register.json"]["records"]
    rr_d = files["right-register.json"]
    rr = rr_d["records"]
    cal = rr_d["calibration"]
    D = len(cal[0][0])

    perm, signs, offs = [], [], []
    for e in range(D):
        best = None
        for c in range(D):
            for s in (1, -1):
                cnt = Counter(r[e] - s * l[c] for l, r in cal)
                off, hits = cnt.most_common(1)[0]
                if best is None or hits > best[0]:
                    best = (hits, c, s, off)
        perm.append(best[1]); signs.append(best[2]); offs.append(best[3])
    assert len(set(perm)) == D

    need_agree = D - rr_d["record_faults_per_signature"]
    pairs = []
    for lrec in sorted(lr, key=lambda x: x["id"]):
        ls = lrec["signature"]
        exp_r = [signs[e] * ls[perm[e]] + offs[e] for e in range(D)]
        matches = [rrec["id"] for rrec in rr if sum(1 for a, b in zip(exp_r, rrec["signature"]) if a == b) >= need_agree]
        assert len(matches) == 1, f"Left {lrec['id']} matches: {matches}"
        pairs.append(f"{lrec['id']}:{matches[0]}")
    return ",".join(pairs)

@register("Scarred Inscription")
def solve_scarred_inscription(spec, obs):
    data = obs[0]["json"]
    alpha = data["alphabet"]
    L = data["original_length"]

    def align_to_cand(copy, cand):
        if len(copy) == L + 1:
            # Try deleting 1 char
            best = None
            for i in range(L + 1):
                s = copy[:i] + copy[i + 1:]
                d = sum(1 for a, b in zip(s, cand) if a != b)
                if best is None or d < best[0]:
                    best = (d, list(s))
            return best[1]
        elif len(copy) == L - 1:
            # Try inserting 1 None wildcard
            best = None
            for i in range(L):
                s = list(copy[:i]) + [None] + list(copy[i:])
                d = sum(1 for a, b in zip(s, cand) if a is not None and a != b)
                if best is None or d < best[0]:
                    best = (d, s)
            return best[1]
        else:
            return list(copy)

    def reconstruct_one(rec):
        copies = rec["copies"]
        tcrc = rec["crc32"]
        # Seed candidates from deleting 1 char of first len-(L+1) copy (or inserting placeholder in len-(L-1) copy)
        seeds = []
        for cp in copies:
            if len(cp) == L + 1:
                seeds = [cp[:i] + cp[i + 1:] for i in range(L + 1)]
                break
        if not seeds:
            cp = copies[0]
            seeds = [cp[:i] + "?" + cp[i:] for i in range(L)]

        for seed in seeds:
            cand = seed
            for _ in range(3):
                aligned = [align_to_cand(cp, cand) for cp in copies]
                cons = []
                for pos in range(L):
                    cnt = Counter(al[pos] for al in aligned if al[pos] is not None)
                    cons.append(cnt.most_common(1)[0][0])
                cand = "".join(cons)
                if (zlib.crc32(cand.encode("ascii")) & 0xffffffff) == tcrc:
                    return cand
            # Try 1-char substitutions on converged consensus just in case
            for pos in range(L):
                for ch in alpha:
                    if ch == cand[pos]: continue
                    c2 = cand[:pos] + ch + cand[pos + 1:]
                    if (zlib.crc32(c2.encode("ascii")) & 0xffffffff) == tcrc:
                        return c2
        raise RuntimeError(f"Scarred Inscription failed for index {rec['index']}")

    recs = sorted(data["records"], key=lambda r: r["index"])
    return "".join(reconstruct_one(r) for r in recs)

@register("Phantom Choir: Detuned Pilot")
def solve_phantom_choir(spec, obs):
    items = by_name(obs)
    card = items["receiver-card.json"]["json"]

    def load_diff_wav(b64_str):
        raw = base64.b64decode(b64_str)
        with wave.open(io.BytesIO(raw), "rb") as w:
            sr = w.getframerate()
            nch = w.getnchannels()
            arr = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape((-1, nch)).astype(float)
        return sr, arr[:, 0] - arr[:, 1]

    sr, p_diff = load_diff_wav(items["pilot.wav"]["base64"])
    sr2, r_diff = load_diff_wav(items["receiver.wav"]["base64"])
    assert sr == sr2

    # Measure exact burst lengths in pilot.wav
    thresh = np.max(np.abs(p_diff)) * 0.02
    nz = np.abs(p_diff) > thresh
    # Bridge small zero-crossing gaps (up to 25 samples) using dilation then trim exact endpoints
    sm = np.convolve(nz.astype(int), np.ones(25, dtype=int), mode="same") > 0
    edges = np.diff(np.concatenate(([0], sm.astype(int), [0])))
    starts = np.where(edges == 1)[0]
    ends = np.where(edges == -1)[0]
    burst_lens = []
    for s, e in zip(starts, ends):
        sub_nz = np.where(nz[s:e])[0]
        if len(sub_nz) > 50:
            # Exact burst start/end might have 1-2 samples near zero at edges, round to nearest exact common factor
            burst_lens.append((int(s + sub_nz[0]), int(s + sub_nz[-1] + 1)))
    assert len(burst_lens) == 2, f"Expected 2 pilot bursts, got {burst_lens}"
    est_d0 = burst_lens[0][1] - burst_lens[0][0]
    est_d1 = burst_lens[1][1] - burst_lens[1][0]
    nom_d0, nom_d1 = card["nominal_pilot_samples"]
    alpha_est = 0.5 * (est_d0 / nom_d0 + est_d1 / nom_d1)

    # Also find exact receiver signal span to refine (d0, d1) and s0
    r_thresh = np.max(np.abs(r_diff)) * 0.02
    r_nz = np.where(np.abs(r_diff) > r_thresh)[0]
    est_r_start = int(r_nz[0])

    # Search integer (d0, d1) within +-6 of (est_d0, est_d1) preserving ratio d0/nom_d0 == d1/nom_d1 (or close)
    alpha = round(alpha_est * 400) / 400.0
    d_cands = []
    for dd0 in range(est_d0 - 6, est_d0 + 7):
        a_cand = dd0 / nom_d0
        dd1 = round(nom_d1 * a_cand)
        if abs(dd1 - est_d1) <= 6:
            d_cands.append((abs(dd0 - est_d0) + abs(dd1 - est_d1), dd0, dd1, a_cand))
    d_cands.sort()

    astr = card["alphabet"]
    low_nom = card["low_nominal_hz"]
    high_nom = card["high_nominal_hz"]
    sync = card["sync"]
    plen = card["payload_symbols"]
    tot_syms = len(sync) + plen + 7
    s_lo, s_hi = card["start_interval"]

    def tone_en(seg, freqs):
        t = np.arange(len(seg)) / sr
        s = seg * np.hanning(len(seg))
        return [float(np.dot(s, np.cos(2 * np.pi * f * t))**2 + np.dot(s, np.sin(2 * np.pi * f * t))**2) for f in freqs]

    for _, d0_base, d1_base, a_val in d_cands:
        low_act = [f / a_val for f in low_nom]
        high_act = [f / a_val for f in high_nom]
        for dur_a, dur_b in ((d0_base, d1_base), (d1_base, d0_base)):
            tot_len = sum(dur_a if i % 2 == 0 else dur_b for i in range(tot_syms))
            if est_r_start + tot_len > len(r_diff) + 40:
                continue
            for s0 in range(max(s_lo, est_r_start - 20), min(s_hi + 1, est_r_start + 21), 2):
                if s0 + tot_len > len(r_diff):
                    continue
                pos = s0
                ok = True
                for i in range(len(sync)):
                    dur = dur_a if i % 2 == 0 else dur_b
                    m = dur // 10
                    seg = r_diff[pos + m : pos + dur - m]
                    ri = int(np.argmax(tone_en(seg, low_act)))
                    ci = int(np.argmax(tone_en(seg, high_act)))
                    if astr[ri * len(high_nom) + ci] != sync[i]:
                        ok = False; break
                    pos += dur
                if not ok:
                    continue
                pos = s0
                dec = []
                for i in range(tot_syms):
                    dur = dur_a if i % 2 == 0 else dur_b
                    m = dur // 10
                    seg = r_diff[pos + m : pos + dur - m]
                    ri = int(np.argmax(tone_en(seg, low_act)))
                    ci = int(np.argmax(tone_en(seg, high_act)))
                    dec.append(astr[ri * len(high_nom) + ci])
                    pos += dur
                ds = "".join(dec)
                msg = ds[len(sync) : len(sync) + plen]
                cv = 0
                for ch in ds[len(sync) + plen :]:
                    cv = cv * 32 + astr.index(ch)
                if cv == (zlib.crc32(msg.encode("ascii")) & 0xffffffff):
                    return msg
    raise RuntimeError("Phantom Choir failed")

@register("Residue Chronicle")
def solve_residue_chronicle(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    cap = files["captures.json"]
    cal = files["channel-calibration.json"]
    fpc = cal["faults_per_channel"]

    ch_info = {}
    for ch in cal["channels"]:
        cid = ch["channel"]
        P = ch["modulus"]
        tvs = ch["test_vectors"]
        found = None
        for i in range(len(tvs)):
            x1, y1 = tvs[i]
            for j in range(i + 1, len(tvs)):
                x2, y2 = tvs[j]
                if (x1 - x2) % P == 0: continue
                g = ((y1 - y2) * pow((x1 - x2) % P, -1, P)) % P
                if g == 0: continue
                b = (y1 - g * x1) % P
                if sum(1 for x, y in tvs if (g * x + b) % P != y) == fpc:
                    found = (P, g, b); break
            if found: break
        assert found is not None, f"Calibration failed for {cid}"
        ch_info[cid] = found

    # Recover residues r_i = X mod P_i
    residues = []
    for rec in cap["records"]:
        cid = rec["channel"]
        P, g, b = ch_info[cid]
        r = ((rec["captured"] - b) * pow(g, -1, P)) % P
        residues.append((cid, P, r))

    bit_limit = cap["bit_limit"]
    max_val = 1 << bit_limit
    n_faults = cap["faults"]
    exp_sha = cap["sha256"]
    n_bytes = (bit_limit + 7) // 8

    # Find minimum subset size k such that product of k smallest primes > max_val
    sorted_ps = sorted(P for _, P, _ in residues)
    prod = 1
    k_need = 0
    for p in sorted_ps:
        prod *= p
        k_need += 1
        if prod > max_val:
            break

    rng = random.Random(29)
    for _ in range(50000):
        sub = rng.sample(residues, k_need)
        val, mod = 0, 1
        for _, P, r in sub:
            t = ((r - val) * pow(mod, -1, P)) % P
            val += t * mod
            mod *= P
        if val >= max_val:
            continue
        bad = [cid for cid, P, r in residues if val % P != r]
        if len(bad) == n_faults:
            if hashlib.sha256(val.to_bytes(n_bytes, "big")).hexdigest() == exp_sha:
                return f"{val}|{','.join(sorted(bad))}"

    raise RuntimeError("Residue Chronicle failed")

@register("Meridian Ash: Broken Datum")
def solve_meridian_ash(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    cp = files["control-points.json"]
    sv = files["surveys.json"]
    scales = cp["scales"]
    vpf = cp["valid_per_frame"]

    by_frame = {}
    for t in cp["ties"]:
        by_frame.setdefault(t["frame"], []).append(t)

    def apply2(tf, pt):
        swap, sx, sy, sc, ox, oy = tf
        x, y = (pt[1], pt[0]) if swap else (pt[0], pt[1])
        return (sc * sx * x + ox, sc * sy * y + oy)

    tfs = {}
    for fr, tlist in by_frame.items():
        found = None
        for swap in (False, True):
            for sx in (1, -1):
                for sy in (1, -1):
                    for sc in scales:
                        cnt = Counter()
                        for t in tlist:
                            x, y = (t["local"][1], t["local"][0]) if swap else (t["local"][0], t["local"][1])
                            gx, gy = t["global"]
                            cnt[(gx - sc * sx * x, gy - sc * sy * y)] += 1
                        (ox, oy), hits = cnt.most_common(1)[0]
                        if hits == vpf:
                            found = (swap, sx, sy, sc, ox, oy); break
                    if found: break
                if found: break
            if found: break
        assert found is not None, f"Meridian Ash failed for frame {fr}"
        tfs[fr] = found

    bad_ties = sorted(t["id"] for t in cp["ties"] if apply2(tfs[t["frame"]], t["local"]) != tuple(t["global"]))

    stations = [(s["id"], apply2(tfs[s["frame"]], s["local"]), s["square_range"]) for s in sv["stations"]]
    lim = sv["limit"]
    need = sv["valid_ranges"]
    rng = random.Random(30)
    true_xy = None
    true_hits = None
    for _ in range(30000):
        sub = rng.sample(stations, 3)
        p0, r0 = sub[0][1], sub[0][2]
        n0 = p0[0]**2 + p0[1]**2
        p1, r1 = sub[1][1], sub[1][2]
        p2, r2 = sub[2][1], sub[2][2]
        a11, a12 = 2 * (p1[0] - p0[0]), 2 * (p1[1] - p0[1])
        a21, a22 = 2 * (p2[0] - p0[0]), 2 * (p2[1] - p0[1])
        det = a11 * a22 - a12 * a21
        if det == 0: continue
        b1 = p1[0]**2 + p1[1]**2 - n0 - (r1 - r0)
        b2 = p2[0]**2 + p2[1]**2 - n0 - (r2 - r0)
        nx = b1 * a22 - a12 * b2
        ny = a11 * b2 - b1 * a21
        if nx % det != 0 or ny % det != 0: continue
        x, y = nx // det, ny // det
        if not (-lim <= x <= lim and -lim <= y <= lim): continue
        hits = {sid for sid, p, r2 in stations if (x - p[0])**2 + (y - p[1])**2 == r2}
        if len(hits) == need:
            true_xy, true_hits = (x, y), hits
            break

    assert true_xy is not None, "Meridian Ash beacon not found"
    bad_ranges = sorted(sid for sid, _, _ in stations if sid not in true_hits)
    return f"{true_xy[0]},{true_xy[1]}|{','.join(bad_ties)}|{','.join(bad_ranges)}"

@register("Fragmented Seating")
def solve_fragmented_seating(spec, obs):
    import z3
    data = obs[0]["json"]
    names = data["names"]
    N = len(names)
    s = z3.Solver()
    pos = {nm: z3.Int(f"p_{i}") for i, nm in enumerate(names)}
    for nm in names:
        s.add(pos[nm] >= 0, pos[nm] < N)
    s.add(z3.Distinct(*[pos[nm] for nm in names]))
    for c in data["constraints"]:
        pa, pb, k, v = pos[c["a"]], pos[c["b"]], c["kind"], c.get("value")
        diff = z3.If(pa >= pb, pa - pb, pb - pa)
        if k == "distance":
            s.add(diff == v)
        elif k == "before":
            s.add(pa < pb)
        elif k == "parity":
            s.add((diff % 2) == v)
        elif k == "gap":
            s.add(diff >= v)
        else:
            raise ValueError(f"Unknown constraint kind: {k}")
    assert s.check() == z3.sat, "Fragmented Seating unsat!"
    m = s.model()
    slots = [None] * N
    for nm in names:
        slots[m[pos[nm]].as_long()] = nm
    return ",".join(slots)

@register("Archive of Echoes: Broken Directory")
def solve_archive_of_echoes(spec, obs):
    items = by_name(obs)
    card = items["directory-card.json"]["json"]
    n_blocks = card["blocks"]
    term_crc = card["terminal_crc32"]
    exp_sha = card["archive_sha256"]

    def try_decode(raw, rev):
        if len(raw) < 8: return None
        if rev == "A":
            ptag, ord_, plen, crc = struct.unpack_from("<BBHI", raw, 0)
        else:
            crc, ord_, ptag, plen = struct.unpack_from(">IBBH", raw, 0)
        if len(raw) != 8 + plen or plen % 2 != 0 or ord_ >= 8:
            return None
        w = (ptag ^ (ord_ * 29)) & 0xFF
        unw = bytes(b ^ w for b in raw[8:])
        exp = bytearray()
        for i in range(0, plen, 2):
            if rev == "A":
                cnt, val = unw[i], unw[i + 1]
            else:
                val, cnt = unw[i], unw[i + 1]
            if cnt == 0:
                return None
            exp.extend([val] * cnt)
        pt = bytearray(len(exp))
        prev = 0
        for i, b in enumerate(exp):
            p = b ^ prev
            pt[i] = p
            prev = p
        pt_b = bytes(pt)
        if (zlib.crc32(pt_b) & 0xffffffff) != crc:
            return None
        return (ptag, ord_, crc, pt_b)

    by_key = {}  # (ord, ptag) -> list of (fid, crc, pt_b)
    all_nodes = []
    for nm, item in items.items():
        if nm == "directory-card.json": continue
        raw = base64.b64decode(item["base64"])
        for rev in ("A", "B"):
            dec = try_decode(raw, rev)
            if dec is not None:
                ptag, ord_, crc, pt_b = dec
                node = (nm, ptag, ord_, crc, pt_b)
                by_key.setdefault((ord_, ptag), []).append(node)
                all_nodes.append(node)

    # Precompute backward reachability: can_reach[step][(ord, ptag)] = True if there is a path of length n_blocks - step ending at term_crc
    can_reach = [set() for _ in range(n_blocks + 1)]
    # At step n_blocks - 1, we need a block with ord == (n_blocks - 1)%8 and crc == term_crc
    last_ord = (n_blocks - 1) % 8
    for nm, ptag, ord_, crc, pt_b in all_nodes:
        if ord_ == last_ord and crc == term_crc:
            can_reach[n_blocks - 1].add((ord_, ptag))
    for step in range(n_blocks - 2, -1, -1):
        ord_s = step % 8
        nxt_ord = (step + 1) % 8
        for nm, ptag, ord_, crc, pt_b in all_nodes:
            if ord_ == ord_s and (nxt_ord, crc & 0xFF) in can_reach[step + 1]:
                can_reach[step].add((ord_, ptag))

    found = None
    used_fids = set()
    chain_pts = []

    def dfs(step, ptag):
        nonlocal found
        if found is not None: return
        ord_s = step % 8
        if (ord_s, ptag) not in can_reach[step]:
            return
        for nm, _, _, crc, pt_b in by_key.get((ord_s, ptag), ()):
            if nm in used_fids: continue
            if step == n_blocks - 1:
                if crc == term_crc:
                    full = b"".join(chain_pts) + pt_b
                    if hashlib.sha256(full).hexdigest() == exp_sha:
                        found = full
                        return
            else:
                used_fids.add(nm)
                chain_pts.append(pt_b)
                dfs(step + 1, crc & 0xFF)
                chain_pts.pop()
                used_fids.remove(nm)
                if found is not None: return

    dfs(0, 0)
    assert found is not None, "Archive of Echoes failed!"
    return found.decode("ascii")

@register("Split Codeword")
def solve_split_codeword(spec, obs):
    data = obs[0]["json"]
    P = data["p"]
    pts = data["observations"]
    # Parse degree and faults from spec
    m_d = re.search(r"degree-(\w+)", spec)
    m_f = re.search(r"(\w+) sample residues are false", spec)
    words = {"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12}
    deg = int(m_d.group(1)) if m_d.group(1).isdigit() else words[m_d.group(1).lower()]
    faults = int(m_f.group(1)) if m_f.group(1).isdigit() else words[m_f.group(1).lower()]

    rng = random.Random(32)
    for _ in range(10000):
        sub = rng.sample(pts, deg)
        A = [[pow(x, k, P) for k in range(deg)] for x, _ in sub]
        b = [(y - pow(x, deg, P)) % P for x, y in sub]
        sol = solve_mod(A, b, P)
        if sol is None: continue
        coeffs = sol + [1]
        bad = sum(1 for x, y in pts if eval_poly(coeffs, x, P) != y % P)
        if bad == faults:
            roots = [r for r in range(P) if eval_poly(coeffs, r, P) == 0]
            if len(roots) == deg:
                ans = ",".join(map(str, roots))
                check_sha(ans, data)
                return ans
    raise RuntimeError("Split Codeword failed")

@register("Coupled Placement")
def solve_coupled_placement(spec, obs):
    from scipy.optimize import linear_sum_assignment
    data = obs[0]["json"]
    dist = data["distance"]
    place = data["placement"]
    inter = data["interaction"]
    N = len(place)
    INF = 10**12

    # Order instruments by fewest legal sites, then highest total interaction
    allowed = [[s for s in range(N) if place[i][s] is not None] for i in range(N)]
    order = sorted(range(N), key=lambda i: (len(allowed[i]), -sum(inter[i])))
    # Reindex into `order`
    P_m = [[place[order[i]][s] if place[order[i]][s] is not None else INF for s in range(N)] for i in range(N)]
    W_m = [[inter[order[i]][order[j]] for j in range(N)] for i in range(N)]
    D_m = dist

    # Compute an initial upper bound using randomized greedy + 2-opt swaps
    def eval_assign(ass):
        c = sum(P_m[i][ass[i]] for i in range(N))
        for i in range(N):
            for j in range(i + 1, N):
                c += W_m[i][j] * D_m[ass[i]][ass[j]]
        return c

    best_cost = INF
    best_ass = None
    rng = random.Random(32)
    # Find feasible assignments via backtracking / random restarts + 2-opt
    for _ in range(40):
        # random feasible assignment
        ass = [-1] * N
        used = [False] * N
        def rand_fe(idx):
            if idx == N: return True
            opts = [s for s in range(N) if not used[s] and P_m[idx][s] < INF]
            rng.shuffle(opts)
            for s in opts:
                ass[idx] = s; used[s] = True
                if rand_fe(idx + 1): return True
                used[s] = False; ass[idx] = -1
            return False
        if not rand_fe(0): continue
        cur_c = eval_assign(ass)
        improved = True
        while improved:
            improved = False
            for i in range(N):
                for j in range(i + 1, N):
                    si, sj = ass[i], ass[j]
                    if P_m[i][sj] >= INF or P_m[j][si] >= INF: continue
                    ass[i], ass[j] = sj, si
                    nc = eval_assign(ass)
                    if nc < cur_c:
                        cur_c = nc; improved = True
                    else:
                        ass[i], ass[j] = si, sj
        if cur_c < best_cost:
            best_cost = cur_c; best_ass = list(ass)

    # Branch and Bound with Gilmore-Lawler lower bound!
    ass = [-1] * N
    used = [False] * N

    # Track lin_cost[i][s] = P_m[i][s] + sum_{assigned j} W_m[i][j] * D_m[s][ass[j]]
    lin = [list(P_m[i]) for i in range(N)]

    def glb_lower_bound(depth, cur_cost):
        rem_i = list(range(depth, N))
        rem_s = [s for s in range(N) if not used[s]]
        m = len(rem_i)
        if m == 0:
            return cur_cost
        if m == 1:
            return cur_cost + lin[rem_i[0]][rem_s[0]]
        # Build m x m cost matrix with GLB quadratic term
        mat = np.zeros((m, m), dtype=np.int64)
        # Pre-sort interaction weights for each remaining instrument
        w_sorted = [sorted((W_m[i][j] for j in rem_i if j != i), reverse=True) for i in rem_i]
        # Pre-sort distances for each remaining site
        d_sorted = [sorted(D_m[s][t] for t in rem_s if t != s) for s in rem_s]
        for a, i in enumerate(rem_i):
            ws = w_sorted[a]
            li = lin[i]
            for b, s in enumerate(rem_s):
                base = li[s]
                if base >= INF:
                    mat[a, b] = INF
                else:
                    # 0.5 * dot(ws, d_sorted[b]) -> keep integer by multiplying by 2
                    ds = d_sorted[b]
                    q_term = 0
                    for wv, dv in zip(ws, ds):
                        q_term += wv * dv
                    mat[a, b] = 2 * base + q_term
        r_ind, c_ind = linear_sum_assignment(mat)
        s2 = int(mat[r_ind, c_ind].sum())
        if s2 >= INF:
            return INF
        return cur_cost + (s2 + 1) // 2  # ceil(s2 / 2) since true cost is integer!

    def bnb(depth, cur_cost):
        nonlocal best_cost, best_ass
        if cur_cost >= best_cost:
            return
        if depth == N:
            best_cost = cur_cost
            best_ass = list(ass)
            return
        if depth <= N - 2:
            if glb_lower_bound(depth, cur_cost) >= best_cost:
                return
        # Order candidate sites for instrument `depth` by current lin[depth][s]
        cands = [(lin[depth][s], s) for s in range(N) if not used[s] and lin[depth][s] < INF]
        cands.sort()
        for inc, s in cands:
            nc = cur_cost + inc
            if nc >= best_cost:
                break
            ass[depth] = s
            used[s] = True
            # Update lin for remaining instruments
            for j in range(depth + 1, N):
                w = W_m[j][depth]
                if w:
                    lj = lin[j]
                    ds = D_m[s]
                    for t in range(N):
                        if not used[t] and lj[t] < INF:
                            lj[t] += w * ds[t]
            bnb(depth + 1, nc)
            for j in range(depth + 1, N):
                w = W_m[j][depth]
                if w:
                    lj = lin[j]
                    ds = D_m[s]
                    for t in range(N):
                        if not used[t] and lj[t] < INF:
                            lj[t] -= w * ds[t]
            used[s] = False
            ass[depth] = -1

    bnb(0, 0)
    assert best_ass is not None
    # Map back from `order` to original instrument indices 0..N-1
    orig_ass = [0] * N
    for idx, orig_i in enumerate(order):
        orig_ass[orig_i] = best_ass[idx]
    return f"{','.join(map(str, orig_ass))}|{best_cost}"

@register("Threefold Budget")
def solve_threefold_budget(spec, obs):
    from scipy.optimize import milp, LinearConstraint, Bounds
    data = obs[0]["json"]
    items = sorted(data["items"], key=lambda it: it["id"])
    budgets = data["budgets"]
    N = len(items)
    D = len(budgets)

    c_obj = np.array([-it["value"] for it in items], dtype=float)
    A = np.array([[it["costs"][d] for it in items] for d in range(D)], dtype=float)
    res = milp(
        c=c_obj,
        integrality=np.ones(N),
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(A, -np.inf, np.array(budgets, dtype=float)),
    )
    assert res.success
    opt_val = int(round(-res.fun))

    # Meet-in-the-middle to find ALL feasible subsets achieving opt_val, then pick lex smallest ID list
    half = N // 2
    B0, B1, B2 = budgets[0], budgets[1], budgets[2]
    left = [(0, 0, 0, 0, ())]
    for i in range(half):
        it = items[i]
        v, (c0, c1, c2), iid = it["value"], it["costs"], it["id"]
        left.extend(
            (lv + v, l0 + c0, l1 + c1, l2 + c2, lids + (iid,))
            for lv, l0, l1, l2, lids in list(left)
            if l0 + c0 <= B0 and l1 + c1 <= B1 and l2 + c2 <= B2
        )
    by_val = {}
    for lv, l0, l1, l2, lids in left:
        by_val.setdefault(lv, []).append((l0, l1, l2, lids))

    right = [(0, 0, 0, 0, ())]
    for i in range(half, N):
        it = items[i]
        v, (c0, c1, c2), iid = it["value"], it["costs"], it["id"]
        right.extend(
            (rv + v, r0 + c0, r1 + c1, r2 + c2, rids + (iid,))
            for rv, r0, r1, r2, rids in list(right)
            if r0 + c0 <= B0 and r1 + c1 <= B1 and r2 + c2 <= B2
        )

    best_ids = None
    for rv, r0, r1, r2, rids in right:
        need = opt_val - rv
        if need in by_val:
            for l0, l1, l2, lids in by_val[need]:
                if l0 + r0 <= B0 and l1 + r1 <= B1 and l2 + r2 <= B2:
                    comb = lids + rids  # already sorted because items sorted by id!
                    if best_ids is None or comb < best_ids:
                        best_ids = comb
    assert best_ids is not None
    return f"{opt_val}|{','.join(best_ids)}"

@register("Violet Transit: Curfew Network")
def solve_violet_transit(spec, obs):
    net = obs[0]["json"]
    nodes = net["nodes"]
    start_node, end_node = nodes[0], nodes[-1]
    cp0, cp1 = net["checkpoints"]
    max_e, max_r, deadline = net["energy"], net["risk"], net["deadline"]
    p_col, p_disc, chg_fee = net["permit_color"], net["permit_discount"], net["change_fee"]

    adj = {n: [] for n in nodes}
    all_cols = set()
    for eid, u, v, toll, dur, eng, rsk, col, per, ph, span in net["edges"]:
        adj[u].append((eid, v, toll, dur, eng, rsk, col, per, ph, span))
        all_cols.add(col)
    full_colm = sum(1 << c for c in all_cols)

    init_cp = 1 if start_node == cp0 else 0
    init_vs = 1 if start_node == cp0 else 0
    st0 = (start_node, init_cp, 0, -1, init_vs)
    pq = [(0, 0, (start_node,), "", 0, 0, st0)]
    settled = {}
    best_goal = None

    while pq:
        cost, t, seq, vid, eng, rsk, st = heapq.heappop(pq)
        if best_goal is not None and (cost, t, seq, vid) > best_goal:
            break
        node, cps, colm, lcol, vs = st

        plist = settled.get(st)
        if plist:
            dom = False
            for pc, pt, pe, pr in plist:
                if pe <= eng and pr <= rsk and pt <= t:
                    if pc < cost or (pc == cost and pt < t):
                        dom = True; break
            if dom: continue
            plist.append((cost, t, eng, rsk))
        else:
            settled[st] = [(cost, t, eng, rsk)]

        if node == end_node and cps == 2 and colm == full_colm and vs == 2:
            cand = (cost, t, seq, vid)
            if best_goal is None or cand < best_goal:
                best_goal = cand
            continue

        for eid, v, toll, dur, de, dr, col, per, ph, span in adj[node]:
            ne, nr = eng + de, rsk + dr
            if ne > max_e or nr > max_r: continue
            rem = (t - ph) % per
            dep = t if rem < span else (t + per - rem)
            nt = dep + dur
            if nt > deadline: continue
            fee = chg_fee if (lcol != -1 and col != lcol) else 0
            ncps = cps
            if ncps == 0 and v == cp0: ncps = 1
            elif ncps == 1 and v == cp1: ncps = 2
            ncolm = colm | (1 << col)

            # Option 1: don't use voucher
            nvs1 = 1 if (vs == 0 and v == cp0) else vs
            nc1 = cost + toll + fee
            if best_goal is None or nc1 <= best_goal[0]:
                heapq.heappush(pq, (nc1, nt, seq + (v,), vid, ne, nr, (v, ncps, ncolm, col, nvs1)))

            # Option 2: use voucher if holding and matching permit_color
            if vs == 1 and col == p_col:
                nc2 = cost + max(0, toll - p_disc) + fee
                if best_goal is None or nc2 <= best_goal[0]:
                    heapq.heappush(pq, (nc2, nt, seq + (v,), eid, ne, nr, (v, ncps, ncolm, col, 2)))

    assert best_goal is not None, "Violet Transit failed!"
    cost, arrival, seq, vid = best_goal
    return f"{'>'.join(seq)}|{vid}|{cost}|{arrival}"

@register("Drift Register")
def solve_drift_register(spec, obs):
    data = obs[0]["json"]
    by_dev = {}
    for c in data["calibration"]:
        by_dev.setdefault(c["device"], []).append((c["reference"], c["raw"]))
    gains = data["gain_options"]
    b_lo, b_hi = data["bias_bounds"]
    p_lo, p_hi = data["step_period_bounds"]
    bad_k = data["bad_per_device"]

    params = {}
    for dev, clist in sorted(by_dev.items()):
        found = None
        for g in gains:
            for p in range(p_lo, p_hi + 1):
                cnt = Counter(raw - g * ref - (ref // p) for ref, raw in clist)
                bias, hits = cnt.most_common(1)[0]
                if len(clist) - hits == bad_k and b_lo <= bias <= b_hi:
                    found = (g, bias, p); break
            if found: break
        assert found is not None, f"Drift Register failed on {dev}"
        params[dev] = found

    ev_list = []
    for ev in data["events"]:
        g, b, p = params[ev["device"]]
        raw = ev["raw"]
        t_est = ((raw - b) * p) // (g * p + 1)
        t_found = None
        for t in range(t_est - 5, t_est + 6):
            if g * t + b + (t // p) == raw:
                t_found = t; break
        assert t_found is not None, f"Failed to invert event {ev}"
        ev_list.append((t_found, ev["id"]))

    ev_list.sort()
    ids_str = ",".join(eid for _, eid in ev_list)
    cal_str = ";".join(f"{dev}:{params[dev][0]},{params[dev][1]},{params[dev][2]}" for dev in sorted(params))
    return f"{ids_str}|{cal_str}"

@register("Lane Permutation")
def solve_lane_permutation(spec, obs):
    items = by_name(obs)
    card = items["card.json"]["json"]
    W = card["width"]
    cal = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card["calibration"]]
    perm, mask = [], []
    for e in range(W):
        best = None
        for c in range(W):
            cnt = Counter(b[e] ^ a[c] for a, b in cal)
            m_val, hits = cnt.most_common(1)[0]
            if best is None or hits > best[0]:
                best = (hits, c, m_val)
        perm.append(best[1]); mask.append(best[2])
    assert len(set(perm)) == W

    lanes = [base64.b64decode(items[f"lanes/{e}.bin"]["base64"]) for e in range(W)]
    nwords = len(lanes[0])
    out = bytearray()
    for wi in range(nwords):
        word = bytearray(W)
        for e in range(W):
            word[perm[e]] = lanes[e][wi] ^ mask[e]
        out.extend(word)
    arch = bytes(out[:card["size"]])
    assert hashlib.sha256(arch).hexdigest() == card["archive_sha256"]
    m = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    cnt, off = int(m.group(1)), int(m.group(2))
    return arch[off : off + cnt].decode("ascii")

@register("Cipher Cages")
def solve_cipher_cages(spec, obs):
    import z3
    data = obs[0]["json"]
    N = data["size"]
    s = z3.Solver()
    cells = [z3.Int(f"c_{i}") for i in range(N * N)]
    for c in cells:
        s.add(c >= 1, c <= N)
    for r in range(N):
        s.add(z3.Distinct(*[cells[r * N + c] for c in range(N)]))
    for c in range(N):
        s.add(z3.Distinct(*[cells[r * N + c] for r in range(N)]))
    for cage in data["cages"]:
        s.add(z3.Sum([cells[idx] for idx in cage["cells"]]) == cage["sum"])
    for idx, val in data["givens"]:
        s.add(cells[idx] == val)
    assert s.check() == z3.sat, "Cipher Cages unsat!"
    m = s.model()
    return "".join(str(m[cells[i]].as_long()) for i in range(N * N))

@register("Mosaic of Salt: Damaged Tesserae")
def solve_mosaic_of_salt(spec, obs):
    items = by_name(obs)
    card = items["mural-card.json"]["json"]
    N = card["size"]
    anchor_id = card["anchor"]
    thresh = card["threshold"]

    def parse_ppm(b64_str):
        raw = base64.b64decode(b64_str)
        # Parse P6 header (skip comments)
        idx = 0
        tokens = []
        while len(tokens) < 4:
            while idx < len(raw) and raw[idx:idx+1] in (b" ", b"\t", b"\n", b"\r"):
                idx += 1
            if raw[idx:idx+1] == b"#":
                while idx < len(raw) and raw[idx:idx+1] != b"\n":
                    idx += 1
                continue
            start = idx
            while idx < len(raw) and raw[idx:idx+1] not in (b" ", b"\t", b"\n", b"\r"):
                idx += 1
            tokens.append(raw[start:idx].decode("ascii"))
        assert tokens[0] == "P6"
        w, h, mv = int(tokens[1]), int(tokens[2]), int(tokens[3])
        idx += 1  # single whitespace after maxval
        return np.frombuffer(raw[idx : idx + w * h * 3], dtype=np.uint8).reshape((h, w, 3))

    tile_ids = []
    edges = []  # edges[ti][e] = (L, 3) int16 array for e in 0:T, 1:R, 2:B, 3:L (clockwise)
    dark = []   # dark[ti][e] = bool
    for nm in sorted(items.keys()):
        if nm == "mural-card.json": continue
        tid = os.path.splitext(os.path.basename(nm))[0]
        img = parse_ppm(items[nm]["base64"])
        H, W, _ = img.shape
        eT = img[0, 1:W-1].astype(np.int16)
        eR = img[1:H-1, W-1].astype(np.int16)
        eB = img[H-1, W-2:0:-1].astype(np.int16)
        eL = img[H-2:0:-1, 0].astype(np.int16)
        es = [eT, eR, eB, eL]
        ds = [bool(np.max(e) <= 6) for e in es]
        tile_ids.append(tid)
        edges.append(es)
        dark.append(ds)

    T = len(tile_ids)
    assert T == N * N
    # Precompute compatibility: compat[ti1][e1][ti2][e2] = True if dist(e1, rev(e2)) <= thresh and neither dark
    # Group oriented tiles by (dark_T, dark_R, dark_B, dark_L) signature!
    # For each tile ti and rotation k (CW quarter turns): side s uses orig edge (s - k) % 4
    # Precompute for every non-dark (ti, e), set of compatible (ti2, e2)
    compat = [[set() for _ in range(4)] for _ in range(T)]
    for t1 in range(T):
        for e1 in range(4):
            if dark[t1][e1]: continue
            arr1 = edges[t1][e1]
            for t2 in range(T):
                if t1 == t2: continue
                for e2 in range(4):
                    if dark[t2][e2]: continue
                    d = int(np.sum(np.abs(arr1 - edges[t2][e2][::-1])))
                    if d <= thresh:
                        compat[t1][e1].add((t2, e2))

    # Build lists of (ti, k) for each dark-border pattern (dT, dR, dB, dL)
    by_pat = {}
    for ti in range(T):
        for k in range(4):
            pat = tuple(dark[ti][(s - k) % 4] for s in range(4))
            by_pat.setdefault(pat, []).append((ti, k))

    # Index compatible right-neighbors: right_ok[(ti1, k1)][pat_right] = list of (ti2, k2)
    # Index compatible down-neighbors: down_ok[(ti1, k1)][pat_down] = list of (ti2, k2)
    def cell_pat(r, c):
        return (r == 0, c == N - 1, r == N - 1, c == 0)

    # For each (ti, k), its side-1 orig edge is (1-k)%4, side-2 orig edge is (2-k)%4
    # Candidate (ti2, k2) on right needs side-3 orig edge (3-k2)%4 in compat[ti1][(1-k1)%4]
    # Candidate (ti2, k2) below needs side-0 orig edge (0-k2)%4 in compat[ti1][(2-k1)%4]
    right_map = {}
    down_map = {}
    for pat, cands in by_pat.items():
        # map orig edge at side 3 -> list of (ti, k) with this pat
        s3 = {}
        s0 = {}
        for ti, k in cands:
            s3.setdefault((ti, (3 - k) % 4), []).append((ti, k))
            s0.setdefault((ti, (0 - k) % 4), []).append((ti, k))
        for ti1 in range(T):
            for k1 in range(4):
                eR = (1 - k1) % 4
                if not dark[ti1][eR]:
                    rl = []
                    for pair in compat[ti1][eR]:
                        if pair in s3: rl.extend(s3[pair])
                    right_map[(ti1, k1, pat)] = rl
                eB = (2 - k1) % 4
                if not dark[ti1][eB]:
                    dl = []
                    for pair in compat[ti1][eB]:
                        if pair in s0: dl.extend(s0[pair])
                    down_map[(ti1, k1, pat)] = dl

    anchor_ti = tile_ids.index(anchor_id)
    anchor_ks = [k for k in range(4) if tuple(dark[anchor_ti][(s - k) % 4] for s in range(4)) == cell_pat(0, 0)]
    assert len(anchor_ks) == 1
    anchor_k = anchor_ks[0]

    grid = [[None] * N for _ in range(N)]
    used = [False] * T
    grid[0][0] = (anchor_ti, anchor_k)
    used[anchor_ti] = True

    def bt(pos):
        if pos == T:
            return True
        r, c = divmod(pos, N)
        pat = cell_pat(r, c)
        if r == 0:
            lti, lk = grid[r][c - 1]
            opts = right_map.get((lti, lk, pat), ())
        elif c == 0:
            uti, uk = grid[r - 1][c]
            opts = down_map.get((uti, uk, pat), ())
        else:
            lti, lk = grid[r][c - 1]
            uti, uk = grid[r - 1][c]
            opts_r = right_map.get((lti, lk, pat), ())
            opts_d = set(down_map.get((uti, uk, pat), ()))
            opts = [x for x in opts_r if x in opts_d]

        for ti, k in opts:
            if used[ti]: continue
            used[ti] = True
            grid[r][c] = (ti, k)
            if bt(pos + 1):
                return True
            used[ti] = False
            grid[r][c] = None
        return False

    assert bt(1), "Mosaic of Salt unsolvable!"
    return ",".join(f"{tile_ids[grid[r][c][0]]}:{grid[r][c][1]}" for r in range(N) for c in range(N))

@register("Sable Grammar: Fractured Dialects")
def solve_sable_grammar(spec, obs):
    data = obs[0]["json"]
    examples = data["examples"]
    queries = data["queries"]

    tenses = sorted({ex["gloss"][5] for ex in examples if ex["gloss"][5] != "?"})
    # 1. Identify word order (pos -> role in {'S', 'V', 'O'}) for each tense
    # Role gloss keys: S -> (g[0], g[1]), V -> g[2], O -> (g[3], g[4])
    def role_key(g, role):
        if role == "S": return None if g[0] == "?" or g[1] == "?" else (g[0], g[1])
        if role == "V": return None if g[2] == "?" else g[2]
        if role == "O": return None if g[3] == "?" or g[4] == "?" else (g[3], g[4])

    tense_order = {}  # tense -> tuple of 3 roles e.g. ('V', 'S', 'O')
    for t in tenses:
        texs = [(ex["utterance"].split(), ex["gloss"]) for ex in examples if ex["gloss"][5] == t]
        # Score each role-pos pair by how consistently a word maps to a single gloss key
        best_perm = None
        for perm in itertools.permutations(("S", "V", "O")):
            conflicts = 0
            for pos, role in enumerate(perm):
                w2k = {}
                for ws, g in texs:
                    k = role_key(g, role)
                    if k is None: continue
                    w = ws[pos]
                    if w in w2k and w2k[w] != k:
                        conflicts += 1
                    else:
                        w2k[w] = k
            if best_perm is None or conflicts < best_perm[0]:
                best_perm = (conflicts, perm)
        assert best_perm[0] == 0, f"Tense {t} order conflicts: {best_perm}"
        tense_order[t] = best_perm[1]

    def lcp(strs):
        if not strs: return ""
        p = strs[0]
        for s in strs[1:]:
            i = 0
            while i < len(p) and i < len(s) and p[i] == s[i]: i += 1
            p = p[:i]
            if not p: break
        return p

    def lcs(strs):
        return lcp([s[::-1] for s in strs])[::-1]

    # 2. Infer verb tense affixes (prefix, suffix) per tense and verb stem -> verb gloss
    verb_affix = {}  # tense -> (pref, suff)
    vstem_to_gloss = {}
    for t in tenses:
        vpos = tense_order[t].index("V")
        vwords = [ex["utterance"].split()[vpos] for ex in examples if ex["gloss"][5] == t]
        vp = lcp(vwords)
        vs = lcs(vwords)
        verb_affix[t] = (vp, vs)
        for ex in examples:
            if ex["gloss"][5] == t and ex["gloss"][2] != "?":
                w = ex["utterance"].split()[vpos]
                stem = w[len(vp) : len(w) - len(vs) if vs else len(w)]
                if stem in vstem_to_gloss:
                    assert vstem_to_gloss[stem] == ex["gloss"][2]
                vstem_to_gloss[stem] = ex["gloss"][2]

    # 3. Infer subject and object role affixes (prefix, suffix)
    subj_words, obj_words = [], []
    for ex in examples:
        t = ex["gloss"][5]
        if t not in tense_order: continue
        ws = ex["utterance"].split()
        subj_words.append(ws[tense_order[t].index("S")])
        obj_words.append(ws[tense_order[t].index("O")])

    sp, ss = lcp(subj_words), lcs(subj_words)
    op, os_ = lcp(obj_words), lcs(obj_words)

    def strip_aff(w, p, s):
        return w[len(p) : len(w) - len(s) if s else len(w)]

    # Build role-stripped noun forms -> (noun, number)
    nf_to_nn = {}
    noun_forms = {}  # (noun, num) -> set of role-stripped forms
    for ex in examples:
        t = ex["gloss"][5]
        if t not in tense_order: continue
        ws = ex["utterance"].split()
        g = ex["gloss"]
        for role, p, s, gi_n, gi_num in (("S", sp, ss, 0, 1), ("O", op, os_, 3, 4)):
            w = ws[tense_order[t].index(role)]
            nf = strip_aff(w, p, s)
            if g[gi_n] != "?" and g[gi_num] != "?":
                nn = (g[gi_n], g[gi_num])
                if nf in nf_to_nn:
                    assert nf_to_nn[nf] == nn
                nf_to_nn[nf] = nn
                noun_forms.setdefault(nn, set()).add(nf)

    # Infer singular (one) and regular plural (many) affixes on role-stripped noun forms!
    one_forms = [nf for nf, (noun, num) in nf_to_nn.items() if num == "one"]
    one_p, one_s = lcp(one_forms), lcs(one_forms)
    stem_to_noun = {}
    noun_to_stem = {}
    for nf, (noun, num) in nf_to_nn.items():
        if num == "one":
            st = strip_aff(nf, one_p, one_s)
            stem_to_noun[st] = noun
            noun_to_stem[noun] = st

    # Find regular plural affix (many_p, many_s) by comparing known (noun, one) stem with (noun, many) form
    reg_pl_affixes = Counter()
    for nf, (noun, num) in nf_to_nn.items():
        if num == "many" and noun in noun_to_stem:
            st = noun_to_stem[noun]
            idx = nf.find(st)
            if idx != -1:
                reg_pl_affixes[(nf[:idx], nf[idx + len(st):])] += 1
    many_p, many_s = reg_pl_affixes.most_common(1)[0][0]
    # Also harvest any noun stem seen ONLY in regular plural form!
    for nf, (noun, num) in nf_to_nn.items():
        if num == "many" and nf.startswith(many_p) and nf.endswith(many_s):
            st = strip_aff(nf, many_p, many_s)
            if st not in stem_to_noun and noun not in noun_to_stem:
                stem_to_noun[st] = noun
                noun_to_stem[noun] = st

    def decode_noun(nf):
        if nf in nf_to_nn:
            return nf_to_nn[nf]
        # Try regular plural first (often longer suffix like -vor vs -il)
        if nf.startswith(many_p) and nf.endswith(many_s):
            st = strip_aff(nf, many_p, many_s)
            if st in stem_to_noun:
                return (stem_to_noun[st], "many")
        if nf.startswith(one_p) and nf.endswith(one_s):
            st = strip_aff(nf, one_p, one_s)
            if st in stem_to_noun:
                return (stem_to_noun[st], "one")
        return None

    # Decode each query
    out_glosses = []
    for q in queries:
        ws = q.split()
        cands = []
        for t in tenses:
            ord_t = tense_order[t]
            vw = ws[ord_t.index("V")]
            sw = ws[ord_t.index("S")]
            ow = ws[ord_t.index("O")]
            vp, vs = verb_affix[t]
            if not (vw.startswith(vp) and vw.endswith(vs)): continue
            if not (sw.startswith(sp) and sw.endswith(ss)): continue
            if not (ow.startswith(op) and ow.endswith(os_)): continue
            vstem = strip_aff(vw, vp, vs)
            if vstem not in vstem_to_gloss: continue
            sn = decode_noun(strip_aff(sw, sp, ss))
            on = decode_noun(strip_aff(ow, op, os_))
            if sn is None or on is None: continue
            cands.append(f"{sn[0]}-{sn[1]}-{vstem_to_gloss[vstem]}-{on[0]}-{on[1]}-{t}")
        assert len(cands) == 1, f"Query {q!r} candidates: {cands}"
        out_glosses.append(cands[0])
    return "|".join(out_glosses)

@register("Interference Spectrum")
def solve_interference_spectrum(spec, obs):
    from scipy.optimize import milp, LinearConstraint, Bounds
    data = obs[0]["json"]
    edges = data["edges"]
    costs = data["costs"]
    N = len(costs)
    K = len(costs[0])

    # 1. Find exact optimal cost with HiGHS MILP
    nvars = N * K
    c_obj = np.array([costs[v][c] for v in range(N) for c in range(K)], dtype=float)
    rows_A = []
    lb = []
    ub = []
    # Each vertex picks exactly 1 channel
    for v in range(N):
        r = np.zeros(nvars)
        r[v * K : (v + 1) * K] = 1.0
        rows_A.append(r); lb.append(1.0); ub.append(1.0)
    # Adjacent vertices differ
    for u, v in edges:
        for c in range(K):
            r = np.zeros(nvars)
            r[u * K + c] = 1.0
            r[v * K + c] = 1.0
            rows_A.append(r); lb.append(0.0); ub.append(1.0)
    A_mat = np.array(rows_A)
    res = milp(c=c_obj, integrality=np.ones(nvars), bounds=Bounds(0, 1),
               constraints=LinearConstraint(A_mat, lb, ub))
    assert res.success
    opt_cost = int(round(res.fun))

    # 2. Lexicographically smallest vertex-order channel vector achieving exact opt_cost!
    # Fix vertex v = 0..N-1 sequentially by trying channel c = 0..K-1 with cost <= opt_cost
    # Using fast DFS in vertex order 0..N-1 with cost == opt_cost pruning!
    adj = [set() for _ in range(N)]
    for u, v in edges:
        adj[u].add(v); adj[v].add(u)

    # Precompute min cost per vertex for suffix lower bound
    min_vc = [min(costs[v]) for v in range(N)]
    assign = [-1] * N

    def dfs(v, cur_cost):
        if v == N:
            return cur_cost == opt_cost
        # Compute admissible lower bound for remaining vertices v..N-1
        rem_lb = 0
        for u in range(v, N):
            forb = {assign[nb] for nb in adj[u] if nb < v}
            av = [costs[u][c] for c in range(K) if c not in forb]
            if not av:
                return False
            rem_lb += min(av)
        if cur_cost + rem_lb > opt_cost:
            return False
        forb_v = {assign[nb] for nb in adj[v] if nb < v}
        for c in range(K):
            if c in forb_v: continue
            assign[v] = c
            if dfs(v + 1, cur_cost + costs[v][c]):
                return True
        assign[v] = -1
        return False

    assert dfs(0, 0), "Interference Spectrum lex DFS failed!"
    return f"{opt_cost}|{''.join(map(str, assign))}"

@register("Numbered Shares")
def solve_numbered_shares(spec, obs):
    data = obs[0]["json"]
    P = data["p"]
    shares = data["shares"]
    # Build (f1, f2) -> x lookup for x in 1..100
    pos_map = {((x * x + 17 * x + 9) % P, (x * x * x + 3 * x) % P): x for x in range(1, 101)}
    pts = [(pos_map[(a, b)], y) for a, b, y in shares]

    m_d = re.search(r"degree-(\d+)", spec)
    deg = int(m_d.group(1))
    m_f = re.search(r"with (\w+) altered", spec)
    words = {"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12}
    faults = int(m_f.group(1)) if m_f.group(1).isdigit() else words[m_f.group(1).lower()]

    rng = random.Random(37)
    for _ in range(10000):
        sub = rng.sample(pts, deg + 1)
        A = [[pow(x, k, P) for k in range(deg + 1)] for x, _ in sub]
        b = [y for _, y in sub]
        sol = solve_mod(A, b, P)
        if sol is None: continue
        bad = sum(1 for x, y in pts if eval_poly(sol, x, P) != y)
        if bad == faults:
            ans = ",".join(map(str, sol))
            check_sha(ans, data)
            return ans
    raise RuntimeError("Numbered Shares failed")

@register("Signed Road Register")
def solve_signed_road_register(spec, obs):
    data = obs[0]["json"]
    edges = data["constraints"]
    nodes = sorted({u for u, v, _ in edges} | {v for u, v, _ in edges})
    m_f = re.search(r"Exactly (\w+) extra constraints are false", spec)
    words = {"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10}
    faults = int(m_f.group(1)) if m_f.group(1).isdigit() else words[m_f.group(1).lower()]

    rng = random.Random(38)
    for _ in range(5000):
        shuf = list(edges)
        rng.shuffle(shuf)
        adj = {n: [] for n in nodes}
        parent = {n: n for n in nodes}
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for u, v, d in shuf:
            ru, rv = find(u), find(v)
            if ru != rv:
                parent[ru] = rv
                adj[u].append((v, d))
                adj[v].append((u, -d))
        pos = {nodes[0]: 0}
        q = [nodes[0]]
        while q:
            u = q.pop()
            for v, d in adj[u]:
                if v not in pos:
                    pos[v] = pos[u] + d
                    q.append(v)
        if len(pos) != len(nodes): continue
        bad = sum(1 for u, v, d in edges if pos[v] - pos[u] != d)
        if bad == faults:
            asc = sorted(nodes, key=lambda n: pos[n])
            for cand in (",".join(asc), ",".join(reversed(asc))):
                if hashlib.sha256(cand.encode()).hexdigest() == data["answer_sha256"]:
                    return cand
    raise RuntimeError("Signed Road Register failed")

@register("Two Half-Rounds")
def solve_two_half_rounds(spec, obs):
    data = obs[0]["json"]
    probes = data["probes"]
    for hi_is_L in (True, False):
        F, G = {}, {}
        ok = True
        for x, y in probes:
            L0, R0 = ((x >> 4) & 15, x & 15) if hi_is_L else (x & 15, (x >> 4) & 15)
            L1, R1 = ((y >> 4) & 15, y & 15) if hi_is_L else (y & 15, (y >> 4) & 15)
            fv = L0 ^ L1
            gv = R0 ^ R1
            if (R0 in F and F[R0] != fv) or (L1 in G and G[L1] != gv):
                ok = False; break
            F[R0] = fv; G[L1] = gv
        if not ok: continue
        dec = []
        ok2 = True
        for y in data["target"]:
            L1, R1 = ((y >> 4) & 15, y & 15) if hi_is_L else (y & 15, (y >> 4) & 15)
            if L1 not in G: ok2 = False; break
            R0 = R1 ^ G[L1]
            if R0 not in F: ok2 = False; break
            L0 = L1 ^ F[R0]
            dec.append((L0 << 4) | R0 if hi_is_L else (R0 << 4) | L0)
        if not ok2: continue
        try:
            ans = bytes(dec).decode("ascii")
            if hashlib.sha256(ans.encode()).hexdigest() == data["answer_sha256"]:
                return ans
        except UnicodeDecodeError:
            pass
    raise RuntimeError("Two Half-Rounds failed")

@register("Hidden Dendrite")
def solve_hidden_dendrite(spec, obs):
    data = obs[0]["json"]
    leaves = data["leaves"]
    by_pair = {}
    for a, b, h in data["replicates"]:
        key = (a, b) if a < b else (b, a)
        by_pair.setdefault(key, []).append(h)

    dist = {}
    edges = []
    for (a, b), hs in by_pair.items():
        h_val, cnt = Counter(hs).most_common(1)[0]
        dist[(a, b)] = h_val
        dist[(b, a)] = h_val
        edges.append((h_val, a, b))

    edges.sort()
    parent = {l: l for l in leaves}
    cluster = {l: [l] for l in leaves}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    merges = []
    for h, a, b in edges:
        ra, rb = find(a), find(b)
        if ra == rb: continue
        # Verify ultrametric consistency across C1 x C2
        for u in cluster[ra]:
            for v in cluster[rb]:
                assert dist[(u, v)] == h
        parent[rb] = ra
        cluster[ra] = sorted(cluster[ra] + cluster[rb])
        merges.append((h, list(cluster[ra])))

    assert len(merges) == len(leaves) - 1
    merges.sort(key=lambda x: x[0])
    return ";".join(f"{h}:{','.join(ls)}" for h, ls in merges)

@register("Projective Alphabet")
def solve_projective_alphabet(spec, obs):
    data = obs[0]["json"]
    P = data["p"]
    probes = data["probes"]
    m_f = re.search(r"(\w+) calibration entries are false", spec)
    words = {"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12}
    faults = int(m_f.group(1)) if m_f.group(1).isdigit() else words[m_f.group(1).lower()]

    def eval_mob(a, b, c, d, x):
        if x == P:
            return P if c == 0 else (a * pow(c, -1, P)) % P
        den = (c * x + d) % P
        if den == 0:
            return P
        return ((a * x + b) * pow(den, -1, P)) % P

    fin_probes = [(x, y) for x, y in probes if x != P and y != P]
    rng = random.Random(40)
    found = None
    for _ in range(10000):
        sub = rng.sample(fin_probes, 3)
        # Try c = 1 first (almost always nonzero), else c = 0, d = 1
        for c_fix, d_fix in ((1, None), (0, 1)):
            if d_fix is None:
                # a*x + b - d*y = x*y
                A = [[x, 1, (-y) % P] for x, y in sub]
                rhs = [(x * y) % P for x, y in sub]
                sol = solve_mod(A, rhs, P)
                if sol is None: continue
                a, b, d = sol
                c = 1
            else:
                # a*x + b = y (only needs 2 points, check 3rd)
                x1, y1 = sub[0]; x2, y2 = sub[1]
                if x1 == x2: continue
                a = ((y1 - y2) * pow((x1 - x2) % P, -1, P)) % P
                b = (y1 - a * x1) % P
                c, d = 0, 1
            if (a * d - b * c) % P == 0:
                continue
            bad = sum(1 for x, y in probes if eval_mob(a, b, c, d, x) != y)
            if bad == faults:
                found = (a, b, c, d)
                break
        if found:
            break

    assert found is not None, "Projective Alphabet failed!"
    a, b, c, d = found
    # Inverse map: x = (d*y - b) / (-c*y + a)
    ia, ib, ic, id_ = d % P, (-b) % P, (-c) % P, a % P
    dec = [eval_mob(ia, ib, ic, id_, y) for y in data["target"]]
    ans = bytes(dec).decode("ascii")
    check_sha(ans, data)
    return ans

@register("Red Dispatch: Shared Rig")
def solve_red_dispatch(spec, obs):
    from scipy.optimize import milp, LinearConstraint, Bounds
    data = obs[0]["json"]
    jobs = data["jobs"]
    crews = data["crews"]
    fees = data["fees"]
    init_tr = data["initial_travel"]
    tr_t = data["transfer_time"]
    tr_f = data["transfer_fee"]
    tr_chg = data["travel_charge"]

    C = len(crews)
    J = len(jobs)
    # Sort crew indices by crew ID
    crew_order = sorted(range(C), key=lambda ci: crews[ci]["id"])
    # Build all feasible ordered pairs (j1, j2) per crew in crew_order
    crew_opts = []
    max_tick = 0
    for ci in crew_order:
        rdy = crews[ci]["ready"]
        opts = []
        for j1 in range(J):
            f1_fee = fees[ci][j1]
            if f1_fee is None: continue
            jb1 = jobs[j1]
            s1 = max(jb1["earliest"], rdy + init_tr[ci][j1])
            fin1 = s1 + jb1["duration"]
            if fin1 > jb1["latest_finish"]: continue
            for j2 in range(J):
                if j2 == j1: continue
                f2_fee = fees[ci][j2]
                if f2_fee is None: continue
                jb2 = jobs[j2]
                s2 = max(jb2["earliest"], fin1 + tr_t[j1][j2])
                fin2 = s2 + jb2["duration"]
                if fin2 > jb2["latest_finish"]: continue
                rig_mask = 0
                if jb1["equipment"]:
                    for t in range(s1, fin1): rig_mask |= (1 << t)
                if jb2["equipment"]:
                    for t in range(s2, fin2): rig_mask |= (1 << t)
                if fin2 > max_tick: max_tick = fin2
                cost = f1_fee + f2_fee + tr_f[j1][j2] + init_tr[ci][j1] * tr_chg
                tmask = (1 << j1) | (1 << j2)
                # Lex key for ordered pair: (jb1['id'], jb2['id'])
                opts.append((jb1["id"], jb2["id"], cost, tmask, rig_mask, j1, j2))
        opts.sort()
        crew_opts.append(opts)

    # 1. Solve exact min cost with HiGHS MILP
    var_offsets = []
    tot_vars = 0
    for opts in crew_opts:
        var_offsets.append(tot_vars)
        tot_vars += len(opts)

    c_obj = np.zeros(tot_vars, dtype=float)
    rows_A = []
    lbs = []
    ubs = []

    # Crew constraints: each crew picks 1 option
    for c_idx, opts in enumerate(crew_opts):
        r = np.zeros(tot_vars)
        off = var_offsets[c_idx]
        for k, op in enumerate(opts):
            c_obj[off + k] = op[2]
            r[off + k] = 1.0
        rows_A.append(r); lbs.append(1.0); ubs.append(1.0)

    # Job constraints: each job covered once
    for j in range(J):
        r = np.zeros(tot_vars)
        for c_idx, opts in enumerate(crew_opts):
            off = var_offsets[c_idx]
            for k, op in enumerate(opts):
                if (op[3] >> j) & 1:
                    r[off + k] = 1.0
        rows_A.append(r); lbs.append(1.0); ubs.append(1.0)

    # Rig constraints: at most 1 crew uses rig at each integer tick t
    for t in range(max_tick + 1):
        r = np.zeros(tot_vars)
        any_nz = False
        for c_idx, opts in enumerate(crew_opts):
            off = var_offsets[c_idx]
            for k, op in enumerate(opts):
                if (op[4] >> t) & 1:
                    r[off + k] = 1.0
                    any_nz = True
        if any_nz:
            rows_A.append(r); lbs.append(0.0); ubs.append(1.0)

    res = milp(c=c_obj, integrality=np.ones(tot_vars), bounds=Bounds(0, 1),
               constraints=LinearConstraint(np.array(rows_A), lbs, ubs))
    assert res.success
    opt_cost = int(round(res.fun))

    # 2. Lexicographically smallest ordered-pair vector in crew ID order achieving exact opt_cost!
    # Suffix minimum cost per crew for pruning
    min_c = [min(op[2] for op in opts) for opts in crew_opts]
    suf_min = [0] * (C + 1)
    for i in range(C - 1, -1, -1):
        suf_min[i] = suf_min[i + 1] + min_c[i]

    chosen = [None] * C
    def dfs(c_idx, cur_cost, used_jobs, used_rig):
        if cur_cost + suf_min[c_idx] > opt_cost:
            return False
        if c_idx == C:
            return cur_cost == opt_cost
        # Crew options are ALREADY sorted lexicographically by (jb1_id, jb2_id)!
        for op in crew_opts[c_idx]:
            j1_id, j2_id, cost, tmask, rig_mask, _, _ = op
            if (used_jobs & tmask) or (used_rig & rig_mask):
                continue
            if cur_cost + cost + suf_min[c_idx + 1] > opt_cost:
                continue
            chosen[c_idx] = (j1_id, j2_id)
            if dfs(c_idx + 1, cur_cost + cost, used_jobs | tmask, used_rig | rig_mask):
                return True
        return False

    assert dfs(0, 0, 0, 0), "Red Dispatch lex DFS failed!"
    parts = [f"{crews[crew_order[i]]['id']}:{chosen[i][0]}>{chosen[i][1]}" for i in range(C)]
    parts.append(str(opt_cost))
    return "|".join(parts)

@register("Balanced Severance")
def solve_balanced_severance(spec, obs):
    from scipy.optimize import milp, LinearConstraint, Bounds
    data = obs[0]["json"]
    V = data["vertices"]
    L_sz = data["left_size"]
    edges = data["edges"]
    quotas = data["quotas"]
    E = len(edges)
    nvars = V + E

    c_obj = np.zeros(nvars, dtype=float)
    for ei, (u, v, w) in enumerate(edges):
        c_obj[V + ei] = float(w)

    rows_A = []
    lbs = []
    ubs = []

    # x_0 = 1
    r = np.zeros(nvars); r[0] = 1.0
    rows_A.append(r); lbs.append(1.0); ubs.append(1.0)
    # sum x_v = L_sz
    r = np.zeros(nvars); r[:V] = 1.0
    rows_A.append(r); lbs.append(float(L_sz)); ubs.append(float(L_sz))
    # Quotas
    for q in quotas:
        r = np.zeros(nvars)
        for v in q["vertices"]: r[v] = 1.0
        rows_A.append(r); lbs.append(float(q["left_count"])); ubs.append(float(q["left_count"]))
    # Edge cut linearizations: z_e >= x_u - x_v  and  z_e >= x_v - x_u
    for ei, (u, v, w) in enumerate(edges):
        r1 = np.zeros(nvars); r1[V + ei] = 1.0; r1[u] = -1.0; r1[v] = 1.0
        rows_A.append(r1); lbs.append(0.0); ubs.append(np.inf)
        r2 = np.zeros(nvars); r2[V + ei] = 1.0; r2[u] = 1.0; r2[v] = -1.0
        rows_A.append(r2); lbs.append(0.0); ubs.append(np.inf)

    A_mat = np.array(rows_A)
    integrality = np.array([1] * V + [0] * E)
    res = milp(c=c_obj, integrality=integrality, bounds=Bounds(0, 1),
               constraints=LinearConstraint(A_mat, lbs, ubs))
    assert res.success
    opt_cut = int(round(res.fun))

    # Lexicographically smallest ascending left vertex vector: greedily try fixing x_v = 1 for v = 1..V-1
    # while requiring total cut <= opt_cut
    cut_row = c_obj.copy()
    A_lex = np.vstack([A_mat, cut_row])
    lb_lex = list(lbs) + [0.0]
    ub_lex = list(ubs) + [float(opt_cut) + 1e-6]
    var_lb = np.zeros(nvars)
    var_ub = np.ones(nvars)
    var_lb[0] = 1.0

    # Check if initial solution already has no smaller lex possible? Just fix v = 1..V-1 sequentially!
    left_set = [0]
    cur_sol = [int(round(res.x[i])) for i in range(V)]
    for v in range(1, V):
        if len(left_set) == L_sz:
            var_ub[v] = 0.0
            continue
        if cur_sol[v] == 1:
            # Already 1 in a valid optimal solution consistent with all prior locks!
            var_lb[v] = 1.0
            left_set.append(v)
            continue
        # Test if x_v = 1 is feasible with cut <= opt_cut
        var_lb[v] = 1.0
        r_test = milp(c=np.zeros(nvars), integrality=integrality, bounds=Bounds(var_lb, var_ub),
                      constraints=LinearConstraint(A_lex, lb_lex, ub_lex))
        if r_test.success:
            left_set.append(v)
            cur_sol = [int(round(r_test.x[i])) for i in range(V)]
        else:
            var_lb[v] = 0.0
            var_ub[v] = 0.0

    assert len(left_set) == L_sz
    # Verify exact cut cost
    ls = set(left_set)
    chk_cut = sum(w for u, v, w in edges if (u in ls) != (v in ls))
    assert chk_cut == opt_cut
    return f"{opt_cut}|{','.join(map(str, left_set))}"

@register("Triangular Function")
def solve_triangular_function(spec, obs):
    data = obs[0]["json"]
    W = data["width"]
    probes = data["probes"]

    # For each bit i = 0..W-1, build monomial basis of degree <= 2 on x_0..x_{i-1}
    # and solve y_i ^ x_i = f_i(x_0..x_{i-1}) over GF(2)
    bit_funcs = []
    for i in range(W):
        # Monomials: () [const], (j,) for j<i, (p, q) for p<q<i
        monos = [()] + [(j,) for j in range(i)] + [(p, q) for p in range(i) for q in range(p + 1, i)]
        nvars = len(monos)
        rows = []
        rhs = []
        for x, y in probes:
            xb = [(x >> b) & 1 for b in range(i)]
            mask = 1  # const bit 0
            idx = 1
            for j in range(i):
                if xb[j]: mask |= (1 << idx)
                idx += 1
            for p in range(i):
                if xb[p]:
                    for q in range(p + 1, i):
                        if xb[q]: mask |= (1 << idx)
                        idx += 1
                else:
                    idx += (i - 1 - p)
            rows.append(mask)
            rhs.append(((y >> i) & 1) ^ ((x >> i) & 1))
        sol = solve_gf2(rows, rhs, nvars)
        assert sol is not None, f"Triangular Function failed at bit {i}"
        active = [monos[k] for k in range(nvars) if (sol >> k) & 1]
        bit_funcs.append(active)

    def invert_word(y):
        x_bits = [0] * W
        for i in range(W):
            val = (y >> i) & 1
            for mono in bit_funcs[i]:
                if len(mono) == 0:
                    val ^= 1
                elif len(mono) == 1:
                    val ^= x_bits[mono[0]]
                else:
                    val ^= (x_bits[mono[0]] & x_bits[mono[1]])
            x_bits[i] = val
        out = 0
        for i in range(W):
            if x_bits[i]: out |= (1 << i)
        return out

    raw = bytearray()
    nbytes = W // 8
    for y in data["target"]:
        x = invert_word(y)
        raw.extend(x.to_bytes(nbytes, "little"))
    while raw and raw[-1] == 0:
        raw.pop()
    ans = raw.decode("ascii")
    check_sha(ans, data)
    return ans

@register("Directory Rollback")
def solve_directory_rollback(spec, obs):
    data = obs[0]["json"]
    fs = {k: bytearray.fromhex(v) for k, v in data["initial"].items()}
    snaps = {}
    for entry in sorted(data["journal"], key=lambda e: e[0]):
        op = entry[1]
        if op == "checkpoint":
            snaps[entry[2]] = {k: bytearray(v) for k, v in fs.items()}
        elif op == "rollback":
            fs = {k: bytearray(v) for k, v in snaps[entry[2]].items()}
        elif op == "rename":
            src, dst = entry[2], entry[3]
            fs[dst] = fs.pop(src)
        elif op == "xor":
            name, off, mask_hex = entry[2], entry[3], entry[4]
            mask = bytes.fromhex(mask_hex)
            buf = fs[name]
            for i, b in enumerate(mask):
                buf[off + i] ^= b
        else:
            raise ValueError(f"Unknown journal op: {op}")
    ans = fs[data["target"]].hex()
    check_sha(ans, data)
    return ans

@register("Copper Ledger: Split Settlement")
def solve_copper_ledger(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    bals = files["balances.json"]
    clr = files["clearing.json"]
    mer = files["merchant.json"]

    # 1. Terminal clock offsets: raw - trusted
    by_term = {}
    for c in clr["clock_calibration"]:
        by_term.setdefault(c["terminal"], []).append(c["raw"] - c["trusted"])
    offsets = {t: Counter(ds).most_common(1)[0][0] for t, ds in by_term.items()}

    # 2. Deduplicate by event ID within each collection
    def dedup(lst):
        seen = {}
        for x in lst:
            if x["id"] not in seen:
                seen[x["id"]] = x
            else:
                assert seen[x["id"]] == x
        return list(seen.values())

    credits = dedup(clr["credits"])
    payments = dedup(mer["events"])
    refunds = dedup(mer["refunds"])
    rates = clr["rates"]

    def conv(rate_id, minor):
        n, d = rates[rate_id]
        return (2 * n * minor + d) // (2 * d)

    # 3. Group and match payments to credits
    pay_groups = {}
    for p in payments:
        sm = conv(p["rate"], p["minor"])
        k = (p["terminal"], p["auth"], p["rate"], sm)
        pay_groups.setdefault(k, []).append(p)

    crd_groups = {}
    for c in credits:
        k = (c["terminal"], c["auth"], c["rate"], c["settled_minor"])
        crd_groups.setdefault(k, []).append(c)

    assert set(pay_groups.keys()) == set(crd_groups.keys())
    bal = dict(bals["opening"])
    pay_info = {}  # pid -> (p, c)

    for k, plist in pay_groups.items():
        clist = crd_groups[k]
        assert len(plist) == len(clist)
        plist.sort(key=lambda p: (p["time"], p["id"]))
        clist.sort(key=lambda c: (c["raw_time"] - offsets[c["terminal"]], c["id"]))
        for p, c in zip(plist, clist):
            ct = c["raw_time"] - offsets[c["terminal"]]
            assert ct in (p["time"], p["time"] + 1), f"Time mismatch: {p['time']} vs {ct}"
            bal[p["source"]] -= p["minor"]
            bal[c["destination"]] += c["settled_minor"]
            pay_info[p["id"]] = (p, c)

    # 4. Apply refunds
    for rf in refunds:
        p, c = pay_info[rf["payment"]]
        bal[p["source"]] += rf["minor"]
        bal[c["destination"]] -= conv(p["rate"], rf["minor"])

    # 5. Diffs
    diffs = []
    for acc in sorted(bals["reported_close"].keys()):
        d = bals["reported_close"][acc] - bal[acc]
        if d != 0:
            diffs.append(f"{acc}:{d}")
    return ",".join(diffs)

@register("Reordered Alphabet")
def solve_reordered_alphabet(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    card = files["card.json"]
    recs = files["records.json"]

    c2std = {}
    for ex in card["examples"]:
        std = base64.b32encode(bytes.fromhex(ex["raw"])).decode("ascii").rstrip("=")
        enc = ex["encoded"]
        assert len(std) == len(enc)
        for ch_e, ch_s in zip(enc, std):
            if ch_e in c2std:
                assert c2std[ch_e] == ch_s
            c2std[ch_e] = ch_s

    valid = {}
    for r in recs:
        if (zlib.crc32(r["content"].encode("ascii")) & 0xffffffff) == r["crc32"]:
            valid[r["order"]] = r["content"]

    joined = "".join(valid[i] for i in sorted(valid))
    std_b32 = "".join(c2std[ch] for ch in joined)
    pad = (-len(std_b32)) % 8
    raw = base64.b32decode(std_b32 + "=" * pad)
    assert len(raw) == card["size"]
    assert hashlib.sha256(raw).hexdigest() == card["archive_sha256"]
    m = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    cnt, off = int(m.group(1)), int(m.group(2))
    return raw[off : off + cnt].decode("ascii")

@register("Ghost Instrument: Coupled Sensors")
def solve_ghost_instrument(spec, obs):
    files = {x["name"]: x["json"] for x in obs}
    cal = files["calibration.json"]
    inst_a = files["instrument-a.json"]
    inst_b = files["instrument-b.json"]

    # 1. Recover B permutation
    D = len(cal["feature_pairs"][0]["canonical"])
    perm_cnt = Counter()
    for fp in cal["feature_pairs"]:
        c, b = fp["canonical"], fp["sensor_b"]
        if set(c) == set(b) and len(set(c)) == D:
            perm_cnt[tuple(c.index(v) for v in b)] += 1
    b_perm = list(perm_cnt.most_common(1)[0][0])

    # 2. Recover gain and bias
    q = cal["quantum"]
    b_lo, b_hi = cal["bias_bounds"]
    gcal = cal["gain_calibration"]
    gfaults = cal["gain_faults"]
    gb_matches = []
    for g in cal["gain_options"]:
        for b in range(b_lo, b_hi + 1):
            bad = sum(1 for pt in gcal if ((g * pt["level"] + b) // q) * q != pt["reading"])
            if bad == gfaults:
                gb_matches.append((g, b))
    assert len(gb_matches) == 1, f"Gain/bias matches: {gb_matches}"
    gain, bias = gb_matches[0]

    # 3. Unpermute B features into canonical order
    rows_a = inst_a["rows"]
    rows_b = inst_b["rows"]
    Xa = np.array([[1] + r["features"] for r in rows_a], dtype=float)
    ya = np.array([r["reading"] for r in rows_a], dtype=float)
    ya_int = np.array([r["reading"] for r in rows_a], dtype=np.int64)
    Xa_int = np.array([[1] + r["features"] for r in rows_a], dtype=np.int64)

    Xb_list = []
    for r in rows_b:
        can = [0] * D
        for bi, ci in enumerate(b_perm):
            can[ci] = r["features"][bi]
        Xb_list.append([1] + can)
    Xb_int = np.array(Xb_list, dtype=np.int64)
    yb_int = np.array([r["reading"] for r in rows_b], dtype=np.int64)

    bad_a_need = inst_a["bad_count"]
    bad_b_need = inst_b["bad_count"]
    n_a = len(rows_a)
    nvars = D + 1

    # RANSAC over A rows
    rng = random.Random(44)
    found = None
    for _ in range(40000):
        idxs = rng.sample(range(n_a), nvars)
        try:
            sol = np.linalg.solve(Xa[idxs], ya[idxs])
        except np.linalg.LinAlgError:
            continue
        ci = np.rint(sol).astype(np.int64)
        if np.max(np.abs(sol - ci)) > 1e-4: continue
        if np.min(ci) < -27 or np.max(ci) > 27: continue
        pred_a = Xa_int @ ci
        bad_a = int(np.sum(pred_a != ya_int))
        if bad_a != bad_a_need:
            continue
        pred_b_raw = Xb_int @ ci
        pred_b_q = ((gain * pred_b_raw + bias) // q) * q
        bad_b = int(np.sum(pred_b_q != yb_int))
        if bad_b == bad_b_need:
            rej_a = [rows_a[i]["id"] for i in range(n_a) if pred_a[i] != ya_int[i]]
            rej_b = [rows_b[i]["id"] for i in range(len(rows_b)) if pred_b_q[i] != yb_int[i]]
            found = (ci.tolist(), sorted(rej_a + rej_b))
            break

    assert found is not None, "Ghost Instrument failed!"
    coeffs, rej_ids = found
    return f"{','.join(map(str, coeffs))}|{','.join(map(str, b_perm))}|{gain},{bias}|{','.join(rej_ids)}"

@register("Interaction Ghost")
def solve_interaction_ghost(spec, obs):
    data = obs[0]["json"]
    F = data["features"]
    B = data["bound"]
    bad_need = data["corrupt_rows"]
    rows = data["rows"]
    N = len(rows)
    y_int = np.array([r["output"] for r in rows], dtype=np.int64)
    y_flt = y_int.astype(float)

    rng = random.Random(45)
    for p in range(F):
        for q in range(p + 1, F):
            X_int = np.array([[1] + r["features"] + [r["features"][p] * r["features"][q]] for r in rows], dtype=np.int64)
            X_flt = X_int.astype(float)
            nvars = F + 2
            for _ in range(1500):
                idxs = rng.sample(range(N), nvars)
                try:
                    sol = np.linalg.solve(X_flt[idxs], y_flt[idxs])
                except np.linalg.LinAlgError:
                    continue
                ci = np.rint(sol).astype(np.int64)
                if np.max(np.abs(sol - ci)) > 1e-4: continue
                if ci[-1] == 0 or np.min(ci) < -B or np.max(ci) > B: continue
                pred = X_int @ ci
                bad = [rows[i]["id"] for i in range(N) if pred[i] != y_int[i]]
                if len(bad) == bad_need:
                    return f"{p},{q}|{','.join(map(str, ci.tolist()))}|{','.join(sorted(bad))}"
    raise RuntimeError("Interaction Ghost failed!")

@register("Sealed Cargo")
def solve_sealed_cargo(spec, obs):
    data = obs[0]["json"]
    ws = data["weights"]
    cap = data["capacity"]
    N = len(ws)
    incomp = [0] * N
    for u, v in data["incompatibilities"]:
        incomp[u] |= (1 << v)
        incomp[v] |= (1 << u)

    # Precompute valid container masks grouped by their lowest set bit
    by_lsb = [[] for _ in range(N)]
    full = (1 << N) - 1
    for m in range(1, full + 1):
        # Check weight and incompatibilities
        w_sum = 0
        ok = True
        mm = m
        while mm:
            b = mm & -mm
            i = b.bit_length() - 1
            mm ^= b
            w_sum += ws[i]
            if w_sum > cap or (incomp[i] & m):
                ok = False; break
        if ok:
            lsb_i = (m & -m).bit_length() - 1
            tup = tuple(i for i in range(N) if (m >> i) & 1)
            by_lsb[lsb_i].append((tup, m))

    # Sort each by_lsb[i] lexicographically by tuple!
    for i in range(N):
        by_lsb[i].sort()

    INF = 10**9
    dp = [INF] * (full + 1)
    dp[0] = 0
    for mask in range(1, full + 1):
        lsb_i = (mask & -mask).bit_length() - 1
        best = INF
        for _, sm in by_lsb[lsb_i]:
            if (sm & mask) == sm:
                v = 1 + dp[mask ^ sm]
                if v < best:
                    best = v
        dp[mask] = best

    opt_cnt = dp[full]
    # Reconstruct lexicographically smallest list of containers!
    containers = []
    mask = full
    while mask:
        lsb_i = (mask & -mask).bit_length() - 1
        cur = dp[mask]
        chosen = None
        for tup, sm in by_lsb[lsb_i]:
            if (sm & mask) == sm and 1 + dp[mask ^ sm] == cur:
                chosen = (tup, sm)
                break
        assert chosen is not None
        containers.append(chosen[0])
        mask ^= chosen[1]

    c_str = ";".join(",".join(map(str, tup)) for tup in containers)
    return f"{opt_cnt}|{c_str}"

@register("Serpentine Film")
def solve_serpentine_film(spec, obs):
    data = obs[0]["json"]
    W = data["width"]
    alpha = data["alphabet"]
    grid = {}
    for y, pix, m17 in data["rows"]:
        mask = m17 ^ 17
        dec = [p ^ mask for p in pix]
        if y % 2 == 1:
            dec.reverse()
        grid[y] = dec
    flat = [grid[y][x] for y in range(len(grid)) for x in range(W)]
    ans = "".join(alpha[flat[i]] for i in data["indices"])
    check_sha(ans, data)
    return ans

@register("Anisotropic Survey")
def solve_anisotropic_survey(spec, obs):
    data = obs[0]["json"]
    base = data["base"]
    plate = [tuple(p) for p in data["unlabelled"]]
    plate_set = set(plate)
    scales = [-6, -5, -4, -3, -2, 2, 3, 4, 5, 6]

    best = None
    for swap in (False, True):
        # Filter good (sx, dx) and (sy, dy) independently first
        good_x = []
        for sx in scales:
            cnt = Counter(px - sx * (y if swap else x) for px, _ in plate for _, x, y in base)
            dx, h = cnt.most_common(1)[0]
            if h >= 18:
                good_x.append((sx, dx))
        good_y = []
        for sy in scales:
            cnt = Counter(py - sy * (x if swap else y) for _, py in plate for _, x, y in base)
            dy, h = cnt.most_common(1)[0]
            if h >= 18:
                good_y.append((sy, dy))
        for sx, dx in good_x:
            for sy, dy in good_y:
                labels = sorted(
                    lbl for lbl, x, y in base
                    if (sx * (y if swap else x) + dx, sy * (x if swap else y) + dy) in plate_set
                )
                if best is None or len(labels) > best[0]:
                    best = (len(labels), labels)

    ans = ",".join(best[1])
    check_sha(ans, data)
    return ans

@register("Perspective Survey")
def solve_perspective_survey(spec, obs):
    from fractions import Fraction
    data = obs[0]["json"]
    ctrl = [(int(x), int(y), Fraction(u), Fraction(v)) for x, y, u, v in data["control"]]
    ph_u, ph_v = Fraction(data["photograph"][0]), Fraction(data["photograph"][1])
    m_c = re.search(r"constant (\d+)", spec)
    C0 = Fraction(int(m_c.group(1)))

    def solve_frac(A, b):
        n = len(b)
        M = [list(A[r]) + [b[r]] for r in range(n)]
        for col in range(n):
            piv = next((r for r in range(col, n) if M[r][col] != 0), None)
            if piv is None: return None
            M[col], M[piv] = M[piv], M[col]
            pv = M[col][col]
            M[col] = [v / pv for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    f = M[r][col]
                    M[r] = [M[r][c] - f * M[col][c] for c in range(n + 1)]
        return [M[r][n] for r in range(n)]

    rng = random.Random(47)
    found = None
    for _ in range(2000):
        sub = rng.sample(ctrl, 4)
        A, b = [], []
        for x, y, u, v in sub:
            fx, fy = Fraction(x), Fraction(y)
            A.append([fx, fy, Fraction(1), Fraction(0), Fraction(0), Fraction(0), -fx * u, -fy * u])
            b.append(C0 * u)
            A.append([Fraction(0), Fraction(0), Fraction(0), fx, fy, Fraction(1), -fx * v, -fy * v])
            b.append(C0 * v)
        sol = solve_frac(A, b)
        if sol is None: continue
        a1, a2, a3, b1, b2, b3, c1, c2 = sol
        bad = 0
        for x, y, u, v in ctrl:
            den = c1 * x + c2 * y + C0
            if den == 0 or (a1 * x + a2 * y + a3) / den != u or (b1 * x + b2 * y + b3) / den != v:
                bad += 1
        if bad <= 5:
            found = sol; break

    assert found is not None, "Perspective Survey failed!"
    a1, a2, a3, b1, b2, b3, c1, c2 = found
    for x in range(1, 20):
        for y in range(1, 20):
            den = c1 * x + c2 * y + C0
            if den != 0 and (a1 * x + a2 * y + a3) / den == ph_u and (b1 * x + b2 * y + b3) / den == ph_v:
                ans = f"{x},{y}"
                check_sha(ans, data)
                return ans
    raise RuntimeError("Perspective Survey target not found!")











































