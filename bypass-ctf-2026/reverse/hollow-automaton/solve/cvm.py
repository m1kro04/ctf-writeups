import struct, zlib, hashlib, json, os, sys

CVM_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Hollow_Automaton.cvm")
SCRATCH = os.path.dirname(os.path.abspath(__file__))
ANS_FILE = os.path.join(SCRATCH, "answers.json")
STAGES_DIR = os.path.join(SCRATCH, "stages")
os.makedirs(STAGES_DIR, exist_ok=True)

def load_arcv():
    data = open(CVM_PATH, "rb").read()
    pos = 4
    chunks = {}
    while pos < len(data):
        tag = data[pos:pos+4]
        length = struct.unpack(">I", data[pos+4:pos+8])[0]
        chunks[tag] = data[pos+8:pos+8+length]
        pos += 8 + length
    arcv = chunks[b"ARCV"]
    items = []
    p = 0
    while p < len(arcv):
        l = struct.unpack(">I", arcv[p:p+4])[0]
        items.append(arcv[p+4:p+4+l])
        p += 4 + l
    return items

ITEMS = load_arcv()

def load_answers():
    if os.path.exists(ANS_FILE):
        return json.load(open(ANS_FILE))
    ans = {"0": "DISPATCH-152035707A662EA746BBDF89044EC6E2688DB81D7845FC40"}
    json.dump(ans, open(ANS_FILE, "w"), indent=2)
    return ans

def save_answers(ans):
    json.dump(ans, open(ANS_FILE, "w"), indent=2)

def decrypt_raw(seq, prev_utf8):
    ct = ITEMS[seq - 1]
    ks = hashlib.shake_256(b"HA" + struct.pack(">I", seq) + prev_utf8.encode("utf-8")).digest(len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt)

def parse_cvm4(raw):
    if raw[:4] != b"CVM4":
        return None
    p = 4
    records = []
    cur_spec = None
    while p < len(raw):
        tag = raw[p:p+4]
        l = struct.unpack(">I", raw[p+4:p+8])[0]
        val = raw[p+8:p+8+l]
        p += 8 + l
        if tag == b"SPEC":
            cur_spec = val.decode("utf-8")
        elif tag == b"DATA":
            records.append((cur_spec, json.loads(val.decode("utf-8"))))
            cur_spec = None
        else:
            raise ValueError(f"Unknown tag {tag}")
    return records

def dump_stage(seq, raw):
    sdir = os.path.join(STAGES_DIR, f"stage_{seq:02d}")
    os.makedirs(sdir, exist_ok=True)
    open(os.path.join(sdir, "raw.bin"), "wb").write(raw)
    if raw[:4] != b"CVM4":
        print(f"=== STAGE {seq} TERMINAL (non-CVM4) ===")
        print(raw.decode("utf-8", errors="replace"))
        return None
    recs = parse_cvm4(raw)
    print(f"=== STAGE {seq} ({len(recs)} records) ===")
    for i, (spec, data) in enumerate(recs):
        open(os.path.join(sdir, f"rec_{i}_spec.txt"), "w").write(spec)
        open(os.path.join(sdir, f"rec_{i}_data.json"), "w").write(json.dumps(data, indent=2))
        print(f"\n--- Record {i} ---")
        print(spec)
        print("Files:", f"count={len(data)}", [(d.get("name"), list(d.keys())) for d in data[:8]])
        for d in data[:8]:
            if "json" in d and isinstance(d["json"], dict):
                print(f"  {d['name']} keys:", list(d["json"].keys()))
            elif "text" in d:
                print(f"  {d['name']} text len={len(d['text'])} head={d['text'][:120]!r}")
            elif "base64" in d:
                print(f"  {d['name']} base64 len={len(d['base64'])}")
    return recs

def submit(stage_num, answers_list):
    prev = "\n".join(answers_list) if isinstance(answers_list, (list, tuple)) else answers_list
    next_seq = stage_num + 1
    try:
        raw = decrypt_raw(next_seq, prev)
    except Exception as e:
        print(f"FAILED to decrypt stage {next_seq} from stage {stage_num} answer: {e}")
        return False
    ans = load_answers()
    ans[str(stage_num)] = prev
    save_answers(ans)
    print(f"SUCCESS! Stage {stage_num} verified -> unlocked Stage {next_seq}!")
    dump_stage(next_seq, raw)
    return True

def get_stage(seq):
    sdir = os.path.join(STAGES_DIR, f"stage_{seq:02d}")
    raw_path = os.path.join(sdir, "raw.bin")
    if os.path.exists(raw_path):
        raw = open(raw_path, "rb").read()
    else:
        ans = load_answers()
        raw = decrypt_raw(seq, ans[str(seq - 1)])
        dump_stage(seq, raw)
    return parse_cvm4(raw)

if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1].isdigit():
        seq = int(sys.argv[1])
        ans = load_answers()
        raw = decrypt_raw(seq, ans[str(seq - 1)])
        dump_stage(seq, raw)
