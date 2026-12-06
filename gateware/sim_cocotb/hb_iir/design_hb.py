"""Coefficients for hb_iir_shared.v: an elliptic half-band low-pass split into two
all-pass branches (polyphase IIR half-band, decimate by 2):

    H(z) = 1/2 [A0(z^2) + z^-1 A1(z^2)],   A(z^2) = prod (b + z^-2) / (1 + b z^-2)

Order 21, passband edge 90 kHz at 384 kHz in (scales with the rate), stopband
from 102 kHz. The poles of a half-band elliptic filter lie on the imaginary
axis, so each section has one coefficient b = |p|^2; sorted, they alternate
between the branches. Each b is kept to Q0.17 (18-bit signed, all are 0..1).

Run it to print the coefficients and the response of the quantized filter.
"""
import numpy as np

ORDER = 21
FP = 90e3
FS = 384e3
BQ = 17


def design(order=ORDER, fp=FP, fs=FS):
    """Half-band elliptic: bisect the stopband attenuation until the stopband
    edge lands at fs/2 - fp. Returns the branch coefficients (floats) and rs."""
    import scipy.signal as ss
    ws = fs / 2 - fp
    lo, hi = 40.0, 200.0
    for _ in range(60):
        rs = (lo + hi) / 2
        ds = 10 ** (-rs / 20)
        rp = -20 * np.log10(np.sqrt(1 - ds**2))
        z, p, k = ss.ellip(order, max(rp, 1e-12), rs, fp, fs=fs, output="zpk")
        f = np.linspace(ws, fs / 2, 400)
        _, h = ss.freqz_zpk(z, p, k, worN=f, fs=fs)
        if np.max(np.abs(h)) > ds * 1.0001:
            hi = rs
        else:
            lo = rs
    beta = np.sort(np.unique(np.round(np.abs(p[np.abs(p) > 1e-9]) ** 2, 14)))
    return beta[0::2], beta[1::2], rs


def quantized():
    a0, a1, _ = design()
    q = lambda a: [int(round(b * 2**BQ)) for b in a]
    return q(a0), q(a1)


# The RTL's coefficients (hb_iir_shared.v beta()). Kept as constants so the
# response needs only numpy (poke_rx); `python design_hb.py` checks them against
# a fresh design.
B0 = [0, 15158, 48989, 82489, 107637, 126581]
B1 = [4020, 31072, 66599, 96128, 117535]


def response(f, b0=B0, b1=B1, fs=FS):
    z2 = np.exp(-2j * 2 * np.pi * np.asarray(f) / fs)
    A = lambda bb: np.prod([(b / 2**BQ + z2) / (1 + b / 2**BQ * z2) for b in bb], axis=0)
    return 0.5 * (A(b0) + np.exp(-1j * 2 * np.pi * np.asarray(f) / fs) * A(b1))


if __name__ == "__main__":
    a0, a1, rs = design()
    assert quantized() == (B0, B1), "B0/B1 differ from a fresh design"
    print(f"order {ORDER}, rs {rs:.1f} dB")
    print("branch 0:", B0)
    print("branch 1:", B1)
    f = np.array([0, 40e3, 80e3, 90e3, 94e3, 96e3, 102e3, 110e3, 192e3])
    for fi, h in zip(f, np.abs(response(f))):
        print(f"  {fi/1e3:6.1f} kHz {20*np.log10(max(h,1e-15)):8.2f} dB")
