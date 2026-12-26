import json, hashlib, zlib, struct, base64, itertools, random, subprocess
from collections import Counter, defaultdict
import solvers

SCRATCH = "/home/mikro/.gemini/antigravity/brain/1cc03375-1554-422c-ba7e-6de36e9f19da/scratch"

def solve_binary_lattice(ev):
    c1 = ev[0]["json"]
    W, traces, max_f = c1["width"], c1["traces"], c1["max_faults_per_output_bit"]
    N_tr = len(traces)
    def solve_gf2(xs, ys):
        rows = [(x | (1 << W) | (y << (W + 1))) for x, y in zip(xs, ys)]
        for col in range(W + 1):
            piv = next((i for i in range(col, W + 1) if (rows[i] >> col) & 1), None)
            if piv is None: return None
            rows[col], rows[piv] = rows[piv], rows[col]
            for i in range(W + 1):
                if i != col and ((rows[i] >> col) & 1): rows[i] ^= rows[col]
        return sum((((rows[col] >> (W + 1)) & 1) << col) for col in range(W)), (rows[W] >> (W + 1)) & 1
    rng = random.Random(99)
    M_rows, c_vec = [], 0
    for bit in range(W):
        for _ in range(2000):
            idxs = rng.sample(range(N_tr), W + 1)
            res = solve_gf2([traces[k][0] for k in idxs], [(traces[k][1] >> bit) & 1 for k in idxs])
            if res is None: continue
            m, c = res
            if sum(1 for x, y in traces if (((x & m).bit_count() & 1) ^ c) != ((y >> bit) & 1)) <= max_f:
                M_rows.append(m)
                if c: c_vec |= (1 << bit)
                break
    mat, inv = M_rows[:], [1 << r for r in range(W)]
    for col in range(W):
        piv = next(r for r in range(col, W) if (mat[r] >> col) & 1)
        mat[col], mat[piv] = mat[piv], mat[col]; inv[col], inv[piv] = inv[piv], inv[col]
        for r in range(W):
            if r != col and ((mat[r] >> col) & 1): mat[r] ^= mat[col]; inv[r] ^= inv[col]
    return ",".join(f"{sum(((inv[b] & (y ^ c_vec)).bit_count() & 1) << b for b in range(W)):05x}" for y in c1["capture"])

