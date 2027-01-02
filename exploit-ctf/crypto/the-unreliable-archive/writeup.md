# 26 — The Unreliable Archive

| | |
|---|---|
| Fayl | `The Unreliable Archive.zip` → `root.txt` (Merkle root), `proofs.json` (768 entry) |
| Flag | `0xV01D{22d3cd9ca1d662ee21693c932558c1ab}` |
| Solver | `writeups/The Unreliable Archive/solve.py` · qayta tekshirildi ✅ |

## 1. Qadamlar

1. Har entry: `index`, `record`, 8 hashli bottom-up sibling path. Leaf = `SHA256(0x00 || kanonik JSON(record))`, ichki tugun = `SHA256(0x01 || left || right)`, kanonik JSON: sorted keys, compact, ASCII escape.
2. `index` ning `i`-biti `i`-qavatda tartibni belgilaydi (0 = leaf chapda).
3. Har proof ni leafdan root gacha qayta hisoblab `root.txt` (`d47d3a0a…`) bilan solishtirish.
4. To‘g‘ri yozuvlardan `action == "accept"` va `case` `M` bilan boshlanuvchilar, leaf index bo‘yicha saralanib, `parcel` lar `:` bilan, SHA-256.

## 2. Natija

```
root d47d3a0a… entries 768 → valid 256 invalid 512 (har index 0–255 aynan bir marta)
selected 28 → flag: 0xV01D{22d3cd9ca1d662ee21693c932558c1ab}
```

```bash
python3 'writeups/The Unreliable Archive/solve.py'
```
