# VANTAGE

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 200 |
| **Author** | `devjr` |
| **Challenge Files** | [`challenge/cipher.py`](challenge/cipher.py) (`2,577` B), [`challenge/output.txt`](challenge/output.txt) (`297` B) |
| **Solver** | [`solve/solve_vantage.py`](solve/solve_vantage.py) |
| **Flag** | `BYPASS_CTF{4ff1n3_c1ph3r_f4k3_sb0x_l1n34r_br34k_129_qu3r13s}` |

---

## Challenge Description

> VANTAGE is a 128-bit block cipher with an 8-bit S-box, a $\text{GF}(2^8)$ MDS diffusion layer, and a 10-round key schedule operating in CTR mode. One encrypted transmission was captured in `output.txt`; its 16-byte ASCII header (`vantage-markets:`) is public. Recover the rest of the plaintext without knowing the random master key.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`re`, importing `SBOX` and `diffuse` directly from [`challenge/cipher.py`](challenge/cipher.py))**:
  - No external cryptographic libraries are needed because the entire 10-round SPN collapses into an $\mathbb{F}_2$-affine transformation whose linear part $L^{10}$ is completely key-independent.

---

## Step 1 — Analyzing the Cipher Specification

Inspecting [`challenge/cipher.py`](challenge/cipher.py) shows a 10-round Substitution-Permutation Network (SPN) used in CTR mode:

```python
SBOX = [ _rotl8(gmul(x, 0x03), 1) for x in range(256) ]
MDS  = (2,3,1,1, 1,2,3,1, 1,1,2,3, 3,1,1,2)   # AES MixColumns matrix over GF(2^8)

def encrypt_block(master, block):
    s = [ s[i] ^ round_key(master, 0)[i] for i in range(16) ]
    for r in range(1, 11):
        s = [ SBOX[b] for b in s ]
        s = diffuse(s)
        s = [ s[i] ^ round_key(master, r)[i] for i in range(16) ]
    return bytes(s)
```

In [`challenge/output.txt`](challenge/output.txt):
- `nonce` = `7c7d270478f4b00bbab4afb4` (12 bytes)
- `cipher` = `76` bytes (`4` full 16-byte blocks + `1` partial 12-byte block)

---

## Step 2 — The Core Vulnerability: Completely Linear S-Box

A secure SPN relies on a **nonlinear** S-box (such as AES's multiplicative inverse in $\text{GF}(2^8)$) to prevent algebraic collapse across rounds. Here, however, `SBOX` omits inversion entirely:

$$\text{SBOX}(x) = \text{ROTL}_8(x \cdot_{\text{GF}(2^8)} \text{0x03},\, 1)$$

1. Multiplication by the constant `0x03` in $\text{GF}(2^8)$ is $\mathbb{F}_2$-linear: $(x \oplus y) \cdot 3 = (x \cdot 3) \oplus (y \cdot 3)$.
2. Bit rotation $\text{ROTL}_8(\cdot, 1)$ is a permutation of bits, hence $\mathbb{F}_2$-linear.
3. Consequently, $\text{SBOX}(x \oplus y) = \text{SBOX}(x) \oplus \text{SBOX}(y)$ and $\text{SBOX}(0) = 0$.
4. The `diffuse` layer applies AES MixColumns (linear combinations over $\text{GF}(2^8)$), which is also $\mathbb{F}_2$-linear.

Therefore, each unkeyed round $L(s) = \text{diffuse}(\text{SBOX}(s))$ is strictly $\mathbb{F}_2$-linear:

$$L(a \oplus b) = L(a) \oplus L(b)$$

---

## Step 3 — Algebraic Collapse & Keyless CTR Decryption

Pushing every round key XOR through the remaining linear layers shows that the entire 10-round block cipher is purely **$\mathbb{F}_2$-affine**:

$$E_K(p) = L^{10}(p) \oplus C(K)$$

where $C(K) = L^{10}(rk_0) \oplus L^9(rk_1) \oplus \dots \oplus rk_{10}$ depends **only** on the secret master key $K$ and never on the input block $p$.

For any two CTR input blocks $\text{in}_0 = \text{nonce} \parallel 0$ and $\text{in}_i = \text{nonce} \parallel i$, XORing their keystream blocks completely eliminates the unknown constant $C(K)$:

$$\text{ks}_i \oplus \text{ks}_0 = E_K(\text{in}_i) \oplus E_K(\text{in}_0) = L^{10}(\text{in}_i \oplus \text{in}_0)$$

Because Block 0's plaintext is the known 16-byte public header `vantage-markets:`, we recover $\text{ks}_0$ immediately:

$$\text{ks}_0 = C_0 \oplus \text{"vantage-markets:"}$$

and then compute every subsequent keystream block $\text{ks}_i$ ($i = 1, 2, 3, 4$) with zero knowledge of the master key (not even needing 129 oracle queries as hinted by the flag's tongue-in-cheek name):

$$\text{ks}_i = \text{ks}_0 \oplus L^{10}(\text{in}_i \oplus \text{in}_0), \qquad P_i = C_i \oplus \text{ks}_i$$

---

## Reproduction

```bash
python3 solve/solve_vantage.py
```

Output:
```text
nonce : 7c7d270478f4b00bbab4afb4
cipher: 76 bytes
plain : vantage-markets:BYPASS_CTF{4ff1n3_c1ph3r_f4k3_sb0x_l1n34r_br34k_129_qu3r13s}
```
