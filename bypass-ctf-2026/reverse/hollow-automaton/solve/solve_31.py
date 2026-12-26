import json, sys, hashlib, itertools
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(31)

# --- Record 0: Column Cipher ---
def solve_rec0(data):
    j = data[0]["json"]
    blocks = []
    for inp, out in j["probes"]:
        assert len(inp) == len(out) and len(inp) % 7 == 0
        for i in range(0, len(inp), 7):
            blocks.append((inp[i:i+7], out[i:i+7]))
    # For each slot s in 0..6, find orig position p in 0..6 such that inp[p] -> out[s] is a consistent function
    perm = []
    sub_maps = []
    for s in range(7):
        cands = []
        for p in range(7):
            m = {}
            ok = True
            for bi, bo in blocks:
                ci, co = bi[p], bo[s]
                if ci in m:
                    if m[ci] != co:
                        ok = False
                        break
                else:
                    m[ci] = co
            if ok:
                cands.append((p, m))
        assert len(cands) == 1, (s, [c[0] for c in cands])
        perm.append(cands[0][0])
        sub_maps.append(cands[0][1])
    assert sorted(perm) == list(range(7))
    # Merge sub_maps and verify consistency
    sub = {}
    for m in sub_maps:
        for k, v in m.items():
            if k in sub: assert sub[k] == v
            sub[k] = v
    assert len(sub) == len(j["alphabet"])
    inv_sub = {v: k for k, v in sub.items()}

    tgt = j["target"]
    assert len(tgt) % 7 == 0
    out_chars = []
    for i in range(0, len(tgt), 7):
        blk = tgt[i:i+7]
        orig = [None] * 7
        for s, p in enumerate(perm):
            orig[p] = inv_sub[blk[s]]
        out_chars.extend(orig)
    ans = "".join(out_chars[:j["length"]])
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Predicate Machine ---
def solve_rec1(data):
    j = data[0]["json"]
    prog = j["program"]
    opcodes = sorted(set(ins[0] for ins in prog))
    assert len(opcodes) == 4
    mods = [3, 5, 7, 11]

    found = None
    for perm in itertools.permutations(mods):
        omap = dict(zip(opcodes, perm))
        ok = True
        for bef, ins_list, aft in j["probes"]:
            reg = list(bef)
            for op, a, b, c in ins_list:
                m = omap[op]
                if (reg[b] % m) < (reg[c] % m):
                    reg[a] = (reg[a] + reg[b]) & 0xff
                else:
                    reg[a] ^= reg[c]
            if reg != aft:
                ok = False
                break
        if ok:
            found = omap
            break
    assert found is not None
    print("Rec1 omap:", found)

    reg = list(j["terminal"])
    for op, a, b, c in reversed(prog):
        assert a != b and a != c
        m = found[op]
        if (reg[b] % m) < (reg[c] % m):
            reg[a] = (reg[a] - reg[b]) & 0xff
        else:
            reg[a] ^= reg[c]
    # Forward check
    chk = list(reg)
    for op, a, b, c in prog:
        m = found[op]
        if (chk[b] % m) < (chk[c] % m):
            chk[a] = (chk[a] + chk[b]) & 0xff
        else:
            chk[a] ^= chk[c]
    assert chk == j["terminal"]
    ans = bytes(reg).hex()
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(31, [a0, a1])
