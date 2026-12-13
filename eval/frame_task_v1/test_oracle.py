import unittest
from .oracle import oracle, seed, task
from .qualify import variants


class FrameOracle(unittest.TestCase):
    def test_explicit_contracts(self):
        for text, expected in {'': '', '0000': '', '00000000': ';', '0001610000': '61;',
                '00|0161': '61', '0002c3|a9': 'c3a9', '00016100': 'ERR', '0041': 'ERR',
                '0|0': 'ERR', '0001+1': 'ERR', '0002c080': 'ERR', '0003eda080': 'ERR',
                '0003efbfbf': 'efbfbf', '000100': '00'}.items():
            with self.subTest(text=text): self.assertEqual(oracle(text), expected)

    def test_all_single_boundaries_preserve_valid_stream(self):
        wire = bytes.fromhex('00000001610004f09f8c8d0000')
        for cut in range(len(wire) + 1):
            self.assertEqual(oracle(wire[:cut].hex() + '|' + wire[cut:].hex()), ';61;f09f8c8d;')

    def test_all_truncated_nonempty_payloads_reject(self):
        wire = bytes.fromhex('0004f09f8c8d')
        for size in range(1, len(wire)):
            self.assertEqual(oracle(wire[:size].hex()), 'ERR')

    def test_prospective_data_separation_and_determinism(self):
        self.assertEqual(task(), task())
        self.assertEqual(seed()['README.md'], task()['specification'])
        self.assertNotIn('cases', seed())
        self.assertEqual(len({str(v) for v in variants().values()}), len(variants()))


if __name__ == '__main__': unittest.main()
