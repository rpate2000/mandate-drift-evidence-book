"""Model regressions and independent SQLite parity."""
import hashlib
import json
from pathlib import Path
import sqlite3
import unittest
from model import (ACCOUNTS, DAYS, GROUPS, INSTRUMENTS, active_rule,
                   classify, generate, group_exposure, rulebook, weights)

ROOT = Path(__file__).resolve().parent


class MandateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = generate()

    def test_expected_volume(self):
        evidence = self.dataset
        self.assertEqual(evidence["rows"], 276480)
        self.assertEqual(evidence["rows"], ACCOUNTS * DAYS * INSTRUMENTS)
        self.assertEqual(sum(evidence["total"].values()), ACCOUNTS * DAYS)
        self.assertTrue(all(sum(x["counts"].values()) == ACCOUNTS for x in evidence["days"]))

    def test_late_rule_never_looks_ahead(self):
        book = rulebook(4)
        self.assertEqual(active_rule(book, 45)["id"], "R2")
        self.assertEqual(active_rule(book, 47)["id"], "R2")
        self.assertEqual(active_rule(book, 48)["id"], "R3")
        self.assertEqual(active_rule(book, 65)["id"], "R1")
        self.assertEqual(active_rule(book, 45, known=48)["id"], "R3")

    def test_market_and_active_have_distinct_bridges(self):
        self.assertEqual(classify(.13, .16, .17, .15, .15, True), "market")
        self.assertEqual(classify(.13, .14, .17, .15, .15, True), "activity")

    def test_policy_only_case(self):
        self.assertEqual(classify(.14, .141, .142, .16, .137, True), "policy")
        self.assertEqual(classify(.14, .166, .166, .16, .137, True), "market")

    def test_existing_and_at_limit(self):
        self.assertEqual(classify(.16, .17, .18, .15, .15, True), "existing")
        self.assertEqual(classify(.16, .17, .15, .15, .15, True), "clear")

    def test_blocked_takes_priority(self):
        self.assertEqual(classify(.02, .04, .04, .15, .15, False), "blocked")
        blocked = [c for d in self.dataset["days"] for c in d["cases"] if c["status"] == "blocked"]
        self.assertTrue(blocked)
        self.assertTrue(all(c["nav"] is None and c["trace"] is None and c["stale"] >= 35 for c in blocked))

    def test_instrument_decomposition_conserves_value(self):
        self.assertTrue(all(abs(sum(x.values()) - 1) < 1e-12 for x in weights()))
        e, pooled, nav = group_exposure([10] * 40, [20] * 40, weights(), 2000)
        self.assertAlmostEqual(sum(e), 8000 / nav)
        self.assertAlmostEqual(sum(pooled), 1200 / nav)
        self.assertTrue(all(a <= b for a, b in zip(pooled, e)))

    def test_trade_exchanges_cash_without_changing_nav(self):
        lots, prices, look_through = [10] * 40, [20] * 40, weights()
        opening_exposure, _, opening_nav = group_exposure(lots, prices, look_through, 2000)
        lots[0] += 25
        closing_exposure, _, closing_nav = group_exposure(lots, prices, look_through, 1500)
        self.assertEqual(opening_nav, closing_nav)
        self.assertAlmostEqual(closing_exposure[0] - opening_exposure[0], 500 / closing_nav)

    def test_browser_bundle_reproducible(self):
        expected = "window.MANDATE_EVIDENCE=" + json.dumps(self.dataset, separators=(",", ":")) + ";\n"
        self.assertEqual(hashlib.sha256((ROOT / "evidence-data.js").read_bytes()).digest(),
                         hashlib.sha256(expected.encode()).digest())

    def test_sql_parity_and_stale_gate(self):
        sql = (ROOT / "exposure-check.sql").read_text()
        cx = sqlite3.connect(":memory:")
        cx.executescript("""
            CREATE TABLE holdings(instrument PRIMARY KEY, quantity, price, pooled, composition_stale);
            CREATE TABLE composition(instrument, issuer, weight, PRIMARY KEY(instrument, issuer));
            CREATE TABLE cash_snapshot(value); INSERT INTO cash_snapshot VALUES (2000);
        """)
        m = weights()
        cx.executemany("INSERT INTO holdings VALUES (?,10,20,?,0)", [(i, i >= 34) for i in range(40)])
        cx.executemany("INSERT INTO composition VALUES (?,?,?)",
                       [(i, GROUPS[g], w) for i, row in enumerate(m) for g, w in row.items()])
        total, pooled, _ = group_exposure([10] * 40, [20] * 40, m, 2000)
        result = cx.execute(sql).fetchall()
        self.assertEqual(len(result), len(GROUPS))
        for issuer, observed, funds in result:
            idx = GROUPS.index(issuer)
            self.assertAlmostEqual(observed, total[idx])
            self.assertAlmostEqual(funds, pooled[idx])
        cx.execute("UPDATE holdings SET composition_stale=1 WHERE instrument=34")
        self.assertEqual(cx.execute(sql).fetchall(), [])
        cx.execute("UPDATE holdings SET composition_stale=0 WHERE instrument=34")
        cx.execute("DELETE FROM composition WHERE instrument=34")
        self.assertEqual(cx.execute(sql).fetchall(), [])

    def test_known_case_counts(self):
        self.assertEqual(self.dataset["total"], {"clear": 4470, "market": 33, "existing": 1602,
            "blocked": 768, "activity": 22, "policy": 17})


if __name__ == "__main__":
    unittest.main()
