# 10 — Overclock Circuit

| | |
|---|---|
| Fayl | `Overclock Circuit.zip` → statik o‘yin (`engine.js` + `case.js`) |
| Flag | `0xV01D{703e78f1310408728cd98eb6d4a38ad9}` |
| Solver | `writeups/Overclock Circuit/solve.py` · qayta tekshirildi ✅ |

## 1. Qoidalar (`engine.js` → `rally`)

Boshlanish: `pos=0, speed=0, lane=1, heat=0, cells=0, ticks=0`. Chegara: 112 tick, `maxHeat=6`.

| Harakat | Effekt |
|---|---|
| `A` | `speed = min(4, speed+1)`, `heat += 2` |
| `B` | `speed = max(0, speed-2)`, `heat = max(0, heat-2)` |
| `L/R` | lane ±1 (0..2, tashqariga — xato), `heat = max(0, heat-1)` |
| `C` | `heat = max(0, heat-2)` |

`heat > 6` — muvaffaqiyatsizlik. Keyin `pos+1 .. min(pos+speed, last)` marklar joriy lane da o‘tiladi: `X` — to‘qnashuv; `S` va `speed > 2` — xato; `P` — stamp; stamp markasida `P` bo‘lmasa — xato. Oxirgi markada 16 stamp kerak.

## 2. Kalit kuzatuv

`pos` kamaymaydi, har marker aynan bir marta o‘tiladi; stamp markasi `pos` dan pastda bo‘lsa u allaqachon olingan bo‘lardi (aks holda replay xato bo‘lgan). Demak `cells` — `pos` funksiyasi; holat `(pos, speed, lane, heat)` ga qisqaradi: ~11 000 holat.

## 3. BFS

Harakatlar alifbo tartibida (`ABCLR`), `seen` birinchi tashrifda. BFS `(uzunlik, leksikografik)` tartibida ishlaydi — birinchi g‘olib eng qisqa va leksikografik eng kichik.

## 4. Natija

```
WIN 51 AARLLCRCRLAABLRCRCLLRLAABRLCRCLRLCRRABLLRACRCLLRALA
flag: 0xV01D{703e78f1310408728cd98eb6d4a38ad9}
```

Node orqali `engine.js` da replay: `pos: 107` (oxirgi marker), `cells: 65535` (16/16), 51 tick ≤ 112.

```bash
python3 'writeups/Overclock Circuit/solve.py'
```
