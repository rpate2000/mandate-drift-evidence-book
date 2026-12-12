"""Reproducible training-only portfolio exposure book. Python 3.10+, stdlib."""
import argparse
import csv
import gzip
import json
import math
import random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

SEED = 482169
GROUPS = ("Aster", "Bramble", "Cairn", "Dovetail", "Ember", "Fable",
          "Grove", "Harbor", "Indigo", "Juniper", "Kestrel", "Linden")
ACCOUNTS, DAYS, INSTRUMENTS, CASH = 96, 72, 40, 75_000
STATUS = {
    "clear": "Within limit",
    "existing": "Previously over limit",
    "market": "Market drift",
    "activity": "Trading-driven breach",
    "policy": "Policy change",
    "blocked": "Insufficient evidence",
}
START = date(2025, 1, 6)


def session_dates(n=DAYS):
    dates = []
    day = START
    while len(dates) < n:
        if day.weekday() < 5:
            dates.append(day.isoformat())
        day += timedelta(days=1)
    return dates


def rulebook(lead):
    caps = {g: .20 for g in range(len(GROUPS))}
    caps[lead] = .185
    return [
        {"id": "R1", "from": 0, "known": 0, "until": None, "caps": caps},
        {"id": "R2", "from": 25, "known": 21, "until": 56, "caps": caps | {lead: .160}},
        {"id": "R3", "from": 45, "known": 48, "until": 64, "caps": caps | {lead: .137}},
    ]


def active_rule(rules, day, known=None):
    """Latest effective eligible version wins, not latest-loaded future knowledge."""
    asof = day if known is None else known
    return max((r for r in rules if r["from"] <= day and r["known"] <= asof
                and (r["until"] is None or day <= r["until"])),
               key=lambda r: (r["from"], r["known"]))


def weights(seed=SEED):
    r = random.Random(seed + 1)
    maps = [{i % len(GROUPS): 1.} for i in range(34)]
    for fund in range(6):
        groups = [(fund * 2 + x) % len(GROUPS) for x in (0, 1, 3, 6, 9)]
        raw = [2.6, 1.5] + [r.uniform(.6, 1.3) for _ in range(3)]
        maps.append({g: x / sum(raw) for g, x in zip(groups, raw)})
    return maps


def group_exposure(qty, prices, maps, cash):
    group, fund = [0.] * len(GROUPS), [0.] * len(GROUPS)
    nav = cash
    for i, (q, p, look_through) in enumerate(zip(qty, prices, maps, strict=True)):
        value = q * p
        nav += value
        for g, fraction in look_through.items():
            group[g] += value * fraction
            if i >= 34:
                fund[g] += value * fraction
    return [x / nav for x in group], [x / nav for x in fund], nav


def classify(previous, projected, observed, prior_cap, cap, fresh):
    """Set one dominant label using prior-cap and breach-order conventions."""
    if not fresh:
        return "blocked"
    eps = 1e-10
    if observed <= cap + eps:
        return "clear"
    if previous > prior_cap + eps:
        return "existing"
    if cap < prior_cap - eps and observed <= prior_cap + eps and previous > cap + eps:
        return "policy"
    if projected > cap + eps:
        return "market"
    return "activity"


