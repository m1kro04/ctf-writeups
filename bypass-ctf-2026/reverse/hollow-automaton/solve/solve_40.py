import json, sys, hashlib, base64, itertools
from collections import Counter
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(40)

# --- Record 0: Numbered Shares ---
def poly_trim(a, p):
    a = [c % p for c in a]
    while len(a) > 1 and a[-1] == 0:
        a.pop()
    return a

def poly_divmod(a, b, p):
    a = poly_trim(a, p)
    b = poly_trim(b, p)
    da, db = len(a) - 1, len(b) - 1
    if da < db or (da == 0 and a[0] == 0):
        return [0], a
    inv_lb = pow(b[-1], -1, p)
    q = [0] * (da - db + 1)
    r = a[:]
    for k in range(da - db, -1, -1):
        coef = (r[k + db] * inv_lb) % p
        q[k] = coef
        if coef:
            for i in range(db + 1):
                r[k + i] = (r[k + i] - coef * b[i]) % p
    return poly_trim(q, p), poly_trim(r, p)

def poly_eval(a, x, p):
    res = 0
    for c in reversed(a):
        res = (res * x + c) % p
    return res

def solve_rec0(data):
    j = data[0]["json"]
    p = j["p"]
    pos_map = {}
    for x in range(1, 101):
        key = ((x * x + 17 * x + 9) % p, (x * x * x + 3 * x) % p)
        assert key not in pos_map
        pos_map[key] = x
    pts = [(pos_map[(f1, f2)], y) for f1, f2, y in j["shares"]]

    deg = 11
    t = 9
    nq = deg + t + 1 # 21
    ne = t           # 9
    ncols = nq + ne
    M = []
    for x, y in pts:
        row = [0] * (ncols + 1)
        xp = 1
        for k in range(nq):
            row[k] = xp
            xp = (xp * x) % p
        xp = 1
        for k in range(ne):
            row[nq + k] = (-y * xp) % p
            xp = (xp * x) % p
        row[ncols] = (y * xp) % p
        M.append(row)

    nrows = len(M)
    piv_row = 0
    for col in range(ncols):
        piv = None
        for r in range(piv_row, nrows):
            if M[r][col] % p != 0:
                piv = r
                break
        assert piv is not None
        M[piv_row], M[piv] = M[piv], M[piv_row]
        inv = pow(M[piv_row][col], -1, p)
        M[piv_row] = [(v * inv) % p for v in M[piv_row]]
        for r in range(nrows):
            if r != piv_row and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[piv_row][c]) % p for c in range(ncols + 1)]
        piv_row += 1

    sol = [M[i][ncols] for i in range(ncols)]
    Q = poly_trim(sol[:nq], p)
    E = poly_trim(sol[nq:] + [1], p)
    P_poly, rem = poly_divmod(Q, E, p)
    assert rem == [0]
    P_poly = P_poly + [0] * (deg + 1 - len(P_poly))
    mism = sum(1 for x, y in pts if poly_eval(P_poly, x, p) != y)
    assert mism == t
    ans = ",".join(map(str, P_poly))
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Packed Oracle ---
def apply_op(name, reg, a, b):
    if name == "XOR":
        reg[a] ^= b
    elif name == "ADD":
        reg[a] = (reg[a] + b) & 0xff
    elif name == "ROL":
        r = b & 7
        v = reg[a]
        reg[a] = ((v << r) | (v >> (8 - r))) & 0xff if r else v
    elif name == "SWAP":
        reg[a], reg[b] = reg[b], reg[a]
    elif name == "MIX":
        reg[a] = (reg[a] + reg[b]) & 0xff
    elif name == "MUL":
        reg[a] = (reg[a] * (b | 1)) & 0xff
    elif name == "XORMIX":
        reg[a] ^= reg[b]

