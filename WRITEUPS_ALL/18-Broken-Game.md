# 18 — The Broken Game (shaxmat)

| | |
|---|---|
| Fayl | `The Broken Game.zip` → `board.png` + `challenge.txt` (3 ta blob) |
| Holat | 🟡 Nomzod flag bor, lekin blob dalili hali yakuniy isbot emas |
| Nomzod | `0xV01D{Rxf4_Kd3_Bf1_Kc3}` (koordinata shakli: `0xV01D{f3f4_e4d3_g2f1_d3c3}`) |
| Solver | `broken_game/solve_final.py`, `solve_blobs.py`, `chess.py` |

## 1. Vazifa

`board.png` — shaxmat taxtasi. `challenge.txt`:

```
1  GM3DGYJRG4ZDKMRTGAZTGMZQMUYTEMJTGI2DEZBSGIZDQMZSGM2Q====
2  %73%75%30%40%57%36%7C%62%41%49
3  OBHGO2SRKVKHORKEIUYEITCJKNGHSOCTORTT2PI=
```

Flag = mate-in-3 ning birinchi 4 ta yurish (SAN).

## 2. Qadam 1 — Taxta

`chess.py` da hardcode qilingan (rasmdan o‘qilgan) pozitsiya:

```
Oq: Kh4, Qa4, Rf3, Rh5, Bg2, Bc1, Ne7, Pb4
Qora: Ke4, Qd5, Rc6, Pa5, Pb6, Pe5, Pf4
```

## 3. Qadam 2 — Mate-in-3 qidiruvi

`mate3all.py` / `mate4.py` / `brute_legal.py` — mate-in-3 birinchi yurishlar: `Qa3` (31 qora javob) va **`Rxf4`** (faqat 1 javob: `Kd3`). `Rxf4 Kd3` dan keyin oqning `Qd1` va `Bf1` ikkalasi ham faqat `Kc3` ga majbur qiladi, keyin `Nxd5#` (5-yurish, mate).

## 4. Qadam 3 — Qaysi ikkinchi oq yurish? (blob)

`Qd1` va `Bf1` farqini faqat bloblar hal qiladi:

- blob1: base32 → hex → baytlar. `blob1` ichida `14 == sq('g2')` (Bf1 manbasi) va `blob1 >> 2` da `5 == sq('f1')` (Bf1 nishoni).
- `f1 (5)` oddiy qisqartirishlarda (`blob1` id, `blob3 % 64`, `blob3 >> 2`, `blob2 >> 2`, `blob2 % 64`) yo‘q; `d1 (3)` esa `blob1` id va `blob3 >> 2` da bor.
- Xulosa (`solve_final.py`): `Bf1` — `g2/f1` juftligi blob1 da.

## 5. Tekshiruv

```bash
python3 broken_game/solve_final.py
# Rxf4 Kd3 Bf1 Kc3 — har yurish legal, yakuniy Nxd5# mate
# FLAG: 0xV01D{Rxf4_Kd3_Bf1_Kc3}
```

## 6. Nima haligacha ochiq

`Qd1` variant ham mate-in-3 beradi; blob talqini (qaysi blob, qaysi shift) `solve_blobs.py` da bir nechta variant sinab ko‘rilgan. `decode1.py … decode19.py` — 19 ta muvaffaqiyatsiz talqin. Flagni tasdiqlash uchun `solve_final.py` dagi blob mantiqini mustaqil qayta tekshirish kerak.
