# 19 — The Glass Relay

| | |
|---|---|
| Fayl | `The Glass Relay.zip` → `root.txt` (Ed25519 pubkey), `schedule.txt` (51 lane), `dispatch.json` (459 record) |
| Flag | `0xV01D{3c3f7e9d0e4997aae888e2384ef8f451}` |
| Solver | `writeups/The Glass Relay/solve.py` · qayta tekshirildi ✅ |

## 1. Qadam 1 — Imzo tekshiruvi

Har record: Ed25519 imzo `message` ning kanonik JSON i ustida (sorted keys, compact, ASCII escape). `root.txt` dagi raw hex pubkey ishonchli. **408 / 459** imzo to‘g‘ri.

## 2. Qadam 2 — Zanjir

- Boshlanish: `previous == "ORIGIN"`.
- Qadam `i`: `previous == avvalgi dispatch id`, `step == i`, `lane == schedule[i]`.
- Har qadamda aynan bitta nomzod bo‘lishi shart (`assert`).

Schedule: `DBADCDABCCBABABDAABCDBADBCDCBDDBBCDABDCACAAAACCDCAC` (51 belgi).

## 3. Natija

51 ta ID `:` bilan birlashtirilib SHA-256 → `0xV01D{3c3f7e9d0e4997aae888e2384ef8f451}`. To‘liq zanjir: `writeups/The Glass Relay/writeup.md`.

```bash
python3 'writeups/The Glass Relay/solve.py'   # cryptography kerak
```
