import json, sys, base64, wave, io, zlib, random
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(46)

# --- Record 0: Phantom Choir: Detuned Pilot ---
def solve_rec0(data):
    by_name = {f["name"]: f for f in data}
    card = by_name["receiver-card.json"]["json"]
    def load_diff(nm):
        wf = wave.open(io.BytesIO(base64.b64decode(by_name[nm]["base64"])), "rb")
        arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").reshape(-1, wf.getnchannels()).astype(np.float64)
        return wf.getframerate(), arr[:, 0] - arr[:, 1]

    sr, pdiff = load_diff("pilot.wav")
    sr2, rdiff = load_diff("receiver.wav")
    assert sr == sr2

    # Find exact nonzero spans in pilot.wav (split by gap > 20 zeros)
    nz = np.where(np.abs(pdiff) > 10)[0]
    gaps = np.where(np.diff(nz) > 20)[0]
    assert len(gaps) == 1
    b1_s, b1_e = int(nz[0]), int(nz[gaps[0]]) + 1
    b2_s, b2_e = int(nz[gaps[0] + 1]), int(nz[-1]) + 1
    d0_act = b1_e - b1_s
    d1_act = b2_e - b2_s
    # Note: first sample of a sine wave sin(0) might be 0! Check ratios with nominal [640, 800] (ratio 4:5!)
    print(f"Rec0 pilot raw spans: [{b1_s},{b1_e}) len={d0_act}, [{b2_s},{b2_e}) len={d1_act}")
    d0_nom, d1_nom = card["nominal_pilot_samples"]
    # Try exact integers near d0_act, d1_act where d0/d0_nom == d1/d1_nom
    cands_dur = []
    for a in range(d0_act - 5, d0_act + 6):
        for b in range(d1_act - 5, d1_act + 6):
            if a * d1_nom == b * d0_nom:
                cands_dur.append((a, b, a / d0_nom))
    print("Rec0 exact rational dur candidates:", cands_dur)

    alpha = card["alphabet"]
    alpha_idx = {ch: i for i, ch in enumerate(alpha)}
    sync = card["sync"]
    n_pay = card["payload_symbols"]
    total_syms = len(sync) + n_pay + 7
    low_nom = np.array(card["low_nominal_hz"], dtype=np.float64)
    high_nom = np.array(card["high_nominal_hz"], dtype=np.float64)

    rnz = np.where(np.abs(rdiff) > 100)[0]
    r_start = int(rnz[0])
    r_end = int(rnz[-1]) + 1
    print(f"Rec0 receiver active [{r_start}, {r_end}), span={r_end - r_start}")

    found = set()
    for a, b, factor in cands_dur:
        low_act = low_nom / factor
        high_act = high_nom / factor
        def detect_sym(seg):
            t = np.arange(len(seg)) / sr
            lm = np.abs(np.exp(-2j * np.pi * np.outer(low_act, t)) @ seg)
            hm = np.abs(np.exp(-2j * np.pi * np.outer(high_act, t)) @ seg)
            return alpha[int(np.argmax(lm)) * 8 + int(np.argmax(hm))]

        for d_first, d_second in [(a, b), (b, a)]:
            lens = [d_first if (i % 2 == 0) else d_second for i in range(total_syms)]
            tot = sum(lens)
            if abs((r_end - r_start) - tot) > 100:
                continue
            s_lo, s_hi = card["start_interval"]
            for st in range(max(s_lo, r_start - 30), min(s_hi, r_start + 30) + 1):
                if st + tot > len(rdiff):
                    continue
                pos = st
                ok_sync = True
                for i in range(len(sync)):
                    if detect_sym(rdiff[pos + 30 : pos + lens[i] - 30]) != sync[i]:
                        ok_sync = False
                        break
                    pos += lens[i]
                if not ok_sync:
                    continue
                pos = st
                chars = []
                for i in range(total_syms):
                    chars.append(detect_sym(rdiff[pos + 30 : pos + lens[i] - 30]))
                    pos += lens[i]
                msg = "".join(chars[len(sync) : len(sync) + n_pay])
                crc_chars = chars[len(sync) + n_pay:]
                crc_val = 0
                for ch in crc_chars:
                    crc_val = crc_val * 32 + alpha_idx[ch]
                if crc_val == (zlib.crc32(msg.encode("ascii")) & 0xffffffff):
                    print(f"Rec0 VALID! st={st} d=({d_first},{d_second}) factor={factor} msg={msg}")
                    found.add(msg)
                    break

    assert len(found) == 1, found
    return next(iter(found))

# --- Record 1: Interaction Ghost ---
def solve_rec1(data):
    j = data[0]["json"]
    F = j["features"]
    B = j["bound"]
    corrupt = j["corrupt_rows"]
    rows = j["rows"]
    N = len(rows)
    rng = random.Random(42)

    hits = []
    for p1 in range(F):
        for p2 in range(p1 + 1, F):
            X = np.array([[1] + r["features"] + [r["features"][p1] * r["features"][p2]] for r in rows], dtype=np.float64)
            Y = np.array([r["output"] for r in rows], dtype=np.float64)
            X_int = X.astype(np.int64)
            Y_int = Y.astype(np.int64)
            for _ in range(1500):
                idxs = rng.sample(range(N), F + 2)
                try:
                    w = np.linalg.solve(X[idxs], Y[idxs])
                except np.linalg.LinAlgError:
                    continue
                wi = np.rint(w).astype(np.int64)
                if wi[-1] != 0 and np.all(np.abs(wi) <= B):
                    pred = X_int @ wi
                    bad = [rows[i]["id"] for i in range(N) if pred[i] != Y_int[i]]
                    if len(bad) == corrupt:
                        hits.append((p1, p2, tuple(wi.tolist()), sorted(bad)))
                        break

    print("Rec1 hits:", hits)
    assert len(hits) == 1
    p1, p2, wi, bad = hits[0]
    ans = f"{p1},{p2}|{','.join(map(str, wi))}|{','.join(bad)}"
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(46, [a0, a1])
