#!/usr/bin/env python3
"""Free BFDLAC decoder: convert BFD .bfdlac audio to WAV.

Clean-room implementation from format analysis of files the user owns.
No BFD code, samples, or proprietary assets are included.
"""
from __future__ import annotations
import argparse, struct, sys, wave
from pathlib import Path

WIDTHS = [4, 8, 12, 16, 2, 6, 10, 14, 1, 3, 5, 7, 9, 11, 13, 15]
WIDTHS_V1 = [4, 8, 12, 16]
ALGORITHMS = ["None", "Const", "Median", "Gradient", "Zero", "Diff2",
              "ValueQuads", "Diff", "ValueOcts", "HDiff2", "Quadratic",
              "ShortenP3", "Diff_16", "Diff2_16", "Diff2_8", "Diff_8"]

def subchunk_length(header: int, bytes_per_sample: int = 3, n: int = 64, ver: int = 2) -> int:
    if ver == 1:
        alg, bits = (header >> 2) & 15, WIDTHS_V1[header & 3]
        seeds = [0,1,1,2,0,2,16,1,8,2,3,3,1,2,2,1][alg]
        resid = [0,0,n,n,0,n-2,n-16,n-1,n-8,n-1,n,n-3,n-1,n-2,n-2,n-1][alg]
        if alg == 0: return 1 + 3 * n
        if alg == 4: return 1
        if alg == 6: return 1 + (384 + 48 * bits + 7) // 8
        if alg == 8: return 1 + (192 + 56 * bits + 7) // 8
        return 1 + (seeds * 32 + resid * bits + 7) // 8
    alg, par = header >> 4, header & 15
    bits = WIDTHS[par]; bps = bytes_per_sample
    if alg == 0: return min(bps, 3) * n + 1
    if alg == 1: return bps + 1
    if alg == 2: return bps + 1 + bits * n // 8
    if alg == 3: return bps * 2 + 1 + bits * n // 8
    if alg == 4: return 1
    if alg == 5: return bps * 2 + 1 + (bits * (n - 2) + 7) // 8
    if alg == 6: return min(bps, 3) * (n // 4) + 1 + (bits * (n * 3 // 4) + 7) // 8
    if alg == 7: return bps + 1 + (bits * (n - 1) + 7) // 8
    if alg == 8: return min(bps, 3) * (n // 8) + 1 + (bits * (n * 7 // 8) + 7) // 8
    if alg == 9: return bps * 2 + 1 + (bits * (n - 1) + 7) // 8
    if alg == 10: return bps * 3 + 1 + bits * n // 8
    if alg == 11: return bps * 3 + 1 + (bits * (n - 3) + 7) // 8
    if alg == 12: return 3 + (bits * (n - 1) + 7) // 8
    if alg == 13: return 5 + (bits * (n - 2) + 7) // 8
    if alg == 14: return 3 + (bits * (n - 2) + 7) // 8
    if alg == 15: return 2 + (bits * (n - 1) + 7) // 8
    raise ValueError(f"unknown algorithm {alg}")

class BitReader:
    """LSB-first signed fixed-width residual reader."""
    def __init__(self, data: bytes): self.data, self.pos = data, 0
    def read(self, n: int) -> int:
        v = 0
        for i in range(n):
            v |= ((self.data[self.pos >> 3] >> (self.pos & 7)) & 1) << i
            self.pos += 1
        return v
    def sread(self, n: int) -> int:
        v = self.read(n)
        return v - (1 << n) if v >> (n - 1) else v

def decode_subchunk(header: int, payload: bytes, depth: int = 24, n: int = 64, ver: int = 2) -> list[int]:
    if ver == 1:
        alg, bits = (header >> 2) & 15, WIDTHS_V1[header & 3]
    else:
        alg, bits = header >> 4, WIDTHS[header & 15]
    bps = depth // 8
    if alg == 4: return [0] * n
    if alg == 0:
        return [int.from_bytes(payload[i*bps:(i+1)*bps], "little", signed=True) for i in range(n)]
    b = BitReader(payload)
    if ver == 1:
        seed = lambda w=None: (b.sread(w) if w else b.sread(32) >> 8)
    else:
        seed = lambda w=depth: b.sread(w)
    if alg == 1: return [seed()] * n
    if alg == 2:
        m = seed(); return [m + b.sread(bits) for _ in range(n)]
    if alg == 3:
        slope, inter = seed(), seed()
        return [slope * i + inter + b.sread(bits) for i in range(n)]
    if alg == 10:
        a, bb, c = seed(), seed(), seed()
        return [(a * i + bb) * i + c + b.sread(bits) for i in range(n)]
    if alg in (6, 8):
        g, out = (4 if alg == 6 else 8), []
        for _ in range(0, n, g):
            first = b.sread(24) if ver == 1 else seed(); out.append(first)
            out.extend(first + b.sread(bits) for _ in range(1, g))
        return out
    if alg in (7, 12, 15):
        x = [seed() if (ver == 1 and alg == 7) else seed({7: depth, 12: 16, 15: 8}[alg])]
        for _ in range(n - 1): x.append(x[-1] + b.sread(bits))
        return x
    if alg in (5, 9, 13, 14):
        w = {5: depth, 9: depth, 13: 16, 14: 8}[alg]
        x = [seed(), seed()] if (ver == 1 and alg in (5, 9)) else [seed(w), seed(w)]
        for _ in range(n - 2):
            r = b.sread(bits)
            p = x[-1] + ((x[-1] - x[-2]) >> 1) if alg == 9 else 2 * x[-1] - x[-2]
            x.append(p + r)
        return x
    if alg == 11:
        x = [seed(), seed(), seed()]
        for _ in range(n - 3): x.append(3*x[-1] - 3*x[-2] + x[-3] + b.sread(bits))
        return x
    raise ValueError(f"unknown algorithm {alg}")

def parse(path: str | Path):
    d = Path(path).read_bytes()
    if d[:4] != b"BFDC": raise ValueError("not a BFDC/BFDLAC file")
    off, fmt, indx, data = 8, None, None, None
    while off + 8 <= len(d):
        tag, size = d[off:off+4], struct.unpack(">I", d[off+4:off+8])[0]
        body = d[off+8:off+8+size]
        if tag == b"fmt ": fmt = struct.unpack(">5I", body[:20]) if size >= 20 else struct.unpack(">4I", body[:16]) + (1,)
        elif tag == b"Indx": indx = struct.unpack(">" + "I" * (size // 4), body)
        elif tag == b"data": data = body; break
        off += 8 + size
    if fmt is None or indx is None or data is None:
        raise ValueError("missing fmt/Indx/data chunk")
    return fmt, indx, data

def decode(path: str | Path):
    """Return (fmt tuple, per-channel sample lists). fmt=(depth,channels,frames,rate,version)."""
    fmt, indx, data = parse(path)
    depth, ch, frames, rate, ver = fmt
    _, nblocks = indx[:2]
    offsets = list(indx[2:]) + [len(data)]
    out: list[list[int]] = [[] for _ in range(ch)]
    for bi in range(nblocks):
        blk, pos = data[offsets[bi]:offsets[bi+1]], 0
        while pos < len(blk):
            nch = blk[pos]; pos += 1
            if nch != ch: raise ValueError(f"block {bi}: channel count {nch} != {ch}")
            for c in range(ch):
                h = blk[pos]; length = subchunk_length(h, depth // 8, ver=ver)
                out[c].extend(decode_subchunk(h, blk[pos+1:pos+length], depth, ver=ver))
                pos += length
        if pos != len(blk): raise ValueError(f"block {bi}: consumed {pos}/{len(blk)} bytes")
    return fmt, [x[:frames] for x in out]

def write_wav(path: str | Path, fmt, channels) -> None:
    depth, ch, frames, rate, _ = fmt
    bps = depth // 8
    with wave.open(str(path), "wb") as w:
        w.setnchannels(ch); w.setsampwidth(bps); w.setframerate(rate)
        buf = bytearray()
        for i in range(frames):
            for c in range(ch):
                v = max(-(1 << (depth - 1)), min((1 << (depth - 1)) - 1, int(channels[c][i])))
                buf += v.to_bytes(bps, "little", signed=True)
        w.writeframes(bytes(buf))

def convert(src: Path, dst: Path, force: bool = False) -> str:
    if dst.exists() and not force: return f"skip (exists): {dst}"
    fmt, channels = decode(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    write_wav(dst, fmt, channels)
    depth, ch, frames, rate, ver = fmt
    return f"{src} -> {dst} ({ch}ch {depth}-bit {rate}Hz {frames} frames v{ver})"

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Decode BFDLAC (.bfdlac) audio to WAV — free, no player needed.")
    ap.add_argument("input", help="a .bfdlac file or a folder (recursive)")
    ap.add_argument("-o", "--output", help="output .wav file, or output folder for folder input")
    ap.add_argument("--info", action="store_true", help="print format info only, do not decode")
    ap.add_argument("--force", action="store_true", help="overwrite existing outputs")
    a = ap.parse_args(argv)
    src = Path(a.input)
    files = sorted(src.rglob("*.bfdlac")) if src.is_dir() else [src]
    if not files: print("no .bfdlac files found", file=sys.stderr); return 1
    errors = 0
    for f in files:
        try:
            if a.info:
                fmt, _, _ = parse(f)
                print(f"{f}: depth={fmt[0]} channels={fmt[1]} frames={fmt[2]} rate={fmt[3]} version={fmt[4]}")
                continue
            if src.is_dir():
                base = Path(a.output) if a.output else src
                dst = base / f.relative_to(src).with_suffix(".wav")
            else:
                dst = Path(a.output) if a.output else f.with_suffix(".wav")
            print(convert(f, dst, a.force))
        except Exception as e:
            errors += 1; print(f"ERROR {f}: {e}", file=sys.stderr)
    return 1 if errors else 0

if __name__ == "__main__":
    raise SystemExit(main())
