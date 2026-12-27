# Ashen Testament

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Ashen_Testament.img`](challenge/Ashen_Testament.img) (`2.21 MiB`) |
| **Solvers** | [`solve/answers.json`](solve/answers.json), [`solve/harness.py`](solve/harness.py), [`solve/run.py`](solve/run.py), [`solve/solvers.py`](solve/solvers.py) |
| **Flag** | `BYPASS_CTF{ashen_testament_f2bb92ca22d2d6683f745cf3da6b7e86}` |

---

## Challenge Description

> The last surviving storage volume from a burned FEDRA records office has been pulled from the rubble. Its final account was never filed.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

**Flag:** `BYPASS_CTF{ashen_testament_f2bb92ca22d2d6683f745cf3da6b7e86}`

### Summary of Analysis

[`challenge/Ashen_Testament.img`](challenge/Ashen_Testament.img) (4,530 × 512-byte sectors) contains a two-part custom forensic container:

1. **Part 1 — `ASHN2` volume (sectors 0–1338):**
   - Sector 0 specifies big-endian records with trailing CRC32 (`CLK2`, `HIX2`, `PLF2`) and stores the terminal SHA-256 hash (`d476099a...0f88`) of a 24-record chain (`seq = 0..23`).
   - Robust clock calibration from the 30 `CLK2` records gave constant local offsets `+4311` (medium 0) and `+6340` (medium 1).
   - Tracing the `HIX2` chain backward from the terminal hash to the zero root and matching CRC-valid `PLF2` fragment pairs within ±3 ticks recovered the three `D` zlib chunks, inflating to the initial dispatch key:
     `DISPATCH-84FB9CCE9CC18DAB6F7C19E1EE1869C4F111ABEA6723CC54`

2. **Part 2 — `PLV4` / `PLX4` 55-stage chain (sectors 1339–4529):**
   - Sectors 1339–1340 hold the `PLV4` JSON manifest describing 55 `PLX4` streams (2,664 CRC-valid sectors, 225 corrupt decoys). Each stage `sequence` is decrypted by XOR with `SHAKE256("AT" || sequence:u32be || previous_answers_utf8)` and zlib-inflated into a `PLR4` bundle of 2 forensic/algorithmic records (stages 1–54), whose LF-joined canonical answers unlock the next stage.
   - All 94 distinct record families across stages 1–47 (audio/DSP demodulation, error-correcting codes, De Bruijn assembly, finite-field/rational algebra with outliers, GF(2) lattices, reversible VMs, Mealy machines, MILP/QAP/Nonogram/TSP/constrained routing, BMP/PPM forensics, and parallel-corpus morphology) were implemented in [`solve/solvers.py`](solve/solvers.py) and orchestrated via [`solve/harness.py`](solve/harness.py) and [`solve/run.py`](solve/run.py).
   - Stages 48–54 automatically resolved using the generalized solvers, unlocking terminal Stage 55 with the verified UTF-8 flag:
     `BYPASS_CTF{ashen_testament_f2bb92ca22d2d6683f745cf3da6b7e86}`

---

## Reproduction

```bash
python3 solve/run.py
```
