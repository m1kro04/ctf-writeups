# 06 — Ghost Floor

| | |
|---|---|
| Fayl | `Ghost Floor.zip` → statik o‘yin (`engine.js` + `case.js`), server yo‘q |
| Flag | `0xV01D{151ab273897df1cb19f9e1382814f5c5}` |
| Solver | `writeups/Ghost Floor/solve.py` · Tekshiruv: 2027-01-02 da qayta ishga tushirildi ✅ |

## 1. Ma’lumot

17×10 grid, start `(1,1)`, `echoes` 13 faza, `limit: 80`, `exitPhase: 11`. Qoidalar `engine.js` ning `ghost()` funksiyasida.

## 2. Qadam 1 — Qoidalarni o‘qish

Har harakat 1 tick (tick **avval** oshiriladi, keyin yangi katak tekshiriladi):

- `#` — devor.
- `A/B/C` (shutter) — faqat yangi tick da `echoes[ticks % 13]` ichida bo‘lsa.
- `!` (sweep) — faqat `(ticks + 2*x + y) % 4 >= 2` bo‘lsa.
- `G` (exit) — faqat `ticks % 13 == 11` bo‘lsa.

Javob: eng qisqa, teng bo‘lsa leksikografik eng kichik (`D < L < R < U < W`).

## 3. Qadam 2 — BFS

Holat `(x, y, ticks % 13)` — absolyut tick shart emas, faqat faza. 17×10×13 = 2210 holat. Harakatlar alifbo tartibida kengaytiriladi, `seen` birinchi tashrifda belgilash — birinchi `G` eng qisqa va leksikografik eng kichik replay.

## 4. Natija

```
WIN 37 DDDRLRRUUURRDDDDURRDDRRRRUULUURRURRWR
flag: 0xV01D{151ab273897df1cb19f9e1382814f5c5}
```

Tekshiruv (Node, `engine.js`): `{ p: [15, 1], ticks: 37 }` — `[15,1]` `G` katagi, `37 % 13 = 11 = exitPhase`.

```bash
python3 'writeups/Ghost Floor/solve.py'
```
