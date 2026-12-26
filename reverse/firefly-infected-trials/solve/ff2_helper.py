import json, hashlib, struct, zlib

SCRATCH = "/home/mikro/.gemini/antigravity/brain/1cc03375-1554-422c-ba7e-6de36e9f19da/scratch"
with open(f"{SCRATCH}/ff_archive.json") as f:
    ARCH = json.load(f)

CFG = ARCH["configuration"]
DOMAIN = CFG["domain"].encode("ascii")

def decrypt_rec(seq, prev_str):
    ct = bytes.fromhex(ARCH["archive"][seq - 1])
    ks = hashlib.shake_256(DOMAIN + struct.pack("!I", seq) + prev_str.encode("utf-8")).digest(len(ct))
    pt_comp = bytes(a ^ b for a, b in zip(ct, ks))
    pt = zlib.decompress(pt_comp).decode("utf-8")
    with open(f"{SCRATCH}/ff2_{seq}.txt", "w") as f:
        f.write(pt)
    return pt

def show_rec(seq, text):
    print(f"\n========== SECOND SET REC {seq} ==========")
    try:
        obj = json.loads(text)
    except Exception:
        print("RAW:", text)
        return
    if "cases" not in obj:
        print("OBJ:", str(obj)[:500])
        return
    print(f"batch={obj.get('batch')}, cases={len(obj['cases'])}")
    for i, c in enumerate(obj["cases"]):
        print(f"\n--- CASE {i}: {c['record']} ---")
        print("SPEC:", c["specification"])
        for o in c["observations"]:
            print(f"  obs file: {o['name']} (keys={list(o.keys())})")
            if "json" in o:
                j = o["json"]
                if isinstance(j, dict):
                    for k, v in j.items():
                        if isinstance(v, list):
                            print(f"    {k}: list len={len(v)}, sample={str(v[:2])[:220]}")
                        elif isinstance(v, dict):
                            print(f"    {k}: dict len={len(v)}, sample={str(list(v.items())[:3])[:220]}")
                        elif isinstance(v, str) and len(v) > 200:
                            print(f"    {k}: str len={len(v)}, sample={v[:120]!r}")
                        else:
                            print(f"    {k}: {v!r}")
                elif isinstance(j, list):
                    print(f"    list len={len(j)}, sample={str(j[:2])[:220]}")
            elif "base64" in o:
                print(f"    base64 len={len(o['base64'])}")
            elif "text" in o:
                print(f"    text len={len(o['text'])}, sample={o['text'][:160]!r}")
