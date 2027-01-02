# 20 — The Last Choir

| | |
|---|---|
| Fayl | `The Last Choir.zip` → `choir` (Linux x86-64, stripped) + `choir.exe` |
| Flag | `0xV01D{QWJ33nW3WJtpWt3JWWt7QJQWJ3J3nnn37QJ3p3pnJQpJ777WnppJQ3W7nWJ7ppQpQnQnWJ37JpQ7tpt}` (79 belgi) |
| Solver | `choir_work/solve.c` (C DFS) · batafsil: `choir_work/WRITEUP.md` |

## 1. Qadam 1 — Input formati

`main` (`0x1140`): `fgets` → uzunlik aynan **87** (7 + 79 + 1), prefiks `0xV01D{`, oxirgi `}`. Ichki belgilar faqat alfavit `"J7pQ3nWt"` dan (har biri 0–7 indeksga).

## 2. Qadam 2 — Stack mashinasi

79 ta singer rekordi (20 bayt, 5×int32). Uch faza:

- **ACTIVATE** (`state==0`): `pos = (11*f0 + 7*count) % (79-count)`; `q = (a[pos] + 0xa0 − f0 − count) % 8`; `a[pos]` o‘chiriladi (memmove — kataklar yopiladi). `q ≤ 3` → leaf (PHASE2), `q > 3` → internal, birinchi bola `f0 = (3*f0 + 5*(q%4) + count + i) % 8`.
- **PHASE1** (`state==1`): ikkinchi bola `f0 = (3*f2 + f0 + r12 + H) % 8` — `H` (PHASE2 soni) va `r12` (oldingi PHASE2 bayti) ga bog‘liq.
- **PHASE2** (`state ≥ 2`): `hash = 73*f1 + 91*i + 357*f0 + 491*f2 + 27*f3 + 41*r12 + 6*f3*r12`; `col = hash % 2048`; `byte = TABLE[H*2048 + col]` (79×2048 = 161 792 bayt, ~89% nol). `byte == 0` → yomon. Yakuniy shart: `count == 79`, `H+1 == 79`, oxirgi bayt **19**.

## 3. Qadam 3 — Teskari yechish

`pos` faqat `f0` va `count` dan; `q` dan `val = (q + f0 + count) % 8` (160 % 8 = 0). Demak kirish belgilarini taxmin qilish shart emas — faqat `q ∈ 0..7` sinab, `val` hisoblanadi. DFS, `byte == 0` da kesish. Keyin o‘chirishlar **teskari tartibda** `insert` qilinib asl `a[79]` tiklanadi.

## 4. Natija

```bash
gcc -O2 -o choir_work/solve choir_work/solve.c
time ./choir_work/solve choir_work/choir    # ~19 s
printf '%s\n' '0xV01D{QWJ33nW3WJtpWt3JWWt7QJQWJ3J3nnn37QJ3p3pnJQpJ777WnppJQ3W7nWJ7ppQpQnQnWJ37JpQ7tpt}' | ./choir_work/choir
# Accepted
```