def generate(raw=None):
    r = random.Random(SEED)
    dates = session_dates()
    fund_maps = weights()
    quantities = []
    opening_cash = [float(CASH)] * ACCOUNTS
    leads = []
    rules = []
    for a in range(ACCOUNTS):
        lead = a % len(GROUPS)
        leads.append(lead)
        holdings = [r.randint(110, 300) for _ in range(INSTRUMENTS)]
        for i in range(34):
            if i % len(GROUPS) == lead:
                holdings[i] += r.randint(60, 320)
        holdings[34 + lead // 2] += r.randint(90, 390)
        quantities.append(holdings)
        rules.append(rulebook(lead))
    prices = [r.uniform(60, 100) for _ in range(INSTRUMENTS)]
    total_counts = Counter()
    days = []
    for t, day in enumerate(dates):
        prior_prices = prices[:]
        common = [r.gauss(.00035, .014)
                  + (.059 if g == (t // 5) % len(GROUPS) and t % 5 < 2 else 0)
                  for g in range(len(GROUPS))]
        prices = [round(prior_prices[i] * math.exp(sum(common[g] * w for g, w in m.items())
                         + r.gauss(0, .006)), 4) for i, m in enumerate(fund_maps)]
        # A stale underlying fund composition blocks the whole account if it holds the fund.
        stale = 34 + (t // 4) % 6 if t >= 9 and t % 19 in (9, 10) else None
        counts = Counter()
        flagged = []
        for a in range(ACCOUNTS):
            old = quantities[a][:]
            current = quantities[a]
            oldcash = opening_cash[a]
            lead = leads[a]
            if (a + t * 13) % 73 in (0, 1, 2):
                j = lead
                delta = r.randint(55, 195)
                if t % 4 == 0:
                    delta = -min(current[j], int(delta * .8))
                delta = min(delta, int(oldcash / prices[j]))
                current[j] += delta
                opening_cash[a] -= delta * prices[j]
            before, _, _ = group_exposure(old, prior_prices, fund_maps, oldcash)
            predicted, _, _ = group_exposure(old, prices, fund_maps, oldcash)
            after, fund, nav = group_exposure(current, prices, fund_maps, opening_cash[a])
            historical = active_rule(rules[a], max(0, t - 1))
            live = active_rule(rules[a], t)
            valid = stale is None or current[stale] == 0
            if raw:
                for i in range(INSTRUMENTS):
                    raw.writerow((day, f"M-{a+1:03}", i+1, old[i], current[i], prior_prices[i], prices[i],
                                  round(oldcash, 4), round(opening_cash[a], 4), live["id"], int(i == stale)))
            greatest = max(range(len(GROUPS)), key=lambda g: after[g] - live["caps"][g])
            status = classify(before[greatest], predicted[greatest], after[greatest],
                              historical["caps"][greatest], live["caps"][greatest], valid)
            counts[status] += 1
            # Show a small but varied shelf of cases, selecting largest absolute evidence per reason.
            trace = []
            for g in range(len(GROUPS)):
                trace.append([round(before[g]*100, 6), round(predicted[g]*100, 6),
                              round(after[g]*100, 6), round(fund[g]*100, 6),
                              round(live["caps"][g]*100, 6), round(historical["caps"][g]*100, 6)])
            flagged.append({
                "id": f"M-{a+1:03}", "g": greatest, "status": status, "nav": round(nav),
                "trace": trace, "rule": live["id"], "priorRule": historical["id"],
                "priorCap": historical["caps"][greatest]*100,
                "known": dates[live["known"]], "effective": dates[live["from"]],
                "stale": stale + 1 if not valid else None, "lead": lead,
                "trade": current[lead] - old[lead],
            })
        total_counts.update(counts)
        sample = []
        for status in STATUS:
            cases = sorted((x for x in flagged if x["status"] == status),
                           key=lambda x: (-(x["trace"][x["g"]][2] - x["trace"][x["g"]][4]), x["id"]))
            sample.extend(cases[:3])
        for item in sample:
            if item["status"] == "blocked":
                item["trace"] = None
                item["nav"] = None
                item["trade"] = None
        days.append({"date": day, "counts": dict(counts), "cases": sample})
    return {"seed": SEED, "accounts": ACCOUNTS, "rows": ACCOUNTS * DAYS * INSTRUMENTS,
            "instrumentCount": INSTRUMENTS, "groups": GROUPS, "statuses": STATUS,
            "total": dict(total_counts), "days": days,
            "rules": [{"id": x["id"], "from": dates[x["from"]], "known": dates[x["known"]],
                       "until": dates[x["until"]] if x["until"] is not None else None,
                       "cap": x["caps"][0]*100} for x in rules[0]]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, default=Path("evidence-data.js"))
    p.add_argument("--raw", type=Path, help="Write daily positions to CSV.gz")
    a = p.parse_args()
    if a.raw:
        with gzip.open(a.raw, "wt", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(("date", "account", "instrument", "opening_qty", "closing_qty",
                             "prior_price", "price", "opening_cash", "closing_cash", "rule", "stale"))
            data = generate(writer)
    else:
        data = generate()
    a.data.write_text("window.MANDATE_EVIDENCE=" + json.dumps(data, separators=(",", ":")) + ";\n")
    print(f'{data["rows"]:,} position snapshots; {len(data["days"])} sessions; {data["total"]}')


if __name__ == "__main__":
    main()
