# 14 — The Silent Frequency

| | |
|---|---|
| Fayl | `Silent_frequency.zip` → `beneath_the_surface.png` (1024×1024 RGB) |
| Flag | `0xV01D{b3l0w_th3_v1s1bl3_5p3ctrum}` |
| Solver | `solve_silent_frequency.py` (rasm papkasi ildizida bo‘lishi kerak) |

## 1. Qadam 1 — FFT

PNG metadata yo‘q (faqat IHDR/IDAT/IEND). Har kanal uchun `fftshift(fft2(channel − mean))`, magnitude, log ko‘rinish. Markazda (r < 240) birinchi spektr (B kanalida eng aniq):

```
THE TIDE IS CURVED / B: UNWRAP THE RIGHT HALF / r=240..455, angle=-pi/2..pi/2
ANGLE LEFT TO RIGHT; RADIUS DOWN / DC ORIGIN / Y DOWN / LOG MAGNITUDE
```

## 2. Qadam 2 — Polar unwrap

`x = r·cos(θ), y = r·sin(θ)`, θ chapdan o‘ngga `−π/2 … π/2`, r yuqoridan pastga `240 → 455`, origin `(512,512)`, Y down. Ikkinchi spektr:

```
THE SECOND SPECTRUM / R: r=420, n=512    G: r=300, n=256
i=0..n-1; theta=pi*(i+0.5)/n / x=round(q*cos(theta)); y=round(q*sin(theta))
q=r-2 vs r+2; INNER>OUTER = 1 / DC ORIGIN / Y DOWN / MAGNITUDE / MSB FIRST
AES-256-GCM: G IS KEY / R = NONCE(12) || CT || TAG(16) / AAD: NONE / STRIP NUL PADDING
```

## 3. Qadam 3 — Bit olish

Har kanal halqasida: ichki `q = r−2`, tashqi `q = r+2`; `INNER > OUTER` → 1, aks holda 0; MSB-first. `θ ∈ (0, π)` → `sin(θ) > 0` → nuqtalar pastda (`512 + y`, `512 − y` emas).

| Kanal | r | n | Bayt | Ma’nosi |
|---|---|---|---|---|
| **G** | 300 | 256 | 32 | AES-256 kaliti |
| **R** | 420 | 512 | 64 | NONCE(12) ‖ CT(36) ‖ TAG(16) |

Kalit: `1a0df0c4590cc58d43bc13b438ca0f4e5ea397bbb6ee33fcac707cddafd37652`
R: `b909162110342cb1a9515d0c852299ad21556f759c32228517465462aa8f61ab93dc335716f2bc03a57d3a1193764b774fa60a1650602a550efa888a3abd60b0`

## 4. Qadam 4 — AES-256-GCM

`AESGCM(key).decrypt(nonce, ct+tag, None)` → `0xV01D{b3l0w_th3_v1s1bl3_5p3ctrum}\x00\x00` — oxirgi 2 NUL padding olib tashlanadi.

```bash
cp Silent_frequency.zip . && unzip Silent_frequency.zip   # beneath_the_surface.png
python3 solve_silent_frequency.py
```
