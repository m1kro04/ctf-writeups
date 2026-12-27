# Jackson Gatekeeper

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Jackson_Gatekeeper.bin`](challenge/Jackson_Gatekeeper.bin) (`217.9 KiB`) |
| **Solvers** | [`solve/solve_common.py`](solve/solve_common.py) |
| **Flag** | `BYPASS_CTF{7h3_l47ch_k3p7_175_pr0m153}` |

---

## Challenge Description

> The control unit from Jackson’s old gate has stopped responding to its operators. Its surviving diagnostics include examples of the controller interpreting unfamiliar instructions. Tommy believes the device stored more than the usual entry and exit records; restoring its intended program behavior may reveal what it remembered.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

The flag is:

`BYPASS_CTF{7h3_l47ch_k3p7_175_pr0m153}`

### Solution Summary

[`challenge/Jackson_Gatekeeper.bin`](challenge/Jackson_Gatekeeper.bin) consists of a `JGATE4\x00` header, a 4-byte little-endian JSON length (`215872`), the JSON specification/notebook, and `7200` trailing bytes of bytecode.

1. **Stage 0 (`JGATE4` stack VM):** Each of the 5 modules has an independent permutation of 16 opcodes over 16-bit unsigned words. Matching single-step calibration before/after `[stack, registers, pc]` triples uniquely identified all 16 opcodes per module. Executing all 20 programs (4 per module) and hashing the compact JSON of terminal triples produced the native token (`36a03859e1ba77603d20912c10459768954a942d8751f89c2588959d49616e21`), unlocking Notebook Page 1 via the HMAC-SHA256 CTR + zlib stream cipher.
2. **Sealed Field Notes (Pages 1–20):** Each decrypted note's canonical answer keyed the next record in sequence (all verified by each page's SHA-256 digest):
   - **Pages 1, 3, 14, 15, 20:** Reversible register VMs with unknown opcode permutations (and, on pages 1/3/20, unknown export bus permutations or XOR-masked/reordered instruction fields with faulty assembler rows) solved via untouched-register invariance, majority voting, permutation search, and reverse execution.
   - **Pages 2, 9:** Mealy/FSM transition-table inference (using trusted first emissions + majority voting over noisy second emissions on page 2) and stream decoding.
   - **Pages 4, 5:** Sparse-error linear tomography and graph adjacency recovery via L1 minimization (`scipy.optimize.linprog`), plus majority-voted bus permutation recovery.
   - **Page 6:** Quadratic ANF recovery of an 8-bit Boolean permutation from noisy samples via randomized GF(2) elimination (ISD/RANSAC).
   - **Page 7:** Postfix 8-bit calculator operator recovery with 5 faulty calibration traces.
   - **Page 8:** Minimum-cost 4-coloring with lexicographic tie-breaking solved via MILP (`scipy.optimize.milp`).
   - **Pages 10, 11, 13:** Inversion of modular linear/affine maps over $\mathbb{F}_{65537}$ and exact bigint shear updates.
   - **Page 12:** 32-bit permutation + XOR mask recovery under single-bit probe faults.
   - **Page 16:** Backward fixed-point mechanics integration over bounded `(d, final_v)` and sensor parameter/outlier recovery.
   - **Page 17:** Dual-instrument affine model recovery (separating the genuine model from A's majority decoy model via RANSAC + B's quantized consistency).
   - **Page 18:** Reversible radius-1 circular cellular automaton rule (`80`) and export rotation (`2`) recovery, rewound `3612` steps.
   - **Page 19:** Weighted binary CYK parsing minimizing cost (`181`) then lexicographic tree serialization.
3. **Page 21:** Decrypting record 21 with Page 20's answer (`32c34bab76f620f51ce1a8ba7446ba80`) yielded the verified plaintext flag `BYPASS_CTF{7h3_l47ch_k3p7_175_pr0m153}`.

---

## Reproduction

```bash
python3 solve/solve_common.py
```
