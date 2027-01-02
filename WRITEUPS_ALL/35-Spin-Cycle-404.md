# 35 — Spin Cycle 404 (web)

| | |
|---|---|
| Target | `https://spin.voidteamjo.com` (`room: 1`) |
| Flag | `0xV01D{d2bec8f5067882472d8d89a8f509c5dd0c36}` |
| Solver | `Spin_Cycle_404/solve.py` + `state.json` |

## 1. Qadam 1 — Ma’lumot

```bash
curl -X POST https://spin.voidteamjo.com/api/midnight -H 'Content-Type: application/json' \
  -d '{"room":1,"action":"load","lang":"en"}'
```

Ikki mashina, har biri 15 cho‘p (A–O) + dial `h`. 20 harfli (A–E, ketma-ket takror yo‘q) bitta dastur ikkala mashinani ham tuzatishi kerak. Loop lar:

| Drum | Start | Target |
|---|---|---|
| 1 | `BFGDCNKJMILEOAH`, h=4 | `HGILCBFNEJDMOKA`, h=7 |
| 2 | `GCKADINMHFLEJBO`, h=8 | `CFGHKIEOLBAMJDN`, h=5 |

A: `11,3,0,5,9` · B: `2,4,9,3,6` · C: `8,10,1,14,3` · D: `4,7,14,10,13` · E: `10,2,1,6,0`

## 2. Qadam 2 — Qoidalar

Har buyruq, har drum alohida: 1) `h` toq bo‘lsa loopdagi cho‘plar keyingi pozitsiyaga, juft bo‘lsa oldingi pozitsiyaga (wrap); 2) loopning **birinchi** pozitsiyasidagi cho‘pni olish; 3) `h = (old h + 1 + command index + sock index) mod 11` — **command index = buyruq harfi qiymati** (A=0), qadam raqami emas (bu xato bir necha soat olgan).

## 3. Qadam 3 — Meet-in-the-middle

5 × 4¹⁹ juda katta. Oldinga 10 qadam (1 310 720 dastur), orqaga 10 qadam (eskisini `h` ni `1 + command + sock` ayirish bilan tiklash, pariteti aylanish yo‘nalishini beradi). Mos holatlarni yopishtirish, 10 va 11 harflar farqli bo‘lishini tekshirish.

## 4. Natija

```
ADCECDCDBACBDEADCEDE
```

Har ikkala drum target string va dial (7 va 5) ga yetadi — `Spin_Cycle_404/writeup.md` da 20 qadamlik replay jadvali bor.

```bash
python3 Spin_Cycle_404/solve.py   # --fetch / --submit
```
