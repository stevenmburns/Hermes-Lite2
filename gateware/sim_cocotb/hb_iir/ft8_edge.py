"""FT8/FT4 through the 75.50 IIR half-band near the band edge, decoded with jt9.

The signal is synthesized as a complex (one-sided) waveform at 12 kHz from WSJT-X's
own channel symbols (ft8code/ft4code), GFSK as in gen_ft8wave/gen_ft4wave. The
half-band's exact frequency response (design_hb.response, quantized betas) is
applied in the frequency domain with the signal placed so its top tone sits at a
chosen offset from the tuning. Variants: ref (no filter), full (|H| and phase),
phase (phase of H only). The same noise is then added to each variant.

Needs WSJT-X's ft8code, ft4code and jt9 on the PATH, and numpy + scipy.
  python ft8_edge.py MODE OUT_RATE TOP_FRAC VARIANT SNR SEED WORKDIR
  python ft8_edge.py ft8 48000 0.995 phase -20.5 1 /tmp/w1
prints the run's settings and 1 or 0 for whether jt9 decoded the message.
"""
import os, subprocess, sys
import numpy as np
from scipy.special import erf
from scipy.io import wavfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design_hb

FS = 12000
MODES = {  # nsps, bt, tone count, ramp samples, period s, jt9 flags, tool
    "ft8": dict(nsps=1920, bt=2.0, ntone=8, period=15, tool="ft8code", flags=["-8", "-p", "15"]),
    "ft4": dict(nsps=576, bt=1.0, ntone=4, period=7.5, tool="ft4code", flags=["-5", "-p", "7"]),
}
MSG = "K1ABC W9XYZ EN37"


def tones(mode):
    out = subprocess.run([MODES[mode]["tool"], MSG], capture_output=True, text=True).stdout
    line = out.strip().splitlines()[-1]
    if mode == "ft4":
        s = line.replace(" ", "")[1:-1]            # drop the R ramp markers
    else:
        s = line.replace(" ", "")
    t = [int(c) for c in s]
    assert len(t) == (103 if mode == "ft4" else 79), len(t)
    return np.array(t)


def gfsk_pulse(bt, t):
    c = np.pi * np.sqrt(2 / np.log(2))
    return 0.5 * (erf(c * bt * (t + 0.5)) - erf(c * bt * (t - 0.5)))


def wave(mode, f0):
    m = MODES[mode]; nsps, bt = m["nsps"], m["bt"]
    it = tones(mode); nsym = len(it)
    pulse = gfsk_pulse(bt, (np.arange(3 * nsps) - 1.5 * nsps) / nsps)
    hmod = 1.0
    dphi_peak = 2 * np.pi * hmod / nsps
    dphi = np.zeros((nsym + 2) * nsps)
    for j in range(nsym):
        dphi[j * nsps:(j + 3) * nsps] += dphi_peak * pulse * it[j]
    dphi[:2 * nsps] += dphi_peak * it[0] * pulse[nsps:]          # dummy first symbol
    dphi[nsym * nsps:] += dphi_peak * it[-1] * pulse[:2 * nsps]   # dummy last symbol
    dphi += 2 * np.pi * f0 / FS
    if mode == "ft8":
        ph = np.cumsum(dphi[nsps:(nsym + 1) * nsps]); w = np.exp(1j * ph)
        r = nsps // 8
        w[:r] *= (1 - np.cos(np.pi * np.arange(r) / r)) / 2
        w[-r:] *= (1 + np.cos(np.pi * np.arange(r) / r)) / 2
    else:
        ph = np.cumsum(dphi); w = np.exp(1j * ph)
        w[:nsps] *= (1 - np.cos(np.pi * np.arange(nsps) / nsps)) / 2
        w[-nsps:] *= (1 + np.cos(np.pi * np.arange(nsps) / nsps)) / 2
    x = np.zeros(int(m["period"] * FS), complex)
    x[int(0.5 * FS):int(0.5 * FS) + len(w)] = w
    return x


def make(mode, out_rate, top_frac, variant, snr, seed, path):
    m = MODES[mode]
    f0 = 1500.0
    spacing = FS / m["nsps"]
    x = wave(mode, f0)
    if variant != "ref":
        edge = out_rate / 2
        top = top_frac * edge                          # top tone's offset from the tuning
        shift = top - (f0 + (m["ntone"] - 1) * spacing)
        X = np.fft.fft(x)
        fa = np.fft.fftfreq(len(x), 1 / FS)
        H = design_hb.response(fa + shift, fs=2 * out_rate)
        if variant == "phase":
            H = H / np.abs(H)
        x = np.fft.ifft(X * H)
    s = np.real(x)                                     # amplitude 1 cosine, power 0.5
    sig_p = 0.5
    rng = np.random.default_rng(seed)
    sigma = np.sqrt(sig_p / 10 ** (snr / 10) * (FS / 2) / 2500)
    y = s + sigma * rng.standard_normal(len(s))
    y = y / (8 * sigma) * 3000
    wavfile.write(path, FS, np.clip(y, -32767, 32767).astype(np.int16))


def decode(mode, path, work):
    r = subprocess.run(["jt9", *MODES[mode]["flags"], "-a", work, "-t", work, path],
                       capture_output=True, text=True, cwd=work)
    return [l for l in r.stdout.splitlines() if MSG in l]


if __name__ == "__main__":
    mode, out_rate, top_frac, variant, snr, seed, work = sys.argv[1:]
    os.makedirs(work, exist_ok=True)
    p = os.path.join(work, "000000_000000.wav")
    make(mode, float(out_rate), float(top_frac), variant, float(snr), int(seed), p)
    d = decode(mode, p, work)
    print(mode, out_rate, top_frac, variant, snr, seed, 1 if d else 0, d[0].strip() if d else "")
