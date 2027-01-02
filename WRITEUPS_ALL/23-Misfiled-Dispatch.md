# 23 — The Misfiled Dispatch

| | |
|---|---|
| Fayl | `The Misfiled Dispatch.zip` → `trays.json` (72 id, 188 edge, 46 spacing) |
| Flag | `0xV01D{ff6295b2fe3eef9c6715a2697769044e}` |
| Solver | `WRITEUPS_ALL/solve_misfiled.py` |

## 1. Vazifa

72 ta tray ID ni aynan bir marta tartiblash: har `[a,b]` edge → `a` `b` dan oldin; har `[a,b,k]` spacing → `pos[b] − pos[a] = k`. Javob: ID lar `:` bilan, SHA-256, birinchi 32 hex.

## 2. Qadam 1 — Spacing komponentlari

Spacinglar weighted union-find / BFS orqali komponentlarga bo‘linadi: har komponent ichida nisbi offsetlar qat‘iy (25 komponent: 20 ta, 10 ta, 5 ta × 2, 4 ta, 2 ta × 6, 1 ta × 12). Komponent ichida yagona ozodlik — komponentning boshlang‘ich pozitsiyasi.

## 3. Qadam 2 — Backtracking

Komponentlar kattasidan kichikka; har komponent uchun barcha mumkin bo‘lgan bazalarni sinash, band pozitsiya va edge buzilishini tekshirish, keyin keyingi komponent. Birinchi to‘liq joylashuv — yagona umumiy tartib.

## 4. Natija

```bash
python3 WRITEUPS_ALL/solve_misfiled.py
# flag: 0xV01D{ff6295b2fe3eef9c6715a2697769044e}
```
