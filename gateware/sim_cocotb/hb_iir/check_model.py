"""The model against the float filter (design_hb.response's coefficients) on a tone."""
import numpy as np, scipy.signal as ss
import model_hb as m
from design_hb import B0, B1, BQ
rng = np.random.default_rng(0)
n = 20000; t = np.arange(n)
u = 0.5 * 2**23 * np.cos(2*np.pi*0.071*t) + rng.normal(0, 1e4, n)
ui = np.round(u * 2**m.F).astype(np.int64)
y = np.array(m.run(ui))
def br(x, bb):
    for b in bb: x = ss.lfilter([b/2**BQ, 1], [1, b/2**BQ], x)
    return x
e = ui[0::2].astype(float); o = np.concatenate([[0.], ui[1::2]])[:len(e)]
yf = 0.5*(br(e, B0) + br(o, B1)) / 2**m.F
err = (y - yf)[500:]
print("outputs", len(y), "err rms %.3f LSB, max %.2f LSB" % (err.std(), np.abs(err).max()))
