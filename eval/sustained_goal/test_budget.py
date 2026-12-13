from pathlib import Path
import tempfile
import unittest

from budget import Budget, Refused


class Admission(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'wallet.sqlite'
        # Synthetic prices, NOT a current provider price quote.
        self.prices = dict(input=1000000, cache_write=2000000, cached=100000, output=4000000)
        self.campaign = dict(tokens=300, micro_usd=1000, requests=4)
        self.per_run = dict(tokens=200, micro_usd=800, requests=3)
        self.wallet = self.open()
        self.addCleanup(self.wallet.close)

    def open(self):
        return Budget(self.path, self.prices, self.campaign, self.per_run)

    def test_preflight_is_read_only_and_checks_global_and_per_run_caps(self):
        before=self.wallet.totals()
        self.assertTrue(self.wallet.can_reserve('a',100,50))
        self.assertEqual(self.wallet.totals(),before)
        self.wallet.reserve('first','a',100,50)
        self.assertFalse(self.wallet.can_reserve('a',100,50))
        self.assertTrue(self.wallet.can_reserve('b',100,50))
        self.wallet.reserve('second','b',100,50)
        self.assertFalse(self.wallet.can_reserve('new-run',1,0))
        with self.assertRaises(ValueError):self.wallet.can_reserve('a',True,0)
    def test_unknown_usage_blocks_advisory_preflight_without_releasing_reservation(self):
        self.wallet.reserve('first','a',100,50)
        with self.assertRaises(Refused):self.wallet.settle('first',None)
        self.assertFalse(self.wallet.can_reserve('different-task',1,0))
        self.assertEqual(self.wallet.totals()['tokens'],150)

    def test_parallel_handles_share_campaign_and_reserve_output_cost(self):
        other = self.open()
        self.addCleanup(other.close)
        self.wallet.reserve('r1', 'a', 100, 50)
        self.assertEqual(other.totals(), dict(tokens=150, micro_usd=400, requests=1))
        other.reserve('r2', 'b', 100, 50)
        with self.assertRaises(Refused):
            self.wallet.reserve('r3', 'c', 1, 0)

    def test_money_and_request_caps_are_independent(self):
        tight = Budget(Path(self.temp.name)/'tight.sqlite', self.prices,
                       dict(self.campaign, micro_usd=1), self.per_run)
        self.addCleanup(tight.close)
        with self.assertRaises(Refused):
            tight.reserve('money', 'a', 1, 0)
        for index in range(3):
            self.wallet.reserve(str(index), 'a', 0, 0)
        with self.assertRaises(Refused):
            self.wallet.reserve('request-limit', 'a', 0, 0)

    def test_concurrent_admission_cannot_oversubscribe(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        barrier = Barrier(4)
        def admit(index):
            wallet = self.open()
            try:
                barrier.wait(timeout=10)
                try:
                    wallet.reserve(str(index), str(index), 100, 0)
                    return True
                except Refused:
                    return False
            finally:
                wallet.close()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(admit, range(4)))
        self.assertEqual(sum(results), 3)
        self.assertEqual(self.wallet.totals()['tokens'], 300)

    def test_settlement_releases_only_measured_unused_reservation(self):
        self.wallet.reserve('r1', 'a', 100, 50)
        usage = dict(input=10, cache_write=0, cached=10, output=10)
        self.wallet.settle('r1', usage)
        self.wallet.settle('r1', usage)  # idempotent accounting
        self.assertEqual(self.wallet.totals(), dict(tokens=30, micro_usd=51, requests=1))

    def test_missing_usage_retains_reservation_and_halts_new_calls(self):
        self.wallet.reserve('r1', 'a', 100, 50)
        with self.assertRaises(Refused):
            self.wallet.settle('r1', None)
        other = self.open()
        self.addCleanup(other.close)
        self.assertEqual(other.totals()['tokens'], 150)
        with self.assertRaises(Refused):
            other.reserve('r2', 'b', 1, 1)

    def test_overrun_is_recorded_instead_of_clamped_to_cap(self):
        self.wallet.reserve('r1', 'a', 1, 1)
        with self.assertRaises(Refused):
            self.wallet.settle('r1', dict(input=100, cache_write=0, cached=0, output=100))
        self.assertEqual(self.wallet.totals()['tokens'], 200)
        with self.assertRaises(Refused):
            self.wallet.reserve('r2', 'b', 1, 1)

    def test_frozen_caps_and_per_run_limit_survive_reopen(self):
        self.wallet.reserve('r1', 'a', 100, 50)
        with self.assertRaises(Refused):
            self.wallet.reserve('r2', 'a', 50, 1)
        with self.assertRaises(Refused):
            Budget(self.path, self.prices, self.campaign, dict(self.per_run, tokens=201))

    def test_lifetime_prices_reserve_highest_input_rate_and_settle_disjoint_usage(self):
        prices = dict(input=100000,cache_write=125000,cache_write_12h=250000,cached=10000,output=500000)
        cap = dict(tokens=20000,micro_usd=100000,requests=2)
        wallet = Budget(Path(self.temp.name)/'lifetimes.sqlite',prices,cap,cap)
        self.addCleanup(wallet.close)
        wallet.reserve('r','a',12000,50)
        self.assertEqual(wallet.totals()['micro_usd'],3025)
        wallet.settle('r',dict(input=1000,cached=4000,cache_write=3000,cache_write_12h=4000,output=50))
        self.assertEqual(wallet.totals(),dict(tokens=12050,micro_usd=1540,requests=1))

    def test_conflicting_usage_halts_without_overwriting_first_result(self):
        self.wallet.reserve('r1', 'a', 10, 10)
        self.wallet.settle('r1', dict(input=1, cache_write=0, cached=0, output=1))
        with self.assertRaises(Refused):
            self.wallet.settle('r1', dict(input=2, cache_write=0, cached=0, output=1))
        self.assertEqual(self.wallet.totals()['tokens'], 2)


if __name__ == '__main__':
    unittest.main()
