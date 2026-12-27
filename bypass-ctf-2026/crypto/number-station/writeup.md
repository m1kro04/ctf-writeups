# number station

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 200 |
| **Author** | `Jack Sparrow` |
| **Challenge File** | [`challenge/beacon.json`](challenge/beacon.json) (`467 B`) |
| **Solvers** | [`solve/solve_beacon.py`](solve/solve_beacon.py) |
| **Flag** | `BYPASS_CTF{sm00th_ord3rs_sp1ll_th3_wh0le_s3cr3t}` |

---

## Challenge Description

> An old transmitter still broadcasts on a dead frequency. Every cycle it repeats the same three numbers and a burst of static: a modulus, a generator, and a public value from a Diffie-Hellman exchange nobody ever finished. Whoever set up that beacon never rotated the modulus. Whoever picked it never checked what it was made of.
>
> Find the private value behind the public one. The static decodes with it.
> beacon.json
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Flag
`BYPASS_CTF{sm00th_ord3rs_sp1ll_th3_wh0le_s3cr3t}`

### Solution
1. **Smooth group order in [`challenge/beacon.json`](challenge/beacon.json)**:
   - The 525-bit modulus $p$ is prime, but $p - 1$ is 34-bit smooth, factoring completely into $2$ and sixteen 30–34-bit primes:
     $$p - 1 = 2 \cdot 904898101 \cdot 2455863073 \cdot 3786465197 \cdot 3914599631 \cdot 4609161301 \cdot 5689296659 \cdot 7174665863 \cdot 8354868023 \cdot 8579525827 \cdot 8712499427 \cdot 10288003463 \cdot 12819100267 \cdot 14484115433 \cdot 15109127641 \cdot 15815676271 \cdot 17070904247$$
2. **Pohlig–Hellman + Baby-Step Giant-Step**:
   - Computing the discrete logarithm of $A \equiv 2^a \pmod p$ in each prime-order subgroup via BSGS and combining with CRT recovers the exact private exponent:
     `a = 21780433637965628836084848596627405323855816698082972782865722890555319278921894231822207972962053786162564535038237524613241337666954674896953392010511879556`
3. **Decrypting `flag_ciphertext`**:
   - Decrypting `flag_ciphertext` with AES-128-CTR (initial counter `0`, empty nonce) using key `SHA-256(a.to_bytes(66, "big"))[:16]` yields:
     `BYPASS_CTF{sm00th_ord3rs_sp1ll_th3_wh0le_s3cr3t}`

---

## Reproduction

```bash
python3 solve/solve_beacon.py
```
