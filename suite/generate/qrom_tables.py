"""Writes a structured QROM table (function "qrom" of verify/arithmetic.py, issue 661) from data pinned in the repo.

The table is FeMoco's one-body integrals h_pq (Reiher et al., arXiv:1605.03590), read from the .npz that
suite/blobs.json pins (FEMOCO_SHA256, array one_body, 54 x 54, in hartree): the 1,485 entries of the lower triangle,
p >= q, row-major, so address p (p + 1) / 2 + q holds h_pq. That is 1,485 words over 11 address bits: a domain
0..1484, short of 2^11, and far from pseudorandom (a dominant diagonal, many near-zero couplings, signs in runs).

Quantization, at w word bits: sign and magnitude. With M the largest |h_pq| of the triangle, the magnitude is
|h_pq| / M * (2^(w - 1) - 1) rounded to the nearest integer, ties to even, in exact rational arithmetic on the
float64 values (fractions.Fraction, so no platform rounding enters), in bits 0..w-2; bit w-1 is 1 when h_pq < 0 and
the magnitude is not 0. A word is then an integer in [0, 2^w).

The .npz is written byte for byte the same on every run: one member, table.npy (int64, little-endian, numpy format
1.0), stored uncompressed with a fixed timestamp, so its SHA-256 is pinned below (TABLES) and
tests/test_arithmetic_qrom.py checks that this script reproduces it. A task would pin that file in suite/blobs.json
and name it by `table_sha256`, or give the words inline as `table` (--json). No task uses it yet: the pilot of issue
471 decides whether one opens.

    python suite/generate/qrom_tables.py OUT_DIR           # OUT_DIR/<sha256>.npz, the default table
    python suite/generate/qrom_tables.py --json            # the words as a JSON list, for an inline table
    python suite/generate/qrom_tables.py --word-bits 12 OUT_DIR
"""

import argparse
import hashlib
import io
import json
import pathlib
import sys
import zipfile
from fractions import Fraction

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
# The FeMoco integrals of the block-encoding track, pinned in suite/blobs.json.
FEMOCO_SHA256 = "6f86e9065822e9199d7b0ee6e15853db3458c11a3f7e23d87dd36c937ced0107"
# The tables this script makes, by name: their word bits and the SHA-256 of the .npz it writes.
TABLES = {
    "femoco-one-body-w16": {"word_bits": 16,
                            "sha256": "14544b09677b068b66c12e6e80ba8ce1b1ccedfe5194b256c7cdb8eba05e3b46"},
}
ZIP_DATE = (1980, 1, 1, 0, 0, 0)


def femoco_one_body():
    """FeMoco's h_pq (54 x 54, float64) from the pinned .npz, fetched into the blob cache if it is not there."""
    sys.path.insert(0, str(ROOT / "verify"))
    import blobs

    return np.array(blobs.load(FEMOCO_SHA256, role="task-data")["one_body"], dtype=np.float64)


def quantize(values, word_bits):
    """Sign-magnitude words of `values` at `word_bits`, as the module docstring states."""
    if word_bits < 2:
        raise ValueError("a sign-magnitude word needs at least 2 bits")
    exact = [Fraction(float(v)) for v in values]
    top = max(abs(v) for v in exact)
    if top == 0:
        raise ValueError("every value is 0")
    full = (1 << (word_bits - 1)) - 1
    words = []
    for v in exact:
        m = round(abs(v) * full / top)  # Fraction.__round__: nearest, ties to even, exact
        words.append(int(m) | ((1 << (word_bits - 1)) if v < 0 and m else 0))
    return words


def one_body_table(word_bits=16, h=None):
    """The words of h_pq, p >= q, row-major (address p (p + 1) / 2 + q)."""
    h = femoco_one_body() if h is None else h
    n = h.shape[0]
    if h.shape != (n, n):
        raise ValueError(f"one_body must be square, not {h.shape}")
    return quantize([h[p, q] for p in range(n) for q in range(p + 1)], word_bits)


def npz_bytes(words):
    """The .npz of the table, one member table.npy, byte for byte the same on every run."""
    arr = io.BytesIO()
    np.lib.format.write_array(arr, np.array(words, dtype="<i8"), version=(1, 0), allow_pickle=False)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        info = zipfile.ZipInfo("table.npy", date_time=ZIP_DATE)
        info.external_attr = 0o644 << 16
        z.writestr(info, arr.getvalue())
    return out.getvalue()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out_dir", nargs="?", help="where to write <sha256>.npz")
    ap.add_argument("--word-bits", type=int, default=TABLES["femoco-one-body-w16"]["word_bits"])
    ap.add_argument("--json", action="store_true", help="print the words as a JSON list instead")
    args = ap.parse_args(argv)
    words = one_body_table(args.word_bits)
    if args.json:
        print(json.dumps(words))
        return 0
    if not args.out_dir:
        ap.error("give OUT_DIR, or --json")
    data = npz_bytes(words)
    sha = hashlib.sha256(data).hexdigest()
    out = pathlib.Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{sha}.npz").write_bytes(data)
    print(f"{out / f'{sha}.npz'}: {len(words)} words of {args.word_bits} bits, {len(data)} bytes, sha256 {sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
