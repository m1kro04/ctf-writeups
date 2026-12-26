import os
import json, hashlib, hmac, struct, zlib, base64

SCRATCH = os.path.dirname(os.path.abspath(__file__))
SRC_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Firefly_Infected_Trials.json")

with open(SRC_PATH) as f:
    DATA = json.load(f)

SEALED = {s["number"]: s for s in DATA["sealed_experiments"]}

def canonical_json(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True, sort_keys=True)

def decrypt_exp(num, prev_result, sort_keys=False):
    s = json.dumps(prev_result, separators=(",", ":"), ensure_ascii=True, sort_keys=sort_keys)
    key = hashlib.sha256(s.encode("utf-8")).digest()
    entry = SEALED[num]
    nonce = bytes.fromhex(entry["nonce"])
    ct = bytes.fromhex(entry["ciphertext"])
    ks = bytearray()
    ctr = 0
    while len(ks) < len(ct):
        ks.extend(hashlib.sha3_256(key + nonce + struct.pack("!I", ctr)).digest())
        ctr += 1
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    if hashlib.sha256(pt).hexdigest() != entry["digest"]:
        # Also try opposite sort_keys if dict
        s2 = json.dumps(prev_result, separators=(",", ":"), ensure_ascii=True, sort_keys=(not sort_keys))
        if s2 != s:
            key2 = hashlib.sha256(s2.encode("utf-8")).digest()
            ks2 = bytearray()
            ctr = 0
            while len(ks2) < len(ct):
                ks2.extend(hashlib.sha3_256(key2 + nonce + struct.pack("!I", ctr)).digest())
                ctr += 1
            pt2 = bytes(a ^ b for a, b in zip(ct, ks2))
            if hashlib.sha256(pt2).hexdigest() == entry["digest"]:
                pt = pt2
            else:
                raise ValueError(f"Digest mismatch for exp {num}")
        else:
            raise ValueError(f"Digest mismatch for exp {num}")
    text = pt.decode("utf-8")
    with open(f"{SCRATCH}/ff_{num}.txt", "w") as f:
        f.write(text)
    return text

def show_exp(num, text):
    print(f"\n=== EXP {num} ===")
    try:
        obj = json.loads(text)
        print(f"id={obj.get('id')} record={obj.get('record')}")
        print("spec:", obj.get("specification"))
        d = obj.get("data", {})
        if isinstance(d, dict):
            print("data keys:", list(d.keys()))
            for k, v in d.items():
                if isinstance(v, list):
                    print(f"  {k}: list len={len(v)}, sample={str(v[:3])[:220]}")
                elif isinstance(v, dict):
                    print(f"  {k}: dict len={len(v)}, sample={str(list(v.items())[:3])[:220]}")
                elif isinstance(v, str) and len(v) > 200:
                    print(f"  {k}: str len={len(v)}, sample={v[:120]!r}")
                else:
                    print(f"  {k}: {v!r}")
        else:
            print("data:", str(d)[:300])
    except Exception:
        print("RAW:", text)
