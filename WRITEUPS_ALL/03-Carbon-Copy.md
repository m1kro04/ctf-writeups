# 03 — Carbon Copy

| | |
|---|---|
| Fayl | `Carbon Copy.zip` → `press09.img` (9 437 184 bayt) + `SHA256SUMS` |
| Flag | `0xV01D{P4P3R_TR41L_93K7_W6F2_C8X5}` |
| Solver | `solve_carbon_copy.py` |

## 1. Tekshiruv

```bash
unzip -o "Carbon Copy.zip" -d carbon_copy
(cd carbon_copy && sha256sum -c SHA256SUMS)   # OK
file carbon_copy/press09.img                    # MBR, partition 1: ID=0x6, start 2048, 16384 sectors
```

## 2. FAT16: FAT1 o‘chirilgan, FAT2 tirik

512 bayt/sektor, 1 sektor/klaster, 2 ta FAT, 512 ta root yozuv. FAT1 deyarli nol — o‘chirish ko‘zgula (mirror) yozishlar orasida uzilgan (`SHIFT.LOG`). **FAT2** orqali zanjirli o‘qish:

| Fayl | Start cluster | Hajm | Holat |
|---|---|---|---|
| `STATION.DB` | 13653 | 3072 | SQLite |
| `SERVICE.TXT` | 4475 | 1452 | DAQ2 + termo-boshliq qoidalari |
| `SHIFT.LOG` | 10607 | 136 | hodisa jurnali |
| `STATION.WAL` | 40 | 23088 | o‘chirilgan (`0xE5`) |

Ketma-ket (contiguous) o‘qish ishlamaydi — klasterlar tarqoq.

## 3. SQLite WAL: `sqlite3` uni ko‘rmaydi

`receipts` bo‘sh — barcha qatorlar WAL da. WAL magic `0x377f0682` (BE cheksum degan ma‘no), ammo haqiqiy cheksumlar **LE**. Qo‘lda replay: header (32 bayt) + har freym 24 bayt header + 1024 bayt sahifa; cheksum kumulativ (avvalgi + freym header 8 bayt + sahifa). 22 freym, barchasi to‘g‘ri; freymlar 0–19 alohida commit (`db_size=3`), 20 commit emas, 21 commit qiladi.

Har commit oldingi 6 qatorni **almashtiradi** → barcha commitlarni **union** qilish shart: 120 qator = 3 rulon × 40 receipt. Oxirgi commit qatorlarni tozalaydi. Production rulon — **V-731** (`log` jadvali: test rollar V-713, V-137).

## 4. DAQ2 bloklari

Format: `DAQ2` (4) + reel u16 + seq u16 (65536 da wrap) + CRC-32 (bytes 32..511) + 20 reserved + 480 bayt namuna juftliklari `[strobe, pin_bus]`.

Butun tasvirni skan: 612 ta `DAQ2`, 477 tasi CRC to‘g‘ri; 135 tasi `(reel,seq)` dublikat (CRC yomon). Har receipt: `first_seq` dan `blocks` ta blok (odatda 4, ba‘zida 3), keyin qirra aniqlanadi.

## 5. Signal → nuqtalar (960×32)

1. Strobe chegarasi 128; `edge='R'` ko‘tarilish, `'F'` tushish; o‘tishdan keyingi **birinchi** namunadagi bus latch qilinadi.
2. Birinchi `skip` ta latch tashlab, keyingi **96** tasi olinadi.
3. `direction='R'` chapdan o‘ngga, `'L'` o‘ngdan chapga; tile ustunlari `tile*96` dan; 10 tile × 96 = 960.
4. `pins` — bus bit 0..7 uchun jismoniy pinlar; bit == `active` bo‘lsa siyoh; qator = `4*pin + pass` (4 sweep × 8 pin = 32 qator).

## 6. Font

24 nuqta/belgi, 5×7 hujayra, har hujayra 4×4 nuqta, vertikal chegara 2 nuqta. Hujayralar to‘liq qora (16/16) yoki oq (0/16). 5×7 shablonlar bilan taqqoslash (ba‘zi belgilar ikki variantda). Natija:

```
0xV01D{P4P3R_TR41L_93K7_W6F2_C8X5}
```

## 7. Tekshiruv

```bash
python3 solve_carbon_copy.py
# [+] production roll: V-731  [+] V-731 receipts: 40  [+] valid DAQ2 blocks: 477
# 0xV01D{P4P3R_TR41L_93K7_W6F2_C8X5}
```

Tuzoqlar: FAT1, LE WAL cheksumi, commitlar almashtirishi, 135 dublikat, wrap, test rollar.
