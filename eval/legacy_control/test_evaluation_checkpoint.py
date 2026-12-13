import unittest
from evaluation_checkpoint import Checkpoint


class CheckpointTests(unittest.TestCase):
    def test_disabled_invalid_wrong_and_one_shot_capability(self):
        published = []
        make = lambda nonce: Checkpoint(nonce, published.append, lambda client: True, lambda: False, 10)
        for invalid in ('x', '', 2, 'G' * 64):
            with self.assertRaises(ValueError):
                make(invalid)
        checkpoint = make('a' * 64)
        for argv in (['node'], ['__hrns_eval_checkpoint__', 'b' * 64],
                     ['__hrns_eval_checkpoint__', '日' * 64],
                     ['__hrns_eval_checkpoint__', 'a' * 64, 'extra']):
            self.assertIsNone(checkpoint(None, {'argv': argv}))
        self.assertEqual(published, [])
        request = {'argv': ['__hrns_eval_checkpoint__', 'a' * 64]}
        self.assertIsNone(make(None)(None, request))
        for _ in range(2):
            self.assertTrue(checkpoint(None, request)['cleanup_confirmed'])
        self.assertEqual(published, [{'reached': True, 'released': False},
                                     {'reached': True, 'released': True}])

    def test_stop_releases_receipt_and_publication_failure_propagates(self):
        published = []
        checkpoint = Checkpoint('a' * 64, published.append, lambda client: False, lambda: True, 10)
        checkpoint(None, {'argv': ['__hrns_eval_checkpoint__', 'a' * 64]})
        self.assertTrue(published[-1]['released'])
        def fail(value):
            raise OSError('publication failed')
        with self.assertRaises(OSError):
            Checkpoint('a' * 64, fail, lambda c: True, lambda: False, 10)(
                None, {'argv': ['__hrns_eval_checkpoint__', 'a' * 64]})


if __name__ == '__main__':
    unittest.main()
