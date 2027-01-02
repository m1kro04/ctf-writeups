# 16 — The Loom (loom.png, cellular automaton)

| | |
|---|---|
| Fayl | `loom.png` (180×320, 6 ta rang) |
| Flag | `0xV01D{th3_l00m_r3m3mb3rs_th1s_d4wn}` |
| Solver | `solve_loom.py` (qayta tekshirildi ✅) |

## 1. Qoida

Fabrining qoidasi: `next[x] = F[(x+y) % 2][prev[x-1], prev[x], prev[x+1]]`, chegaralar aylanma (wrap). 432 ta kirish (2 paritet × 6³) rasm ichidagi barcha qatorlardan kuzatiladi va chekkada ham tasdiqlanadi.

## 2. Qadam 1 — Qoidani o‘rganish

Ranglar sorted-RGB ketma-ketligiga `0..5` indekslanadi. Har `y` va `x` uchun `rule[(x+y)%2, g[y][x-1], g[y][x], g[y][x+1]] = g[y+1][x]` yoziladi → 432 ta kirish, bir xil kalit bir xil qiymat beradi.

## 3. Qadam 2 — Bir qadamni teskari aylantirish

Faylning 0-qatori aslida 2-qator; `y=1` da `reverse_step(g[0])`: boshlang‘ich juftlik `(P[0], P[1])` ni alohida sinab, keyingi kataklarni DP bilan juftliklar `(P[x-1], P[x])` holatida kengaytirish; oxirida siklik yopilish (`nxt[W-1]` va `nxt[0]` tekshiruvi) talab qilinadi.

## 4. Qadam 3 — Dekodlash

Hue permutatsiyasi `PI = (0, 1, 4, 5, 3, 2)` (sorted-RGB yorliq → haqiqiy base-6 raqam). Uchliklar → bayt: `d0*36 + d1*6 + d2`. Birinchi `}` gacha kesiladi:

```bash
python3 solve_loom.py
# 0xV01D{th3_l00m_r3m3mb3rs_th1s_d4wn}
```

## 5. Izoh

Bu `The Blind Loom` (binary, #15) dan **alohida** topshiriq — nom bir xil, yechim boshqacha. `loom_preview.png` / `compare_morningrise.png` — yordamchi tasvirlar, flagda aloqasi yo‘q.
