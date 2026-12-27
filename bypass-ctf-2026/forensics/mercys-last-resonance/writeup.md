# Mercy's Last Resonance

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Mercys_Last_Resonance.wav`](challenge/Mercys_Last_Resonance.wav) (`20.22 MiB`) |
| **Solvers** | [`solve/decode_sec1.py`](solve/decode_sec1.py), [`solve/fit_sweeps.py`](solve/fit_sweeps.py), [`solve/fitted_banks.json`](solve/fitted_banks.json), [`solve/solve_audit.py`](solve/solve_audit.py), [`solve/solve_final_fast.py`](solve/solve_final_fast.py), [`solve/solve_route.py`](solve/solve_route.py), [`solve/unmix.py`](solve/unmix.py) |
| **Flag** | `BYPASS_CTF{7h3_r3pl4y_4w4k35_wh47_7h3_w0rld_f0r907}` |

---

## Challenge Description

> In the ruined corridors of Saint Mary's Hospital, a Firefly recorder preserves a sequence of damaged diagnostic sweeps. Its technicians recorded an experiment in the relationships between their original signals before sealing a final message. The surviving recording is all that remains. Recover what the waves remember.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

**Flag:** `BYPASS_CTF{7h3_r3pl4y_4w4k35_wh47_7h3_w0rld_f0r907}`

### Solution Summary

1. **WAV `MRCY` Chunk & Section 1 Reed-Solomon Register** ([`challenge/Mercys_Last_Resonance.wav`](challenge/Mercys_Last_Resonance.wav)):
   - A custom `MRCY` RIFF chunk describes 980 shuffled pages (frames `0..3,292,800`, 35 chirp symbols × 96 frames each) modulated in complex I/Q with possible page-wide conjugation, followed by a second capture starting at frame `3,292,800`.
   - Matched-filter demodulation against all 257 chirp templates (orienting each page via pilot `256`) and Berlekamp-Welch decoding over $\mathbb{F}_{257}$ (correcting 1–4 errors per page) recovered 23,514 zlib-compressed bytes containing the full JSON archive specification.

2. **Receiver Alignment, Calibration, & MIMO Deconvolution**:
   - The remaining `2,008,560` frames split into 240 passes (24 banks × 10 receivers, `8,369` frames each). Matching `sync_iq` across lag `0..31` and all 8 dihedral I/Q axis/polarity wirings recovered exact `(bank, receiver)` assignments.
   - Consensus across the 3 calibration replicas per `(bank, receiver, source)` yielded exact Gaussian-integer tap matrices $M_0, M_1, M_2$. Causal MIMO deconvolution over the `8,192` frames (ignoring `[32767, 32767]` erasures after unwiring) recovered all `192` integer-IQ source waveforms with `0.0` residual error.

3. **Sweep Polynomial Fitting & Route (`sealed_audit`)**:
   - Unwrapping the 4 live segments per source and performing weighted linear least squares over `(clock, rho_quarters)` recovered the exact bank parameters (`rms ~ 0.00049 rad`) and snapped all 192 numerators onto the `[1, 16, 256, 4096]` lattice (`max_lat_err <= 0.00061`).
   - Matching pairwise differences against $g \prod(16u - r)$ yielded 4 edges per bank (forming a perfect matching of the 8 sources). Meet-in-the-middle found the unique route `2 → … → 1` satisfying both modular checksums (`mod 65521 == 18769`, `mod 65519 == 31463`), unlocking `sealed_audit` (`SHA-256` verified).

4. **Cross-Bank Phase Audit (`sealed_polarity_ledger`)**:
   - The 113 cross-bank modular constraints formed a bandwidth-2 graph across banks `0..23`. Exact dynamic programming found the minimum weighted disagreement (`48`), yielding sequence `(6, 7, 1, 5, 4, 5, 2, 4, 7, 6, 3, 6, 7, 0, 7, 3, 4, 0, 1, 0, 1, 1, 0, 7)` and decrypting `sealed_polarity_ledger` (`SHA-256` verified).

5. **Low-Density Subset Sum (`final_envelope`)**:
   - Selecting the 56 lexicographically smallest edge records (3 from banks `0..7`, 2 from banks `8..23`) produced a 56-item, 192-bit subset-sum instance (density `≈ 0.29`).
   - CJLOSS lattice reduction (LLL with $\delta = 0.99$, `N = 10`) recovered the polarity bitvector `11010110001111100011010011001010111010000010001010001011`, decrypting `final_envelope` to `BYPASS_CTF{7h3_r3pl4y_4w4k35_wh47_7h3_w0rld_f0r907}` (`SHA-256 = 6f59be620a25ce6648410557097a06d1c402785a7826034feb74a1e996e432e5`).

---

## Reproduction

```bash
python3 solve/decode_sec1.py && python3 solve/unmix.py && python3 solve/fit_sweeps.py && python3 solve/solve_route.py && python3 solve/solve_audit.py && python3 solve/solve_final_fast.py
```
