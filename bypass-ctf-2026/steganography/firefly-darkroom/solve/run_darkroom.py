import os, sys, re, html, json, struct, hashlib, zlib

SCRATCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH)
import mega_solver

with open(os.path.join(SCRATCH, "darkroom_archive.bin"), "rb") as f:
    raw = f.read()

tail = raw[98358:]
assert tail[:4] == b"BMF3"
jlen = struct.unpack(">I", tail[4:8])[0]
ctrl = json.loads(tail[8:8+jlen])
pos = 8 + jlen
recs = []
for _ in range(ctrl["count"]):
    l = struct.unpack(">I", tail[pos:pos+4])[0]
    recs.append(tail[pos+4:pos+4+l])
    pos += 4 + l

def decrypt_rec(seq, prev_str):
    ct = recs[seq - 1]
    ks = hashlib.shake_256(b"SN" + struct.pack("!I", seq) + prev_str.encode("utf-8")).digest(len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt).decode("utf-8")

def parse_articles(txt):
    arts = re.findall(r"<article><h2>(.*?)</h2><pre>(.*?)</pre><script type=\"application/json\">(.*?)</script></article>", txt, re.S)
    res = []
    for title, desc, jtxt in arts:
        res.append((html.unescape(title), html.unescape(desc), json.loads(jtxt)))
    return res

start = int(sys.argv[1]) if len(sys.argv) > 1 else 2

for seq in range(start, len(recs)):
    path = os.path.join(SCRATCH, f"dr_{seq}.txt")
    with open(path, "r", encoding="utf-8") as f:
        txt = f.read()
    arts = parse_articles(txt)
    print(f"=== Record {seq} ({len(arts)} cases) ===", flush=True)
    ans_list = []
    for ci, (title, desc, ev) in enumerate(arts):
        print(f"  Case {ci}: {title} (files={[e['name'] for e in ev[:5]]}{'...' if len(ev)>5 else f' ({len(ev)})'})", flush=True)
        ans = mega_solver.solve_case(title, desc, ev)
        if ans is None:
            print(f"  [UNHANDLED] Record {seq} Case {ci}: {title}")
            print("  DESC:\n" + desc)
            print("  FILES:", [(e["name"], list(e["json"].keys()) if "json" in e else f"b64 len={len(e.get('base64',''))}") for e in ev[:10]])
            sys.exit(2)
        print(f"    -> {ans[:80]}", flush=True)
        ans_list.append(ans)
    prev_str = "\n".join(ans_list)
    nxt = decrypt_rec(seq + 1, prev_str)
    nxt_path = os.path.join(SCRATCH, f"dr_{seq+1}.txt")
    with open(nxt_path, "w", encoding="utf-8") as f:
        f.write(nxt)
    print(f"  Decrypted Record {seq+1} (len={len(nxt)})!", flush=True)
    if seq + 1 == len(recs):
        print("FINAL FLAG:", nxt)
