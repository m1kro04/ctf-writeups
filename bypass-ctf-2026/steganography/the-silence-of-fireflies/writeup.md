# The Silence of Fireflies

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 150 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/The_Silence_of_Fireflies.zip`](challenge/The_Silence_of_Fireflies.zip) (`1.21 MiB`) |
| **Solvers** | [`solve/solve.py`](solve/solve.py) |
| **Visual Evidence** | [`assets/glyphs_grid.png`](assets/glyphs_grid.png), [`assets/specs_full.png`](assets/specs_full.png) |
| **Flag** | `BYPASS_CTF{YOU_CAN_TRUST_SPECTRO}` |

---

## Challenge Description

> September 26, 2033 — Pittsburgh Quarantine Zone
>
> A FEDRA patrol recovered a damaged radio receiver from an abandoned Firefly safehouse. Inside its memory were three fragments of a transmission intercepted hours before the entire outpost went silent.
>
> The operator assigned to decipher the transmission reported success. Six hours later, his entire squad was found dead.
>
> Among his belongings was a bloodstained page torn from his journal.
>
>     “They knew we were listening.”
>
> The Fireflies were trying to tell us something. Find out what it was before another patrol is sent out.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Solution — *The Silence of Fireflies*

1. **Reassemble the three fragments:**
   Extracting [`challenge/The_Silence_of_Fireflies.zip`](challenge/The_Silence_of_Fireflies.zip) gives three 24 kHz, 16-bit mono WAV files (`Transmission_01.wav`, `Transmission_02.wav`, `Transmission_03.wav`), each exactly 9.73 seconds (233,520 samples). Concatenating them in order `01 + 02 + 03` reconstructs a single continuous 29.19-second transmission without discontinuities.

2. **Decoy audio layer (700 Hz Morse code):**
   Demodulating the prominent 700 Hz tone (70 ms dit, 210 ms dah) across the concatenated audio yields:
   ```text
   -... -.-- .--. .- ... ... ..--.- -.-. - ..-. -.--. -.. ----- -. - ..--.- - .-. ..- ... - ..--.- -.-- ----- ..- .-. ..--.- ...-- ....- .-. ... -.--.-
   BYPASS_CTF(D0NT_TRUST_Y0UR_34RS)
   ```
   This matches the narrative clue (*"They knew we were listening"*) and hints not to trust the audible Morse code.

3. **Hidden spectrogram layer (2.2–8.3 kHz):**
   Viewing the spectrogram of the concatenated audio across 2.2–8.3 kHz reveals two rows of monospace glyphs (16 characters on the upper band `5.3–8.3 kHz`, 11 characters on the lower band `2.2–5.2 kHz`) written in the **Hylian script from *The Legend of Zelda: A Link Between Worlds / Breath of the Wild*** (Sixth Hylian alphabet, which shares glyphs for `D=G`, `E=W`, `F=R`, `J=T`, `O=Z` and strips punctuation/spaces/braces):
   - **Top row (16 glyphs):** `B Y P A S S C T F Y O U C A N T`
   - **Bottom row (11 glyphs):** `R U S T S P E C T R O`

   Combined: `BYPASSCTFYOUCANTRUSTSPECTRO`

Formatting with the required `BYPASS_CTF{...}` wrapper and underscore word separators (matching the decoy format):

**Flag:**
```
BYPASS_CTF{YOU_CAN_TRUST_SPECTRO}
```

## Visual Evidence

![glyphs_grid.png](assets/glyphs_grid.png)

![specs_full.png](assets/specs_full.png)

---

## Reproduction

```bash
python3 solve/solve.py
```
