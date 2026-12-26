from collections import Counter
import hashlib
import itertools
import json
import os
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_09")

# --- Puzzle 0: Masked Parity Volume ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

probes0 = p0["probes"]
perm0 = []
mask0 = []
for e in range(7):
    best = None
    for c in range(7):
        cnt = Counter(exp[e] ^ orig[c] for orig, exp in probes0)
        m, mc = cnt.most_common(1)[0]
        if best is None or mc > best[0]:
            best = (mc, c, m)
    print(f"P0 slot {e} <- canon {best[1]} ^ {best[2]} ({best[0]}/{len(probes0)})")
    perm0.append(best[1])
    mask0.append(best[2])
assert len(set(perm0)) == 7

out_bytes = bytearray()
for row in p0["target"]:
    can = [None] * 7
    for e, val in enumerate(row):
        if val is not None:
            can[perm0[e]] = val ^ mask0[e]
    miss = can.index(None)
    xor_all = 0
    for v in can:
        if v is not None:
            xor_all ^= v
    can[miss] = xor_all
    # Check parity
    p_chk = 0
    for v in can:
        p_chk ^= v
    assert p_chk == 0
    out_bytes.extend(can[:6])

ans0 = out_bytes.decode("ascii")
h0 = hashlib.sha256(ans0.encode("utf-8")).hexdigest()
print("P0 ans:", ans0, "sha256 match:", h0 == p0["answer_sha256"])
assert h0 == p0["answer_sha256"]

# --- Puzzle 1: Physical Instruction Bus ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

asm = p1["assembly"]
perm1 = []
mask1 = []
for e in range(4):
    best = None
    for l in range(4):
        cnt = Counter(phys[e] ^ log[l] for log, phys in asm)
        m, mc = cnt.most_common(1)[0]
        if best is None or mc > best[0]:
            best = (mc, l, m)
    print(f"P1 slot {e} <- log {best[1]} ^ {best[2]} ({best[0]}/{len(asm)})")
    perm1.append(best[1])
    mask1.append(best[2])
assert len(set(perm1)) == 4

def decode_ins(phys):
    log = [0] * 4
    for e in range(4):
        log[perm1[e]] = phys[e] ^ mask1[e]
    return log

traces = [(bef, [decode_ins(ins) for ins in instrs], aft) for bef, instrs, aft in p1["traces"]]
prog = [decode_ins(ins) for ins in p1["program"]]
opcodes = sorted({ins[0] for _, instrs, _ in traces for ins in instrs} | {ins[0] for ins in prog})
print("P1 opcodes:", opcodes)
assert len(opcodes) == 4

def rol8(v, k):
    k &= 7
    return ((v << k) | (v >> (8 - k))) & 0xFF if k else v

def ror8(v, k):
    k &= 7
    return ((v >> k) | (v << (8 - k))) & 0xFF if k else v

def run_vm(regs, instrs, opmap):
    r = list(regs)
    for op, a, b, c in instrs:
        nm = opmap[op]
        if nm == "XOR3":
            r[a] ^= (r[b] ^ r[c])
        elif nm == "ADDSUB":
            r[a] = (r[a] + r[b] - r[c]) & 0xFF
        elif nm == "ROL":
            r[a] = rol8(r[a], r[b] & 7)
        elif nm == "SWAP":
            r[a], r[b] = r[b], r[a]
    return r

def inv_vm(regs, instrs, opmap):
    r = list(regs)
    for op, a, b, c in reversed(instrs):
        nm = opmap[op]
        if nm == "XOR3":
            assert a != b and a != c
            r[a] ^= (r[b] ^ r[c])
        elif nm == "ADDSUB":
            assert a != b and a != c
            r[a] = (r[a] - r[b] + r[c]) & 0xFF
        elif nm == "ROL":
            assert a != b
            r[a] = ror8(r[a], r[b] & 7)
        elif nm == "SWAP":
            r[a], r[b] = r[b], r[a]
    return r

found1 = None
for perm in itertools.permutations(["XOR3", "ADDSUB", "ROL", "SWAP"]):
    mp = dict(zip(opcodes, perm))
    if all(run_vm(bef, instrs, mp) == aft for bef, instrs, aft in traces):
        found1 = mp
        break
assert found1 is not None
print("P1 opmap:", found1)

init_regs = inv_vm(p1["terminal"], prog, found1)
assert run_vm(init_regs, prog, found1) == p1["terminal"]
ans1 = bytes(init_regs).hex()
h1 = hashlib.sha256(ans1.encode("utf-8")).hexdigest()
print("P1 ans:", ans1, "sha256 match:", h1 == p1["answer_sha256"])
assert h1 == p1["answer_sha256"]

submit_answer(9, f"{ans0}\n{ans1}")
