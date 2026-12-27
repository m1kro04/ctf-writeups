#!/usr/bin/env python3
"""Butter+Flyyy (Bypass CTF 2026, 150 pts) — Strip edge reassembly + row-major RGB LSB decode."""
import io
import os
import zipfile
from PIL import Image


def edge_diff(a, b):
    pa, pb = a.load(), b.load()
    w_a, h = a.size
    total = 0
    for y in range(h):
        ra, ga, ba = pa[w_a - 1, y]
        rb, gb, bb = pb[0, y]
        total += abs(ra - rb) + abs(ga - gb) + abs(ba - bb)
    return total / (3 * h)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    zip_path = os.path.join(here, "..", "challenge", "butterflyy.zip")
    assets_dir = os.path.join(here, "..", "assets")
    os.makedirs(assets_dir, exist_ok=True)

    order = ["i.png", "am.png", "a.png", "good.png", "boy.png"]  # "I am a good boy"
    ims = []
    with zipfile.ZipFile(zip_path) as zf:
        for name in order:
            raw = zf.read(f"handout/{name}")
            ims.append(Image.open(io.BytesIO(raw)).convert("RGB"))

    for i in range(len(ims) - 1):
        print(f"Edge diff {order[i]} -> {order[i + 1]}: {edge_diff(ims[i], ims[i + 1]):.2f}")

    full = Image.new("RGB", (sum(im.width for im in ims), ims[0].height))
    x = 0
    for im in ims:
        full.paste(im, (x, 0))
        x += im.width

    out_img = os.path.join(assets_dir, "reassembled.png")
    full.save(out_img)
    print(f"Saved reassembled image: {out_img} ({full.size[0]}x{full.size[1]})")

    bits = [c & 1 for p in full.getdata() for c in p]
    out = bytearray()
    for i in range(0, len(bits) - 7, 8):
        b = 0
        for bit in bits[i : i + 8]:
            b = (b << 1) | bit
        out.append(b)

    idx = bytes(out).find(b"BYPASS_CTF")
    assert idx != -1, "Flag not found in LSB stream"
    flag = bytes(out[idx:]).split(b"\x00")[0].decode("ascii")
    print(f"Offset: {idx} bytes (bit {idx * 8})")
    print(f"Flag  : {flag}")


if __name__ == "__main__":
    main()
