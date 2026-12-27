import os, sys, json, struct, hashlib, zlib

SCRATCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH)
import mega_solver

j = json.loads(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Ferrite_Cathedral.json")).read())
domain = j["archive"]["control"]["domain"].encode("ascii")
entries = [bytes.fromhex(h) for h in j["archive"]["entries"]]

def decrypt_rec(seq, prev_str):
    ct = entries[seq - 1]
    ks = hashlib.shake_256(domain + struct.pack("!I", seq) + prev_str.encode("utf-8")).digest(len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt).decode("utf-8")

start = int(sys.argv[1]) if len(sys.argv) > 1 else 1

for seq in range(start, len(entries)):
    path = os.path.join(SCRATCH, f"fc_{seq}.txt")
    rec = json.loads(open(path, "r", encoding="utf-8").read())
    crypts = rec["cryptograms"]
    print(f"=== Record {seq}/{len(entries)-1} ({len(crypts)} cases) ===", flush=True)
    ans_list = []
    for ci, c in enumerate(crypts):
        title, desc, ev = c["record"], c["specification"], c["observations"]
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
    nxt_path = os.path.join(SCRATCH, f"fc_{seq+1}.txt")
    with open(nxt_path, "w", encoding="utf-8") as f:
        f.write(nxt)
    print(f"  Decrypted Record {seq+1} (len={len(nxt)})!", flush=True)
    if seq + 1 == len(entries):
        print("FINAL FLAG:", nxt)
