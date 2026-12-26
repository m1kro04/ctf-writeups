import itertools
import json
import os
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_04.json")) as f:
    p4 = json.load(f)

print("Evidence:", [e["name"] for e in p4["evidence"]])
ev = {e["name"]: e["json"] for e in p4["evidence"]}
for k, v in ev.items():
    print(k, list(v.keys()))

traces = ev["calibration.json"]["compound_traces"]
print("Num traces:", len(traces))

# 1. Infer export permutation: export_perm[slot] = canonical_idx
# For each trace, any canonical index i NOT appearing as a or b (if b < 20) in any instruction is untouched.
possible = [set(range(20)) for _ in range(20)]
opcodes = set()
for tr in traces:
    before = bytes.fromhex(tr["before"])
    after = bytes.fromhex(tr["exported_after"])
    touched = set()
    for op, a, b in tr["instructions"]:
        opcodes.add(op)
        touched.add(a)
        if 0 <= b < 20:
            touched.add(b)
    for slot in range(20):
        for i in list(possible[slot]):
            if i not in touched and after[slot] != before[i]:
                possible[slot].remove(i)

print("Possible per slot:", [sorted(s) for s in possible])
assert all(len(s) == 1 for s in possible)
export_perm = [next(iter(s)) for s in possible]
print("Export perm:", export_perm)
assert len(set(export_perm)) == 20

opcodes = sorted(opcodes)
print("Opcodes:", opcodes)
assert len(opcodes) == 7

def exec_op(opname, r, a, b):
    if opname == "XOR":
        r[a] ^= b
    elif opname == "ADD":
        r[a] = (r[a] + b) & 0xFF
    elif opname == "ROL":
        s = b & 7
        v = r[a]
        r[a] = ((v << s) | (v >> (8 - s))) & 0xFF
    elif opname == "SWAP":
        r[a], r[b] = r[b], r[a]
    elif opname == "MIX":
        r[a] = (r[a] + r[b]) & 0xFF
    elif opname == "MUL":
        r[a] = (r[a] * (b | 1)) & 0xFF
    elif opname == "XORMIX":
        r[a] ^= r[b]

def inv_op(opname, r, a, b):
    if opname == "XOR":
        r[a] ^= b
    elif opname == "ADD":
        r[a] = (r[a] - b) & 0xFF
    elif opname == "ROL":
        s = b & 7
        v = r[a]
        r[a] = ((v >> s) | (v << (8 - s))) & 0xFF
    elif opname == "SWAP":
        r[a], r[b] = r[b], r[a]
    elif opname == "MIX":
        r[a] = (r[a] - r[b]) & 0xFF
    elif opname == "MUL":
        inv = pow(b | 1, -1, 256)
        r[a] = (r[a] * inv) & 0xFF
    elif opname == "XORMIX":
        r[a] ^= r[b]

# Pre-unpermute target canonical after states for all traces
inv_export = [0] * 20
for slot, can in enumerate(export_perm):
    inv_export[can] = slot

parsed_traces = []
for tr in traces:
    before = list(bytes.fromhex(tr["before"]))
    exp_after = bytes.fromhex(tr["exported_after"])
    can_after = [exp_after[inv_export[i]] for i in range(20)]
    parsed_traces.append((before, tr["instructions"], can_after))

# Check which opcodes ever have b >= 20 or b == a -> cannot be SWAP, MIX, XORMIX
reg_reg_ops = {"SWAP", "MIX", "XORMIX"}
non_reg_ops = set()
for _, instrs, _ in parsed_traces:
    for op, a, b in instrs:
        if b >= 20 or b == a:
            non_reg_ops.add(op)
print("Opcodes that must be immediate:", sorted(non_reg_ops))

# Also inspect program opcodes
prog_name = [k for k in ev if k != "calibration.json"][0]
prog = ev[prog_name]
print("Program keys:", prog.keys())
for op, a, b in prog["instructions"]:
    if b >= 20 or b == a:
        non_reg_ops.add(op)

OPNAMES = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
matches = []
for perm_names in itertools.permutations(OPNAMES):
    opmap = dict(zip(opcodes, perm_names))
    if any(opmap[op] in reg_reg_ops for op in non_reg_ops):
        continue
    ok = True
    for before, instrs, can_after in parsed_traces:
        r = list(before)
        for op, a, b in instrs:
            exec_op(opmap[op], r, a, b)
        if r != can_after:
            ok = False
            break
    if ok:
        matches.append(opmap)

print("Opcode map matches:", matches)
assert len(matches) == 1
opmap = matches[0]

# Invert main program
exp_final = bytes.fromhex(prog["exported_terminal"])
r = [exp_final[inv_export[i]] for i in range(20)]
for op, a, b in reversed(prog["instructions"]):
    inv_op(opmap[op], r, a, b)

# Forward verify
r_check = list(r)
for op, a, b in prog["instructions"]:
    exec_op(opmap[op], r_check, a, b)
assert bytes(r_check[export_perm[s]] for s in range(20)) == exp_final

init_hex = bytes(r).hex()
ans = (
    init_hex
    + "|"
    + ",".join(str(x) for x in export_perm)
    + "|"
    + ",".join(f"{op}:{opmap[op]}" for op in sorted(opmap))
)
print("Page 4 answer:", ans)
p5_str = decrypt_page(notes, 5, ans)
with open(os.path.join(PAGES_DIR, "page_05.json"), "w") as f:
    f.write(p5_str)
print("\n=== PAGE 5 ===")
print(p5_str[:4000])
