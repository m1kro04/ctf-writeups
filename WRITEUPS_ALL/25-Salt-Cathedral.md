# 25 — The Salt Cathedral (5 bosqich, sealed vault)

| | |
|---|---|
| Fayl | `The-Salt-Cathedral.zip` → `vault.py` + `01/` (`choir.json`) |
| Flag | `0xV01D{the_bells_below_the_tide_3ff04ea03de2a0ec5690cb55}` |
| Solver | `writeups/The Salt Cathedral/solve01.py … solve05.py` · batafsil: `writeups/The Salt Cathedral/writeup.md` |

## 0. Vault

Har bosqich `vault.py` orqali: javob baytlari → `HKDF-SHA256` (header `info`) → AEAD ZIP. `python3 vault.py 01 01.bin` keyingi katalogni ochadi.

## 1. Bosqich 1 — Soundings (rigid-body)

`choir.json`: 8 stall × 40 nuqta, `overlap: 12`. Har stall `p → R·p + t`, `R` — signed permutation (det = +1). Har ordered juftlik uchun nuqta juftligidan (`t` ni fiks) moslashtirish; faqat det = +1 (det = −1 — looking-glass echo). BFS 0-stalldan. Javob: 8 pose × (9 signed byte R + 3× int32 BE t) = **168 bayt**.

## 2. Bosqich 2 — Quorum

`ballots.json`: 8 Ed25519 kalit, 272 slip. Slip to‘g‘ri: imzo `b"SALT/1" + 0x00 + body`, body birinchi 12 bayt — bosqich 1 da ko‘rilgan nuqta, kamida 3 stall ko‘rgan, signer o‘zi ko‘rgan. Body: ≥ 2 distinct qualified signer. **32 accepted** 48-bayt body, koordinata bo‘yicha saralash → **1536 bayt**.

## 3. Bosqich 3 — Three watermarks

Har accepted body: 12 koordinata bayt tashlab, qolgan 36 bayt = 12 × 3-bayt BE integer (`k=0,1,2` × lane 0..3). Har lane — `GF(65537)` ustida daraja < 96 ko‘phad `F`; o‘lchov = `F(x+Z)` ning `Z^k` koeffitsienti (Taylor). 32 abscissa × 3 = 96 tenglama → Gauss eliminatsiyasi mod 65537. Javob: koeffitsientlar daraja tartibida, lane 0..3, har biri 3-bayt BE → **1152 bayt**.

## 4. Bosqich 4 — 137 tides

Koeffitsient transkripti = 24 ta 4×4 matritsa (row-major, `GF(65537)`). 6-simvollik L-system (`rewrite`, `shift`, root 4, phase 0, depth 137); `[start, end)` intervali decimal. Har simvol: `acc ← M[4*s + phase] · acc`, keyin `phase ← shift[s][phase]` (butun bloklar O(1), qisman — rekursiya). Javob: final phase byte + final matritsa (row-major, 3-bayt BE) = **49 bayt**, final phase = 2.

## 5. Bosqich 5 — Last bell

16 X25519 listener private + 16 bell public. `T` = bosqich 4 javobi (49 bayt). `w[i][j] = SHA256(b"BELL" || 0x00 || T || i || j || S_ij)` BE int mod `p = 2^61 − 1`. Ledger: barcha bijeksiyalar `π` mahsuloti `∏ w[i,π(i)]` ni `inv(π) mod 4` bo‘yicha yig‘ish (subset DP: `dp[mask][inv mod 4]`). Javob: 4 ta u64 BE:

```
[302893146013289633, 1162625627430462270, 1700630227884264664, 417962912818436450]
```

## 6. Tekshiruv

```bash
cd work/salt/The-Salt-Cathedral
python3 ../../solve01.py && python3 vault.py 01 ../01.bin   # … 05 gacha
cat finish/flag.txt   # 0xV01D{the_bells_below_the_tide_3ff04ea03de2a0ec5690cb55}
```
