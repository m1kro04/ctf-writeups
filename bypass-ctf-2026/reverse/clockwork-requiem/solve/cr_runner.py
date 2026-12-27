#!/usr/bin/env python3
"""
Clockwork Requiem (Bypass CTF 2026, 250 pts) — Full CVM3 outer VM + 61-stage CVM4 solver.
"""
import base64
import hashlib
import itertools
import json
import os
import struct
import sys
import zlib
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
CVM_PATH = os.path.join(HERE, "..", "challenge", "Clockwork_Requiem.cvm")
ANS_PATH = os.path.join(HERE, "answers.json")
EVENT_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))

sys.path.insert(0, os.path.join(EVENT_ROOT, "misc", "cordyceps-census", "solve"))
import cc_solvers

sys.path.insert(0, os.path.join(EVENT_ROOT, "steganography", "dead-air-hymn", "solve"))
import dah_solver

sys.path.insert(0, os.path.join(EVENT_ROOT, "forensics", "fedra-blackout-logs", "solve"))
import fbl_runner


def apply_op(name, cells, a, b):
    if name == "XOR":
        cells[a] ^= b
    elif name == "ADD":
        cells[a] = (cells[a] + b) & 0xFF
    elif name == "ROL":
        r = b & 7
        v = cells[a]
        cells[a] = ((v << r) | (v >> (8 - r))) & 0xFF if r else v
    elif name == "SWAP":
        cells[a], cells[b] = cells[b], cells[a]
    elif name == "MIX":
        cells[a] = (cells[a] + cells[b]) & 0xFF
    elif name == "MUL":
        cells[a] = (cells[a] * (2 * b + 1)) & 0xFF
    elif name == "XORMIX":
        cells[a] ^= cells[b]


def decode_cvm3(cvm_path=CVM_PATH):
    data = open(cvm_path, "rb").read()
    assert data[:4] == b"CVM3"
    pos, chunks = 4, {}
    while pos < len(data):
        tag = data[pos : pos + 4]
        ln = struct.unpack(">I", data[pos + 4 : pos + 8])[0]
        chunks[tag] = data[pos + 8 : pos + 8 + ln]
        pos += 8 + ln

    # 1. Fit ASMB physical encoding
    asmb = chunks[b"ASMB"]
    pairs = [(asmb[i : i + 3], asmb[i + 3 : i + 6]) for i in range(0, len(asmb), 6)]
    best_asmb = (0, None, None)
    for perm in itertools.permutations(range(3)):
        xors = Counter((phys[perm[0]] ^ log[0], phys[perm[1]] ^ log[1], phys[perm[2]] ^ log[2]) for log, phys in pairs)
        key, cnt = xors.most_common(1)[0]
        if cnt > best_asmb[0]:
            best_asmb = (cnt, perm, key)
    cnt_asmb, p_asmb, k_asmb = best_asmb
    print(f"ASMB fit: {cnt_asmb}/{len(pairs)} matched, perm={p_asmb}, xor={[hex(x) for x in k_asmb]}")

    def dec_instr(p0, p1, p2):
        p = (p0, p1, p2)
        return (p[p_asmb[0]] ^ k_asmb[0], p[p_asmb[1]] ^ k_asmb[1], p[p_asmb[2]] ^ k_asmb[2])

    # 2. Parse TRCE and recover 80-cell export permutation & XOR mask
    trce = chunks[b"TRCE"]
    records, p = [], 0
    while p < len(trce):
        cnt = trce[p]
        before = list(trce[p + 1 : p + 81])
        phys = trce[p + 81 : p + 81 + 3 * cnt]
        instrs = [dec_instr(phys[i], phys[i + 1], phys[i + 2]) for i in range(0, 3 * cnt, 3)]
        export = list(trce[p + 81 + 3 * cnt : p + 161 + 3 * cnt])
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
    assert len(set(perm)) == 80

    def unexport(exp):
        aft = [0] * 80
        for j in range(80):
            aft[perm[j]] = exp[j] ^ mask[j]
        return aft

    # 3. Infer 7-opcode mapping from TRCE
    op_names = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
    unexp_recs = sorted([(bef, ins, unexport(exp)) for bef, ins, exp in records], key=lambda x: len(x[1]))
    possible = {op: set(op_names) for op in range(7)}
    for bef, ins, aft in unexp_recs:
        if len(ins) == 1:
            op, a, b = ins[0]
            for nm in list(possible[op]):
                c = bef[:]
                apply_op(nm, c, a, b)
                if c != aft:
                    possible[op].discard(nm)

    op_map = None

    def search_ops(idx, used, cur):
        nonlocal op_map
        if op_map is not None:
            return
        if idx == 7:
            for bef, ins, aft in unexp_recs:
                c = bef[:]
                for op, a, b in ins:
                    apply_op(cur[op], c, a, b)
                if c != aft:
                    return
            op_map = dict(cur)
            return
        for nm in sorted(possible[idx]):
            if nm not in used:
                cur[idx] = nm
                used.add(nm)
                search_ops(idx + 1, used, cur)
                used.remove(nm)
                if op_map is not None:
                    return

    search_ops(0, set(), {})
    assert op_map is not None
    print("Recovered op_map:", op_map)

    # 4. Rewind PROG on TERM
    prog = chunks[b"PROG"]
    instrs = [dec_instr(prog[i], prog[i + 1], prog[i + 2]) for i in range(0, len(prog), 3)]
    cells = unexport(list(chunks[b"TERM"]))
    for op, a, b in reversed(instrs):
        name = op_map[op]
        if name == "XOR":
            cells[a] ^= b
        elif name == "ADD":
            cells[a] = (cells[a] - b) & 0xFF
        elif name == "ROL":
            r = b & 7
            v = cells[a]
            cells[a] = ((v >> r) | (v << (8 - r))) & 0xFF if r else v
        elif name == "SWAP":
            cells[a], cells[b] = cells[b], cells[a]
        elif name == "MIX":
            cells[a] = (cells[a] - cells[b]) & 0xFF
        elif name == "MUL":
            cells[a] = (cells[a] * pow(2 * b + 1, -1, 256)) & 0xFF
        elif name == "XORMIX":
            cells[a] ^= cells[b]

    init = bytes(cells)
    assert init[:2] == b"CV"
    L = init[2]
    payload = init[3 : 3 + L]
    assert struct.unpack(">I", init[3 + L : 7 + L])[0] == (zlib.crc32(payload) & 0xFFFFFFFF)
    dispatch = payload.decode("utf-8")

    # 5. Parse ARCV items
    arcv = chunks[b"ARCV"]
    items, p = [], 0
    while p < len(arcv):
        ln = struct.unpack(">I", arcv[p : p + 4])[0]
        items.append(arcv[p + 4 : p + 4 + ln])
        p += 4 + ln
    return dispatch, items


