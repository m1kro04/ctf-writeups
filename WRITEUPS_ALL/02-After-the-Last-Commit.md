# 02 — After the Last Commit

| | |
|---|---|
| Fayl | `After the Last Commit.zip` → `dispatch.sqlite` (20480 bayt) + `journal.bin` (135992 bayt, detached WAL) + `README.md` |
| Flag | `0xV01D{0829d0d84110ecbe51558bce4fea56c2}` |
| Solver | `WRITEUPS_ALL/solve_aftercommit.py` |

## 1. Vazifa

Cleanup tranzaksiyasi — `PURGE` eventini o‘z ichiga olgan **birinchi committed** holat. `PURGE` dan **oldingi** committed holatni toping. Shu holatdagi `dispatch` jadvalidan `status='authorized'` qatorlarni `dispatch_id` bo‘yicha saralab, `code` larni `:` bilan birlashtirib, SHA-256, birinchi 32 hex → `0xV01D{...}`. WAL freymi `database size != 0` bo‘lsa — commit chegarasi.

## 2. Qadam 1 — WAL geometriyasi

```bash
python3 -c "import struct; d=open('aftercommit/journal.bin','rb').read(); print(hex(struct.unpack('>I',d[:4])[0]), struct.unpack('>I',d[8:12])[0])"
# 0x377f0682  4096
```

- Header 32 bayt, har freym: 24 bayt header + 4096 bayt sahifa. Jami 33 freym.
- Commit freymlari: 2, 4, 6, …, 28, 29, 32, 33 (freym raqami 1-indexed, `dbsize != 0`).

## 3. Qadam 2 — Har commit da holatni o‘qish (nusxada!)

Asl fayllarga tegmaslik uchun: `dispatch.sqlite` ni nusxalab, `journal.bin` ning faqat shu commit gacha bo‘lgan prefiksini `*.db-wal` qilib yozib, `mode=ro` da ochish. Keyingi commit ni sinashdan oldin nusxani yangilash.

## 4. Qadam 3 — PURGE ni topish

| Commit (freymlar) | events |
|---|---|
| ≤ 2 … ≤ 28 | `handover-0 … handover-13` (yangi event har commit da) |
| ≤ 29 | o‘zgarishsiz (dispatch ham 150 ta) |
| **≤ 32** | **`PURGE` + dispatch 150 → 133** |
| ≤ 33 | keyingi |

Demak `PURGE` birinchi marta commit 32 da; kerakli holat — **commit 29**.

## 5. Qadam 4 — Javob

Commit 29 da `authorized` qatorlar (17 ta):

```
a4206d552f67f542db4ddcc8:3cbe04a0c5c633444400f349:31b9a3e91da12ffc8017677f:ba01f6614a8ac3369e7ae716:d8ece438891cfc0039359956:ac6a38813cc35e5662bbf921:7b98115b66fa1dee5c809880:c4cd6e3c8e5a38ff2be3da28:cc750ba5b4f68b7973982307:db04f5bb29a4a2fcea23c6fb:1682344d994fdeee773707f2:21f2bc78aa34e5bd80f191dc:1ba2c38705e7f92f29cd5a8d:d8133edc6ffe5893c9d775fe:88e6c4cfd545f45e522d3c98:4b0d060bb785236a66f950f9:838a28df85e11316c90b88d9
```

```bash
python3 WRITEUPS_ALL/solve_aftercommit.py
# flag: 0xV01D{0829d0d84110ecbe51558bce4fea56c2}
```

## 6. Tuzoqlar

- Aslga SQLite ochish WAL ni checkpoint qiladi — dalil buziladi.
- `dbsize == 0` freymlar commit emas (faqat sahifa yozuvi).
- Yakuniy holat (`PURGE` dan keyin) emas, **oldingi** commit kerak.
