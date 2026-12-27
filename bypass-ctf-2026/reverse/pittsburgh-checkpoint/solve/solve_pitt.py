import struct, json, hashlib, hmac, zlib, os

CVM_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Pittsburgh_Checkpoint.cvm")
SCRATCH_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pitt")
os.makedirs(SCRATCH_DIR, exist_ok=True)

def exec_cvm9(op, a, b, c, imm, regs, mem, pc):
    regs = list(regs)
    mem = list(mem)
    npc = pc + 1
    if op == "MOV": regs[a] = regs[b]
    elif op == "ADD": regs[a] = (regs[b] + regs[c]) & 0xFFFF
    elif op == "SUB": regs[a] = (regs[b] - regs[c]) & 0xFFFF
    elif op == "XOR": regs[a] = regs[b] ^ regs[c]
    elif op == "AND": regs[a] = regs[b] & regs[c]
    elif op == "OR": regs[a] = regs[b] | regs[c]
    elif op == "ROL":
        r = (regs[c] + imm) % 16
        x = regs[b]
        regs[a] = ((x << r) | (x >> (16 - r))) & 0xFFFF if r else x
    elif op == "MUL": regs[a] = (regs[b] * regs[c]) & 0xFFFF
    elif op == "LOADI": regs[a] = imm & 0xFFFF
    elif op == "LOAD": regs[a] = mem[(regs[b] + imm) % 16]
    elif op == "STORE": mem[(regs[b] + imm) % 16] = regs[a]
    elif op == "SWAP": regs[a], regs[b] = regs[b], regs[a]
    elif op == "JNZ":
        if regs[a] != 0:
            npc = imm
    elif op == "CMPLT": regs[a] = 1 if regs[b] < regs[c] else 0
    elif op == "ADC": regs[a] = (regs[b] + regs[c] + (imm & 1)) & 0xFFFF
    elif op == "NOT": regs[a] = (~regs[b]) & 0xFFFF
    else: raise ValueError(op)
    return [regs, mem, npc]

def solve_outer():
    data = open(CVM_PATH, "rb").read()
    assert data[:4] == b"CVM9"
    jlen = struct.unpack("<I", data[4:8])[0]
    obj = json.loads(data[8:8+jlen].decode("utf-8"))
    bc_start = 8 + jlen
    bc_len = obj["bytecode_length"]
    bc = data[bc_start:bc_start+bc_len]
    ct = data[bc_start+bc_len:]
    ops = list(obj["operations"].keys())

    triples = []
    for mod in obj["modules"]:
        fps = mod["logical_register_fingerprints"]
        fp_to_log = {fp: idx for idx, fp in enumerate(fps)}
        p2l = {p: fp_to_log[fp] for p, fp in mod["physical_probe"]}
        assert len(p2l) == 8

        by_opc = {}
        for cal in mod["calibrations"]:
            opc, pa, pb, pc_reg, imm = cal["word"]
            by_opc.setdefault(opc, []).append((p2l[pa], p2l[pb], p2l[pc_reg], imm, cal["before"], cal["after"]))

        opmap = {}
        for opc, samples in by_opc.items():
            cands = []
            for op in ops:
                if all(exec_cvm9(op, a, b, c, imm, bef[0], bef[1], bef[2]) == aft for a, b, c, imm, bef, aft in samples):
                    cands.append(op)
            assert len(cands) == 1, f"mod {mod['module']} opc {opc}: {cands}"
            opmap[opc] = cands[0]
        print(f"Module {mod['module']}: mapped {len(opmap)} opcodes")

        for pi, prog in enumerate(mod["programs"]):
            off = prog["offset"]
            nw = prog["words"]
            code = []
            for i in range(nw):
                opc, pa, pb, pc_reg, imm = struct.unpack_from("<BBBBH", bc, off + 6*i)
                code.append((opmap[opc], p2l[pa], p2l[pb], p2l[pc_reg], imm))
            regs = list(prog["initial_registers"])
            mem = list(prog["initial_memory"])
            pc = 0
            steps = 0
            while pc < nw:
                op, a, b, c, imm = code[pc]
                regs, mem, pc = exec_cvm9(op, a, b, c, imm, regs, mem, pc)
                steps += 1
                assert steps < 1000000
            triples.append([regs, mem, pc])

    s = json.dumps(triples, separators=(",", ":"))
    token = hashlib.sha256(s.encode("ascii")).hexdigest()
    print("Outer token:", token)

    arch = obj["archive"]
    key = hashlib.sha256(token.encode("ascii")).digest()
    nonce = bytes.fromhex(arch["nonce"])
    stream = bytearray()
    ctr = 0
    while len(stream) < len(ct):
        stream.extend(hmac.new(key, nonce + struct.pack(">I", ctr), hashlib.sha256).digest())
        ctr += 1
    pt_comp = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
    pt = zlib.decompress(pt_comp)
    h = hashlib.sha256(pt).hexdigest()
    assert h == arch["sha256"], f"SHA mismatch: {h} != {arch['sha256']}"
    out_path = os.path.join(SCRATCH_DIR, "inner.bin")
    with open(out_path, "wb") as f:
        f.write(pt)
    print(f"Inner archive decrypted! len={len(pt)}, magic={pt[:32]!r}")

if __name__ == "__main__":
    solve_outer()
