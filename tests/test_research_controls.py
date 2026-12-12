import unittest
from collections import defaultdict
from datetime import date, timedelta
from types import SimpleNamespace

from test_backtest import _bar

from algotrading.backtest import Order

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "research extra required")
class ResearchControls(unittest.TestCase):
    def test_allocation_solver(self):
        from tools.etf_study import equal_risk, weights

        cov = np.array([[1, 0.3], [0.3, 4]])
        w = equal_risk(cov)
        self.assertAlmostEqual((w * (cov @ w))[0], (w * (cov @ w))[1], places=6)
        self.assertAlmostEqual(w.sum(), 1)
        self.assertAlmostEqual(w[0], 2 / 3, places=6)
        prices = np.array([[i + 1, 300 - i] for i in range(253)])
        np.testing.assert_allclose(weights(prices, "trend", 63), [0.5, 0])

    def test_rank_ties_and_shuffling_preserve_dates(self):
        from tools.rank_study import arrays, ranks

        np.testing.assert_allclose(ranks([9, 9, 1]), [0.5, 0.5, -1])
        x = np.ones((10, 9))
        blocks = [("2021-01-05", [], x, np.arange(10)), ("2021-01-06", [], x, np.arange(10, 20))]
        _, permutation = arrays(blocks, 7)
        np.testing.assert_array_equal(permutation, arrays(blocks, 7)[1])
        self.assertFalse(np.array_equal(permutation, np.arange(20)))
        np.testing.assert_array_equal(np.sort(permutation[:10]), np.arange(10))

    def test_selection_excludes_audit_and_enumerates_complements(self):
        from tools.grid_study import select
        from tools.selection_risk import complementary

        with self.assertRaisesRegex(ValueError, "2007-2019"):
            select({y: [] for y in range(2007, 2021)})
        q = complementary(np.tile([1, 2, 3], (6, 1)))
        self.assertEqual(q["splits"], 20)
        self.assertEqual(q["fraction_below_median"], 0)

    def test_order_limit_and_expiry(self):
        from tools.order_study import execute, preallocate, ticket

        day = date(2024, 1, 1)
        bars = [_bar("AAPL", day + timedelta(days=i), 100) for i in range(20)]
        t = ticket(Order("AAPL", "buy", 70), bars, 2, 0.02)
        self.assertEqual(t.capacity, 1)
        self.assertEqual(preallocate([t], 10000, 2)[0].shares, 1)
        self.assertEqual(preallocate([t], 103, 2)[0].shares, 0)
        broker = SimpleNamespace(
            parameters={"commission": 2, "slippage_bps": 25},
            ledger=SimpleNamespace(cash=10000),
            market=SimpleNamespace(get_bars=lambda *a: [_bar("AAPL", day, 105)]),
        )
        counts = defaultdict(int)
        pending = execute([t], broker, 1, day, 7, counts)
        self.assertEqual(len(pending), 1)
        self.assertFalse(execute(pending, broker, 2, day, 7, counts))
        self.assertEqual(counts["expired"], 1)
        self.assertEqual(counts["collar"], 2)
