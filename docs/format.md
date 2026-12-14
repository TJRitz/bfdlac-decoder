# BFDLAC block / segment / channel-chunk grammar (from samples, 2026-12-14)

Samples analysed (in `samples/`):

| file | source | fmt | ver |
|---|---|---|---|
| `pedal001.bfdlac` | Zildjian K Light Hihat 15/Pedal/master001 | 24-bit, 8ch, 20731 fr, 44100 | 2 |
| `snare16_rimclick007.bfdlac` | Ludwig Black Beauty Snare/Rim Click/master007 | 24-bit, 16ch, 37217 fr, 44100 | 2 |
| `preset_purity.bfdlac` | Presets/Purity.bfdlac | 24-bit, 2ch, 243480 fr, 44100 | 1 (no ver field) |

Library header scan (329 of 2547 files): all 24-bit/44100; channels 8 (227), 16 (100), 2 (2, both Presets).
Audio files are v2; the 2ch presets are v1.

**Verification:** a parser implementing exactly the grammar below consumes
every block byte-exactly in all three files (21 + 37 + 238 = 296 blocks,
~19.5k channel chunks), including the leading channel-count byte of every
segment. Algorithm-id names and the width-code permutation are from
format analysis; everything structural below was derived
from the samples first and then matched that table.

## Container

RIFF-like, all header integers big-endian:

```
'BFDC' u32BE fileSize-8
chunk* : tag[4] u32BE size payload[size]        (no pad byte seen; sizes even)
  'fmt ' 20 (v2) | 16 (v1): u32BE bitDepth, channels, frames, sampleRate [, version=2]
  'BFDi' 36: ASCII 'BFDP0-' + 29*'X' + NUL   (identical in all 3 samples; ID placeholder)
  'Indx' 8 + 4*nBlocks: u32BE blockFrames=1024, u32BE nBlocks,
         then nBlocks u32BE offsets into the 'data' payload (first is 0)
  'data' : concatenated blocks; block i = data[off[i] : off[i+1]] (last: to data end)
```

`nBlocks = ceil(frames/1024)`; last block has `frames - 1024*(nBlocks-1)` frames.

## Block → segment → channel chunk

```
block   = segment * ceil(blockFrames/64)        ; 16 segments per full 1024-frame block
segment = u8 nChannels, channelChunk * nChannels ; channel order, 64 frames each
```

- The segment's leading byte is literally the channel count (`08`/`10`/`02`
  in the samples) — this is the `08` at every pedal block head.
- There are **no length fields anywhere** below Indx. A chunk's byte length
  is fully determined by its header byte (+ bit depth); the decoder advances
  by computing it. Each chunk is byte-aligned (bitstream zero-padded at end).
