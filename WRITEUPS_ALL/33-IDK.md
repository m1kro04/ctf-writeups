# 33 — IDK THE NAME BUT TRY

| | |
|---|---|
| Fayl | `IDK THE NAME BUT TRY.exe` (PE32+, 26112 bayt, stripped) |
| Holat | 🔴 Jonli sessiya kerak (Zugzwang singari) |
| Qisqa tavsif | Banner: *"A chessboard has 64 squares. This program has 64 secret bytes. Three gates, one transcript, zero mercy."* |

## 1. Qadam 1 — Strings

`transcript:`, `access key (%d/3) >`, `Decoy gate signature recognised. Live session still required.`, `The session is no longer stable.`, `Access granted. The board is yours.`, `session key: %s`. Importlar: `NtQuerySystemInformation`, `NtQueryInformationProcess/Thread`, `NtProtectVirtualMemory`, `NtAllocateVirtualMemory`, `WudfIsAnyDebuggerPresent`, `EnumWindows`/`GetWindowTextW` (anti-debug, Zugzwang kabi).

## 2. Qadam 2 — Qolgan ish

`0xV01D` faqat `0x3FA0` da (banner formatida). Statik kalit `.rdata` da plain matn bo‘lsa (Zugzwang kabi) — `objdump -s -j .rdata` bilan topish; aks holda 3 ta gate ni dekompilyatsiya qilib, transcript ni qayta hisoblash kerak. Flag yozilmagan — `wine "IDK THE NAME BUT TRY.exe"` + transcript bilan tekshirilsa aniqlanadi.
