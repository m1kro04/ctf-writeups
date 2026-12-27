# Forbidden Signal

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 150 |
| **Author** | `Jack Sparrow` |
| **Challenge File** | [`challenge/transmissions.json`](challenge/transmissions.json) (`432` B) |
| **Solver** | [`solve/solve_forbidden_signal.py`](solve/solve_forbidden_signal.py) |
| **Flag** | `BYPASS_CTF{053407e2800721e405e47803e978b8a6}` |

---

## Challenge Description

> A checkpoint radio authenticator signs patrol logs with **AES-GCM**, but every transmission reuses the **same nonce**. Two signed logs have been captured. Recover the valid authentication tag for the target AAD and ciphertext (`target_aad` / `target_ct`).
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`json`, `pycryptodome` / `Crypto.Cipher.AES`)**:
  - Pure-Python bit-reflected $\text{GF}(2^{128})$ field arithmetic (`gf_mul`, `gf_pow`, `gf_inv`) and `GHASH` evaluator in [`solve/solve_forbidden_signal.py`](solve/solve_forbidden_signal.py).
  - **`Crypto.Cipher.AES` (PyCryptodome):** Used strictly as an offline oracle to cross-validate our hand-written `GHASH` implementation and $\text{GF}(2^{128})$ multiplication against a known key/nonce/AAD/plaintext vector before solving the challenge.

---

## Step 1 — Inspecting the Captured Transmissions

[`challenge/transmissions.json`](challenge/transmissions.json) provides two messages authenticated under the same 96-bit nonce (`9b923edfaf5abc4ebfcdbe5e`) plus a third target payload:

| Field | Value | Notes |
| --- | --- | --- |
| `nonce` | `9b923edfaf5abc4ebfcdbe5e` | 12 bytes (96-bit standard GCM IV) |
| `aad1`, `aad2` | `""` | Both empty (`0` bits) |
| `ct1` | `627085b9e9348f46961cdae50e158384` | 16 bytes (1 block) |
| `tag1` | `1108326fbadd057297973b50563d8022` | 16 bytes |
| `ct2` | `627085b9e9348f46961cdae50e158084` | 16 bytes (`ct1 ^ ct2 = 0x300`) |
| `tag2` | `9c5b20f3569e9896681a71f9685f8eb7` | 16 bytes |
| `target_aad` | `636865636b706f696e742d636c6561722d7369676e616c` | ASCII `checkpoint-clear-signal` (23 bytes -> padded to 2 blocks) |
| `target_ct` | `a5a5f1c8f55daa17...9a6629fb` | 48 bytes (3 blocks) |

---

## Step 2 — Mathematical Analysis (AES-GCM Nonce-Reuse / Forbidden Attack)

In AES-GCM (NIST SP 800-38D), the 128-bit authentication tag is computed as:

$$T = \text{GHASH}_H(\text{AAD}, C) \oplus S, \qquad S = E_K(J_0), \quad J_0 = \text{nonce} \parallel \text{0x00000001}$$

where $H = E_K(0^{128})$ is the secret authentication subkey and $\text{GHASH}_H$ evaluates a polynomial over $\text{GF}(2^{128})$ with reduction polynomial $x^{128} + x^7 + x^2 + x + 1$:

$$\text{GHASH}_H(X_1, \dots, X_n) = \bigoplus_{i=1}^{n} X_i \cdot H^{n + 1 - i}$$

The input blocks consist of zero-padded 16-byte AAD blocks, followed by zero-padded 16-byte ciphertext blocks, followed by the 128-bit length block $\text{len}_{64}(\text{AAD}) \parallel \text{len}_{64}(C)$ (in bits, big-endian).

### Cancelling the Blinding Mask $S$ and Length Term
Because both captured messages share the same nonce (so $S$ is identical), empty AAD, and identical ciphertext length ($128$ bits, so $L = \text{0x00..0080}$ is identical):

$$T_1 = C_1 \cdot H^2 \oplus L \cdot H \oplus S, \qquad T_2 = C_2 \cdot H^2 \oplus L \cdot H \oplus S$$

XORing the two equations eliminates both $S$ and $L \cdot H$ simultaneously:

$$T_1 \oplus T_2 = (C_1 \oplus C_2) \cdot H^2 \implies H^2 = (T_1 \oplus T_2) \cdot (C_1 \oplus C_2)^{-1} \pmod{\text{GF}(2^{128})}$$

Since $C_1 \oplus C_2 = \text{0x300} \ne 0$, it is invertible in $\text{GF}(2^{128})$ via Fermat's Little Theorem: $a^{-1} = a^{2^{128} - 2}$.

### Unique Square Root via Frobenius Automorphism
Because $\text{GF}(2^{128})$ has characteristic 2, squaring ($x \mapsto x^2$) is a field automorphism of order 128 ($x^{2^{128}} = x$). Therefore every element has a **unique** square root computed simply by squaring 127 times:

$$H = (H^2)^{2^{127}}$$

Once $H$ is recovered, we recover the nonce mask $S$ from both messages independently as a self-consistency check:

$$S = T_1 \oplus \text{GHASH}_H(\text{AAD}_1, C_1) \stackrel{?}{=} T_2 \oplus \text{GHASH}_H(\text{AAD}_2, C_2)$$

and finally forge the target authentication tag directly:

$$T_{\text{target}} = \text{GHASH}_H(\text{target\_aad}, \text{target\_ct}) \oplus S$$

---

## Step 3 — Critical Pitfall: Bit-Reflected Identity in $\text{GF}(2^{128})$

NIST SP 800-38D uses a **bit-reflected** (MSB-first polynomial coefficient) encoding where bit 127 (`0x80000000000000000000000000000000`, `1 << 127`) represents the polynomial $1$ and reduction uses `R = 0xE1000000000000000000000000000000`.

- **Why validation mattered:** Initializing `gf_pow` with `r = 1` instead of `IDENTITY = 1 << 127` silently produces wrong inverses (because integer `1` represents $x^{127}$, not $1$!) and yields $S_1 \ne S_2$.
- Setting `IDENTITY = 1 << 127` and validating our `ghash()` function against PyCryptodome's `AES.MODE_GCM` guaranteed exact compliance before running on `transmissions.json`.

---

## Step 4 — Recovered Intermediate Values & Flag

Running [`solve/solve_forbidden_signal.py`](solve/solve_forbidden_signal.py) yields:

| Parameter | Value |
| --- | --- |
| `ct1 ^ ct2` | `0x00000000000000000000000000000300` |
| `tag1 ^ tag2` | `0x8d53129cec439de4ff8d4aa93e620e95` |
| $H^2$ | `0x9e583bf673d5d4185a806e244f7009ac` |
| $H = E_K(0^{128})$ | `0xe2032769e3f7a4366054554d6d02e010` |
| $S = E_K(J_0)$ (from msg 1 & msg 2) | `0x16c50c5ddd77686e7710f2d7c3f07bf1` (exact match) |
| Forged Tag | `053407e2800721e405e47803e978b8a6` |

---

## Reproduction

```bash
python3 solve/solve_forbidden_signal.py
```

Output:
```text
H          = 0xe2032769e3f7a4366054554d6d02e010
S = E(J0)  = 0x16c50c5ddd77686e7710f2d7c3f07bf1
target_aad = checkpoint-clear-signal
FLAG       = BYPASS_CTF{053407e2800721e405e47803e978b8a6}
```