- The final segment of a file is encoded as a full 64 samples even when
  fewer frames remain (snare last segment: 33 real frames, chunk sizes are
  the 64-sample sizes; same for preset's 24-frame tail). Decoder must decode
  64 and discard the excess.
- Silent channels cost 1 byte (Zero header `0x41` in v2). Quiet tails are
  mostly `41` runs: e.g. snare blk35 segment =
  `10 41 41 41 <one Median chunk> 41*12` (3 silent + 1 active + 12 silent = 16).

## Channel chunk header byte

```
v2/v3: header = (algId << 4) | param          ; 4/4 bits
v1:    header = (blockSizeCode << 6) | (algId << 2) | param   ; 2/4/2 bits
       blockSizeCode 2 = 64 samples in every observed v1 chunk
       (codes per alg-slots: 0→16, 1→32, 2→64, 3→128; v2+ fixed 64)
```

`param` is a residual-width code, permuted (not monotonic). v2+:

| bits | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| param | 8 | 4 | 9 | 0 | 10 | 5 | 11 | 1 | 12 | 6 | 13 | 2 | 14 | 7 | 15 | 3 |

v1 param 0–3 = widths 4/8/12/16 bits only. None/Const/Zero always param=1
(headers `0x01`/`0x11`/`0x41` in v2; `0x81` for None in v1).

Residuals are fixed-width signed two's-complement, exactly `bits` bits each,
LSB-first bit order within bytes, no Rice/Golomb/zigzag. (Empirically:
Median-chunk residuals decoded LSB-first/two's-complement give mean|r|≈1.9,
mean|Δr|≈2.2 vs ≈3.0/4.0 for MSB-first; samples = seed + residual lands
within ~1.4 LSB of the next segment's seed, vs ~30 for a diff predictor.)

## Algorithm IDs and chunk layout

`N` = 64 (always, incl. padded tail). Seed size = bitDepth/8 bytes in v2
(3 for 24-bit, signed LE, first in the chunk bitstream); in v1 seeds are
32-bit LE with the sample `<<8`. Chunk length =
`1 + ceil((seedBits + residualCount*bits)/8)` unless noted.

| id | name | seeds | residuals | chunk bytes (24-bit, N=64) |
|---|---|---|---|---|
| 0 | None | — | raw samples | `1 + 3N` = 193 |
| 1 | Const | 1 (value) | 0 | 4 |
| 2 | Median | 1 (median) | N, `x[i]-median` | `4 + 8*bits` |
| 3 | Gradient | 2 (slope, intercept) | N | `7 + 8*bits` |
| 4 | Zero | — | 0 | 1 |
| 5 | Diff2 | 2 (x0,x1) | N-2, `x[i]-2x[i-1]+x[i-2]` | `1+ceil((48+62*bits)/8)` |
| 6 | ValueQuads | 16 group-firsts | N-16, `x-groupFirst` | `1+ceil((384+48*bits)/8)` |
| 7 | Diff | 1 (x0) | N-1, `x[i]-x[i-1]` | `1+ceil((24+63*bits)/8)` |
| 8 | ValueOcts | 8 group-firsts | N-8, `x-groupFirst` | `25 + 7*bits` |
| 9 | HDiff2 | 2 (x0,x1) | **N-1** (see note) | `1+ceil((48+63*bits)/8)` |
| 10 | Quadratic | 3 (a,b,c) | N | `10 + 8*bits` |
| 11 | ShortenP3 | 3 (x0,x1,x2) | N-3 | `1+ceil((72+61*bits)/8)` |
| 12 | Diff_16 | 1×16-bit | N-1 | v3+ only |
| 13 | Diff2_16 | 2×16-bit | N-2 | |
| 14 | Diff2_8 | 2×8-bit | N-2 | |
| 15 | Diff_8 | 1×8-bit | N-1 | v3+ only |

Note HDiff2: residual count is empirically N-1, not N-2 — with N-2 every
block containing an HDiff2 chunk (e.g. pedal blk10 seg13, header `9c`)
misparses by exactly the missing bytes; N-1 parses all 296 blocks exact.
(Predictor for the extra residual is a decode detail; size is settled.)
Gradient/Quadratic/ValueQuads/ValueOcts/ShortenP3/Diff_16/Diff2_16/
Diff2_8/Diff_8 layouts are from `alg-slots.md` only — not observed in samples.

## What the encoder actually emits (observed)

Channel-chunk counts by algorithm:

| | None | Const | Median | Zero | Diff2 | Diff | HDiff2 |
|---|---|---|---|---|---|---|---|
| pedal (8ch v2) | – | – | 617 | 470 | 16 | 1427 | 62 |
| snare (16ch v2) | – | 4 | 2542 | 2904 | 568 | 3130 | 164 |
| preset (2ch v1) | 4173 | – | 169 | – | 438 | 2830 | – |

- v2 audio: only Median / Zero / Diff2 / Diff / HDiff2 (+ rare Const).
  Loud segments are mostly Diff at 8–14 bits (`71`,`7c`,`76`,`7d`…:
  param 1=8b, 12=9b, 6=10b, 13=11b, 2=12b, 14=13b) and Median at 5–9 bits
  (`2a`,`25`,`2b`,`21`,`2c`); decay walks Median widths down
  6→5→4→3→2→1 bits (`25`,`2a`,`20`,`29`,`24`,`28`) then Zero (`41`).
  Per-channel chunk sizes in quiet tails are exact: Median 1–6 bits =
  12/20/28/36/44/52 bytes.
- Example loud segment, pedal blk10 seg0 (503 B):
  `08 |41|71|71|7c|7c|71|71|76|` chunk sizes 1,67,67,75,75,67,67,83.
  First bytes `08 41 71 a8 fe ff…` = 8ch, ch0 Zero, ch1 Diff/8-bit,
  seed s24LE = -344.
- Example quiet segment, pedal blk19 seg15 (39 B):
  `08 41 |24 …|28 …| 41 41 41 41 41` = ch0 Zero, ch1 Median/2-bit (20 B,
  seed +4), ch2 Median/1-bit (12 B), ch3–7 Zero.
- v1 preset: None (`81`, 193 B/chunk, raw s24LE samples) dominates loud
  parts — block size exactly 6192 = 16 seg × (1 + 2×193); quiet parts use
  Median/4-bit (`88`, 37 B), Diff 4/8/12/16-bit (`9c`–`9f`, 37/68/100/131 B),
  Diff2 12/16-bit (`96`/`97`). v1 seeds are s32LE `sample<<8`
  (e.g. `88 00 fe ff ff` = Median, seed -2).

## Decoder recipe (grammar level)

1. Parse container; read fmt (depth, channels, frames, version; absent = v1).
2. For each Indx block: `ceil(blockFrames/64)` segments (16, fewer in last block).
3. Per segment: read u8 (assert = channels), then per channel read header
   byte, split alg/param per version, look up bits, decode seeds + residuals
   per table, byte-align to chunk end (computed length above).
4. Emit 64 frames/segment; truncate file output to fmt frames.
