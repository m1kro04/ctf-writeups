from collections import Counter
import hashlib
import json
import os
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_07")

# --- Puzzle 0: Feedback Alphabet ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

P0 = 251
probes0 = p0["probes"]
best = None
for period in range(5, 11):
    for a in range(P0):
        errs = 0
        ks = []
        for r in range(period):
            vals = Counter()
            cnt = 0
            for m, c in probes0:
                for i in range(1, len(m)):
                    if i % period == r:
                        vals[(c[i] - m[i] - a * c[i - 1]) % P0] += 1
                        cnt += 1
            top_v, top_c = vals.most_common(1)[0]
            ks.append(top_v)
            errs += (cnt - top_c)
            if best is not None and errs >= best[0]:
                break
        if best is None or errs < best[0]:
            best = (errs, period, a, ks)

errs, period, a, ks = best
print(f"P0 recovered: period={period}, a={a}, ks={ks}, errs={errs}")

# Recover a*IV mod 251 from i=0 across all probes
aiv_vals = Counter((c[0] - m[0] - ks[0]) % P0 for m, c in probes0)
aiv, aiv_cnt = aiv_vals.most_common(1)[0]
print(f"a*IV mod 251 = {aiv} (count {aiv_cnt}/{len(probes0)})")

tgt = p0["target"]
dec = [(tgt[0] - ks[0] - aiv) % P0]
for i in range(1, len(tgt)):
    dec.append((tgt[i] - ks[i % period] - a * tgt[i - 1]) % P0)
ans0 = bytes(dec).decode("ascii")
h0 = hashlib.sha256(ans0.encode("utf-8")).hexdigest()
print("P0 ans:", ans0, "sha256 match:", h0 == p0["answer_sha256"])
assert h0 == p0["answer_sha256"]

# --- Puzzle 1: Noncommuting Operations ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

P1 = p1["p"]
probes1 = p1["probes"]
by_letter = {}
for ch, bef, aft in probes1:
    by_letter.setdefault(ch, []).append((bef, aft))

ops = {}
total_faulty = 0
for ch, plist in sorted(by_letter.items()):
    # Find i: most frequently changed cell
    changed_counts = Counter()
    for bef, aft in plist:
        for idx in range(len(bef)):
            if bef[idx] != aft[idx]:
                changed_counts[idx] += 1
    i = changed_counts.most_common(1)[0][0]
    best_op = None
    for j in range(len(plist[0][0])):
        if j == i:
            continue
        # Test pairs to propose (a, b)
        tested = set()
        for idx1 in range(len(plist)):
            b1, a1 = plist[idx1]
            d1 = (a1[i] - b1[i]) % P1
            for idx2 in range(idx1 + 1, len(plist)):
                b2, a2 = plist[idx2]
                if b1[j] == b2[j]:
                    continue
                d2 = (a2[i] - b2[i]) % P1
                a_val = ((d1 - d2) * pow((b1[j] - b2[j]) % P1, -1, P1)) % P1
                if a_val == 0:
                    continue
                b_val = (d1 - a_val * b1[j]) % P1
                if (a_val, b_val) in tested:
                    continue
                tested.add((a_val, b_val))
                matches = 0
                for bef, aft in plist:
                    exp = list(bef)
                    exp[i] = (exp[i] + a_val * bef[j] + b_val) % P1
                    if exp == aft:
                        matches += 1
                if best_op is None or matches > best_op[0]:
                    best_op = (matches, i, j, a_val, b_val)
    matches, i, j, a_val, b_val = best_op
    ops[ch] = (i, j, a_val, b_val)
    total_faulty += len(plist) - matches
    print(f"Letter {ch}: cell[{i}] += {a_val}*cell[{j}] + {b_val} ({matches}/{len(plist)} exact)")

print(f"Total faulty probes: {total_faulty}")

cells = list(p1["terminal"])
for ch in reversed(p1["program"]):
    i, j, a_val, b_val = ops[ch]
    cells[i] = (cells[i] - a_val * cells[j] - b_val) % P1

# Verify forward
chk = list(cells)
for ch in p1["program"]:
    i, j, a_val, b_val = ops[ch]
    chk[i] = (chk[i] + a_val * chk[j] + b_val) % P1
assert chk == p1["terminal"]

ans1 = ",".join(map(str, cells))
h1 = hashlib.sha256(ans1.encode("utf-8")).hexdigest()
print("P1 ans:", ans1, "sha256 match:", h1 == p1["answer_sha256"])
assert h1 == p1["answer_sha256"]

submit_answer(7, f"{ans0}\n{ans1}")
