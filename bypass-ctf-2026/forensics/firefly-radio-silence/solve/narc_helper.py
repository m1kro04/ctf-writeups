import struct, hashlib, zlib, json, os
import numpy as np

INNER_WAV = '/home/mikro/.gemini/antigravity/brain/310e8aa9-2215-4e8a-8744-ff0fbd21eb83/scratch/Firefly_Radio_Silence_inner.wav'
SCRATCH = '/home/mikro/.gemini/antigravity/brain/310e8aa9-2215-4e8a-8744-ff0fbd21eb83/scratch'
DISPATCH = "DISPATCH-6BF8878E29E77858F898C3F0A5BF922B5544684FA871AB5C"

def load_entries():
    with open(INNER_WAV, 'rb') as f:
        raw = f.read()
    pos = 12
    chunks = {}
    while pos + 8 <= len(raw):
        cid = raw[pos:pos+4].decode('ascii')
        csz = struct.unpack('<I', raw[pos+4:pos+8])[0]
        chunks[cid] = raw[pos+8:pos+8+csz]
        pos += 8 + csz + (csz % 2)
    u16s = np.frombuffer(chunks['nARC'], dtype='<u2')
    low = u16s & 0xF
    stream = ((low[0::2] << 4) | low[1::2]).astype(np.uint8).tobytes()
    entries = []
    p = 0
    while p + 4 <= len(stream):
        L = struct.unpack('<I', stream[p:p+4])[0]
        entries.append(stream[p+4:p+4+L])
        p += 4 + L
    return entries

ENTRIES = load_entries()

def decrypt_raw(seq, prev_str):
    ct = ENTRIES[seq - 1]
    seed = b'QB' + struct.pack('>I', seq) + prev_str.encode('utf-8')
    ks = hashlib.shake_256(seed).digest(len(ct))
    pt_comp = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt_comp)

def parse_records(pt):
    assert pt[:4] == b'NRC4', f"Bad magic: {pt[:16]}"
    p = 4
    recs = []
    while p + 4 <= len(pt):
        L = struct.unpack('<I', pt[p:p+4])[0]
        recs.append(json.loads(pt[p+4:p+4+L].decode('utf-8')))
        p += 4 + L
    assert p == len(pt)
    return recs

def save_level(seq, prev_str):
    pt = decrypt_raw(seq, prev_str)
    if seq == len(ENTRIES):
        print(f"=== TERMINAL ENTRY {seq} ===")
        print(pt.decode('utf-8'))
        return pt
    recs = parse_records(pt)
    out_path = os.path.join(SCRATCH, f'level_{seq:02d}.json')
    with open(out_path, 'w') as f:
        json.dump(recs, f, indent=2)
    print(f"Level {seq} decrypted OK -> {len(recs)} records saved to {out_path}")
    for i, r in enumerate(recs):
        print(f"  Record {i}: {r.get('record')}")
        print(f"    Spec: {r.get('specification')}")
        obs = r.get('observations', [])
        if len(obs) > 12:
            print(f"    Obs: {len(obs)} items; first 3: {[o.get('name') for o in obs[:3]]}, last: {obs[-1].get('name')}")
            for o in obs[:3]:
                keys = list(o.keys())
                extra = f" json_keys={list(o['json'].keys())}" if 'json' in o and isinstance(o['json'], dict) else ''
                print(f"      {o.get('name')} keys={keys}{extra}")
        else:
            for o in obs:
                keys = list(o.keys())
                extra = ''
                if 'json' in o and isinstance(o['json'], dict):
                    extra = f" json_keys={list(o['json'].keys())}"
                elif 'text' in o:
                    extra = f" text_len={len(o['text'])}"
                elif 'base64' in o:
                    extra = f" b64_len={len(o['base64'])}"
                print(f"    Obs: {o.get('name')} keys={keys}{extra}")
    return recs
