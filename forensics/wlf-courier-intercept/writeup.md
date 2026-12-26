# WLF Courier Intercept

| Field | Value |
| --- | --- |
| **Category** | Forensics / Network |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/WLF_Courier_Intercept.pcap`](challenge/WLF_Courier_Intercept.pcap) |
| **Solvers** | [`solve/extract_pcap.py`](solve/extract_pcap.py), [`solve/helper.py`](solve/helper.py), [`solve/solvers.py`](solve/solvers.py) |
| **Flag** | `BYPASS_CTF{7h3_3mp7y_ch4nn3l_r3m41n5}` |

---

## Challenge Description

> A field unit near a Seattle roadblock recorded fragments of a WLF courier’s last communication. Several copies of the transmissions survived, including messages from earlier sessions and material that arrived out of sequence. Follow the genuine exchange until the courier’s concealed dispatch can be reconstructed.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — IPv4 Fragment Reassembly & `WLC4` Native Token

1. **IPv4 Reassembly:** All fragmented IPv4/UDP datagrams in `WLF_Courier_Intercept.pcap` are grouped by `(src, dst, proto, ip_id)` and reassembled strictly by fragment offset.
2. **Control & Notebook Extraction:**
   - Host `192.0.2.1` sends the `WLCCTRL` JSON metadata defining 9 data streams (`0..8`) and the expected `notebook_sha256`.
   - Host `192.0.2.100` transmits 58 CRC32-protected `NOTE` chunks reassembling into `notes.json` (SHA-256 `8a733414...fc0ef0b`).
3. **`WLC4` Stream Reconstruction:**
   - Hosts `192.0.2.2`–`192.0.2.10` transmit `WLC4` frames (`!4sBHB2sI`: magic, stream ID, sequence, epoch, 2 payload bytes, CRC32).
   - Rejecting bad CRC32s and stale epochs, deriving each stream's 4-byte repeating XOR mask from its calibration pairs, ordering chunks by `(seq - start_sequence) % 65536`, and verifying every stream's SHA-256 digest yields the 360-hex-character native token unlocking Page 1.

---

## Stage 2 — 17-Page Sealed Field Notebook

Each page is decrypted with an HMAC-SHA256 CTR keystream keyed by `SHA256(prev_answer || salt)` and zlib-inflated, verified against its SHA-256 digest.

| Note | Description / Problem Family |
| :---: | --- |
| 01 | Parity Cathedral: Twin Choirs ($\mathbb{F}_{65537}$) — Berlekamp–Welch on pair sums $S(x)$, interpolate $P(x)=fg$, polynomial square root of $S^2 - 4P$. |
| 02 | Broken Telegraph — Canonical Huffman 4-symbol length permutation search + 4-lane deinterleaving + dual burst repair (`44:2,250:2`, `2:7,7:4,H:5,Z:6`). |
| 03 | Stripe Morgue ($\mathbb{F}_{257}$) — Berlekamp–Welch error correction (2 bad shards/group) across 8 groups, identifying 16 bad shard IDs. |
| 04 | Textile Codec — Majority-vote 95-char MTF table, RLE/MTF/cyclic-BWT inversion, CRC32 & parent-tag chain verified by `archive_sha256`. |
| 05 | Drift Register — Nonlinear clock `raw = gain*t + bias + floor(t/period)` for `D00..D06` (5 faults/device), binary search to order 100 events. |
| 06 | Trellis Echo — Rate-1/3 convolutional channel mask (`19,21,29`) & polarity (`111`) inference + Viterbi decoding with 4 zero tail bits. |
| 07 | Latent Channel — Backward HMM Viterbi DP with lexicographic tie-breaking (`cost=963`). |
| 08 | Scarred Inscription — Multi-copy length-23 trace reconstruction (edit distance $\le 2$) validated by per-record CRC32. |
| 09 | Sequence Alignment — Backward Needleman–Wunsch DP + greedy `'D' < 'I' < 'M'` reconstruction (`cost=120`). |
| 10 | Circular Multiplication ($\mathbb{F}_{257}$) — 17-cell circular deconvolution (`9YR3UVHNLSJHZQM22F36DCUT6H4S42EP`). |
| 11 | Numbered Shares ($\mathbb{F}_{65537}$) — Invert $(x^2+17x+9, x^3+3x)$ for $x \in [1,100]$, Berlekamp–Welch degree-11 with 9 faults. |
| 12 | Adjacent Powers — Direct 1-step cycle reading $p(\text{col}_1)=\text{col}_2$ from `(x, p^k(x), p^{k+1}(x))` probes. |
| 13 | Reordered Alphabet — Custom 32-char Base32 alphabet inference, CRC32-valid record ordering, extracting `bytes[256:304]`. |
| 14 | Bit-Plane Permutation — Consensus bit-mapping & polarity over 64 samples, decoding 8 `<BI` RLE bit planes, extracting `bytes[256:304]`. |
| 15 | Chained Binary Records — `9d5352` frame scanning, CRC32 & 16-byte SHA-256 chain walkback to genesis. |
| 16 | Fragmented BLAKE2s-96 Chain — CRC32le-valid fragment reassembly into 6 frames, BLAKE2s-96 walkback from `679bc230fa1c8913a39b8370`. |

Decrypting Page 17 directly reveals the flag.

---

## Flag

```text
BYPASS_CTF{7h3_3mp7y_ch4nn3l_r3m41n5}
```
