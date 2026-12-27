# The Breath we lost

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 100 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/The_Breath_We_Lost.zip`](challenge/The_Breath_We_Lost.zip) (`3.04 MiB`) |
| **Solvers** | [`solve/solve.py`](solve/solve.py) |
| **Visual Evidence** | [`assets/xor_bit0.png`](assets/xor_bit0.png) |
| **Flag** | `BYPASS_CTF{endure_and_survive}` |

---

## Challenge Description

> The quarantine ward was abandoned before its final patients could be evacuated. Four radiographs remained in the archive, alongside an unfamiliar transmission.
>
> The last researcher left behind a note:
>
> "The vocabulary is not on any single plate. Ignore what the eye can see. Even the smallest traces can cancel one another out."
>
> The surviving transmission reads:
>
> bat yak pin ape sun sun rut cup tin fin den elm net dew urn rag elm rut ash net dew rut sap urn rag vet ivy vet elm lid
>
> Recover the missing vocabulary and decipher the transmission.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

Solved **The Breath we lost** from [`challenge/The_Breath_We_Lost.zip`](challenge/The_Breath_We_Lost.zip).

### Flag
```
BYPASS_CTF{endure_and_survive}
```

### Summary of Solution
1. Extracted `Patient_01.png`–`Patient_04.png` (four 1024×1024 RGB radiographs).
2. XORed the least significant bit (bit 0) across all four images (`(img1 ^ img2 ^ img3 ^ img4) & 1`), revealing the hidden **Quarantine Field Lexicon** image ([`assets/xor_bit0.png`](assets/xor_bit0.png)), which maps each 3-letter token to a case-sensitive character (`bat=B`, `yak=Y`, `pin=P`, `ape=A`, `sun=S`, `rut=_`, `cup=C`, `tin=T`, `fin=F`, `den={`, `lid=}`, `elm=e`, `net=n`, `dew=d`, `urn=u`, `rag=r`, `ash=a`, `sap=s`, `vet=v`, `ivy=i`, etc.).
3. Decoded the 30-token transmission left-to-right to obtain `BYPASS_CTF{endure_and_survive}`.

## Visual Evidence

![xor_bit0.png](assets/xor_bit0.png)

---

## Reproduction

```bash
python3 solve/solve.py
```
