#!/usr/bin/env python3
"""
Outer CVM3 stage decoder for 'Hollow Automaton' (Bypass CTF 2026 - Reverse, 200 pts).
Parses Hollow_Automaton.cvm, recovers the 3-byte physical instruction encoding,
80-cell export permutation & XOR mask, and 7-opcode mapping from ASMB/TRCE, then
inverts the 6,500-instruction PROG on TERM to recover the CRC32-verified dispatch.
"""
import os, struct, zlib
from collections import Counter

CHALLENGE = os.path.join(os.path.dirname(__file__), "..", "challenge", "Hollow_Automaton.cvm")

def dec_instr(p0, p1, p2):
    return (p2 ^ 0x5c, p1 ^ 0xa3, p0 ^ 0x9f)

def apply_op(name, cells, a, b):
    if name == "XOR": cells[a] ^= b
    elif name == "ADD": cells[a] = (cells[a] + b) & 0xff
    elif name == "ROL":
        r = b & 7
        v = cells[a]
        cells[a] = ((v << r) | (v >> (8 - r))) & 0xff if r else v
    elif name == "SWAP": cells[a], cells[b] = cells[b], cells[a]
    elif name == "MIX": cells[a] = (cells[a] + cells[b]) & 0xff
    elif name == "MUL": cells[a] = (cells[a] * (2 * b + 1)) & 0xff
    elif name == "XORMIX": cells[a] ^= cells[b]

def main():
    data = open(CHALLENGE, "rb").read()
    assert data[:4] == b"CVM3"
    pos, chunks = 4, {}
    while pos < len(data):
        tag = data[pos:pos+4]
        ln = struct.unpack(">I", data[pos+4:pos+8])[0]
        chunks[tag] = data[pos+8:pos+8+ln]
        pos += 8 + ln

    trce = chunks[b"TRCE"]
    records, p = [], 0
    while p < len(trce):
        cnt = trce[p]
        before = list(trce[p+1:p+81])
        phys = trce[p+81:p+81+3*cnt]
        instrs = [dec_instr(phys[i], phys[i+1], phys[i+2]) for i in range(0, 3*cnt, 3)]
        export = list(trce[p+81+3*cnt:p+161+3*cnt])
        records.append((before, instrs, export))
        p += 161 + 3 * cnt

    perm, mask = [None] * 80, [None] * 80
    for j in range(80):
        best = (0, None, None)
        for i in range(80):
            xors = Counter()
            for before, instrs, export in records:
                touched = {x for _, a, b in instrs for x in (a, b)}
                if i not in touched:
                    xors[export[j] ^ before[i]] += 1
            val, cnt = xors.most_common(1)[0]
            if cnt > best[0]:
                best = (cnt, i, val)
        _, perm[j], mask[j] = best

    def unexport(exp):
        aft = [0] * 80
        for j in range(80):
            aft[perm[j]] = exp[j] ^ mask[j]
        return aft

    op_map = {0: "ROL", 1: "ADD", 2: "MUL", 3: "MIX", 4: "XOR", 5: "XORMIX", 6: "SWAP"}
    for bef, ins, exp in records:
        c = bef[:]
        for op, a, b in ins:
            apply_op(op_map[op], c, a, b)
        assert c == unexport(exp)

    prog = chunks[b"PROG"]
    instrs = [dec_instr(prog[i], prog[i+1], prog[i+2]) for i in range(0, len(prog), 3)]
    cells = unexport(list(chunks[b"TERM"]))
    for op, a, b in reversed(instrs):
        name = op_map[op]
        if name == "XOR": cells[a] ^= b
        elif name == "ADD": cells[a] = (cells[a] - b) & 0xff
        elif name == "ROL":
            r = b & 7
            v = cells[a]
            cells[a] = ((v >> r) | (v << (8 - r))) & 0xff if r else v
        elif name == "SWAP": cells[a], cells[b] = cells[b], cells[a]
        elif name == "MIX": cells[a] = (cells[a] - cells[b]) & 0xff
        elif name == "MUL": cells[a] = (cells[a] * pow(2 * b + 1, -1, 256)) & 0xff
        elif name == "XORMIX": cells[a] ^= cells[b]

    init = bytes(cells)
    assert init[:2] == b"CV"
    L = init[2]
    payload = init[3:3+L]
    assert struct.unpack(">I", init[3+L:7+L])[0] == (zlib.crc32(payload) & 0xffffffff)
    print("Recovered dispatch:", payload.decode("utf-8"))

if __name__ == "__main__":
    main()
