# 17 — The Blind Mosaic

| | |
|---|---|
| Fayl | `The Blind Mosaic.zip` → `measurements.json` (32×32 nonogram + 547 patch) |
| Flag | `0xV01D{0beb089d49cd286870310d87a5a9a119}` |
| Solver | `writeups/The Blind Mosaic/solve.py` · qayta tekshirildi ✅ |

## 1. Qadam 1 — Nomzod maskalar

Har clue uchun barcha 32-bit maskalar rekursiv hosil qilinadi (run lar orasida kamida bitta bo‘sh katak, qolgan runlarga joy qoldirib).

## 2. Qadam 2 — Tarqatish (propagation)

Qator/ustun nomzodlari allaqachon aniqlangan kataklar bilan filtrlash; barcha nomzodlarda bir xil qiymatli katak majburiy. Qator va ustun o‘zgarishsiz qolguncha almashtirish.

## 3. Qadam 3 — Backtracking

Noma‘lum katak qolsa — birinchi katakda `0` keyin `1` sinab, rekursiya. Yakunda barcha clue va patchlar tekshiriladi.

## 4. Natija

Yechilgan grid (1024 belgi, row-major, `1`=to‘ldirilgan) SHA-256 → `0xV01D{0beb089d49cd286870310d87a5a9a119}`. Grid va to‘liq tekshiruv: `writeups/The Blind Mosaic/writeup.md`.

```bash
python3 'writeups/The Blind Mosaic/solve.py'
```
