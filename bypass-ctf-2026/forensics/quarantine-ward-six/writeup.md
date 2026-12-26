# Quarantine Ward Six

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Quarantine_Ward_Six.sqlite`](challenge/Quarantine_Ward_Six.sqlite) (`282,624` B SQLite 3 database) |
| **Solvers** | [`solve/decryptor.py`](solve/decryptor.py), [`solve/answers.jsonl`](solve/answers.jsonl) |
| **Flag** | `BYPASS_CTF{7h3_d00r5_cl053d_47_d4wn}` |

---

## Challenge Description

> FEDRA personnel abandoned a records terminal when Ward Six was sealed. Some versions of the medical register contradict each other, and a few entries appear to have been rewritten during the evacuation. The last committed record may explain what happened to the patients before the doors were permanently closed.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`sqlite3`, `json`, `zlib`, `hashlib`, `hmac`, `struct`, `base64`, `fractions`, `heapq`)**: Used for forensic SQLite table inspection, CRC32/SHA-256 commit-chain validation, HMAC-SHA256 CTR decryption of the 22-page `sealed_notes` archive, and exact combinatorial/arithmetic solvers.
- **Forensic Hash-Chain Verification ([`solve/decryptor.py`](solve/decryptor.py))**: Built to replay every patient's tamper-evident patch ledger from genesis (`0000...0000`) to `commits.terminal`, discarding forged or divergent branches automatically, and saving verified page answers into [`solve/answers.jsonl`](solve/answers.jsonl).

---

## Stage 1 — SQLite Commit-Chain Forensics & Native Token Recovery

### Database Schema Inspection
Querying `sqlite_master` on [`challenge/Quarantine_Ward_Six.sqlite`](challenge/Quarantine_Ward_Six.sqlite) reveals four tables:
- `note`: Plaintext protocol instructions explaining the tamper-evident patient ledger and how the final commitment hashes into the initial key for `sealed_notes`.
- `patient(id, generation, before, after, patch, crc)`: Revision ledger storing JSON state transitions (`["base", cells]` or `["add", idx, delta]`) along with `before`/`after` SHA-256 digests and a `crc` checksum — contaminated with both corrupted rows and forked/abandoned evacuation revisions.
- `commits(id, terminal)`: The 31 authentic terminal state hashes committed when Ward Six was sealed.
- `sealed_notes`: JSON container holding a hex `salt` and 22 encrypted, zlib-compressed field notes.

### Why Naive Latest-Generation Querying Fails (and How Backward Walkback Solves It)
Simply selecting `MAX(generation)` per patient fails because tampered rows inject forged mutations or orphaned forks with higher generation numbers. Instead, [`solve/decryptor.py`](solve/decryptor.py) enforces **three independent cryptographic invariants**:
1. **CRC32 Filtering:** Every row must satisfy `(zlib.crc32(patch.encode("utf-8")) & 0xFFFFFFFF) == (crc & 0xFFFFFFFF)`. Any bit-corrupted or hand-edited patch row is immediately rejected.
2. **Backward Hash-Chain Walkback:** For each of the 31 patients in `commits`, we walk strictly backward from `terminal` via `after -> before` until reaching the genesis digest `"0" * 64`. This prunes all uncommitted/abandoned forks.
3. **Forward Patch Replay & Digest Audit:** Replaying each verified chain forward from generation `0` and asserting `SHA256(compact_json(cells)) == after` at every step guarantees mathematical consistency of every patient's final `cells` array.

Hashing the sorted compact JSON `[[patient_id, final_cells], ...]` (`separators=(",", ":")`) produces the exact 64-hex native token unlocking Note 1:
```text
7e4d6f02c3485cf0468c2ec8657f4e9efd3502c51119222f13454ab3791d1fbf
```

---

## Stage 2 — 22-Page Sealed Notes Chain

### Cryptographic Decryption Pipeline
Each page $n \in [1, 22]$ in `sealed_notes` is encrypted with an HMAC-SHA256 CTR stream over zlib-compressed UTF-8 text:
$$\text{key}_n = \text{SHA256}(\text{prev\_answer\_utf8} \parallel \text{salt}), \quad \text{stream\_block}_{n,c} = \text{HMAC-SHA256}(\text{key}_n,\ \text{pack}(\text{">HI"}, n, c))$$
After XOR decryption and `zlib.decompress`, the plaintext SHA-256 must match the page's expected digest before moving on.

### Complete 22-Page Inventory & Solving Techniques

| Note | Puzzle Family | Technique & Why Chosen |
| :---: | --- | --- |
| 01 | **Copper Ledger: Split Settlement** | Reconciles payment and clearing logs with unknown integer clock offsets, removes duplicate records, applies exact half-up decimal FX conversion (`Decimal` / integer scaling to avoid IEEE-754 rounding bugs), and isolates the 11 accounts with closing balance discrepancies. |
| 02 | **Last Logbook: Anonymous Media** | Splits 36-char entries into Amber (18) + Obsidian (18) halves, calibrates per-medium clock drift, and walks the SHA-256 parent-hash chain uniquely from genesis to terminal. |
| 03 | **Textile Codec** | Reconstructs the 95-character Move-To-Front (MTF) alphabet by majority voting across corrupted witnesses, then inverts RLE $\rightarrow$ MTF $\rightarrow$ cyclic Burrows–Wheeler Transform (BWT) across primary rows, filtering authentic frames via CRC32 and parent-tag chaining. |
| 04 | **Unglossed Register** | Models variable-length (2–4 char) prefix-free codes as a linear length system over 3-symbol compound glosses, solves exact codeword lengths, extracts the lexicon, and verifies against CRC32. |
| 05 | **Causal Order** | Reconstructs a 24-event total ordering consistent with partial precedence edges and 6 group positional moment invariants (sum of indices + weighted index sum) using constrained topological backtracking verified by CRC32. |
| 06 | **Scarred Inscription** | Performs multi-copy trace reconstruction across 9 noisy copies (edit distance $\le 2$ per copy) using majority alignment + edit neighborhood search verified against per-record CRC32. |
| 07 | **Factory Interlock** | Solves a 5-job × 3-machine job-shop scheduling problem with exact minimum makespan (`33`) and lexicographically smallest dispatch order via pruned branch-and-bound. |
| 08 | **Fragmented Seating** | Solves a 10-slot linear seating CSP satisfying exact distance, precedence, parity, and gap constraints via backtracking with forward checking. |
| 09 | **Fractional Press** | Inverts an exact arbitrary-precision integer arithmetic coder (using Python arbitrary-precision integers rather than floats so cumulative interval narrowing stays exact) and verifies via CRC32. |
| 10 | **Perspective Survey** | Recovers a noisy 2D projective homography over exact rationals $\mathbb{Q}$ via 4-point DLT RANSAC (`fractions.Fraction`), recovering exact target coordinates `(7, 11)`. |
| 11 | **Drifted Public Clocks** | Calibrates an unknown integer quadratic drift curve per channel via 3-point RANSAC against corrupted timestamps. |
| 12 | **Signed Road Register** | Recovers consistent 1D signed node coordinates tolerating 6 corrupted relative offset edges via cycle-consistent consensus / RANSAC spanning trees. |
| 13 | **Overlapping Export** | Reassembles a cyclic 101-cell array from rotated 16-cell overlapping export windows by building the exact 15-cell overlap graph and following the unique Hamiltonian cycle. |
| 14 | **RAID-5 Stripe Recovery** | Reconstructs missing shards across stripes using XOR parity invariants. |
| 15 | **Directory Rollback** | Replays a transaction journal strictly honoring checkpoints, commits, and rollback boundaries to derive the final directory state. |
| 16 | **Lane Permutation** | Recovers an 8-lane byte permutation and per-lane XOR mask from calibration frames and unscrambles the payload stream. |
| 17 | **Differential Stream** | Reverses a chained XOR-feedback differential framing format to reconstruct the original binary payload. |
| 18 | **Feedback Byte Cipher** | Infers the invertible byte-affine feedback cipher parameters (`a = 229, b = 149` mod 256, $\gcd(229, 256) = 1$) from known plaintext/calibration transitions and decrypts sequentially. |
| 19 | **Binary Record Carving** | Scans raw binary data for `9d5352` frame headers, filters valid CRC32 records, and walks the 16-byte SHA-256 chain back to genesis. |
| 20 | **Erased Stripes ($\mathbb{F}_{257}$)** | Reconstructs erased symbols in 6-cell blocks via degree-5 Lagrange polynomial interpolation over $\mathbb{F}_{257}$. |
| 21 | **Fault-Tolerant Differential XOR** | Takes bit/byte-wise majority consensus across 5 noisy replicas before inverting the differential XOR stream. |
| 22 | **Terminal Page** | Decrypts (SHA-256 `0892208b6049a68cf1b9d84c91bd36e6d1a7ddf16f6a5ced54fd6b08ce7f7805`) directly to the plaintext flag. |

---

## Reproduction

- Run [`solve/decryptor.py`](solve/decryptor.py) against `challenge/Quarantine_Ward_Six.sqlite` to replay Stage 1 and verify the entire 22-page cryptographic chain against the stored answers in [`solve/answers.jsonl`](solve/answers.jsonl).

---

## Flag

```text
BYPASS_CTF{7h3_d00r5_cl053d_47_d4wn}
```
