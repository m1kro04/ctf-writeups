import struct, json, hashlib, zlib, base64, itertools, random, os, sys
from collections import Counter, defaultdict
import numpy as np
from scipy.optimize import linprog, milp, LinearConstraint, Bounds

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "reverse", "jackson-gatekeeper", "solve")))
from solve_pitt_cvm3 import load_inner_chunks, decrypt_rec

DISPATCH = "DISPATCH-83A816B536DFDD9B5F1E01B16335DFB5E8C015769C961B9D"

def parse_cvm4_pairs(raw):
    assert raw[:4] == b"CVM4", f"Not CVM4: {raw[:40]!r}"
    pos = 4
    items = []
    while pos < len(raw):
        tag = raw[pos:pos+4].decode("ascii")
        ln = struct.unpack(">I", raw[pos+4:pos+8])[0]
        body = raw[pos+8:pos+8+ln]
        items.append((tag, body))
        pos += 8 + ln
    assert pos == len(raw)
    pairs = []
    i = 0
    while i < len(items):
        assert items[i][0] == "SPEC" and items[i+1][0] == "DATA", f"Unexpected TLV sequence: {[t for t,_ in items]}"
        spec = items[i][1].decode("utf-8")
        data = json.loads(items[i+1][1].decode("utf-8"))
        pairs.append((spec, data))
        i += 2
    return pairs

# ---------------- SOLVERS ----------------

def solve_weighted_syntax(spec, data):
    pj = data[0]["json"]
    syms = pj["symbols"]
    terms = pj["terminals"]
    lcosts = pj["leaf_costs"]
    rules = pj["rules"]
    root = pj["root"]
    N = len(terms)
    dp = [[{} for _ in range(N + 1)] for _ in range(N)]
    for i in range(N):
        t = terms[i]
        for s in syms:
            dp[i][i+1][s] = (lcosts[s][t], f"{s}({t})")
    for length in range(2, N + 1):
        for i in range(N - length + 1):
            j = i + length
            cell = dp[i][j]
            for k in range(i + 1, j):
                lc_map = dp[i][k]
                rc_map = dp[k][j]
                for p, l, r, c in rules:
                    if l in lc_map and r in rc_map:
                        lc, ls = lc_map[l]
                        rc, rs = rc_map[r]
                        cand = (c + lc + rc, f"{p}({ls},{rs})")
                        if p not in cell or cand < cell[p]:
                            cell[p] = cand
    opt_cost, opt_tree = dp[0][N][root]
    return f"{opt_cost}|{opt_tree}"

