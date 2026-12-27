#!/usr/bin/env python3
"""dead air (Bypass CTF 2026, 150 pts) — VCD unknown-baud 8N1 UART decoder."""
import os
import zipfile


def swap_nibbles(x):
    return ((x << 4) | (x >> 4)) & 0xFF


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    zpath = os.path.join(here, "..", "challenge", "handout.zip")
    with zipfile.ZipFile(zpath) as zf:
        lines = zf.read("handout/capture.vcd").decode().splitlines()

    t, d_events, in_defs = 0, [], True
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line == "$enddefinitions $end":
            in_defs = False
            continue
        if in_defs or line.startswith("$"):
            continue
        if line.startswith("#"):
            t = int(line[1:])
        elif line.endswith("d"):
            d_events.append((t, int(line[0])))

    diffs = [d_events[i + 1][0] - d_events[i][0] for i in range(len(d_events) - 1)]
    unit = min(diffs)
    assert all(d % unit == 0 for d in diffs)
    baud = round(1e12 / unit)

    bits = "".join(str(d_events[i][1]) * ((d_events[i + 1][0] - d_events[i][0]) // unit) for i in range(len(d_events) - 1))
    bits += "1" * 20

    i, frames = 0, []
    while i < len(bits) - 20:
        if bits[i] == "1":
            i += 1
            continue
        frame = bits[i : i + 10]
        assert frame[0] == "0" and frame[9] == "1"
        frames.append(int(frame[1:9][::-1], 2))
        i += 10

    packets = [frames[j : j + 3] for j in range(0, len(frames), 3)]
    valid = {seq: val for seq, val, chk in packets if (seq ^ val) == chk}
    assert len(valid) == 34 and sorted(valid) == list(range(34))

    flag = bytes(swap_nibbles(valid[seq] ^ ((0x37 + seq) & 0xFF)) for seq in range(34)).decode("ascii")
    print(f"Unit: {unit} ps (~{baud} baud), valid packets: {len(valid)}/{len(packets)}")
    print(f"Flag: {flag}")


if __name__ == "__main__":
    main()
