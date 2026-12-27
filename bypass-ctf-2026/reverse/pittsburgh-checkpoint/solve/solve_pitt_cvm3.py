import struct, json, hashlib, zlib, itertools, os
from collections import Counter

INNER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inner.bin")
RECS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recs")
os.makedirs(RECS_DIR, exist_ok=True)

def load_inner_chunks():
    data = open(INNER_PATH, "rb").read()
    assert data[:4] == b"CVM3"
    pos = 4
    chunks = {}
    while pos < len(data):
        tag = data[pos:pos+4].decode()
        ln = struct.unpack(">I", data[pos+4:pos+8])[0]
        chunks[tag] = data[pos+8:pos+8+ln]
        pos += 8 + ln
    # Parse ARCV repeated u32be length | ciphertext
    arcv = chunks["ARCV"]
    recs = []
    p = 0
    while p < len(arcv):
        ln = struct.unpack(">I", arcv[p:p+4])[0]
        recs.append(arcv[p+4:p+4+ln])
        p += 4 + ln
    assert p == len(arcv)
    arci = json.loads(chunks["ARCI"].decode("utf-8"))
    assert len(recs) == arci["count"]
    return chunks, arci, recs

def decrypt_rec(arci, recs, seq_num, prev_str):
    ct = recs[seq_num - 1]
    domain = arci["domain"].encode("ascii")
    h = hashlib.shake_256(domain + struct.pack(">I", seq_num) + prev_str.encode("utf-8"))
    stream = h.digest(len(ct))
    comp = bytes(a ^ b for a, b in zip(ct, stream))
    raw = zlib.decompress(comp)
    out_path = os.path.join(RECS_DIR, f"rec_{seq_num:02d}.bin")
    with open(out_path, "wb") as f:
        f.write(raw)
    return raw

def parse_cvm4(raw):
    if not raw.startswith(b"CVM4"):
        return None, raw
    pos = 4
    tlvs = {}
    while pos < len(raw):
        tag = raw[pos:pos+4].decode("ascii")
        ln = struct.unpack(">I", raw[pos+4:pos+8])[0]
        tlvs[tag] = raw[pos+8:pos+8+ln]
        pos += 8 + ln
    assert pos == len(raw)
    return tlvs, raw

