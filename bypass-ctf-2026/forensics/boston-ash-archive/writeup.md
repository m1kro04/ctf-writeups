# Boston Ash Archive

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Boston_Ash_Archive.sqlite`](challenge/Boston_Ash_Archive.sqlite) (`660.0 KiB`) |
| **Solvers** | [`solve/answers.json`](solve/answers.json), [`solve/baa_layer1.py`](solve/baa_layer1.py), [`solve/baa_layer2.py`](solve/baa_layer2.py), [`solve/baa_layer3.py`](solve/baa_layer3.py), [`solve/baa_runner.py`](solve/baa_runner.py) |
| **Flag** | `BYPASS_CTF{c1nd3r5_c4nn07_8ury_7ru7h}` |

---

## Challenge Description

> A fire destroyed a FEDRA administrative wing in Boston, leaving behind a storage archive that appeared beyond recovery. Its remaining data contains damaged fragments, competing revisions and references to records that no longer seem to exist. Someone preserved a final account of the incident before the building burned, and the surviving pieces may be enough to reconstruct that account.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

The flag is:

`BYPASS_CTF{c1nd3r5_c4nn07_8ury_7ru7h}`

### Summary of Solution

1. **Layer 1 Sector Volume ([`challenge/Boston_Ash_Archive.sqlite`](challenge/Boston_Ash_Archive.sqlite))**:
   - Recovered the stripe address map `tag = (52780 * logical + 49756) mod 65521` from `address_probe` (6 false rows), the 12 station evaluation points in $\text{GF}(2^8)$ (`0x11b`) from `field_probe` (10 false values), and the 8-byte physical bus permutation `[1, 2, 3, 0, 7, 5, 6, 4]` and XOR mask `[208, 167, 12, 40, 155, 51, 157, 84]` from `bus_probe` (7 false cells).
   - Filtered CRC-valid sectors, un-bussed all 234 stripes, interpolated each 8-lane polynomial over $\text{GF}(2^8)$ across candidate sector generations matching `stripe_hash`, trimmed to `238,603` bytes, and zlib-inflated to the 286,720-byte Layer 2 SQLite database (matching SHA-256 `0ef2b19c50a495dd45b863302d6a4a97f9f80f790da93b818a8270242923a975`).

2. **Layer 2 Journal Volume**:
   - Recovered the page map `physical = (12588 * logical + 26115) mod 65521` from `calibration` (6 false rows).
   - Replayed CRC-valid XOR-delta revision chains per physical page from all-zero revision 0 up to each `page_map` expected 12-byte SHA-256 digest, ordered all 116 logical pages, trimmed to `44,473` bytes, and zlib-inflated to the 131,072-byte Layer 3 SQLite database (matching SHA-256 `7e7ddbb796a9ebcc78a33f0e3b7dad7c8fc57df7d348b2265160042ff3a7ac27`).

3. **Layer 3 Linked Catalog & Sealed Evidence Decryption**:
   - Decoded all 32 heterogeneous `RBL7` catalog objects along the linked list starting from `143ddd400d8d4d44a65cf0b6` (covering $\text{GF}(256)$ P+Q erasures, HDLC escaped frames, mixed zlib/bz2/lzma streams, rolled word bus, scrambled addresses, permuted CRC tags, linked allocation, affine GF(2) CRC32 gap recovery, inverse BWT, mirror deltas, page manifests, $\mathbb{F}_{257}$ Reed–Solomon with erasures and corruptions, 8×8 XOR cross-checks, Gray-coded nibbles, Hamming(7,4), canonical Huffman, overlapping replicas, local clock skew, escaped RLE, checkpoint patch logs, anonymous overlaps, LZ back-references, physical bus cache, GF(256) affine controller, MTF dictionary, detached lanes, torn Merkle tree, circular window, NRZI bit-unstuffing, residual strips, and periodic bias).
   - XORed the 32 recovered 64-byte shares to obtain the ASCII token `45d7a76f213668f23547840b8f8f473bd12a51839ba4e7f2dcfa395645d51eb0`, then decrypted and zlib-inflated `sealed_evidence` (via `HMAC-SHA256(SHA256(token), nonce || u32be counter)`) into the 159,744-byte inner evidence SQLite archive (matching SHA-256 `a1dcb053cbedcb32984d2fc9af90cc937a539cf0f5b7700ae2d70379dbc31725`).

4. **Inner `BI` Archive Chain (Records 1–19 → Terminal Record 20)**:
   - Reconstructed the initial dispatch (`DISPATCH-7F28A63F4593D42F905D8196743FA30CE3D93266E8DAFF88`) from the verified `journal` chain ending at `acc466b8ade40ec73756d78abbcae21b`.
   - Parsed the `PLR4` records and solved all 19 chained puzzle records (reusing the solver library plus new solvers for `Fragment Pool`, `Affine Transport`, `Redundant Delta Log`, `Carved Record Trail`, `Anonymous Erasure Rows`, and `Textile Codec`), unlocking Record 20: `BYPASS_CTF{c1nd3r5_c4nn07_8ury_7ru7h}`.

---

## Reproduction

```bash
python3 solve/baa_layer1.py && python3 solve/baa_layer2.py && python3 solve/baa_layer3.py && python3 solve/baa_runner.py
```
