# Greyhaven: The Last Evacuation

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 150 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/Greyhaven_The_Last_Evacuation.zip`](challenge/Greyhaven_The_Last_Evacuation.zip) (`436.3 KiB`) |
| **Solvers** | [`solve/solve.py`](solve/solve.py) |
| **Flag** | `BYPASS_CTF{RUN-19B7067568_ACK-59B72360AA_AK-6D62D1450D_CL-0B39B69950}` |

---

## Challenge Description

> The quarantine zone of Greyhaven fell silent on September 17, 2034.
>
> In the final hours before its collapse, an evacuation register was transmitted through the last operational relay. When the survivors returned, the original records were missing, and the recovered copies contradicted one another.
>
> Thirteen collections of digital evidence remain scattered across abandoned systems. Reconstruct the events, distinguish authentic records from misleading artifacts, and uncover what really survived the evacuation.
>
> Not everything that survived can be trusted.
>
> Answer the four investigation questions provided in the README to reconstruct the flag.
>
> Flag format: BYPASS_CTF{part1_part2_part3_part4}

---

## Technical Analysis & Solution

### Flag

`BYPASS_CTF{RUN-19B7067568_ACK-59B72360AA_AK-6D62D1450D_CL-0B39B69950}`

---

### Investigation Summary

Starting from [`challenge/Greyhaven_The_Last_Evacuation.zip`](challenge/Greyhaven_The_Last_Evacuation.zip), five dispatches fall in the incident window (`2034-09-17T19:28:55Z`–`19:29:20Z`) with seal suffix `7C2F`:

- `DS-5F9AC5009D` — `VOIDED` in Evidence 01 (disqualified).
- `DS-B673230C96` — `NORTH` gate (out of scope; incident requires `WEST` gate).
- `DS-A6FFD1072B` — reaches local recorder commit (`R0020.REC`), but has no `COMMITTED` transaction in Evidence 09 (only `STAGED` and `ROLLED_BACK`).
- `DS-9B021E7D45` — reaches Evidence 13 (`MAN-3EC1B292DB`), but both candidate closures (`CL-3A8209BA83`, `CL-4991D1E699`) have `GATE_REVIEW` `WITHDRAWN`.
- **`DS-224E33C1DD`** — the unique in-scope `WEST` / `EVACUATION` / `ISSUED` dispatch (`19:29:07Z`, seal `QZ-C835B-7C2F`) with a complete, accepted chain across all 13 collections:

| Stage | Evidence | Key Verified Values |
|---|---|---|
| 01 | Dispatch register | `DS-224E33C1DD`, `2034-09-17T19:29:07Z`, `WEST`, `EVACUATION`, `QZ-C835B-7C2F`, `ISSUED` |
| 02 | Access control | Session `SS-F30D92BCCF` on `W-1642`, active badge `BD-0E3521`, `GRANTED` + `VERIFIED` at `19:29:19Z` |
| 03 | Workstation journal | `W-1642` offset `-42s` (`local_minus_utc`, `LOCKED`); `EXPORT_COMMIT` at local `19:29:07` → `19:29:49Z` (`+30s` after login) → **`RUN-19B7067568`** |
| 04 | Relay mail | `mail-68B5BF767637.eml` (`X-Relay-Status: ACCEPTED`), bare Message-ID `MID-C987D7F5AE@relay.qz.invalid` |
| 05 | Browser profile | Visit `VIS-4DB34BAD69` (HTTP `200`) → `COMPLETE` download `DL-2830B5793CD705BD` on `SCAN-FD31` |
| 06 | Scanner imaging | `scan-2B94455CD0.png` (`CaptureState: FINAL`, `Station: SCAN-FD31`, `DownloadGUID: DL-2830B5793CD705BD`) → `CAP-F69D7BBA0C` |
| 07 | Relay telemetry | Packet #91 (`192.0.2.30` → `192.0.2.10`, `ACK`, `19:30:34Z`) → **`ACK-59B72360AA`**, `VOL-2A16C8`, `TAG-B7C3E0ACB8` |
| 08 | Field recorder (FAT12) | `R001F.REC` (`COMMITTED`, `19:30:34Z`) → `REC-498A4C4B2F`, `JR-9A589E77BF` |
| 09 | Archive audit | `TX-144084BA9D` (`COMMITTED`) → `BND-FD06446135` rev `10`, SHA-256 `6771f4868c4a084a32f1abaf94e0f71dcc223d04d4d80965c5f69f951312ab37` |
| 10 | Recovery fragments | `frag-14EABD5BEAAA.bin` + `frag-EDC046C04813.bin` + `frag-75D4545E8059.bin` matches SHA-256 → **`AK-6D62D1450D`** (`revision: 10`, `MAN-4D43AA2C13`) |
| 11 | Backup catalogue | Latest `VERIFIED` snapshot at/before `2034-09-17T20:00:00Z`: `SNAP-BFA91C3A00` (`19:31:27Z`) → `M-CC6B1CD9.json` |
| 12 | Sealed records | `M-CC6B1CD9.json` SHA-256 verified (`56e7eaac7aa7bf363eb4fdd15bf29a6f42f2e5a222adf5590b6a9bb1b2c88d13`), `SEALED`, `WEST-RELAY`, `MAN-4D43AA2C13` |
| 13 | Closure attestations | **`CL-0B39B69950`** has both `MEDICAL_REVIEW` and `GATE_REVIEW` `ACCEPTED` (`19:32:07Z`) on the exact manifest hash |

### Answers

1. **run_id**: `RUN-19B7067568`
2. **ack_id**: `ACK-59B72360AA`
3. **archive_key**: `AK-6D62D1450D`
4. **closure_id**: `CL-0B39B69950`

The full verification script is saved in [`solve/solve.py`](solve/solve.py).

---

## Reproduction

```bash
unzip -o challenge/Greyhaven_The_Last_Evacuation.zip -d solve/ && python3 solve/solve.py
```