def solve_cvm3():
    chunks, arci, recs = load_inner_chunks()
    print("Loaded", len(recs), "ARCV records; sizes:", [len(r) for r in recs])

    # 1. Infer packing from ASMB (48 records of 6 bytes: logical[3], physical[3])
    asmb = chunks["ASMB"]
    pairs = [(asmb[i:i+3], asmb[i+3:i+6]) for i in range(0, len(asmb), 6)]
    best_pack = None
    for src in itertools.permutations([0, 1, 2]):
        masks = []
        for j in range(3):
            c = Counter(phys[j] ^ log[src[j]] for log, phys in pairs)
            masks.append(c.most_common(1)[0][0])
        matches = sum(1 for log, phys in pairs if all(phys[j] == (log[src[j]] ^ masks[j]) for j in range(3)))
        if best_pack is None or matches > best_pack[0]:
            best_pack = (matches, list(src), masks)
    print(f"ASMB best pack: {best_pack[0]}/{len(pairs)} matches, src={best_pack[1]}, masks={best_pack[2]}")
    _, src, masks = best_pack

    def unpack_stream(b):
        assert len(b) % 3 == 0
        out = []
        for i in range(0, len(b), 3):
            rec = [0, 0, 0]
            for j in range(3):
                rec[src[j]] = b[i+j] ^ masks[j]
            out.append(tuple(rec))
        return out

    # 2. Parse TRCE: repeated (count:u8, before[80], physical[3*count], export[80])
    trce = chunks["TRCE"]
    p = 0
    traces = []
    while p < len(trce):
        cnt = trce[p]; p += 1
        bef = list(trce[p:p+80]); p += 80
        ins = unpack_stream(trce[p:p+3*cnt]); p += 3*cnt
        exp = list(trce[p:p+80]); p += 80
        traces.append((bef, ins, exp))
    assert p == len(trce)
    print("Parsed", len(traces), "traces")

    # 3. Infer export permutation and per-slot XOR mask (80 cells)
    N = 80
    export_perm = [0] * N
    export_mask = [0] * N
    for s in range(N):
        best = (0, -1, -1)
        for c in range(N):
            val, cnt = Counter(exp[s] ^ bef[c] for bef, _, exp in traces).most_common(1)[0]
            if cnt > best[0]:
                best = (cnt, c, val)
        assert best[0] >= 80, f"Low count for slot {s}: {best}"
        export_perm[s] = best[1]
        export_mask[s] = best[2]
    assert len(set(export_perm)) == N
    inv_perm = [0] * N
    for s, c in enumerate(export_perm):
        inv_perm[c] = s
    print("Recovered 80-cell export permutation and per-slot XOR masks!")

    def unexport(exp):
        return [exp[inv_perm[c]] ^ export_mask[inv_perm[c]] for c in range(N)]

    # 4. Infer 7 opcode semantics
    opcodes = sorted({ins[0] for _, ins_l, _ in traces for ins in ins_l})
    print("Opcodes:", opcodes)
    all_ops = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
    reg_ops = {"SWAP", "MIX", "XORMIX"}

    def apply_op(r, op, a, b):
        if op == "XOR": r[a] ^= b
        elif op == "ADD": r[a] = (r[a] + b) & 0xFF
        elif op == "ROL":
            s = b & 7; x = r[a]
            r[a] = ((x << s) | (x >> (8 - s))) & 0xFF if s else x
        elif op == "SWAP": r[a], r[b] = r[b], r[a]
        elif op == "MIX": r[a] = (r[a] + r[b]) & 0xFF
        elif op == "MUL": r[a] = (r[a] * ((2*b + 1) & 0xFF)) & 0xFF
        elif op == "XORMIX": r[a] ^= r[b]

    def inv_op(r, op, a, b):
        if op == "XOR": r[a] ^= b
        elif op == "ADD": r[a] = (r[a] - b) & 0xFF
        elif op == "ROL":
            s = b & 7; x = r[a]
            r[a] = ((x >> s) | (x << (8 - s))) & 0xFF if s else x
        elif op == "SWAP": r[a], r[b] = r[b], r[a]
        elif op == "MIX": r[a] = (r[a] - r[b]) & 0xFF
        elif op == "MUL": r[a] = (r[a] * pow((2*b + 1) & 0xFF, -1, 256)) & 0xFF
        elif op == "XORMIX": r[a] ^= r[b]

    cal_canon = [(bef, ins, unexport(exp)) for bef, ins, exp in traces]
    must_imm = {opc for _, ins, _ in cal_canon for opc, a, b in ins if b >= N or b == a}
    found = []
    for perm in itertools.permutations(all_ops):
        mp = dict(zip(opcodes, perm))
        if any(mp[o] in reg_ops for o in must_imm):
            continue
        ok = True
        for bef, ins, aft in cal_canon:
            r = list(bef)
            for opc, a, b in ins:
                apply_op(r, mp[opc], a, b)
            if r != aft:
                ok = False; break
        if ok:
            found.append(mp)
    assert len(found) == 1, f"Found {len(found)}: {found}"
    opmap = found[0]
    print("Solved CVM3 opmap:", opmap)

    # 5. Invert PROG from TERM
    prog_ins = unpack_stream(chunks["PROG"])
    term = chunks["TERM"]
    state = unexport(term)
    for opc, a, b in reversed(prog_ins):
        inv_op(state, opmap[opc], a, b)
    frame = bytes(state)
    print("Recovered initial frame:", frame)
    assert frame[:2] == b"CV"
    dlen = frame[2]
    payload = frame[3:3+dlen]
    crc_exp = struct.unpack(">I", frame[3+dlen:7+dlen])[0]
    crc_got = zlib.crc32(payload) & 0xFFFFFFFF
    assert crc_got == crc_exp, f"CRC mismatch: {crc_got} != {crc_exp}"
    dispatch = payload.decode("utf-8")
    print("Recovered dispatch:", repr(dispatch))

    # 6. Decrypt record 1
    r1 = decrypt_rec(arci, recs, 1, dispatch)
    tlvs, _ = parse_cvm4(r1)
    print("Record 1 TLVs:", {k: len(v) for k, v in tlvs.items()})
    print("Record 1 SPEC:\n", tlvs["SPEC"].decode("utf-8"))
    print("Record 1 DATA preview:\n", tlvs["DATA"][:600].decode("utf-8", errors="replace"))

if __name__ == "__main__":
    solve_cvm3()
