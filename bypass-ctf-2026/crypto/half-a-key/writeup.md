# Half a key

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 150 |
| **Author** | `Jack Sparrow` |
| **Challenge File** | [`challenge/leak.json`](challenge/leak.json) (`650 B`) |
| **Solvers** | [`solve/solve.py`](solve/solve.py) |
| **Flag** | `BYPASS_CTF{c0ppersm1th_sees_th3_h4lf_y0u_h1d}` |

---

## Challenge Description

> A courier's keybox uses RSA-1024 to wrap a radio key. During a supply raid you recovered the public modulus, the public exponent, the wrapped (encrypted) key material, and a damaged copy of the private prime p -- the top bits survived, the bottom bits did not.
>
> You do not have the whole prime. You do not need the whole prime.
>
> Factor the modulus, recover the key, and read what it protects.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Solution — *Half a key*

1. **Inspect [`challenge/leak.json`](challenge/leak.json):**
   - `N`: 1023-bit RSA modulus ($N = p \cdot q$, with 512-bit primes)
   - `e`: `65537`
   - `p_high_bits_known`: top 312 bits of $p$, with the bottom `unknown_bits = 200` bits zeroed ($p = \tilde{p} + x$, $0 \le x < 2^{200}$)
   - `flag_ciphertext`: 45-byte hex ciphertext

2. **Factor $N$ via Coppersmith's method (Howgrave-Graham):**
   Since $200 < 256 \approx \frac{1}{4}\log_2 N$, we are well within Coppersmith's $N^{1/4}$ bound. Constructing the 8×8 shift lattice ($m = 4, t = 4$) for $f(x) = x + \tilde{p}$ modulo $p^m$ with bound $X = 2^{200}$, reducing with exact integer LLL, and finding the real root of the shortest reduced polynomial recovers the missing low bits:
   - $x = \text{614536646317710055448007604011020257642502632855452107806323}$ (199 bits)
   - $p = \tilde{p} + x = \text{7212671156148854390667666473692023028287141217499783485378228203843011996401424340187910658974795104993055376879863324909536799760528032372841936910161523}$
   - $q = N / p = \text{9597310277644294605369627293700357909280038800007026412245713021451478126083150297220683490628224582372949131288515376852952526656255410359977719912587069}$

3. **Decrypt `flag_ciphertext`:**
   Decrypting `flag_ciphertext` with **AES-128-CTR** using `key = p.to_bytes(64, "big")[:16]` and an all-zero 128-bit initial counter yields the plaintext flag directly:

**Flag:**
```
BYPASS_CTF{c0ppersm1th_sees_th3_h4lf_y0u_h1d}
```

---

## Reproduction

```bash
python3 solve/solve.py
```
