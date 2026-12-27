import os
import base64
import hashlib
import json

base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "palimpsest")
M = json.load(open(f"{base}/machine.json"))
FIN = json.load(open(f"{base}/final.json"))
FLG = json.load(open(f"{base}/flag.enc"))

wiring = M["wiring"]
wiring_inv = M["wiring_inverse"]
path = M["letter_path"]
engage = [set(e) for e in M["engage"]]
parent = M["linkage"]["parent"]
children = {int(k): v for k, v in M["linkage"]["children"].items()}

def enc(ch, win):
    x = ord(ch) - 65
    for w in path:
        x = (wiring[w][(x + win[w]) % 26] - win[w]) % 26
    return chr(x + 65)

def dec(ch, win):
    x = ord(ch) - 65
    for w in reversed(path):
        x = (wiring_inv[w][(x + win[w]) % 26] - win[w]) % 26
    return chr(x + 65)

def step_machine(win, dirs, head, pt_ch):
    w = list(win)
    d = list(dirs)
    p = ord(pt_ch) - 65
    cur = (w[head] + p) % 10
    prev = None
    vis = set()
    while cur is not None and cur not in vis:
        vis.add(cur)
        w[cur] = (w[cur] + d[cur]) % 26
        if prev is not None and w[cur] < w[prev]:
            d[cur] = -d[cur]
        if w[cur] in engage[cur]:
            nxt = parent[cur] if parent[cur] >= 0 else None
        else:
            ch = children[cur]
            if not ch:
                nxt = None
            elif len(ch) == 1:
                nxt = ch[0]
            else:
                nxt = ch[0] if d[cur] == 1 else ch[1]
        prev = cur
        cur = nxt
    return w, d, prev

# Decrypt final.json
w = list(FIN["start_windows"])
d = [1] * 10
head = 7
pt_chars = []
for ct_ch in FIN["ciphertext"]:
    pt_ch = dec(ct_ch, w)
    assert enc(pt_ch, w) == ct_ch
    pt_chars.append(pt_ch)
    w, d, head = step_machine(w, d, head, pt_ch)

final_pt = "".join(pt_chars)
final_end_win = ",".join(map(str, w))
print("FINAL_PLAINTEXT:", final_pt)
print("FINAL_END_WINDOWS:", final_end_win)

key_material = f"PALIMPSEST-v1|{final_pt}|{final_end_win}".encode("ascii")
key = hashlib.sha256(key_material).digest()
print("KEY hex:", key.hex())

nonce = base64.b64decode(FLG["nonce_b64"])
ct_bytes = base64.b64decode(FLG["ciphertext_b64"])
tag = base64.b64decode(FLG["tag_b64"])

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    pt_flag = AESGCM(key).decrypt(nonce, ct_bytes + tag, None)
except ImportError:
    from Crypto.Cipher import AES
    cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
    pt_flag = cipher.decrypt_and_verify(ct_bytes, tag)

print("DECRYPTED FLAG:", pt_flag.decode("utf-8"))
