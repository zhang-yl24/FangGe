"""Build the two local computation libraries. No network or admin rights required.

Use Python 3.11+ and a recent g++ (64-bit MinGW-w64 on Windows). Optional
--corpus accepts a gzip JSONL stream of lists of Chinese sentences. This
rebuilds the frequency tables from your own data instead of downloading them.
"""
from pathlib import Path
import argparse
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile

BASE = Path(__file__).resolve().parent
SUFFIX = ".dll" if os.name == "nt" else ".dylib" if sys.platform == "darwin" else ".so"


def compile_cpp(name, destination, shared=True):
    options = ["-std=c++17", "-O3"]
    if shared:
        options += ["-shared"] if sys.platform != "darwin" else ["-dynamiclib"]
    if os.name == "nt":
        options += ["-static", "-static-libgcc", "-static-libstdc++"]
    else:
        options += ["-fPIC"]
    command = [os.environ.get("CXX", "g++"), *options, str(BASE / name), "-o", str(destination)]
    print("Compiling", name, flush=True)
    subprocess.run(command, check=True)


def rebuild_counts(path):
    symbols = (BASE / "charset.txt").read_text(encoding="utf-8")
    if len(symbols) != 3755 or len(set(symbols)) != len(symbols):
        raise ValueError("Invalid character set")
    ids = str.maketrans({ord(c): i for i, c in enumerate(symbols, 1)})
    split = re.compile("[^" + re.escape(symbols) + "]+")
    repeated = re.compile(r"(.)\1{4,}")
    with tempfile.TemporaryDirectory(prefix="fg-counts-") as temp:
        work = Path(temp)
        binary = work / ("build_counts.exe" if os.name == "nt" else "build_counts")
        compile_cpp("fg_native_counts.cpp", binary, shared=False)
        corpus = work / "training.u16"
        with gzip.open(path, "rt", encoding="utf-8") as src, corpus.open("wb") as dst:
            for row in src:
                for line in json.loads(row):
                    for token in split.split(line.replace(" ", "")):
                        if 2 <= len(token) <= 96 and (len(token) < 4 or
                            (len(set(token)) > 1 and not repeated.search(token))):
                            dst.write((token.translate(ids) + "\0").encode("utf-16le"))
        if not corpus.stat().st_size:
            raise ValueError("Empty corpus")
        for mode in ["fwd", "rev"]:
            subprocess.run([str(binary), mode], cwd=temp, check=True)
        for file in work.glob("lm_*.rec"):
            file.replace(BASE / file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, help="Optional local .jsonl.gz dataset")
    args = parser.parse_args()
    for part in ("chars", "grid"):
        name = "fg_native_" + part
        compile_cpp(name + ".cpp", BASE / (name + SUFFIX))
    if args.corpus:
        rebuild_counts(args.corpus)
    print("Native build complete.")
