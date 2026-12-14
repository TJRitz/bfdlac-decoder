import struct, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bfdlac

def pack_signed(values_widths):
    """LSB-first pack (value, width) pairs, matching the residual coding."""
    bits = []
    for v, w in values_widths:
        v &= (1 << w) - 1
        bits.extend((v >> i) & 1 for i in range(w))
    out = bytearray((len(bits) + 7) // 8)
    for i, b in enumerate(bits):
        out[i >> 3] |= b << (i & 7)
    return bytes(out)

class TestSubchunk(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(bfdlac.decode_subchunk(4 << 4, b""), [0] * 64)
        self.assertEqual(bfdlac.subchunk_length(4 << 4), 1)

    def test_const(self):
        payload = pack_signed([(123456, 24)])
        self.assertEqual(bfdlac.decode_subchunk(1 << 4, payload), [123456] * 64)

    def test_diff(self):
        # alg 7, width index 0 -> 4-bit residuals
        payload = pack_signed([(1000, 24)] + [(1, 4)] * 63)
        out = bfdlac.decode_subchunk((7 << 4) | 0, payload)
        self.assertEqual(out[:4], [1000, 1001, 1002, 1003])
        self.assertEqual(out[-1], 1063)

    def test_none_raw(self):
        vals = list(range(-32, 32))
        payload = b"".join(v.to_bytes(3, "little", signed=True) for v in vals)
        self.assertEqual(bfdlac.decode_subchunk(0, payload), vals)

    def test_lengths_positive(self):
        for alg in range(16):
            for par in range(16):
                self.assertGreater(bfdlac.subchunk_length((alg << 4) | par), 0)

class TestContainer(unittest.TestCase):
    def test_rejects_non_bfdc(self):
        p = Path(__file__).with_name("tmp_bad.bfdlac")
        p.write_bytes(b"NOPE" + b"\0" * 32)
        try:
            with self.assertRaises(ValueError):
                bfdlac.decode(p)
        finally:
            p.unlink()

if __name__ == "__main__":
    unittest.main()
