import hashlib
import json
import os
import struct
import zlib

SCRATCH = "/home/mikro/.gemini/antigravity/brain/50b4eb49-973c-4f33-93d2-b223fa6fcd01/scratch"
INNER_VCD = os.path.join(SCRATCH, "inner_circuit.vcd")
CACHE_PATH = os.path.join(SCRATCH, "archive_cache.json")
STATE_PATH = os.path.join(SCRATCH, "answers.json")

def load_archive():
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, "r") as f:
            d = json.load(f)
        d["records"] = [bytes.fromhex(r) for r in d["records"]]
        return d

    ctrl = None
    state = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0}
    prev_clk = None
    mode0, mode1, mode2 = [], [], []
    with open(INNER_VCD, "r") as f:
        cur_t = None
        def flush(t):
            nonlocal prev_clk
            if t is None: return
            clk = state["A"]
            if prev_clk == 0 and clk == 1:
                m = state["B"]
                if m == 0: mode0.append((state["C"], state["D"]))
                elif m == 1: mode1.append(state["D"])
                elif m == 2: mode2.append(state["E"])
            prev_clk = clk
        for line in f:
            line = line.strip()
            if not line: continue
            if line.startswith("$comment CONTROL "):
                j = line[len("$comment CONTROL "):]
                if j.endswith(" $end"): j = j[:-5]
                ctrl = json.loads(j)
                continue
            if line.startswith("$"): continue
            if line.startswith("#"):
                flush(cur_t); cur_t = int(line[1:]); continue
            if line[0] in "01": state[line[1:]] = int(line[0])
            elif line[0] == "b":
                bits, sym = line[1:].split()
                state[sym] = int(bits, 2)
        flush(cur_t)

    mapping = {}
    for p in range(8):
        best = min(
            (sum(1 for ref, bus in mode0 if (((bus >> p) & 1) != (((ref >> l) & 1) ^ x))), l, x)
            for l in range(8) for x in (0, 1)
        )
        mapping[p] = (best[1], best[2])

    def decode_bus(b):
        out = 0
        for p, (l, x) in mapping.items():
            out |= (((b >> p) & 1) ^ x) << l
        return out

    dispatch = bytes(decode_bus(b) for b in mode1).decode("utf-8")
    arch_buf = bytearray()
    for w in mode2: arch_buf.extend(w.to_bytes(32, "big"))
    arch_bytes = bytes(arch_buf[:ctrl["archive_bytes"]])
    records = []
    pos = 0
    while pos < len(arch_bytes):
        (rlen,) = struct.unpack_from(">I", arch_bytes, pos)
        pos += 4
        records.append(arch_bytes[pos:pos+rlen])
        pos += rlen

    d = {"ctrl": ctrl, "dispatch": dispatch, "records": [r.hex() for r in records]}
    with open(CACHE_PATH, "w") as f:
        json.dump(d, f)
    d["records"] = records
    return d

def decrypt_record(arch, seq_num, prev_utf8):
    ct = arch["records"][seq_num - 1]
    h = hashlib.shake_256()
    h.update(arch["ctrl"]["domain"].encode("ascii"))
    h.update(struct.pack(">I", seq_num))
    h.update(prev_utf8.encode("utf-8"))
    ks = h.digest(len(ct))
    comp = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(comp)

def parse_fwr3(raw):
    assert raw[:4] == b"FWR3", f"Bad magic: {raw[:16]!r}"
    pos = 4
    puzzles = []
    cur_spec = None
    while pos < len(raw):
        tag = raw[pos:pos+4].decode("ascii")
        pos += 4
        (clen,) = struct.unpack_from(">I", raw, pos)
        pos += 4
        body = raw[pos:pos+clen]
        pos += clen
        if tag == "SPEC":
            cur_spec = body.decode("utf-8")
        elif tag == "DATA":
            puzzles.append((cur_spec, json.loads(body.decode("utf-8"))))
            cur_spec = None
        else:
            raise ValueError(f"Unknown tag {tag}")
    assert pos == len(raw)
    return puzzles

def save_record(seq_num, raw):
    out_dir = os.path.join(SCRATCH, f"rec_{seq_num:02d}")
    os.makedirs(out_dir, exist_ok=True)
    if seq_num == 21 or not raw.startswith(b"FWR3"):
        with open(os.path.join(out_dir, "terminal.txt"), "wb") as f:
            f.write(raw)
        print(f"=== TERMINAL RECORD {seq_num} ===")
        print(raw.decode("utf-8", errors="replace"))
        return None
    puzzles = parse_fwr3(raw)
    for i, (spec, data) in enumerate(puzzles):
        with open(os.path.join(out_dir, f"puzzle_{i}_spec.txt"), "w") as f:
            f.write(spec)
        with open(os.path.join(out_dir, f"puzzle_{i}_data.json"), "w") as f:
            json.dump(data, f, indent=2)
    return puzzles

def print_record_summary(seq_num, puzzles):
    print(f"\n================ RECORD {seq_num} ({len(puzzles)} puzzles) ================")
    for i, (spec, data) in enumerate(puzzles):
        print(f"\n--- Record {seq_num} Puzzle {i} ---")
        print(spec)
        print("DATA FILES:", [(d["name"], list(d["json"].keys()) if isinstance(d.get("json"), dict) else type(d.get("json")).__name__) for d in data])
        for d in data:
            j = d.get("json")
            if isinstance(j, dict):
                summary = {k: (f"list[{len(v)}]" if isinstance(v, list) else (f"dict[{len(v)}]" if isinstance(v, dict) else v)) for k, v in j.items()}
                print(f"  {d['name']}: {summary}")
            else:
                print(f"  {d['name']}: {str(j)[:200]}")

def load_answers():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH, "r") as f:
            return json.load(f)
    return {}

def submit_answer(seq_num, ans_str):
    arch = load_archive()
    raw_next = decrypt_record(arch, seq_num + 1, ans_str)
    answers = load_answers()
    answers[str(seq_num)] = ans_str
    with open(STATE_PATH, "w") as f:
        json.dump(answers, f, indent=2)
    print(f"[VERIFIED] Record {seq_num} answer unlocked Record {seq_num + 1} ({len(raw_next)} bytes)!")
    puzzles = save_record(seq_num + 1, raw_next)
    if puzzles is not None:
        print_record_summary(seq_num + 1, puzzles)
    return puzzles

if __name__ == "__main__":
    arch = load_archive()
    raw1 = decrypt_record(arch, 1, arch["dispatch"])
    puzzles1 = save_record(1, raw1)
    print_record_summary(1, puzzles1)
