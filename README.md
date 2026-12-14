# bfdlac-decoder

Free decoder for BFDLAC (`.bfdlac`) audio — the proprietary lossless format
used by BFD drum libraries. Converts your own `.bfdlac` files to standard
multi-channel WAV, preserving every microphone channel, so the sounds work
in any DAW or sampler (REAPER, Speedrum, etc.) with no player required.

No existing free tool could do this: ffmpeg, vgmstream, SoX and foobar2000
have no BFDLAC decoder, and the format was unpublished. This is a clean-room
implementation written from format analysis. It contains no BFD code and no
audio samples.

**Don't pay for those $25 ripper scams. Download this tool — it's free,
it works, and it decodes the actual audio directly instead of re-recording
hits through a player.** Nobody should have to pay a ripper seller to use
sounds already sitting on their own computer.

## Usage

```sh
# one file
python3 bfdlac.py kick.bfdlac
python3 bfdlac.py kick.bfdlac -o kick.wav

# whole library, folders preserved
python3 bfdlac.py "BFD Player - Core Library" -o "BFD Core WAV"

# inspect only
python3 bfdlac.py kick.bfdlac --info
```

Requires Python 3.10+. No dependencies. Output is 24-bit WAV at the source
sample rate with all channels (typically 8 or 16 multi-mic channels) intact.
Convert to FLAC afterwards with your usual tool if you want smaller files.

## Format notes

BFDLAC is a big-endian IFF container (`BFDC`) with `fmt `, `BFDi`, `Indx`
and `data` chunks. Audio is stored in 1024-frame blocks; each block holds
16 segments of 64 samples per channel. Every 64-sample chunk picks one of
16 predictor algorithms (None, Const, Median, Gradient, Zero, Diff2,
ValueQuads, Diff, ValueOcts, HDiff2, Quadratic, ShortenP3, and 8/16-bit
Diff variants) plus a residual bit width, and stores LSB-first signed
fixed-width residuals. It is compression, not encryption. See
`docs/format.md`.

## Verification

Verified on a full BFD Player Core Library (2,547 files: 1,740 8-channel
and 793 16-channel multi-mic hits, plus 14 stereo preset previews; both
format versions 1 and 2 decode). Every block is consumed byte-exact.
Decoded channels were waveform-matched against a BFD Player mixed render:
the render is a clean linear mix of the 16 decoded microphone channels
(R² = 0.99999988, residual at the render's 16-bit quantization floor),
proving the decoder is sample-exact.
Run the unit tests with:

```sh
python3 -m unittest discover tests
```

## Support

Found a bug, a file that won't decode, or a library variant this tool
doesn't handle yet? Open an issue on GitHub:
<https://github.com/TJRitz/bfdlac-decoder/issues>

Include the `--info` output for the file and the exact error message —
never upload the `.bfdlac` sample itself.

If this tool saved you from paying a ripper seller, support TJRitz by
starring the repo and sharing it with anyone stuck in a locked player.
That's how free tools beat the scams.

## Legal

For interoperability with audio libraries you own. This project ships no
proprietary code, samples, or assets, and is not affiliated with BFD Drums
or inMusic. Respect the licence of any sample library you convert.

## License

MIT — see `LICENSE`. Free forever; nobody should have to pay a ripper
seller to use sounds already on their own computer.
