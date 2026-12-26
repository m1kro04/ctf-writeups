import hashlib
import json
import os
import zlib
from collections import Counter, defaultdict
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_05.json")) as f:
    p5 = json.load(f)

print("Evidence:", [e["name"] for e in p5["evidence"]])
ev = {e["name"]: e["json"] for e in p5["evidence"]}
for k, v in ev.items():
    print(k, list(v.keys()))

ct = ev["compound-traces.json"]
states = sorted(ct["states"])
alphabet = ct["input_symbols"]
traces = ct["traces"]
print(f"States: {len(states)}, Alphabet: {alphabet}, Traces: {len(traces)}")

# 1. Trusted first emissions -> out[(s, ch)]
out_table = {}
for tr in traces:
    s = tr["start"]
    ch = tr["inputs"][0]
    y = tr["outputs"][0]
    if (s, ch) in out_table:
        assert out_table[(s, ch)] == y, f"Mismatch on first emission {(s, ch)}: {out_table[(s, ch)]} vs {y}"
    else:
        out_table[(s, ch)] = y

print(f"Known outputs from first emissions: {len(out_table)} / {len(states) * len(alphabet)}")

# Check distinct signatures
sigs = {}
for s in states:
    sig = tuple(out_table.get((s, ch)) for ch in alphabet)
    sigs[s] = sig
    print(f"  {s}: {sig}")
assert len(set(sigs.values())) == len(states)

# 2. Infer next_state[(s, ch)]
# First, from second emissions (majority vote over traces starting with (s, ch))
# Wait: what if two states share out(s', ch2)? We should intersect/score across all traces starting with (s, ch)
by_first = defaultdict(list)
for tr in traces:
    by_first[(tr["start"], tr["inputs"][0])].append(tr)

cand_scores = {}
next_table = {}
for s in states:
    for ch in alphabet:
        scores = {}
        trs = by_first[(s, ch)]
        for ns in states:
            matches = sum(1 for tr in trs if out_table[(ns, tr["inputs"][1])] == tr["outputs"][1])
            scores[ns] = matches
        best_score = max(scores.values())
        best_ns = [ns for ns, sc in scores.items() if sc == best_score]
        cand_scores[(s, ch)] = (best_ns, best_score, len(trs), sorted(scores.items(), key=lambda x: -x[1])[:3])
        if len(best_ns) == 1:
            next_table[(s, ch)] = best_ns[0]

print(f"Uniquely determined next_states from 2nd emission: {len(next_table)} / {len(states)*len(alphabet)}")
for k, v in cand_scores.items():
    if len(v[0]) > 1 or v[1] < v[2]:
        print(f"  {k}: best={v[0]} ({v[1]}/{v[2]}) top3={v[3]}")

# Verify ALL traces against next_table!
# Wait: if any ambiguous next_states remain, resolve them with full trace end states & emissions[2:]
ambig = [k for k in cand_scores if k not in next_table]
print("Ambiguous:", ambig)

if not ambig:
    bad_idx1 = 0
    bad_other = 0
    bad_end = 0
    for tr in traces:
        cur = tr["start"]
        for i, (ch, y) in enumerate(zip(tr["inputs"], tr["outputs"])):
            exp_y = out_table[(cur, ch)]
            if exp_y != y:
                if i == 1:
                    bad_idx1 += 1
                else:
                    bad_other += 1
                    print("UNEXPECTED mismatch at i=", i, tr)
            cur = next_table[(cur, ch)]
        if cur != tr["end"]:
            bad_end += 1
            print("END mismatch:", cur, tr)
    print(f"Verification: bad_idx1={bad_idx1}, bad_other={bad_other}, bad_end={bad_end}")

# Inspect the other evidence file
rec_name = [k for k in ev if k != "compound-traces.json"][0]
rec = ev[rec_name]
cur = rec["initial"]
decoded = []
for y in rec["encoded"]:
    matches = [ch for ch in alphabet if out_table[(cur, ch)] == y]
    assert len(matches) == 1, f"At state {cur}, output {y}: matches={matches}"
    ch = matches[0]
    decoded.append(ch)
    cur = next_table[(cur, ch)]
assert cur == rec["terminal"], f"Terminal mismatch: {cur} != {rec['terminal']}"
inp_stream = "".join(decoded)
crc = zlib.crc32(inp_stream.encode("ascii")) & 0xFFFFFFFF
assert crc == rec["crc32"], f"CRC mismatch: {crc} != {rec['crc32']}"

# Serialize transition table: newline-separated state,input,output,nextstate (state ascending, input alphabet order, decimal output, no final newline)
lines = []
for s in sorted(states):
    for ch in alphabet:
        lines.append(f"{s},{ch},{out_table[(s, ch)]},{next_table[(s, ch)]}")
table_str = "\n".join(lines)
table_sha = hashlib.sha256(table_str.encode("utf-8")).hexdigest()

ans = f"{inp_stream}|{table_sha}"
print("Page 5 answer:", ans)
p6_str = decrypt_page(notes, 6, ans)
with open(os.path.join(PAGES_DIR, "page_06.json"), "w") as f:
    f.write(p6_str)
print("\n=== PAGE 6 ===")
print(p6_str[:4000])

