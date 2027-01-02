# 31 — voidKernelDriver

| | |
|---|---|
| Fayl | `voidKernelDriver.zip` → `voidKernelDriver.sys` (7 416 bayt) |
| Holat | 🔴 `work/vk/secrets.txt` bo‘sh — flag topilmagan |
| Solver | `work/vk/exploit.cpp`, `work/vk/patch.py`, `work/vk/decomp.c` |

## 1. Qadam 1 — Dispatch (`0x1000`)

IRP: `*(char **)(param_2 + 0xb8)` InputBuffer, birinchi bayt `0x0e`, uzunliklar ≥ 0x10, `*(u64 *)(param_2 + 0x18)` 8 ga tekis. IOCTL kodi **InputBuffer pointer ning pastki 32 biti** (`*(int *)(sp+0x18)`):

| Kod | Harakat |
|---|---|
| `0x222000` | `MmMapIoSpace(pa, 8)` → read `buf+8` |
| `0x222001` | `MmMapIoSpace(pa, 8)` → write `buf+8` |
| `0x222008` | `MmCopyMemory(pa as PFN, 8)` → read |

## 2. Qadam 2 — INIT tuzog‘i

`FUN_14000502c`: `.data[0]` magic `0x2b992ddfa232` bo‘lsa `int 29h` (IRQ9 IDT handler orqali davom); aks holda `.data[1] = ~value` va normal qaytish. `patch.py`: file offset `0xe00` ni magic emas, nol bo‘lmagan qiymatga o‘zgartiradi.

## 3. Qadam 3 — Exploit

`NtAllocateVirtualMemory` da `0x222000` da 0x2000 bayt → `rb = base`, `wb = base + 1` (pastki dword `0x222001`). `CreateFileW(L"\\\\.\\VoidDriver")`. `read8(pa)` har 8 bayt skan: `0xV01D{` patternni (har offsetda) qidirib, `}` gacha o‘qiydi, charset tekshiradi → flag.

## 4. Holat

Windows VM (SAM/SYSTEM hive dump lar, `exploit64.exe`, `dumpPA.exe`) bilan sinov qilingan, lekin `secrets.txt` bo‘sh. Flag nomi yozilmagan — haqiqiy Windows da `exploit64.exe` ni ishga tushirib `secrets.txt` ga yozish kerak.
