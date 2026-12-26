#!/usr/bin/env python3
"""
Standalone solver for 'The Last Exposure' (Bypass CTF 2026 - Forensics, 100 pts).
Extracts footage.avi from The_Last_Exposure.zip, identifies all 20 duplicate CAP-ID
frame pairs, computes their +4 pixel difference overlays, and verifies the 5-block
SHA-256 chain from START TAG 9f07be62 to EXPECTED END TAG 61c61436.
"""
import hashlib, os, struct, zipfile
from collections import defaultdict
import numpy as np
from PIL import Image

CHALLENGE = os.path.join(os.path.dirname(__file__), "..", "challenge", "The_Last_Exposure.zip")
OUT_DIR = os.path.join(os.path.dirname(__file__), "extracted_diffs")

def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    with zipfile.ZipFile(CHALLENGE, "r") as zf:
        data = zf.read("footage.avi")

    # 960 uncompressed 8-bit grayscale 480x270 DIB frames (bottom-up) starting at offset 1248
    frames = np.empty((960, 270, 480), dtype=np.uint8)
    pos = 1248
    for i in range(960):
        assert data[pos:pos+4] == b"00db"
        sz = struct.unpack_from("<I", data, pos + 4)[0]
        assert sz == 129600
        frames[i] = np.frombuffer(data, dtype=np.uint8, count=129600, offset=pos + 8).reshape(270, 480)[::-1]
        pos += 129608

    Image.fromarray(frames[0]).save(os.path.join(OUT_DIR, "slate_intro.png"))
    Image.fromarray(frames[920]).save(os.path.join(OUT_DIR, "slate_audit.png"))

    # Group frames 72..899 by bottom-HUD CAP-ID bitmap (rows 245..268, cols 130..200)
    cap_groups = defaultdict(list)
    for i in range(72, 900):
        patch = (frames[i, 245:268, 130:200] > 128).tobytes()
        cap_groups[patch].append(i)

    dups = sorted(idxs for idxs in cap_groups.values() if len(idxs) > 1)
    print(f"Found {len(dups)} duplicate CAP-ID pairs")
    for idx, (a, b) in enumerate(dups):
        diff = frames[b, :240, :].astype(np.int16) - frames[a, :240, :].astype(np.int16)
        vis = np.clip(np.abs(diff) * 40, 0, 255).astype(np.uint8)
        Image.fromarray(vis).save(os.path.join(OUT_DIR, f"diff_{idx:02d}_{a}_{b}.png"))

    # Verify the 5 authentic records read from the diff overlays (15 others are decoys)
    blocks = [
        ("01", "9f07be62", "693a93d0", "BYPASS_CTF{"),
        ("02", "693a93d0", "84437af6", "th3_c4m3r4_"),
        ("03", "84437af6", "8238ab5a", "n3v3r_"),
        ("04", "8238ab5a", "d52a77bc", "bl1nk3d"),
        ("05", "d52a77bc", "61c61436", "}"),
    ]
    prev = "9f07be62"
    parts = []
    for nn, p, nxt, payload in blocks:
        assert p == prev
        calc = hashlib.sha256(f"{p}|{nn}|{payload}".encode()).hexdigest()[:8]
        assert calc == nxt
        print(f"SEQ {nn}/05: {p}|{nn}|{payload} -> {calc} (OK)")
        prev = nxt
        parts.append(payload)
    assert prev == "61c61436"
    print("\nFlag:", "".join(parts))

if __name__ == "__main__":
    main()
