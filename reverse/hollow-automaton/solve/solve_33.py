import json, sys, itertools
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(33)

# --- Record 0: Sequence Alignment ---
def solve_rec0(data):
    j = data[0]["json"]
    s1 = j["first"]
    s2 = j["second"]
    sub = j["substitution"]
    dele = j["deletion"]
    inse = j["insertion"]
    n, m = len(s1), len(s2)

    INF = 10**18
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    dp[n][m] = 0
    for i in range(n - 1, -1, -1):
        dp[i][m] = dele[s1[i]] + dp[i + 1][m]
    for k in range(m - 1, -1, -1):
        dp[n][k] = inse[s2[k]] + dp[n][k + 1]
    for i in range(n - 1, -1, -1):
        di = dele[s1[i]]
        sub_i = sub[s1[i]]
        for k in range(m - 1, -1, -1):
            cD = di + dp[i + 1][k]
            cI = inse[s2[k]] + dp[i][k + 1]
            cM = sub_i[s2[k]] + dp[i + 1][k + 1]
            dp[i][k] = min(cD, cI, cM)

    # Greedy forward reconstruction preferring D < I < M
    ops = []
    i = k = 0
    while i < n or k < m:
        if i < n and dele[s1[i]] + dp[i + 1][k] == dp[i][k]:
            ops.append("D")
            i += 1
        elif k < m and inse[s2[k]] + dp[i][k + 1] == dp[i][k]:
            ops.append("I")
            k += 1
        else:
            ops.append("M")
            i += 1
            k += 1
    ans = f"{dp[0][0]}|{''.join(ops)}"
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: Clockwork Oracle: Scrambled Register Bus ---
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
    by_name = {f["name"]: f["json"] for f in data}
    cal = by_name["calibration.json"]
    prog = by_name["program.json"]
    R = cal["registers"]
    traces = [(list(bytes.fromhex(t["before"])), t["instructions"], list(bytes.fromhex(t["exported_after"])))
              for t in cal["compound_traces"]]

    # Infer export permutation: export[slot] == after[perm[slot]]
    perm = []
    for slot in range(R):
        cands = []
        for idx in range(R):
            ok = True
            for bef, ins, exp in traces:
                touched = set()
                for op, a, b in ins:
                    touched.add(a)
                    if b < R:
                        touched.add(b)
                if idx not in touched:
                    if exp[slot] != bef[idx]:
                        ok = False
                        break
            if ok:
                cands.append(idx)
        assert len(cands) == 1, (slot, cands)
        perm.append(cands[0])
    assert sorted(perm) == list(range(R))
    print("Rec1 perm:", perm)

    def unexport(exp):
        aft = [0] * R
        for slot, idx in enumerate(perm):
            aft[idx] = exp[slot]
        return aft

    unexp_traces = [(bef, ins, unexport(exp)) for bef, ins, exp in traces]
    opcodes = sorted(set(ins[0] for _, il, _ in unexp_traces for ins in il) | set(ins[0] for ins in prog["instructions"]))
    assert len(opcodes) == 7

    # Narrow opcode semantics via operand ranges and isolated instructions
    op_names = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
    possible = {op: set(op_names) for op in opcodes}
    for ins in prog["instructions"]:
        op, a, b = ins
        if b >= R or a == b:
            for nm in ("SWAP", "MIX", "XORMIX"):
                possible[op].discard(nm)

    for bef, ins, aft in unexp_traces:
        for k, (op, a, b) in enumerate(ins):
            others = set()
            for k2, (op2, a2, b2) in enumerate(ins):
                if k2 != k:
                    others.add(a2)
                    if b2 < R:
                        others.add(b2)
            if a not in others and (b >= R or b not in others):
                for nm in list(possible[op]):
                    if nm in ("SWAP", "MIX", "XORMIX") and (b >= R or a == b):
                        possible[op].discard(nm)
                        continue
                    c = bef[:]
                    apply_op(nm, c, a, b)
                    if c[a] != aft[a] or (nm == "SWAP" and c[b] != aft[b]):
                        possible[op].discard(nm)

    print("Rec1 possible after pruning:", possible)
    # Verify across all traces
    found = None
    def search_map(idx, cur_map, used):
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
                search_map(idx + 1, cur_map, used)
                used.remove(nm)
                if found: return

    search_map(0, {}, set())
    assert found is not None
    print("Rec1 omap:", found)

    # Invert program on unexported terminal
    reg = unexport(list(bytes.fromhex(prog["exported_terminal"])))
    for op, a, b in reversed(prog["instructions"]):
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
            inv = pow(b | 1, -1, 256)
            reg[a] = (reg[a] * inv) & 0xff
        elif nm == "XORMIX":
            assert a != b
            reg[a] ^= reg[b]

    # Forward verify
    chk = reg[:]
    for op, a, b in prog["instructions"]:
        apply_op(found[op], chk, a, b)
    exp_chk = bytes(chk[perm[s]] for s in range(R)).hex()
    assert exp_chk == prog["exported_terminal"]

    op_str = ",".join(f"{op}:{found[op]}" for op in sorted(found))
    ans = f"{bytes(reg).hex()}|{','.join(map(str, perm))}|{op_str}"
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(33, [a0, a1])
