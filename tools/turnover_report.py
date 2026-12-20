"""Check paired coverage before reducing the turnover study to descriptive medians."""

import csv
from collections import defaultdict
from statistics import median

from tools.turnover_study import CASES, OUT, SEEDS


def summarize(market):
    rows = defaultdict(dict)
    for phase in [*range(5), "equal"]:
        with (OUT / f"{market}-{phase}.csv").open() as f:
            for row in csv.DictReader(f):
                case = row["signal"], int(row["n"]), int(row["buffer"]), float(row["band"])
                key = int(row["phase"]), int(row["seed"])
                if key in rows[case] or row["market"] != market:
                    raise ValueError("Unpaired observation")
                rows[case][key] = {
                    k: float(v) for k, v in row.items() if k not in ("market", "signal")
                }
    control = ("equal", 100 if market == "stocks" else 13, 0, 0.2)
    expected = {(i, s) for i in range(5) for s in (0, -1, *SEEDS)}
    if set(rows) != set([*CASES, control]) or any(set(r) != expected for r in rows.values()):
        raise ValueError("Missing comparison")
    for case, group in rows.items():

        def mid(column, seeds):
            return median(group[i, s][column] for i in range(5) for s in seeds)

        stress = [median(group[i, s]["growth"] for s in SEEDS) for i in range(5)]
        yield dict(
            market=market,
            signal=case[0],
            n=case[1],
            buffer=case[2],
            band=case[3],
            base=mid("growth", [0]),
            higher_cost=mid("growth", [-1]),
            stress=mid("growth", SEEDS),
            phase_min=min(stress),
            phase_max=max(stress),
            early_stress=mid("early", SEEDS),
            later_stress=mid("later", SEEDS),
            worst_stress_dd=min(group[i, s]["drawdown"] for i in range(5) for s in SEEDS),
            base_turnover=mid("turnover", [0]),
            wins=sum(group[k]["growth"] > rows[control][k]["growth"] for k in expected if k[1] > 0),
            stale_days=max(r["stale"] for r in group.values()),
            blocked=max(r["blocked"] for r in group.values()),
        )


if __name__ == "__main__":
    rows = [r for m in ("stocks", "etfs") for r in summarize(m)]
    with (OUT / "summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
