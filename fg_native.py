"""Local fine-grained search for one line of point-sampled Chinese print.
Only two green-background handset profiles are modeled. Exact replay means
a candidate regenerated the pixels in the tested crop, not that it is unique.
"""
from __future__ import annotations
import ctypes as C
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache
from time import perf_counter
import os, io, itertools, math, threading
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy.ndimage import correlate1d
from scipy.special import softmax
import fg_native_lm as S
from fg_native_ft import FONTS as PHONE_FONTS, glyphs, bank as font_bank
from fg_native_lm import BASE, DATA, SUFFIX
lib = C.CDLL(str(BASE / ('fg_native_grid' + SUFFIX)))
lib.mobile_evidence.argtypes = [C.c_int] * 7 + [C.c_void_p] * 10
V2 = '，' + (BASE / 'charset.txt').read_text(encoding='utf8')
K = len(V2) - 1
if K != 3755 or len(set(V2)) != K + 1:
    raise ValueError('Invalid character set')
green = (149, 236, 105)
_lock = threading.Lock()

@dataclass(frozen=True)
class Mobile:
    font: str
    n: int
    weight: int
    p: int
    pitch: float
    phase: float
    gamma: float
    subx: float
    suby: float = 0.0
    flags: int = 14
DEVICES = {16: Mobile('mi', 46, 0, 16, 45.145, 0.0, 1.31, 0.0), 19: Mobile('op', 53, 387, 19, 51.77, 0.14, 1.21, 0.25)}

def prior():
    x = np.fromfile(DATA / 'lm_f2.rec', dtype=np.dtype([('key', '<u8'), ('cnt', '<u4')]))
    p = np.bincount((x['key'] & 4095).astype(int), weights=x['cnt'], minlength=K + 1)
    p[0] = 0
    p = (p + 0.4) ** 0.94
    p *= 0.94 / p.sum()
    p[0] = 0.06
    return p / p.sum()

def grid_detect(a, roi, pmin=5, pmax=48):
    x, y, b, d = roi
    f = (a[y:d, x:b] @ np.array([0.299, 0.587, 0.114], np.float32)).astype(float)

    def vote(axis, start):
        v = abs(np.diff(f, axis=axis))
        v = np.where(v > 9, np.sqrt(v), 0.0).mean(axis=1 - axis)
        loc = np.arange(len(v)) + 1 + start

        def hist(p):
            h = np.bincount(loc % p, weights=v, minlength=p)
            k = h.argmax()
            return (h[k] / max(h.sum(), 1e-08) - 1 / p, int(k))
        return hist
    A = vote(1, x)
    B = vote(0, y)

    def row(p):
        a, b = A(p)
        c, d = B(p)
        return (float(a + c), p, b, d)
    return sorted((row(p) for p in range(pmin, pmax + 1)), reverse=True)

@lru_cache(1)
def atlas(symbols, n, font, weight, gamma, sx=0, sy=0, flags=14):
    a, l, t = font_bank(symbols, n, font, weight, flags, sx, sy)
    return (a.transpose(1, 2, 0).copy(), l, t, (np.arange(256, dtype='float32') / 255) ** gamma)

@lru_cache(24)
def table(s, kind):
    b = np.arange(256, dtype=float) / 255
    a = b[:, None]
    if kind == 'Y':
        r = a - b
        sd = s * (0.55 + 0.45 * np.minimum(1.0, np.minimum(b, 1 - b) * 5))
    else:
        # Small edge-color errors are weak evidence even for flat color.
        r = a - b
        r = np.where((a < 0.025) & (b > a), np.minimum(r + 0.029, 0), r)
        sd = s * (0.88 + 0.24 * b + np.minimum(0.35, np.maximum(b - 0.65, 0) * 1.1))
    prob = 0.947 * np.exp(-0.5 * (r / sd) ** 2) + 0.046 * np.exp(-0.5 * (r / (s * 3.0)) ** 2) + 0.007 * np.exp(-0.5 * (r / (s * 7.0)) ** 2) + 1e-06
    return -np.log(prob).astype(np.float32)

@lru_cache(1)
def prior0():
    w = prior()
    return 0.9 * w + 0.1 / len(w)

def img_compress(a, q):
    if not q:
        return a.copy()
    b = io.BytesIO()
    Image.fromarray(a).save(b, format='JPEG', quality=q, subsampling=2)
    b.seek(0)
    return np.asarray(Image.open(b).convert('RGB'))

@lru_cache(10)
def fontref(c):
    f = ImageFont.truetype(PHONE_FONTS[c.font], c.n)
    if c.weight:
        f.set_variation_by_axes([c.weight])
    return f

