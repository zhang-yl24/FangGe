"""Recreate the optional desktop glyph banks, or build five OFL banks.

    python fg_bank.py --open-font "path/to/NotoSansSC-VF.ttf"
    python fg_bank.py                  # 33 local-only Windows banks
    python fg_bank.py --verify         # compare against existing local files

No network access. Run in the project directory. Only the open-font mode
is intended for redistribution. See fg_noto_OFL.txt for that font's terms.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
WINDOWS = Path(os.environ.get("SystemRoot", "C:/Windows"))
FONTS = WINDOWS / "Fonts"
SIZES = (22, 24, 28, 32, 36)
FACES = ("msyh.ttc", "simhei.ttf", "Deng.ttf")
THEMES = ((149, 236, 105), (255, 255, 255), (31, 31, 31))
CHARS = "".join(bytes((a, b)).decode("gb2312", "ignore")
                for a in range(176, 248) for b in range(161, 255))
SYMBOLS = CHARS + "，。！？；：（）《》、【】．％"
assert len(CHARS) == 6763 and len(SYMBOLS) == 6778


def pillow_bank(path, n, regular=False):
    font = ImageFont.truetype(str(path), n)
    if regular:
        if font.getname()[0] != "Noto Sans SC":
            raise ValueError("Expected Noto Sans SC for the open template bank")
        if font.getname()[1] != "Regular":
            font.set_variation_by_name("Regular")
        if font.getname()[1] != "Regular":
            raise ValueError("Expected Regular weight")
    page = Image.new("L", (64 * n, 60 * 2 * n), 0)
    draw = ImageDraw.Draw(page)
    for i, ch in enumerate(CHARS[:3755], 1):
        draw.text((n * (i % 64), n * (2 * (i // 64) + 1)),
                  ch, font=font, fill=255, anchor="ls")
    data = np.asarray(page).reshape(60, 2 * n, 64, n).transpose(0, 2, 1, 3)
    pixels = data.reshape(-1, 2 * n, n)[1:3756]
    yy, xx = np.where(np.any(pixels, axis=0))
    a, b = int(yy.min()), int(yy.max() + 1)
    l, r = int(xx.min()), int(xx.max() + 1)
    return pixels[:, a:b, l:r], l, a - n, []


def build_gdi(out):
    csc = next((WINDOWS / arch / "v4.0.30319" / "csc.exe" for arch in (
        "Microsoft.NET/Framework64", "Microsoft.NET/Framework")
        if (WINDOWS / arch / "v4.0.30319" / "csc.exe").is_file()), None)
    if not csc:
        raise RuntimeError("Windows .NET Framework 4 compiler csc.exe is required")
    target = out / "fg_bank_gdi.exe"
    subprocess.run([str(csc), "/nologo", "/target:exe", "/optimize+",
                    "/reference:System.Drawing.dll", "/reference:System.Windows.Forms.dll",
                    "/out:" + str(target), str(HERE / "fg_bank.cs")], check=True)
    return target


def gdi_bank(exe, n, f):
    command = [str(exe), str(f), str(n)]
    banks = []
    for t, rgb in enumerate(THEMES):
        data = subprocess.check_output(command + [str(t)], input=CHARS[:3755].encode("utf-8"))
        src = np.frombuffer(data, dtype=np.uint8).reshape(-1, 2 * n * 64 + 8, 3)
        tiles = src[:, :64 * 2 * n].reshape(-1, 2 * n, 64, 2 * n, 3)
        atlas = tiles.transpose(0, 2, 1, 3, 4).reshape(-1, 2 * n, 2 * n, 3)
        atlas = atlas[:3755, :, :n+8].astype(np.int16)
        banks.append(np.abs(atlas - np.asarray(rgb, dtype=np.int16)).astype(np.uint8))
    yy, xx = np.where(np.any(banks[0] != 0, axis=(0, 3)))
    a, b = int(yy.min()), int(yy.max() + 1)
    l, r = int(xx.min()), int(xx.max() + 1)
    colors = [v[:, a:b, l:r] for v in banks]
    u = colors[0].astype(np.int32)
    codes = u[..., 0] * 65536 + u[..., 1] * 256 + u[..., 2]
    _, index, inverse = np.unique(codes.ravel(), return_index=True, return_inverse=True)
    combined = np.concatenate(colors, axis=3).reshape(-1, 9)
    table = combined[index]
    if not np.array_equal(combined, table[inverse]):
        # On some Windows builds distinct anti-aliasing values coincide on green.
        table, inverse = np.unique(combined, axis=0, return_inverse=True)
    if len(table) > 65536:
        raise RuntimeError("GDI palette does not fit in a 16-bit lookup table")
    pixels = inverse.astype(np.uint8 if len(table) <= 256 else "<u2").reshape(codes.shape)
    return pixels, l - 4, a - n, table.ravel().tolist()


def skia_bank(n, f):
    command = ["node", str(HERE / "fg_bank.cjs"), str(f), str(n)]
    blob = subprocess.check_output(command, input=SYMBOLS.encode("utf-8"))
    head, raw = blob.split(b"\n", 1)
    meta = json.loads(head)
    pixels = np.frombuffer(raw, dtype=np.uint8 if meta["b"] == 1 else "<u2")
    return pixels.reshape(len(SYMBOLS), meta["h"], meta["w"]), meta["l"], meta["t"], meta["table"]


def persist(target, verify, e, n, f, bank):
    pixels, left, top, table = bank
    k, height, width = pixels.shape
    metadata = dict(e=e, n=n, f=f, w=width, h=height, l=left, t=top,
                    k=k, b=pixels.dtype.itemsize, table=table)
    raw = pixels.tobytes()
    stem = target / f"scope-{e}{n}_{f}"
    info, archive = stem.with_suffix(".json"), stem.with_suffix(".gz")
    if verify:
        if json.loads(info.read_text("utf-8")) != metadata or gzip.decompress(archive.read_bytes()) != raw:
            raise ValueError(f"Template mismatch in {stem.name}")
    else:
        data = gzip.compress(raw, compresslevel=5, mtime=0)
        archive.write_bytes(data)
        info.write_text(json.dumps(metadata, separators=(",", ":")), encoding="utf-8")
    print("Verified" if verify else "Built", stem.name, k, width, height, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open-font", type=Path, nargs="?", const=FONTS / "NotoSansSC-VF.ttf",
                        help="Build only five OFL Noto Sans SC Regular banks")
    parser.add_argument("--fonts", type=Path, default=FONTS, help="Windows Fonts directory")
    parser.add_argument("--out", type=Path, default=Path.cwd(), help="Existing output directory")
    parser.add_argument("--verify", action="store_true", help="Check regenerated values in memory")
    args = parser.parse_args()
    out = args.out.resolve(strict=True)
    if not out.is_dir():
        parser.error("--out must be a directory")
    letters = out / "symbolset6778.txt"
    if letters.exists() and letters.read_text("utf-8") != SYMBOLS:
        parser.error("Unexpected contents in symbolset6778.txt")
    if not args.verify and not letters.exists():
        letters.write_text(SYMBOLS, encoding="utf-8")
    if args.open_font:
        for n in SIZES:
            persist(out, args.verify, "P", n, 4, pillow_bank(args.open_font, n, True))
        return
    if sys.platform != "win32" or not shutil.which("node"):
        parser.error("The desktop bank requires Windows and Node.js")
    for face in FACES:
        if not (args.fonts / face).is_file():
            parser.error(f"Missing {face}. Install the Simplified Chinese supplemental fonts in Windows.")
    exe = build_gdi(out)
    for f, face in enumerate(FACES):
        for n in SIZES:
            persist(out, args.verify, "P", n, f, pillow_bank(args.fonts / face, n))
            if n in (24, 28, 36):
                persist(out, args.verify, "W", n, f, gdi_bank(exe, n, f))
                persist(out, args.verify, "S", n, f, skia_bank(n, f))


if __name__ == "__main__":
    main()
