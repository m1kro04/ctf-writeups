import hashlib
import itertools
import json
import os
from collections import Counter
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_15.json")) as f:
    p15 = json.load(f)

data = p15["evidence"][0]["json"]
print("Keys:", list(data.keys()))
assembly = data["assembly"]
traces = data["traces"]

# 1. Infer 4-byte reorder and masks
pack_matches = []
for order in itertools.permutations([0, 1, 2, 3]):
    masks = []
    for j in range(4):
        c = Counter(phys[j] ^ log[order[j]] for log, phys in assembly)
        masks.append(c.most_common(1)[0][0])
    bad_rows = 0
    bad_multi = False
    for log, phys in assembly:
        exp = [log[order[j]] ^ masks[j] for j in range(4)]
        diffs = sum(1 for x, y in zip(exp, phys) if x != y)
        if diffs > 0:
            bad_rows += 1
            if diffs != 1:
                bad_multi = True
    if bad_rows == 7 and not bad_multi:
        pack_matches.append((order, masks))

print("Pack matches:", pack_matches)
assert len(pack_matches) == 1
order, masks = pack_matches[0]

def unpack(instr):
    vals = [0, 0, 0, 0]
    for j in range(4):
        vals[order[j]] = instr[j] ^ masks[j]
    return tuple(vals)

opcodes = sorted({unpack(ins)[0] for _, instrs, _ in traces for ins in instrs})
print("Opcodes:", opcodes)
assert len(opcodes) == 4

def exec_op(name, r, a, b, c):
    if name == "XOR3":
        r[a] ^= (r[b] ^ r[c])
    elif name == "ADDSUB":
        r[a] = (r[a] + r[b] - r[c]) & 0xFF
    elif name == "ROL":
        s = r[b] & 7
        v = r[a]
        r[a] = ((v << s) | (v >> (8 - s))) & 0xFF
    elif name == "SWAP":
        r[a], r[b] = r[b], r[a]

def inv_op(name, r, a, b, c):
    if name == "XOR3":
        r[a] ^= (r[b] ^ r[c])
    elif name == "ADDSUB":
        r[a] = (r[a] - r[b] + r[c]) & 0xFF
    elif name == "ROL":
        s = r[b] & 7
        v = r[a]
        r[a] = ((v >> s) | (v << (8 - s))) & 0xFF
    elif name == "SWAP":
        r[a], r[b] = r[b], r[a]

OPNAMES = ["XOR3", "ADDSUB", "ROL", "SWAP"]
matches = []
for perm in itertools.permutations(OPNAMES):
    opmap = dict(zip(opcodes, perm))
    ok = True
    for bef, instrs, aft in traces:
        r = list(bef)
        for ins in instrs:
            op, a, b, c = unpack(ins)
            exec_op(opmap[op], r, a, b, c)
        if r != aft:
            ok = False
            break
    if ok:
        matches.append(opmap)

print("Op matches:", matches)
assert len(matches) == 1
opmap = matches[0]

prog = [unpack(ins) for ins in data["program"]]
for op, a, b, c in prog:
    assert a != b and a != c

r = list(data["terminal"])
for op, a, b, c in reversed(prog):
    inv_op(opmap[op], r, a, b, c)

# Forward check
chk = list(r)
for op, a, b, c in prog:
    exec_op(opmap[op], chk, a, b, c)
assert chk == list(data["terminal"])

ans = bytes(r).hex()
print("Page 15 answer:", ans)
if "answer_sha256" in data:
    assert hashlib.sha256(ans.encode()).hexdigest() == data["answer_sha256"]

p16_str = decrypt_page(notes, 16, ans)
with open(os.path.join(PAGES_DIR, "page_16.json"), "w") as f:
    f.write(p16_str)
print("\n=== PAGE 16 ===")
print(p16_str[:4000])
