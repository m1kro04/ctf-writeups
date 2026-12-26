import json, os, struct, zlib, hashlib, pickle

SCRATCH = os.path.dirname(os.path.abspath(__file__))
VCD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Feral_Circuit.vcd")
CACHE_PATH = os.path.join(SCRATCH, "vcd_cache.pkl")
STATE_PATH = os.path.join(SCRATCH, "state.json")

def load_vcd_cache():
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, "rb") as f:
            return pickle.load(f)
    state = {'A': 0, 'B': 0, 'C': 0, 'D': 0, 'E': 0}
    prev_A = 0
    mode0, mode1, mode2 = [], [], []
    control = None
    in_defs = True
    with open(VCD_PATH, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if in_defs:
                if line.startswith('$comment CONTROL '):
                    j = line[len('$comment CONTROL '):]
                    if j.endswith('$end'):
                        j = j[:-4].strip()
                    control = json.loads(j)
                elif line == '$enddefinitions $end':
                    in_defs = False
                continue
            if line.startswith('#'):
                continue
            if line[0] in '01':
                val = int(line[0])
                sym = line[1:]
                if sym == 'A':
                    if prev_A == 0 and val == 1:
                        m = state['B']
                        if m == 0:
                            mode0.append((state['C'], state['D']))
                        elif m == 1:
                            mode1.append(state['D'])
                        elif m == 2:
                            mode2.append(state['E'])
                    prev_A = val
                state[sym] = val
            elif line[0] == 'b':
                bits, sym = line[1:].split()
                state[sym] = int(bits, 2)
    mapping = {}
    for pb in range(8):
        best = None
        for lb in range(8):
            for pol in (0, 1):
                mismatches = sum(1 for ref, bus in mode0 if ((bus >> pb) & 1) != (((ref >> lb) & 1) ^ pol))
                if best is None or mismatches < best[0]:
                    best = (mismatches, lb, pol)
        mapping[pb] = best
    def decode_bus(bus_byte):
        ref = 0
        for pb, (_, lb, pol) in mapping.items():
            bit = ((bus_byte >> pb) & 1) ^ pol
            ref |= (bit << lb)
        return ref
    dispatch = bytes(decode_bus(b) for b in mode1).decode('utf-8')
    assert (zlib.crc32(dispatch.encode('utf-8')) & 0xffffffff) == control['anchor_crc32']
    archive_raw = b''.join(w.to_bytes(32, 'big') for w in mode2)[:control['archive_bytes']]
    records = []
    pos = 0
    while pos < len(archive_raw):
        ln = struct.unpack('>I', archive_raw[pos:pos+4])[0]
        pos += 4
        records.append(archive_raw[pos:pos+ln])
        pos += ln
    data = {"control": control, "dispatch": dispatch, "records": records}
    with open(CACHE_PATH, "wb") as f:
        pickle.dump(data, f)
    return data

def decrypt_record(cache, seq, prev_utf8):
    ct = cache["records"][seq - 1]
    domain = cache["control"]["domain"]
    seed = domain.encode('ascii') + struct.pack('>I', seq) + prev_utf8.encode('utf-8')
    ks = hashlib.shake_256(seed).digest(len(ct))
    pt_z = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt_z)

def parse_fwr3(blob):
    assert blob[:4] == b'FWR3', f"Not FWR3: {blob[:32]}"
    pos = 4
    tasks = []
    cur_spec = None
    while pos < len(blob):
        tag = blob[pos:pos+4].decode('ascii')
        ln = struct.unpack('>I', blob[pos+4:pos+8])[0]
        data = blob[pos+8:pos+8+ln]
        pos += 8 + ln
        if tag == 'SPEC':
            cur_spec = data.decode('utf-8')
        elif tag == 'DATA':
            parsed = json.loads(data.decode('utf-8'))
            title = cur_spec.splitlines()[0].strip()
            tasks.append({"title": title, "spec": cur_spec, "data": parsed})
            cur_spec = None
        else:
            raise ValueError(f"Unknown tag {tag}")
    return tasks

def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH, "r") as f:
            return json.load(f)
    return {"answers": {}} # str(seq) -> canonical_previous_string (answers joined by \n)

def save_state(st):
    with open(STATE_PATH, "w") as f:
        json.dump(st, f, indent=2)

def get_prev(cache, st, seq):
    if seq == 1:
        return cache["dispatch"]
    return st["answers"][str(seq - 1)]

if __name__ == "__main__":
    cache = load_vcd_cache()
    st = load_state()
    blob = decrypt_record(cache, 1, get_prev(cache, st, 1))
    tasks = parse_fwr3(blob)
    for i, t in enumerate(tasks):
        print(f"=== Task {i}: {t['title']} ===")
        print(t['spec'])
        for fobj in t['data']:
            print("File:", fobj['name'], "keys:", list(fobj.keys()))
            if 'json' in fobj and isinstance(fobj['json'], dict):
                for k, v in fobj['json'].items():
                    s = json.dumps(v)
                    print(f"  {k}: {s[:180]}{'...' if len(s)>180 else ''}")
            else:
                s = json.dumps(fobj)
                print(f"  raw: {s[:200]}")
