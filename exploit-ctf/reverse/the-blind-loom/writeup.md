# 15 — The Blind Loom (binary)

| | |
|---|---|
| Fayl | `The Blind Loom.zip` → `loom` (Linux x86-64 PIE, stripped) + `loom.exe` |
| Flag | `0xV01D{eiysYngdaRhtHWTBVzCjLkqQDMuNoFvEbPcJwUfKSXmGxprA}` |
| Solver | `loom_work/solve.py` + `solve.c` (peeling) · batafsil: `loom_work/WRITEUP.md` |

## 1. Input formati

`main` (`0x1120`): uzunlik aynan **56** (7 + 48 + 1), prefiks `0xV01D{`, oxirgi `}`, ichki 48 belgi alfavitdan (`abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXY` — `l, I, O, Z` yo‘q) va har biri aynan bir marta. Belgilar alfavit indeksi `P[0..47]` ga aylanadi.

## 2. Ikki pass, ikkita halqa

`P` global massivga nusxalanadi, ikki pass: pass 0 (`A_mult=5, B_off=8, block=126`), pass 1 (`A_mult=13, B_off=31, block=119`). Har passda `0x2120 + block*42` dan 7 ta record (6 bayt). Har record:

```c
esi = (rec[2]*A_mult) % 48; edi = rec[1] + 96; flag = (rec[0] == 0xc0);
edx = (rec[3]*A_mult + B_off) % 48; edx = (rec[4]*esi + edx) % 48;
H(perm, edi, esi, edx, flag);
```

Passdan keyin transformatsiyalangan `perm` ning siklik qo‘shnilari `0x2060` dagi target jadval bilan `memcmp` qilinadi. Muammo: `F_0(P)` va `F_1(P)` sikllarining qo‘shniligi `T_0`, `T_1` ga teng bo‘lsin (boshlanish/yo‘nalish muhim emas).

## 3. `H`: rekursiya + leaf shuffle

`H` (`0x1520`) 7 ta recordni `l = 36, 30, …, 0` bo‘yicha qayta ishlaydi; `p1` har rekursiyada 16 ga kamayadi. Har passda `7 × 7^7 = 7^8 = 5 764 801` leaf. Leaf `N, k, mode` ni `b2, b3, b4` dan hisoblaydi (oyna tashqaridagi pozitsiyalar — keyingi holatdan o‘qiladi), keyin `perm[(3*A + B + t*A) % 48] = tmp[t]` copy-back.

## 4. Peeling (teskari yechish)

Leaf ketma-ketligi `P` ga bog‘liq emas — faqat recordlardan. `b2 = after[B]`, `b3 = after[(A+B)%48]`, `b4 = after[(2A+B)%48]` keyingi holatdan o‘qiladi, demak har leaf deterministik teskari aylantiriladi.

## 5. Yechish

1. Har pass uchun leaf ketma-ketligi hosil qilinadi.
2. Target siklning har bir dihedral varianti (48 aylanish × 2 yo‘nalish = 96) peel qilinadi; permutatsiya bo‘lganlari saqlanadi (har passda 96).
3. Ikkala pass kesishmasi — aynan **bitta** `P`:

```
P = 4, 8, 23, 17, 47, 12, 6, 3, 0, 40, 7, 18, 32, 45, 42, 26, 44, 24, 27, 9, 35, 10, 15, 39, 28, 36, 19, 37, 13, 30, 20, 29, 1, 38, 2, 33, 21, 43, 5, 34, 41, 46, 11, 31, 22, 14, 16, 25
```

```bash
cd loom_work && python3 solve.py     # ~92 soniya; ./loom → Accepted
```

Tuzoqlar: `B_off` pass 0 da 8 (20 emas), `rec[3]` ham `A_mult` ga ko‘paytiriladi, copy-back `3*A+B` dan boshlanadi.
