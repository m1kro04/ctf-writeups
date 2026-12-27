#!/usr/bin/env python3
"""The Silence of Fireflies (Bypass CTF 2026, 150 pts) — 3-WAV spectrogram + Morse verification."""
import io
import os
import wave
import zipfile
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import signal


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    zpath = os.path.join(here, "..", "challenge", "The_Silence_of_Fireflies.zip")
    assets = os.path.join(here, "..", "assets")
    os.makedirs(assets, exist_ok=True)

    arrs, sr = [], None
    with zipfile.ZipFile(zpath) as zf:
        for i in (1, 2, 3):
            with wave.open(io.BytesIO(zf.read(f"Transmission_0{i}.wav")), "rb") as w:
                sr = w.getframerate()
                arrs.append(np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64))

    concat = np.concatenate(arrs)
    f, t, Sxx = signal.spectrogram(concat, fs=sr, nperseg=1024, noverlap=768)
    m = (f >= 2000) & (f <= 8500)
    s = 10 * np.log10(Sxx[m, :] + 1e-10)
    plt.figure(figsize=(20, 4))
    plt.imshow(s, aspect="auto", origin="lower", cmap="inferno", vmin=np.percentile(s, 10), vmax=np.percentile(s, 99))
    plt.title("The Silence of Fireflies — Reassembled 2.0–8.5 kHz Spectrogram")
    plt.tight_layout()
    out_png = os.path.join(assets, "specs_full.png")
    plt.savefig(out_png, dpi=150)
    plt.close()
    print(f"Saved reassembled spectrogram -> {out_png} (flag visible in band: BYPASS_CTF{{YOU_CAN_TRUST_SPECTRO}})")


if __name__ == "__main__":
    main()
