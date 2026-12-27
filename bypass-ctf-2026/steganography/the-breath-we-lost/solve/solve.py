#!/usr/bin/env python3
"""The Breath we lost (Bypass CTF 2026, 100 pts) — 4-radiograph LSB XOR + 3-letter lexicon decode."""
import io
import os
import zipfile
import numpy as np
from PIL import Image

LEXICON = {
    "ash": "a", "bog": "b", "cap": "c", "dew": "d", "elm": "e", "fog": "f",
    "gap": "g", "hex": "h", "ivy": "i", "jar": "j", "kit": "k", "log": "l",
    "mud": "m", "net": "n", "oak": "o", "pod": "p", "qat": "q", "rag": "r",
    "sap": "s", "tar": "t", "urn": "u", "vet": "v", "web": "w", "axe": "x",
    "yam": "y", "zip": "z",
    "ape": "A", "bat": "B", "cup": "C", "fin": "F", "pin": "P", "sun": "S",
    "tin": "T", "yak": "Y", "rut": "_", "den": "{", "lid": "}",
}


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    zpath = os.path.join(here, "..", "challenge", "The_Breath_We_Lost.zip")
    assets = os.path.join(here, "..", "assets")
    os.makedirs(assets, exist_ok=True)

    with zipfile.ZipFile(zpath) as zf:
        imgs = [np.array(Image.open(io.BytesIO(zf.read(f"Patient_0{i}.png")))) for i in range(1, 5)]

    tx = "bat yak pin ape sun sun rut cup tin fin den elm net dew urn rag elm rut ash net dew rut sap urn rag vet ivy vet elm lid"

    xor_lsb = ((imgs[0] ^ imgs[1] ^ imgs[2] ^ imgs[3]) & 1) * 255
    out_png = os.path.join(assets, "xor_bit0.png")
    Image.fromarray(xor_lsb.astype(np.uint8)).save(out_png)
    print(f"Saved XOR bit-0 radiograph lexicon image -> {out_png}")

    tokens = tx.split()
    decoded = "".join(LEXICON[t] for t in tokens)
    print(f"Decoded ({len(tokens)} tokens): {decoded}")


if __name__ == "__main__":
    main()
