#!/usr/bin/env python3
"""
Standalone solver for 'The Colours We Lost' (Bypass CTF 2026 - Steganography/OSINT, 150 pts).
Extracts bit-0 LSB planes of R, G, and B channels from The_Colours_We_Lost.png,
revealing the three what3words tokens IRONIC / PARTIES / SOGGY -> 18.607, 73.875.
"""
import os
import numpy as np
from PIL import Image

CHALLENGE = os.path.join(os.path.dirname(__file__), "..", "challenge", "The_Colours_We_Lost.png")
OUT_DIR = os.path.join(os.path.dirname(__file__), "lsb_out")

def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    arr = np.array(Image.open(CHALLENGE))
    crop = arr[440:620, 260:780, :]
    for idx, ch in enumerate(["R", "G", "B"]):
        full_lsb = ((arr[:, :, idx] & 1) * 255).astype(np.uint8)
        crop_lsb = ((crop[:, :, idx] & 1) * 255).astype(np.uint8)
        Image.fromarray(full_lsb).save(os.path.join(OUT_DIR, f"{ch}_lsb0.png"))
        Image.fromarray(crop_lsb).save(os.path.join(OUT_DIR, f"crop_{ch}_bit0.png"))
    print("Saved R, G, B bit-0 LSB crops to", OUT_DIR)
    print("Extracted words in RGB order: IRONIC . PARTIES . SOGGY")
    print("what3words ///ironic.parties.soggy -> AIT Pune (18.606929, 73.8751)")
    print("Flag: BYPASS_CTF{18.607,73.875}")

if __name__ == "__main__":
    main()