def solve_coupled_sensors(spec, data):
    ev = {e["name"]: e["json"] for e in data}
    cal, ia, ib = ev["calibration.json"], ev["instrument-a.json"], ev["instrument-b.json"]
    pcounts = Counter()
    for fp in cal["feature_pairs"]:
        c, sb = fp["canonical"], fp["sensor_b"]
        if sorted(c) != sorted(sb) or len(set(c)) != len(c):
            continue
        pos = {v: i for i, v in enumerate(c)}
        pcounts[tuple(pos[v] for v in sb)] += 1
    b_perm = list(pcounts.most_common(1)[0][0])
    assert pcounts[tuple(b_perm)] == len(cal["feature_pairs"]) - cal["feature_pair_faults"]

    q = cal["quantum"]
    b_lo, b_hi = cal["bias_bounds"]
    gb_found = [(g, b) for g in cal["gain_options"] for b in range(b_lo, b_hi + 1)
                if sum(1 for r in cal["gain_calibration"] if ((g * r["level"] + b) // q) * q == r["reading"]) == len(cal["gain_calibration"]) - cal["gain_faults"]]
    assert len(gb_found) == 1
    gain, bias = gb_found[0]

    d = len(b_perm)
    Xa = np.array([[1] + r["features"] for r in ia["rows"]], dtype=float)
    ya = np.array([r["reading"] for r in ia["rows"]], dtype=float)
    ids_a = [r["id"] for r in ia["rows"]]
    Xb = np.array([[1] + [r["features"][b_perm.index(c)] for c in range(d)] for r in ib["rows"]], dtype=int)
    yb = np.array([r["reading"] for r in ib["rows"]], dtype=int)
    ids_b = [r["id"] for r in ib["rows"]]

    rng = random.Random(42)
    N_a = len(Xa)
    target_a = N_a - ia["bad_count"]
    target_b = len(Xb) - ib["bad_count"]
    w_sol = None
    for trial in range(200000):
        idxs = rng.sample(range(N_a), d + 1)
        try:
            wf = np.linalg.solve(Xa[idxs], ya[idxs])
        except np.linalg.LinAlgError:
            continue
        w = np.round(wf).astype(int)
        if np.max(np.abs(wf - w)) > 1e-5:
            continue
        ma = int(np.sum(Xa.astype(int) @ w == ya.astype(int)))
        if ma == target_a:
            pred_b = ((gain * (Xb @ w) + bias) // q) * q
            mb = int(np.sum(pred_b == yb))
            if mb == target_b:
                w_sol = w
                break
    assert w_sol is not None
    rej_a = [ids_a[i] for i in range(N_a) if int(Xa[i].astype(int) @ w_sol) != int(ya[i])]
    pred_b = ((gain * (Xb @ w_sol) + bias) // q) * q
    rej_b = [ids_b[i] for i in range(len(Xb)) if int(pred_b[i]) != int(yb[i])]
    all_rej = sorted(rej_a + rej_b)
    return "|".join([",".join(str(int(v)) for v in w_sol), ",".join(str(x) for x in b_perm), f"{gain},{bias}", ",".join(all_rej)])

def solve_spectrum_graph(spec, data):
    sg = data[0]["json"]
    N = len(sg["costs"])
    K = len(sg["costs"][0])
    edges = sg["edges"]
    costs = np.array(sg["costs"], dtype=float).reshape(-1)
    A, lb, ub = [], [], []
    for v in range(N):
        row = np.zeros(N*K); row[v*K:(v+1)*K] = 1.0
        A.append(row); lb.append(1.0); ub.append(1.0)
    for u, v in edges:
        for c in range(K):
            row = np.zeros(N*K); row[u*K+c] = 1.0; row[v*K+c] = 1.0
            A.append(row); lb.append(-np.inf); ub.append(1.0)
    A = np.array(A); lb = np.array(lb); ub = np.array(ub)
    integ = np.ones(N*K)
    res = milp(c=costs, integrality=integ, bounds=Bounds(np.zeros(N*K), np.ones(N*K)), constraints=LinearConstraint(A, lb, ub))
    assert res.success
    opt_cost = int(round(res.fun))
    A2 = np.vstack([A, costs[None, :]])
    lb2 = np.append(lb, opt_cost); ub2 = np.append(ub, opt_cost)
    flb, fub = np.zeros(N*K), np.ones(N*K)
    ass = []
    for v in range(N):
        for c in range(K):
            tlb, tub = flb.copy(), fub.copy()
            tlb[v*K:(v+1)*K] = 0.0; tub[v*K:(v+1)*K] = 0.0
            tlb[v*K+c] = 1.0; tub[v*K+c] = 1.0
            r = milp(c=np.zeros(N*K), integrality=integ, bounds=Bounds(tlb, tub), constraints=LinearConstraint(A2, lb2, ub2))
            if r.success:
                ass.append(c); flb, fub = tlb, tub; break
    return f"{opt_cost}|" + "".join(str(c) for c in ass)

def solve_projection(spec, data):
    proj = data[0]["json"]
    W, H = proj["width"], proj["height"]
    N = W * H
    meas = proj["measurements"]
    M = len(meas)
    c = np.zeros(N + 2*M); c[N:] = 1.0
    A_eq, b_eq = [], []
    for r in range(H):
        row = np.zeros(N + 2*M); row[r*W:(r+1)*W] = 1.0
        A_eq.append(row); b_eq.append(proj["row_totals"][r])
    for col in range(W):
        row = np.zeros(N + 2*M)
        for r in range(H): row[r*W + col] = 1.0
        A_eq.append(row); b_eq.append(proj["column_totals"][col])
    for i, m in enumerate(meas):
        row = np.zeros(N + 2*M); row[:N] = m["mask"]; row[N+i] = 1.0; row[N+M+i] = -1.0
        A_eq.append(row); b_eq.append(m["reading"])
    bounds = [(0, proj["max_cell"])]*N + [(0, None)]*(2*M)
    res = linprog(c, A_eq=np.array(A_eq), b_eq=np.array(b_eq), bounds=bounds, method="highs")
    assert res.success
    x = np.round(res.x[:N]).astype(int)
    assert np.max(np.abs(res.x[:N] - x)) < 1e-6
    damaged = sorted(m["id"] for m in meas if int(np.dot(m["mask"], x)) != m["reading"])
    assert len(damaged) == proj["faults"]
    return "".join(str(v) for v in x) + "|" + ",".join(damaged)

def solve_network(spec, data):
    net = data[0]["json"]
    nodes = net["nodes"]; N = len(nodes)
    perm_counts = Counter()
    for canon, exp in net["label_calibration"]:
        if sorted(canon) != sorted(exp) or len(set(canon)) != N: continue
        pos = {v: i for i, v in enumerate(canon)}
        perm_counts[tuple(pos[v] for v in exp)] += 1
    export_perm = list(perm_counts.most_common(1)[0][0])
    inv_perm = [0]*N
    for s, c in enumerate(export_perm): inv_perm[c] = s
    probes = np.array([t["probe"] for t in net["probe_tests"]], dtype=float)
    meas = np.array([t["measured"] for t in net["probe_tests"]], dtype=float)
    M = len(probes)
    A = np.zeros((N, N), dtype=int)
    for u in range(N):
        y = meas[:, inv_perm[u]]
        c_vec = np.zeros(N + 2*M); c_vec[N:] = 1.0
        A_eq = np.zeros((M, N + 2*M))
        A_eq[:, :N] = probes; A_eq[:, N:N+M] = np.eye(M); A_eq[:, N+M:] = -np.eye(M)
        bounds = [(0, 1)]*N + [(0, None)]*(2*M); bounds[u] = (0, 0)
        res = linprog(c_vec, A_eq=A_eq, b_eq=y, bounds=bounds, method="highs")
        assert res.success
        row = np.round(res.x[:N]).astype(int)
        assert np.max(np.abs(res.x[:N] - row)) < 1e-6
        A[u] = row
    assert np.array_equal(A, A.T)
    edges = sorted(f"{nodes[u]}>{nodes[v]}" for u in range(N) for v in range(u+1, N) if A[u, v] == 1)
    return ",".join(edges) + "|" + ",".join(str(x) for x in export_perm)

def solve_logic_samples(spec, data):
    ls = data[0]["json"]
    W = ls["width"]
    def monom_mask(x):
        bits = [(x >> i) & 1 for i in range(W)]
        row = [1] + bits
        for i in range(W):
            for j in range(i+1, W): row.append(bits[i] & bits[j])
        m = 0
        for idx, v in enumerate(row):
            if v: m |= (1 << idx)
        return m
    K = 1 + W + W*(W-1)//2
    xs = [e[0] for e in ls["examples"]]
    ys = [e[1] for e in ls["examples"]]
    M_masks = [monom_mask(x) for x in xs]
    N = len(xs)
    def solve_gf2(row_masks, rhs_bits):
        pivots = {}
        for mask, b in zip(row_masks, rhs_bits):
            while mask:
                lsb = mask & -mask
                col = lsb.bit_length() - 1
                if col in pivots:
                    pm, pb = pivots[col]; mask ^= pm; b ^= pb
                else:
                    pivots[col] = (mask, b); break
            if mask == 0 and b == 1: return None
        if len(pivots) < K: return None
        sol = 0
        for col in sorted(pivots.keys(), reverse=True):
            pm, pb = pivots[col]
            if pb ^ ((pm & sol).bit_count() & 1): sol |= (1 << col)
        return sol
    rng = random.Random(42)
    coeffs = []
    for bit in range(W):
        yb = [(y >> bit) & 1 for y in ys]
        best = (-1, None)
        for _ in range(600):
            idxs = rng.sample(range(N), K)
            sol = solve_gf2([M_masks[i] for i in idxs], [yb[i] for i in idxs])
            if sol is None: continue
            m = sum(1 for i in range(N) if (((M_masks[i] & sol).bit_count() & 1) == yb[i]))
            if m > best[0]: best = (m, sol)
        coeffs.append(best[1])
    perm = []
    for x in range(1 << W):
        mm = monom_mask(x); y = 0
        for bit in range(W):
            if ((mm & coeffs[bit]).bit_count() & 1): y |= (1 << bit)
        perm.append(y)
    assert len(set(perm)) == (1 << W)
    inv_perm = [0]*(1 << W)
    for x, y in enumerate(perm): inv_perm[y] = x
    ct = bytes.fromhex(ls["ciphertext"]) if isinstance(ls["ciphertext"], str) else bytes(ls["ciphertext"])
    pt = bytes(inv_perm[b] for b in ct)
    assert (zlib.crc32(pt) & 0xFFFFFFFF) == ls["crc32"]
    return pt.decode("ascii") + "|" + bytes(perm).hex()

def solve_postfix(spec, data):
    ex = data[0]["json"]
    ops = ["ADD", "SUB", "MUL", "XOR", "ROL", "MIX"]
    tags = ex["operators"]
    def eval_expr(tokens, mp):
        st = []
        for t in tokens:
            if isinstance(t, int): st.append(t & 0xFF)
            else:
                b = st.pop(); a = st.pop(); op = mp[t]
                if op == "ADD": st.append((a + b) & 0xFF)
                elif op == "SUB": st.append((a - b) & 0xFF)
                elif op == "MUL": st.append((a * b) & 0xFF)
                elif op == "XOR": st.append(a ^ b)
                elif op == "ROL":
                    r = b & 7; st.append(((a << r) | (a >> (8 - r))) & 0xFF if r else a)
                elif op == "MIX": st.append((3*a + 5*b) & 0xFF)
        return st[0]
    found = []
    for perm in itertools.permutations(ops):
        mp = dict(zip(tags, perm))
        if sum(1 for c in ex["calibration"] if eval_expr(c["expression"], mp) == c["result"]) == len(ex["calibration"]) - ex["faults"]:
            found.append(mp)
    assert len(found) == 1
    opmap = found[0]
    pt = bytes(eval_expr(e, opmap) for e in ex["program"])
    assert (zlib.crc32(pt) & 0xFFFFFFFF) == ex["crc32"]
    return pt.decode("ascii") + "|" + ",".join(f"{t}:{opmap[t]}" for t in sorted(opmap))

def solve_mealy(spec, data):
    ev = {e["name"]: e["json"] for e in data}
    ct = ev["compound-traces.json"]
    rec = ev["recording.json"]
    states = ct["states"]; syms = ct["input_symbols"]; traces = ct["traces"]
    out = {}
    for tr in traces: out[(tr["start"], tr["inputs"][0])] = tr["outputs"][0]
    votes = defaultdict(Counter)
    for tr in traces:
        if len(tr["inputs"]) >= 2:
            votes[(tr["start"], tr["inputs"][0], tr["inputs"][1])][tr["outputs"][1]] += 1
    delta = {}
    for s in states:
        for c1 in syms:
            scores = {ns: sum(votes[(s, c1, c2)][out[(ns, c2)]] for c2 in syms) for ns in states}
            delta[(s, c1)] = max(scores, key=scores.get)
    st = rec["initial"]; inp = []
    for y in rec["encoded"]:
        c = [c for c in syms if out[(st, c)] == y][0]
        inp.append(c); st = delta[(st, c)]
    inp_str = "".join(inp)
    assert st == rec["terminal"]
    assert (zlib.crc32(inp_str.encode("ascii")) & 0xFFFFFFFF) == rec["crc32"]
    tbl = "\n".join(f"{s},{c},{out[(s, c)]},{delta[(s, c)]}" for s in sorted(states) for c in syms)
    return f"{inp_str}|{hashlib.sha256(tbl.encode('ascii')).hexdigest()}"

def solve_rev_vm_20(spec, data):
    ev = {e["name"]: e["json"] for e in data}
    cal = ev["calibration.json"]["compound_traces"]
    nreg = ev["calibration.json"]["registers"]
    prog = ev["program.json"]
    poss = [set(range(nreg)) for _ in range(nreg)]
    for tr in cal:
        bef = bytes.fromhex(tr["before"]); aft = bytes.fromhex(tr["exported_after"])
        touched = set()
        for opc, a, b in tr["instructions"]:
            touched.add(a)
            if b < nreg: touched.add(b)
        for c in set(range(nreg)) - touched:
            for s in range(nreg):
                if aft[s] != bef[c]: poss[s].discard(c)
    export_perm = [next(iter(s)) for s in poss]
    inv_perm = [0]*nreg
    for s, c in enumerate(export_perm): inv_perm[c] = s
    opcodes = sorted({ins[0] for tr in cal for ins in tr["instructions"]})
    all_ops = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
    reg_ops = {"SWAP", "MIX", "XORMIX"}
    def apply_op(r, op, a, b):
        if op == "XOR": r[a] ^= b
        elif op == "ADD": r[a] = (r[a] + b) & 0xFF
        elif op == "ROL":
            s = b & 7; x = r[a]; r[a] = ((x << s) | (x >> (8 - s))) & 0xFF if s else x
        elif op == "SWAP": r[a], r[b] = r[b], r[a]
        elif op == "MIX": r[a] = (r[a] + r[b]) & 0xFF
        elif op == "MUL": r[a] = (r[a] * (b | 1)) & 0xFF
        elif op == "XORMIX": r[a] ^= r[b]
    def inv_op(r, op, a, b):
        if op == "XOR": r[a] ^= b
        elif op == "ADD": r[a] = (r[a] - b) & 0xFF
        elif op == "ROL":
            s = b & 7; x = r[a]; r[a] = ((x >> s) | (x << (8 - s))) & 0xFF if s else x
        elif op == "SWAP": r[a], r[b] = r[b], r[a]
        elif op == "MIX": r[a] = (r[a] - r[b]) & 0xFF
        elif op == "MUL": r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xFF
        elif op == "XORMIX": r[a] ^= r[b]
    cal_canon = [(list(bytes.fromhex(tr["before"])), tr["instructions"], [bytes.fromhex(tr["exported_after"])[inv_perm[c]] for c in range(nreg)]) for tr in cal]
    must_imm = {opc for _, ins, _ in cal_canon for opc, a, b in ins if b >= nreg or b == a}
    found = []
    for perm in itertools.permutations(all_ops):
        mp = dict(zip(opcodes, perm))
        if any(mp[o] in reg_ops for o in must_imm): continue
        ok = True
        for bef, ins, aft in cal_canon:
            r = list(bef)
            for opc, a, b in ins: apply_op(r, mp[opc], a, b)
            if r != aft: ok = False; break
        if ok: found.append(mp)
    assert len(found) == 1
    opmap = found[0]
    exp_term = bytes.fromhex(prog["exported_terminal"])
    state = [exp_term[inv_perm[c]] for c in range(nreg)]
    for opc, a, b in reversed(prog["instructions"]): inv_op(state, opmap[opc], a, b)
    return "|".join([bytes(state).hex(), ",".join(str(x) for x in export_perm), ",".join(f"{k}:{opmap[k]}" for k in sorted(opmap))])

def solve_packed_rev_vm(spec, data):
    ev = {e["name"]: e for e in data}
    fixtures = ev["assembler-fixtures.json"]["json"]["fixtures"]
    faults = ev["assembler-fixtures.json"]["json"]["faults"]
    ct_json = ev["compound-traces.json"]["json"]
    nreg = ct_json["registers"]; traces = ct_json["traces"]
    prog_bin = base64.b64decode(ev["program.bin"]["base64"])
    exp_term = bytes.fromhex(ev["terminal.json"]["json"]["exported"])
    best_pack = None
    for src in itertools.permutations([0, 1, 2]):
        m_vals = [Counter(bytes.fromhex(f["packed"])[j] ^ f["logical"][src[j]] for f in fixtures).most_common(1)[0][0] for j in range(3)]
        if sum(1 for f in fixtures if all(bytes.fromhex(f["packed"])[j] == (f["logical"][src[j]] ^ m_vals[j]) for j in range(3))) == len(fixtures) - faults:
            best_pack = (list(src), m_vals)
    src_order, masks = best_pack
    def unpack(raw):
        out = []
        for i in range(0, len(raw), 3):
            rec = [0, 0, 0]
            for j in range(3): rec[src_order[j]] = raw[i+j] ^ masks[j]
            out.append(tuple(rec))
        return out
    ut = [(list(bytes.fromhex(t["before"])), unpack(bytes.fromhex(t["packed_stream"])), list(bytes.fromhex(t["exported_after"]))) for t in traces]
    poss = [set(range(nreg)) for _ in range(nreg)]
    for bef, ins, exp_aft in ut:
        touched = set()
        for opc, a, b in ins:
            touched.add(a)
            if b < nreg: touched.add(b)
        for c in set(range(nreg)) - touched:
            for s in range(nreg):
                if exp_aft[s] != bef[c]: poss[s].discard(c)
    export_perm = [next(iter(s)) for s in poss]
    inv_perm = [0]*nreg
    for s, c in enumerate(export_perm): inv_perm[c] = s
    opcodes = sorted({opc for _, ins, _ in ut for opc, a, b in ins})
    all_ops = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
    reg_ops = {"SWAP", "MIX", "XORMIX"}
    def apply_op(r, op, a, b):
        if op == "XOR": r[a] ^= b
        elif op == "ADD": r[a] = (r[a] + b) & 0xFF
        elif op == "ROL":
            s = b & 7; x = r[a]; r[a] = ((x << s) | (x >> (8 - s))) & 0xFF if s else x
        elif op == "SWAP": r[a], r[b] = r[b], r[a]
        elif op == "MIX": r[a] = (r[a] + r[b]) & 0xFF
        elif op == "MUL": r[a] = (r[a] * (b | 1)) & 0xFF
        elif op == "XORMIX": r[a] ^= r[b]
    def inv_op(r, op, a, b):
        if op == "XOR": r[a] ^= b
        elif op == "ADD": r[a] = (r[a] - b) & 0xFF
        elif op == "ROL":
            s = b & 7; x = r[a]; r[a] = ((x >> s) | (x << (8 - s))) & 0xFF if s else x
        elif op == "SWAP": r[a], r[b] = r[b], r[a]
        elif op == "MIX": r[a] = (r[a] - r[b]) & 0xFF
        elif op == "MUL": r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xFF
        elif op == "XORMIX": r[a] ^= r[b]
    cal_canon = [(bef, ins, [exp_aft[inv_perm[c]] for c in range(nreg)]) for bef, ins, exp_aft in ut]
    must_imm = {opc for _, ins, _ in cal_canon for opc, a, b in ins if b >= nreg or b == a}
    found = []
    for perm in itertools.permutations(all_ops):
        mp = dict(zip(opcodes, perm))
        if any(mp[o] in reg_ops for o in must_imm): continue
        ok = True
        for bef, ins, aft in cal_canon:
            r = list(bef)
            for opc, a, b in ins: apply_op(r, mp[opc], a, b)
            if r != aft: ok = False; break
        if ok: found.append(mp)
    assert len(found) == 1
    opmap = found[0]
    state = [exp_term[inv_perm[c]] for c in range(nreg)]
    for opc, a, b in reversed(unpack(prog_bin)): inv_op(state, opmap[opc], a, b)
    return "|".join([bytes(state).hex(), ",".join(str(x) for x in src_order), ",".join(str(x) for x in masks), ",".join(str(x) for x in export_perm), ",".join(f"{k}:{opmap[k]}" for k in sorted(opmap))])

def solve_sensor(spec, data):
    s = data[0]["json"]
    impulses = s["impulses"]; T = len(impulses); xf = s["final_position"]
    fv_lo, fv_hi = s["final_velocity_bounds"]
    ix_lo, ix_hi = s["initial_x_bounds"]
    iv_lo, iv_hi = s["initial_v_bounds"]
    d_lo, d_hi = s["divisors"]
    k_lo, k_hi = s["clock_shifts"]
    gains = s["gain_options"]
    b_lo, b_hi = s["bias_bounds"]
    corrupt_cnt = s["corrupt_count"]
    readings = [(r["tick"], r["sensor"]) for r in s["readings"]]
    sols = []
    for d in range(d_lo, d_hi + 1):
        for fv in range(fv_lo, fv_hi + 1):
            x, v = xf, fv
            pos = [0] * (T + 1); pos[T] = x
            for t in range(T - 1, -1, -1):
                xp = x - v; vp = v - impulses[t] + (xp // d)
                x, v = xp, vp; pos[t] = x
            if not (ix_lo <= x <= ix_hi and iv_lo <= v <= iv_hi): continue
            for k in range(k_lo, k_hi + 1):
                if any(not (0 <= tk + k + 1 <= T) for tk, _ in readings): continue
                for g in gains:
                    bias, cnt = Counter(val - g * pos[tk + k + 1] for tk, val in readings).most_common(1)[0]
                    if cnt == len(readings) - corrupt_cnt and b_lo <= bias <= b_hi:
                        bad_ticks = sorted(tk for tk, val in readings if val != g * pos[tk + k + 1] + bias)
                        sols.append(f"{x},{v},{d},{fv},{k},{g},{bias}|" + ",".join(str(t) for t in bad_ticks))
    assert len(sols) == 1, f"Sensor sols: {sols}"
    return sols[0]

def solve_loom(spec, data):
    loom = data[0]["json"]
    W = loom["width"]; MASK = (1 << W) - 1; cal = loom["calibration"]
    def rotl(x, r):
        r %= W
        return x if r == 0 else (((x << r) | (x >> (W - r))) & MASK)
    def apply_F(row, rule):
        left = rotl(row, 1); right = rotl(row, W - 1); center = row; out = 0
        for idx in range(8):
            if (rule >> idx) & 1:
                out |= (left if (idx & 4) else (~left & MASK)) & (center if (idx & 2) else (~center & MASK)) & (right if (idx & 1) else (~right & MASK))
        return out
    def step_fwd(A, B, rule, steps):
        for _ in range(steps): A, B = B, A ^ apply_F(B, rule)
        return A, B
    def step_rev(A, B, rule, steps):
        for _ in range(steps): A, B = B ^ apply_F(A, rule), A
        return A, B
    found = []
    for rule in range(256):
        c0 = cal[0]
        a0, b0 = step_fwd(c0["initial"][0], c0["initial"][1], rule, c0["steps"])
        ea0, eb0 = c0["exported"]
        for r in range(W):
            if rotl(a0, r) == ea0 and rotl(b0, r) == eb0:
                if all(rotl(*step_fwd(c["initial"][0], c["initial"][1], rule, c["steps"])[:1], r) == c["exported"][0] and
                       rotl(step_fwd(c["initial"][0], c["initial"][1], rule, c["steps"])[1], r) == c["exported"][1] for c in cal[1:]):
                    found.append((rule, r))
    assert len(found) == 1, f"Loom found: {found}"
    rule, r = found[0]
    ta = rotl(loom["exported_terminal"][0], W - r)
    tb = rotl(loom["exported_terminal"][1], W - r)
    ia, ib = step_rev(ta, tb, rule, loom["main_steps"])
    return f"{rule},{r},{ia},{ib}"

def solve_sheared_codebook(spec, data):
    ev = {e["name"]: e["json"] for e in data}
    cap = ev["capture.json"]
    cal = ev["codebook-calibration.json"]

    def hamming74_enc(nib):
        d3 = (nib >> 3) & 1
        d2 = (nib >> 2) & 1
        d1 = (nib >> 1) & 1
        d0 = nib & 1
        p1 = d3 ^ d2 ^ d0
        p2 = d3 ^ d1 ^ d0
        p4 = d2 ^ d1 ^ d0
        return [p1, p2, d3, p4, d2, d1, d0]

    def hamming74_dec(bits):
        b = list(bits)
        s1 = b[0] ^ b[2] ^ b[4] ^ b[6]
        s2 = b[1] ^ b[2] ^ b[5] ^ b[6]
        s4 = b[3] ^ b[4] ^ b[5] ^ b[6]
        syn = s1 | (s2 << 1) | (s4 << 2)
        if syn != 0:
            b[syn - 1] ^= 1
        return (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]

    training = [(hamming74_enc(nib), obs) for nib, obs in cal["training"]]
    perm = []
    pol = []
    for j in range(7):
        best = max(((sum(1 for cw, obs in training if obs[j] == (cw[c] ^ p)), c, p) for c in range(7) for p in (0, 1)))
        perm.append(best[1])
        pol.append(best[2])
    assert len(set(perm)) == 7
    # Verify <= 1 bit error per training sample
    for cw, obs in training:
        dist = sum(1 for j in range(7) if obs[j] != (cw[perm[j]] ^ pol[j]))
        assert dist <= 1, f"Training sample distance {dist}"

    tag_to_plane = {pt["tag"]: pt["actual_plane"] for pt in cal["plane_tags"]}
    W = cap["word_count"]
    bits_str = cap["bits"]
    assert len(bits_str) == 7 * W
    planes = [None] * 7
    for idx, tag in enumerate(cap["planes"]):
        ap = tag_to_plane[tag]
        planes[ap] = [int(ch) for ch in bits_str[idx*W:(idx+1)*W]]
    assert all(p is not None for p in planes)

    nibbles = []
    for w in range(W):
        exp_word = [planes[j][w] for j in range(7)]
        canon = [0] * 7
        for j in range(7):
            canon[perm[j]] = exp_word[j] ^ pol[j]
        nibbles.append(hamming74_dec(canon))

    # Try high-nibble-first then low-nibble-first against trailing CRC32be
    msg = None
    for order in ("hi_first", "lo_first"):
        bs = bytearray()
        for i in range(0, len(nibbles), 2):
            if order == "hi_first":
                bs.append((nibbles[i] << 4) | nibbles[i+1])
            else:
                bs.append((nibbles[i+1] << 4) | nibbles[i])
        body, crc_b = bytes(bs[:-4]), bytes(bs[-4:])
        if (zlib.crc32(body) & 0xFFFFFFFF) == struct.unpack(">I", crc_b)[0]:
            msg = body.decode("ascii")
            break
    assert msg is not None, "Sheared codebook CRC failed"
    return f"{msg}|{','.join(str(x) for x in perm)}|{''.join(str(x) for x in pol)}"

def solve_observations(spec, data):
    obs = data[0]["json"]
    if "mixed-radix digits" in spec:
        bases = obs["bases"]
        K = len(bases)
        def to_digits(x):
            ds = []
            for b in bases:
                ds.append(x % b); x //= b
            return ds
        probes = [(to_digits(x), vec) for x, vec in obs["probes"]]
        perm = []
        for s in range(K):
            cands = [c for c in range(K) if all(vec[s] == d[c] for d, vec in probes)]
            assert len(cands) == 1
            perm.append(cands[0])
        tgt_d = [0] * K
        for s, c in enumerate(perm):
            tgt_d[c] = obs["target"][s]
        val = 0; mult = 1
        for d, b in zip(tgt_d, bases):
            val += d * mult; mult *= b
        ans = str(val)
    elif "L←L XOR F(R), then R←R XOR G(L)" in spec:
        probes = obs["probes"]
        ans = None
        for swap_nib in (False, True):
            F, G = {}, {}
            ok = True
            for x, y in probes:
                L, R = (x & 15, x >> 4) if swap_nib else (x >> 4, x & 15)
                Lp, Rp = (y & 15, y >> 4) if swap_nib else (y >> 4, y & 15)
                fval = L ^ Lp
                gval = R ^ Rp
                if (R in F and F[R] != fval) or (Lp in G and G[Lp] != gval):
                    ok = False; break
                F[R] = fval; G[Lp] = gval
            if ok and len(F) == 16 and len(G) == 16:
                out = bytearray()
                for y in obs["target"]:
                    Lp, Rp = (y & 15, y >> 4) if swap_nib else (y >> 4, y & 15)
                    R = Rp ^ G[Lp]
                    L = Lp ^ F[R]
                    out.append(((R << 4) | L) if swap_nib else ((L << 4) | R))
                cand = out.decode("ascii")
                if hashlib.sha256(cand.encode("ascii")).hexdigest() == obs["answer_sha256"]:
                    ans = cand; break
        assert ans is not None
    elif "adding a*cell[j]+b modulo" in spec:
        p = obs["p"]
        by_ch = defaultdict(list)
        for ch, bef, aft in obs["probes"]:
            by_ch[ch].append((bef, aft))
        n = len(obs["terminal"])
        ops_map = {}
        for ch, pts in by_ch.items():
            # Identify cell i as the most frequently changed index
            ch_cnt = Counter()
            for bef, aft in pts:
                for idx in range(n):
                    if bef[idx] != aft[idx]:
                        ch_cnt[idx] += 1
            i = ch_cnt.most_common(1)[0][0]
            # Filter probes where only cell i changed (or all probes, use voting on (j, a, b))
            best = (0, None)
            for j in range(n):
                if j == i: continue
                votes = Counter()
                for idx1 in range(len(pts)):
                    b1, a1 = pts[idx1]
                    d1 = (a1[i] - b1[i]) % p
                    for idx2 in range(idx1 + 1, len(pts)):
                        b2, a2 = pts[idx2]
                        dx = (b2[j] - b1[j]) % p
                        if dx == 0: continue
                        d2 = (a2[i] - b2[i]) % p
                        a = ((d2 - d1) * pow(dx, -1, p)) % p
                        if a == 0: continue
                        b = (d1 - a * b1[j]) % p
                        votes[(a, b)] += 1
                if votes:
                    (a, b), _ = votes.most_common(1)[0]
                    # Count exact full-vector matches
                    m = sum(1 for bef, aft in pts if all(
                        (aft[k] == (bef[k] + a * bef[j] + b) % p if k == i else aft[k] == bef[k])
                        for k in range(n)
                    ))
                    if m > best[0]:
                        best = (m, (i, j, a, b))
            assert best[1] is not None
            ops_map[ch] = best[1]
        state = list(obs["terminal"])
        for ch in reversed(obs["program"]):
            i, j, a, b = ops_map[ch]
            state[i] = (state[i] - a * state[j] - b) % p
        ans = ",".join(str(x) for x in state)
    elif "circular-convolution kernel over F" in spec:
        p = obs["p"]
        probes = obs["probes"]
        L = len(probes[0][0])
        def solve_mod_p(mat, rhs):
            m = [list(r) + [b] for r, b in zip(mat, rhs)]
            n = len(rhs)
            for col in range(n):
                piv = None
                for r in range(col, n):
                    if m[r][col] % p != 0: piv = r; break
                if piv is None: return None
                m[col], m[piv] = m[piv], m[col]
                inv = pow(m[col][col], -1, p)
                rc = m[col]
                for j in range(col, n + 1): rc[j] = (rc[j] * inv) % p
                for r in range(n):
                    if r != col and m[r][col]:
                        f = m[r][col]; rr = m[r]
                        for j in range(col, n + 1): rr[j] = (rr[j] - f * rc[j]) % p
            return [m[i][n] for i in range(n)]
        # Build equations from probes to find h[0..L-1] such that y[k] = sum_m h[m]*x[(k-m)%L] mod p
        h = None
        for x, y in probes:
            mat = [[x[(k - m) % L] % p for m in range(L)] for k in range(L)]
            cand = solve_mod_p(mat, [v % p for v in y])
            if cand is not None:
                # Verify on all probes
                ok = True
                for px, py in probes:
                    for k in range(L):
                        if sum(cand[m] * px[(k - m) % L] for m in range(L)) % p != py[k] % p:
                            ok = False; break
                    if not ok: break
                if ok:
                    h = cand; break
        assert h is not None
        # Invert circulant matrix H to get inverse kernel h_inv
        H_mat = [[h[(k - m) % L] % p for m in range(L)] for k in range(L)]
        out_b = bytearray()
        for y in obs["target"]:
            x = solve_mod_p(H_mat, [v % p for v in y])
            assert x is not None and all(0 <= v < 256 for v in x)
            out_b.extend(x)
        ans = out_b.rstrip(b"\x00").decode("ascii")
    elif "p^k(input),p^(k+1)(input)" in spec:
        inv_p = {z: y for x, y, z in obs["probes"]}
        ans = ",".join(str(inv_p[t]) for t in obs["target"])
    elif "the product of exactly two distinct lower bits" in spec:
        W = obs["width"]
        probes = obs["probes"]
        xs = [p[0] for p in probes]
        ys = [p[1] for p in probes]
        N = len(probes)

        def solve_affine_gf2(nbits, rhs_bits):
            # unknowns: bit 0 is const 1, bits 1..nbits are x_0..x_{nbits-1}
            pivots = {}
            for k in range(N):
                mask = 1 | ((xs[k] & ((1 << nbits) - 1)) << 1)
                b = rhs_bits[k]
                while mask:
                    lsb = mask & -mask
                    col = lsb.bit_length() - 1
                    if col in pivots:
                        pm, pb = pivots[col]
                        mask ^= pm; b ^= pb
                    else:
                        pivots[col] = (mask, b); break
                if mask == 0 and b == 1:
                    return None
            sol = 0
            for col in sorted(pivots.keys(), reverse=True):
                pm, pb = pivots[col]
                if pb ^ ((pm & sol).bit_count() & 1):
                    sol |= (1 << col)
            return sol

        funcs = [] # (affine_mask, quad_pair_or_None)
        for i in range(W):
            diff = [((ys[k] >> i) & 1) ^ ((xs[k] >> i) & 1) for k in range(N)]
            if i < 2:
                sol = solve_affine_gf2(i, diff)
                assert sol is not None
                funcs.append((sol, None))
            else:
                found_i = None
                for a in range(i):
                    for b in range(a + 1, i):
                        rhs = [diff[k] ^ (((xs[k] >> a) & 1) & ((xs[k] >> b) & 1)) for k in range(N)]
                        sol = solve_affine_gf2(i, rhs)
                        if sol is not None:
                            found_i = (sol, (a, b))
                            break
                    if found_i is not None:
                        break
                assert found_i is not None, f"Failed triangular bit {i}"
                funcs.append(found_i)

        out_b = bytearray()
        for y in obs["target"]:
            x = 0
            for i in range(W):
                sol, qp = funcs[i]
                mask = 1 | ((x & ((1 << i) - 1)) << 1)
                fi = (mask & sol).bit_count() & 1
                if qp is not None:
                    a, b = qp
                    fi ^= ((x >> a) & 1) & ((x >> b) & 1)
                xi = ((y >> i) & 1) ^ fi
                if xi:
                    x |= (1 << i)
            out_b.extend(x.to_bytes(W // 8, "little"))
        ans = out_b.rstrip(b"\x00").decode("ascii")
    elif "c[i]=m[i]+k[i mod period]+a*c[i-1] mod 251" in spec:
        probes = obs["probes"]
        best = None
        for a in range(251):
            # Precompute r[s][i] = (c[i] - m[i] - a*c[i-1]) % 251 for i >= 1
            rs = [[(c[i] - m[i] - a * c[i-1]) % 251 for i in range(1, len(m))] for m, c in probes]
            for P in range(5, 11):
                mism = 0
                ks = [0] * P
                for j in range(P):
                    vals = [r[i-1] for r in rs for i in range(1, len(r)+1) if i % P == j]
                    val, cnt = Counter(vals).most_common(1)[0]
                    ks[j] = val
                    mism += len(vals) - cnt
                    if mism > 3: break
                if mism <= 3:
                    if best is None or mism < best[0]:
                        best = (mism, a, P, ks)
        assert best is not None
        mism, a, P, ks = best
        # Recover c0 = (k[0] + a*IV) % 251 from i=0 across probes
        c0_vals = [(c[0] - m[0]) % 251 for m, c in probes]
        c0 = Counter(c0_vals).most_common(1)[0][0]
        tgt = obs["target"]
        out = [((tgt[0] - c0) % 251)]
        for i in range(1, len(tgt)):
            out.append((tgt[i] - ks[i % P] - a * tgt[i-1]) % 251)
        ans = bytes(out).decode("ascii")
    elif "Every state has a distinct input-to-output bijection" in spec:
        trans = {(s, out): (inp, ns) for s, inp, out, ns in obs["probes"]}
        st = 0; out_s = []
        for y in obs["target"]:
            inp, st = trans[(st, y)]; out_s.append(str(inp))
        ans = "".join(out_s)
    elif "S←a*S+b*input" in spec or "modular linear state update" in spec:
        p = obs["p"]
        s0, x0, n0 = obs["probes"][0]; s1, x1, n1 = obs["probes"][1]
        inv_det = pow((s0*x1 - s1*x0) % p, -1, p)
        a = ((n0*x1 - n1*x0) * inv_det) % p; b = ((s0*n1 - s1*n0) * inv_det) % p
        inv_a = pow(a, -1, p); S = obs["terminal"]
        for x in reversed(obs["inputs"]): S = ((S - b*x) * inv_a) % p
        ans = str(S)
    elif "square of cell j" in spec:
        cells = [int(x) for x in obs["terminal"]]
        for i, j, c in reversed(obs["operations"]): cells[i] -= c * (cells[j] ** 2)
        ans = ",".join(str(x) for x in cells)
    elif "bit permutation and XOR mask act on each 32-bit cell" in spec:
        probes = obs["probes"]
        mapping = []
        for j in range(32):
            best = max(((sum(1 for x, y in probes if ((y >> j) & 1) == (((x >> i) & 1) ^ m)), i, m) for i in range(32) for m in (0, 1)))
            mapping.append(best)
        out_b = bytearray()
        for y in obs["target"]:
            x = 0
            for j, (_, i, m) in enumerate(mapping):
                if ((y >> j) & 1) ^ m: x |= (1 << i)
            out_b.extend(struct.pack("<I", x))
        ans = out_b.decode("ascii")
    elif "affine bijection over F" in spec:
        p = obs["p"]; by_l = defaultdict(list)
        for ch, x, y in obs["probes"]: by_l[ch].append((x, y))
        aff = {}
        for ch, pts in by_l.items():
            (x0, y0), (x1, y1) = pts[0], pts[1]
            a = ((y1 - y0) * pow((x1 - x0) % p, -1, p)) % p
            aff[ch] = (a, (y0 - a*x0) % p)
        val = obs["terminal"]
        for ch in reversed(obs["program"]):
            a, b = aff[ch]; val = ((val - b) * pow(a, -1, p)) % p
        ans = str(val)
    elif "ANDXOR" in spec:
        probes = obs["probes"]; nreg = len(obs["terminal"])
        opcodes = sorted({ins[0] for p in probes for ins in p[1]} | {ins[0] for ins in obs["program"]})
        all_ops = ["XOR", "ADD", "ROT", "SWAP", "MIX", "MUL", "ANDXOR"]
        reg_ops = {"SWAP", "MIX", "ANDXOR"}
        def apply_op(r, op, a, b):
            if op == "XOR": r[a] ^= (b & 0xFFFF)
            elif op == "ADD": r[a] = (r[a] + b) & 0xFFFF
            elif op == "ROT":
                s = b & 15; x = r[a]; r[a] = ((x << s) | (x >> (16 - s))) & 0xFFFF if s else x
            elif op == "SWAP": r[a], r[b] = r[b], r[a]
            elif op == "MIX": r[a] = (r[a] + r[b]) & 0xFFFF
            elif op == "MUL": r[a] = (r[a] * ((2*b + 1) & 0xFFFF)) & 0xFFFF
            elif op == "ANDXOR": r[a] ^= (r[b] & 0xFFF0)
        def inv_op(r, op, a, b):
            if op == "XOR": r[a] ^= (b & 0xFFFF)
            elif op == "ADD": r[a] = (r[a] - b) & 0xFFFF
            elif op == "ROT":
                s = b & 15; x = r[a]; r[a] = ((x >> s) | (x << (16 - s))) & 0xFFFF if s else x
            elif op == "SWAP": r[a], r[b] = r[b], r[a]
            elif op == "MIX": r[a] = (r[a] - r[b]) & 0xFFFF
            elif op == "MUL": r[a] = (r[a] * pow((2*b + 1) & 0xFFFF, -1, 65536)) & 0xFFFF
            elif op == "ANDXOR": r[a] ^= (r[b] & 0xFFF0)
        must_imm = {ins[0] for p in probes for ins in p[1] if ins[2] >= nreg or ins[2] == ins[1]}
        opmap = None
        for perm in itertools.permutations(all_ops):
            mp = dict(zip(opcodes, perm))
            if any(mp[o] in reg_ops for o in must_imm): continue
            ok = True
            for bef, ins, aft in probes:
                r = list(bef)
                for opc, a, b in ins:
                    if mp[opc] in reg_ops and b >= nreg: ok = False; break
                    apply_op(r, mp[opc], a, b)
                if not ok or r != aft: ok = False; break
            if ok: opmap = mp; break
        state = list(obs["terminal"])
        for opc, a, b in reversed(obs["program"]): inv_op(state, opmap[opc], a, b)
        ans = ",".join(str(x) for x in state)
    elif "modulus 3,5,7,11" in spec:
        probes = obs["probes"]
        opcodes = sorted({ins[0] for p in probes for ins in p[1]} | {ins[0] for ins in obs["program"]})
        opmap = None
        for perm in itertools.permutations([3, 5, 7, 11]):
            mp = dict(zip(opcodes, perm))
            ok = True
            for bef, ins, aft in probes:
                r = list(bef)
                for opc, a, b, c in ins:
                    m = mp[opc]
                    if (r[b] % m) < (r[c] % m): r[a] = (r[a] + r[b]) & 0xFF
                    else: r[a] ^= r[c]
                if r != aft: ok = False; break
            if ok: opmap = mp; break
        state = list(obs["terminal"])
        for opc, a, b, c in reversed(obs["program"]):
            m = opmap[opc]
            if (state[b] % m) < (state[c] % m): state[a] = (state[a] - state[b]) & 0xFF
            else: state[a] ^= state[c]
        ans = bytes(state).hex()
    elif "Physical four-byte instructions reorder logical opcode,a,b,c" in spec:
        asm, traces, prog, term = obs["assembly"], obs["traces"], obs["program"], obs["terminal"]
        best = None
        for src in itertools.permutations([0, 1, 2, 3]):
            masks = [Counter(phys[j] ^ log[src[j]] for log, phys in asm).most_common(1)[0][0] for j in range(4)]
            m = sum(1 for log, phys in asm if all(phys[j] == (log[src[j]] ^ masks[j]) for j in range(4)))
            if best is None or m > best[0]: best = (m, list(src), masks)
        _, src, masks = best
        def unpack(phys):
            log = [0]*4
            for j in range(4): log[src[j]] = phys[j] ^ masks[j]
            return tuple(log)
        ut = [(bef, [unpack(p) for p in ins], aft) for bef, ins, aft in traces]
        up = [unpack(p) for p in prog]
        opcodes = sorted({ins[0] for _, il, _ in ut for ins in il} | {ins[0] for ins in up})
        opmap = None
        for perm in itertools.permutations(["XORBC", "ADDSUB", "ROT", "SWAP"]):
            mp = dict(zip(opcodes, perm))
            ok = True
            for bef, il, aft in ut:
                r = list(bef)
                for opc, a, b, c in il:
                    op = mp[opc]
                    if op == "XORBC": r[a] ^= (r[b] ^ r[c])
                    elif op == "ADDSUB": r[a] = (r[a] + r[b] - r[c]) & 0xFF
                    elif op == "ROT":
                        s = r[b] & 7; x = r[a]; r[a] = ((x << s) | (x >> (8 - s))) & 0xFF if s else x
                    elif op == "SWAP": r[a], r[b] = r[b], r[a]
                if r != aft: ok = False; break
            if ok: opmap = mp; break
        state = list(term)
        for opc, a, b, c in reversed(up):
            op = opmap[opc]
            if op == "XORBC": state[a] ^= (state[b] ^ state[c])
            elif op == "ADDSUB": state[a] = (state[a] - state[b] + state[c]) & 0xFF
            elif op == "ROT":
                s = state[b] & 7; x = state[a]; state[a] = ((x >> s) | (x << (8 - s))) & 0xFF if s else x
            elif op == "SWAP": state[a], state[b] = state[b], state[a]
        ans = bytes(state).hex()
    else:
        raise NotImplementedError(f"Unknown observations spec:\n{spec}")
    if "answer_sha256" in obs:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == obs["answer_sha256"], f"SHA mismatch for {spec[:40]}"
    return ans

def solve_rational_refraction(spec, data):
    fr = data[0]["json"]
    p = fr["prime"]
    dp_deg = fr["numerator_degree"]
    dq_deg = fr["denominator_degree"]
    faults = fr["faults"]
    rows = fr["rows"]
    N = len(rows)
    K = (dp_deg + 1) + dq_deg

    def solve_mod_p(mat, rhs):
        m = [list(r) + [b] for r, b in zip(mat, rhs)]
        n = len(rhs)
        for col in range(n):
            piv = None
            for r in range(col, n):
                if m[r][col] % p != 0:
                    piv = r; break
            if piv is None:
                return None
            m[col], m[piv] = m[piv], m[col]
            inv = pow(m[col][col], -1, p)
            rowc = m[col]
            for j in range(col, n + 1):
                rowc[j] = (rowc[j] * inv) % p
            for r in range(n):
                if r != col and m[r][col]:
                    f = m[r][col]
                    rr = m[r]
                    for j in range(col, n + 1):
                        rr[j] = (rr[j] - f * rowc[j]) % p
        return [m[i][n] for i in range(n)]

    # Precompute equation rows: [1, x, ..., x^dp, -y, -yx, ..., -yx^(dq-1)] = y * x^dq (mod p)
    eqs = []
    rhss = []
    for x, y in rows:
        px = [1]
        for _ in range(max(dp_deg, dq_deg)):
            px.append((px[-1] * x) % p)
        row = [px[j] for j in range(dp_deg + 1)] + [(-y * px[j]) % p for j in range(dq_deg)]
        eqs.append(row)
        rhss.append((y * px[dq_deg]) % p)

    rng = random.Random(77)
    target = N - faults
    sol = None
    for _ in range(50000):
        idxs = rng.sample(range(N), K)
        v = solve_mod_p([eqs[i] for i in idxs], [rhss[i] for i in idxs])
        if v is None: continue
        num = v[:dp_deg + 1]
        den = v[dp_deg + 1:] + [1]
        if num[-1] == 0: continue
        good = 0
        bad_x = []
        valid = True
        for x, y in rows:
            # eval num(x) / den(x)
            nv = 0
            for c in reversed(num): nv = (nv * x + c) % p
            dv = 0
            for c in reversed(den): dv = (dv * x + c) % p
            if dv == 0: valid = False; break
            if (nv * pow(dv, -1, p)) % p == y:
                good += 1
            else:
                bad_x.append(x)
        if valid and good == target:
            sol = (num, den, sorted(bad_x))
            break
    assert sol is not None
    num, den, bad_x = sol
    return "|".join([
        ",".join(str(c) for c in num),
        ",".join(str(c) for c in den),
        ",".join(str(x) for x in bad_x),
    ])

def solve_textile_codec(spec, data):
    ev = {e["name"]: e for e in data}
    card = ev["archive-card.json"]["json"]
    cal = ev["codec-calibration.json"]["json"]
    # 1. Recover initial MTF table from witnesses
    table_len = len(cal["possible_characters"])
    init_mtf = [0] * table_len
    for w in cal["witnesses"]:
        val, cnt = Counter(w["observations"]).most_common(1)[0]
        assert cnt >= 3
        init_mtf[w["index"]] = val
    assert len(set(init_mtf)) == table_len

    def inv_bwt_all(L):
        # Standard inverse BWT: given last column L of length n,
        # LF[i] = rank of L[i] in F. Walking backwards from row r gives reversed string,
        # wait: F[i] is first char of row i, L[i] is last char of row i.
        # If row r is the original string S[0..n-1], then:
        # L[r] = S[n-1], L[LF[r]] = S[n-2], ..., L[LF^(n-1)(r)] = S[0]!
        n = len(L)
        counts = Counter(L)
        chars = sorted(counts.keys())
        first_occ = {}
        tot = 0
        for ch in chars:
            first_occ[ch] = tot
            tot += counts[ch]
        seen = Counter()
        LF = [0] * n
        for i, ch in enumerate(L):
            LF[i] = first_occ[ch] + seen[ch]
            seen[ch] += 1
        # Collect unique rotations from all starting rows r
        # Wait: walk backwards from r for n steps -> S[n-1], S[n-2], ..., S[0]
        results = set()
        for r in range(n):
            cur = r
            out = bytearray(n)
            ok = True
            for k in range(n - 1, -1, -1):
                out[k] = L[cur]
                cur = LF[cur]
            if cur == r:
                results.add(bytes(out))
        return results

    chunks_by_idx = defaultdict(list) # idx -> list of (crc, prev_low, msg_bytes)
    for name, item in ev.items():
        if not name.startswith("weaves/"):
            continue
        raw = base64.b64decode(item["base64"])
        if len(raw) < 7:
            continue
        crc_exp, usize, prev_low = struct.unpack(">IHB", raw[:7])
        stream = raw[7:]
        if len(stream) % 2 != 0:
            continue
        # Decode RLE
        mtf_idxs = []
        bad = False
        for i in range(0, len(stream), 2):
            cnt, idx = stream[i], stream[i+1]
            if cnt == 0 or idx >= table_len:
                bad = True; break
            mtf_idxs.extend([idx] * cnt)
        if bad or len(mtf_idxs) != usize:
            continue
        # Inverse MTF
        tbl = list(init_mtf)
        L = bytearray(usize)
        for i, idx in enumerate(mtf_idxs):
            ch = tbl.pop(idx)
            tbl.insert(0, ch)
            L[i] = ch
        # Try inverse BWT primary rows
        for cand in inv_bwt_all(L):
            if (zlib.crc32(cand) & 0xFFFFFFFF) == crc_exp:
                if len(cand) >= 4 and cand[2:3] == b"|" and cand[:2].isdigit():
                    cidx = int(cand[:2].decode("ascii"))
                    chunks_by_idx[cidx].append((crc_exp, prev_low, cand[3:].decode("ascii")))
    parts = card["parts"]
    # Chain from 0..parts-1 (or verify via prev_low and terminal_crc32 and archive_sha256)
    # Deduplicate candidates per chunk index
    cands_per_idx = [list(set(chunks_by_idx[i])) for i in range(parts)]
    # Backtrack / chain
    def search(i, prev_crc, acc):
        if i == parts:
            if prev_crc != card["terminal_crc32"]:
                return None
            msg = "".join(acc)
            if hashlib.sha256(msg.encode("ascii")).hexdigest() == card["archive_sha256"]:
                return msg
            return None
        for crc, pl, msg in cands_per_idx[i]:
            if i == 0:
                if pl != 0: continue
            else:
                if pl != (prev_crc & 0xFF): continue
            res = search(i + 1, crc, acc + [msg])
            if res is not None:
                return res
        return None
    res = search(0, 0, [])
    if res is None:
        # In case chunk 0 has non-zero prev_low
        for crc0, pl0, msg0 in cands_per_idx[0]:
            res = search(1, crc0, [msg0])
            if res is not None:
                break
    assert res is not None, f"Failed to chain textile chunks: {[len(x) for x in cands_per_idx]}"
    return res

def solve_interaction_ghost(spec, data):
    s = data[0]["json"]
    F = s["features"]
    B = s["bound"]
    corrupt = s["corrupt_rows"]
    rows = s["rows"]
    N = len(rows)
    target = N - corrupt
    ids = [r["id"] for r in rows]
    ys = np.array([r["output"] for r in rows], dtype=float)
    ys_int = ys.astype(int)

    found = []
    rng = random.Random(101)
    for a in range(F):
        for b in range(a + 1, F):
            X = np.array([[1] + r["features"] + [r["features"][a] * r["features"][b]] for r in rows], dtype=float)
            X_int = X.astype(int)
            K = F + 2
            # 1. Try L1 minimization
            c = np.zeros(K + 2*N); c[K:] = 1.0
            A_eq = np.zeros((N, K + 2*N))
            A_eq[:, :K] = X; A_eq[:, K:K+N] = np.eye(N); A_eq[:, K+N:] = -np.eye(N)
            bounds = [(-B, B)]*K + [(0, None)]*(2*N)
            res = linprog(c, A_eq=A_eq, b_eq=ys, bounds=bounds, method="highs")
            sol_w = None
            if res.success:
                w = np.round(res.x[:K]).astype(int)
                if np.max(np.abs(res.x[:K] - w)) < 1e-5 and w[-1] != 0 and int(np.sum(X_int @ w == ys_int)) == target:
                    sol_w = w
            # 2. Fallback RANSAC if L1 didn't hit exact
            if sol_w is None:
                for _ in range(1000):
                    idxs = rng.sample(range(N), K)
                    try:
                        wf = np.linalg.solve(X[idxs], ys[idxs])
                    except np.linalg.LinAlgError:
                        continue
                    w = np.round(wf).astype(int)
                    if np.max(np.abs(wf - w)) > 1e-5 or w[-1] == 0 or np.any(w < -B) or np.any(w > B):
                        continue
                    if int(np.sum(X_int @ w == ys_int)) == target:
                        sol_w = w
                        break
            if sol_w is not None:
                bad = sorted(ids[i] for i in range(N) if int(X_int[i] @ sol_w) != int(ys_int[i]))
                found.append((a, b, sol_w, bad))
    assert len(found) == 1, f"Interaction ghost found {len(found)}"
    a, b, w, bad = found[0]
    return f"{a},{b}|{','.join(str(int(v)) for v in w)}|{','.join(bad)}"

def solve_spectrum_card(spec, data):
    import wave, io
    ev = {e["name"]: e for e in data}
    card = ev["terminal-card.json"]["json"]
    def read_wav(b64):
        with wave.open(io.BytesIO(base64.b64decode(b64)), "rb") as w:
            return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float)
    sr, tr = read_wav(ev["training.wav"]["base64"])
    sr2, rec = read_wav(ev["recording.wav"]["base64"])
    assert sr == sr2
    tr_syms = card["training_symbols"]
    dur_tr = len(tr) // len(tr_syms)
    factor = dur_tr / card["nominal_training_samples"]
    cands = card["nominal_frequency_candidates"]
    freqs = [(f, f / factor) for f in cands]

    def decode_seg(seg):
        n = len(seg)
        t = np.arange(n) / sr
        w = np.hanning(n)
        sw = seg * w
        # Vectorized DFT at candidate actual frequencies
        f_acts = np.array([fa for _, fa in freqs])
        E = np.exp(-2j * np.pi * np.outer(f_acts, t))
        mags = np.abs(E @ sw)
        idx = np.argpartition(mags, -2)[-2:]
        pair = tuple(sorted([cands[idx[0]], cands[idx[1]]]))
        return pair

    sym_to_pair = {}
    pair_to_sym = {}
    for i, ch in enumerate(tr_syms):
        p = decode_seg(tr[i*dur_tr:(i+1)*dur_tr])
        sym_to_pair[ch] = p
        pair_to_sym[p] = ch
    assert len(pair_to_sym) == len(tr_syms)

    # Find active start (and search nearby) and duration delta
    nz = np.where(np.abs(rec) > 100)[0]
    approx_start = int(nz[0])
    approx_span = int(nz[-1] - nz[0] + 1)
    sync = card["sync"]
    alphabet = card["alphabet"]
    plen = card["payload_symbols"]
    total_syms = len(sync) + plen + 7

    # Try matching candidates for (d0, d1) and start around approx_start
    found_msg = None
    for delta in card["actual_duration_delta_candidates"]:
        for d0, d1 in [(dur_tr, dur_tr + delta), (dur_tr + delta, dur_tr), (dur_tr - delta, dur_tr), (dur_tr, dur_tr - delta)]:
            n0 = (total_syms + 1) // 2
            n1 = total_syms // 2
            tot_len = n0 * d0 + n1 * d1
            if abs(tot_len - approx_span) > 200:
                continue
            # Check start candidates near approx_start (and exact start where first nonzero begins)
            starts = sorted(set([approx_start, approx_start - 1, approx_start - 2, max(0, approx_start - 5)] +
                                list(range(max(card["start_interval"][0], approx_start - 10), min(card["start_interval"][1], approx_start + 10) + 1))))
            for st in starts:
                if st + tot_len > len(rec): continue
                # Decode sync first
                pos = st
                sync_dec = []
                for k in range(len(sync)):
                    dk = d0 if (k % 2 == 0) else d1
                    p = decode_seg(rec[pos:pos+dk])
                    sync_dec.append(pair_to_sym.get(p, "?"))
                    pos += dk
                if "".join(sync_dec) != sync:
                    continue
                # Decode payload + 7 CRC digits
                rest = []
                for k in range(len(sync), total_syms):
                    dk = d0 if (k % 2 == 0) else d1
                    p = decode_seg(rec[pos:pos+dk])
                    rest.append(pair_to_sym.get(p, "?"))
                    pos += dk
                if "?" in rest:
                    continue
                payload = "".join(rest[:plen])
                crc_digits = "".join(rest[plen:])
                crc_val = zlib.crc32(payload.encode("ascii")) & 0xFFFFFFFF
                # Base-32 encode crc_val into 7 alphabet-indexed digits MSB-first
                exp_digits = "".join(alphabet[(crc_val >> (5 * (6 - j))) & 31] for j in range(7))
                if crc_digits == exp_digits:
                    found_msg = payload
                    break
            if found_msg is not None:
                break
        if found_msg is not None:
            break
    assert found_msg is not None, "Failed to decode Spectrum Card recording"
    pairs_str = ",".join(f"{sym_to_pair[ch][0]}/{sym_to_pair[ch][1]}" for ch in alphabet)
    return f"{found_msg}|{pairs_str}"

def solve_frozen_recurrence(spec, data):
    rec = data[0]["json"]
    p = rec["modulus"]
    order = rec["order"]
    traces = rec["traces"]
    seed = rec["terminal_seed"]
    fcount = rec["forecast_count"]

    def solve_mod_p(mat, rhs):
        m = [list(r) + [b] for r, b in zip(mat, rhs)]
        n = len(rhs)
        for col in range(n):
            piv = None
            for r in range(col, n):
                if m[r][col] % p != 0: piv = r; break
            if piv is None: return None
            m[col], m[piv] = m[piv], m[col]
            inv = pow(m[col][col], -1, p)
            rc = m[col]
            for j in range(col, n + 1): rc[j] = (rc[j] * inv) % p
            for r in range(n):
                if r != col and m[r][col]:
                    f = m[r][col]; rr = m[r]
                    for j in range(col, n + 1): rr[j] = (rr[j] - f * rc[j]) % p
        return [m[i][n] for i in range(n)]

    # Each trace has exact seed t[:order], then t[order:] with exactly 1 altered entry
    # Row for t[order]: newest-first = [t[order-1], t[order-2], ..., t[0]]
    rows = [list(reversed(t[:order])) for t in traces]
    rhss = [t[order] for t in traces]
    rng = random.Random(55)
    coeffs = None
    for _ in range(5000):
        idxs = rng.sample(range(len(traces)), order)
        c = solve_mod_p([rows[i] for i in idxs], [rhss[i] for i in idxs])
        if c is None: continue
        # Check every trace has exactly 1 mismatch in t[order:]
        ok = True
        for t in traces:
            seq = list(t[:order])
            mism = 0
            for k in range(order, len(t)):
                nxt = sum(c[j] * seq[-1 - j] for j in range(order)) % p
                seq.append(nxt)
                if nxt != t[k]:
                    mism += 1
                    if mism > 1: ok = False; break
            if not ok or mism != 1:
                ok = False; break
        if ok:
            coeffs = c
            break
    assert coeffs is not None
    seq = list(seed)
    out = []
    for _ in range(fcount):
        nxt = sum(coeffs[j] * seq[-1 - j] for j in range(order)) % p
        seq.append(nxt)
        out.append(nxt)
    return ",".join(str(x) for x in coeffs) + "|" + ",".join(str(x) for x in out)

def solve_trellis_echo(spec, data):
    ev = {e["name"]: e["json"] for e in data}
    cap = ev["capture.json"]
    ke = ev["known-experiments.json"]
    mem = ke["memory"]
    nch = ke["output_channels"]
    state_mask = (1 << mem) - 1
    nstates = 1 << mem

    # 1. Infer (mask, polarity) per output channel
    xs_all = []
    ys_all = [[] for _ in range(nch)]
    for tr in ke["training"]:
        inp = [int(c) for c in tr["input"]]
        out = [int(c) for c in tr["output"]]
        h = 0
        for t, b in enumerate(inp):
            x = (h << 1) | b
            xs_all.append(x)
            for c in range(nch):
                ys_all[c].append(out[nch * t + c])
            h = x & state_mask

    masks = []
    pols = []
    for c in range(nch):
        yc = ys_all[c]
        best = None
        for m in range(1, 1 << (mem + 1)):
            for pol in (0, 1):
                err = sum(1 for x, y in zip(xs_all, yc) if (((x & m).bit_count() & 1) ^ pol) != y)
                if best is None or err < best[0]:
                    best = (err, m, pol)
        masks.append(best[1])
        pols.append(best[2])

    # 2. Viterbi decoding
    enc = [int(c) for c in cap["encoded"]]
    T = len(enc) // nch
    pbits = cap["payload_bytes"] * 8
    assert T == pbits + cap["tail_bits"]

    # Precompute transitions: (state, b) -> (next_state, out_tuple)
    trans = {}
    for s in range(nstates):
        for b in (0, 1):
            x = (s << 1) | b
            ns = x & state_mask
            outs = tuple((((x & masks[c]).bit_count() & 1) ^ pols[c]) for c in range(nch))
            trans[(s, b)] = (ns, outs)

    INF = 10**9
    dp = [INF] * nstates
    dp[0] = 0
    parent = [[None] * nstates for _ in range(T)]
    for t in range(T):
        obs_t = tuple(enc[nch*t:nch*(t+1)])
        ndp = [INF] * nstates
        allowed_b = (0,) if t >= pbits else (0, 1)
        for s in range(nstates):
            if dp[s] >= INF: continue
            for b in allowed_b:
                ns, outs = trans[(s, b)]
                d = sum(1 for a, o in zip(outs, obs_t) if a != o)
                cand = dp[s] + d
                if cand < ndp[ns]:
                    ndp[ns] = cand
                    parent[t][ns] = (s, b)
        dp = ndp

    # Backtrack from state 0
    bits = [0] * T
    cur = 0
    for t in range(T - 1, -1, -1):
        ps, b = parent[t][cur]
        bits[t] = b
        cur = ps
    assert cur == 0

    msg = None
    for order in ("msb", "lsb"):
        bs = bytearray()
        for i in range(0, pbits, 8):
            val = 0
            for j in range(8):
                if order == "msb":
                    val = (val << 1) | bits[i + j]
                else:
                    val |= (bits[i + j] << j)
            bs.append(val)
        body, crc_b = bytes(bs[:-4]), bytes(bs[-4:])
        if (zlib.crc32(body) & 0xFFFFFFFF) == struct.unpack(">I", crc_b)[0]:
            msg = body.decode("ascii")
            break
    assert msg is not None, "Trellis Echo CRC mismatch"
    return f"{msg}|{','.join(str(m) for m in masks)}|{''.join(str(p) for p in pols)}"

def solve_resonance_kernel(spec, data):
    ev = {e["name"]: e["json"] for e in data}
    cal = ev["impulse-calibration.json"]
    ring = ev["shuffled-ring.json"]
    L = cal["kernel_length"]
    c_lo, c_hi = cal["coefficient_range"]
    b_lo, b_hi = cal["bias_range"]
    faults = cal["faults"]
    trials = cal["trials"]
    N = len(trials)
    target = N - faults

    # y - x[0] = c[1]*x[1] + ... + c[L-1]*x[L-1] + bias
    K = L # (L-1) coeffs + 1 bias
    X = np.array([t[0][1:] + [1] for t in trials], dtype=float)
    y = np.array([t[1] - t[0][0] for t in trials], dtype=float)
    X_int = X.astype(int)
    y_int = y.astype(int)

    # L1 minimization
    c_vec = np.zeros(K + 2*N); c_vec[K:] = 1.0
    A_eq = np.zeros((N, K + 2*N))
    A_eq[:, :K] = X; A_eq[:, K:K+N] = np.eye(N); A_eq[:, K+N:] = -np.eye(N)
    bounds = [(c_lo, c_hi)]*(L-1) + [(b_lo, b_hi)] + [(0, None)]*(2*N)
    res = linprog(c_vec, A_eq=A_eq, b_eq=y, bounds=bounds, method="highs")
    sol_w = None
    if res.success:
        w = np.round(res.x[:K]).astype(int)
        if np.max(np.abs(res.x[:K] - w)) < 1e-5 and int(np.sum(X_int @ w == y_int)) == target:
            sol_w = w
    if sol_w is None:
        rng = random.Random(202)
        for _ in range(10000):
            idxs = rng.sample(range(N), K)
            try: wf = np.linalg.solve(X[idxs], y[idxs])
            except np.linalg.LinAlgError: continue
            w = np.round(wf).astype(int)
            if np.max(np.abs(wf - w)) > 1e-5: continue
            if int(np.sum(X_int @ w == y_int)) == target:
                sol_w = w; break
    assert sol_w is not None
    coeffs = [1] + [int(v) for v in sol_w[:-1]]
    bias = int(sol_w[-1])

    hist = ring["history_oldest_first"]
    samples = ring["samples"]
    M = len(samples)
    exp_crc = ring["message_crc32"]
    msg = None
    for shift in range(M):
        rot = samples[shift:] + samples[:shift]
        buf = list(hist)
        ok = True
        for val in rot:
            # val = m + sum_{k=1}^{L-1} coeffs[k] * buf[-k] + bias
            m = val - bias - sum(coeffs[k] * buf[-k] for k in range(1, L))
            if not (0 <= m <= 127):
                ok = False; break
            buf.append(m)
        if not ok: continue
        cand = bytes(buf[len(hist):])
        if (zlib.crc32(cand) & 0xFFFFFFFF) == exp_crc:
            msg = cand.decode("ascii")
            break
    assert msg is not None, "Failed to find circular shift for Resonance Kernel"
    return msg + "|" + ",".join(str(x) for x in coeffs + [bias])

def solve_latent_channel(spec, data):
    a = data[0]["json"]
    states = a["states"]
    S = len(states)
    tc = a["transition_cost"]
    ec = a["emission_cost"]
    start = a["start"]
    terminal = a["terminal"]
    obs = a["observations"]

    # dp[j] = (cost, path_str) after processing observations up to t
    dp = [(tc[start][j] + ec[j][obs[0]], states[j]) for j in range(S)]
    for o in obs[1:]:
        ndp = [None] * S
        for j in range(S):
            em = ec[j][o]
            ch = states[j]
            best = None
            for i in range(S):
                cand = (dp[i][0] + tc[i][j] + em, dp[i][1] + ch)
                if best is None or cand < best:
                    best = cand
            ndp[j] = best
        dp = ndp
    opt_cost, opt_path = dp[terminal]
    return f"{opt_cost}|{opt_path}"

def solve_labyrinth(spec, data):
    lab = data[0]["json"]
    grid = lab["rows"]
    H, W = len(grid), len(grid[0])
    tlim = lab["time_limit"]
    cell_id = {}
    cells = []
    start_id = goal_id = None
    for r in range(H):
        for c in range(W):
            ch = grid[r][c]
            if ch != "#":
                cid = len(cells)
                cell_id[(r, c)] = cid
                cells.append((r, c, ch))
                if ch == "S": start_id = cid
                elif ch == "X": goal_id = cid
    NC = len(cells)
    DIRS = [("D", 1, 0), ("L", 0, -1), ("R", 0, 1), ("U", -1, 0)]
    adj = [[] for _ in range(NC)]
    for cid, (r, c, ch) in enumerate(cells):
        for dname, dr, dc in DIRS:
            nr, nc = r + dr, c + dc
            if (nr, nc) in cell_id:
                ncid = cell_id[(nr, nc)]
                nch = cells[ncid][2]
                adj[cid].append((dname, ncid, nch, 3 if nch == "~" else 1))

    KEY_IDX = {"a": 0, "b": 1, "c": 2}
    DOOR_IDX = {"A": 0, "B": 1, "C": 2}
    SW_BIT = {"1": 1, "2": 2, "3": 4, "4": 8}
    POW3 = (1, 3, 9)

    def get_moves(cid, kd, sw, tm):
        out = []
        for dname, ncid, nch, cost in adj[cid]:
            ntm = (tm + cost) % 5
            nkd = kd; nsw = sw
            if nch == "!":
                if sw != 15: continue
            elif nch == "%":
                if (sw & 5) != 5: continue
            elif nch == "?":
                if ntm not in (0, 1): continue
            elif nch == "X":
                if kd != 26 or sw != 15: continue
            elif nch in DOOR_IDX:
                di = DOOR_IDX[nch]
                st = (kd // POW3[di]) % 3
                if st == 0: continue
                if st == 1: nkd = kd + POW3[di]
            elif nch in KEY_IDX:
                ki = KEY_IDX[nch]
                st = (kd // POW3[ki]) % 3
                if st == 0: nkd = kd + POW3[ki]
            elif nch in SW_BIT:
                nsw = sw ^ SW_BIT[nch]
            out.append((dname, ncid, nkd, nsw, ntm, cost))
        out.append(("W", cid, kd, sw, (tm + 1) % 5, 1))
        return out

    NSTATES = NC * 27 * 16 * 5
    INF = tlim + 1
    dist = [INF] * NSTATES
    def enc(cid, kd, sw, tm):
        return (((cid * 27 + kd) * 16 + sw) * 5 + tm)
    dist[enc(start_id, 0, 0, 0)] = 0
    buckets = [[] for _ in range(tlim + 1)]
    buckets[0].append((start_id, 0, 0, 0))
    T_opt = None
    for t in range(tlim + 1):
        b = buckets[t]
        if not b: continue
        for cid, kd, sw, tm in b:
            if dist[enc(cid, kd, sw, tm)] != t: continue
            if cid == goal_id and kd == 26 and sw == 15:
                T_opt = t; break
            for dname, ncid, nkd, nsw, ntm, cost in get_moves(cid, kd, sw, tm):
                nt = t + cost
                if nt <= tlim:
                    nst = enc(ncid, nkd, nsw, ntm)
                    if nt < dist[nst]:
                        dist[nst] = nt
                        buckets[nt].append((ncid, nkd, nsw, ntm))
        if T_opt is not None: break
    assert T_opt is not None

    # Use dist to prune forward states: a state (cid, kd, sw) is reachable at exact time t iff dist[enc(cid, kd, sw, t%5)] <= t
    # Backward pass: walk from T_opt down to 0
    fwd_nodes = [set() for _ in range(T_opt + 1)]
    fwd_nodes[0].add((start_id, 0, 0))
    for t in range(T_opt):
        tm = t % 5
        for cid, kd, sw in fwd_nodes[t]:
            for dname, ncid, nkd, nsw, ntm, cost in get_moves(cid, kd, sw, tm):
                nt = t + cost
                if nt <= T_opt:
                    fwd_nodes[nt].add((ncid, nkd, nsw))
    good = [set() for _ in range(T_opt + 1)]
    good[T_opt].add((goal_id, 26, 15))
    for t in range(T_opt - 1, -1, -1):
        tm = t % 5
        gt = good[t]
        for node in fwd_nodes[t]:
            cid, kd, sw = node
            for dname, ncid, nkd, nsw, ntm, cost in get_moves(cid, kd, sw, tm):
                nt = t + cost
                if nt <= T_opt and (ncid, nkd, nsw) in good[nt]:
                    gt.add(node); break
    path = []
    cur = (start_id, 0, 0)
    t = 0
    while t < T_opt:
        cid, kd, sw = cur
        for dname, ncid, nkd, nsw, ntm, cost in get_moves(cid, kd, sw, t % 5):
            nt = t + cost
            if nt <= T_opt and (ncid, nkd, nsw) in good[nt]:
                path.append(dname); cur = (ncid, nkd, nsw); t = nt; break
    assert cur == (goal_id, 26, 15) and t == T_opt
    return f"{T_opt}|" + "".join(path)

def solve_dag_route(spec, data):
    j = data[0]["json"]
    nodes = j["nodes"]
    N = len(nodes)
    n2i = {name: i for i, name in enumerate(nodes)}
    cp1, cp2 = n2i[j["checkpoints"][0]], n2i[j["checkpoints"][1]]
    max_e = j["energy"]
    max_r = j["risk"]
    deadline = j["deadline"]
    pcol = j["permit_color"]
    pdisc = j["permit_discount"]
    cfee = j["change_fee"]
    all_colors = sorted({e[7] for e in j["edges"]})
    full_cmask = (1 << len(all_colors)) - 1
    c2bit = {c: (1 << idx) for idx, c in enumerate(all_colors)}

    adj = [[] for _ in range(N)]
    rev_adj = [[] for _ in range(N)]
    for e in j["edges"]:
        eid, u_s, v_s, toll, dur, en, rk, col, per, ph, span = e
        u, v = n2i[u_s], n2i[v_s]
        assert u < v, "Expected DAG"
        adj[u].append((eid, v, toll, dur, en, rk, col, per, ph, span))
        rev_adj[v].append((u, dur, en, rk))

    # Backward lower bounds to N-1 for pruning
    INF = 10**9
    min_e = [INF]*N; min_r = [INF]*N; min_t = [INF]*N
    min_e[N-1] = min_r[N-1] = min_t[N-1] = 0
    for v in range(N-1, -1, -1):
        for u, dur, en, rk in rev_adj[v]:
            if min_e[v] + en < min_e[u]: min_e[u] = min_e[v] + en
            if min_r[v] + rk < min_r[u]: min_r[u] = min_r[v] + rk
            if min_t[v] + dur < min_t[u]: min_t[u] = min_t[v] + dur

    # Reachability to cp1 and cp2
    can_cp1 = [False]*N; can_cp1[cp1] = True
    can_cp2 = [False]*N; can_cp2[cp2] = True
    for v in range(N-1, -1, -1):
        for u, _, _, _ in rev_adj[v]:
            if can_cp1[v]: can_cp1[u] = True
            if can_cp2[v]: can_cp2[u] = True

    def next_dep(t, per, ph, span):
        rem = (t - ph) % per
        if rem < span:
            return t
        return t + (per - rem)

    # Layer-by-layer DP over u = 0..N-1
    # states[u][(cp, vouch, cmask, last_c)] = list of (cost, time, en, rk, path_tuple, vedge)
    states = [defaultdict(list) for _ in range(N)]
    init_cp = 1 if cp1 == 0 else 0
    states[0][(init_cp, 0, 0, -1)].append((0, 0, 0, 0, (nodes[0],), ""))

    def prune_frontier(lst):
        if len(lst) <= 1:
            return lst
        # Sort by (cost, time, en, rk, path, vedge)
        lst.sort()
        kept = []
        for item in lst:
            c, t, e, r, p, ve = item
            dom = False
            for kc, kt, ke, kr, kp, kve in kept:
                if kt <= t and ke <= e and kr <= r:
                    if kc < c or (kc == c and (kp, kve) <= (p, ve)):
                        dom = True
                        break
            if not dom:
                kept.append(item)
        return kept

    for u in range(N - 1):
        if not states[u]:
            continue
        for key, lst in states[u].items():
            cp, vouch, cmask, last_c = key
            frontier = prune_frontier(lst)
            for cost, t, en, rk, path, vedge in frontier:
                for eid, v, toll, dur, de, dr, col, per, ph, span in adj[u]:
                    ne = en + de
                    if ne + min_e[v] > max_e: continue
                    nr = rk + dr
                    if nr + min_r[v] > max_r: continue
                    dep = next_dep(t, per, ph, span)
                    nt = dep + dur
                    if nt + min_t[v] > deadline: continue
                    # Checkpoint transitions
                    ncp = cp
                    if cp == 0:
                        if v == cp1: ncp = 1
                        elif not can_cp1[v]: continue
                    elif cp == 1:
                        if v == cp2: ncp = 2
                        elif not can_cp2[v]: continue
                    ncmask = cmask | c2bit[col]
                    fee = cfee if (last_c != -1 and last_c != col) else 0
                    npath = path + (nodes[v],)
                    # Option 1: don't use voucher on this edge
                    ncost = cost + toll + fee
                    states[v][(ncp, vouch, ncmask, col)].append((ncost, nt, ne, nr, npath, vedge))
                    # Option 2: use voucher on this edge (allowed if cp >= 1 and vouch == 0 and col == pcol)
                    if cp >= 1 and vouch == 0 and col == pcol:
                        vcost = cost + max(0, toll - pdisc) + fee
                        states[v][(ncp, 1, ncmask, col)].append((vcost, nt, ne, nr, npath, eid))

    # Collect best terminal state at N-1 with cp == 2, vouch == 1, cmask == full_cmask
    best = None
    for (cp, vouch, cmask, last_c), lst in states[N - 1].items():
        if cp == 2 and vouch == 1 and cmask == full_cmask:
            for cost, t, en, rk, path, vedge in lst:
                cand = (cost, t, path, vedge)
                if best is None or cand < best:
                    best = cand
    assert best is not None, "No valid route found in DAG"
    cost, t, path, vedge = best
    return f"{'>'.join(path)}|{vedge}|{cost}|{t}"

def solve_nonogram(spec, data):
    dc = data[0]["json"]
    N = dc["size"]
    H = N // 2
    quads = dc["quadrants"]
    diags = dc["diagonals"]

    def gen_line_patterns(runs):
        k = len(runs)
        rem_min = [0] * (k + 1)
        for i in range(k - 1, -1, -1):
            rem_min[i] = runs[i] + (1 if i < k - 1 else 0) + rem_min[i + 1]
        res = []
        def rec(idx, pos, mask):
            if idx == k:
                res.append(mask); return
            r = runs[idx]
            max_start = N - rem_min[idx]
            r_mask = (1 << r) - 1
            for s in range(pos, max_start + 1):
                rec(idx + 1, s + r + 1, mask | (r_mask << s))
        rec(0, 0, 0)
        return res

    def gen_damaged_patterns(runs, total):
        nones = [i for i, v in enumerate(runs) if v is None]
        if not nones: return gen_line_patterns(runs)
        rem = total - sum(v for v in runs if v is not None)
        res = set()
        def fill(idx, left, cur):
            if idx == len(nones) - 1:
                if left >= 1:
                    cur[nones[idx]] = left
                    res.update(gen_line_patterns(cur))
                return
            for v in range(1, left - (len(nones) - 1 - idx) + 1):
                cur[nones[idx]] = v
                fill(idx + 1, left - v, cur)
        fill(0, rem, list(runs))
        return list(res)

    row_pats = [gen_damaged_patterns(r["runs"], r["total"]) for r in dc["rows"]]
    col_pats = [gen_damaged_patterns(c["runs"], c["total"]) for c in dc["columns"]]
    full = (1 << N) - 1
    lo_mask = (1 << H) - 1
    hi_mask = full ^ lo_mask

    def propagate(rp, cp, row1, row0, col1, col0):
        rp = list(rp); cp = list(cp)
        row1 = list(row1); row0 = list(row0)
        col1 = list(col1); col0 = list(col0)
        dirty_r = set(range(N)); dirty_c = set(range(N))
        while dirty_r or dirty_c:
            while dirty_r:
                r = dirty_r.pop()
                m1, m0 = row1[r], row0[r]
                lst = [p for p in rp[r] if (p & m1) == m1 and (p & m0) == 0]
                if not lst: return None
                rp[r] = lst
                and1 = full; and0 = full
                for p in lst: and1 &= p; and0 &= (~p & full)
                new1 = and1 & ~row1[r]; new0 = and0 & ~row0[r]
                if new1 or new0:
                    row1[r] |= and1; row0[r] |= and0
                    bit = 1 << r
                    x = new1
                    while x:
                        c = (x & -x).bit_length() - 1
                        col1[c] |= bit; dirty_c.add(c); x &= x - 1
                    x = new0
                    while x:
                        c = (x & -x).bit_length() - 1
                        col0[c] |= bit; dirty_c.add(c); x &= x - 1
            while dirty_c:
                c = dirty_c.pop()
                m1, m0 = col1[c], col0[c]
                lst = [p for p in cp[c] if (p & m1) == m1 and (p & m0) == 0]
                if not lst: return None
                cp[c] = lst
                and1 = full; and0 = full
                for p in lst: and1 &= p; and0 &= (~p & full)
                new1 = and1 & ~col1[c]; new0 = and0 & ~col0[c]
                if new1 or new0:
                    col1[c] |= and1; col0[c] |= and0
                    bit = 1 << c
                    x = new1
                    while x:
                        r = (x & -x).bit_length() - 1
                        row1[r] |= bit; dirty_r.add(r); x &= x - 1
                    x = new0
                    while x:
                        r = (x & -x).bit_length() - 1
                        row0[r] |= bit; dirty_r.add(r); x &= x - 1
        q_min = [0, 0, 0, 0]; q_max = [0, 0, 0, 0]
        d1_min = d1_max = d2_min = d2_max = 0
        for r in range(N):
            b1 = row1[r]; b0 = row0[r]; unk = full ^ (b1 | b0)
            qi = 0 if r < H else 2
            q_min[qi] += (b1 & lo_mask).bit_count(); q_max[qi] += ((b1 | unk) & lo_mask).bit_count()
            q_min[qi+1] += (b1 & hi_mask).bit_count(); q_max[qi+1] += ((b1 | unk) & hi_mask).bit_count()
            if (b1 >> r) & 1: d1_min += 1; d1_max += 1
            elif not ((b0 >> r) & 1): d1_max += 1
            ac = N - 1 - r
            if (b1 >> ac) & 1: d2_min += 1; d2_max += 1
            elif not ((b0 >> ac) & 1): d2_max += 1
        for qi in range(4):
            if not (q_min[qi] <= quads[qi] <= q_max[qi]): return None
        if not (d1_min <= diags[0] <= d1_max and d2_min <= diags[1] <= d2_max): return None
        return rp, cp, row1, row0, col1, col0

    sols = []
    def search(rp, cp, row1, row0, col1, col0):
        res = propagate(rp, cp, row1, row0, col1, col0)
        if res is None: return
        rp, cp, row1, row0, col1, col0 = res
        best = None
        for r in range(N):
            if len(rp[r]) > 1 and (best is None or len(rp[r]) < best[0]):
                best = (len(rp[r]), "r", r)
        for c in range(N):
            if len(cp[c]) > 1 and (best is None or len(cp[c]) < best[0]):
                best = (len(cp[c]), "c", c)
        if best is None:
            sols.append(list(row1)); return
        _, kind, idx = best
        if kind == "r":
            for p in rp[idx]:
                nrp = list(rp); nrp[idx] = [p]
                search(nrp, cp, row1, row0, col1, col0)
                if sols: return
        else:
            for p in cp[idx]:
                ncp = list(cp); ncp[idx] = [p]
                search(rp, ncp, row1, row0, col1, col0)
                if sols: return

    search(row_pats, col_pats, [0]*N, [0]*N, [0]*N, [0]*N)
    assert len(sols) == 1
    grid = sols[0]
    return "".join("".join(str((grid[r] >> c) & 1) for c in range(N)) for r in range(N))

def solve_schedule(spec, data):
    sc = data[0]["json"]
    jobs = sc["jobs"]
    crews = sc["crews"]
    fees = sc["fees"]
    init_tr = sc["initial_travel"]
    tr_time = sc["transfer_time"]
    tr_fee = sc["transfer_fee"]
    tr_chg = sc["travel_charge"]
    NJ = len(jobs)
    NC = len(crews)

    # Enumerate all feasible (c, j1, j2) variables
    vars_info = [] # (c, j1, j2, cost, rig_times_set)
    max_t = 0
    for c in range(NC):
        ready = crews[c]["ready"]
        for j1 in range(NJ):
            f1_fee = fees[c][j1]
            if f1_fee is None: continue
            s1 = max(jobs[j1]["earliest"], ready + init_tr[c][j1])
            e1 = s1 + jobs[j1]["duration"]
            if e1 > jobs[j1]["latest_finish"]: continue
            for j2 in range(NJ):
                if j2 == j1: continue
                f2_fee = fees[c][j2]
                if f2_fee is None: continue
                s2 = max(jobs[j2]["earliest"], e1 + tr_time[j1][j2])
                e2 = s2 + jobs[j2]["duration"]
                if e2 > jobs[j2]["latest_finish"]: continue
                rig = set()
                if jobs[j1]["equipment"]:
                    rig.update(range(s1, e1))
                if jobs[j2]["equipment"]:
                    rig.update(range(s2, e2))
                if rig:
                    max_t = max(max_t, max(rig))
                cost = f1_fee + f2_fee + tr_fee[j1][j2] + init_tr[c][j1] * tr_chg
                vars_info.append((c, j1, j2, cost, rig))

    NV = len(vars_info)
    costs = np.array([v[3] for v in vars_info], dtype=float)
    A = []
    lb = []
    ub = []
    # Crew constraints: sum == 1
    for c in range(NC):
        row = np.zeros(NV)
        for idx, v in enumerate(vars_info):
            if v[0] == c: row[idx] = 1.0
        A.append(row); lb.append(1.0); ub.append(1.0)
    # Job constraints: sum == 1
    for j in range(NJ):
        row = np.zeros(NV)
        for idx, v in enumerate(vars_info):
            if v[1] == j or v[2] == j: row[idx] = 1.0
        A.append(row); lb.append(1.0); ub.append(1.0)
    # Rig time constraints: sum <= 1
    for t in range(max_t + 1):
        idxs = [idx for idx, v in enumerate(vars_info) if t in v[4]]
        if len(idxs) > 1:
            row = np.zeros(NV)
            for idx in idxs: row[idx] = 1.0
            A.append(row); lb.append(-np.inf); ub.append(1.0)

    A = np.array(A); lb = np.array(lb); ub = np.array(ub)
    integ = np.ones(NV)
    res = milp(c=costs, integrality=integ, bounds=Bounds(np.zeros(NV), np.ones(NV)), constraints=LinearConstraint(A, lb, ub))
    assert res.success, "Schedule MILP infeasible"
    opt_cost = int(round(res.fun))

    # Lexicographic tie-break in crew ID order
    A2 = np.vstack([A, costs[None, :]])
    lb2 = np.append(lb, opt_cost)
    ub2 = np.append(ub, opt_cost)
    flb = np.zeros(NV)
    fub = np.ones(NV)
    chosen = []
    for c in range(NC):
        # Minimize j1 * NJ + j2 for crew c
        obj_c = np.zeros(NV)
        for idx, v in enumerate(vars_info):
            if v[0] == c:
                obj_c[idx] = v[1] * NJ + v[2]
        r = milp(c=obj_c, integrality=integ, bounds=Bounds(flb, fub), constraints=LinearConstraint(A2, lb2, ub2))
        assert r.success
        # Find selected var for crew c
        sel = [idx for idx, v in enumerate(vars_info) if v[0] == c and r.x[idx] > 0.5]
        assert len(sel) == 1
        sidx = sel[0]
        chosen.append(vars_info[sidx])
        # Fix crew c to sidx
        for idx, v in enumerate(vars_info):
            if v[0] == c:
                flb[idx] = 1.0 if idx == sidx else 0.0
                fub[idx] = 1.0 if idx == sidx else 0.0

    # Verify total cost and disjointness
    assert sum(v[3] for v in chosen) == opt_cost
    parts = [f"{crews[v[0]]['id']}:{jobs[v[1]]['id']}>{jobs[v[2]]['id']}" for v in chosen]
    return "|".join(parts) + f"|{opt_cost}"

def solve_cages(spec, data):
    cg = data[0]["json"]
    N = cg["size"]
    # Binary variables x[r, c, d-1] for r in 0..N-1, c in 0..N-1, d in 1..N
    NV = N * N * N
    def vid(r, c, d0): return (r * N + c) * N + d0
    A, b = [], []
    # 1. Exactly one digit per cell
    for r in range(N):
        for c in range(N):
            row = np.zeros(NV)
            for d0 in range(N): row[vid(r, c, d0)] = 1.0
            A.append(row); b.append(1.0)
    # 2. Row uniqueness
    for r in range(N):
        for d0 in range(N):
            row = np.zeros(NV)
            for c in range(N): row[vid(r, c, d0)] = 1.0
            A.append(row); b.append(1.0)
    # 3. Col uniqueness
    for c in range(N):
        for d0 in range(N):
            row = np.zeros(NV)
            for r in range(N): row[vid(r, c, d0)] = 1.0
            A.append(row); b.append(1.0)
    # 4. Cage sums
    for cage in cg["cages"]:
        row = np.zeros(NV)
        for idx in cage["cells"]:
            r, c = divmod(idx, N)
            for d0 in range(N): row[vid(r, c, d0)] = float(d0 + 1)
        A.append(row); b.append(float(cage["sum"]))
    # 5. Givens
    lb = np.zeros(NV); ub = np.ones(NV)
    for idx, val in cg["givens"]:
        r, c = divmod(idx, N)
        for d0 in range(N):
            lb[vid(r, c, d0)] = 1.0 if (d0 + 1 == val) else 0.0
            ub[vid(r, c, d0)] = 1.0 if (d0 + 1 == val) else 0.0
    A = np.array(A); b = np.array(b)
    res = milp(c=np.zeros(NV), integrality=np.ones(NV), bounds=Bounds(lb, ub), constraints=LinearConstraint(A, b, b))
    assert res.success, "Cages MILP failed"
    out = []
    for r in range(N):
        for c in range(N):
            for d0 in range(N):
                if res.x[vid(r, c, d0)] > 0.5:
                    out.append(str(d0 + 1))
    assert len(out) == N * N
    return "".join(out)

def solve_ultrametric(spec, data):
    er = data[0]["json"]
    leaves = er["leaves"]
    by_pair = defaultdict(list)
    for u, v, h in er["replicates"]:
        k = (u, v) if u < v else (v, u)
        by_pair[k].append(h)
    dist = {}
    for k, hs in by_pair.items():
        val, cnt = Counter(hs).most_common(1)[0]
        assert cnt >= 5, f"Pair {k} weak mode {cnt}"
        dist[k] = val

    # Union-Find in increasing order of merge height
    parent = {x: x for x in leaves}
    members = {x: [x] for x in leaves}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    by_h = defaultdict(list)
    for (u, v), h in dist.items():
        by_h[h].append((u, v))

    merges = []
    for h in sorted(by_h.keys()):
        roots = set()
        for u, v in by_h[h]:
            ru, rv = find(u), find(v)
            if ru != rv:
                roots.add(ru); roots.add(rv)
        assert len(roots) == 2, f"Height {h} merged {len(roots)} clusters"
        r1, r2 = list(roots)
        # Verify ultrametric consistency across all cross-pairs
        for a in members[r1]:
            for b in members[r2]:
                k = (a, b) if a < b else (b, a)
                assert dist[k] == h
        parent[r2] = r1
        members[r1] = sorted(members[r1] + members[r2])
        del members[r2]
        merges.append((h, members[r1]))

    assert len(merges) == len(leaves) - 1
    return ";".join(f"{h}:{','.join(ms)}" for h, ms in merges)

def solve_min_cost_flow(spec, data):
    rv = data[0]["json"]
    N = rv["nodes"]
    edges = rv["edges"]
    demand = rv["demand"]
    # Build residual graph: adj[u] stores [v, cap, cost, rev_idx, orig_edge_idx]
    adj = [[] for _ in range(N)]
    for idx, (eid, u, v, cap, cost) in enumerate(edges):
        adj[u].append([v, cap, cost, len(adj[v]), idx])
        adj[v].append([u, 0, -cost, len(adj[u]) - 1, -1])

    src, snk = 0, N - 1
    INF = 10**30
    flow = 0
    total_cost = 0
    while flow < demand:
        dist = [INF] * N
        parent = [None] * N
        in_q = [False] * N
        dist[src] = 0
        from collections import deque
        q = deque([src])
        in_q[src] = True
        while q:
            u = q.popleft()
            in_q[u] = False
            du = dist[u]
            for ei, e in enumerate(adj[u]):
                v, cap, cost, rev, _ = e
                if cap > 0 and du + cost < dist[v]:
                    dist[v] = du + cost
                    parent[v] = (u, ei)
                    if not in_q[v]:
                        q.append(v); in_q[v] = True
        assert dist[snk] < INF, "Insufficient capacity in flow network"
        add = demand - flow
        v = snk
        while v != src:
            u, ei = parent[v]
            add = min(add, adj[u][ei][1])
            v = u
        v = snk
        while v != src:
            u, ei = parent[v]
            e = adj[u][ei]
            e[1] -= add
            adj[v][e[3]][1] += add
            v = u
        flow += add
        total_cost += add * dist[snk]

    # Collect positive flows
    used = []
    for u in range(N):
        for v, cap, cost, rev, oidx in adj[u]:
            if oidx != -1:
                eid, _, _, orig_cap, _ = edges[oidx]
                amt = orig_cap - cap
                if amt > 0:
                    used.append((eid, amt))
    used.sort()
    return f"{total_cost}|" + ",".join(f"{eid}:{amt}" for eid, amt in used)

def solve_inventory(spec, data):
    import math
    inv = data[0]["json"]
    items = inv["items"]
    tmass = inv["total_mass"]
    tflux = inv["total_flux"]
    ccounts = inv["class_counts"]
    K = len(ccounts)
    by_cls = [[] for _ in range(K)]
    for it in items:
        by_cls[it["class"]].append(it)

    # Precompute combinations per class: list of (mass_sum, flux_sum, tuple_of_ids)
    cls_combos = []
    for c in range(K):
        combos = []
        for sub in itertools.combinations(by_cls[c], ccounts[c]):
            combos.append((sum(x["mass"] for x in sub), sum(x["flux"] for x in sub), tuple(x["id"] for x in sub)))
        cls_combos.append(combos)

    # Partition classes into left and right halves to minimize max(prod_L, prod_R)
    best_part = None
    for mask in range(1, (1 << K) - 1):
        pL = math.prod(len(cls_combos[c]) for c in range(K) if (mask >> c) & 1)
        pR = math.prod(len(cls_combos[c]) for c in range(K) if not ((mask >> c) & 1))
        score = max(pL, pR)
        if best_part is None or score < best_part[0]:
            best_part = (score, [c for c in range(K) if (mask >> c) & 1], [c for c in range(K) if not ((mask >> c) & 1)])
    _, left_cls, right_cls = best_part

    def combine(cls_list):
        cur = [(0, 0, ())]
        for c in cls_list:
            nxt = []
            cc = cls_combos[c]
            for m1, f1, ids1 in cur:
                for m2, f2, ids2 in cc:
                    nxt.append((m1 + m2, f1 + f2, ids1 + ids2))
            cur = nxt
        return cur

    left_map = {}
    for m, f, ids in combine(left_cls):
        left_map[(m, f)] = ids

    sol = None
    for m, f, ids in combine(right_cls):
        need = (tmass - m, tflux - f)
        if need in left_map:
            sol = sorted(left_map[need] + ids)
            break
    assert sol is not None, "No inventory subset found"
    return ",".join(sol)

def solve_registers(spec, data):
    ev = {e["name"]: e["json"] for e in data}
    left_recs = ev["left-register.json"]["records"]
    right_obj = ev["right-register.json"]
    right_recs = right_obj["records"]
    cal = right_obj["calibration"]
    D = len(cal[0][0])

    xform = [] # for right axis j: (src_i, sgn, off)
    for j in range(D):
        best = (0, None)
        for i in range(D):
            for sgn in (1, -1):
                off, cnt = Counter(r[j] - sgn * l[i] for l, r in cal).most_common(1)[0]
                if cnt > best[0]:
                    best = (cnt, (i, sgn, off))
        assert best[0] >= len(cal) - right_obj["calibration_faults"]
        xform.append(best[1])
    assert len({x[0] for x in xform}) == D

    need_agree = D - right_obj["record_faults_per_signature"]
    matches = []
    for lr in left_recs:
        lsig = lr["signature"]
        pred = [sgn * lsig[i] + off for i, sgn, off in xform]
        cands = [rr["id"] for rr in right_recs if sum(1 for a, b in zip(pred, rr["signature"]) if a == b) == need_agree]
        assert len(cands) == 1, f"Left {lr['id']} cands: {cands}"
        matches.append((lr["id"], cands[0]))
    assert len({r for _, r in matches}) == len(right_recs)
    matches.sort()
    return ",".join(f"{l}:{r}" for l, r in matches)

def solve_qap_placement(spec, data):
    pl = data[0]["json"]
    N = len(pl["sites"])
    dist = pl["distance"]
    pm = pl["placement"]
    inter = pl["interaction"]
    allowed = [[s for s in range(N) if pm[i][s] is not None] for i in range(N)]
    order = sorted(range(N), key=lambda i: len(allowed[i]))
    prev_inters = []
    for k, i in enumerate(order):
        prev_inters.append([(order[idx_p], inter[i][order[idx_p]]) for idx_p in range(k) if inter[i][order[idx_p]] != 0])
    rem_min_p = [0] * (N + 1)
    for k in range(N - 1, -1, -1):
        i = order[k]
        rem_min_p[k] = rem_min_p[k + 1] + min(pm[i][s] for s in allowed[i])
    allowed_sorted = [sorted(allowed[i], key=lambda s: pm[i][s]) for i in range(N)]

    best_cost = [10**18]
    best_assign = [None]
    cur = [-1] * N

    def dfs(k, used_mask, cost):
        if cost + rem_min_p[k] >= best_cost[0]:
            return
        if k == N:
            best_cost[0] = cost
            best_assign[0] = list(cur)
            return
        i = order[k]
        pi = pm[i]
        p_in = prev_inters[k]
        for s in allowed_sorted[i]:
            bit = 1 << s
            if used_mask & bit: continue
            add = pi[s]
            ds = dist[s]
            for prev_i, w in p_in:
                add += w * ds[cur[prev_i]]
            nc = cost + add
            if nc + rem_min_p[k + 1] < best_cost[0]:
                cur[i] = s
                dfs(k + 1, used_mask | bit, nc)

    dfs(0, 0, 0)
    assert best_assign[0] is not None
    return ",".join(str(x) for x in best_assign[0]) + f"|{best_cost[0]}"

def solve_cargo(spec, data):
    cg = data[0]["json"]
    weights = cg["weights"]
    cap = cg["capacity"]
    N = len(weights)
    bad_adj = [0] * N
    for u, v in cg["incompatibilities"]:
        bad_adj[u] |= (1 << v)
        bad_adj[v] |= (1 << u)

    M = 1 << N
    wsum = [0] * M
    valid = [False] * M
    valid[0] = True
    for mask in range(1, M):
        lsb = mask & -mask
        i = lsb.bit_length() - 1
        prev = mask ^ lsb
        wsum[mask] = wsum[prev] + weights[i]
        if valid[prev] and wsum[mask] <= cap and (bad_adj[i] & prev) == 0:
            valid[mask] = True

    # Group valid masks by their lowest set bit, sorted by sorted-tuple lex order
    by_lsb = [[] for _ in range(N)]
    for mask in range(1, M):
        if valid[mask]:
            i = (mask & -mask).bit_length() - 1
            tup = tuple(j for j in range(N) if (mask >> j) & 1)
            by_lsb[i].append((tup, mask))
    for i in range(N):
        by_lsb[i].sort()

    # Exact min bins DP: dp[mask] = min containers to pack mask
    INF = N + 1
    dp = [INF] * M
    dp[0] = 0
    for mask in range(1, M):
        if valid[mask]:
            dp[mask] = 1
            continue
        i = (mask & -mask).bit_length() - 1
        best = INF
        for _, sub in by_lsb[i]:
            if (sub & mask) == sub:
                cand = 1 + dp[mask ^ sub]
                if cand < best:
                    best = cand
        dp[mask] = best

    min_bins = dp[M - 1]
    # Reconstruct lexicographically smallest container vector
    cur = M - 1
    bins = []
    while cur:
        i = (cur & -cur).bit_length() - 1
        for tup, sub in by_lsb[i]:
            if (sub & cur) == sub and 1 + dp[cur ^ sub] == dp[cur]:
                bins.append(tup)
                cur ^= sub
                break
    assert len(bins) == min_bins
    return f"{min_bins}|" + ";".join(",".join(str(x) for x in b) for b in bins)

def solve_partition(spec, data):
    pt = data[0]["json"]
    N = pt["vertices"]
    L = pt["left_size"]
    edges = pt["edges"]
    quotas = pt["quotas"]
    E = len(edges)
    # Vars: x[0..N-1] (1 if in left), y[0..E-1] (1 if cut edge)
    NV = N + E
    c_vec = np.zeros(NV)
    for ei, (u, v, w) in enumerate(edges):
        c_vec[N + ei] = float(w)

    A, lb, ub = [], [], []
    # sum x == L
    row = np.zeros(NV); row[:N] = 1.0
    A.append(row); lb.append(float(L)); ub.append(float(L))
    # quotas
    for q in quotas:
        row = np.zeros(NV)
        for v in q["vertices"]: row[v] = 1.0
        A.append(row); lb.append(float(q["left_count"])); ub.append(float(q["left_count"]))
    # cut constraints: y_e >= x_u - x_v and y_e >= x_v - x_u
    # and also for tie-breaking feasibility when c_vec is fixed: y_e <= x_u + x_v and y_e <= 2 - x_u - x_v
    for ei, (u, v, w) in enumerate(edges):
        r1 = np.zeros(NV); r1[u] = 1.0; r1[v] = -1.0; r1[N + ei] = -1.0
        A.append(r1); lb.append(-np.inf); ub.append(0.0)
        r2 = np.zeros(NV); r2[v] = 1.0; r2[u] = -1.0; r2[N + ei] = -1.0
        A.append(r2); lb.append(-np.inf); ub.append(0.0)
        r3 = np.zeros(NV); r3[u] = -1.0; r3[v] = -1.0; r3[N + ei] = 1.0
        A.append(r3); lb.append(-np.inf); ub.append(0.0)
        r4 = np.zeros(NV); r4[u] = 1.0; r4[v] = 1.0; r4[N + ei] = 1.0
        A.append(r4); lb.append(-np.inf); ub.append(2.0)

    A = np.array(A); lb = np.array(lb); ub = np.array(ub)
    vlb = np.zeros(NV); vub = np.ones(NV)
    vlb[0] = 1.0; vub[0] = 1.0 # vertex 0 in left
    integ = np.ones(NV)
    res = milp(c=c_vec, integrality=integ, bounds=Bounds(vlb, vub), constraints=LinearConstraint(A, lb, ub))
    assert res.success, "Partition MILP infeasible"
    opt_cost = int(round(res.fun))

    # Lexicographically smallest ascending left vertex vector -> greedily set x_v = 1 for v=1..N-1 if feasible
    A2 = np.vstack([A, c_vec[None, :]])
    lb2 = np.append(lb, float(opt_cost)); ub2 = np.append(ub, float(opt_cost))
    left = [0]
    for v in range(1, N):
        if len(left) == L:
            vlb[v] = 0.0; vub[v] = 0.0
            continue
        tlb, tub = vlb.copy(), vub.copy()
        tlb[v] = 1.0; tub[v] = 1.0
        r = milp(c=np.zeros(NV), integrality=integ, bounds=Bounds(tlb, tub), constraints=LinearConstraint(A2, lb2, ub2))
        if r.success:
            vlb, vub = tlb, tub
            left.append(v)
        else:
            vlb[v] = 0.0; vub[v] = 0.0
    assert len(left) == L
    left_set = set(left)
    cut = sum(w for u, v, w in edges if (u in left_set) != (v in left_set))
    assert cut == opt_cost
    return f"{opt_cost}|" + ",".join(str(x) for x in left)

def solve_polygon(spec, data):
    pg = data[0]["json"]
    N = pg["vertices"]
    w = pg["diagonal_cost"]
    # dp[i][j] = (cost, sorted_tuple_of_internal_diagonals_inside_subpolygon_i..j)
    dp = [[(0, ()) for _ in range(N)] for _ in range(N)]
    for gap in range(3, N):
        for i in range(N - gap):
            j = i + gap
            best = None
            for k in range(i + 1, j):
                lc, ld = dp[i][k]
                rc, rd = dp[k][j]
                c = lc + rc
                extra_l = ((i, k),) if k - i >= 2 else ()
                if k - i >= 2: c += w[i][k]
                extra_r = ((k, j),) if j - k >= 2 else ()
                if j - k >= 2: c += w[k][j]
                if best is not None and c > best[0]:
                    continue
                # Merge sorted tuples: all diags in ld and (i,k) have first endpoint <= k-2 < k,
                # and (i,k) has first endpoint i, second endpoint k (larger than any other (i, x) in ld!)
                # Simply sort all diags in left+right (tiny tuple len <= 53)
                diags = tuple(sorted(ld + extra_l + rd + extra_r))
                cand = (c, diags)
                if best is None or cand < best:
                    best = cand
            dp[i][j] = best
    opt_cost, opt_diags = dp[0][N - 1]
    assert len(opt_diags) == N - 3
    return f"{opt_cost}|" + ",".join(f"{a}-{b}" for a, b in opt_diags)

def solve_budgets(spec, data):
    bg = data[0]["json"]
    items = sorted(bg["items"], key=lambda x: x["id"])
    budgets = bg["budgets"]
    N = len(items)
    D = len(budgets)
    vals = np.array([it["value"] for it in items], dtype=float)
    A = np.array([[it["costs"][d] for it in items] for d in range(D)], dtype=float)
    lb = np.full(D, -np.inf)
    ub = np.array(budgets, dtype=float)
    integ = np.ones(N)
    vlb, vub = np.zeros(N), np.ones(N)

    res = milp(c=-vals, integrality=integ, bounds=Bounds(vlb, vub), constraints=LinearConstraint(A, lb, ub))
    assert res.success
    opt_val = int(round(-res.fun))

    # Pin value == opt_val; since all values > 0, no optimal set can be a prefix of another,
    # so greedily including smallest ID first is exact for lexicographic order of sorted ID lists!
    A2 = np.vstack([A, vals[None, :]])
    lb2 = np.append(lb, float(opt_val))
    ub2 = np.append(ub, float(opt_val))
    chosen = []
    for i in range(N):
        tlb, tub = vlb.copy(), vub.copy()
        tlb[i] = 1.0; tub[i] = 1.0
        r = milp(c=np.zeros(N), integrality=integ, bounds=Bounds(tlb, tub), constraints=LinearConstraint(A2, lb2, ub2))
        if r.success:
            vlb, vub = tlb, tub
            chosen.append(items[i]["id"])
        else:
            vlb[i] = 0.0; vub[i] = 0.0
    assert sum(it["value"] for it in items if it["id"] in set(chosen)) == opt_val
    return f"{opt_val}|" + ",".join(chosen)

def solve_tracks(spec, data):
    tr = data[0]["json"]
    x0, y0 = tr["anchored_position"]
    v_lo, v_hi = tr["velocity_bounds"]
    a_lo, a_hi = tr["acceleration_bounds"]
    frames = sorted(tr["frames"], key=lambda f: f["tick"])
    pts_sets = [set(tuple(p) for p in f["points"]) for f in frames]
    ticks = [f["tick"] for f in frames]
    # Pick first nonzero tick frame to anchor (vx, vy)
    idx1 = 1 if ticks[0] == 0 else 0
    t1 = ticks[idx1]
    sols = []
    for x1, y1 in pts_sets[idx1]:
        for ax in range(a_lo, a_hi + 1):
            num_x = x1 - x0 - ax * t1 * (t1 - 1) // 2
            if num_x % t1 != 0: continue
            vx = num_x // t1
            if not (v_lo <= vx <= v_hi): continue
            for ay in range(a_lo, a_hi + 1):
                num_y = y1 - y0 - ay * t1 * (t1 - 1) // 2
                if num_y % t1 != 0: continue
                vy = num_y // t1
                if not (v_lo <= vy <= v_hi): continue
                coords = []
                ok = True
                for t, ps in zip(ticks, pts_sets):
                    px = x0 + vx * t + ax * t * (t - 1) // 2
                    py = y0 + vy * t + ay * t * (t - 1) // 2
                    if (px, py) not in ps:
                        ok = False; break
                    coords.append((px, py))
                if ok:
                    sols.append(((x0, y0, vx, vy, ax, ay), coords))
    assert len(sols) == 1, f"Tracks sols: {len(sols)}"
    params, coords = sols[0]
    return ",".join(str(v) for v in params) + "|" + ";".join(f"{x},{y}" for x, y in coords)

def solve_job_shop(spec, data):
    js = data[0]["json"]
    M = js["machines"]
    jobs = js["jobs"]
    NJ = len(jobs)
    L = [len(j) for j in jobs]
    total_ops = sum(L)

    # Precompute remaining job durations
    rem_job = [[0]*(L[j] + 1) for j in range(NJ)]
    for j in range(NJ):
        for k in range(L[j] - 1, -1, -1):
            rem_job[j][k] = rem_job[j][k + 1] + jobs[j][k][1]

    # Initial total machine loads
    init_mrem = [0] * M
    for j in range(NJ):
        for m, d in jobs[j]:
            init_mrem[m] += d

    best_ms = [10**9]
    best_seq = [None]
    visited = set()
    seq = [0] * total_ops

    def dfs(step, prog, jready, mready, mrem):
        # Lower bound
        lb = 0
        for j in range(NJ):
            v = jready[j] + rem_job[j][prog[j]]
            if v > lb: lb = v
        for m in range(M):
            v = mready[m] + mrem[m]
            if v > lb: lb = v
        if lb >= best_ms[0]:
            return
        if step == total_ops:
            ms = max(mready)
            if ms < best_ms[0]:
                best_ms[0] = ms
                best_seq[0] = list(seq)
            return
        state = (prog, jready, mready)
        if state in visited:
            return
        visited.add(state)

        for j in range(NJ):
            pj = prog[j]
            if pj < L[j]:
                m, d = jobs[j][pj]
                end = (jready[j] if jready[j] >= mready[m] else mready[m]) + d
                if end >= best_ms[0]:
                    continue
                nprog = prog[:j] + (pj + 1,) + prog[j+1:]
                njr = jready[:j] + (end,) + jready[j+1:]
                nmr = mready[:m] + (end,) + mready[m+1:]
                nmrem = mrem[:m] + (mrem[m] - d,) + mrem[m+1:]
                seq[step] = j
                dfs(step + 1, nprog, njr, nmr, nmrem)

    dfs(0, (0,)*NJ, (0,)*NJ, (0,)*M, tuple(init_mrem))
    assert best_seq[0] is not None
    return f"{best_ms[0]}|" + ",".join(str(x) for x in best_seq[0])

def dispatch_solve(spec, data):
    names = {e["name"] for e in data}
    if names == {"parse.json"}:
        return solve_weighted_syntax(spec, data)
    if names == {"calibration.json", "instrument-a.json", "instrument-b.json"}:
        return solve_coupled_sensors(spec, data)
    if names == {"spectrum-graph.json"}:
        return solve_spectrum_graph(spec, data)
    if names == {"projection.json"}:
        return solve_projection(spec, data)
    if names == {"network.json"}:
        if "checkpoints" in data[0]["json"]:
            return solve_dag_route(spec, data)
        return solve_network(spec, data)
    if names == {"logic-samples.json"}:
        return solve_logic_samples(spec, data)
    if names == {"experiments.json"}:
        return solve_postfix(spec, data)
    if names == {"compound-traces.json", "recording.json"}:
        return solve_mealy(spec, data)
    if names == {"calibration.json", "program.json"}:
        return solve_rev_vm_20(spec, data)
    if names == {"assembler-fixtures.json", "compound-traces.json", "program.bin", "terminal.json"}:
        return solve_packed_rev_vm(spec, data)
    if names == {"sensor.json"}:
        return solve_sensor(spec, data)
    if names == {"loom.json"}:
        return solve_loom(spec, data)
    if names == {"observations.json"}:
        return solve_observations(spec, data)
    if names == {"fractional.json"}:
        return solve_rational_refraction(spec, data)
    if "archive-card.json" in names and "codec-calibration.json" in names:
        return solve_textile_codec(spec, data)
    if names == {"capture.json", "codebook-calibration.json"}:
        return solve_sheared_codebook(spec, data)
    if names == {"samples.json"}:
        return solve_interaction_ghost(spec, data)
    if names == {"recording.wav", "terminal-card.json", "training.wav"}:
        return solve_spectrum_card(spec, data)
    if names == {"recurrence.json"}:
        return solve_frozen_recurrence(spec, data)
    if names == {"capture.json", "known-experiments.json"}:
        return solve_trellis_echo(spec, data)
    if names == {"impulse-calibration.json", "shuffled-ring.json"}:
        return solve_resonance_kernel(spec, data)
    if names == {"automaton.json"}:
        return solve_latent_channel(spec, data)
    if names == {"labyrinth.json"}:
        return solve_labyrinth(spec, data)
    if names == {"damaged-clues.json"}:
        return solve_nonogram(spec, data)
    if names == {"schedule.json"}:
        return solve_schedule(spec, data)
    if names == {"cages.json"}:
        return solve_cages(spec, data)
    if names == {"echo-ranges.json"}:
        return solve_ultrametric(spec, data)
    if names == {"reservoir.json"}:
        return solve_min_cost_flow(spec, data)
    if names == {"inventory.json"}:
        return solve_inventory(spec, data)
    if names == {"left-register.json", "right-register.json"}:
        return solve_registers(spec, data)
    if names == {"placement.json"}:
        return solve_qap_placement(spec, data)
    if names == {"cargo.json"}:
        return solve_cargo(spec, data)
    if names == {"partition.json"}:
        return solve_partition(spec, data)
    if names == {"polygon.json"}:
        return solve_polygon(spec, data)
    if names == {"budgets.json"}:
        return solve_budgets(spec, data)
    if names == {"tracks.json"}:
        return solve_tracks(spec, data)
    if names == {"job-shop.json"}:
        return solve_job_shop(spec, data)
    raise NotImplementedError(f"Unknown evidence set {sorted(names)} for spec:\n{spec}")

def main():
    chunks, arci, recs = load_inner_chunks()
    cache_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ans_cache.json")
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    prev = DISPATCH
    for seq in range(1, arci["count"] + 1):
        raw = decrypt_rec(arci, recs, seq, prev)
        if not raw.startswith(b"CVM4"):
            print(f"=== RECORD {seq} (TERMINAL) ===")
            print(raw.decode("utf-8", errors="replace"))
            break
        if str(seq) in cache:
            prev = cache[str(seq)]
            print(f"--- Record {seq}/{arci['count']}: [cached] ---")
            continue
        pairs = parse_cvm4_pairs(raw)
        print(f"--- Record {seq}/{arci['count']}: {len(pairs)} sub-puzzles ---")
        answers = []
        for idx, (spec, data) in enumerate(pairs):
            title = spec.splitlines()[0]
            names = [e["name"] for e in data]
            print(f"  [{seq}.{idx+1}] {title} (files={names[:5]}{'...' if len(names)>5 else ''})")
            try:
                ans = dispatch_solve(spec, data)
                print(f"    -> solved: {ans[:80]}{'...' if len(ans)>80 else ''}")
                answers.append(ans)
            except NotImplementedError as e:
                print(f"\n!!! NEED NEW SOLVER at Record {seq}.{idx+1} !!!")
                print("SPEC:\n", spec)
                for item in data[:8]:
                    if "json" in item:
                        j = item["json"]
                        print("  FILE:", item["name"], "keys:", {k: (len(v) if isinstance(v, (list, dict, str)) else v) for k, v in j.items()} if isinstance(j, dict) else type(j))
                    else:
                        print("  FILE:", item["name"], {k: str(v)[:200] for k, v in item.items()})
                sys.exit(2)
        prev = "\n".join(answers)
        cache[str(seq)] = prev
        json.dump(cache, open(cache_path, "w"))

if __name__ == "__main__":
    main()
