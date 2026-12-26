import hashlib
import itertools
import json
import os
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_02")

# --- Puzzle 0: Clockwork Oracle ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0_files = {x["name"]: x["json"] for x in json.load(f)}

cal = p0_files["calibration.json"]
prog = p0_files["program.json"]
nreg = cal["registers"]
traces = cal["compound_traces"]

# Recover export permutation: export_order[slot] = canonical index
export_order = []
for slot in range(nreg):
    scores = []
    for canon in range(nreg):
        matches = 0
        for tr in traces:
            b = bytes.fromhex(tr["before"])
            a = bytes.fromhex(tr["exported_after"])
            if b[canon] == a[slot]:
                matches += 1
        scores.append((matches, canon))
    scores.sort(reverse=True)
    print(f"Slot {slot:2d}: best={scores[0]}, second={scores[1]}")
    export_order.append(scores[0][1])

assert len(set(export_order)) == nreg

def unscramble(exp_bytes):
    res = bytearray(nreg)
    for slot, canon in enumerate(export_order):
        res[canon] = exp_bytes[slot]
    return bytes(res)

# Collect all opcodes
opcodes = sorted({ins[0] for tr in traces for ins in tr["instructions"]} | {ins[0] for ins in prog["instructions"]})
print("Opcodes:", opcodes)
assert len(opcodes) == 7

def rol8(v, k):
    k &= 7
    return ((v << k) | (v >> (8 - k))) & 0xFF if k else v

def ror8(v, k):
    k &= 7
    return ((v >> k) | (v << (8 - k))) & 0xFF if k else v

def run_vm(regs, instrs, opmap):
    r = list(regs)
    for op, a, b in instrs:
        name = opmap[op]
        if name == "XOR":
            r[a] ^= b
        elif name == "ADD":
            r[a] = (r[a] + b) & 0xFF
        elif name == "ROL":
            r[a] = rol8(r[a], b)
        elif name == "SWAP":
            if b >= nreg or a == b: return None
            r[a], r[b] = r[b], r[a]
        elif name == "MIX":
            if b >= nreg or a == b: return None
            r[a] = (r[a] + r[b]) & 0xFF
        elif name == "MUL":
            r[a] = (r[a] * (b | 1)) & 0xFF
        elif name == "XORMIX":
            if b >= nreg or a == b: return None
            r[a] ^= r[b]
    return bytes(r)

def inv_vm(regs, instrs, opmap):
    r = list(regs)
    for op, a, b in reversed(instrs):
        name = opmap[op]
        if name == "XOR":
            r[a] ^= b
        elif name == "ADD":
            r[a] = (r[a] - b) & 0xFF
        elif name == "ROL":
            r[a] = ror8(r[a], b)
        elif name == "SWAP":
            r[a], r[b] = r[b], r[a]
        elif name == "MIX":
            r[a] = (r[a] - r[b]) & 0xFF
        elif name == "MUL":
            r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xFF
        elif name == "XORMIX":
            r[a] ^= r[b]
    return bytes(r)

# Pre-unscramble traces
parsed_traces = [(bytes.fromhex(tr["before"]), tr["instructions"], unscramble(bytes.fromhex(tr["exported_after"]))) for tr in traces]

# Quick filter: reg-to-reg ops (SWAP, MIX, XORMIX) must always have b < nreg and a != b
max_b = {op: max(ins[2] for _, instrs, _ in parsed_traces for ins in instrs if ins[0] == op) for op in opcodes}
print("Max b per opcode:", max_b)

OPNAMES = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
found_opmap = None
for perm in itertools.permutations(OPNAMES):
    opmap = dict(zip(opcodes, perm))
    # quick check on first trace then all
    ok = True
    for bef, instrs, aft in parsed_traces:
        if run_vm(bef, instrs, opmap) != aft:
            ok = False
            break
    if ok:
        found_opmap = opmap
        break

assert found_opmap is not None
print("Found opmap:", found_opmap)

term_canon = unscramble(bytes.fromhex(prog["exported_terminal"]))
init_canon = inv_vm(term_canon, prog["instructions"], found_opmap)
assert run_vm(init_canon, prog["instructions"], found_opmap) == term_canon

ans0 = (
    init_canon.hex()
    + "|"
    + ",".join(map(str, export_order))
    + "|"
    + ",".join(f"{op}:{found_opmap[op]}" for op in sorted(opcodes))
)
print("Puzzle 0:", ans0)

# --- Puzzle 1: State Bus ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

trans = {}
for s, inp, out, ns in p1["probes"]:
    assert (s, out) not in trans
    trans[(s, out)] = (inp, ns)

cur = 0
inps = []
for out in p1["target"]:
    inp, ns = trans[(cur, out)]
    inps.append(str(inp))
    cur = ns

ans1 = "".join(inps)
h1 = hashlib.sha256(ans1.encode("utf-8")).hexdigest()
print("Puzzle 1:", ans1)
print("Puzzle 1 sha256 match:", h1 == p1["answer_sha256"])
assert h1 == p1["answer_sha256"]

submit_answer(2, f"{ans0}\n{ans1}")
