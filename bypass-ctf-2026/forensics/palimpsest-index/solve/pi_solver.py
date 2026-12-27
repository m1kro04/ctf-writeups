import sys, os, struct, hashlib, zlib, json, base64
from collections import defaultdict, Counter

SCRATCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH)
import dah_solver as ds

IMG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Palimpsest_Index.img")
CACHE_PATH = os.path.join(SCRATCH, 'pi_cache.json')
DOMAIN = b'PI'
DISPATCH = 'DISPATCH-DA1A39E06F54B507FA8DF85514F6775DDE6CC6230B467659'

def load_entries():
    with open(IMG_PATH, 'rb') as f:
        raw = f.read()
    N = len(raw) // 512
    plx_parts = defaultdict(dict)
    plx_totals = {}
    for i in range(N):
        s = raw[i*512:(i+1)*512]
        if s[:4] == b'PLX4':
            seq, part, parts, sz = struct.unpack('>HHHH', s[4:12])
            if 12 + sz + 4 <= 512 and (zlib.crc32(s[:12+sz]) & 0xffffffff) == struct.unpack('>I', s[12+sz:16+sz])[0]:
                plx_parts[seq][part] = s[12:12+sz]
                plx_totals[seq] = parts
    max_seq = max(plx_parts.keys())
    return [b''.join(plx_parts[seq][p] for p in range(plx_totals[seq])) for seq in range(1, max_seq + 1)]

def decrypt_raw(entries, seq, prev_str):
    ct = entries[seq - 1]
    seed = DOMAIN + struct.pack('>I', seq) + prev_str.encode('utf-8')
    ks = hashlib.shake_256(seed).digest(len(ct))
    pt_comp = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt_comp)

def parse_plr4(pt):
    assert pt[:4] == b'PLR4', f"Bad magic: {pt[:16]}"
    p = 4; recs = []
    while p < len(pt):
        hlen, fcnt = struct.unpack('>II', pt[p:p+8]); p += 8
        hdr = json.loads(pt[p:p+hlen].decode('utf-8')); p += hlen
        obs = []
        for _ in range(fcnt):
            nlen, fsz = struct.unpack('>HI', pt[p:p+6]); p += 6
            fname = pt[p:p+nlen].decode('utf-8'); p += nlen
            fbytes = pt[p:p+fsz]; p += fsz
            if fname.endswith('.json'):
                obs.append({'name': fname, 'json': json.loads(fbytes.decode('utf-8'))})
            else:
                obs.append({'name': fname, 'base64': base64.b64encode(fbytes).decode('ascii')})
        hdr['observations'] = obs
        recs.append(hdr)
    assert p == len(pt)
    return recs

def main():
    entries = load_entries()
    cache = json.load(open(CACHE_PATH)) if os.path.exists(CACHE_PATH) else {}
    prev = DISPATCH
    for seq in range(1, len(entries) + 1):
        pt = decrypt_raw(entries, seq, prev)
        if seq == len(entries):
            print(f"\n========== TERMINAL ENTRY {seq} ==========")
            print(pt.decode('utf-8'))
            return
        recs = parse_plr4(pt)
        if str(seq) in cache:
            prev = cache[str(seq)]
            print(f"[Level {seq:2d}/{len(entries)-1}] CACHED ({[r['record'] for r in recs]})")
            continue
        missing = [r for r in recs if r['record'] not in ds.SOLVERS]
        if missing:
            out_p = os.path.join(SCRATCH, f'pi_level_{seq:02d}.json')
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
                        elif 'base64' in o: extra = f" b64(len={len(o['base64'])})"
                        print(f"      - {o['name']}{extra}")
            return
        answers = []
        for r in recs:
            try:
                answers.append(ds.SOLVERS[r['record']](r))
            except Exception as ex:
                out_p = os.path.join(SCRATCH, f'pi_level_{seq:02d}_err.json')
                with open(out_p, 'w') as f: json.dump(recs, f, indent=2)
                print(f"ERROR on Level {seq} {r['record']}: {ex} (saved {out_p})")
                raise
        prev = "\n".join(answers)
        decrypt_raw(entries, seq + 1, prev)
        cache[str(seq)] = prev
        with open(CACHE_PATH, 'w') as f: json.dump(cache, f, indent=2)
        print(f"[Level {seq:2d}/{len(entries)-1}] SOLVED & VERIFIED ({[r['record'] for r in recs]})")

if __name__ == '__main__':
    main()
