# The Last Ration

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/the_last_ration.zip`](challenge/the_last_ration.zip) (`56.3 KiB`) |
| **Solvers** | [`solve/build_lattice.py`](solve/build_lattice.py), [`solve/decrypt_check.py`](solve/decrypt_check.py), [`solve/ultra_lll.cpp`](solve/ultra_lll.cpp) |
| **Flag** | `BYPASS{the_last_ration_off_western_avenue_8d168f7023313690cb5ae2066e48d87c}` |

---

## Challenge Description

> Salt Lake's quarantine zone has fallen silent. Three dispatchers left behind conflicting ration records, and the final shipment never arrived. Hidden among their discrepancies lies the last surviving transmission.
>
> Flag format: BYPASS{...}

---

## Technical Analysis & Solution

Solved **The Last Ration** from [`challenge/the_last_ration.zip`](challenge/the_last_ration.zip).

### Flag
```
BYPASS{the_last_ration_off_western_avenue_8d168f7023313690cb5ae2066e48d87c}
```

### Summary of Solution

1. **Recovering ticket correspondences via cross-ratios ([`solve/build_lattice.py`](solve/build_lattice.py)):**
   Each dispatcher applies an independent Möbius transformation $f_i \in \mathrm{PGL}_2(\mathbb{F}_{2^{31}-1})$ to 64 shared core labels plus 8 dispatcher-local labels, then shuffles them. Since projective transformations preserve cross-ratios, we matched cross-ratios of 4-tuples from dispatcher 0 against pairs $(y_1, y_2)$ in dispatchers 1 and 2 to recover $g_{01} = f_1 \circ f_0^{-1}$ and $g_{02} = f_2 \circ f_0^{-1}$:
   - $g_{01} = (783500840, 85455626, 1331284604, 712215834)$ (64 matches)
   - $g_{02} = (1339979995, 1549491066, 139724000, 2079785344)$ (64 matches)
   
   The intersection uniquely identifies the 64 shared core tickets, and sorting them by their dispatcher-0 alias directly gives `original_order`.

2. **Joint modular lattice across all three dispatchers:**
   For each shared ticket's 2-byte word $(w_0, w_1) \in [0,255]^2$, the three interpretations in `salt_lake.py` are affine linear functions of $(w_0, w_1)$:
   - Dispatcher 0: $w_0 + 256 w_1$
   - Dispatcher 1: $256 w_0 + w_1$
   - Dispatcher 2: $w_0 - 256 w_1 + 65280$

   While each dispatcher individually is underdetermined (26 receipts of ~43 leaked bits vs. 72 × 16 = 1152 secret bits), combining all 78 truncated receipts yields a 231-dimensional Kannan-embedded lattice (128 centered core byte variables, 24 centered 16-bit local balances, 78 centered truncation errors of 16–20 bits, and 1 embedding coordinate) with all variables balanced to half-width $2^{19}$. This gives $\mathrm{GH} / \|v\| \approx 267.3$, making the secret vector recoverable with LLL.

3. **Lattice reduction & decryption ([`solve/ultra_lll.cpp`](solve/ultra_lll.cpp), [`solve/decrypt_check.py`](solve/decrypt_check.py)):**
   Running a two-stage C++ LLL solver (Stage 1: double-double GSO with exact 320-bit MPFR refreshes at $\delta = 0.75$ in ~79s; Stage 2: `int64_t`/`double` at $\delta = 0.99$ in ~4.9s) recovered the exact secret vector in row 0. All 78 truncated receipts and the HMAC-SHA256 `seal` verified identically, decrypting the flag via SHAKE-256.

---

## Reproduction

```bash
unzip -o challenge/the_last_ration.zip -d solve/ && python3 solve/build_lattice.py && g++ -O3 solve/ultra_lll.cpp -lmpfr -lgmp -o solve/ultra_lll && ./solve/ultra_lll && python3 solve/decrypt_check.py
```
