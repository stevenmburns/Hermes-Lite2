"""Bit-exact model of hb_iir_shared.v, one stream.

Input u: integers in units of 2^-F output LSB (IW = 24 + F bits, signed).
Inputs alternate between the branches, starting with branch 0: u[0] -> A0,
u[1] -> A1, u[2] -> A0 and an output, ... Output m = (r0[m] + r1[m-1]) / 2,
i.e. y[m] = 1/2 [A0 u[2m] + A1 u[2m-1]], rounded half up to 24 bits and saturated.

Each section y[m] = x[m-1] + T(b * (x[m] - y[m-1])), where T truncates the
Q0.17 product toward zero (no limit cycles: model in the scratchpad showed
rounding leaves +-1..3 LSB oscillations, truncation toward zero none).
"""
from design_hb import B0, B1, BQ

F = 4
W = 27 + F                    # state width: worst-case peak gain 6.7 needs 3 bits over the input


def trunc0(p):
    return p >> BQ if p >= 0 else -((-p) >> BQ)


WRAPS = [0]                   # times a value did not fit in W bits (must stay 0)


def wrap(v, w=W):
    if not -(1 << (w - 1)) <= v < (1 << (w - 1)):
        WRAPS[0] += 1
    m = 1 << w
    v &= m - 1
    return v - m if v >> (w - 1) else v


class Branch:
    def __init__(self, betas):
        self.b = betas
        self.xd = [0] * len(betas)
        self.yd = [0] * len(betas)

    def step(self, x):
        for k, b in enumerate(self.b):
            y = wrap(self.xd[k] + trunc0(b * wrap(x - self.yd[k])))
            self.xd[k] = x
            self.yd[k] = y
            x = y
        return x


class HbIir:
    def __init__(self):
        self.a0 = Branch(B0)
        self.a1 = Branch(B1)
        self.n = 0

    def step(self, u):
        """One input; returns an output after each branch-0 input, else None."""
        n, self.n = self.n, self.n + 1
        if n % 2:
            self.a1.step(u)
            return None
        r0 = self.a0.step(u)
        r1 = self.a1.yd[-1]
        y = (r0 + r1 + (1 << F)) >> (F + 1)
        return max(-(1 << 23), min((1 << 23) - 1, y))


def run(u):
    h = HbIir()
    return [y for y in (h.step(int(v)) for v in u) if y is not None]
