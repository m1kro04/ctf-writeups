import hashlib
import json
import os
import struct
import zlib
import numpy as np

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nocturne")
WAV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Nocturne_Relay.wav")
CTS_PATH = f"{BASE}/cts.npz"
CACHE_PATH = f"{BASE}/answers.json"

def load_cts():
    if os.path.exists(CTS_PATH):
        z = np.load(CTS_PATH)
        return [z[f"c{i}"].tobytes() for i in range(61)]
    data = open(WAV, "rb").read()
    pos = 12
    chunks = {}
    while pos + 8 <= len(data):
        cid = data[pos:pos+4]
        clen = struct.unpack("<I", data[pos+4:pos+8])[0]
        chunks[cid] = data[pos+8:pos+8+clen]
        pos += 8 + clen + (clen & 1)
    narc = np.frombuffer(chunks[b"nARC"], dtype="<u2")
    nibbles = (narc & 0xF).astype(np.uint8)
    raw_b = ((nibbles[0::2] << 4) | nibbles[1::2]).tobytes()
    p = 0; cts = []
    while p + 4 <= len(raw_b):
        L = struct.unpack("<I", raw_b[p:p+4])[0]
        cts.append(raw_b[p+4:p+4+L])
        p += 4 + L
    np.savez(CTS_PATH, **{f"c{i}": np.frombuffer(ct, dtype=np.uint8) for i, ct in enumerate(cts)})
    return cts

CTS = load_cts()

def decrypt_stage(seq, prev_str):
    ct = CTS[seq - 1]
    ks = hashlib.shake_256(b"NR" + struct.pack(">I", seq) + prev_str.encode("utf-8")).digest(len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    inf = zlib.decompress(pt)
    if seq == 61 or not inf.startswith(b"NRC4"):
        return inf
    q = 4; recs = []
    while q + 4 <= len(inf):
        rl = struct.unpack("<I", inf[q:q+4])[0]
        recs.append(json.loads(inf[q+4:q+4+rl].decode("utf-8")))
        q += 4 + rl
    return recs

def inspect_record(r, idx=0):
    print(f"\n=== Record {idx}: {r['record']} ===")
    print("Spec:", r["specification"])
    for ob in r["observations"][:6]:
        keys = [k for k in ob.keys() if k != "name"]
        print(f"  Obs: {ob['name']} (fields={keys})")
        if "json" in ob:
            obj = ob["json"]
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, list):
                        print(f"    {k}: list len={len(v)} sample={repr(v[:2])[:220]}")
                    elif isinstance(v, dict):
                        print(f"    {k}: dict len={len(v)} sample={repr(list(v.items())[:3])[:220]}")
                    else:
                        print(f"    {k}: {repr(v)[:220]}")
            else:
                print(f"    json: {repr(obj)[:300]}")
        for k in keys:
            if k != "json":
                print(f"    {k}: len={len(ob[k])} preview={repr(ob[k])[:240]}")
    if len(r["observations"]) > 6:
        print(f"  ... ({len(r['observations']) - 6} more observations)")

from solvers import SOLVERS

def main():
    dispatch = open(f"{BASE}/dispatch.txt", "r").read()
    cache = json.load(open(CACHE_PATH)) if os.path.exists(CACHE_PATH) else {}
    prev = dispatch
    for seq in range(1, 62):
        stage_data = decrypt_stage(seq, prev)
        if isinstance(stage_data, bytes):
            print(f"\n*** STAGE {seq} TERMINAL PAYLOAD ***")
            print(stage_data.decode("utf-8", errors="replace"))
            return
        print(f"\n--- Stage {seq}: {len(stage_data)} records: {[r['record'] for r in stage_data]} ---")
        if str(seq) in cache:
            prev = cache[str(seq)]
            continue
        ans_list = []
        missing = False
        for ri, rec in enumerate(stage_data):
            name = rec["record"]
            if name in SOLVERS:
                ans = SOLVERS[name](rec)
                print(f"  Solved [{name}] -> {ans[:80]!r}{'...' if len(ans)>80 else ''}")
                ans_list.append(ans)
            else:
                inspect_record(rec, ri)
                missing = True
        if missing:
            # Save current stage JSON for easy inspection
            json.dump(stage_data, open(f"{BASE}/stage_{seq}.json", "w"), indent=2)
            print(f"\nStopped at Stage {seq}. Saved to {BASE}/stage_{seq}.json")
            return
        prev = "\n".join(ans_list)
        # Verify by decrypting next stage!
        try:
            decrypt_stage(seq + 1, prev)
        except Exception as e:
            print(f"ERROR: Stage {seq} answers failed to unlock Stage {seq+1}: {e}")
            for ri, (rec, a) in enumerate(zip(stage_data, ans_list)):
                print(f"  Record {ri} ({rec['record']}): {a!r}")
            json.dump(stage_data, open(f"{BASE}/stage_{seq}.json", "w"), indent=2)
            return
        cache[str(seq)] = prev
        json.dump(cache, open(CACHE_PATH, "w"), indent=2)
        print(f"  Stage {seq} VERIFIED & CACHED!")

if __name__ == "__main__":
    main()
