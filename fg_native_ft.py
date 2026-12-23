"""FreeType coverage masks for two experimental font profiles.
Uses the local FreeType library. All fonts kept private; no system installation needed.
"""
import ctypes as c
import ctypes.util
from pathlib import Path
import os, sys
BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('FG_DATA', str(BASE))).resolve()
import numpy as np
from functools import lru_cache
P, L, I, S, B, U = (c.c_void_p, c.c_long, c.c_int, c.c_short, c.c_ubyte, c.c_uint)

class Bitmap(c.Structure):
    _fields_ = [('h', U), ('w', U), ('pitch', I), ('buffer', P), ('num_grays', c.c_ushort), ('mode', B), ('palette_mode', B), ('palette', P)]

class Slot(c.Structure):
    _fields_ = [('refs', P * 3), ('index', U), ('generic', P * 2), ('metrics', L * 8), ('adv', L * 4), ('format', U), ('bitmap', Bitmap), ('left', I), ('above', I)]

class FaceRec(c.Structure):
    _fields_ = [('id', L * 5), ('names', P * 2), ('fixed', I), ('sizes', P), ('ncmap', I), ('cmap', P), ('generic', P * 2), ('bbox', L * 4), ('units', c.c_ushort), ('metrics', S * 7), ('slot', c.POINTER(Slot))]

class Vec(c.Structure):
    _fields_ = [('x', L), ('y', L)]
F = c.POINTER(FaceRec)
dll = Path(sys.prefix) / 'Lib/site-packages/pygame/freetype.dll'
runtime = os.environ.get('FREETYPE_DLL') or (str(dll) if dll.exists() else ctypes.util.find_library('freetype'))
if not runtime:
    raise ImportError('FreeType required. Install pygame on Windows or set FREETYPE_DLL.')
lib = c.CDLL(runtime)

def reg(n, args, ret=I):
    f = getattr(lib, n)
    f.argtypes = args
    f.restype = ret
    return f
init = reg('FT_Init_FreeType', [c.POINTER(P)])
new = reg('FT_New_Memory_Face', [P, c.c_char_p, L, L, c.POINTER(F)])

@lru_cache(2)
def font_data(path):
    return Path(path).read_bytes()
release = reg('FT_Done_Face', [F])
setweight = reg('FT_Set_Var_Design_Coordinates', [F, U, c.POINTER(L)])
setsize = reg('FT_Set_Char_Size', [F, L, L, U, U])
transform = reg('FT_Set_Transform', [F, P, c.POINTER(Vec)], None)
render = reg('FT_Load_Char', [F, c.c_ulong, c.c_int32])

def ok(rc):
    if rc:
        raise RuntimeError('FreeType code %d' % rc)
ft = P()
ok(init(c.byref(ft)))
FONTS = {'mi': str(DATA / 'MiSans-Regular.ttf'), 'op': str(DATA / 'OPPO Sans 4.0.ttf')}

def glyphs(s, n=45, font='mi', weight=0, flags=14, subx=0, suby=0, pad=3):
    name = FONTS.get(font, font)
    if not Path(name).is_file():
        raise FileNotFoundError(name)
    data = font_data(name)
    face = F()
    ok(new(ft, data, len(data), 0, c.byref(face)))
    try:
        if weight:
            ok(setweight(face, 1, c.byref(L(round(weight * 65536)))))
        ok(setsize(face, 0, round(n * 64), 72, 72))
        if subx or suby:
            vec = Vec(round(subx * 64), -round(suby * 64))
            transform(face, None, c.byref(vec))
        a = int(np.ceil(n))
        height = a + (a + 2) // 3 + 2 * pad
        width = a + 2 * pad
        top = a + pad
        buf = np.zeros((len(s), height, width), np.uint8)
        pos = face.contents.slot
        for i, ch in enumerate(s):
            if ch in '□ ':
                continue
            ok(render(face, ord(ch), flags))
            p = pos.contents
            bit = p.bitmap
            if bit.w * bit.h == 0:
                continue
            if bit.mode != 2 or bit.pitch < bit.w or bit.h > 3 * a or (bit.w > 3 * a) or (not bit.buffer):
                raise ValueError((bit.w, bit.h, bit.pitch, bit.mode))
            arr = np.frombuffer(c.string_at(bit.buffer, bit.h * bit.pitch), dtype='uint8').reshape(-1, bit.pitch)[:, :bit.w]
            x = p.left + pad
            y = top - p.above
            l = max(0, x)
            r = min(x + bit.w, width)
            u = max(0, y)
            d = min(y + bit.h, height)
            if r > l and d > u:
                buf[i, u:d, l:r] = arr[u - y:d - y, l - x:r - x]
        return (buf, pad, top)
    finally:
        release(face)

@lru_cache(1)
def bank(s, n, font, weight=0, flags=14, subx=0, suby=0):
    return glyphs(s, n, font, weight, flags, subx, suby)
