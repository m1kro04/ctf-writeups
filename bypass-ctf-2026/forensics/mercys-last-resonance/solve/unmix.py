import os
import json, wave
import numpy as np

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sec1_payload.bin")) as f:
    spec = json.load(f)

sync = np.array(spec['acquisition']['sync_iq'], dtype=np.int32)

with wave.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Mercys_Last_Resonance.wav"), 'rb') as w:
    raw = w.readframes(w.getnframes())
samples = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2).astype(np.int32)
passes = samples[3292800:].reshape(240, 8369, 2)

wirings = [(sw, sx, sy) for sw in (0, 1) for sx in (1, -1) for sy in (1, -1)]
def apply_wiring(arr, w):
    sw, sx, sy = w
    out = arr[..., ::-1].copy() if sw else arr.copy()
    out[..., 0] *= sx
    out[..., 1] *= sy
    return out

# Unpack all 24 banks x 10 receivers
cal_all = np.zeros((24, 10, 8, 3, 5, 2), dtype=np.int32)
obs_all = np.zeros((24, 10, 8192, 2), dtype=np.int32)

for p in range(240):
    seg = passes[p]
    for lag in range(0, 32):
        win = seg[lag:lag+11]
        for w in wirings:
            if np.array_equal(apply_wiring(win, w), sync):
                unw = apply_wiring(seg, w)
                addr = unw[lag+11:lag+13]
                b = (addr[0, 0] - 1000) // 73
                r = (-700 - addr[0, 1]) // 41
                assert addr[1, 0] == -1200 - 13 * r and addr[1, 1] == 400 + 31 * b
                cal_all[b, r] = unw[lag+13:lag+133].reshape(8, 3, 5, 2)
                obs_all[b, r] = unw[lag+133:lag+133+8192]
                break
        else:
            continue
        break

# Extract consensus calibration: for each (b, r, s), at least 2 of 3 replicas match exactly
M = np.zeros((24, 3, 10, 8), dtype=np.complex128) # (bank, tap, r, s)
non_zero_extra = 0
unique_vals = set()

for b in range(24):
    for r in range(10):
        for s in range(8):
            reps = cal_all[b, r, s] # (3, 5, 2)
            if np.array_equal(reps[0], reps[1]) or np.array_equal(reps[0], reps[2]):
                clean = reps[0]
            elif np.array_equal(reps[1], reps[2]):
                clean = reps[1]
            else:
                raise ValueError(f"No consensus at b={b}, r={r}, s={s}: {reps}")
            # Check frames 3, 4
            if np.any(clean[3:] != 0):
                non_zero_extra += 1
            for t in range(3):
                re, im = int(clean[t, 0]), int(clean[t, 1])
                unique_vals.add((re, im))
                M[b, t, r, s] = (re + 1j * im) / 2500.0

print("Nonzero guard frames (3,4):", non_zero_extra)
print("Unique calibration (re, im) values:", sorted(unique_vals))

# Check erasure counts per frame
erased = (obs_all[..., 0] == 32767) & (obs_all[..., 1] == 32767) # (24, 10, 8192)
live_counts = np.sum(~erased, axis=1) # (24, 8192)
print("Live receivers per frame min/max:", live_counts.min(), live_counts.max())

# Check if M0 is well-conditioned and deconvolve all 24 banks!
sources = np.zeros((24, 8, 8192), dtype=np.complex128)
max_round_err = 0.0
max_check_err = 0.0

for b in range(24):
    Y = obs_all[b, :, :, 0].astype(np.float64) + 1j * obs_all[b, :, :, 1].astype(np.float64) # (10, 8192)
    M0, M1, M2 = M[b, 0], M[b, 1], M[b, 2] # (10, 8)
    # Precompute pseudoinverses for all subsets of live receivers that appear in this bank
    pinv_cache = {}
    S = np.zeros((8, 8192), dtype=np.complex128)
    for n in range(8192):
        live_mask = ~erased[b, :, n]
        key = int(np.packbits(live_mask).view(np.uint16)[0])
        if key not in pinv_cache:
            pinv_cache[key] = np.linalg.pinv(M0[live_mask])
        rhs = Y[live_mask, n]
        if n >= 1:
            rhs = rhs - M1[live_mask] @ S[:, n - 1]
        if n >= 2:
            rhs = rhs - M2[live_mask] @ S[:, n - 2]
        s_est = pinv_cache[key] @ rhs
        s_int = np.round(s_est.real) + 1j * np.round(s_est.imag)
        rerr = np.max(np.abs(s_est - s_int))
        if rerr > max_round_err:
            max_round_err = rerr
        S[:, n] = s_int
        # Check exact reconstruction on ALL live receivers
        pred = M0[live_mask] @ S[:, n]
        if n >= 1:
            pred = pred + M1[live_mask] @ S[:, n - 1]
        if n >= 2:
            pred = pred + M2[live_mask] @ S[:, n - 2]
        cerr = np.max(np.abs(pred - Y[live_mask, n]))
        if cerr > max_check_err:
            max_check_err = cerr
    sources[b] = S

print(f"Deconvolution complete! max_round_err={max_round_err:.3e}, max_check_err={max_check_err:.3e}")
np.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sources.npy"), sources)
