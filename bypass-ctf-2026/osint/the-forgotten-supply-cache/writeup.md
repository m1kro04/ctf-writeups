# The Forgotten Supply Cache

| Field | Value |
| --- | --- |
| **Category** | OSINT |
| **Points** | 150 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/surveillance_frame_09.png`](challenge/surveillance_frame_09.png) (`1,091,457` B, `1920×543` RGB PNG) |
| **Solver / Analysis Script** | [`solve/analyze_frame.py`](solve/analyze_frame.py) |
| **Visual Evidence** | [`assets/`](assets/) (`6` cropped/geolocated PNGs) |
| **Flag** | `BYPASS_CTF{7_eleven}` |

---

## Challenge Description

> Before the city fell, a group of survivors marked a supply cache hidden inside a storefront.
>
> The only surviving record is this surveillance frame. Unfortunately, the name of the reference store has been obscured.
>
> The supplies weren't hidden there, but directly across the street.
>
> Identify the store facing the obscured storefront.
>
> Flag format: `BYPASS_CTF{store_name}`
>
> Use lowercase letters and replace spaces with underscores.

---

## Tools & Methodology Used

- **Python 3 + Pillow (`PIL.Image`, `PIL.ImageOps`)** ([`solve/analyze_frame.py`](solve/analyze_frame.py)): Used to isolate high-resolution regions of interest (street signs, door transom number, and foreground car-roof reflection) and vertically flip the specular reflection so inverted lettering can be read cleanly without guesswork.
- **Google Maps & Google Street View (Historical + 2D Overhead Map Geometry)**: Used to geolocate the exact storefront in Lower Manhattan, verify the matching Street View capture (`Apr 2026`), and — critically — resolve an **oblique-angle camera parallax trap** by comparing the raw 180° Street View rotation against true perpendicular street-crossing geometry.

---

## Step-by-Step Analysis

### 1. Visual Reconnaissance & City/Intersection Identification

Inspecting [`challenge/surveillance_frame_09.png`](challenge/surveillance_frame_09.png) (`1920×543` wide crop of a Street View panorama, notice the faint `© 2026 Google` watermarks) yields four immediate geographic anchors:

1. **NYPD Patrol Vehicles (`NYPD POLICE`, `1SD`, `4015`)** parked along the curb confirm **New York City**.
2. **Green NYC Subway Entrance Railings** on the corner next to a **`PRET` (Pret A Manger)** storefront with its distinctive red star roundel.
3. **Street Sign & Traffic Sign on the Left** ([`assets/street_signs_church_st.png`](assets/street_signs_church_st.png)): Cropping the upper-left (`x: 0..500, y: 100..380`) reveals a yellow **`TWO WAY TRAFFIC AHEAD`** sign above a black-and-white NYC street blade reading **`Church St`**.
4. **Building Number Above the Obscured Door** ([`assets/obscured_storefront_44.png`](assets/obscured_storefront_44.png)): Cropping the obscured storefront (`x: 1000..1600, y: 160..450`) shows an NYC Department of Health **`A`** grade card in the window and the door transom number **`44`** immediately to the left of the pixelated red-boxed signboard.

| Left Intersection (`Church St`) | Obscured Storefront (`44`) |
| :---: | :---: |
| ![Church St signs](assets/street_signs_church_st.png) | ![Obscured storefront 44](assets/obscured_storefront_44.png) |

### 2. Defeating the Pixelation via Specular Reflection Recovery

Although the storefront's overhead sign inside the red rectangle is heavily pixelated, the challenge author left the **foreground parked car's glossy metallic roof** (`x: 1000..1500, y: 420..543`) completely unredacted. Because a horizontal reflective surface acts as a vertical mirror relative to an elevated vertical sign, any reflected text appears **upside-down** (`y`-inverted) along the curved roofline.

Why we flipped it programmatically instead of eyeballing: tilting and flipping vertically via `PIL.ImageOps.flip()` in [`solve/analyze_frame.py`](solve/analyze_frame.py) instantly restores standard upright typography:

![Flipped car roof reflection revealing SALAD BOX](assets/car_roof_reflection_flipped.png)

The reflection clearly reads **`S A L A D   B O X`**.

Combining all clues (`SALAD BOX` + address `44` + immediately adjacent to a corner `Pret A Manger` at `Church St` and a subway entrance) uniquely pinpoints the reference storefront:

- **Reference Store:** **Salad Box**, **44 Park Pl, New York, NY 10007** (south side of Park Place, immediately west of the `100 Church St` Pret A Manger and the `Park Place` MTA subway entrance).

### 3. Avoiding the Oblique-Angle Street View Trap

Once 44 Park Pl was located in Google Street View (`Apr 2026` capture at `40.7134096, -74.0095804`), an important geometric subtlety arose:

- **Why a naive 180° rotation fails:** In `surveillance_frame_09.png`, the Street View car was **not** centered directly in front of 44 Park Pl — it was positioned slightly **west** along Park Place, looking obliquely **ESE** (`~166°–197°`) back toward `44 Park Pl` and the `Church St` intersection. Simply turning the Street View camera 180° in place therefore looks obliquely **WNW** toward **`The UPS Store`** (`33 Park Pl`), which actually sits west of `44 Park Pl`! Testing `BYPASS_CTF{the_ups_store}` confirmed this was **incorrect**.

![Oblique 180° Street View pointing at The UPS Store trap](assets/streetview_oblique_ups_trap.png)

- **Correct perpendicular alignment across Park Place:** Shifting ~3.4 meters east along Park Place to stand **directly in front of 44 Park Pl (`SALAD BOX`)** and looking **straight perpendicular north (`~33°`)** across the street aligns dead-center with **`7-Eleven`** (`110 Church St` / north side of Park Pl, flanked by the unmarked black granite service wall to its left and `City Smoke Shop` toward the Church St corner):

| Perpendicular Street View Across From 44 Park Pl | 2D Google Maps Overhead Alignment (`44 Park Pl`) |
| :---: | :---: |
| ![Street View directly across showing 7-Eleven](assets/streetview_across_7_eleven.png) | ![2D Map showing 44 Park Pl opposite 7-Eleven](assets/maps_2d_alignment_44_park_pl.png) |

### 4. Flag Formatting

Per the challenge specification (*"Use lowercase letters and replace spaces with underscores"*), converting **`7-Eleven`** (`7 eleven`) into lowercase with underscores yields **`7_eleven`**, which was verified as the accepted flag.

---

## Reproduction

Run the standalone Pillow script to regenerate the cropped and vertically flipped reflection evidence directly from the original challenge image:

```bash
python3 solve/analyze_frame.py
```

---

## Flag

```text
BYPASS_CTF{7_eleven}
```
