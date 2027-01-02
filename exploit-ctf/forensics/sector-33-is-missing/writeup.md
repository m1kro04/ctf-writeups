# 13 — Sector 33 Is Missing

| | |
|---|---|
| Fayl | `Sector 33 Is Missing.zip` → `depot.img` (1 474 560 bayt = 1.44 MiB FAT12) |
| Flag | `0xV01D{16c8344d1ed6b826b7a5b39ce71c6d6a}` |
| Solver | `writeups/Sector 33 Is Missing/solve.py` · qayta tekshirildi ✅ |

## 1. Qadam 1 — Geometiya

Boot sector: 512/sektor, 1 sektor/klaster, 1 reserved, 2 FAT × 9 = 18, root 224×32 = 14 sektor. Data maydoni **33-sektordan** boshlanadi (shu bois nom). Cluster `N` offseti: `(33 + (N-2)) * 512`.

## 2. Qadam 2 — O‘chirilgan fayl

Root katalogining birinchi yozuvi o‘chirilgan (`0xE5`, `?ECOVER LOG`, attr `0x20`): start cluster **1875**, size **11611**. FAT zanjiri tozalangan — footer orqali yurish kerak.

## 3. Qadam 3 — DPOT footer

Har 512 bayt fragmentda 496 dan: magic `DPOT`, next cluster (u16 LE), used bytes (u16 LE), CRC32 (u32 LE), 4 reserved. `0` — zanjir oxiri. Har fragmentning used prefiksini CRC32 bilan tekshirish.

## 4. Qadam 4 — Yig‘ish

24 fragment: `1875, 454, 649, 147, 294, 1502, 1064, 2022, 391, 1062, 2365, 1654, 1178, 1486, 2075, 2382, 1079, 1020, 67, 1074, 1505, 1225, 1436, 718`. Prefiklar yig‘ilib 11611 baytga kesiladi → UTF-8 JSON. `disposition == "verified"` qatorlar `event` bo‘yicha saralanib `value` lar `:` bilan, SHA-256:

```
verified: 20 of 140 events: [0, 7, 14, …, 133]   (qadam 7)
flag: 0xV01D{16c8344d1ed6b826b7a5b39ce71c6d6a}
```

```bash
python3 'writeups/Sector 33 Is Missing/solve.py'
```
