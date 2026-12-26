import base64
import io
import json
import os
import wave
import zlib
import numpy as np
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_19.json")) as f:
    p19 = json.load(f)

ev = {e["name"]: e for e in p19["evidence"]}
card = ev["terminal-card.json"]["json"]

def read_wav(b64):
    raw = base64.b64decode(b64)
    with wave.open(io.BytesIO(raw), "rb") as w:
        params = w.getparams()
        frames = w.readframes(params.nframes)
    return params.framerate, np.frombuffer(frames, dtype=np.int16).astype(np.float64)

sr, tr = read_wav(ev["training.wav"]["base64"])
sr2, rec = read_wav(ev["recording.wav"]["base64"])
assert sr == sr2

L_tr = len(tr) // len(card["training_symbols"])
assert L_tr * len(card["training_symbols"]) == len(tr)
factor = L_tr / card["nominal_training_samples"]
print(f"sr={sr}, L_tr={L_tr}, factor={factor}")

cands = card["nominal_frequency_candidates"]

# Measure exact tone pair for each training symbol using Goertzel / DFT energy at candidate_f / factor
def freq_energies(seg, freqs_hz):
    n = len(seg)
    t = np.arange(n, dtype=np.float64) / sr
    win = np.hanning(n)
    sw = seg * win
    energies = []
    for f in freqs_hz:
        ang = 2.0 * np.pi * f * t
        c = np.dot(sw, np.cos(ang))
        s = np.dot(sw, np.sin(ang))
        energies.append(c * c + s * s)
    return np.array(energies)

actual_cands = [f / factor for f in cands]

codebook = {}
for i, sym in enumerate(card["training_symbols"]):
    seg = tr[i * L_tr : (i + 1) * L_tr]
    en = freq_energies(seg, actual_cands)
    top2 = np.argsort(en)[-2:]
    top2 = sorted(int(k) for k in top2)
    # Check SNR (2nd highest vs 3rd highest)
    sorted_en = np.sort(en)
    snr = sorted_en[-2] / (sorted_en[-3] + 1e-9)
    assert snr > 10, f"Low SNR {snr} for {sym}"
    codebook[sym] = (cands[top2[0]], cands[top2[1]])

assert len(set(codebook.values())) == 32
print("Codebook recovered cleanly (32 unique pairs). Sample:")
for sym in card["alphabet"][:6]:
    print(f"  {sym}: {codebook[sym]}")

# Check exact non-zero samples around start & end of recording
nz = np.nonzero(rec != 0)[0]
print(f"rec exact nonzero: first={nz[0]}, last={nz[-1]}, span={nz[-1]-nz[0]+1}")
print("rec[435:445]:", rec[435:445])
print("rec[51445:51455]:", rec[51445:51455])

# Decode function given start_idx and per-symbol lengths
pair_to_sym = {v: k for k, v in codebook.items()}
alphabet = card["alphabet"]
sync = card["sync"]
payload_len = card["payload_symbols"]
total_syms = len(sync) + payload_len + 7

def decode_rec(start_idx, d0, d1):
    pos = start_idx
    syms = []
    min_snr = 1e9
    for idx in range(total_syms):
        dur = d0 if (idx % 2 == 0) else d1
        seg = rec[pos : pos + dur]
        pos += dur
        if len(seg) < dur:
            return None, 0
        # Trim 10% edges just in case of small boundary jitter, or use full Hanning
        en = freq_energies(seg, actual_cands)
        top2 = sorted(int(k) for k in np.argsort(en)[-2:])
        sorted_en = np.sort(en)
        snr = sorted_en[-2] / (sorted_en[-3] + 1e-9)
        if snr < min_snr:
            min_snr = snr
        pair = (cands[top2[0]], cands[top2[1]])
        if pair not in pair_to_sym:
            return None, 0
        syms.append(pair_to_sym[pair])
    return "".join(syms), min_snr

for start_idx in range(436, 442):
    for delta in card["actual_duration_delta_candidates"]:
        for d0, d1 in [(L_tr, L_tr + delta), (L_tr + delta, L_tr)]:
            s, msnr = decode_rec(start_idx, d0, d1)
            if s and s.startswith(sync):
                msg = s[len(sync) : len(sync) + payload_len]
                crc_str = s[len(sync) + payload_len :]
                # Base-32 CRC digits (MSB first)
                crc_val = 0
                for ch in crc_str:
                    crc_val = crc_val * 32 + alphabet.index(ch)
                calc_crc = zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF
                print(f"start={start_idx}, d0={d0}, d1={d1}, min_snr={msnr:.1f}, crc_match={crc_val == calc_crc} ({crc_val} vs {calc_crc})")
                if crc_val == calc_crc:
                    print("DECODED MSG:", msg)
                    pairs_str = ",".join(f"{codebook[ch][0]}/{codebook[ch][1]}" for ch in alphabet)
                    ans = f"{msg}|{pairs_str}"
                    print("Page 19 answer:", ans[:120] + "...")
                    p20_str = decrypt_page(notes, 20, ans)
                    with open(os.path.join(PAGES_DIR, "page_20.json"), "w") as f:
                        f.write(p20_str)
                    print("\n=== PAGE 20 ===")
                    print(p20_str[:4000])
                    raise SystemExit(0)