def solve_rec1(data):
    by_name = {f["name"]: f for f in data}
    af = by_name["assembler-fixtures.json"]["json"]
    ct = by_name["compound-traces.json"]["json"]
    term_hex = by_name["terminal.json"]["json"]["exported"]
    prog_raw = base64.b64decode(by_name["program.bin"]["base64"])

    # 1. Recover field_perm (source-field indices in serialized order) and 3-byte masks
    fix = [(f["logical"], list(bytes.fromhex(f["packed"]))) for f in af["fixtures"]]
    best = None
    for fperm in itertools.permutations(range(3)):
        masks = []
        for s in range(3):
            c = Counter(pk[s] ^ lg[fperm[s]] for lg, pk in fix)
            masks.append(c.most_common(1)[0][0])
        exact = sum(1 for lg, pk in fix if all((lg[fperm[s]] ^ masks[s]) == pk[s] for s in range(3)))
        if best is None or exact > best[0]:
            best = (exact, list(fperm), masks)
    exact, fperm, masks = best
    print(f"Rec1 fperm={fperm} masks={masks} exact={exact}/{len(fix)}")
    assert len(fix) - exact == af["faults"]

    inv_fperm = [0] * 3
    for s, orig in enumerate(fperm):
        inv_fperm[orig] = s

    def unpack_stream(raw_bytes):
        assert len(raw_bytes) % 3 == 0
        out = []
        for i in range(0, len(raw_bytes), 3):
            b0, b1, b2 = raw_bytes[i], raw_bytes[i+1], raw_bytes[i+2]
            pk = (b0, b1, b2)
            out.append((
                pk[inv_fperm[0]] ^ masks[inv_fperm[0]],
                pk[inv_fperm[1]] ^ masks[inv_fperm[1]],
                pk[inv_fperm[2]] ^ masks[inv_fperm[2]],
            ))
        return out

    R = ct["registers"]
    traces = [
        (list(bytes.fromhex(tr["before"])),
         unpack_stream(bytes.fromhex(tr["packed_stream"])),
         list(bytes.fromhex(tr["exported_after"])))
        for tr in ct["traces"]
    ]
    prog_ins = unpack_stream(prog_raw)

    # 2. Recover export register permutation
    reg_perm = []
    for slot in range(R):
        cands = []
        for idx in range(R):
            ok = True
            for bef, ins, exp in traces:
                touched = set()
                for op, a, b in ins:
                    touched.add(a)
                    if b < R: touched.add(b)
                if idx not in touched and exp[slot] != bef[idx]:
                    ok = False
                    break
            if ok:
                cands.append(idx)
        assert len(cands) == 1, (slot, cands)
        reg_perm.append(cands[0])
    assert sorted(reg_perm) == list(range(R))
    print("Rec1 reg_perm:", reg_perm)

    def unexport(exp):
        aft = [0] * R
        for slot, idx in enumerate(reg_perm):
            aft[idx] = exp[slot]
        return aft

    unexp_traces = [(bef, ins, unexport(exp)) for bef, ins, exp in traces]
    opcodes = sorted(set(ins[0] for ins in prog_ins) | set(ins[0] for _, il, _ in unexp_traces for ins in il))
    assert len(opcodes) == 7

    op_names = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
    possible = {op: set(op_names) for op in opcodes}
    for op, a, b in prog_ins:
        if b >= R or a == b:
            for nm in ("SWAP", "MIX", "XORMIX"):
                possible[op].discard(nm)

    for bef, ins, aft in unexp_traces:
        for k, (op, a, b) in enumerate(ins):
            others = set()
            for k2, (op2, a2, b2) in enumerate(ins):
                if k2 != k:
                    others.add(a2)
                    if b2 < R: others.add(b2)
            if a not in others and (b >= R or b not in others):
                for nm in list(possible[op]):
                    if nm in ("SWAP", "MIX", "XORMIX") and (b >= R or a == b):
                        possible[op].discard(nm)
                        continue
                    c = bef[:]
                    apply_op(nm, c, a, b)
                    if c[a] != aft[a] or (nm == "SWAP" and c[b] != aft[b]):
                        possible[op].discard(nm)

    found = None
    def dfs(idx, cur_map, used):
        nonlocal found
        if idx == len(opcodes):
            for bef, ins, aft in unexp_traces:
                c = bef[:]
                for op, a, b in ins:
                    apply_op(cur_map[op], c, a, b)
                if c != aft:
                    return
            found = dict(cur_map)
            return
        op = opcodes[idx]
        for nm in possible[op]:
            if nm not in used:
                cur_map[op] = nm
                used.add(nm)
                dfs(idx + 1, cur_map, used)
                used.remove(nm)
                if found: return
    dfs(0, {}, set())
    assert found is not None
    print("Rec1 omap:", found)

    reg = unexport(list(bytes.fromhex(term_hex)))
    for op, a, b in reversed(prog_ins):
        nm = found[op]
        if nm == "XOR":
            reg[a] ^= b
        elif nm == "ADD":
            reg[a] = (reg[a] - b) & 0xff
        elif nm == "ROL":
            r = b & 7
            v = reg[a]
            reg[a] = ((v >> r) | (v << (8 - r))) & 0xff if r else v
        elif nm == "SWAP":
            reg[a], reg[b] = reg[b], reg[a]
        elif nm == "MIX":
            assert a != b
            reg[a] = (reg[a] - reg[b]) & 0xff
        elif nm == "MUL":
            reg[a] = (reg[a] * pow(b | 1, -1, 256)) & 0xff
        elif nm == "XORMIX":
            assert a != b
            reg[a] ^= reg[b]

    # Forward verify
    chk = reg[:]
    for op, a, b in prog_ins:
        apply_op(found[op], chk, a, b)
    assert bytes(chk[reg_perm[s]] for s in range(R)).hex() == term_hex

    ans = "|".join([
        bytes(reg).hex(),
        ",".join(map(str, fperm)),
        ",".join(map(str, masks)),
        ",".join(map(str, reg_perm)),
        ",".join(f"{op}:{found[op]}" for op in sorted(found)),
    ])
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(40, [a0, a1])
