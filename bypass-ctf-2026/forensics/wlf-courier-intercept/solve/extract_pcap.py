#!/usr/bin/env python3
"""
Stage 1 PCAP extractor for 'WLF Courier Intercept' (Bypass CTF 2026 - Forensics, 100 pts).
Reassembles fragmented IPv4/UDP datagrams, extracts WLCCTRL and the 58-chunk NOTE sealed
notebook, and reconstructs WLC4 streams 0..8 to recover the 360-hex native token.
"""
import hashlib, json, os, socket, struct, zlib
from collections import defaultdict

CHALLENGE = os.path.join(os.path.dirname(__file__), "..", "challenge", "WLF_Courier_Intercept.pcap")
OUT_DIR = os.path.dirname(__file__)

def main():
    data = open(CHALLENGE, "rb").read()
    pos = 24
    by_key = defaultdict(list)
    while pos < len(data):
        _, _, incl_len, _ = struct.unpack("<IIII", data[pos:pos+16])
        raw = data[pos+16:pos+16+incl_len]
        pos += 16 + incl_len
        ip = raw[14:]
        ihl = (ip[0] & 0x0f) * 4
        tot_len = struct.unpack("!H", ip[2:4])[0]
        ip_id, flags_frag = struct.unpack("!HH", ip[4:8])
        proto = ip[9]
        src = socket.inet_ntoa(ip[12:16])
        dst = socket.inet_ntoa(ip[16:20])
        off = (flags_frag & 0x1fff) * 8
        by_key[(src, dst, proto, ip_id)].append((off, ip[ihl:tot_len]))

    datagrams = []
    for (src, dst, proto, ip_id), plist in sorted(by_key.items(), key=lambda x: x[0][3]):
        buf = bytearray()
        for off, pl in sorted(plist):
            assert off == len(buf)
            buf.extend(pl)
        sport, dport, ulen, _ = struct.unpack("!HHHH", buf[:8])
        datagrams.append((src, dst, ip_id, sport, dport, bytes(buf[8:ulen])))

    ctrl = json.loads([d[5] for d in datagrams if d[5].startswith(b"WLCCTRL\x00")][0][8:].decode())

    note_chunks = {}
    for d in datagrams:
        p = d[5]
        if p.startswith(b"NOTE"):
            idx = struct.unpack("!I", p[4:8])[0]
            frag = p[8:-4]
            crc_got = struct.unpack("!I", p[-4:])[0]
            if crc_got in (zlib.crc32(p[:-4]) & 0xffffffff, zlib.crc32(frag) & 0xffffffff):
                note_chunks[idx] = frag
    note_bytes = b"".join(note_chunks[i] for i in sorted(note_chunks))
    assert hashlib.sha256(note_bytes).hexdigest() == ctrl["notebook_sha256"]
    open(os.path.join(OUT_DIR, "notes.json"), "wb").write(note_bytes)

    streams_meta = {s["id"]: s for s in ctrl["streams"]}
    stream_data = {sid: {} for sid in streams_meta}
    for d in datagrams:
        p = d[5]
        if p.startswith(b"WLC4"):
            _, sid, seq, epoch, d2, crc_got = struct.unpack("!4sBHB2sI", p)
            if crc_got != (zlib.crc32(p[:-4]) & 0xffffffff):
                continue
            meta = streams_meta[sid]
            if epoch != meta["epoch"]:
                continue
            idx = (seq - meta["start_sequence"]) % 65536
            stream_data[sid][idx] = d2

    token_bytes = bytearray()
    for sid in sorted(streams_meta):
        meta = streams_meta[sid]
        masks = {bytes(x ^ y for x, y in zip(bytes.fromhex(a), bytes.fromhex(b))) for a, b in meta["calibration"]}
        assert len(masks) == 1
        mask = next(iter(masks))
        out = bytearray()
        for idx in range(meta["bytes"] // 2):
            raw2 = stream_data[sid][idx]
            off = 2 * idx
            out.extend(raw2[j] ^ mask[(off + j) % 4] for j in range(2))
        assert hashlib.sha256(out).hexdigest() == meta["sha256"]
        token_bytes.extend(out)

    print("Recovered 360-hex WLC4 token:", token_bytes.hex())
    print("Saved notes.json:", len(note_bytes), "bytes")

if __name__ == "__main__":
    main()
