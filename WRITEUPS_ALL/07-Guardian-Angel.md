# 07 — Guardian Angel

| | |
|---|---|
| Fayl | `Guardian Angel.zip` → `GuardianAngel.apk` (16 922 bayt) |
| Holat | 🟡 Offline qism to‘liq ochilgan; flag C2 server javobida |
| Solver | `work/ga/solve.py` |

## 1. Qadam 1 — jadx

`SyncService` / `Crypto`: ikki 16 baytli P1, P2 jadval. `K1 = P1 XOR P2` (signed baytlar, `& 0xFF`).

```
K1 = 7508513ff681191d1d8eb7f30bb6d9ca
```

## 2. Qadam 2 — `cfg.dat` ochish

`assets/cfg.dat`: `IV(16) || AES-CBC(K1, PKCS7)` → JSON:

```json
{"path": "/api/v1/sync", "aid": "GA-7749",
 "k2": "d088e829069838a8f690a8b7a4bf10bc",
 "auth": "HMAC_SHA256(k1, aid) hex, sent as X-Agent-Auth"}
```

`sample_sms.json` — 3 ta SMS (beacon body dagi `sms` soni shu).

## 3. Qadam 3 — Beacon

```bash
python3 work/ga/solve.py HOST PORT        # yoki http://HOST:PORT
```

- `POST C2 + /api/v1/sync`, headerlar: `X-Agent-Id: GA-7749`, `X-Agent-Auth: hex(HMAC-SHA256(K1, "GA-7749"))`, `User-Agent: GuardianAngel/1.0`.
- Body: `{"aid":"GA-7749","sms":3,"loc":"0.0000,0.0000","ts":<millis>}`.
- Javob: `Base64(nonce(12) || AES-GCM(k2, tag=128))` → ochiladi → loot ichida `0xV01D{...}`.

## 4. Tuzoqlar

- APK o‘rnatish shart emas; faqat bitta POST.
- Placeholder `203.0.113.47:8080` — haqiqiy C2 emas.
- Flag APK da yo‘q — serverdan olinadi, shuning uchun papkada flag yozilmagan.
