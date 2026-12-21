import csv
import json
import unittest
from collections import defaultdict
from unittest.mock import patch

from algotrading.strategy_config import CATALOG, validate_parameters
from tools import tune_defaults as study


class DefaultsTests(unittest.TestCase):
    def test_defaults_follow_chronological_selection_without_holdout(self):
        records = defaultdict(list)
        with (study.OUT / "runs.csv").open() as f:
            for row in csv.DictReader(f):
                year = int(row["year"])
                if year not in study.TEST:
                    records[row["rule"], int(row["index"]), year].append(
                        dict(
                            year=year,
                            seed=int(row["seed"]),
                            growth=float(row["growth"]),
                            dd=float(row["dd"]),
                        )
                    )

        def read(rule, index, years):
            result = []
            for year in years:
                self.assertNotIn(year, study.TEST)
                rows = records[rule, index, year]
                self.assertCountEqual([r["seed"] for r in rows], study.cases(year))
                result.extend(rows)
            return result

        self.assertEqual(set(CATALOG), set(study.GRID))
        with patch.object(study, "read", read):
            nominees = {rule: study.nominate(rule) for rule in study.GRID}
            validated = study.select(nominees, study.VAL)
            final = study.select(validated, study.CONFIRM)
        self.assertEqual(validated, json.loads((study.OUT / "locked.json").read_text()))
        self.assertEqual(final, json.loads((study.OUT / "final.json").read_text()))
        for rule, index in final.items():
            self.assertEqual(CATALOG[rule][2], study.GRID[rule][index], rule)
            for grid in study.GRID[rule]:
                params = {k: v for k, v in grid.items() if k != "symbols"}
                actual = validate_parameters(rule, params)
                self.assertEqual(params, {k: actual[k] for k in params})

    def test_one_lucky_seed_cannot_pass(self):
        seeds = study.cases(2023)
        base = [dict(growth=0, dd=0.1, seed=s) for s in seeds]
        candidate = [dict(r, growth=0.3 if r["seed"] in seeds[:2] else -0.01) for r in base]
        self.assertFalse(study.passes(candidate, base, seeds[1:]))
