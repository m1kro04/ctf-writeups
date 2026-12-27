import sys, os, struct, hashlib, zlib, json, base64
import numpy as np

SCRATCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH)
import dah_solver as ds

INNER_WAV = os.path.join(SCRATCH, 'Seattle_Subway_Echo_inner.wav')
CACHE_PATH = os.path.join(SCRATCH, 'sse_cache.json')
DOMAIN = b'EC'

def load_sse():
    with open(INNER_WAV, 'rb') as f:
        raw = f.read()
    pos = 12; chunks = {}
    while pos + 8 <= len(raw):
        cid = raw[pos:pos+4].decode('ascii')
        csz = struct.unpack('<I', raw[pos+4:pos+8])[0]
        chunks[cid] = raw[pos+8:pos+8+csz]
        pos += 8 + csz + (csz % 2)
    cfg = json.loads(chunks['ecOR'].decode('utf-8'))
    # Decode audio dispatch
    pcm = np.frombuffer(chunks['data'], dtype='<i2').astype(np.float64)
    B = cfg['block_samples']
    nblk = len(pcm) // B
    alpha = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'
    def get_pair(seg):
        spec = np.abs(np.fft.rfft(seg))
        lo = 12 + int(np.argmax(spec[12:20]))
        hi = 32 + int(np.argmax(spec[32:40]))
        return (lo, hi)
    p2c = {}
    for i in range(32):
        p2c[get_pair(pcm[i*B:(i+1)*B])] = alpha[i]
    assert len(p2c) == 32
    b32_str = ''.join(p2c[get_pair(pcm[i*B:(i+1)*B])] for i in range(32, nblk))
    pad = (-len(b32_str)) % 8
    disp_bytes = base64.b32decode(b32_str + '=' * pad)
    assert (zlib.crc32(disp_bytes) & 0xffffffff) == cfg['dispatch_crc'], (zlib.crc32(disp_bytes)&0xffffffff, cfg['dispatch_crc'], disp_bytes)
    dispatch = disp_bytes.decode('utf-8')
    print("Recovered dispatch:", dispatch)
    # Parse ecAR u32be length-prefixed ciphertexts
    ecar = chunks['ecAR']; entries = []; p = 0
    while p + 4 <= len(ecar):
        L = struct.unpack('>I', ecar[p:p+4])[0]
        entries.append(ecar[p+4:p+4+L])
        p += 4 + L
    assert p == len(ecar) and len(entries) == cfg['count']
    return dispatch, entries

def decrypt_raw(entries, seq, prev_str):
    ct = entries[seq - 1]
    seed = DOMAIN + struct.pack('>I', seq) + prev_str.encode('utf-8')
    ks = hashlib.shake_256(seed).digest(len(ct))
    pt_comp = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt_comp)

def parse_records(pt):
    assert pt[:4] == b'LNP3', f"Bad magic: {pt[:16]}"
    p = 4; recs = []
    while p + 4 <= len(pt):
        L = struct.unpack('<I', pt[p:p+4])[0]
        recs.append(json.loads(pt[p+4:p+4+L].decode('utf-8')))
        p += 4 + L
    assert p == len(pt)
    return recs

def main():
    dispatch, entries = load_sse()
    cache = json.load(open(CACHE_PATH)) if os.path.exists(CACHE_PATH) else {}
    prev = dispatch
    for seq in range(1, len(entries) + 1):
        pt = decrypt_raw(entries, seq, prev)
        if seq == len(entries):
            print(f"\n========== TERMINAL ENTRY {seq} ==========")
            print(pt.decode('utf-8'))
            return
        recs = parse_records(pt)
        if str(seq) in cache:
            prev = cache[str(seq)]
            print(f"[Level {seq:2d}/{len(entries)-1}] CACHED ({[r['record'] for r in recs]})")
            continue
        missing = [r for r in recs if r['record'] not in ds.SOLVERS]
        if missing:
            out_p = os.path.join(SCRATCH, f'sse_level_{seq:02d}.json')
            with open(out_p, 'w') as f: json.dump(recs, f, indent=2)
            print(f"\n[Level {seq:2d}/{len(entries)-1}] PAUSED — Unknown record(s)! Saved to {out_p}")
            for i, r in enumerate(recs):
                tag = "KNOWN" if r['record'] in ds.SOLVERS else "NEW  "
                print(f"  [{tag}] Record {i}: {r['record']}")
                if r['record'] not in ds.SOLVERS:
                    print(f"    Spec: {r['specification']}")
                    obs = r['observations']
                    print(f"    Obs count: {len(obs)}")
                    for o in obs[:5]:
                        extra = ''
                        if 'json' in o and isinstance(o['json'], dict):
                            extra = f" json_keys={list(o['json'].keys())}"
                            prev_d = {k: (v[:3] if isinstance(v, list) else (v[:40] if isinstance(v, str) else v)) for k, v in o['json'].items()}
                            extra += f"\n      preview={str(prev_d)[:300]}"
                        elif 'json' in o and isinstance(o['json'], list):
                            extra = f" json_list(len={len(o['json'])}) first={str(o['json'][:2])[:200]}"
                        elif 'text' in o: extra = f" text(len={len(o['text'])})={o['text'][:150]!r}"
                        elif 'base64' in o: extra = f" b64(len={len(o['base64'])})"
                        print(f"      - {o['name']}{extra}")
            return
        answers = [ds.SOLVERS[r['record']](r) for r in recs]
        prev = "\n".join(answers)
        decrypt_raw(entries, seq + 1, prev)
        cache[str(seq)] = prev
        with open(CACHE_PATH, 'w') as f: json.dump(cache, f, indent=2)
        print(f"[Level {seq:2d}/{len(entries)-1}] SOLVED & VERIFIED ({[r['record'] for r in recs]})")

if __name__ == '__main__':
    main()
