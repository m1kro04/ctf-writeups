# Palimpsest Index

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 250 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Palimpsest_Index.img`](challenge/Palimpsest_Index.img) (`2.25 MiB`) |
| **Solvers** | [`solve/pi_solver.py`](solve/pi_solver.py) |
| **Flag** | `BYPASS_CTF{palimpsest_index_3728eedc6adafdd0ff6359cb547e105e}` |

---

## Challenge Description

> A recovered FEDRA archive holds the last surviving account of a quarantine zone's mysterious collapse.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

**Flag:** `BYPASS_CTF{palimpsest_index_3728eedc6adafdd0ff6359cb547e105e}`

### Solution Summary

1. **Stage 1 — `PALM2` Sector Forensics ([`challenge/Palimpsest_Index.img`](challenge/Palimpsest_Index.img))**
   - Parsed the 512-byte big-endian sectors (`CLK2`, `HIX2`, `PLF2`, `PLV4`, and `PLX4`) and validated per-record trailing CRC32 checksums.
   - Recovered the constant clock offsets for media `0` (`+7876`) and `1` (`+3379`) by consensus over `CLK2`, traced the 24-record `HIX2` hash chain backward from the `PALM2` terminal digest (`2b781b8cce...`), paired jittered `PLF2` fragments `(A || B) XOR prev` against each header SHA-256, and zlib-inflated the `D` records to recover the initial dispatch:
     `DISPATCH-DA1A39E06F54B507FA8DF85514F6775DDE6CC6230B467659`.

2. **Stage 2 — 61-Entry `PLX4`/`PLR4` Chained Archive ([`solve/pi_solver.py`](solve/pi_solver.py))**
   - Reassembled all 61 multi-sector `PLX4` ciphertexts (`domain: "PI"`) and extended the reusable solver engine (`dah_solver.py`) with the 9 new puzzle families (`Trajectory Forge`, `Affine Transport`, `Violet Transit: Curfew Network`, `Mutual Preference`, `Factory Interlock`, `Last Logbook: Anonymous Media`, `Meridian Ash: Broken Datum`, `Single-Pass Itinerary`, `Red Dispatch: Shared Rig`, `Blackout Timetable`, and `Copper Ledger: Split Settlement`).
   - Solved and cryptographically verified all 60 `PLR4` levels (120 records), unlocking terminal Entry 61:
     `BYPASS_CTF{palimpsest_index_3728eedc6adafdd0ff6359cb547e105e}`.

---

## Reproduction

```bash
python3 solve/pi_solver.py
```
