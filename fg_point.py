"""Build the two optional local point-sampling glyph banks.

Run next to scope-locale.json. Supply your own fonts in this directory or
Windows Fonts, or pass --mi FILE --op FILE. The pygame wheel supplies a
FreeType DLL on Windows. A system FreeType or FREETYPE_DLL also works.
No desktop window, network access, or font installation is needed.
"""
from __future__ import annotations

import argparse
import base64
import ctypes as c
from ctypes.util import find_library
import importlib.util
import json
import os
from pathlib import Path
import zlib

import numpy as np


class Bitmap(c.Structure):
    _fields_ = [
        ("rows", c.c_uint), ("width", c.c_uint), ("pitch", c.c_int),
        ("buffer", c.c_void_p), ("num_grays", c.c_ushort),
        ("mode", c.c_ubyte), ("palette_mode", c.c_ubyte), ("palette", c.c_void_p),
    ]


class Slot(c.Structure):
    _fields_ = [
        ("refs", c.c_void_p * 3), ("index", c.c_uint), ("generic", c.c_void_p * 2),
        ("metrics", c.c_long * 8), ("advance", c.c_long * 4), ("format", c.c_uint),
        ("bitmap", Bitmap), ("left", c.c_int), ("above", c.c_int),
    ]


class Face(c.Structure):
    _fields_ = [
        ("index", c.c_long * 5), ("names", c.c_void_p * 2), ("fixed", c.c_int),
        ("sizes", c.c_void_p), ("ncmap", c.c_int), ("cmap", c.c_void_p),
        ("generic", c.c_void_p * 2), ("bbox", c.c_long * 4), ("units", c.c_ushort),
        ("metrics", c.c_short * 7), ("slot", c.POINTER(Slot)),
    ]


def locate_freetype():
    if os.environ.get("FREETYPE_DLL"):
        return os.environ["FREETYPE_DLL"]
    spec = importlib.util.find_spec("pygame")
    if spec and spec.origin:
        dll = Path(spec.origin).parent / "freetype.dll"
        if dll.is_file():
            return str(dll)
    native = find_library("freetype")
    if native:
        return native
    raise RuntimeError("Install pygame==2.6.1 on Windows or set FREETYPE_DLL")


def library():
    ft = c.CDLL(locate_freetype())
    handle, face = c.c_void_p, c.POINTER(Face)
    api = {
        "FT_Init_FreeType": [c.POINTER(handle)],
        "FT_New_Memory_Face": [handle, c.c_char_p, c.c_long, c.c_long, c.POINTER(face)],
        "FT_Done_Face": [face], "FT_Done_FreeType": [handle],
        "FT_Set_Var_Design_Coordinates": [face, c.c_uint, c.POINTER(c.c_long)],
        "FT_Set_Char_Size": [face, c.c_long, c.c_long, c.c_uint, c.c_uint],
        "FT_Set_Transform": [face, handle, c.POINTER(c.c_long)],
        "FT_Load_Char": [face, c.c_ulong, c.c_int32],
    }
    for name, args in api.items():
        func = getattr(ft, name)
        func.argtypes = args
        func.restype = None if name == "FT_Set_Transform" else c.c_int
    return ft


def ok(status):
    if status:
        raise RuntimeError(f"FreeType error {status}")


