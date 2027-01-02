# 36 — The Pigeon Post (web)

| | |
|---|---|
| Target | `https://pigeon.voidteamjo.com` (`room: 0`) |
| Flag | `0xV01D{262942754a2eed96f26af05c11c0c6160310}` |
| Solver | `The_Pigeon_Post/solve.py` + `state.json` |

## 1. Qadam 1 — Ma’lumot

```bash
curl -X POST https://pigeon.voidteamjo.com/api/midnight -H 'Content-Type: application/json' \
  -d '{"room":0,"action":"load","lang":"en"}'
```

10 ta kabutar (A–J), 24 ta race slip: har biri finish tartibi + chop etilgan score. Uchta score yolg‘on (±2). Bitta maxfiy VIP juftlik teskari bo‘lsa +2 (jami 3).

## 2. Qadam 2 — Baholash

Slipning base score = finish ga nisbatan Kendall-tau masofasi (teskari juftliklar soni). Haqiqiy score = base + (VIP teskari bo‘lsa 2). 21 ta slip aniq mos kelishi shart, 3 tasi ±2.

## 3. Qadam 3 — Qidiruv

10! = 3.6 mln finish × 45 VIP juftlik. Tartibni 45-bit maskaga aylantirish: base score = `popcount(slip_mask XOR finish_mask)`. `printed − base ∈ {−2, 0, 2, 4}` bo‘lmasa finish rad etiladi.

## 4. Natija

```
IFGJADBHEC EG 1 16 21
```

VIP juftlik **E–G**; yolg‘on slippolar 1 (+2), 16 (−2), 21 (−2). Yuborishdan keyin `0xV01D{262942754a2eed96f26af05c11c0c6160310}`.

```bash
python3 The_Pigeon_Post/solve.py   # --fetch / --submit
```
