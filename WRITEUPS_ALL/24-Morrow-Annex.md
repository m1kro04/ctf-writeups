# 24 — The Morrow Annex

| | |
|---|---|
| Fayl | `The Morrow Annex.zip` → statik o‘yin (`engine.js` + `case.js`), server yo‘q |
| Flag | `0xV01D{a33392f45b995a93e5966963bbdabf4b}` |
| Solver | `WRITEUPS_ALL/solve_morrow.py` |

## 1. Qadam 1 — Qoidalar (`engine.js` → `night`)

17×10 grid, start `(1,1)`, deadline 95. Har harakat 1 minute (avval oshiriladi):

- `#` — devor.
- `D` (esik) — `token` (B katagidan) va `(minute+2) % 5 <= 1` kerak.
- `C` (kamera) — faqat `minute % 4 == 3`.
- `E` (exit) — `stamps == 7` (1, 2, 3 kataklari) kerak.
- `B` → token; `1/2/3` → stamp bitlari; `W` — kutish.

Javob: eng qisqa, teng bo‘lsa leksikografik eng kichik (`D < L < R < U < W`).

## 2. Qadam 2 — BFS

Holat `(x, y, minute % 20, token, stamps)`: `20 = lcm(4,5)` — kelajakdagi barcha shartlar faqat `minute mod 20` ga bog‘liq. Harakatlar alifbo tartibida kengaytiriladi, `seen` birinchi tashrifda.

## 3. Natija

```
WIN 38 DDRRDDLLRRRRRRDDRRRRUUUURRDDDDUURUUUUR
flag: 0xV01D{a33392f45b995a93e5966963bbdabf4b}
```

```bash
python3 WRITEUPS_ALL/solve_morrow.py
```
