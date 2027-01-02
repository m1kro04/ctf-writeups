# 12 — Quorum at Midnight

| | |
|---|---|
| Fayl | `Quorum at Midnight.zip` → `keyring.json` (16 RSA kalit: A–D × epoch 0–3), `ballots.json` (320 ballot) |
| Flag | `0xV01D{09377b3d6e71ac7a337932b19e2cd339}` |
| Solver | `writeups/Quorum at Midnight/solve.py` · qayta tekshirildi ✅ |

## 1. Qadamlar

1. Har ballot: `vote` ning kanonik JSON i (sorted keys, compact, ASCII) RSA-PSS (SHA-256, MGF1-SHA256, **salt = 32 bayt**) bilan desk:epoch kalitida tekshiriladi.
2. Epoch qoidasi: round `r` da desk epoch = `r // 5` (20 round, har epoch 5 round).
3. `(round, option) → set(desk)` hisoblanadi; **faqat 3+ desk** bo‘lgan option g‘olib.
4. G‘olib option ID larni round tartibida `:` bilan, SHA-256, birinchi 32 hex.

## 2. Natija

```
valid ballots: 80 of 320
```

Har round da A, B, C bitta option ga, D yolg‘iz boshqa option ga ovoz beradi — g‘olib har doim yagona:

```
round 0:  d1e9c18f8d7a690b (A,B,C)   round 10: 264615b419e8ef39
round 1:  c4a3e3de3a7964be             round 11: 49eb396ad5f8b0fc
round 2:  5661bd122ee9cfd9             round 12: 52e619c19408eecb
round 3:  3924e7118e4280db             round 13: b526dfb96eca49df
round 4:  774799984668f709             round 14: dc121f59c9f6b03a
round 5:  4fb999f52a97e651             round 15: d553fab2708d21dd
round 6:  215981b7e5d43e0c             round 16: 19a54f259caeadd0
round 7:  3d8b31fb9a206803             round 17: 3c59051871fb7172
round 8:  7f934ac6a07e2b87             round 18: 1af64914eebfbb6a
round 9:  09fc060d9a7c31d1             round 19: 68645d185c0bd469
flag: 0xV01D{09377b3d6e71ac7a337932b19e2cd339}
```

```bash
python3 'writeups/Quorum at Midnight/solve.py'   # cryptography kerak
```