def decrypt_stage(items, seq, prev_str):
    ct = items[seq - 1]
    ks = hashlib.shake_256(b"CR" + struct.pack(">I", seq) + prev_str.encode("utf-8")).digest(len(ct))
    raw = zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks)))
    if raw[:4] != b"CVM4":
        return raw.decode("utf-8")
    p, recs, cur_spec = 4, [], None
    while p < len(raw):
        tag = raw[p : p + 4]
        ln = struct.unpack(">I", raw[p + 4 : p + 8])[0]
        val = raw[p + 8 : p + 8 + ln]
        p += 8 + ln
        if tag == b"SPEC":
            cur_spec = val.decode("utf-8")
        elif tag == b"DATA":
            recs.append((cur_spec, json.loads(val.decode("utf-8"))))
            cur_spec = None
    return recs


def extract_title(spec):
    first = spec.splitlines()[0].strip()
    return first[len("Record:") :].strip() if first.startswith("Record:") else first


def solve_one(title, spec, obs):
    raw_files = {}
    for o in obs:
        if "base64" in o:
            raw_files[o["name"]] = base64.b64decode(o["base64"])
        elif "json" in o:
            raw_files[o["name"]] = json.dumps(o["json"]).encode("utf-8")
        elif "text" in o:
            raw_files[o["name"]] = o["text"].encode("utf-8")
    if title in fbl_runner.LOCAL_SOLVERS:
        return fbl_runner.LOCAL_SOLVERS[title](spec, obs, raw_files)
    if title in cc_solvers.SOLVERS:
        return cc_solvers.SOLVERS[title](spec, obs)
    if title in dah_solver.SOLVERS:
        return dah_solver.SOLVERS[title]({"record": title, "specification": spec, "observations": obs})
    return None


def main():
    dispatch, items = decode_cvm3()
    print(f"Dispatch: {dispatch} (total items: {len(items)})")
    use_cache = "--no-cache" not in sys.argv
    answers = json.load(open(ANS_PATH)) if (use_cache and os.path.exists(ANS_PATH)) else {}

    prev = dispatch
    for seq in range(1, len(items) + 1):
        key = str(seq)
        dec = decrypt_stage(items, seq, prev)
        if isinstance(dec, str):
            print(f"\n========== SEQ {seq} (TERMINAL) ==========")
            print("FLAG:", dec)
            return

        titles = [extract_title(s) for s, _ in dec]
        if key in answers:
            print(f"SEQ {seq:02d} [CACHED OK]: {titles}")
            prev = answers[key]
            continue

        print(f"SEQ {seq:02d}: {titles}", flush=True)
        rec_answers = []
        for idx, (spec, obs) in enumerate(dec):
            ans = solve_one(titles[idx], spec, obs)
            assert ans is not None, f"Unimplemented solver: {titles[idx]}"
            rec_answers.append(ans)

        combined = "\n".join(rec_answers)
        decrypt_stage(items, seq + 1, combined)
        answers[key] = combined
        prev = combined


if __name__ == "__main__":
    main()
