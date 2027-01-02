# 27 — VOID (VOIDUAF)

| | |
|---|---|
| Fayl | `VOID.zip` → `VOIDUAF.exe` (Windows, 16 384 bayt, port 1337) |
| Holat | 🟡 Exploit tayyor; flag server `environ` da |
| Solver | `void/solve.py` (Wine yoki remote `HOST/PORT`) |

## 1. Qadam 1 — Ticket struct

`HeapAlloc(0x38)`: `+0x00 subject[32]`, `+0x20 funcptr` (odatda `0x1130 print_ticket`), `+0x28 data_ptr` (0x100 bufer), `+0x30 size`. Menu 6 → ticket: 1 New, 2 View, 3 Close, 4 Edit, 5 Reply, 6 DelReply. **Close faqat 0x38 struct ni free qiladi; Reply(0x38) shu chunkni qayta ishlatadi.**

## 2. Qadam 2 — Base leak

`New → Close → Reply(0x38, 32×'A') → View`: `print_ticket` ning `printf("Subject: %s", chunk)` 32 subject baytidan oshib funcptr ni chop etadi → `base = leak − 0x1130`.

## 3. Qadam 3 — Stack leak (format string)

`DelReply → Reply(0x38, funcptr = base+0x1070 printf, fmt = 14×"%p") → View`: stack argumentlari `[R+0x20]` dan boshlanadi: `vals[0] = &choice`, `vals[4] = cookie`, `vals[6..9]` = saved rdi/rsi/rbp/rbx, `vals[10]` = ret.

## 4. Qadam 4 — RIP nazorati

`DelReply → Reply(0x38, data_ptr = &choice, size = 72) → Edit` `fread` smash: `choice=7`, cookie, saved reglar qaytariladi, `ret = base+0x153b` (ret gadget), keyin `base+0x1180` (nested menu).

## 5. Qadam 5 — Arbitrary read

Nested menu da: `New → Close → Reply(funcptr = base+0x114d, data_ptr = target, size = N) → View`. `0x114d` — `mov ecx,1; call __acrt_iob_func; mov r8,[rbx+0x30]; mov edx,1; mov rcx,[rbx+0x28]; mov r9,rax; call fwrite` — arbitrary `fwrite(target, 1, size, stdout)`.

1. Dump `.data` (`base+0x5000`, 0x2000) → `environ` pointer `0x140005120` da.
2. Dump `environ` (0x4000) → flag.
3. Dump `base` (0x9000) va stack (`stack2 − 0x1000`, 0x2000) — ehtiyot.
4. Nested `Edit` smash (`ret = base+0x1b87`) → main reprompt → `7` → exit.

## 6. Ishga tushirish

```bash
python3 void/solve.py                 # wine VOIDUAF.exe ni o'zi ishga tushiradi
HOST=... PORT=1337 python3 void/solve.py
```

## 7. Tuzoqlar

- `Close` data buferni free qilmaydi — faqat struct.
- Stack smash da cookie va saved reglarni to‘g‘ri qaytarish shart.
- `vals[0]` `&choice` emas, `&choice − 0x18` (scanf wrapper) — solver shu asosda hisoblaydi.
