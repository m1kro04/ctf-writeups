import json, base64, hashlib, hmac, struct, zlib

SCRATCH = "/home/mikro/.gemini/antigravity/brain/1cc03375-1554-422c-ba7e-6de36e9f19da/scratch"

def load_notes():
    with open(f"{SCRATCH}/notes.json") as f:
        return json.load(f)

def decrypt_page(n, prev_answer):
    notes = load_notes()
    salt = bytes.fromhex(notes["salt"])
    key = hashlib.sha256(prev_answer.encode("utf-8") + salt).digest()
    page = notes["pages"][n - 1]
    assert page["number"] == n
    ct = base64.b64decode(page["body"])
    ks = bytearray()
    ctr = 0
    while len(ks) < len(ct):
        ks.extend(hmac.new(key, struct.pack("!HI", n, ctr), hashlib.sha256).digest())
        ctr += 1
    pt_comp = bytes(a ^ b for a, b in zip(ct, ks))
    pt = zlib.decompress(pt_comp)
    assert hashlib.sha256(pt).hexdigest() == page["sha256"], f"Page {n} SHA256 mismatch!"
    text = pt.decode("utf-8")
    with open(f"{SCRATCH}/page_{n}.txt", "w") as f:
        f.write(text)
    return text
