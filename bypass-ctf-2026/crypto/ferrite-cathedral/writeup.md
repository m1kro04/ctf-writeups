# Ferrite Cathedral

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 250 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Ferrite_Cathedral.json`](challenge/Ferrite_Cathedral.json) (`1.42 MiB`) |
| **Solvers** | [`solve/run_ferrite.py`](solve/run_ferrite.py) |
| **Flag** | `BYPASS_CTF{ferrite_cathedral_37dce52831380bc71f42511bdab8c12c}` |

---

## Challenge Description

> Beneath an abandoned hospital lies the sealed transcript of a forgotten Firefly experiment. Its researchers never returned.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

**Flag:** `BYPASS_CTF{ferrite_cathedral_37dce52831380bc71f42511bdab8c12c}`

### Summary
1. **Outer `FC9` Instrument:** In [`challenge/Ferrite_Cathedral.json`](challenge/Ferrite_Cathedral.json), recovered the prime modulus $p = 65539$ from the `bench` congruences (`15/18` valid), recovered the affine `tag` and `export` maps on both streams via pairwise consensus, used Berlekamp-Welch decoding over $\mathbb{F}_{65539}$ to recover $S(x) = P(x) + Q(x)$ (degree 9) and $R(x) = P(x) Q(x)$ (degree 18), extracted $P(x), Q(x)$ via polynomial square root of $S(x)^2 - 4R(x)$, and unpacked the 57-byte seed dispatch (`DISPATCH-25D0FD8734BF3B6409507403047B838CF947AA98237AC0F2`, CRC32 verified).
2. **60-Record Chained Cryptograms (`domain = "FC"`):** Solved all 120 chained sub-challenges across Records 1–60 (adding generic solvers for *Rational Refraction* via Berlekamp-Welch rational reconstruction, *State Echo* Mealy machine inference, *Two Half-Rounds*, *Lane Permutation*, *Differential Stream*, *Split Codeword*, *Feedback Cell*, *Locked Circuit: Clockwork Labyrinth* via Dial's Dijkstra + backward lexicographic reconstruction, *Sable Grammar: Fractured Dialects* morphological induction, *Black Pendulum: Phantom Clock* exact reverse-time mechanics, and *Congruence Matrix* via per-modulus RANSAC + CRT alongside the existing library) to decrypt Record 61 and obtain the flag.

---

## Reproduction

```bash
python3 solve/run_ferrite.py
```
