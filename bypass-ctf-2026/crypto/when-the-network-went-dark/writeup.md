# When the Network Went Dark

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/when_the_network_went_dark.zip`](challenge/when_the_network_went_dark.zip) (`160.8 KiB`) |
| **Solvers** | [`solve/build_crt_lattice.py`](solve/build_crt_lattice.py), [`solve/finish_solve.py`](solve/finish_solve.py), [`solve/lll_fast.cpp`](solve/lll_fast.cpp), [`solve/lll_mpfr.cpp`](solve/lll_mpfr.cpp) |
| **Flag** | `BYPASS{the_infection_outlived_the_network_bb44fd920c4bb893a5893dbd70065310}` |

---

## Challenge Description

> Decades after the outbreak, an abandoned FEDRA relay network continues to transmit fragmented recordings. The operators are long gone, but something within the corrupted signals has survived.
>
> Flag format: BYPASS{...}

---

## Technical Analysis & Solution

**Flag:** `BYPASS{the_infection_outlived_the_network_bb44fd920c4bb893a5893dbd70065310}`

### Solution Summary

From `cordyceps.py` and `recovered_signal.json`, each capture $i \in \{0, \dots, 11\}$ modulo prime $q_i \in [8191, 8287]$ provides 132 rows of
$$b_t \equiv a_t S_i + g_t H[t] E_i \pmod{q_i}$$
omitting 12 disjoint row indices $O_i \subset \{0, \dots, 143\}$, where $H \in \mathbb{Z}^{144 \times 13}$ is shared across all captures.

1. **CRT Primal Lattice Construction** ([`solve/build_crt_lattice.py`](solve/build_crt_lattice.py)):
   - Dividing each row by $g_t \pmod{q_i}$ and padding the 12 omitted coordinates $O_i$ with unit vectors yields a 56-dimensional subspace $\widehat{V}_i \subset \mathbb{F}_{q_i}^{144}$ containing $H \beta \bmod q_i$ whenever $\beta \in \operatorname{col}(E_i) \pmod{q_i}$.
   - Intersecting all 12 modular subspaces via CRT modulo $Q = \prod_{i=0}^{11} q_i$ (157 bits) gives a 144-dimensional integer lattice $\widehat{L}_{(12)}$ of determinant $Q^{88}$ containing the 13-dimensional planted sublattice $H \cdot \Lambda_{(12)}(E)$ of determinant $\operatorname{vol}(H) \cdot Q^7$.
   - While a single capture has no separation between planted and random vectors, combining all 12 primes creates a large spectral gap ($\log_2 \text{GH}_{\text{planted}} \approx 88.3$ vs $\log_2 \text{GH}_{\text{quotient}} \approx 97.6$).

2. **High-Precision LLL Reduction** ([`solve/lll_fast.cpp`](solve/lll_fast.cpp)):
   - Running incremental 448-bit MPFR LLL ($\delta = 0.75$) on the reversed HNF basis cleanly separated all 13 planted vectors (`log2 ||b||` in `[88.55, 89.06]`) from the remaining 131 basis vectors (`log2 ||b|| >= 102.75`), a ~14-bit gap.

3. **Saturation, Strain Separation, and Decryption** ([`solve/finish_solve.py`](solve/finish_solve.py)):
   - Saturating the 13 short vectors over $\mathbb{Z}^{144}$ recovered an exact basis $B_H$ of $\mathcal{L}_H = \operatorname{col}_{\mathbb{Q}}(H) \cap \mathbb{Z}^{144}$ (with denominator $D = 262008$).
   - Solving $[\tilde{A}_i \mid B_{H, I_i}] [S_i; \tilde{E}_i] \equiv \tilde{B}_i \pmod{q_i}$ succeeded with zero residual across all 12 captures, yielding exact `S_0..S_11`.
   - Running LLL on the 13-dimensional lattice $\mathcal{L}_H$ immediately isolated all 6 primary strains ($\ell_2$-norm $16.1$–$17.7$, entries in $\{-2,-1,0,1,2\}$), verified by their 6-cycle Hadamard products and cubic product lying inside $\operatorname{col}(H)$.
   - Deriving `key = encode_key(matrices, strains)` matched the HMAC-SHA256 tag `2e7751605819afdadd6cc4081660f30bb0e2e9bd89b54ea72625c6c97cb7cc40` and decrypted the flag.

---

## Reproduction

```bash
unzip -o challenge/when_the_network_went_dark.zip -d solve/ && python3 solve/build_crt_lattice.py && g++ -O3 solve/lll_fast.cpp -lmpfr -lgmp -o solve/lll_fast && ./solve/lll_fast && python3 solve/finish_solve.py
```
