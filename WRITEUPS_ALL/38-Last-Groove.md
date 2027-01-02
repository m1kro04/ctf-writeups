# 38 — The Last Groove

| | |
|---|---|
| Fayl | `challenge.rar` → `challenge/record.png` (2000×2000 RGB) + `liner_notes.txt` |
| Holat | 🔴 **Flag topilmagan.** Spiral geometriyasi aniq; PCM → flag bosqichi ochiq. |
| Manba | `work/misc/challenge/` |

## 1. Qadam 1 — Liner notes

Spiral, tashqaridan ichkariga: `N=150` aylanma, `M=800` belgi/aylanma, `N*M=120 000` belgi. `R0=920 → R1=220`, markaz `(1000, 1000)`, `x` o‘ng, `y` past:

```
theta(i)  = 2*pi * i / M
r_base(i) = R0 - (R0 - R1) * i / (N*M)
r(i)      = r_base(i) + d(i)        # d(i) = signal
```

Playback: mono PCM, 12000 sample/s, 10.0 soniya = **120 000 sample = `N*M`**.

## 2. Qadam 2 — Ridge topish (boshlang‘ich urinish)

Har `i` uchun `r_base ± 12` oralig‘ida eng yorug‘ piksellarni qidirish — bu **yomon**: `d` ning `−12..0` ga og‘ishi va faqat 39 ta unikal qiymat chiqdi (groove qora chiziq, yorug‘ ridge emas; markaz `1000,1000` da r=920 da mean 43.7, r=900 da 63.9).

## 3. Qadam 3 — To‘g‘ri yondashuv (qolgan ish)

1. Markazni aniq o‘lchash (rasm chekkasi 0..1999 → markaz 999.5 yoki 1000 — tasdiqlanishi kerak).
2. Har `i` da radial profilda **qora** groove chizig‘ini topish: `r_base ± 8` da eng qorong‘i piksel (yoki gradient minimumi), subpiksel aniqlikka interpolatsiya.
3. `d(i) = r(i) − r_base(i)` ni PCM sample ga o‘tkazish: `sample = round(d * scale)` — `scale` va offset (masalan `d ∈ [−12, 12]` → int16) qayta tiklanishi kerak.
4. PCM ni tinglash / spektrogramma: flag `0xV01D{...}` matn yoki LSB da bo‘lishi mumkin.

**Xulosa:** flag yozilmagan — topilgach shu faylga qo‘shish.
