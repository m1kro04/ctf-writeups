# FEDRA Blackout Logs

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/FEDRA_Blackout_Logs.img`](challenge/FEDRA_Blackout_Logs.img) (`1,440,317` B damaged block-storage image) |
| **Solvers** | [`solve/fbl_runner.py`](solve/fbl_runner.py), [`solve/answers.json`](solve/answers.json) (reusing [`cc_solvers.py`](../../misc/cordyceps-census/solve/cc_solvers.py) & [`dah_solver.py`](../../steganography/dead-air-hymn/solve/dah_solver.py)) |
| **Flag** | `BYPASS_CTF{7h3_c17y_n3v3r_w0k3}` |

---

## Challenge Description

> When Boston's quarantine zone lost power, FEDRA personnel abandoned a storage device containing their final operational records. Parts of the device are unreadable, while other sections contain overlapping copies of the same information. A surviving record of the last completed operation may still exist among the damaged blocks. The challenge is to piece together what the personnel intended to preserve.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`struct`, `json`, `zlib`, `hashlib`, `base64`, `itertools`, `collections`)**:
  - [`solve/fbl_runner.py`](solve/fbl_runner.py): End-to-end 3-stage pipeline that recovers the damaged `BLKCAP7` block image, extracts the `BLKT2` dispatch chain, and solves all 16 `PLX4`/`PLR4` stages (`32` sub-puzzles) to unlock the terminal flag.
  - **Shared Solver Libraries:** Imports our previously built parameterized solvers from [`cc_solvers.py`](../../misc/cordyceps-census/solve/cc_solvers.py) and [`dah_solver.py`](../../steganography/dead-air-hymn/solve/dah_solver.py), and adds 5 new forensic/algebraic solvers in `LOCAL_SOLVERS`:
    1. `Carved Record Trail` (unaligned `\x9dSR` record carving + CRC-32 + 16-byte SHA-256 hash chain)
    2. `Fragment Pool` (multi-fragment CRC-32 frame reassembly + 12-byte BLAKE2s hash chain)
    3. `Anonymous Erasure Rows` (degree-5 polynomial interpolation over $\mathbb{F}_p$ after lane-x calibration)
    4. `Redundant Delta Log` (modal-frequency candidate search with differential XOR decoding + CRC-32 validation)
    5. `Affine Transport` (fault-tolerant affine byte cipher $c \equiv a (p \oplus c_{\text{prev}}) + b \pmod{256}$ parameter recovery + SHA-256 verification)

---

## Stage 1 — Damaged `BLKCAP7` Block Storage & RAID-5 XOR Extent Recovery

Inspecting [`challenge/FEDRA_Blackout_Logs.img`](challenge/FEDRA_Blackout_Logs.img) (`1,440,317` bytes) reveals magic **`BLKCAP7\0`** followed by a `u32le` JSON header length, `u32le` record count, a JSON metadata header, and `1,040`-byte `BSEC` sector records (`<4sHHBBH` header + `1024`-byte body + `u32le` CRC-32).

1. **Tag Wiring Calibration:** The JSON header lists `57` `(logical_tag, physical_tag)` calibration pairs where `physical_tag = permute_bits(logical_tag) ^ xor_mask`. Reading `logical = 0` immediately yields `xor_mask = 0x20e4` (`8420`), and querying the 16 unit vectors `1 << b` uniquely determines the 16-bit wire permutation:
   ```text
   bit_map = [10, 0, 6, 14, 9, 5, 2, 15, 4, 12, 13, 7, 3, 11, 1, 8]
   ```
   Verified across all `57/57` calibration pairs.
2. **CRC-32 Filtering & Committed Checkpoint Tree:** Filtering out corrupted sectors leaves `1,383` CRC-32-valid `BSEC` records indexed by `(kind, logical_tag, generation)`. Starting from `hdr["root"][0]`, we walk the SHA-256-verified Merkle-like checkpoint tree:
   - `kind 5` (root) -> `5` `kind 4` indirect blocks -> `82` `kind 3` extent descriptors -> **`205` sequential extents** (`0..204`).
3. **RAID-5 Parity Reconstruction:** Every extent consists of 5 `kind 1` data lanes (`5 × 1,024` bytes) and 1 `kind 2` XOR parity sector. Exactly **1 data lane is missing** in every extent due to the simulated blackout damage. XORing the 4 surviving lanes with the `kind 2` parity sector restores the missing lane, and every extent passes its exact `SHA-256` digest check (`205/205` verified).
4. **Inflating the Inner Image:** Truncating the `205 × 5,120`-byte buffer to `compressed_length = 1,045,182` bytes and calling `zlib.decompress` yields a `1,062,912`-byte (`2,076 × 512`-byte sectors) **`BLKT2`** disk image matching `archive_sha256`:
   ```text
   e112673d77a2b61c21d073b6b7a22013b4f11441e722356f6b087df7a8518fc9
   ```

---

## Stage 2 — `BLKT2` 512-Byte Sectors & Split-Medium Dispatch Recovery

Scanning the `2,076` 512-byte sectors of the inflated `BLKT2` image separates five sector types:

- **Sector 0 (`BLKT2` superblock):** Holds the 32-byte terminal SHA-256 hash (`3221ea29d868297cddec15cd376686cda5a641b91a19a1df991cfb64d50f91c7`) of the journal chain.
- **`CLK2` (`30` valid records):** Clock calibration entries `(medium, ref_tick, local_tick)`. Taking the modal `local_tick - ref_tick` per medium recovers the two media clock offsets:
  - `medium 0`: `+7935`
  - `medium 1`: `+13065`
- **`HIX2` (`24` linked journal headers):** Walking backward from the superblock's terminal hash via `prev_sha` reconstructs the full 24-record chronological chain.
- **`PLF2` (16-byte split payload halves):** Each journal record's 32-byte masked payload is split across `medium 0` (`A`, 16 B) and `medium 1` (`B`, 16 B) at timestamps within `±20` ticks of `HIX2.tick` after clock correction. Pairing `(A, B)` such that `SHA256(hdr || ((A || B) ^ prev_sha)) == sha` recovers all 24 payloads; concatenating the 3 `'D'` chunks and inflating via `zlib` yields the Stage 3 dispatch:
  ```text
  DISPATCH-6B135D94C2FF86ABE173F6AAD456048318C448D4A7F0D180
  ```
- **Sector 1339 (`PLV4`) & `PLX4` archive sectors:** Discarding `35` sectors with corrupted CRC-32 checksums and reassembling the surviving `PLX4` parts produces `17` encrypted archive payloads (`seq = 1..17`).

---

## Stage 3 — 17-Record `PLR4` Chained Archive (`domain = "BA"`)

Each stage $i \in [1, 17]$ decrypts `entries[i]` with:
$$\text{keystream}_i = \text{SHAKE256}(\text{"BA"} \parallel \text{u32be}(i) \parallel \text{prev\_answers\_utf8})$$
followed by `zlib.decompress` into a `PLR4` binary container holding 2 sub-puzzles (`32` sub-puzzles across Stages `01..16`, unlocking the terminal flag at Stage `17`):

| Stage | Record 0 | Record 1 |
| :---: | --- | --- |
| 01 | Carved Record Trail *(new)* | Last Logbook: Anonymous Media |
| 02 | Red Dispatch: Shared Rig | Archive of Echoes: Broken Directory |
| 03 | Matching Vault | Scarred Inscription |
| 04 | Factory Interlock | Drifted Public Clocks |
| 05 | Reordered Alphabet | Calibration Film |
| 06 | Causal Order | Textile Codec |
| 07 | Transposed Bitplanes | Masked Parity Volume |
| 08 | Trajectory Forge | Erased Stripes |
| 09 | Twofold Inventory | Signed Road Register |
| 10 | Sable Grammar: Fractured Dialects | Overlapping Export |
| 11 | Fragment Pool *(new)* | Fragmented Seating |
| 12 | Anonymous Erasure Rows *(new)* | Mosaic of Salt: Damaged Tesserae |
| 13 | Drift Register | Redundant Delta Log *(new)* |
| 14 | Circular Bloom: Repeated Islands | Threefold Budget |
| 15 | Unglossed Register | Stripe Morgue |
| 16 | Affine Transport *(new)* | Differential Stream |
| **17** | **Terminal Record** | **`BYPASS_CTF{7h3_c17y_n3v3r_w0k3}`** |

---

## Reproduction

```bash
# Re-verify Stages 1 & 2 from raw .img and check Stage 3 chain (using verified cache):
python3 solve/fbl_runner.py

# Or re-solve all 32 Stage 3 sub-puzzles from scratch:
python3 solve/fbl_runner.py --no-cache
```

Output:
```text
Dispatch: DISPATCH-6B135D94C2FF86ABE173F6AAD456048318C448D4A7F0D180
...
========== SEQ 17 (TERMINAL) ==========
FLAG: BYPASS_CTF{7h3_c17y_n3v3r_w0k3}
```
