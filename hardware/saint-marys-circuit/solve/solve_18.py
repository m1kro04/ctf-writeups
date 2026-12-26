import base64
import hashlib
import io
import json
import os
import wave
import zlib
import numpy as np
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_18")

# --- Puzzle 0: Carry Cipher ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

P0 = p0["p"]
probes0 = p0["probes"]
# Step 0: y0 = a*x0 + (b+S0)
x0_1, y0_1 = probes0[0][0][0], probes0[0][1][0]
x0_2, y0_2 = next((pr[0][0], pr[1][0]) for pr in probes0[1:] if pr[0][0] != x0_1)
a = ((y0_1 - y0_2) * pow((x0_1 - x0_2) % P0, -1, P0)) % P0
c0 = (y0_1 - a * x0_1) % P0  # b + S0

# Step 1: y1 = a*x1 + b + 3*S0 + 5*x0 + y0 => b + 3*S0 = y1 - a*x1 - 5*x0 - y0
x0, y0 = probes0[0][0][0], probes0[0][1][0]
x1, y1 = probes0[0][0][1], probes0[0][1][1]
c1 = (y1 - a * x1 - 5 * x0 - y0) % P0  # b + 3*S0
S0 = ((c1 - c0) * pow(2, -1, P0)) % P0
b = (c0 - S0) % P0

# Verify on all probes
for xs, ys in probes0:
    S = S0
    for x, y in zip(xs, ys):
        pred = (a * x + b + S) % P0
        assert pred == y
        S = (3 * S + 5 * x + pred) % P0

print(f"P0 recovered: a={a}, b={b}, S0={S0}")
inv_a = pow(a, -1, P0)
S = S0
dec0 = []
for y in p0["target"]:
    x = ((y - b - S) * inv_a) % P0
    dec0.append(x)
    S = (3 * S + 5 * x + y) % P0

ans0 = bytes(dec0).decode("ascii")
h0 = hashlib.sha256(ans0.encode("utf-8")).hexdigest()
print("P0 ans:", ans0, "sha256 match:", h0 == p0["answer_sha256"])
assert h0 == p0["answer_sha256"]

# --- Puzzle 1: Spectrum Card ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1_items = {x["name"]: x for x in json.load(f)}

card = p1_items["terminal-card.json"]["json"]

def load_wav(b64_str):
    raw = base64.b64decode(b64_str)
    with wave.open(io.BytesIO(raw), "rb") as w:
        sr = w.getframerate()
        frames = w.readframes(w.getnframes())
    return sr, np.frombuffer(frames, dtype=np.int16).astype(float)

sr, train_sig = load_wav(p1_items["training.wav"]["base64"])
sr2, rec_sig = load_wav(p1_items["recording.wav"]["base64"])
assert sr == sr2

train_syms = card["training_symbols"]
T_nom = card["nominal_training_samples"]
T_act = len(train_sig) // len(train_syms)
assert len(train_sig) == len(train_syms) * T_act
alpha = T_act / T_nom
print(f"P1: sr={sr}, T_act={T_act}, alpha={alpha}")

nom_freqs = card["nominal_frequency_candidates"]
act_freqs = [f / alpha for f in nom_freqs]

# Precompute DFT basis for arbitrary length L
def tone_energies(seg, freqs, sr):
    n = len(seg)
    t = np.arange(n) / sr
    # Hann window reduces spectral leakage
    win = np.hanning(n)
    s = seg * win
    energies = []
    for f in freqs:
        ang = 2 * np.pi * f * t
        re = np.dot(s, np.cos(ang))
        im = np.dot(s, np.sin(ang))
        energies.append(re * re + im * im)
    return np.array(energies)

# Recover codebook from training.wav
sym_to_pair = {}
pair_to_sym = {}
for idx, sym in enumerate(train_syms):
    seg = train_sig[idx * T_act : (idx + 1) * T_act]
    en = tone_energies(seg, act_freqs, sr)
    top2 = np.argsort(en)[-2:]
    top3 = np.argsort(en)[-3]
    ratio = en[top2[0]] / (en[top3] + 1e-9)
    f_pair = tuple(sorted([nom_freqs[top2[0]], nom_freqs[top2[1]]]))
    assert ratio > 10, f"Ambiguous training tone for {sym}: ratio={ratio}"
    sym_to_pair[sym] = f_pair
    assert f_pair not in pair_to_sym, f"Duplicate pair {f_pair}"
    pair_to_sym[f_pair] = sym

