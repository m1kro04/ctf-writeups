# 21 — The Last Night Bus

| | |
|---|---|
| Fayl | `The Last Night Bus.zip` → `trips.json` (2 573 trip, 54 node) |
| Flag | `0xV01D{1fcd6efb707b35d1e292868d8dfed73a}` |
| Solver | `writeups/The Last Night Bus/solve.py` · qayta tekshirildi ✅ |

## 1. Qadamlar

1. `P00` dan 0 daqiqada start; trip `departure >= current arrival` bo‘lsa olinadi; fare yig‘iladi; stamp kelganda olinadi.
2. Chegara: fare ≤ **116**; `EXIT` ga barcha 6 stamp (`ABCDEF`) bilan.
3. Tie-break: eng erta kelish → eng kichik fare → leksikografik eng kichik trip ID tuple.

## 2. Kuzatuv

Har stamp (`A`–`F`) aynan bitta trip da (fare 5), zanjir `P00 → P01 (A) → … → P11 (F) → P12 → EXIT`. Solver baribir umumiy (butun jadval qidiruv).

## 3. Dijkstra

Priority queue `(arrival, fare, tuple_of_ids)`. Har qirra kelish vaqtini oshiradi, fare musbat. Pareto kesish `(node, mask, fare)` da: avvalgi kelish + leksikografik kichik bo‘lgan state yetarli. Birinchi `EXIT` + to‘liq mask — optimal.

## 4. Natija

13 trip, kelish **249**, fare **79** (≤ 116):

```
53e747a7d9fd P00 -> P01  1  12 fare 5  A
bc34e2f598db P01 -> P02 21  32 fare 5
79642fc31965 P02 -> P03 41  52 fare 5  B
5da1cf5ea77e P03 -> P04 61  72 fare 5
2fc9b1dfb790 P04 -> P05 81  92 fare 5  C
b6a97941c6f9 P05 -> P06 101 112 fare 5
0776b2b11bbd P06 -> P07 121 132 fare 5  D
050cf2dfc502 P07 -> P08 141 152 fare 5
80798ae5ee75 P08 -> P09 161 172 fare 5  E
ad4ef2b3ece5 P09 -> P10 181 192 fare 5
0e0b377e35fd P10 -> P11 201 212 fare 5  F
b2640edec483 P11 -> P12 221 232 fare 5
ccd03e183eda P12 -> EXIT 243 249 fare 19
```

```bash
python3 'writeups/The Last Night Bus/solve.py'
# flag: 0xV01D{1fcd6efb707b35d1e292868d8dfed73a}
```
