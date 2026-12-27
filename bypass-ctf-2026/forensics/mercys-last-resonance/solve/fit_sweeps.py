import os
import numpy as np
import json

sources = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sources.npy"))
N = 8192
Fs = 24000.0
ns = np.arange(N, dtype=np.float64)
xs = ns / N

# Quick inspection of amplitudes and live segments on bank 0, src 0
s0 = sources[0, 0]
amps = np.abs(s0)
zero_mask = (s0 == 0)
print("Bank 0 src 0: nonzero min/max amp:", amps[~zero_mask].min(), amps[~zero_mask].max(), "zero count:", np.sum(zero_mask))

def get_live_segments(sig):
    nz = (sig != 0)
    segs = []
    in_seg = False
    start = 0
    for i in range(len(sig)):
        if nz[i] and not in_seg:
            start = i
            in_seg = True
        elif not nz[i] and in_seg:
            segs.append((start, i)) # [start, i)
            in_seg = False
    if in_seg:
        segs.append((start, len(sig)))
    return segs

print("Bank 0 src 0 live segments:", get_live_segments(s0))

# Unwrap phase cleanly within each live segment, using positive dphi in (0, pi)
def extract_unwrapped_segments(sig):
    segs = get_live_segments(sig)
    out = []
    for a, b in segs:
        sub = sig[a:b]
        # dphi[m] = phi[m+1] - phi[m] in (0, pi) since 0 < f < 12000 = Fs/2
        dphi = np.angle(sub[1:] * np.conj(sub[:-1]))
        # Handle any slight wrap near 0 or pi if ever needed (check min/max)
        # Since 0 < f < 12000, dphi should strictly be in (0, pi). If slightly negative near 0 or >pi, check!
        phi = np.empty(b - a, dtype=np.float64)
        phi[0] = np.angle(sub[0])
        phi[1:] = phi[0] + np.cumsum(dphi)
        out.append((a, b, phi, np.abs(sub)))
    return out

# Check dphi range across all 24*8 sources
min_dp, max_dp = 1e9, -1e9
seg_counts = set()
for b in range(24):
    for s in range(8):
        segs = get_live_segments(sources[b, s])
        seg_counts.add(len(segs))
        for a, e in segs:
            sub = sources[b, s, a:e]
            dp = np.angle(sub[1:] * np.conj(sub[:-1]))
            min_dp = min(min_dp, dp.min())
            max_dp = max(max_dp, dp.max())
print(f"Segment counts across all 192 sources: {seg_counts}")
print(f"dphi range across all 192 sources: [{min_dp:.4f}, {max_dp:.4f}] rad -> freq [{min_dp*Fs/(2*np.pi):.1f}, {max_dp*Fs/(2*np.pi):.1f}] Hz")

# Fit bank by bank!
# Modes: 0..7 -> Q (deg 2, rho=0), 8..15 -> C (deg 3, rho=0), 16..23 -> R (deg 3, rho in {1,2,3})
lattice = np.array([1, 16, 256, 4096], dtype=np.float64)

results = []
for b in range(24):
    if b <= 7:
        mode, deg, rhos = 'Q', 2, [0]
    elif b <= 15:
        mode, deg, rhos = 'C', 3, [0]
    else:
        mode, deg, rhos = 'R', 3, [1, 2, 3]
    
    src_segs = [extract_unwrapped_segments(sources[b, s]) for s in range(8)]
    
    cand_scores = []
    for clock in range(-3, 4):
        u = xs + clock * xs * (1.0 - xs) / 16.0
        for rho in rhos:
            denom = 1.0 + (rho / 4.0) * u
            # Basis functions for dphi: (2*pi/Fs) * u^k / denom for k=0..deg
            # Wait: phi[n+1] - phi[n] = (2*pi/Fs) * f(u(n))
            # So for segment [a, e), phi[n] - phi[a] = sum_{m=a}^{n-1} basis[k, m] * c_k
            # Precompute cumulative sum of basis from 0: C_k[n] = sum_{m=0}^{n-1} basis[k, m]
            basis = np.array([(2.0 * np.pi / Fs) * (u ** k) / denom for k in range(deg + 1)]) # (deg+1, N)
            C = np.zeros((deg + 1, N), dtype=np.float64)
            C[:, 1:] = np.cumsum(basis[:, :-1], axis=1)
            
            total_sse = 0.0
            total_pts = 0
            bank_coeffs = []
            max_lat_err = 0.0
            for s in range(8):
                segs = src_segs[s]
                n_segs = len(segs)
                n_pts = sum(e - a for a, e, _, _ in segs)
                # Build weighted least squares (or unweighted, amp is ~constant/smooth)
                A = np.zeros((n_pts, deg + 1 + n_segs), dtype=np.float64)
                y = np.zeros(n_pts, dtype=np.float64)
                w = np.zeros(n_pts, dtype=np.float64)
                row = 0
                for j, (a, e, phi, amp) in enumerate(segs):
                    L = e - a
                    # subtract C[:, a] just for better conditioning (absorbed into offset j)
                    A[row:row+L, :deg+1] = (C[:, a:e] - C[:, a:a+1]).T
                    A[row:row+L, deg+1+j] = 1.0
                    y[row:row+L] = phi
                    w[row:row+L] = amp # phase variance ~ 1/amp^2, so weight by amp
                    row += L
                Aw = A * w[:, None]
                yw = y * w
                sol, _, _, _ = np.linalg.lstsq(Aw, yw, rcond=None)
                c_fit = sol[:deg+1]
                resid = y - A @ sol
                total_sse += np.sum(resid ** 2)
                total_pts += n_pts
                
                lat = lattice[:deg+1]
                c_snap = np.round(c_fit / lat) * lat
                lat_err = np.max(np.abs(c_fit - c_snap) / lat)
                if lat_err > max_lat_err:
                    max_lat_err = lat_err
                bank_coeffs.append((c_fit, c_snap.astype(int)))
            rms = np.sqrt(total_sse / total_pts)
            cand_scores.append((rms, max_lat_err, clock, rho, bank_coeffs))
    
    cand_scores.sort(key=lambda x: x[0])
    best = cand_scores[0]
    second = cand_scores[1]
    rms, max_lat_err, clock, rho, bank_coeffs = best
    print(f"Bank {b:2d} ({mode}): best clock={clock:2d}, rho={rho}, rms={rms:.6f} rad (2nd={second[0]:.6f} rad), max_lat_err={max_lat_err:.5f}")
    if b in (0, 8, 16):
        for s in range(8):
            print(f"   src {s}: fit={np.round(bank_coeffs[s][0], 3).tolist()} -> snap={bank_coeffs[s][1].tolist()}")
    results.append({
        'bank': b,
        'mode': mode,
        'deg': deg,
        'clock': clock,
        'rho': rho,
        'rms': rms,
        'max_lat_err': max_lat_err,
        'coeffs': [c_snap.tolist() for _, c_snap in bank_coeffs],
        'coeffs_raw': [c_fit.tolist() for c_fit, _ in bank_coeffs],
    })

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fitted_banks.json"), 'w') as f:
    json.dump(results, f, indent=2)