def dispatch(obj):
    desc = obj.get("description", "")
    ev = obj.get("evidence", [])
    names = {e["name"] for e in ev}
    if "paired-shares.json" in names: return solvers.solve_twin_choirs(ev)
    if "telegraph.json" in names: return solvers.solve_telegraph(ev)
    if "rack-card.json" in names: return solvers.solve_rack_shards(ev)
    if "codec-calibration.json" in names: return solvers.solve_textile_bwt(ev)
    if "clock-register.json" in names: return solvers.solve_clock_register(ev)
    if "known-experiments.json" in names: return solvers.solve_convolutional(ev)
    if "automaton.json" in names: return solvers.solve_latent_channel(ev)
    if "inscriptions.json" in names: return solvers.solve_inscriptions(ev)
    if "alignment.json" in names: return solvers.solve_alignment(ev)
    if "card.json" in names and "records.json" in names: return solvers.solve_base32_export(ev)
    if "card.json" in names and "planes/0.rle" in names: return solvers.solve_bitplane_export(ev)
    if "binary-calibration.json" in names: return solve_binary_lattice(ev)
    if "circular-convolution" in desc: return solvers.solve_circ_conv(ev)
    if "codebook-calibration.json" in names:
        eb2 = {e["name"]: e["json"] for e in ev}
        cap, cal = eb2["capture.json"], eb2["codebook-calibration.json"]
        def h74_enc(nib):
            d3, d2, d1, d0 = (nib>>3)&1, (nib>>2)&1, (nib>>1)&1, nib&1
            return [d3^d2^d0, d3^d1^d0, d3, d2^d1^d0, d2, d1, d0]
        def h74_dec(w):
            w = w[:]
            syn = (w[0]^w[2]^w[4]^w[6]) + 2*(w[1]^w[2]^w[5]^w[6]) + 4*(w[3]^w[4]^w[5]^w[6])
            if syn: w[syn - 1] ^= 1
            return (w[2]<<3)|(w[4]<<2)|(w[5]<<1)|w[6]
        tr = [(h74_enc(nib), ob) for nib, ob in cal["training"]]
        ep, epol = [], []
        for e in range(7):
            _, c, pol = max((sum(1 for cw, ob in tr if ob[e] == (cw[c] ^ pol)), c, pol) for c in range(7) for pol in (0, 1))
            ep.append(c); epol.append(pol)
        t2p = {x["tag"]: x["actual_plane"] for x in cal["plane_tags"]}
        W, bs = cap["word_count"], cap["bits"]
        pba = {t2p[tag]: [int(c) for c in bs[i*W:(i+1)*W]] for i, tag in enumerate(cap["planes"])}
        nibs = []
        for i in range(W):
            cw = [0]*7
            for e in range(7): cw[ep[e]] = pba[e][i] ^ epol[e]
            nibs.append(h74_dec(cw))
        out = bytearray((nibs[i]<<4)|nibs[i+1] for i in range(0, len(nibs), 2))
        msg = bytes(out[:-4])
        assert struct.unpack("!I", out[-4:])[0] == (zlib.crc32(msg) & 0xffffffff)
        return f"{msg.decode('ascii')}|{','.join(map(str, ep))}|{''.join(map(str, epol))}"
    if "logic-samples.json" in names:
        c0 = ev[0]["json"]; examples = c0["examples"]; N_ex = len(examples)
        pairs = [(i, j) for i in range(8) for j in range(i+1, 8)]; MV = 37
        FM = [1 | sum((1<<(1+i)) for i in range(8) if (x>>i)&1) | sum((1<<(9+pi)) for pi,(i,j) in enumerate(pairs) if ((x>>i)&1) and ((x>>j)&1)) for x in range(256)]
        ex_fm = [FM[x] for x, _ in examples]; rng = random.Random(2026); anf = []
        for bit in range(8):
            best = None
            for _ in range(2000):
                idxs = rng.sample(range(N_ex), MV)
                rows = [ex_fm[k] | (((examples[k][1]>>bit)&1)<<MV) for k in idxs]
                ok = True
                for col in range(MV):
                    piv = next((i for i in range(col, MV) if (rows[i]>>col)&1), None)
                    if piv is None: ok = False; break
                    rows[col], rows[piv] = rows[piv], rows[col]
                    for i in range(MV):
                        if i != col and ((rows[i]>>col)&1): rows[i] ^= rows[col]
                if not ok: continue
                sol = sum((((rows[col]>>MV)&1)<<col) for col in range(MV))
                bad = sum(1 for k, (_, y) in enumerate(examples) if ((ex_fm[k]&sol).bit_count()&1) != ((y>>bit)&1))
                if best is None or bad < best[0]: best = (bad, sol)
                if bad <= 6: break
            anf.append(best[1])
        sbox = [sum((((FM[x]&anf[b]).bit_count()&1)<<b) for b in range(8)) for x in range(256)]
        inv = [0]*256
        for x, y in enumerate(sbox): inv[y] = x
        pt = bytes(inv[c] for c in c0["ciphertext"])
        assert (zlib.crc32(pt)&0xffffffff) == c0["crc32"]
        return pt.decode("ascii") + "|" + bytes(sbox).hex()
    if "parity-card.json" in names:
        par = ev[0]["json"]; N = par["width"]*par["width"]
        known = {int(k): v for k, v in par["known"].items()}
        unk = sorted(set(range(N)) - set(known.keys())); ui = {c: i for i, c in enumerate(unk)}; m = len(unk)
        rows = []
        for eq in par["parities"]:
            rhs, rm = eq["parity"], 0
            for c in eq["cells"]:
                if c in known: rhs ^= known[c]
                else: rm |= (1<<ui[c])
            rows.append(rm | (rhs<<m))
        r = 0
        for col in range(m):
            piv = next(i for i in range(r, len(rows)) if (rows[i]>>col)&1)
            rows[r], rows[piv] = rows[piv], rows[r]
            for i in range(len(rows)):
                if i != r and ((rows[i]>>col)&1): rows[i] ^= rows[r]
            r += 1
        sb = dict(known)
        for col in range(m): sb[unk[col]] = (rows[col]>>m)&1
        ans = "".join(str(sb[i]) for i in range(N))
        assert (zlib.crc32(ans.encode("ascii"))&0xffffffff) == par["checksum"]
        return ans
    if "Position fields are x" in desc:
        e = ev[0]["json"]; p2 = e["p"]
        lk = {((x*x+17*x+9)%p2, (x*x*x+3*x)%p2): x for x in range(1, 101)}
        P2 = solvers.bw_decode([lk[(a,b)] for a,b,y in e["shares"]], [y for a,b,y in e["shares"]], 11, 9, p2)
        ans = ",".join(map(str, P2)); assert hashlib.sha256(ans.encode()).hexdigest() == e["answer_sha256"]; return ans
    if "single cycle of 43 labels" in desc:
        e = ev[0]["json"]; inv_p = {pk1: pk for x, pk, pk1 in e["probes"]}
        ans = ",".join(str(inv_p[t]) for t in e["target"]); assert hashlib.sha256(ans.encode()).hexdigest() == e["answer_sha256"]; return ans
    if "fixed bit permutation and XOR mask act on each 32-bit cell" in desc:
        c1 = ev[0]["json"]; probes = c1["probes"]
        xc = [sum((((x>>b)&1)<<k) for k,(x,y) in enumerate(probes)) for b in range(32)]
        yc = [sum((((y>>b)&1)<<k) for k,(x,y) in enumerate(probes)) for b in range(32)]
        mp2 = []
        for ob in range(32):
            best = None
            for ib in range(32):
                m0 = (yc[ob]^xc[ib]).bit_count(); m1 = len(probes) - m0
                if best is None or m0 < best[0]: best = (m0, ib, 0)
                if m1 < best[0]: best = (m1, ib, 1)
            mp2.append((best[1], best[2]))
        raw = bytearray()
        for y in c1["target"]:
            raw.extend(struct.pack("<I", sum((((y>>ob)&1)^pol)<<ib for ob,(ib,pol) in enumerate(mp2))))
        ans = bytes(raw).rstrip(b"\x00").decode("ascii"); assert hashlib.sha256(ans.encode()).hexdigest() == c1["answer_sha256"]; return ans
    if "distinct input bit XOR one unknown common linear parity" in desc:
        c0 = ev[0]["json"]; probes = c0["probes"]; Np = len(probes)
        xc = [sum((((x>>b)&1)<<k) for k,(x,y) in enumerate(probes)) for b in range(32)]
        yc = [sum((((y>>b)&1)<<k) for k,(x,y) in enumerate(probes)) for b in range(32)]
        perm = rel_c = None
        for p0 in range(32):
            pp, dc, ok, used = [p0]+[-1]*31, [0]*32, True, {p0}
            for j in range(1, 32):
                dy, fj = yc[0]^yc[j], None
                for pj in range(32):
                    if pj in used: continue
                    m = (dy^xc[p0]^xc[pj]).bit_count()
                    if m <= 20: fj = (pj, 0); break
                    if Np - m <= 20: fj = (pj, 1); break
                if fj is None: ok = False; break
                pp[j], dc[j] = fj; used.add(fj[0])
            if ok: perm, rel_c = pp, dc; break
        gx = [1 if sum(1 for i in range(32) if (((y>>i)&1)^((x>>perm[i])&1)^rel_c[i])) >= 16 else 0 for x, y in probes]
        rows = [(x|(1<<32)|(g<<33)) for (x,_), g in zip(probes, gx)]; r = 0
        for col in range(33):
            piv = next(i for i in range(r, len(rows)) if (rows[i]>>col)&1)
            rows[r], rows[piv] = rows[piv], rows[r]
            for i in range(len(rows)):
                if i != r and ((rows[i]>>col)&1): rows[i] ^= rows[r]
            r += 1
        Mm = sum((((rows[col]>>33)&1)<<col) for col in range(32)); c0b = (rows[32]>>33)&1
        cv = sum(((c0b^rel_c[i])<<i) for i in range(32))
        mat, inv = [(1<<perm[i])^Mm for i in range(32)], [1<<i for i in range(32)]
        for col in range(32):
            piv = next(r for r in range(col, 32) if (mat[r]>>col)&1)
            mat[col], mat[piv] = mat[piv], mat[col]; inv[col], inv[piv] = inv[piv], inv[col]
            for r in range(32):
                if r != col and ((mat[r]>>col)&1): mat[r] ^= mat[col]; inv[r] ^= inv[col]
        raw = bytearray()
        for y in c0["target"]:
            yc2 = y ^ cv
            raw.extend(struct.pack("<I", sum(((inv[b]&yc2).bit_count()&1)<<b for b in range(32))))
        ans = bytes(raw).rstrip(b"\x00").decode("ascii"); assert hashlib.sha256(ans.encode()).hexdigest() == c0["answer_sha256"]; return ans
    if "Output bit i is input bit i XOR a constant" in desc:
        c0 = ev[0]["json"]; W, probes = c0["width"], c0["probes"]; bfs = []
        for i in range(W):
            pairs = [(a,b) for a in range(i) for b in range(a+1,i)]; nv = 1+i+len(pairs); rows = []
            for x, y in probes:
                m = 1 | sum((1<<(1+a)) for a in range(i) if (x>>a)&1) | sum((1<<(1+i+pi)) for pi,(a,b) in enumerate(pairs) if ((x>>a)&1) and ((x>>b)&1))
                rows.append(m | ((((x^y)>>i)&1)<<nv))
            r = 0
            for col in range(nv):
                piv = next(k for k in range(r, len(rows)) if (rows[k]>>col)&1)
                rows[r], rows[piv] = rows[piv], rows[r]
                for k in range(len(rows)):
                    if k != r and ((rows[k]>>col)&1): rows[k] ^= rows[r]
                r += 1
            sol = [(rows[k]>>nv)&1 for k in range(nv)]
            bfs.append((sol[0], sum(sol[1+a]<<a for a in range(i)), [pairs[pi] for pi in range(len(pairs)) if sol[1+i+pi]]))
        raw = bytearray()
        for y in c0["target"]:
            x = 0
            for i in range(W):
                const, lm, qps = bfs[i]
                v = const ^ ((x&lm).bit_count()&1)
                for a, b in qps: v ^= (((x>>a)&1)&((x>>b)&1))
                x |= ((((y>>i)&1)^v)<<i)
            raw.extend(x.to_bytes(3, "little"))
        ans = bytes(raw).rstrip(b"\x00").decode("ascii"); assert hashlib.sha256(ans.encode()).hexdigest() == c0["answer_sha256"]; return ans
    if "Each row lists state,input,output,next-state" in desc:
        c0 = ev[0]["json"]; inv_t = {(st, out): (inp, nst) for st, inp, out, nst in c0["probes"]}
        st, out = 0, []
        for o in c0["target"]: inp, st = inv_t[(st, o)]; out.append(str(inp))
        ans = "".join(out); assert hashlib.sha256(ans.encode()).hexdigest() == c0["answer_sha256"]; return ans
    if "Every letter denotes an unknown affine bijection" in desc:
        c0 = ev[0]["json"]; p2 = c0["p"]; byl = defaultdict(list)
        for l, x, y in c0["probes"]: byl[l].append((x, y))
        ops = {}
        for l, pts in byl.items():
            (x1, y1), (x2, y2) = pts[0], pts[1]
            a = ((y1-y2)*pow((x1-x2)%p2,-1,p2))%p2; ops[l] = (a, (y1-a*x1)%p2)
        cur = c0["terminal"]
        for l in reversed(c0["program"]): a, b = ops[l]; cur = ((cur-b)*pow(a,-1,p2))%p2
        ans = str(cur); assert hashlib.sha256(ans.encode()).hexdigest() == c0["answer_sha256"]; return ans
    if "updates integer cell i by adding c times the square" in desc:
        c1 = ev[0]["json"]; cells = [int(x) for x in c1["terminal"]]
        for i, j, c in reversed(c1["operations"]): cells[i] -= c*cells[j]*cells[j]
        ans = ",".join(map(str, cells)); assert hashlib.sha256(ans.encode()).hexdigest() == c1["answer_sha256"]; return ans
    if "has constant, seven linear terms and eight nonzero cross products" in desc:
        c0 = ev[0]["json"]; p2, probes = c0["p"], c0["probes"]
        feats = [[1]+[v%p2 for v in xs]+[(xs[i]*xs[j])%p2 for i in range(7) for j in range(i+1,7)] for xs, y in probes]
        inp = "\n".join(" ".join(map(str, row+[y%p2])) for row, (_, y) in zip(feats, probes)) + "\n"
        ans = subprocess.check_output([f"{SCRATCH}/ransac29"], input=inp.encode()).decode().strip()
        assert hashlib.sha256(ans.encode()).hexdigest() == c0["answer_sha256"]; return ans
    if "34-bit vector with exactly 15 set bits" in desc:
        c1 = ev[0]["json"]; W, tsum, tchk = c1["weights"], c1["sum"], c1["check"]
        cubes = [(i+1)**3 for i in range(len(W))]; H = len(W)//2
        lw, lc, lp = [0]*(1<<H), [0]*(1<<H), [0]*(1<<H)
        for b in range(H):
            wb, cb, step = W[b], cubes[b], 1<<b
            for m in range(step): lw[m|step]=lw[m]+wb; lc[m|step]=lc[m]+cb; lp[m|step]=lp[m]+1
        left = {(lp[m], lw[m], lc[m]): m for m in range(1<<H) if lp[m] <= 15}
        Rn = len(W) - H; rw, rc, rp = [0]*(1<<Rn), [0]*(1<<Rn), [0]*(1<<Rn)
        for b in range(Rn):
            wb, cb, step = W[H+b], cubes[H+b], 1<<b
            for m in range(step): rw[m|step]=rw[m]+wb; rc[m|step]=rc[m]+cb; rp[m|step]=rp[m]+1
        for rm in range(1<<Rn):
            k = (15-rp[rm], tsum-rw[rm], tchk-rc[rm])
            if k in left:
                fm = left[k] | (rm<<H); cand = ",".join(str(i) for i in range(len(W)) if (fm>>i)&1)
                if hashlib.sha256(cand.encode()).hexdigest() == c1["answer_sha256"]: return cand
    if "Scan records: marker 9d5352" in desc:
        e = ev[0]["json"]; img = base64.b64decode(e["image"]); pos, valid = 0, {}
        while True:
            idx = img.find(b"\x9d\x53\x52", pos)
            if idx == -1: break
            pos = idx + 1
            if idx + 26 > len(img): continue
            seq, par, plen = struct.unpack("!H", img[idx+3:idx+5])[0], img[idx+9:idx+25], img[idx+25]
            ep = idx + 26 + plen
            if ep + 20 > len(img): continue
            pay, dig, cg = img[idx+26:ep], img[ep:ep+16], struct.unpack("!I", img[ep+16:ep+20])[0]
            if dig == hashlib.sha256(img[idx+3:ep]).digest()[:16] and cg == (zlib.crc32(img[idx+3:ep+16]) & 0xffffffff):
                valid[dig] = (seq, par, pay)
        cur, ch = bytes.fromhex(e["terminal"]), []
        while cur != b"\x00"*16: seq, par, pay = valid[cur]; ch.append((seq, pay)); cur = par
        ch.reverse(); ans = b"".join(c[1] for c in ch).decode("ascii"); assert hashlib.sha256(ans.encode()).hexdigest() == e["answer_sha256"]; return ans
    if "BLAKE2s-96" in desc:
        e = ev[0]["json"]; frags, cnts = defaultdict(dict), {}
        for hp in e["pages"]:
            raw = bytes.fromhex(hp)
            if struct.unpack("<I", raw[-4:])[0] != (zlib.crc32(raw[:-4]) & 0xffffffff): continue
            fid, fidx, fcnt = struct.unpack("<IBB", raw[:6]); frags[fid][fidx] = raw[6:-4]; cnts[fid] = fcnt
        byd = {}
        for fid, fd in frags.items():
            buf = b"".join(fd[i] for i in range(cnts[fid]))
            byd[buf[22:34]] = (struct.unpack("<H", buf[:2])[0], buf[2:14], buf[14:22])
        cur, ch = bytes.fromhex(e["terminal"]), []
        while cur != b"\x00"*12: seq, par, pay = byd[cur]; ch.append((seq, pay)); cur = par
        ch.reverse(); ans = b"".join(c[1] for c in ch).decode("ascii"); assert hashlib.sha256(ans.encode()).hexdigest() == e["answer_sha256"]; return ans
    return None
