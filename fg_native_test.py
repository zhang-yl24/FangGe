"""Local native smoke test. All rendered lines are synthetic.

Run python fg_native_test.py --pitch 16 for MiSans or --pitch 19 for OPPO.
The matcher receives image pixels only. This is not a real-device accuracy test.
"""
import argparse
import json
import time

import numpy as np
import fg_native as engine


def fixture(phrase, pitch):
    profile = engine.DEVICES[pitch]
    indices = [engine.V2.index(ch) for ch in phrase]
    positions = np.floor(
        pitch + 5 + np.arange(len(phrase)) * profile.pitch + profile.phase + 1e-6
    ).astype(int)
    plain = engine.replay(profile, (positions, pitch + profile.n + 8), indices)
    source = engine.img_compress(plain, 92)
    blocks = engine.square(pitch, 3, 5, source[::pitch, ::pitch])
    return engine.img_compress(blocks, 85)


def test(pitch):
    line = '周末一起吃饭' if pitch == 16 else '今天去爬山吗'
    sample = fixture(line, pitch)
    started = time.perf_counter()
    result = engine.infer(sample)
    elapsed = time.perf_counter() - started
    print(json.dumps(result, ensure_ascii=False), flush=True)
    if result["text"] != line or result.get("quality") != "exact":
        raise AssertionError("Control did not replay. Check the font version and model files.")
    print(f"{pitch} px matched in {elapsed:.1f} s", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--pitch", type=int, choices=[16, 19])
    args = cli.parse_args()
    flat = engine.infer(np.zeros((100, 400, 3), dtype=np.uint8))
    assert not any(flat[k] for k in ("text", "partial", "guess"))
    for p in ([args.pitch] if args.pitch else [16, 19]):
        test(p)
