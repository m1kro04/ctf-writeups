# The Colours We Lost

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 150 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/The_Colours_We_Lost.png`](challenge/The_Colours_We_Lost.png) (`1,296,425` B RGB PNG) |
| **Solver** | [`solve/solve.py`](solve/solve.py) |
| **Visual Evidence** | [`assets/crop_R_bit0.png`](assets/crop_R_bit0.png), [`assets/crop_G_bit0.png`](assets/crop_G_bit0.png), [`assets/crop_B_bit0.png`](assets/crop_B_bit0.png) |
| **Flag** | `BYPASS_CTF{18.607,73.875}` |

---

## Challenge Description

> Twenty years after the outbreak, a photograph was recovered from an abandoned survivor hideout.
>
> Something about it feels wrong. The world may have lost its colours, but not everything has faded.
>
> On the back of the photograph, someone had written:
>
> “Three words. Three colours. One destination. Remember the order: RGB.”
>
> Recover the words and discover the location they point to.
>
> Submit the latitude and longitude, rounded to exactly three decimal places.
>
> Flag format: `BYPASS_CTF{latitude,longitude}`

---

## Tools & Libraries Used

- **Python 3 + Pillow (`PIL.Image`) + NumPy** ([`solve/solve.py`](solve/solve.py)): Used to inspect pixel channel differences (`R - G`, `R - B`, `G - B`) and isolate bit-0 least-significant bitplanes (`channel & 1`) across the three RGB channels independently.
- **what3words Geolocation (`what3words.com`)**: Chosen immediately upon recognizing the *"Three words ... One destination"* clue as the standard 3-meter-square global addressing scheme (`///word1.word2.word3`).

---

## Step-by-Step Technical Analysis

### 1. Detecting Channel Asymmetry in an Apparently Grayscale Image

Even though [`challenge/The_Colours_We_Lost.png`](challenge/The_Colours_We_Lost.png) looks visually monochromatic (*"The world may have lost its colours"*), it is stored as a **24-bit RGB PNG** rather than an 8-bit grayscale (`L`) PNG.

Why we checked `R != G` / `R != B` first: in a truly grayscale RGB image, every pixel satisfies $R = G = B$. Computing channel residuals with NumPy immediately flags thousands of pixels where channels differ by exactly **`±1`**, tightly localized inside the dark left region (`rows 440..620, cols 260..780`). A `±1` per-channel perturbation on a visually grayscale image is the textbook signature of **per-channel bit-0 LSB steganography**.

### 2. Extracting the Three Independent RGB Bit-0 Planes

Extracting `(arr[:, :, c] & 1) * 255` for $c \in \{0, 1, 2\}$ (Red, Green, Blue) and cropping `rows 440..620, cols 260..780` via [`solve/solve.py`](solve/solve.py) reveals three sharp, high-contrast uppercase words — one per color plane:

| Red Channel (`R & 1`) | Green Channel (`G & 1`) | Blue Channel (`B & 1`) |
| :---: | :---: | :---: |
| ![Red LSB showing IRONIC](assets/crop_R_bit0.png) | ![Green LSB showing PARTIES](assets/crop_G_bit0.png) | ![Blue LSB showing SOGGY](assets/crop_B_bit0.png) |
| **`IRONIC`** | **`PARTIES`** | **`SOGGY`** |

Ordering the three words strictly in **`RGB`** order per the hint (*"Remember the order: RGB"*) forms the 3-word address:
```text
///ironic.parties.soggy
```

### 3. what3words Lookup & Coordinate Verification

Resolving **`///ironic.parties.soggy`** on what3words locates a 3 m × 3 m square on the campus of **Army Institute of Technology (AIT), Pune, Maharashtra, India** — the exact host institution of **Bypass CTF 2026**, confirming our extraction 100%:

- **Exact Coordinates:** `18.606929, 73.8751`
- **Rounded to exactly 3 decimal places:**
  - Latitude: `18.606929` $\rightarrow$ **`18.607`**
  - Longitude: `73.8751` $\rightarrow$ **`73.875`**

---

## Reproduction

```bash
python3 solve/solve.py
```

The script extracts and saves the three cropped RGB LSB planes (`crop_R_bit0.png`, `crop_G_bit0.png`, `crop_B_bit0.png`) directly from `challenge/The_Colours_We_Lost.png`.

---

## Flag

```text
BYPASS_CTF{18.607,73.875}
```
