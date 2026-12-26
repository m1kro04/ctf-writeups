#!/usr/bin/env python3
"""
Forensic image crop & reflection-flip helper for The Forgotten Supply Cache.

Reproduces the key visual evidence crops from challenge/surveillance_frame_09.png:
  1. Car roof reflection (vertically flipped) -> reveals "SALAD BOX"
  2. Obscured storefront & door transom       -> reveals building number "44"
  3. Street signs on left intersection        -> reveals "Church St" & NYC clues
"""

import argparse
from pathlib import Path
from PIL import Image, ImageOps


def main() -> None:
    base_dir = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Extract OSINT clue crops from surveillance_frame_09.png")
    parser.add_argument(
        "--input",
        type=Path,
        default=base_dir / "challenge" / "surveillance_frame_09.png",
        help="Path to surveillance_frame_09.png",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=base_dir / "assets",
        help="Output directory for extracted PNG crops",
    )
    args = parser.parse_args()

    img = Image.open(args.input)
    w, h = img.size
    print(f"Loaded {args.input.name}: {w}x{h} ({img.mode})")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Car roof reflection (x: 1000..1500, y: 420..543) flipped vertically to read "SALAD BOX"
    car_roof = img.crop((1000, 420, 1500, min(543, h)))
    car_flipped = ImageOps.flip(car_roof)
    car_flipped.save(args.out_dir / "car_roof_reflection_flipped.png")

    # 2. Obscured storefront & transom "44" (x: 1000..1600, y: 160..450)
    store = img.crop((1000, 160, 1600, 450))
    store.save(args.out_dir / "obscured_storefront_44.png")

    # 3. Left intersection street signs "Church St" + NYPD / subway entrance (x: 0..500, y: 100..380)
    signs = img.crop((0, 100, 500, 380))
    signs.save(args.out_dir / "street_signs_church_st.png")

    print(f"Wrote 3 clue crops to {args.out_dir}")


if __name__ == "__main__":
    main()
