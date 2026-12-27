import struct, json, hashlib, hmac, base64, zlib, os

BIN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Jackson_Gatekeeper.bin")
SCRATCH_DIR = os.path.dirname(os.path.abspath(__file__))
PAGES_DIR = os.path.join(SCRATCH_DIR, "pages")
os.makedirs(PAGES_DIR, exist_ok=True)

def load_bin():
    data = open(BIN_PATH, "rb").read()
    jlen = struct.unpack("<I", data[7:11])[0]
    obj = json.loads(data[11:11+jlen].decode("utf-8"))
    prog_bytes = data[11+jlen:]
    return obj, prog_bytes

def decrypt_page(obj, page_num, prev_answer):
    nb = obj["notebook"]
    salt = bytes.fromhex(nb["salt"])
    page = None
    for p in nb["pages"]:
        if p["number"] == page_num:
            page = p
            break
    assert page is not None, f"Page {page_num} not found"
    ct = base64.b64decode(page["body"])
    key = hashlib.sha256(prev_answer.encode("utf-8") + salt).digest()
    stream = bytearray()
    counter = 0
    while len(stream) < len(ct):
        msg = struct.pack(">HI", page_num, counter)
        stream.extend(hmac.new(key, msg, hashlib.sha256).digest())
        counter += 1
    pt_comp = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
    pt = zlib.decompress(pt_comp)
    h = hashlib.sha256(pt).hexdigest()
    assert h == page["sha256"], f"SHA256 mismatch on page {page_num}: got {h}, expected {page['sha256']}"
    out_path = os.path.join(PAGES_DIR, f"page_{page_num:02d}.txt")
    with open(out_path, "wb") as f:
        f.write(pt)
    return pt.decode("utf-8", errors="replace")

def exec_op(op, arg, stack, regs, pc):
    stack = list(stack)
    regs = list(regs)
    next_pc = pc + 1
    if op == "PUSH":
        stack.append(arg & 0xFFFF)
    elif op == "LOAD":
        stack.append(regs[arg % 8])
    elif op == "SAVE":
        regs[arg % 8] = stack.pop()
    elif op == "ADD":
        b = stack.pop(); a = stack.pop()
        stack.append((a + b) & 0xFFFF)
    elif op == "SUB":
        b = stack.pop(); a = stack.pop()
        stack.append((a - b) & 0xFFFF)
    elif op == "XOR":
        b = stack.pop(); a = stack.pop()
        stack.append((a ^ b) & 0xFFFF)
    elif op == "AND":
        b = stack.pop(); a = stack.pop()
        stack.append((a & b) & 0xFFFF)
    elif op == "OR":
        b = stack.pop(); a = stack.pop()
        stack.append((a | b) & 0xFFFF)
    elif op == "ROT":
        x = stack.pop()
        r = arg % 16
        res = ((x << r) | (x >> (16 - r))) & 0xFFFF if r else x
        stack.append(res)
    elif op == "DUP":
        stack.append(stack[-1])
    elif op == "SWAP":
        stack[-1], stack[-2] = stack[-2], stack[-1]
    elif op == "DROP":
        stack.pop()
    elif op == "MUL":
        b = stack.pop(); a = stack.pop()
        stack.append((a * b) & 0xFFFF)
    elif op == "NEG":
        x = stack.pop()
        stack.append((-x) & 0xFFFF)
    elif op == "SELECT":
        cond = stack.pop(); b = stack.pop(); a = stack.pop()
        stack.append(a if cond != 0 else b)
    elif op == "JNZ":
        cond = stack.pop()
        if cond != 0:
            next_pc = arg
        else:
            next_pc = pc + 1
    else:
        raise ValueError(op)
    return [stack, regs, next_pc]

def solve_stage0():
    obj, prog_bytes = load_bin()
    ops = list(obj["possible_operations"].keys())
    triples = []
    for mod in obj["modules"]:
        # Infer opcode mapping from calibration
        by_opcode = {}
        for cal in mod["calibration"]:
            opc, arg = cal["word"]
            by_opcode.setdefault(opc, []).append((arg, cal["before"], cal["after"]))
        opmap = {}
        for opc, samples in by_opcode.items():
            cands = []
            for op in ops:
                ok = True
                for arg, bef, aft in samples:
                    try:
                        res = exec_op(op, arg, bef[0], bef[1], bef[2])
                    except Exception:
                        ok = False
                        break
                    if res != aft:
                        ok = False
                        break
                if ok:
                    cands.append(op)
            assert len(cands) == 1, f"Mod {mod['module']} opc {opc}: cands={cands}"
            opmap[opc] = cands[0]
        print(f"Module {mod['module']}: mapped {len(opmap)} opcodes: {sorted(opmap.values())}")
        # Execute programs
        for pi, prog in enumerate(mod["programs"]):
            off = prog["offset"]
            nwords = prog["words"]
            code = []
            for i in range(nwords):
                opc, arg = struct.unpack_from("<BH", prog_bytes, off + 3*i)
                code.append((opc, arg))
            stack = list(prog["initial_stack"])
            regs = list(prog["initial_registers"])
            pc = 0
            steps = 0
            while pc < nwords:
                opc, arg = code[pc]
                op = opmap[opc]
                stack, regs, pc = exec_op(op, arg, stack, regs, pc)
                steps += 1
                assert steps < 1000000, f"Infinite loop in mod {mod['module']} prog {pi}"
            triples.append([stack, regs, pc])
    s = json.dumps(triples, separators=(",", ":"))
    token = hashlib.sha256(s.encode("ascii")).hexdigest()
    print("Stage 0 token:", token)
    p1 = decrypt_page(obj, 1, token)
    print("Page 1 decrypted! Length:", len(p1))
    print("Page 1 preview:\n", p1[:1500])

if __name__ == "__main__":
    solve_stage0()
