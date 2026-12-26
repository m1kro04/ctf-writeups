# The Colours We Lost

| Field | Value |
| --- | --- |
| **Category** | Steganography / OSINT |
| **Points** | 150 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/The_Colours_We_Lost.png`](challenge/The_Colours_We_Lost.png) |
| **Solver** | [`solve/solve.py`](solve/solve.py) |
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

## Technical Analysis

1. **RGB Bit-0 LSB Extraction:**
   - Although `The_Colours_We_Lost.png` appears visually grayscale, comparing channels reveals subtle `±1` discrepancies concentrated in the dark left region (`rows 440..620, cols 260..780`).
   - Extracting bit 0 (`channel & 1`) of each colour channel independently reveals one crisp hidden word per channel in RGB order:
     - **Red (`R` bit 0):** `IRONIC`
     - **Green (`G` bit 0):** `PARTIES`
     - **Blue (`B` bit 0):** `SOGGY`

   | Red LSB (`IRONIC`) | Green LSB (`PARTIES`) | Blue LSB (`SOGGY`) |
   | :---: | :---: | :---: |
   | ![Red LSB](assets/crop_R_bit0.png) | ![Green LSB](assets/crop_G_bit0.png) | ![Blue LSB](assets/crop_B_bit0.png) |

2. **what3words Geolocation:**
   - Resolving `///ironic.parties.soggy` on `what3words.com` points to **Army Institute of Technology, Pune, Maharashtra, India** (the host institution of Bypass CTF):
     - **Latitude:** `18.606929` → rounded to 3 decimal places: **`18.607`**
     - **Longitude:** `73.8751` → rounded to 3 decimal places: **`73.875`**

---

## Reproduction

```bash
python3 solve/solve.py
```

## Flag

```text
BYPASS_CTF{18.607,73.875}
```
