# WLF Courier Intercept

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/WLF_Courier_Intercept.pcap`](challenge/WLF_Courier_Intercept.pcap) (`87,078` B PCAP network capture) |
| **Solvers** | [`solve/extract_pcap.py`](solve/extract_pcap.py), [`solve/helper.py`](solve/helper.py), [`solve/solvers.py`](solve/solvers.py) |
| **Flag** | `BYPASS_CTF{7h3_3mp7y_ch4nn3l_r3m41n5}` |

---

## Challenge Description

> A field unit near a Seattle roadblock recorded fragments of a WLF courier’s last communication. Several copies of the transmissions survived, including messages from earlier sessions and material that arrived out of sequence. Follow the genuine exchange until the courier’s concealed dispatch can be reconstructed.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`struct`, `zlib`, `hashlib`, `hmac`, `json`, `base64`, `collections`)**: Used in [`solve/extract_pcap.py`](solve/extract_pcap.py) to parse raw PCAP global/packet headers, perform stateful IPv4 fragment reassembly, parse UDP payloads (`WLCCTRL`, `NOTE`, `WLC4`), verify CRC32/SHA-256 digests, and decrypt the 17-page notebook.
- **Modular Cryptographic & Coding Solver Suite ([`solve/solvers.py`](solve/solvers.py))**: Provides finite-field Berlekamp–Welch decoding, Viterbi trellis/HMM decoding, Needleman–Wunsch dynamic programming, circular deconvolution over $\mathbb{F}_{257}$, and BLAKE2s/SHA-256 chain carving.

---

## Stage 1 — Raw PCAP Parsing, IPv4 Fragment Reassembly & `WLC4` Stream Recovery

### 1. Why Custom IPv4 Defragmentation Was Necessary
Inspecting [`challenge/WLF_Courier_Intercept.pcap`](challenge/WLF_Courier_Intercept.pcap) shows that UDP datagrams are deliberately split across out-of-order **IPv4 fragments** (with `MF` flags and 8-byte fragment offsets) alongside replayed packets from stale epochs and corrupted CRC32 frames.

Rather than relying on manual Wireshark exports, [`solve/extract_pcap.py`](solve/extract_pcap.py) parses the PCAP directly:
- Groups all IPv4 packets by the standard 4-tuple `(src_ip, dst_ip, protocol, ip_id)`.
- Places each fragment payload strictly at `frag_offset * 8` and truncates cleanly when the final fragment (`MF == 0`) arrives, producing complete UDP datagrams.

### 2. Control Plane (`WLCCTRL`) & Notebook (`NOTE`) Assembly
- **`192.0.2.1` (`WLCCTRL`):** Carries the JSON control specification describing 9 courier data streams (`stream_id = 0..8`), each stream's active `epoch`, `start_sequence`, calibration pairs, expected stream `sha256`, and `notebook_sha256`.
- **`192.0.2.100` (`NOTE`):** Carries 58 CRC32-protected chunks that deduplicate and reassemble into `notes.json` (`43,999` bytes), matching the control plane's exact digest:
  ```text
  notebook_sha256 = 8a733414ac2c279f479b3426b74fae62024b9490cd8298e19cee7aa92fc0ef0b
  ```

### 3. Reconstructing All 9 `WLC4` Streams
Hosts `192.0.2.2` through `192.0.2.10` transmit 14-byte binary `WLC4` frames packed as `!4sBHB2sI` (`magic="WLC4"`, `stream_id`, `seq_u16`, `epoch_u8`, `payload[2]`, `crc32_u32`):
1. Drop every frame whose CRC32 over the first 10 bytes fails, and drop every frame whose `epoch` disagrees with `WLCCTRL` (filtering out *"messages from earlier sessions"*).
2. For each stream, XOR the known calibration pairs against the observed calibrated bytes to recover that stream's repeating 4-byte XOR mask.
3. Reorder surviving 2-byte chunks by modular distance `(seq - start_sequence) % 65536` (handling 16-bit sequence wraparound cleanly), unmask, and assert every stream matches its expected SHA-256 digest.

Concatenating all 9 verified streams yields the exact 180-byte (360-hex-character) native token unlocking Page 1:
```text
724f564438abf58e06bdbd00d8a23ec47bda00eaf0a9a98e1208066e134376b75cf630b5ed23439cb438bcc8b59570cf74aebeb6247a47db0ecc794d6a56d655987c1d99fd7f366fdcd30b7e9861cf86cde9386547dfac15de4f58f9e0617c52eba5f5e57c80885b7fd33ceb2574da51f8ac69b2b240b0f24ed0f4c63fd72976f6b69e930200956b473f172953ab7787444a214aff912a886a7b3d9190f1c8294726d55dcf2fbadc1f06f8ae753e972f956dad0e
```

---

## Stage 2 — 17-Page Sealed Field Notebook

Each page $n \in [1, 17]$ is decrypted via HMAC-SHA256 CTR keyed by `SHA256(prev_answer_utf8 || salt)` with counter blocks `struct.pack("!HI", n, ctr)`, zlib-inflated, and SHA-256 verified ([`solve/helper.py`](solve/helper.py)).

| Page | Puzzle Family | Technique & Why Chosen |
| :-: | --- | --- |
| 01 | **Parity Cathedral: Twin Choirs ($\mathbb{F}_{65537}$)** | Unordered polynomial evaluations $\{f(x), g(x)\}$ with errors: Berlekamp–Welch on sums $S(x) = f + g$ isolates faulty $x$; Lagrange interpolation recovers $P(x) = f g$; polynomial square root $\sqrt{S^2 - 4P}$ over $\mathbb{F}_{65537}[x]$ separates $f$ and $g$. |
| 02 | **Broken Telegraph** | Canonical Huffman with 4 erased lengths: Kraft-sum search finds (`2:7, 7:4, H:5, Z:6`), 4-lane deinterleaving + dual burst-flip repair (`44:2, 250:2`) verified by CRC32. |
| 03 | **Stripe Morgue ($\mathbb{F}_{257}$)** | 8 Reed–Solomon stripe groups with 2 corrupted shards per group: Berlekamp–Welch per group identifies all 16 bad shard IDs exactly. |
| 04 | **Textile Codec** | Majority-vote 95-char MTF alphabet, RLE $\rightarrow$ MTF $\rightarrow$ cyclic BWT inversion, CRC32 & parent-tag chain verified against `archive_sha256`. |
| 05 | **Drift Register** | Nonlinear device clock model $\text{raw} = \text{gain}\cdot t + \text{bias} + \lfloor t / \text{period} \rfloor$ across `D00..D06` (tolerating 5 faulty readings/device), calibrated via RANSAC and inverted by binary search to sort all 100 events chronologically. |
| 06 | **Trellis Echo** | Infers unknown Rate-1/3 convolutional generator masks (`19, 21, 29`) and channel polarity (`111`) from calibration traces, then runs Viterbi DP terminating in 4 zero tail bits. |
| 07 | **Latent Channel** | Backward Hidden Markov Model (HMM) Viterbi DP with deterministic lexicographic forward tie-breaking to recover the unique optimal path (`cost = 963`). |
| 08 | **Scarred Inscription** | Multi-copy length-23 trace reconstruction across edit-distance $\le 2$ noisy copies, validated via per-record CRC32. |
| 09 | **Sequence Alignment** | Backward Needleman–Wunsch DP followed by greedy forward reconstruction breaking ties strictly by `'D' < 'I' < 'M'` (`cost = 120`). |
| 10 | **Circular Multiplication ($\mathbb{F}_{257}$)** | 17-cell cyclic convolution inverted by solving the $17 \times 17$ circulant linear system over $\mathbb{F}_{257}$ $\rightarrow$ `9YR3UVHNLSJHZQM22F36DCUT6H4S42EP`. |
| 11 | **Numbered Shares ($\mathbb{F}_{65537}$)** | Inverts algebraic coordinate obfuscation $(x^2 + 17x + 9, x^3 + 3x)$ for $x \in [1, 100]$ via precomputed lookup table, then applies Berlekamp–Welch (degree 11, 9 faults). |
| 12 | **Adjacent Powers** | Observations provide $(x, p^k(x), p^{k+1}(x))$ for an unknown permutation $p$; noticing that $p(\text{col}_1) = \text{col}_2$ directly reads off the exact permutation without needing $k$! |
| 13 | **Reordered Alphabet** | Infers a custom 32-character Base32 alphabet, filters CRC32-valid records, and slices `bytes[256:304]`. |
| 14 | **Bit-Plane Permutation** | Majority consensus over 64 calibration samples recovers the bit-plane permutation and polarity mask, decodes 8 `<BI` RLE bit planes, and extracts `bytes[256:304]`. |
| 15 | **Chained Binary Records** | Carves `9d5352` framed binary records, validates CRC32, and walks the 16-byte SHA-256 hash chain back to genesis. |
| 16 | **Fragmented BLAKE2s-96 Chain** | Reassembles CRC32-LE-verified fragments into 6 frames and walks the 12-byte BLAKE2s-96 parent-hash chain back from `679bc230fa1c8913a39b8370`. |
| 17 | **Terminal Page** | Decrypts directly to the UTF-8 flag. |

---

## Reproduction

```bash
# Stage 1: Reassemble IPv4 fragments, recover 360-hex WLC4 token, and save notes.json
python3 solve/extract_pcap.py
```

Stage 2 pages can then be decrypted sequentially using [`solve/helper.py`](solve/helper.py) and [`solve/solvers.py`](solve/solvers.py).

---

## Flag

```text
BYPASS_CTF{7h3_3mp7y_ch4nn3l_r3m41n5}
```
