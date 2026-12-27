import os
import json

base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "palimpsest")
M = json.load(open(f"{base}/machine.json"))
SR = json.load(open(f"{base}/short_records.json"))
SM = json.load(open(f"{base}/samples.json"))
wiring = M["wiring"]
path = M["letter_path"]
engage = [set(e) for e in M["engage"]]
parent = M["linkage"]["parent"]
children = {int(k): v for k, v in M["linkage"]["children"].items()}

print("=== CHECK ROOT SELECTION IN SHORT RECORDS ===")
for rec in SR["records"]:
    rid = rec["id"]
    w = rec["start_windows"]
    for t, (pt, ct, wa) in enumerate(zip(rec["plaintext"], rec["ciphertext"], rec["windows_after_each_press"])):
        deltas = [(wa[i] - w[i] + 13) % 26 - 13 for i in range(10)]
        stepped = [i for i in range(10) if deltas[i] != 0]
        roots = [i for i in stepped if parent[i] not in stepped]
        p_idx = ord(pt) - 65
        c_idx = ord(ct) - 65
        r = roots[0]
        # Check which wheels have engage
        eng = [1 if w[i] in engage[i] else 0 for i in range(10)]
        print(f"{rid:3s}[{t}] r={r} st={str([(i,deltas[i]) for i in stepped]):38s} pt={p_idx:2d}({pt}) ct={c_idx:2d}({ct}) eng={eng} w={w}")
        w = wa

print("\n=== SAMPLES WORD DELTAS ===")
for msg in SM["messages"][:3]:
    print(msg["id"], "word_lengths=", msg["word_lengths"])
    prev = msg["start_windows"]
    pos = 0
    for wi, (wl, we) in enumerate(zip(msg["word_lengths"], msg["word_end_windows"])):
        d = [(we[i] - prev[i] + 13) % 26 - 13 for i in range(10)]
        pword = msg["plaintext"][pos:pos+wl]
        cword = msg["ciphertext"][pos:pos+wl]
        print(f"  word {wi} (len={wl:2d}) {pword}->{cword} delta={d} sum_abs={sum(abs(x) for x in d):2d}")
        prev = we
        pos += wl
