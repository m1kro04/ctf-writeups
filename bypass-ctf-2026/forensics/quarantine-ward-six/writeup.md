# Quarantine Ward Six

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Quarantine_Ward_Six.sqlite`](challenge/Quarantine_Ward_Six.sqlite) |
| **Solvers** | [`solve/decryptor.py`](solve/decryptor.py), [`solve/answers.jsonl`](solve/answers.jsonl) |
| **Flag** | `BYPASS_CTF{7h3_d00r5_cl053d_47_d4wn}` |

---

## Challenge Description

> FEDRA personnel abandoned a records terminal when Ward Six was sealed. Some versions of the medical register contradict each other, and a few entries appear to have been rewritten during the evacuation. The last committed record may explain what happened to the patients before the doors were permanently closed.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — SQLite Commit-Chain Audit & Native Token Recovery

Inspecting `Quarantine_Ward_Six.sqlite` reveals four tables: `note`, `patient`, `commits`, and `sealed_notes`.

1. **CRC32 Integrity Filtering:** Every row in `patient(id, generation, before, after, patch, crc)` stores a UTF-8 JSON `patch` (`["base", cells]` or `["add", idx, delta]`) protected by `zlib.crc32(patch.encode("utf-8"))`. Tampered rows fail CRC32 and are discarded.
2. **Backward Hash-Chain Verification:** For each of the 31 patients listed in `commits(id, terminal)`, walking backward from `terminal` to the all-zero genesis digest `"0" * 64` selects the unique genuine revision chain. Replaying forward confirms `SHA256(compact_json(cells)) == after` at every generation.
3. **Token Derivation:** Hashing the sorted compact JSON `[[patient_id, final_cells], ...]` produces the native token:
   ```text
   7e4d6f02c3485cf0468c2ec8657f4e9efd3502c51119222f13454ab3791d1fbf
   ```

---

## Stage 2 — 22-Page Sealed Notes Chain

The `sealed_notes` table stores a JSON structure with a hex `salt` and 22 encrypted, zlib-compressed pages. Page $n$ is decrypted using an HMAC-SHA256 CTR stream keyed by `SHA256(prev_answer_utf8 || salt_bytes)` with counter blocks `struct.pack(">HI", n, counter)`, verified against each page's SHA-256 digest.

| Note | Description / Problem Family |
| :---: | --- |
| 01 | Copper Ledger: Split Settlement — Payment/clearing clock-offset reconciliation, deduplication, half-up conversion rounding, and 11 closing balance discrepancies. |
| 02 | Last Logbook: Anonymous Media — Amber/Obsidian split 18+18 char fragments, per-medium clock offset recovery, SHA-256 chain from genesis to terminal. |
| 03 | Textile Codec — 95-char MTF witness majority table, RLE/MTF/cyclic-BWT inversion across primary rows, CRC32 & parent-tag chaining. |
| 04 | Unglossed Register — Prefix-free variable-length (2..4) lexicon inference via linear length system across compound glosses. |
| 05 | Causal Order — 24-event chronology from partial precedence, 6 group positional moments (slot sum + weighted sum), and CRC32. |
| 06 | Scarred Inscription — Multi-copy trace reconstruction from 9 noisy edit-distance-2 copies per inscription validated by CRC32. |
| 07 | Factory Interlock — 5×3 job-shop scheduling with exact minimum makespan (`33`) and lexicographically smallest dispatch sequence. |
| 08 | Fragmented Seating — 10-slot linear seating CSP from exact distance, precedence, parity, and gap constraints. |
| 09 | Fractional Press — Exact arbitrary-precision arithmetic coding inversion and CRC32 verification. |
| 10 | Perspective Survey — Noisy 2D rational homography recovery over $\mathbb{Q}$ via RANSAC (`7,11`). |
| 11 | Drifted Public Clocks — Unknown integer quadratic channel clock calibration via RANSAC. |
| 12 | Signed Road Register — 1D signed offset consensus tolerating 6 false edges. |
| 13 | Overlapping Export — Cyclic 101-cell fragment reassembly from rotated 16-cell windows. |
| 14 | RAID-5 Stripe Recovery — Parity-based reconstruction of missing stripe shards. |
| 15 | Directory Rollback — Ordered journal transaction replay with checkpoints and rollbacks. |
| 16 | Lane Permutation — 8-lane byte permutation & XOR mask recovery. |
| 17 | Differential Stream — Chained XOR-feedback binary frame reconstruction. |
| 18 | Feedback Byte Cipher — Invertible byte-affine feedback stream recovery (`a=229, b=149`). |
| 19 | Binary Record Carving — `9d5352` frame scanning, CRC32 & 16-byte SHA-256 chain walkback. |
| 20 | Erased Stripes ($\mathbb{F}_{257}$) — Degree-5 polynomial erasure decoding across 6-cell blocks. |
| 21 | Fault-Tolerant Differential XOR — 5-replica consensus differential XOR stream recovery. |

Decrypting Page 22 (SHA-256 `0892208b6049a68cf1b9d84c91bd36e6d1a7ddf16f6a5ced54fd6b08ce7f7805`) directly reveals the flag.

---

## Flag

```text
BYPASS_CTF{7h3_d00r5_cl053d_47_d4wn}
```