def cell_features(a, p, xo, yo):
    h, w = a.shape[:2]
    b = a[yo:yo + (h - yo) // p * p, xo:xo + (w - xo) // p * p]
    m = b.reshape(b.shape[0] // p, p, b.shape[1] // p, p, 3).transpose(0, 2, 1, 3, 4)
    radius = p // 4
    samples = np.median(m[:, :, radius:-radius, radius:-radius, :], axis=(2, 3)).astype('float32')
    y = samples @ np.array([0.299, 0.587, 0.114], np.float32)
    cb = (samples[:, :, 2] - y) * 0.564 + 128
    cr = (samples[:, :, 0] - y) * 0.713 + 128
    Y = (194.0 - y) / 174.0
    C = np.where(y < 34, (cr - 95.25) / 29.0, (cb + cr - 173.8) / 72.8)
    return np.rint(np.stack([Y, C], -1).clip(0, 1) * 255).astype('int32')

@lru_cache(3)
def grd(c):
    if c.flags == -7:
        n = c.n
        xx = 3
        yy = n + 3
        tab = np.zeros((K + 1, n + (n + 2) // 3 + 6, n + 6), dtype=np.uint8)
        ff = fontref(c)
        for j, ch in enumerate(V2):
            img = Image.new('L', (tab.shape[2], tab.shape[1]), 0)
            ImageDraw.Draw(img).text((xx, yy), ch, font=ff, fill=255, anchor='ls')
            tab[j] = np.asarray(img)
        a = np.ascontiguousarray(tab.transpose(1, 2, 0))
        lut = (np.arange(256, dtype='float32') / 255.0) ** c.gamma
    else:
        a, xx, yy, lut = atlas(V2, c.n, c.font, c.weight, c.gamma, c.subx, c.suby, c.flags)
    gray = np.rint(lut * 255).astype('uint8')
    col = (np.arange(256, dtype='float32') / 255) ** (c.gamma + 0.165)
    return (a, xx, yy, gray, col)

def nbest(q, z, keep):
    order = np.argsort(z)
    u, ix = np.unique(q[order], axis=0, return_index=True)
    j = order[np.sort(ix)[:keep]]
    return (q[j], z[j])

def combine(bag, n, keys, max_len=8, temp=1.0, savepaths=0):
    """Aggregate distinct paths across compatible layouts. No answer counts as unsuccessful."""
    out = {'best': np.zeros((n, max_len), np.int32), 'mbr': np.zeros((n, max_len), np.int32), 'mass': np.zeros((n, max_len), np.float32), 'margin': np.zeros(n, np.float32), 'hyp': np.full(n, -1, np.int32), 'confidence': np.zeros(n, np.float32), 'length': np.zeros(n, np.int32), 'best_score': np.full(n, np.inf, np.float32), 'free_energy': np.full(n, np.inf, np.float32), 'hypotheses': np.zeros(n, np.int32), 'paths': np.zeros(n, np.int32), 'nvalid': np.zeros(n, np.float64)}
    if savepaths:
        out['q'] = np.zeros((n, savepaths, max_len), np.uint16)
        out['z'] = np.full((n, savepaths), 1e+29, np.float32)
    for i, records in enumerate(bag):
        if not records:
            continue
        out['hypotheses'][i] = len(records)
        out['nvalid'][i] = sum((c[3] for c in records))
        seq = np.concatenate([np.pad(a, ((0, 0), (0, max_len - a.shape[-1]))) for a, s, k, c0 in records])
        scores = np.concatenate([s for a, s, k, c0 in records])
        layout = np.concatenate([np.full(len(a), k, np.int32) for a, s, k, c0 in records])
        u, inv = np.unique(seq, axis=0, return_inverse=True)
        mass = np.bincount(inv.ravel(), weights=np.exp(-np.minimum((scores - scores.min()) / temp, 80)))
        y = np.argsort(-mass)
        k = y[0]
        out['best_score'][i] = scores.min() - temp * np.log(mass[k])
        out['free_energy'][i] = scores.min() - temp * np.log(mass.sum())
        w = mass / mass.sum()
        out['best'][i] = u[k]
        out['confidence'][i] = w[k]
        out['margin'][i] = np.log(w[k] / max(w[y[1]] if len(y) > 1 else 0, 1e-20)) * temp
        out['length'][i] = np.count_nonzero(u[k])
        out['paths'][i] = len(w)
        out['hyp'][i] = layout[np.argmin(np.where(inv.ravel() == k, scores, 1e+30))]
        for j in range(max_len):
            prob = np.bincount(u[:, j], weights=w)
            out['mbr'][i, j] = prob.argmax()
            out['mass'][i, j] = prob.max()
        if savepaths:
            j = min(savepaths, len(w))
            out['q'][i, :j] = u[y[:j]]
            out['z'][i, :j] = -temp * np.log(np.maximum(w[y[:j]], 1e-30))
    return out

def search_poses(observations, beam=84, keep=20, language=0.86, temp=1.3, threads=2, pooled=2, savepaths=10, order=5, tau=6.5):
    t = perf_counter()
    n = len(observations)
    groups = defaultdict(list)
    bag = [[] for _ in range(n)]
    opt = np.zeros((n, 9), np.int32)
    gap = np.zeros(n)
    for i, (grid, trial, short) in enumerate(observations):
        if not trial:
            continue
        best = trial[0]
        o = best[3].copy()
        o[:, 0] = 1000000.0
        opt[i, :best[2]] = o.argmin(-1)
        gap[i] = trial[1][0] - best[0] if len(trial) > 1 else 50.0
        for j, (value, pair, L, mat) in enumerate(trial[:pooled]):
            groups[L].append((i, j, mat))
    for L, grp in groups.items():
        for st in range(0, len(grp), 54):
            sub = grp[st:st + 54]
            m = np.stack([x[2] for x in sub])
            m[:, :, 0] = 100000.0
            floor = m.min(2)
            v = m - floor[:, :, None]
            q, z = S.emission(v, order=order, beam=beam, keep=keep, lm=language, end=1.0, cap=38.0, cutoff=700, punct=0, threads=threads, tau=tau)
            z += floor.sum(1, keepdims=True)
            for a, (i, j, _) in enumerate(sub):
                sequences, err = nbest(q[a], z[a], keep)
                bag[i].append((sequences, err, j, 0))
    out = combine(bag, n, None, max_len=9, temp=temp, savepaths=savepaths)
    out.update(opt=opt, pose_gap=gap, solve_s=perf_counter() - t)
    return out

def ptr(a):
    assert a.flags.c_contiguous
    return a.ctypes.data

def deviations(f):
    y, z = f.transpose(2, 0, 1).reshape(2, -1)
    d = np.abs(y - z)
    hit = y > 18
    return (float(np.mean(d[hit])) if hit.any() else 0.0, float(np.std(d)))

def hints(f, channel, sy=None, sc=None, alpha=0.78):
    u, w = deviations(f)
    clr = channel == 'rgb' or (channel == 'auto' and (u >= 17.0 or w >= 8.0))
    sigma = (0.037 if clr else 0.018) if sy is None else sy
    color = (0.065 if u < 45 else 0.083) if sc is None else sc
    return (clr, sigma, color, alpha)

@dataclass
class Patterns:
    c: object
    prescreen: np.ndarray
    atoms: np.ndarray
    widths: np.ndarray
    design: np.ndarray
    penalty: np.ndarray
    count: np.ndarray
    slots: np.ndarray
    codes: np.ndarray
    y: np.ndarray
    col: np.ndarray
    order: np.ndarray
    inverse: np.ndarray
    prior: np.ndarray

    def evidence(self, f, subset=None, k=600, output=False, threads=1, channel='auto', sy=None, sc=None, alpha=0.78):
        clr, sigma, color, alpha = hints(f, channel, sy, sc, alpha)
        ty = table(sigma, 'Y')
        tc = np.asarray(table(color, 'C') * alpha, np.float32)
        u = self.slots if subset is None else self.slots[subset]
        ci = self.codes if subset is None else self.codes[subset]
        loss = np.empty(len(u), np.float32)
        data = np.ascontiguousarray(f, np.uint8)
        assert u.max() < data.shape[0] * data.shape[1] and len(self.prior) >= k
        r = np.empty((len(u), k), np.float32) if output else np.empty(1, np.float32)
        rc = lib.mobile_evidence(len(u), self.y.shape[1], u.shape[1], k, int(clr), int(output), threads, *map(ptr, [data, u, ci, self.y, self.col, ty, tc, self.prior, loss, r]))
        assert rc == 0 and np.isfinite(loss).all()
        return (loss, r)

def lattice(c, margin=0, pitchrange=1.25, step=0.125, phasecount=4, L=9):
    # For an approximately proportional typeface these fit the quantised locations of each start.
    # Equal integer placements have exactly one representative; the profile pitch is always included.
    p = c.p
    n = c.n
    axes = np.arange(-int(round(pitchrange / step)), 1 + int(round(pitchrange / step)))
    angles = np.unique(np.r_[np.arange(phasecount) / phasecount, c.phase])
    grid = np.array([(a * step + c.pitch, u) for a in axes for u in angles])
    base = np.floor(np.arange(L + 1)[None, :] * grid[:, :1] + grid[:, 1:] + 1e-06).astype('int32')
    score = np.abs(grid[:, 0] - c.pitch) * 0.86 + np.abs(grid[:, 1] - c.phase) * 0.18
    order = np.argsort(score)
    _, loc = np.unique(base[order], axis=0, return_index=True)
    j = order[np.sort(loc)]
    rel = base[j]
    sets = np.arange(p - margin, 2 * p + margin)
    xx, yy = np.meshgrid(sets, sets + n, indexing='ij')
    dx = xx.ravel()
    dy = yy.ravel()
    N = len(dx)
    R = len(rel)
    xs = (dx[:, None, None] + rel[None]).reshape(N * R, -1)
    ys = np.repeat(dy, R)
    # Equivalent widths end at the same lattice column.
    stop = (xs[:, 1:] + p - 1) // p
    upper = 100000
    codes = xs[:, :-1] * 100 + stop
    codes += ys[:, None] * upper
    uniq, inverse = np.unique(codes.ravel(), return_inverse=True)
    x0 = uniq % upper // 100
    y0 = uniq // upper
    end = uniq % 100
    atoms = np.stack([x0, y0, end], axis=1).astype('int32')
    mat = np.column_stack([np.repeat(dx, R), ys, np.tile(grid[j, 0], N), np.tile(grid[j, 1], N)])
    rank = np.tile(score[j], N).astype('float32')
    return (atoms, inverse.reshape(-1, L).astype('int32'), mat, rank)

def blanksort(a, values, meta, count=80, perlength=1, lo=5, hi=9, scale=1.0, skip=None):
    # A row is a complete geometry. Deduplicate by the actual samples used, not by latent pitch values.
    m = values[a.design].cumsum(1)[:, lo - 1:hi] + scale * a.penalty[:, None]
    if skip is not None:
        m[skip] = 1e+20
    flat = m.ravel()
    width = m.shape[1]
    k = min(count * 16, len(flat))
    if k < len(flat):
        part = np.argpartition(flat, k)[:k]
    else:
        part = np.arange(len(flat))
    idx = part[np.argsort(flat[part])]
    good = []
    seen = set()
    for v in idx:
        if len(good) >= count or flat[v] > 1e+18:
            break
        i, t = divmod(int(v), width)
        L = lo + t
        key = a.design[i, :L].tobytes()
        if key in seen:
            continue
        seen.add(key)
        good.append((float(flat[v]), i, L))
    return good
BANKS = {'base': [(0, 'ft', 0)], 'ten': [(j, engine, abs(j) * 1.45 + (0.75 if engine == 'pil' else 0)) for j in [0, -1, 1, -2, 2] for engine in ['ft', 'pil']], 'eight': [(j, 'ft', abs(j) * 1.4) for j in [0, -1, 1, -2, 2]] + [(j, 'pil', 0.9 + abs(j) * 1.7) for j in [0, -2, 2]], 'pair': [(0, 'ft', 0), (0, 'pil', 1.1)], 'four': [(0, 'ft', 0), (0, 'pil', 0.8), (-1, 'ft', 1.5), (1, 'ft', 1.5)], 'six': [(0, 'ft', 0), (0, 'pil', 0.8), (-1, 'ft', 1.5), (1, 'ft', 1.5), (-1, 'pil', 2.2), (1, 'pil', 2.2)], 'edges': [(0, 'ft', 0), (0, 'pil', 0.8), (-1, 'ft', 1.5), (1, 'ft', 1.5), (-2, 'ft', 2.2), (2, 'ft', 2.2)]}

def profile_set(c, bank):
    for size, method, z in BANKS[bank]:
        d = replace(c, n=c.n + size, pitch=c.pitch + size)
        if method == 'pil':
            d = replace(d, flags=-7)
        yield (d, z)

def feature(img):
    h, w = img.shape[:2]
    vote = grid_detect(img, (0, 0, w, h), pmin=5, pmax=34)
    score, p, ox, oy = vote[0]
    if p not in DEVICES:
        return (None, None, 0.0)
    c = DEVICES[p]
    f = cell_features(img, p, ox, oy)
    if f.shape[:2] != (7, 32):
        return (None, None, 0.0)
    return ((p, ox, oy), f, score)

def observe(im, grid):
    p, x, y = grid
    h, w = im.shape[:2]
    m = im[y:y + p * 7, x:x + p * 32].reshape(7, p, 32, p, 3).transpose(0, 2, 1, 3, 4)
    r = p // 4
    return np.median(m[:, :, r:-r, r:-r, :], axis=(2, 3)).astype('float32')

@lru_cache(3)
def letters(c):
    d, dx, dy, _, _ = grd(c)
    pix = np.rint(np.asarray(green) + (20 - np.asarray(green)) * (np.arange(256)[:, None] / 255) ** c.gamma).astype('uint8')
    return (np.ascontiguousarray(d.transpose(2, 0, 1)), dx, dy, pix)

def replay(c, coords, q):
    a, left, top, lut = letters(c)
    x, y = coords
    p = c.p
    line = np.zeros((7 * p, 32 * p), np.uint8)
    for v, s in zip(x, q):
        z = a[s]
        h, w = z.shape
        tl = line[y - top:y - top + h, v - left:v - left + w]
        np.maximum(tl, z[:tl.shape[0], :tl.shape[1]], out=tl)
    return lut[line]

def plausible(out, j, raw, info, trial=14, nposes=2):
    # Compare all sequences under all proposed placements of the right length.
    _, choices, _ = raw[j]
    q = out['q'][j, :trial]
    Ls = np.count_nonzero(q, 1)
    for n, item in enumerate(q):
        nchar = Ls[n]
        if nchar == 0:
            continue
        slots = []
        for i, (s, loc, L, m) in enumerate(choices):
            if L != nchar:
                continue
            val = m[np.arange(L), item[:L]].sum()
            slots.append((float(val), i))
        used = set()
        for v, i in sorted(slots):
            key = info[j][i]
            if key in used:
                continue
            used.add(key)
            yield (n, item[:nchar], key, v, i)
            if len(used) >= nposes:
                break

def rgbcost(y, obs):
    d = (y - obs).astype(np.float32)
    mean = 0.299 * d[..., 0] + 0.587 * d[..., 1] + 0.114 * d[..., 2]
    cb = (d[..., 2] - mean) * 0.564
    cr = (d[..., 0] - mean) * 0.713
    # Slightly heavier tailed score tolerates minor unknown recompression differences.
    ab = np.square(mean / 3.5) + (np.square(cb) + np.square(cr)) / 21.0
    raw = np.log1p(ab).sum((1, 2))
    coarse = np.log1p(ab * 0.084).sum((1, 2))
    return (raw, coarse)
PHASES = [(0, 0, 0)] + [(i, j, q) for q in [83, 90, 96] for i, j in [(0, 0), (0, 1), (1, 0), (1, 1)]]

def photo_variants(a, p, pars=PHASES):
    h, w = a.shape[:2]
    variants = []
    prep = {}
    for i, j, q in pars:
        if q == 0:
            variants.append(a[::p, ::p])
            continue
        if (i, j) not in prep:
            prep[i, j] = np.pad(a, ((j, 2 - j), (i, 2 - i), (0, 0)), mode='edge')
        sampled = img_compress(prep[i, j], q)[j:j + h:p, i:i + w:p]
        variants.append(sampled)
    return np.stack(variants)

def execute_shift(cases, raw, meta, out, trial=20, nposes=1, qualities=PHASES, progress=None):
    t = perf_counter()
    N = len(cases)
    T = len(qualities)
    cost = np.full((N, trial, nposes, 2, T), 1000000.0, np.float32)
    approx = np.full((N, trial, nposes), 1000000.0, np.float32)
    indices = np.full((N, trial, nposes), -1, np.int16)
    for j, (im, _) in enumerate(cases):
        if raw[j][0] is None:
            continue
        grid = raw[j][0]
        obs = observe(im, grid)
        p = grid[0]
        nxt = np.zeros(trial, int)
        for n, line, (c, coords), v, i in plausible(out, j, raw, meta, trial, nposes):
            d = nxt[n]
            nxt[n] += 1
            a = replay(c, coords, line)
            pix = photo_variants(a, p, qualities)
            cost[j, n, d] = np.stack(rgbcost(pix, obs))
            approx[j, n, d] = v
            indices[j, n, d] = i
        if j % 5 == 0 and progress:
            progress(f'replay {j}/{N} {perf_counter() - t:.1f}s')
    return dict(physical=cost, approximate=approx, poses=indices, quality=np.array(qualities, dtype=int))

def invert(obs):
    # Near black, blue may be clipped. Refit the other two components before assuming a colour.
    v = obs.astype(np.float32)
    y = v @ np.array([0.299, 0.587, 0.114], np.float32)
    bg = np.array(green, np.float32)
    Y0 = bg @ np.array([0.299, 0.587, 0.114], np.float32)
    delta = bg - Y0
    sat = (v - y[:, :, None]) @ delta / (delta @ delta)
    low = v[:, :, 2] < 5.0
    sub = (v[:, :, 1] - v[:, :, 0]) / (bg[1] - bg[0])
    sub = np.where(v[:, :, 0] < 4.0, np.minimum(0.98, np.maximum(0.0, (v[:, :, 1] - 20.0) / delta[1])), sub)
    sat = np.where(low, sub, sat).clip(0.0, 1.0)
    lum = np.where(low, v[:, :, 1] - sat * delta[1], y)
    return np.rint(255 * np.stack([(Y0 - lum) / (Y0 - 20.0), 1.0 - sat], axis=-1).clip(0, 1)).astype(np.uint8)

def fresh_capture(grid, img):
    return invert(observe(img, grid))

def one(a, banks, f, k, top, carry, sy, sc, alpha, threads, tilt=1.0, lo=5, hi=9):
    # First stage averages the four filters. Second stage preserves a single shared offset across all cells.
    ap, _ = a.evidence(f, k=k, channel='rgb', sy=0.046, sc=0.114, alpha=0.68, threads=threads)
    ap += np.log(np.exp(-a.prior[:k]).sum())
    pre = blanksort(a, ap, a.prescreen, count=top, lo=lo, hi=hi, scale=tilt)
    if not pre:
        return []
    locs = np.unique(np.concatenate([a.design[i, :L] for _, i, L in pre]))
    pos = np.full(len(a.atoms), -1, np.int32)
    pos[locs] = np.arange(len(locs))
    pool = []
    # Per-letter marginal evidence with all symbols. A common scale prior across all four phase hypotheses.
    batch = []
    ixv = np.array([i for _, i, _ in pre])
    lens = np.array([L for _, _, L in pre])
    use = pos[a.design[ixv]]
    for h, b in enumerate(banks):
        m, v = b.evidence(f, locs, k=K, channel='rgb', output=True, sy=sy, sc=sc, alpha=alpha, threads=threads)
        costs = (m[use] * (np.arange(use.shape[1])[None] < lens[:, None])).sum(-1) + tilt * a.penalty[ixv]
        step = np.argsort(costs)[:carry]
        pool.extend([(float(costs[r]), int(ixv[r]), int(lens[r]), h) for r in step])
        batch.append(v)
    out = []
    prefix = set()
    for loss, i, L, h in sorted(pool):
        x, y = a.prescreen[i, :2]
        q = a.design[i, :L]
        # Keep distinct sample locations under competing JPEG offsets.
        coords = (tuple((int(u) for u in a.atoms[q, 0])), int(y))
        if (coords, h) in prefix:
            continue
        prefix.add((coords, h))
        full = batch[h]
        arr = np.empty((L, K + 1), np.float32)
        arr[:, 0] = 1000000.0
        arr[:, 1:] = full[pos[q]][:, a.inverse]
        arr += tilt * a.penalty[i] / L
        out.append((loss, (int(x), int(y)), L, arr, coords, h))
        if len(out) >= carry:
            break
    return out
YWEIGHT = np.array([0.299, 0.587, 0.114], np.float32)
PH = np.array([(i, j) for i in range(8) for j in range(8)], np.int32)

@lru_cache(4)
def material(p, n, flags):
    c = DEVICES[p]
    return letters(replace(c, n=n, flags=flags))

def draw(q, pose):
    p, n, flags, ox, oy, y, L, h = map(int, pose[:8])
    z, left, top, lut = material(p, n, flags)
    mat = np.zeros((7 * p, 32 * p), np.uint8)
    for x, k in zip(pose[8:8 + L], q):
        g = z[k]
        r, s = g.shape
        v = mat[y - top:y - top + r, x - left:x - left + s]
        np.maximum(v, g[:v.shape[0], :v.shape[1]], out=v)
    return lut[mat]

def pack(a, p):
    gray = np.asarray(Image.fromarray(a).convert('L'))
    t = 7
    im = np.pad(gray, ((t, t), (t, t)), mode='edge')
    points = np.lib.stride_tricks.sliding_window_view(im, (15, 15))[::p, ::p]
    sel = ~(points == gray[0, 0]).all((2, 3))
    y0, x0 = np.where(sel)
    y, x = (y0 * p, x0 * p)
    ox = (x[None] + PH[:, 0, None]) % 8
    oy = (y[None] + PH[:, 1, None]) % 8
    pos = np.lib.stride_tricks.sliding_window_view(im, (8, 8))
    blocks = pos[y[None] + t - oy, x[None] + t - ox]
    L = len(y)
    if not L:
        raise ValueError('no samples')
    bmp = np.ascontiguousarray(blocks.transpose(0, 2, 1, 3).reshape(64 * 8, L * 8))
    idx = (np.arange(64)[:, None] * 8 + oy, np.arange(L)[None] * 8 + ox)
    return (Image.fromarray(bmp), idx, (y0, x0))

def comp(packed, q):
    buff = io.BytesIO()
    packed.save(buff, format='JPEG', quality=q, subsampling=0)
    buff.seek(0)
    return np.asarray(Image.open(buff))

def sweep(a, p, obs, qualities=range(77, 98)):
    # Only the luminance channel is needed to suggest a small number of first-compression hypotheses.
    # It is packed once for all 64 alignments, taking advantage of independent 8 by 8 cosine blocks.
    pack0, idx, sel = pack(a, p)
    obs = obs[sel]
    target = obs @ YWEIGHT
    clipped = obs.min(1) < 6
    scale = np.where(clipped, 11.0, 2.3)
    tables = np.stack([comp(pack0, q)[idx] for q in qualities])
    cost = np.log1p(((tables - target) / scale) ** 2).sum(2)
    return cost

def detailed(par):
    d = sorted({(int(u) + i, int(v) + j, int(q)) for u, v, q in par for i in (0, 8) for j in (0, 8)})
    return d

def predicted(a, p, keys):
    data = []
    for i, j, q in keys:
        z = np.pad(a, ((j, 16 - j), (i, 16 - i), (0, 0)), mode='edge')
        m = img_compress(z, int(q))[j:j + 7 * p:p, i:i + 32 * p:p]
        data.append(m)
    return np.stack(data)

def options(d, i, limit=16):
    x = d['placements'][i]
    q = d['q'][i]
    z = d['z'][i, :limit]
    co = d['physical'][i, :limit, :, 0, :].min(-1)
    vi = d['approximate'][i, :limit, :]
    v = z[:, None] + 0.66 * (co - co.min()) + 0.12 * (vi - vi.min(1, keepdims=True))
    keys = np.argsort(v.ravel())
    pairs = np.stack(np.unravel_index(keys, v.shape), 1)
    return [(int(j), int(k)) for j, k in pairs if x[j, k, 0] > 0]

def _infer_jpeg(frame, q, poses, pairs, top=2, hyp=2, qualities=tuple(range(77, 98)), depth=15):
    alternatives = {}
    order = []
    for i, j in pairs[:max(top, depth)]:
        if (i, j) not in alternatives:
            alternatives[i, j] = draw(q[i], poses[i, j])
        order.append((i, j))
    p, _, _, ox, oy = poses[order[0]][:5]
    obs = observe(frame, (p, ox, oy))
    choices = set()
    picks = []
    for u in order[:top]:
        c = sweep(alternatives[u], p, obs, qualities)
        ranked = np.argsort(c.ravel())[:hyp]
        for idx in ranked:
            m, k = divmod(int(idx), 64)
            par = (*PH[k].tolist(), int(qualities[m]))
            choices.add(par)
            picks.append(par)
    choices = detailed(choices)
    estimates = {}
    for pair in order[:depth]:
        source = alternatives[pair]
        x = predicted(source, p, choices)
        cost, soft = rgbcost(x, obs)
        v = np.argmin(cost)
        selected = x[v].astype('float32')
        r = selected - obs
        y = r @ YWEIGHT
        # In addition to robust residuals, measure how closely the high-contrast samples are reproduced.
        score = np.log1p(((r / 3.5) ** 2).sum(2) / 3).sum()
        nz = abs(obs.astype(np.float32) - np.array(green)).max(-1) > 9.0
        s = abs(r[nz]).mean() if nz.any() else 100
        stats = (float(cost[v]), float(soft.min()), float(score), float(np.sqrt((y * y).mean())), float(s), *choices[v])
        estimates[pair] = stats
    return (estimates, picks)

def phasegrid(d, cases, K=16, top=2, hyp=2, depth=14, qualities=tuple(range(77, 98)), progress=None):
    N = len(cases)
    extra = np.full((N, K, 2, 8), 1000000.0, np.float32)
    guess = np.full((N, top * hyp, 3), -1, np.int32)
    t = perf_counter()
    for i, (img, _) in enumerate(cases):
        pairs = options(d, i, limit=K)
        if not pairs:
            continue
        values, picks = _infer_jpeg(img, d['q'][i], d['placements'][i], pairs, top, hyp, qualities, depth)
        for (j, k), r in values.items():
            extra[i, j, k] = r
        guess[i, :len(picks)] = picks
        if progress:
            progress(f'{i}/{N}')
    return {'physical_refined': extra, 'first_guesses': guess}

def output(d, boost=1.0, a=0.55, b=0.25, j=0, temp=1.0, strict=False):
    # Search uncertainty down-weighted relative to rendering agreement. No target words used for prediction.
    extra = d['physical_refined']
    m = extra[..., j].min(2)
    rows = d['z'][:, :m.shape[1]]
    seed = d['q'][:, :m.shape[1]]
    old = d['physical'][..., :1, :].min((2, 3, 4))
    old = old[:, :m.shape[1]]
    l = old.min(1, keepdims=True)
    gap = old - l
    before = rows + a * np.minimum(35.0, gap)
    mix = np.where(m >= 100000.0, old + 4.0, m)
    oldbase = np.minimum(mix, old + 3)
    cost = before + b * np.minimum(30.0, mix - mix.min(1, keepdims=True)) + boost * np.minimum(50.0, oldbase - oldbase.min(1, keepdims=True))
    if strict:
        cost = np.where(m >= 100000.0, 1000000000.0, cost)
    winner = cost.argmin(1)
    prob = softmax(-(cost - cost.min(1, keepdims=True)) / temp, axis=1)
    row = np.arange(len(seed))
    answer = seed[row, winner].copy()
    valid = d['placements'][:, 0, 0, 0] > 0
    ansconf = prob[row, winner] * valid
    answer[~valid] = 0
    return dict(pred=answer, confidence=ansconf, choice=winner, fit=m.min(1))

def square(p, ox, oy, cells):
    frame = cells.repeat(p, 0).repeat(p, 1)
    return np.pad(frame, ((oy, p - 1 - oy), (ox, p - 1 - ox), (0, 0)), mode='edge')

def estimate_quality(frame, rec, lo=61, hi=99):
    # Most of the JPEG grid is unchanged even when a few letters are wrong.
    # Choose the rounding grid which replays the largest number of 8-by-8 output patches.
    # The public quality scale is searched. Neither original JPEG bitstream is available.
    a = frame.astype(np.int16)
    best = (-1, -1)
    for q in range(lo, hi + 1):
        y = img_compress(rec, q)
        n = int((y == frame).all(2).sum())
        if n > a.shape[0] * a.shape[1] - 1:
            return (q, 1.0)
        if n > best[0]:
            best = (n, q)
    return (best[1], best[0] / (a.shape[0] * a.shape[1]))

def reproduce(frame, seq, geom, uvq):
    p, n, f, x, y = geom[:5]
    fg = draw(seq, geom)
    v = predicted(fg, p, [uvq])[0]
    return square(p, x, y, v)

def topcheck(frame, d, i, base, cap=8):
    e = d['physical_refined'][i]
    q = d['q'][i]
    placements = d['placements'][i]
    valid = np.flatnonzero(e[..., 0].ravel() < 100000.0)
    ranked = valid[np.argsort(e[..., 0].ravel()[valid])]
    if not len(ranked):
        return dict(quality=0, hit=0, exact=[], strong=-1)
    j, k = divmod(int(ranked[0]), 2)
    u, v, quality = map(int, e[j, k, 5:])
    rec = reproduce(frame, q[j], placements[j, k], (u, v, quality))
    post, hit = estimate_quality(frame, rec)
    exact = []
    if hit == 1.0:
        exact.append(j)
    # Ties create false confidence. Keep distinct proposals and explicitly detect some of them.
    for idx in ranked[1:cap]:
        t, m = divmod(int(idx), 2)
        if t in exact:
            continue
        if hit == 1.0 and abs(e[t, m, 0] - e[j, k, 0]) > 0.0001:
            continue
        r = reproduce(frame, q[t], placements[t, m], tuple(map(int, e[t, m, 5:])))
        if np.array_equal(frame, img_compress(r, post)):
            exact.append(t)
    return dict(quality=post, hit=float(hit), exact=exact, strong=2 * j + k)
BG = np.array(green, np.float32)
Ybg = BG @ YWEIGHT
A0 = Ybg - 20.0

def canvas_without(seq, geo, j):
    p, n, flags, xg, yg, y, L, h = map(int, geo[:8])
    d, dx, dy, lut = material(p, n, flags)
    alpha = np.zeros((7 * p, 32 * p), np.uint8)
    for k, letter in enumerate(seq[:L]):
        if j == k:
            continue
        x = geo[8 + k] - dx
        ink = d[letter]
        sub = alpha[y - dy:y - dy + ink.shape[0], x:x + ink.shape[1]]
        np.maximum(sub, ink[:sub.shape[0], :sub.shape[1]], out=sub)
    return alpha

def propose(geo, source, obs, x, limit):
    p, n, flags, ox, oy, y, L, h = map(int, geo[:8])
    atlas, left, top, lut = material(p, n, flags)
    u, v, q = source
    # Score expected local taps at all alphabet symbols, marginalizing residual quantization.
    tone = np.clip((Ybg - lut @ YWEIGHT) / A0, 0, 1)
    prior = -np.log(prior0())
    loss = np.zeros(len(atlas), np.float32)
    for s in range((y - round(0.9 * n) + p - 1) // p, (y + round(0.14 * n)) // p + 1):
        sy = 1 - 2 * ((s * p + v) % 2)
        for t in range((x + p - 1) // p, min((x + n - 1) // p + 1, 32)):
            sx = 1 - 2 * ((t * p + u) % 2)
            a = s * p - y + top
            b = t * p - x + left
            lum = Ybg - A0 * tone[atlas[:, a, b]]
            c0 = np.zeros(len(atlas), np.float32)
            for dx, wx in [(-2, 1), (-1, 1), (0, 3), (1, 3)]:
                for dy, wy in [(-2, 1), (-1, 1), (0, 3), (1, 3)]:
                    c0 += tone[atlas[:, a + dy * sy, b + dx * sx]] * (wx * wy / 64.0)
            sample = obs[s, t]
            residual = np.maximum(lum[:, None] + (1.0 - c0[:, None]) * (BG - Ybg), 0) - sample
            ydiff = residual @ YWEIGHT
            cb = (residual[:, 2] - ydiff) * 0.564
            cr = (residual[:, 0] - ydiff) * 0.713
            sigma = 3.5 + (97 - q) * 0.15
            cost = np.log1p((ydiff / sigma) ** 2 + (cb * cb + cr * cr) / (sigma * 1.25) ** 2)
            loss += cost
    score = loss + 0.16 * prior
    score[0] = 1000000000.0
    order = np.argpartition(score, limit)[:limit]
    return (order[np.argsort(score[order])], score)

def originals(geo, seq, j, choices, params, previous):
    # Aligned 16-pixel JPEG crops reproduce the same Y and chroma in the changed glyph neighborhood.
    # Pack variants vertically, separated by blank image margins, for batch evaluation.
    p, n, flags, ox, oy, y, L, h = map(int, geo[:8])
    u, v, q = params
    a, dx, dy, lut = material(p, n, flags)
    rows, cols = a.shape[1:]
    bg = canvas_without(seq, geo, j)
    xs = choices[:, 0]
    letters = choices[:, 1]
    init = min(int(xs.min()), int(geo[8 + j]) if j < L else 9999)
    stop = max(int(xs.max()), int(geo[8 + j]) if j < L else -1)
    xfirst = max(0, (init - dx + u - 32) // 16 * 16)
    xlast = min((32 * p + 16 + 15) // 16 * 16, (stop + cols - dx + u + 32 + 15) // 16 * 16)
    height = ((7 * p + 16 + 15) // 16 + 1) * 16
    base = np.pad(bg, ((v, height - v - 7 * p), (u, 16 - u + 16)))[:, xfirst:xlast].copy()
    x0 = max(0, (xfirst + 2 - u + p - 1) // p)
    x1 = min(32, (xlast - 3 - u) // p + 1)
    tiles = np.broadcast_to(previous, (len(letters), *previous.shape)).copy()
    # x0 and x1 are inside the unchanged safety margins.
    for start in range(0, len(letters), 48):
        ids = letters[start:start + 48]
        loc = xs[start:start + 48] - dx + u - xfirst
        buf = np.broadcast_to(base, (len(ids), *base.shape)).copy()
        for x in np.unique(loc):
            ix = np.flatnonzero((loc == x) & (ids > 0))
            if not len(ix):
                continue
            y0 = y - dy + v
            part = buf[ix, y0:y0 + rows, x:x + cols]
            buf[ix, y0:y0 + rows, x:x + cols] = np.maximum(part, a[ids[ix], :part.shape[1], :part.shape[2]])
        px = img_compress(lut[buf.reshape(-1, buf.shape[2])], q).reshape(len(ids), height, -1, 3)
        tiles[start:start + len(ids), :, x0:x1] = px[:, v:v + 7 * p:p, u + x0 * p - xfirst:u + x1 * p - xfirst:p]
    return tiles

def options_local(geo, seq, j, params, obs, radius=2, alphabet=36):
    p, n, flags, ox, oy, y, L, h = map(int, geo[:8])
    pitch = (geo[7 + L] - geo[8]) / max(1, L - 1)
    center = int(geo[8 + j]) if j < L else int(round(geo[7 + L] + pitch))
    pool = []
    for x in range(center - radius, center + radius + 1):
        if x < 4 or x + n + 6 >= 32 * p:
            continue
        order, score = propose(geo, params, obs, x, alphabet)
        candidates = list(order)
        if j < L and seq[j] not in candidates:
            candidates.append(seq[j])
        pool.extend([(x, k) for k in candidates])
    if j == L - 1 and L > 5:
        pool.append((center, 0))
    return np.asarray(pool, np.int32)

def substitute(geo, seq, j, s):
    g = geo.copy()
    q = seq.copy()
    x, k = s
    if k == 0:
        g[6] -= 1
        g[8 + j] = -1
    else:
        if j == g[6]:
            g[6] += 1
        g[8 + j] = x
    q[j] = k
    return (g, q)

def targets(geo, frame, trial):
    # Track mismatching compression cells. Restrict work to their neighborhoods.
    p, n, fl, ox, oy, y, L, _ = map(int, geo[:8])
    err = np.abs(frame.astype(np.int16) - trial).max(2).sum(0)
    opt = []
    for j in range(L + int(L < 9)):
        left = geo[8 + j] if j < L else int(round(geo[7 + L] + (geo[7 + L] - geo[8]) / max(1, L - 1)))
        x0 = ox + left + p // 2
        n0 = int(err[max(0, x0):x0 + n].sum())
        if n0:
            opt.append((-n0, j))
    return [t[1] for t in sorted(opt)]

def local_cost(a, obs):
    d = a.astype(np.float32) - obs
    y = d @ YWEIGHT
    return np.log1p((d * d).sum(3) * 0.1 + y * y * 0.18).sum((1, 2))

def scorereplay(pred, img):
    err = abs(pred.astype(np.int16) - img).max(2).astype(np.float32)
    return np.log1p(0.27 * err).sum() + 0.13 * np.count_nonzero(err)

def optimize(frame, seq, geo, params, post, obs, rad=2, alphabet=36, steps=8, verify=False):
    p, n, _, ox, oy = map(int, geo[:5])

    def make(geo, seq):
        return predicted(draw(seq, geo), p, [params])[0]
    pixels = make(geo, seq)
    cost = local_cost(pixels[None], obs)[0]

    def actual(pixels):
        return img_compress(square(p, ox, oy, pixels), post)
    approx = actual(pixels)
    lost = scorereplay(approx, frame)
    seen = set()
    calls = 0
    checks = 0
    for step in range(steps):
        if np.array_equal(approx, frame):
            break
        active = targets(geo, frame, approx)
        j = next((j for j in active if j not in seen), -1)
        if j < 0:
            break
        seen.add(j)
        choices = options_local(geo, seq, j, params, obs, rad, alphabet)
        if not len(choices):
            continue
        tiles = originals(geo, seq, j, choices, params, pixels)
        if verify:
            for v in np.unique(np.r_[0, len(tiles) // 2, len(tiles) - 1]):
                g, q = substitute(geo, seq, j, choices[v])
                other = make(g, q)
                assert np.array_equal(tiles[v], other), (step, j, len(tiles), v, int(np.abs(tiles[v].astype(int) - other).max()), np.where((tiles[v] != other).any(-1)), params)
                checks += 1
        calls += len(tiles)
        err = local_cost(tiles, obs)
        best = -1
        bestloss = lost
        bestimage = None
        explored = set()
        target = 10 if rad > 2 else 6
        for k in np.argsort(err):
            if err[k] > min(err) + 18:
                break
            token = tiles[k].tobytes()
            if token in explored:
                continue
            explored.add(token)
            render = actual(tiles[k])
            loss = scorereplay(render, frame)
            if loss < bestloss:
                bestloss = loss
                bestimage = render
                best = k
                if loss == 0:
                    break
            if len(explored) >= target:
                break
        if best < 0:
            continue
        g, q = substitute(geo, seq, j, choices[best])
        z = make(g, q)
        if not np.array_equal(z, tiles[best]):
            continue
        if bestloss < lost - 100:
            seen = set()
        pixels = z
        cost = err[best]
        geo, seq = (g, q)
        approx = bestimage
        lost = bestloss
    good = np.array_equal(approx, frame)
    return dict(word=seq, geo=geo, cost=float(cost), exact=good, hit=float((approx == frame).all(2).mean()), checks=checks, calls=calls)
SH = np.arange(-24, 25, 8, dtype=np.int32)
GM = np.arange(-0.15, 0.151, 0.075)
BW = [0.0, 0.2, 0.3, 0.4, 0.5]
STENCIL = np.arange(-5, 6)

@lru_cache(1024)
def letter(k, p, n, flag, shift):
    c = DEVICES[p]
    if flag == -7:
        f = fontref(replace(c, n=n))
        b = Image.new('L', (n + 6, n + (n + 2) // 3 + 6), 0)
        ImageDraw.Draw(b).text((3, n + 3), V2[k], anchor='ls', font=f, fill=255)
        return np.array(b)
    a, left, above = glyphs(V2[k], n, c.font, c.weight, flag, c.subx + shift / 64.0, c.suby)
    assert left == 3 and above == n + 3
    return a[0]

def alpha_mask(seq, geo, shift):
    p, n, flag, _, _, y, L, _ = map(int, geo[:8])
    mat = np.zeros((7 * p, 32 * p), np.uint8)
    for z, x in zip(seq[:L], geo[8:8 + L]):
        ink = letter(int(z), p, n, flag, int(shift))
        w = mat[y - n - 3:y - n - 3 + ink.shape[0], x - 3:x - 3 + ink.shape[1]]
        np.maximum(w, ink[:w.shape[0], :w.shape[1]], out=w)
    return mat

def curve(gamma):
    return np.rint(BG + (20.0 - BG) * (np.arange(256)[:, None] / 255.0) ** gamma).astype('uint8')

def render_adapt(seq, geo, style):
    shift, gamma, radius = style
    a = curve(gamma)[alpha_mask(seq, geo, shift)]
    if radius > 0:
        a = np.asarray(Image.fromarray(a).filter(ImageFilter.GaussianBlur(float(radius))))
    return a

@lru_cache(1)
def kernels():
    # Three fractional box passes have variance r^2. Approximate intensity samples first; replay the actual
    # image filter for the final candidates. An exact DCT match is still reported only if obtained.
    k = []
    for r in BW:
        v = 0.5 * r ** 2 / 3.0
        u = np.array([v, 1.0 - 2 * v, v])
        base = np.convolve(np.convolve(u, u), u)
        ch = np.convolve(base, [0.125, 0.125, 0.375, 0.375, 0.0])
        k.append(np.stack([np.pad(base, (2, 2)), ch, ch[::-1]]))
    # Transform taps into separate matrices of center luminance and four chroma offsets.
    weights = []
    for a in k:
        weights.append(np.stack([np.outer(a[j], a[i]).ravel() for i, j in [(0, 0), (1, 1), (2, 1), (1, 2), (2, 2)]]))
    return np.array(weights, np.float32)

def samples_near(seq, geo, all_shifts):
    p, n, flag, _, _, y, L, _ = map(int, geo[:8])
    rr, cc = np.mgrid[0:7, 0:32]
    condition = (rr * p >= y - n - 5) & (rr * p <= y + n // 3 + 6) & (cc * p >= geo[8] - 5) & (cc * p <= geo[7 + L] + n + 5)
    rr, cc = np.nonzero(condition)
    iy = (rr[:, None, None] * p + STENCIL[None, :, None]).clip(0, 7 * p - 1)
    ix = (cc[:, None, None] * p + STENCIL[None, None, :]).clip(0, 32 * p - 1)
    z = np.stack([alpha_mask(seq, geo, dx)[iy, ix].reshape(len(iy), -1) for dx in all_shifts])
    return (z, (rr, cc))

def costfit(seq, geo, obs):
    p, n, flag, _, _, y, L, _ = map(int, geo[:8])
    shifts = SH if flag != -7 else np.array([0])
    gamma = DEVICES[p].gamma + GM
    lut = (np.arange(256, dtype='float32')[None, :] / 255.0) ** gamma[:, None].astype(np.float32)
    z, (rr, cc) = samples_near(seq, geo, shifts)
    material = lut[:, z]
    taps = (material.reshape(-1, 121) @ kernels().reshape(-1, 121).T).reshape(len(gamma) * len(shifts), len(rr), len(BW), 5).transpose(0, 2, 1, 3)
    # True chroma parity is unknown. Apply the same phase to the whole line.
    Y = Ybg - A0 * taps[..., 0]
    options = np.full((4, len(gamma) * len(shifts), len(BW)), 10000000000.0, np.float32)
    for pose in range(4):
        idx = 1 + (cc * p + pose % 2) % 2 + 2 * ((rr * p + pose // 2) % 2)
        C = taps[:, :, np.arange(len(rr)), idx]
        trial = np.maximum(0.0, Y[..., None] + (1.0 - C[..., None]) * (BG - Ybg))
        err = trial - obs[rr, cc]
        yy = err @ YWEIGHT
        cb = (err[..., 2] - yy) * 0.564
        cr = (err[..., 0] - yy) * 0.713
        options[pose] = np.log1p(yy * yy / 42.0 + (cb * cb + cr * cr) / 49.0).sum(2)
    best = np.unravel_index(options.argmin(), options.shape)
    h, g, b = best
    m, x = divmod(g, len(shifts))
    return (float(options[best]), (int(shifts[x]), float(gamma[m]), float(BW[b])), int(h))

def prefit(frame, d, i, depth=12):
    q = d['q'][i]
    poses = d['placements'][i]
    eligible = options(d, i, limit=16)
    if not eligible:
        return None
    best = poses[eligible[0]]
    p, n, flag, ox, oy = map(int, best[:5])
    obs = observe(frame, (p, ox, oy))
    grouped = {}
    for j, k in eligible[:depth]:
        g = poses[j, k]
        code = tuple(g.tolist())
        if code in grouped:
            continue
        loss, style, h = costfit(q[j], g, obs)
        grouped[code] = (loss, style, h, j, k)
    ranked = sorted(grouped.values())
    return (obs, ranked, eligible)

def trialquality(frame, d, i, depth=12, pre=3, hyp=4, candidates=16):
    f = prefit(frame, d, i, depth)
    if f is None:
        return []
    obs, ranked, eligible = f
    q = d['q'][i]
    poses = d['placements'][i]
    offers = []
    for loss, style, phase, j, k in ranked[:pre]:
        g = poses[j, k]
        p = int(g[0])
        a = render_adapt(q[j], g, style)
        ycost = sweep(a, p, obs)
        parity = PH[:, 0] % 2 + 2 * (PH[:, 1] % 2)
        ycost += 4.2 * (parity[None] != phase)
        opts = []
        for idx in np.argsort(ycost.ravel())[:hyp]:
            qi, m = divmod(int(idx), 64)
            opts.append((*PH[m].tolist(), qi + 77))
        test = detailed(opts)
        pack1 = predicted(a, p, test)
        cost, soft = rgbcost(pack1, obs)
        val = cost + 0.25 * soft
        pick = int(val.argmin())
        offers.append((float(val[pick]), style, test[pick], j, k, loss))
    if not offers:
        return []
    offers.sort()
    best = offers[0]
    val, adapt, par, j, k, v = best
    grid = poses[j, k]
    p = int(grid[0])
    alt = []
    for x, y in eligible[:candidates]:
        geom = poses[x, y]
        other = tuple(map(int, geom[:3])) != tuple(map(int, grid[:3]))
        near = [u for u in offers if u[3] == x and u[4] == y]
        if near:
            goal = near[0]
        elif other:
            continue
        else:
            m = render_adapt(q[x], geom, adapt)
            r = predicted(m, p, [par])
            cost, soft = rgbcost(r, obs)
            goal = (float(cost[0] + 0.25 * soft[0]), adapt, par, x, y, v)
        alt.append(goal)
    return sorted(alt)

def active_profiles(c, near=False):
    for s in [0, -1, 1, -2, 2]:
        for flag, off in [(14, 0), (-7, 0), (14, -18), (14, 18)]:
            if near and off and (abs(s) != 2):
                continue
            value = replace(c, n=c.n + s, pitch=c.pitch + s, flags=flag, subx=c.subx + off / 64.0)
            yield (value, 0.45 * abs(s) + (0.25 if flag == -7 else 0.0) + 0.32 * abs(off) / 18.0, off)

def local_sweep(frame, poses, q, offers, iterations=2):
    if not offers:
        return []
    center = offers[0]
    u, v = center[3:5]
    g = poses[u, v]
    p = int(g[0])
    obs = observe(frame, (p, g[3], g[4]))
    ref = DEVICES[p]

    def refine(style, par, j, k, iteration):
        dx, gm, bw = style
        geom = poses[j, k]
        sc = 0.045 if iteration == 0 else 0.021
        h = 4 if iteration == 0 else 2
        sx = [dx] if geom[2] == -7 else [max(-32, dx - h), dx, min(32, dx + h)]
        radii = np.unique(np.clip(np.array([bw - sc, bw, bw + sc]), 0.0, 0.57))
        powers = [gm - sc, gm, gm + sc]
        candidates = list(itertools.product(sx, powers, radii))
        colors = []
        pix = {}
        for tup in candidates:
            shift, gamma, blur = tup
            if shift not in pix:
                pix[shift] = alpha_mask(q[j], geom, shift)
            src = curve(gamma)[pix[shift]]
            if blur > 0:
                src = np.asarray(Image.fromarray(src).filter(ImageFilter.GaussianBlur(float(blur))))
            colors.append(predicted(src, p, [par])[0])
        r = np.array(colors)
        cost, soft = rgbcost(r, obs)
        score = cost + 0.25 * soft
        i = int(score.argmin())
        return (float(score[i]), candidates[i], par, j, k)
    val, style, par, j, k, _ = center
    for it in range(iterations):
        val, style, par, j, k = refine(style, par, j, k, it)
    corrected = []
    for z in offers:
        jj, kk = z[3:5]
        geo = poses[jj, kk]
        if geo[1] == g[1] and geo[2] == g[2]:
            alt = render_adapt(q[jj], geo, style)
            t = predicted(alt, p, [par])
            cost, soft = rgbcost(t, obs)
            r = (float(cost[0] + 0.25 * soft[0]), style, par, jj, kk, z[5])
            corrected.append(r if r[0] < z[0] else z)
        else:
            corrected.append(z)
    return sorted(corrected)

def compare(d, spec, base, weight):
    pred = base.copy()
    n = len(pred)
    pose = np.full((n, 17), -1, int)
    style = np.zeros((n, 3))
    uvq = np.zeros((n, 3), np.int32)
    cost = np.full(n, 100000000.0)
    margin = np.zeros(n)
    agreement = np.zeros(n, int)
    for j, options0 in spec.items():
        rows = d['z'][j]
        q = d['q'][j]
        # Compare distinct words, not repeated geometric guesses for the same sentence.
        score = {}
        entries = {}
        for option in options0:
            val, ar, params, i, k, rough = option
            loss = rows[i] + weight * val
            if loss < score.get(i, 1e+30):
                score[i] = float(loss)
                entries[i] = option
        order = sorted(score, key=lambda i: score[i])
        ix = order[0]
        best = entries[ix]
        pred[j] = q[ix]
        pose[j] = d['placements'][j, ix, best[4]]
        cost[j] = best[0] / max(pose[j, 6], 1)
        style[j] = best[1]
        uvq[j] = best[2]
        margin[j] = float(score[order[1]] - score[ix]) if len(order) > 1 else 0
        agreement[j] = int(np.array_equal(pred[j], d['best'][j])) + int(np.array_equal(pred[j], base[j]))
    return dict(pred=pred, cost=cost, margin=margin, agreement=agreement, geometry=pose, style=style, par=uvq)
# Compact geometry caches contain no user images.

@lru_cache(10)
def _pattern(p, n, pitch, phase):
    c = replace(DEVICES[p], n=n, pitch=pitch, phase=phase)
    atoms, design, meta, penalty = lattice(c, step=1 / 12, phasecount=6)
    order = np.argsort(-prior0()[1:]) + 1
    pri = prior0()[order]
    cost = (-np.log(pri / pri.sum())).astype('float32')
    slots = np.full((len(atoms), 18), -1, np.int32)
    ids = {}
    codes = np.zeros_like(slots)
    for i, (x, y, end) in enumerate(atoms.tolist()):
        a = y - round(0.863 * n)
        b = y + round(0.142 * n)
        h = 0
        for k in range((x + p - 1) // p, end):
            for t in range((a + p - 1) // p, b // p + 1):
                sig = (k * p - x, t * p - y, k * p % 2, t * p % 2)
                codes[i, h] = ids.setdefault(sig, len(ids))
                slots[i, h] = t * 32 + k
                h += 1
    spec = Patterns(c, meta, atoms, np.array([32]), design, penalty, (slots >= 0).sum(1), slots, codes, None, None, order, np.argsort(order), cost)
    return (spec, np.array(list(ids), np.int32).T)

def _bank(c, blur):
    a, (x, y, px, py) = _pattern(c.p, c.n, c.pitch, c.phase)
    d, left, above, gray, _ = grd(c)
    u = x + left
    v = y + above
    ink = np.ascontiguousarray(gray[d][:, :, a.order])
    if blur:
        r = 0.37 ** 2 / 6
        g = np.array([r, 1 - 2 * r, r])
        weights = np.convolve(np.convolve(g, g), g)[1:-1]
        weights /= weights.sum()
        temp = correlate1d(ink, weights, axis=0, mode='nearest', output=np.float32)
        ink = np.rint(correlate1d(temp, weights, axis=1, mode='nearest')).astype('uint8')
        del temp
    y = np.ascontiguousarray(ink[v, u])
    colors = []
    # Reproduce the four JPEG chroma origins by separable taps.
    for sy in [1, -1]:
        w1 = [1, 1, 3, 3, 0.0] if sy == 1 else [0.0, 3, 3, 1, 1]
        t = correlate1d(ink, w1, axis=0, mode='nearest', output=np.uint16)
        for sx in [1, -1]:
            w2 = [1, 1, 3, 3, 0.0] if sx == 1 else [0.0, 3, 3, 1, 1]
            r = correlate1d(t, w2, axis=1, mode='nearest', output=np.uint16)
            colors.append(np.ascontiguousarray((r[v, u] + 32) // 64, np.uint8))
            del r
        del t
    base = np.rint(np.mean(colors, axis=0, dtype=np.float32)).astype('uint8')
    phase = px + 2 * py
    tables = []
    for k in range(4):
        col = np.empty_like(base)
        for ell in range(4):
            mask = phase ^ k == ell
            col[mask] = colors[ell][mask]
        tables.append(replace(a, c=c, y=y, col=col))
    return (replace(a, c=c, y=y, col=base), tables)

def _search(frame, grid, count, blur, progress):
    f = fresh_capture(grid, frame)
    c0 = DEVICES[grid[0]]
    if blur:
        variants = list(active_profiles(c0, near=True))
        k, top, carry, sy, sc, alpha = (690, 104, 12, 0.031, 0.07, 0.91)
        width, keep, lang, trials = (112, 36, 0.99, 24)
    else:
        variants = [(c, w, 0) for c, w in profile_set(c0, 'ten')]
        k, top, carry, sy, sc, alpha = (724, 108, 10, 0.036, 0.071, 0.83)
        width, keep, lang, trials = (92, 32, 0.97, 16)
    bag = []
    for index, (c, penalty, offset) in enumerate(variants, 1):
        progress(('亚像素与模糊匹配' if blur else '匹配字形与采点位置') + f' {index}/{len(variants)}')
        a, b = _bank(c, blur)
        configs = one(a, b, f, k, top, carry, sy, sc, alpha, 1, lo=count or 5, hi=count or 9)
        for z, xy, L, m, coords, h in configs:
            bag.append((z + penalty, xy, L, m + penalty / L, (c, coords), h))
        bag.sort(key=lambda v: v[0])
        del bag[carry:]
        del a, b, configs
    if not bag:
        return None
    raw = [(grid, [r[:4] for r in bag], [r[:3] for r in bag])]
    meta = [[r[4] for r in bag]]
    progress('按本地字频与笔画筛选候选')
    out = search_poses(raw, pooled=carry, beam=width, keep=keep, language=lang, threads=1, savepaths=trials)
    coords = np.full((1, trials, 2, 17), -1, np.int32)
    counts = Counter()
    for index, q, (cf, (x, y)), cost, ix in plausible(out, 0, raw, meta, trial=trials, nposes=2):
        j = counts[index]
        counts[index] += 1
        g = coords[0, index, j]
        g[:8] = [cf.p, cf.n, cf.flags, *grid[1:], y, len(x), bag[ix][5]]
        g[8:8 + len(x)] = x
    out['placements'] = coords
    progress('对照重画后的颜色与 JPEG 压缩痕迹')
    if blur:
        out.update(physical=np.zeros((1, trials, 2, 1, 1), np.float32), approximate=np.full((1, trials, 2), 1000000.0, np.float32))
        used = Counter()
        for index, q, cf, cost, ix in plausible(out, 0, raw, meta, trial=trials, nposes=2):
            out['approximate'][0, index, used[index]] = cost
            used[index] += 1
    else:
        cases = [(frame, None)]
        out.update(execute_shift(cases, raw, meta, out, 16, 2, PHASES))
        out.update(phasegrid(out, cases))
    return out

def _attempt(frame, grid, count, progress, native=True):
    d = _search(frame, grid, count, False, progress)
    if d is None:
        return None
    ranking = output(d, boost=0.4, a=0.3, b=0.25, j=0, temp=1.0)
    base = ranking['pred']
    if not native:
        # Re-encoding the outer JPEG requires knowing the crop's missing borders.
        # Permit the earlier residual gate, but never label such a crop pixel-exact.
        res = d['physical_refined'][0, ranking['choice'][0]]
        ev = res[res[:, 0].argmin()]
        if ranking['confidence'][0] >= 0.99 and ev[4] <= 1.5 and (ev[0] < 1.4 * max(1, np.count_nonzero(base))):
            return (base[0], 'matched')
    init = topcheck(frame, d, 0, 0)
    exact = init['exact']
    if len(exact) == 1:
        return (d['q'][0, exact[0]], 'exact')
    if not exact and init['hit'] >= 0.78:
        progress('逐字复查压缩后的像素')
        a, b = divmod(init['strong'], 2)
        geo = d['placements'][0, a, b]
        q = d['q'][0, a]
        params = tuple(map(int, d['physical_refined'][0, a, b, 5:]))
        result = optimize(frame, q, geo, params, init['quality'], observe(frame, grid), rad=3, alphabet=56, steps=10)
        if result['exact']:
            return (result['word'], 'exact')
    reg = _search(frame, grid, count, True, progress)
    if reg is None:
        return None
    options0 = trialquality(frame, reg, 0, depth=22, pre=4, hyp=4, candidates=32)
    if not options0:
        return None
    final = local_sweep(frame, reg['placements'][0], reg['q'][0], options0)
    r = compare(reg, {0: final}, base, 0.65)
    cost = r['cost'][0]
    if cost < 3 and r['margin'][0] >= 2 and (r['agreement'][0] >= 1):
        return (r['pred'][0], 'matched')
    if cost < 4:
        return (r['pred'][0], 'weak')
    return None

def _frame(a, x, y, p):
    # Translate by whole cells. No interpolation, rescaling or JPEG re-save.
    h, w = a.shape[:2]
    H = 8 * p - 1
    W = 33 * p - 1
    xx = x * p
    yy = y * p
    bg = np.median(a.reshape(-1, 3), axis=0).round().astype('uint8')
    out = np.full((H, W, 3), bg, np.uint8)
    u = max(0, -xx)
    v = max(0, -yy)
    i = max(0, xx)
    j = max(0, yy)
    width = min(w - u, W - i)
    height = min(h - v, H - j)
    if width > 0 and height > 0:
        out[j:j + height, i:i + width] = a[v:v + height, u:u + width]
    return out

def _align(a, grid, count, xs, ys):
    # Cropping can discard the outer blank cells or an entire unsampled glyph.
    # Compare shifts with the same visual evidence used in the full search.
    p, ox, oy = grid
    c = DEVICES[p]
    spec, banks = _bank(c, False)
    best = None
    score = math.inf
    for y in [2] if np.ptp(ys) == 2 else [2, 3]:
        for x in [2, 3, 4, 5]:
            if x + np.ptp(xs) >= 31:
                continue
            shifted = _frame(a, x - int(xs.min()), y - int(ys.min()), p)
            f = fresh_capture(grid, shifted)
            states = one(spec, banks, f, 724, 72, 2, 0.036, 0.071, 0.83, 1, lo=count or 5, hi=count or 9)
            if not states:
                continue
            cost = states[0][0] + 0.8 * (x - 2)
            if cost < score:
                score = cost
                best = shifted
    return best

def _result(detail, p=0, **overrides):
    r = dict(text='', partial='', guess='', detail=detail, pitch=int(p), engine='本机精查', mobile=True)
    if p in DEVICES:
        r['font'] = 'MiSans' if p == 16 else 'OPPO Sans'
    return {**r, **overrides}

def _infer(a, count, progress):
    h, w = a.shape[:2]
    if not 35 <= h <= 360 or not 125 <= w <= 1600:
        return _result('请只框选一行 5 至 9 个汉字，四周留一格背景。')
    if count and count not in range(5, 10):
        return _result('本机精查支持 5 至 9 个汉字。较长的单行请改用浏览器手机模式。')
    score, p, ox, oy = grid_detect(a, (0, 0, w, h))[0]
    if p not in DEVICES or score < 1.0:
        return _result('只支持 16 或 19 像素的手机采点网格。', p if score > 1 else 0)
    if max(abs(np.median(a.reshape(-1, 3), axis=0) - green)) > 20:
        return _result('本机精查目前只校准了浅绿色背景。请缩小范围，避开气泡边框及其他内容。', p)
    if (h - oy) // p < 2:
        return _result('可用的采样点不足，请保留整行和上下留白。', p)
    centers = cell_features(a, p, ox, oy)[:, :, 0]
    ys, xs = np.nonzero(centers > 32)
    if len(xs) < 5 or centers.max() < 150 or np.ptp(ys) > 2 or (not 5 <= np.ptp(xs) <= 27):
        return _result('没有找到完整的手机文字行。请保留原尺寸和色块边缘，只选一行 5 至 9 个汉字。', p)
    font = PHONE_FONTS[DEVICES[p].font]
    if not os.path.isfile(font):
        return _result('本机缺少 ' + os.path.basename(font) + '。请将有权使用的字体放到数据文件旁。', p)
    if any((not (DATA / f'lm_{direction}{n}.rec').is_file() for n in range(2, 6) for direction in ('f', 'r'))):
        return _result('本机缺少完整的字频表。请将语言数据包解压到程序同一目录。', p)
    grid = (p, ox, oy)
    native = (h, w) == (8 * p - 1, 33 * p - 1)
    if native:
        frame = a
    else:
        progress('估计选区与采样网格的相对位置')
        frame = _align(a, grid, count, xs, ys)
        if frame is None:
            return _result('无法定位完整的一行。请在四周留出一格背景。', p)
    choice = _attempt(frame, grid, count, progress, native)
    if not choice:
        return _result('未找到足够接近的候选。可手动填写字数，或使用浏览器手机模式。', p)
    ids, tier = choice
    text = ''.join((V2[i] for i in ids if i))
    if not text or (count and len(text) != count):
        return _result('候选字数与所填数值不符。', p)
    if tier == 'weak':
        return _result('重画后仍有差异。仅提供低把握推测。', p, guess=text, count=len(text), quality=tier)
    if tier == 'exact' and native:
        return _result('候选重画并压缩后与选区逐像素一致。仍可能有其他读法，请核对原图。', p, text=text, count=len(text), quality=tier)
    detail = '已通过重画比对。首尾可能漏字，结果只供核对。'
    return _result(detail, p, partial=text, count=len(text), quality=tier)

def infer(rgb, count=0, progress=None):
    """Infer one original-resolution RGB crop. Never reads an answer or writes a screenshot.

 Return JSON-compatible dictionary. 'guess' is a separate, deliberately
 low-confidence hypothesis. Unsupported inputs return no text.
 """
    a = np.asarray(rgb)
    if a.ndim != 3 or a.shape[2] != 3 or a.dtype != np.uint8:
        return _result('需要未缩放的 RGB 图片。')
    try:
        count = int(count or 0)
    except (ValueError, TypeError, OverflowError):
        return _result('字数格式无效。')
    progress = progress or (lambda message: None)
    with _lock:
        return _infer(np.ascontiguousarray(a), count, progress)
