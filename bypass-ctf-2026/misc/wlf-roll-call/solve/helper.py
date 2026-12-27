#!/usr/bin/env python3
"""WLF Roll Call (Bypass CTF 2026, 150 pts) — Layer 1 (BLAKE2b chain) & Archive Unpacker."""
import base64
import csv
import hashlib
import hmac
import json
import os
import struct
import zlib

csv.field_size_limit(10**7)
HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "..", "challenge", "WLF_Roll_Call.csv")
CACHE_PATH = os.path.join(HERE, "layer1_cache.json")


def load_outer_csv(csv_path=CSV_PATH):
    rows = list(csv.reader(open(csv_path)))
    first, sealed, archive_meta, archive_chunks = None, {}, None, {}
    for kind, num, data in rows[1:]:
        if kind == "district":
            first = json.loads(data)
        elif kind == "sealed":
            sealed[int(num)] = json.loads(data)
        elif kind == "archive":
            archive_meta = json.loads(data)
        elif kind == "archive_data":
            archive_chunks[int(num)] = data
    return first, sealed, archive_meta, archive_chunks


def decrypt_page(sealed, num, prev_result):
    for sort_keys in (False, True):
        s = json.dumps(prev_result, separators=(",", ":"), ensure_ascii=True, sort_keys=sort_keys)
        key = hashlib.sha256(s.encode("utf-8")).digest()
        entry = sealed[num]
        nonce = bytes.fromhex(entry["nonce"])
        ct = bytes.fromhex(entry["ciphertext"])
        ks = bytearray()
        ctr = 0
        while len(ks) < len(ct):
            ks.extend(hashlib.blake2b(nonce + struct.pack(">I", ctr), key=key, digest_size=32).digest())
            ctr += 1
        pt = bytes(a ^ b for a, b in zip(ct, ks))
        if hashlib.sha256(pt).hexdigest() == entry["digest"]:
            return pt.decode("utf-8")
    raise ValueError(f"Digest mismatch for page {num}")


def verify_layer1_and_get_token(csv_path=CSV_PATH, cache_path=CACHE_PATH):
    """Verify all 35 Layer 1 answers in layer1_cache.json cryptographically and return Page 36 token."""
    first, sealed, archive_meta, archive_chunks = load_outer_csv(csv_path)
    cache = json.load(open(cache_path))
    for num in range(1, 36):
        txt = decrypt_page(sealed, num + 1, cache[str(num)])
        if num == 35:
            return txt.strip(), archive_meta, archive_chunks
    raise RuntimeError("Did not reach page 36")


def unpack_archive_bytes(token, archive_meta, archive_chunks):
    b64 = "".join(archive_chunks[k] for k in sorted(archive_chunks))
    ct = base64.b64decode(b64)
    key = hashlib.sha256(token.strip().encode("ascii")).digest()
    nonce = bytes.fromhex(archive_meta["nonce"])
    ks = bytearray()
    ctr = 0
    while len(ks) < len(ct):
        ks.extend(hmac.new(key, nonce + struct.pack(">I", ctr), hashlib.sha256).digest())
        ctr += 1
    raw = zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks)))
    assert hashlib.sha256(raw).hexdigest() == archive_meta["sha256"]
    return raw


if __name__ == "__main__":
    tok, meta, chunks = verify_layer1_and_get_token()
    raw = unpack_archive_bytes(tok, meta, chunks)
    print(f"Verified C01..C35 -> Page 36 token: {tok}")
    print(f"Unpacked inner_archive.csv in memory ({len(raw)} bytes, SHA256={meta['sha256']} OK)")
