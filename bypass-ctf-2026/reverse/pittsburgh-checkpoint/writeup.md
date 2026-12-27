# Pittsburgh Checkpoint

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Pittsburgh_Checkpoint.cvm`](challenge/Pittsburgh_Checkpoint.cvm) (`509.9 KiB`) |
| **Solvers** | [`solve/pitt_runner.py`](solve/pitt_runner.py), [`solve/solve_pitt.py`](solve/solve_pitt.py), [`solve/solve_pitt_cvm3.py`](solve/solve_pitt_cvm3.py) |
| **Flag** | `BYPASS_CTF{7h3_8r0k3n_9473_r3m3m83r5}` |

---

## Challenge Description

> Inside a deserted Pittsburgh checkpoint, an old FEDRA controller survived long after its operators disappeared. Its memory contains unfamiliar instructions, diagnostic traces and several recorded program states. The controller seems to have been used for something beyond ordinary checkpoint operations. Its final output may still be recoverable if the behavior of the machine can be reconstructed from the surviving records.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

The flag is:

`BYPASS_CTF{7h3_8r0k3n_9473_r3m3m83r5}`

### Solution Summary

[`challenge/Pittsburgh_Checkpoint.cvm`](challenge/Pittsburgh_Checkpoint.cvm) has three nested layers:

1. **Outer `CVM9` Layer:** 9 modules, each with 8 fingerprint-mapped 16-bit registers, 16 memory cells, and an independent 16-opcode permutation over 6-byte words. Inferring each module's physical-to-logical register map and opcode bijection from calibration snapshots and executing all 27 programs produced the token `2b8810c49ae0c9006777d5cf3a5b588e5004806e125e67a5b79ff304282f1de2`, which decrypted and inflated the inner `CVM3` binary (`304,122` bytes, verified SHA-256).
2. **Inner `CVM3` Layer:** An 80-cell byte-reversible VM with XOR-masked/reordered 3-byte instructions (`ASMB` with faults, recovered via majority voting: `src=[1,2,0]`, `masks=[132,248,202]`), an export bus applying both a cell permutation and per-slot XOR masks, and 7 reversible opcodes (`ROL, XOR, XORMIX, MUL, MIX, SWAP, ADD`). Reversing `PROG` from `TERM` yielded the CRC-verified dispatch string `DISPATCH-83A816B536DFDD9B5F1E01B16335DFB5E8C015769C961B9D`.
3. **`ARCV` Chain (Records 1–17, `CVM4` TLV pairs):** Each record decrypted via `SHAKE256("SE" || u32be(seq) || previous_answers_joined_by_LF)` + zlib inflate, containing two puzzles per record (32 total) across records 1–16:
   - **Rec 1:** Weighted CYK Syntax + Coupled Sensors affine/quantized model.
   - **Rec 2:** Postfix Scriptorium + Nonlinear Parity (quadratic GF(2) permutation).
   - **Rec 3:** Rational Refraction ($\mathbb{F}_{65537}$ rational function via RANSAC) + Textile Codec (noisy MTF witness recovery, RLE/MTF/cyclic-BWT inversion, CRC chaining).
   - **Rec 4:** Sheared Codebook (noisy Hamming(7,4) permutation/polarity + bit-plane reassembly) + Feedback Alphabet ($\bmod\,251$ periodic feedback stream).
   - **Rec 5:** Triangular Function (24-bit triangular quadratic GF(2) inversion) + Packed Oracle reversible VM.
   - **Rec 6:** Clockwork Oracle (20-register reversible VM) + Interaction Ghost (pairwise interaction recovery via L1/RANSAC).
   - **Rec 7:** Spectrum Card (dual-tone WAV clock-factor/codebook recovery, alternating `624`/`702`-sample symbol timing, base-32 CRC verification) + Frozen Recurrence (order-11 recurrence mod `65537` with 1 observation fault per trace).
   - **Rec 8:** Physical Instruction Bus (4-byte packed VM) + Halfword Machine (16-bit reversible VM).
   - **Rec 9:** Integer Lifts (exact square-shear inversion) + Adjacent Powers (43-cycle preimage lookup).
   - **Rec 10:** State Echo (Mealy machine inference) + Trellis Echo (3-channel convolutional mask/polarity recovery + Viterbi decoding).
   - **Rec 11:** Noncommuting Operations (per-letter affine cell shear over $\mathbb{F}_{65537}$) + Circular Multiplication (17-tap circulant deconvolution over $\mathbb{F}_{257}$).
   - **Rec 12:** Projection Calc (L1 tomography) + Serial Operators ($\mathbb{F}_{65537}$ affine bijection chain).
   - **Rec 13:** Two Half-Rounds (2-round nibble Feistel inversion) + Interference Spectrum (MILP 4-coloring).
   - **Rec 14:** Network Projection (L1 graph adjacency recovery) + Resonance Kernel (9-tap FIR deconvolution over circularly shifted capture).
   - **Rec 15:** Latent Channel (HMM Viterbi DP with lexicographic tie-breaking) + State Bus (FSM decoding).
   - **Rec 16:** Clockwork Labyrinth (Dial BFS minimum time `94` + exact backward-reachability greedy lexicographic tie-breaking) + Predicate Machine (modulus-conditional VM).
4. **Record 17:** Decrypted directly to `BYPASS_CTF{7h3_8r0k3n_9473_r3m3m83r5}`.

---

## Reproduction

```bash
python3 solve/solve_pitt.py && python3 solve/solve_pitt_cvm3.py && python3 solve/pitt_runner.py
```
