import base64
import itertools
import json
import os
from collections import Counter
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_08.json")) as f:
    p8 = json.load(f)

print("Evidence:", [e["name"] for e in p8["evidence"]])
ev = {e["name"]: e.get("json", e.get("base64")) for e in p8["evidence"]}
for k, v in ev.items():
    print(k, list(v.keys()) if isinstance(v, dict) else f"str(len={len(v)})")

# 1. Infer field order and masks from assembler-fixtures.json
asm = ev["assembler-fixtures.json"]
fixtures = asm["fixtures"]
faults_target = asm["faults"]

pack_matches = []
for order in itertools.permutations([0, 1, 2]):
    masks = []
    for j in range(3):
        c = Counter(bytes.fromhex(fx["packed"])[j] ^ fx["logical"][order[j]] for fx in fixtures)
        masks.append(c.most_common(1)[0][0])
    bad = 0
    for fx in fixtures:
        pb = bytes.fromhex(fx["packed"])
        exp = bytes(fx["logical"][order[j]] ^ masks[j] for j in range(3))
        if pb != exp:
            bad += 1
    if bad == faults_target:
        pack_matches.append((order, masks))

print("Pack matches:", pack_matches)
assert len(pack_matches) == 1
field_order, masks = pack_matches[0]

# Unpack helper: returns list of (op, a, b)
def unpack_bytes(raw):
    assert len(raw) % 3 == 0
    out = []
    for i in range(0, len(raw), 3):
        vals = [0, 0, 0]
        for j in range(3):
            vals[field_order[j]] = raw[i + j] ^ masks[j]
        out.append(tuple(vals))
    return out

def unpack_stream(hex_str):
    return unpack_bytes(bytes.fromhex(hex_str))

# 2. Infer export permutation from compound-traces.json
ct = ev["compound-traces.json"]
NREG = ct["registers"]
traces = ct["traces"]

possible = [set(range(NREG)) for _ in range(NREG)]
opcodes = set()
unpacked_traces = []
for tr in traces:
    before = list(bytes.fromhex(tr["before"]))
    after = bytes.fromhex(tr["exported_after"])
    instrs = unpack_stream(tr["packed_stream"])
    unpacked_traces.append((before, instrs, after))
    touched = set()
    for op, a, b in instrs:
        opcodes.add(op)
        touched.add(a)
        if 0 <= b < NREG:
            touched.add(b)
    for slot in range(NREG):
        for i in list(possible[slot]):
            if i not in touched and after[slot] != before[i]:
                possible[slot].remove(i)

print("Possible per slot:", [sorted(s) for s in possible])
assert all(len(s) == 1 for s in possible)
export_perm = [next(iter(s)) for s in possible]
inv_export = [0] * NREG
for slot, can in enumerate(export_perm):
    inv_export[can] = slot
print("Export perm:", export_perm)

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
        r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xFF
    elif opname == "XORMIX":
        r[a] ^= r[b]

parsed_traces = [
    (before, instrs, [after[inv_export[i]] for i in range(NREG)])
    for before, instrs, after in unpacked_traces
]

prog_instrs = unpack_bytes(base64.b64decode(ev["program.bin"]))
exp_term = bytes.fromhex(ev["terminal.json"]["exported"])

reg_reg_ops = {"SWAP", "MIX", "XORMIX"}
non_reg_ops = set()
for _, instrs, _ in parsed_traces:
    for op, a, b in instrs:
        if b >= NREG or b == a:
            non_reg_ops.add(op)
for op, a, b in prog_instrs:
    if b >= NREG or b == a:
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

r = [exp_term[inv_export[i]] for i in range(NREG)]
for op, a, b in reversed(prog_instrs):
    inv_op(opmap[op], r, a, b)

# Forward verify
rc = list(r)
for op, a, b in prog_instrs:
    exec_op(opmap[op], rc, a, b)
assert bytes(rc[export_perm[s]] for s in range(NREG)) == exp_term

ans = (
    bytes(r).hex()
    + "|"
    + ",".join(str(x) for x in field_order)
    + "|"
    + ",".join(str(x) for x in masks)
    + "|"
    + ",".join(str(x) for x in export_perm)
    + "|"
    + ",".join(f"{op}:{opmap[op]}" for op in sorted(opmap))
)
print("Page 8 answer:", ans)
p9_str = decrypt_page(notes, 9, ans)
with open(os.path.join(PAGES_DIR, "page_09.json"), "w") as f:
    f.write(p9_str)
print("\n=== PAGE 9 ===")
print(p9_str[:4000])
