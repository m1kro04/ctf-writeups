# crosstalk

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 200 |
| **Author** | `devjr` |
| **Challenge File** | [`challenge/capture.pcap`](challenge/capture.pcap) (`2.0 KiB`), [`challenge/dump.bin`](challenge/dump.bin) (`512 B`) |
| **Solvers** | [`solve/solve.py`](solve/solve.py) |
| **Flag** | `BYPASS_CTF{dns_txid_br34dcrumb_n0_s1gn4tur3_cr0ss_4rt1f4ct}` |

---

## Challenge Description

> An endpoint was beaconing out while an encrypted blob sat on disk. We captured the traffic and grabbed the blob. Work out what actually left the network — that traffic carries a 16-byte key — then open the blob with it.
>
> dump.bin is a raw keystream XOR (no header). The keystream is SHA-256 in counter mode: for each 32-byte block i = 0,1,2,…, block_i = SHA-256(key + b"CTR" + i.to_bytes(4, "big")), concatenated.
>
> Files: capture.pcap and dump.bin. Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Flag
`BYPASS_CTF{dns_txid_br34dcrumb_n0_s1gn4tur3_cr0ss_4rt1f4ct}`

### Analysis
1. **Inspecting [`challenge/capture.pcap`](challenge/capture.pcap)**:
   - The capture contains 16 identical-structure DNS query packets from `10.0.0.5` to `10.0.0.53`.
   - The queried subdomain label (`6e6f745f7468655f7265616c5f6368616e6e656c.example.com`) hex-decodes to `not_the_real_channel` (a decoy).
   - Comparing all 16 packets reveals the only non-trivial varying bytes are the 2-byte **DNS Transaction IDs** (offsets 42–43):
     - **High bytes** across the 16 packets spell ASCII: `USE_THE_LOW_IDS!`
     - **Low bytes** across the 16 packets form the 16-byte key:
       `3285e642a1affbbb46ffa9749cebe34a`

2. **Decrypting [`challenge/dump.bin`](challenge/dump.bin)**:
   - Generating the 512-byte SHA-256 CTR keystream (`SHA-256(key + b"CTR" + i.to_bytes(4, "big"))` for `i = 0..15`) with key `3285e642a1affbbb46ffa9749cebe34a` and XORing it with [`challenge/dump.bin`](challenge/dump.bin) reveals the flag embedded in the decrypted buffer:
     `BYPASS_CTF{dns_txid_br34dcrumb_n0_s1gn4tur3_cr0ss_4rt1f4ct}`

---

## Reproduction

```bash
python3 solve/solve.py
```
