#!/usr/bin/env python3
"""crosstalk (Bypass CTF 2026, 200 pts) — DNS TXID 16-byte key recovery + SHA-256 CTR decrypt."""
import hashlib
import os
import struct


def decrypt(blob, key):
    ks = bytearray()
    i = 0
    while len(ks) < len(blob):
        ks.extend(hashlib.sha256(key + b"CTR" + i.to_bytes(4, "big")).digest())
        i += 1
    return bytes(a ^ b for a, b in zip(blob, ks))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    chal = os.path.join(here, "..", "challenge")
    data = open(os.path.join(chal, "capture.pcap"), "rb").read()

    off, pkts = 24, []
    while off < len(data):
        _, _, incl_len, _ = struct.unpack("<IIII", data[off : off + 16])
        pkts.append(data[off + 16 : off + 16 + incl_len])
        off += 16 + incl_len

    # DNS header begins at offset 42 (14 Eth + 20 IPv4 + 8 UDP); TXID = bytes 42..43
    hi_bytes = bytes(p[42] for p in pkts)
    key = bytes(p[43] for p in pkts)
    print("DNS TXID high bytes:", hi_bytes)
    print("Recovered 16-byte key:", key.hex())

    blob = open(os.path.join(chal, "dump.bin"), "rb").read()
    pt = decrypt(blob, key)
    print("Decrypted payload:", pt.rstrip(b"\x00").decode("utf-8", errors="replace"))


if __name__ == "__main__":
    main()