print(f"Recovered {len(sym_to_pair)} distinct tone pairs from training.wav!")

# Now decode recording.wav
sync = card["sync"]
alpha_str = card["alphabet"]
payload_len = card["payload_symbols"]
total_syms = len(sync) + payload_len + 7

# Helper to classify a segment into a symbol using matched filter against actual freqs
# Precompute tone_energies matrix for candidate durations
def classify_seg(seg):
    en = tone_energies(seg, act_freqs, sr)
    # Pick pair in codebook maximizing en[i] + en[j]
    top2 = np.argsort(en)[-2:]
    f_pair = tuple(sorted([nom_freqs[top2[0]], nom_freqs[top2[1]]]))
    if f_pair in pair_to_sym:
        return pair_to_sym[f_pair], en[top2[0]] + en[top2[1]]
    # fallback: best over all 32 codebook pairs
    best_s = None
    best_sc = -1
    for (fl, fh), s in pair_to_sym.items():
        sc = en[nom_freqs.index(fl)] + en[nom_freqs.index(fh)]
        if sc > best_sc:
            best_sc = sc
            best_s = s
    return best_s, best_sc

# Check candidate duration patterns:
# Short/Long could be (T_act, T_act + delta), (T_act - delta, T_act), or (T_act - delta/2, T_act + delta/2), starting short or long
start_lo, start_hi = card["start_interval"]
# Narrow start offset by finding where signal energy begins
env = np.convolve(np.abs(rec_sig[:start_hi + 200]), np.ones(20)/20, mode="same")
est_start = int(np.argmax(env > 300))
print(f"Estimated signal start around sample {est_start}")

found_p1 = None
for delta in card["actual_duration_delta_candidates"]:
    for d0, d1 in [
        (T_act, T_act + delta),
        (T_act + delta, T_act),
        (T_act - delta, T_act),
        (T_act, T_act - delta),
        (T_act - delta // 2, T_act + delta // 2),
        (T_act + delta // 2, T_act - delta // 2),
    ]:
        total_len = sum(d0 if i % 2 == 0 else d1 for i in range(total_syms))
        if est_start + total_len > len(rec_sig) + 50:
            continue
        # Test start offsets near est_start (step 10, then refine)
        for s0 in range(max(start_lo, est_start - 40), min(start_hi + 1, est_start + 41), 5):
            if s0 + total_len > len(rec_sig):
                continue
            # Check sync first
            pos = s0
            ok_sync = True
            for i in range(len(sync)):
                dur = d0 if i % 2 == 0 else d1
                # use inner 80% of segment for robustness against slight offset
                margin = dur // 10
                sym, _ = classify_seg(rec_sig[pos + margin : pos + dur - margin])
                if sym != sync[i]:
                    ok_sync = False
                    break
                pos += dur
            if not ok_sync:
                continue
            # Decode full sequence!
            pos = s0
            decoded = []
            for i in range(total_syms):
                dur = d0 if i % 2 == 0 else d1
                margin = dur // 10
                sym, _ = classify_seg(rec_sig[pos + margin : pos + dur - margin])
                decoded.append(sym)
                pos += dur
            dec_str = "".join(decoded)
            msg = dec_str[len(sync) : len(sync) + payload_len]
            crc_syms = dec_str[len(sync) + payload_len :]
            crc_val = 0
            for ch in crc_syms:
                crc_val = crc_val * 32 + alpha_str.index(ch)
            crc_got = zlib.crc32(msg.encode("ascii")) & 0xffffffff
            if crc_val == crc_got:
                print(f"P1 FOUND! delta={delta}, d0={d0}, d1={d1}, s0={s0}, msg={msg}, crc={crc_val:#x}")
                found_p1 = msg
                break
        if found_p1:
            break
    if found_p1:
        break

assert found_p1 is not None
pairs_str = ",".join(f"{sym_to_pair[ch][0]}/{sym_to_pair[ch][1]}" for ch in alpha_str)
ans1 = f"{found_p1}|{pairs_str}"
print("P1 ans:", ans1)

submit_answer(18, f"{ans0}\n{ans1}")
