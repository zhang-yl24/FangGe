"""Bindings for the local bidirectional character n-gram scorer."""
import ctypes as C
import numpy as np
from pathlib import Path
import os, sys
BASE = Path(__file__).resolve().parent
SUFFIX = '.dll' if os.name == 'nt' else '.dylib' if sys.platform == 'darwin' else '.so'
DATA = Path(os.environ.get('FG_DATA', str(BASE))).resolve()
K = 3755
from dataclasses import dataclass
lib = C.CDLL(str(BASE / ('fg_native_chars' + SUFFIX)))
lib.fg_set_data_dir.argtypes = [C.c_char_p]
lib.fg_set_data_dir.restype = None
lib.fg_set_data_dir(str(DATA).encode('utf-8'))
I = C.c_int
P = C.c_void_p
F = C.c_float

class CS(C.Structure):
    _fields_ = [(x, I) for x in 'beam order keep threads'.split()] + [(x, F) for x in 'lm slack center end preview unseen scale'.split()] + [(x, I) for x in 'reset prior cutoff punct'.split()] + [('cap', F)]
lib.init_lm.argtypes = [I, I, F]
lib.run_solver.argtypes = [I, I, I, I, P, P, P, P, P, C.POINTER(CS), P]
lib.sentences.argtypes = [I, I, I, I, P, P, F, I, I]
lib.distribution.argtypes = [I, I, I, I, P, P]
loaded = {}

def ensure(rev=0, order=5, tau=1):
    rev = int(rev)
    if rev not in loaded or loaded[rev][0] < order or tau != loaded[rev][1]:
        r = lib.init_lm(rev, order, tau)
        if r:
            raise RuntimeError('Cannot load local character counts')
        loaded[rev] = (order, tau)

@dataclass
class Opt:
    beam: int = 64
    order: int = 5
    keep: int = 16
    threads: int = int(os.environ.get('NTHREAD', '4'))
    lm: float = 1.0
    slack: float = 0.85
    center: float = 0.12
    end: float = 0.9
    preview: float = 1.0
    unseen: float = 1.0
    scale: float = 1.0
    reset: int = 0
    prior: int = 1
    cutoff: int = 0
    punct: int = 0
    cap: float = 0.0
    tau: float = 1.0

def ptr(a):
    assert a.flags.c_contiguous and a.dtype in (np.int32, np.float32)
    return a.ctypes.data

def scores(a, rev=False, **kw):
    o = Opt(**kw)
    ensure(rev, max(2, o.order), o.tau)
    x = np.ascontiguousarray(a[..., ::-1] if rev else a, np.int32)
    out = np.empty(x.shape[:-1], np.float32)
    assert x.max() <= K and x.min() >= 0
    if lib.sentences(int(rev), o.order, out.size, x.shape[-1], ptr(x), ptr(out), o.end, o.reset, o.threads) != 0:
        raise RuntimeError('Character scoring failed')
    return out

def decode(g, bounds, rev=0, external=None, **kw):
    o = Opt(**kw)
    ensure(rev, max(2, o.order), o.tau)
    cfg = CS(*(getattr(o, name) for name, _ in CS._fields_))
    mat = g.matr()
    ranges = g.span
    assert mat.shape == (ranges[:, 1].sum(), K + 1)
    assert bounds.ndim == 3 and bounds.shape[1:] == (g.F, 2)
    if rev:
        ranges = ranges[::-1].copy()
        ranges[:, 0] = g.F - ranges[:, 0] - ranges[:, 1]
        mat = mat[::-1].copy()
        bounds = bounds[:, ::-1].copy()
    bounds = np.ascontiguousarray(bounds, np.float32)
    seq = np.empty((len(bounds), o.keep, g.L), np.int32)
    loss = np.empty((len(bounds), o.keep), np.float32)
    ex = None
    if external is not None:
        assert external.shape == (len(bounds), g.L, K + 1)
        ext = np.ascontiguousarray(external[:, ::-1] if rev else external, np.float32)
        assert ext.min() >= 0 and np.isfinite(ext).all()
        ex = ptr(ext)
    rc = lib.run_solver(int(rev), len(bounds), g.L, g.F, ptr(ranges), ptr(mat), ptr(bounds), ptr(seq), ptr(loss), C.byref(cfg), ex)
    assert rc == 0, rc
    return (seq[:, :, ::-1].copy() if rev else seq, loss)

def merged(g, bounds, external=None, **kw):
    o = Opt(**kw)
    a, b = decode(g, bounds, rev=0, external=external, **kw)
    c, d = decode(g, bounds, rev=1, external=external, **kw)
    if o.lm > 0 and o.order:
        b += o.lm * (scores(a, True, **kw) - scores(a, False, **kw)) * 0.5
        d += o.lm * (scores(c, False, **kw) - scores(c, True, **kw)) * 0.5
    seq = np.concatenate([a, c], 1)
    loss = np.concatenate([b, d], 1)
    order = np.argsort(loss, axis=1)
    return (np.take_along_axis(seq, order[:, :, None], 1), np.take_along_axis(loss, order, 1))

class Neutral:

    def __init__(self, n):
        self.L = n
        self.F = 1
        self.span = np.zeros((n, 2), np.int32)

    def matr(self):
        return np.zeros((0, K + 1), np.float32)

def emission(external, both=True, rev=0, **kw):
    g = Neutral(external.shape[1])
    obs = np.zeros((len(external), 1, 2), np.float32)
    if both:
        return merged(g, obs, external=external, **kw)
    return decode(g, obs, rev=rev, external=external, **kw)
