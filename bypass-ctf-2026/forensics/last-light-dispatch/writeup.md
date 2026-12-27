# Last Light Dispatch

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Last_Light_Dispatch.pcap`](challenge/Last_Light_Dispatch.pcap) (`1.54 MiB`) |
| **Solvers** | [`solve/lld_solve.py`](solve/lld_solve.py), [`solve/lld_state.json`](solve/lld_state.json) |
| **Flag** | `BYPASS_CTF{last_light_dispatch_bc8fe783552f2afacf5b184c5fdb749d}` |

---

## Challenge Description

> The final exchange between two quarantine-zone relay stations was recovered from a damaged field recorder. Neither station answered again.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

The flag for **Last Light Dispatch** is:

`BYPASS_CTF{last_light_dispatch_bc8fe783552f2afacf5b184c5fdb749d}`

### Solution Summary

1. **PCAP IPv4 Reassembly & UDP Transport Extraction** ([`challenge/Last_Light_Dispatch.pcap`](challenge/Last_Light_Dispatch.pcap), [`solve/lld_solve.py`](solve/lld_solve.py)):
   - Reassembled 2,051 fragmented IPv4 packets (4,104 total frames → 2,053 UDP datagrams).
   - Parsed the `LDC3` control packet (`domain = "LL"`, `count = 55`, `LNP3` record encoding) and discarded 108 CRC32-corrupted `LDP3`/`LDA3` packets.
   - Resolved the two valid-CRC duplicate `LDP3` parts against `anchor_sha256` and zlib-decompressed the initial dispatch:
     `DISPATCH-D8CB3FBE116CBED3C87543FE3C9C0D44580C54298F89AC54`
   - Reassembled all 55 `LDA3` ciphertext records cleanly.

2. **Chained `LNP3` Record Solving** ([`solve/lld_solve.py`](solve/lld_solve.py)):
   - Decrypted each record `seq = 1..55` with `SHAKE256(b"LL" || u32be(seq) || previous_utf8)` + `zlib` inflation.
   - Reused the solver suite from `solve.py` (fixing `Reversible Loom`'s left-bit rotation direction on Record 31) and added 12 new solvers for the new task variants (2D Survey Datum, 15-item Cargo Packing DP, Direct Timetable DAG, Stable Matching, Rational Homography, BLAKE2s-96 Fragment Chain, Signed Street Offsets, Marker-Scanned SHA256 Chain, XOR Replicas, Polynomial Erasure Lanes, Quadratic/Cubic CRT, Circular De Bruijn Genome Assembly, Quadratic Clocks, and 3D Point-Cloud Registration), unlocking terminal Record 55 containing the UTF-8 flag.

---

## Reproduction

```bash
python3 solve/lld_solve.py
```