def sample(ft, lib, font, letters, n, weight, shift, up, down):
    # Memory-backed face also supports paths containing non-ASCII characters.
    blob = font.read_bytes()
    face = c.POINTER(Face)()
    ok(ft.FT_New_Memory_Face(lib, blob, len(blob), 0, c.byref(face)))
    try:
        if weight:
            ok(ft.FT_Set_Var_Design_Coordinates(face, 1, c.byref(c.c_long(weight * 65536))))
        ok(ft.FT_Set_Char_Size(face, 0, n * 64, 72, 72))
        if shift:
            ft.FT_Set_Transform(face, None, (c.c_long * 2)(int(shift * 64), 0))
        height = up + down + 1
        buf = np.zeros((len(letters), height, n), dtype=np.uint8)
        for i, ch in enumerate(letters):
            # 14 = FT_LOAD_RENDER | FT_LOAD_NO_HINTING | FT_LOAD_NO_BITMAP
            ok(ft.FT_Load_Char(face, ord(ch), 14))
            slot = face.contents.slot.contents
            bit = slot.bitmap
            if not bit.width or not bit.rows:
                continue
            if (bit.mode != 2 or bit.pitch < bit.width or bit.pitch > n * 8
                    or bit.rows > n * 3 or not bit.buffer):
                raise ValueError(f"Unexpected glyph bitmap for {ch}")
            raw = c.string_at(bit.buffer, bit.rows * bit.pitch)
            glyph = np.frombuffer(raw, dtype=np.uint8).reshape(-1, bit.pitch)
            x, y = slot.left, up - slot.above
            left, right = max(x, 0), min(x + bit.width, n)
            top, bottom = max(y, 0), min(y + bit.rows, height)
            if left < right and top < bottom:
                buf[i, top:bottom, left:right] = glyph[top-y:bottom-y, left-x:right-x]
        return buf
    finally:
        ok(ft.FT_Done_Face(face))


def font_path(name):
    fonts = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"
    candidates = (Path(name), fonts / name)
    return next((item for item in candidates if item.is_file()), Path(name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mi", type=Path, default=font_path("MiSans-Regular.ttf"))
    parser.add_argument("--op", type=Path, default=font_path("OPPO Sans 4.0.ttf"))
    parser.add_argument("--locale", type=Path, default=Path("scope-locale.json"))
    parser.add_argument("--out", type=Path, default=Path("scope-mobile.json"))
    parser.add_argument("--verify", action="store_true", help="Compare to existing --out data")
    args = parser.parse_args()
    for path in (args.mi, args.op, args.locale):
        if not path.is_file():
            parser.error(f"Missing file {path}")
    if args.out.resolve() in (args.mi.resolve(), args.op.resolve(), args.locale.resolve()):
        parser.error("Output must be separate from input files")
    profile = json.loads(args.locale.read_text(encoding="utf-8"))
    letters = profile["s"]
    if len(letters) != 3756 or len(set(letters)) != 3756:
        parser.error("Unexpected alphabet in locale data")
    ft, lib = library(), c.c_void_p()
    ok(ft.FT_Init_FreeType(c.byref(lib)))
    try:
        for key, font, n, weight, gamma, shift in (
                ("mi", args.mi, 46, 0, 1.31, 0), ("op", args.op, 53, 387, 1.21, .25)):
            spec = profile[key]
            up, down = round(.863 * n), round(.142 * n)
            if (spec["n"], spec["up"], spec["lo"]) != (n, up, down):
                raise ValueError("Unexpected mobile font geometry")
            pixels = sample(ft, lib, font, letters, n, weight, shift, up, down)
            packed = np.rint((pixels / 255) ** gamma * 31).astype(np.uint8).tobytes()
            spec["code"] = base64.b64encode(zlib.compress(packed, 5)).decode("ascii")
            print(key, len(packed), "uncompressed bytes")
    finally:
        ok(ft.FT_Done_FreeType(lib))
    if args.verify:
        previous = json.loads(args.out.read_text(encoding="utf-8"))
        for key in ("mi", "op"):
            def decode(item):
                return zlib.decompress(base64.b64decode(item[key].pop("code")))
            if decode(previous) != decode(profile):
                raise RuntimeError(f"{key} glyph data differs from the existing build")
        if previous != profile:
            raise RuntimeError("Locale differs from the existing build")
        print("Verified both mobile banks and locale")
    else:
        output = json.dumps(profile, ensure_ascii=False, separators=(",", ":"))
        args.out.write_text(output, encoding="utf-8")
        print("Saved local-only data to", args.out)


if __name__ == "__main__":
    main()
