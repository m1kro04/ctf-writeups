import json, hashlib, hmac, struct, base64, zlib

SCRATCH = "/home/mikro/.gemini/antigravity/brain/1cc03375-1554-422c-ba7e-6de36e9f19da/scratch"
with open(f"{SCRATCH}/vac_notes.json") as f:
    NB = json.load(f)

def decrypt_vac(n, prev_ans):
    salt = bytes.fromhex(NB["salt"])
    key = hashlib.sha256(prev_ans.encode("utf-8") + salt).digest()
    page = NB["pages"][n - 1]
    assert page["number"] == n
    ct = base64.b64decode(page["body"])
    ks = bytearray()
    ctr = 0
    while len(ks) < len(ct):
        ks.extend(hmac.new(key, struct.pack("!HI", n, ctr), hashlib.sha256).digest())
        ctr += 1
    pt = zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks)))
    assert hashlib.sha256(pt).hexdigest() == page["sha256"], f"Page {n} sha mismatch"
    text = pt.decode("utf-8")
    with open(f"{SCRATCH}/vac_{n}.txt", "w") as f:
        f.write(text)
    return text

def show_vac(n, text):
    print(f"\n========== VAC PAGE {n} ==========")
    try:
        obj = json.loads(text)
    except Exception:
        print("RAW:", text)
        return
    print("DESC:", obj.get("description"))
    for e in obj.get("evidence", []):
        print(f"  ev: {e['name']} (keys={list(e.keys())})")
        if "json" in e:
            j = e["json"]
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
            else:
                print(f"    json: {str(j)[:220]}")
        elif "base64" in e:
            print(f"    base64 len={len(e['base64'])}")
