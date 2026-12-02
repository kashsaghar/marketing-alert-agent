"""Rule-based anomaly detector for marketing metrics.

For each client/day, compares that day's spend, leads, visits and cost
per lead against a trailing baseline (median of the prior 7-14 days,
not including the current day) and flags days that look off against a
small set of rules. A single day can trigger more than one rule.
"""
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

BASELINE_WINDOW = 14
MIN_BASELINE_DAYS = 7

SPEND_SPIKE_PCT = 0.50            # spend > +50% vs baseline
LEADS_DROP_PCT = -0.40            # leads < -40% vs baseline
VISITS_DROP_PCT = -0.40           # visits < -40% vs baseline
CPL_SPIKE_PCT = 0.60              # cost per lead > +60% vs baseline
SPEND_STABLE_BAND = 0.15          # "spend within 15% of baseline" for the leads rule
SPEND_NEAR_ZERO_FRACTION = 0.10   # spend below 10% of baseline counts as "near zero"


@dataclass
class Alert:
    client: str
    date: str
    rule: str
    actual: float
    expected: float
    pct_change: float

    def to_dict(self) -> dict:
        # numpy scalars (e.g. int64 from leads/visits columns) aren't JSON-native;
        # left alone, json.dump silently stringifies them via default=str, which
        # mixes str and float within the same "actual" field across alert rows
        # and breaks the dashboard's Arrow conversion. Cast to plain Python types.
        d = asdict(self)
        for field in ("actual", "expected", "pct_change"):
            if isinstance(d[field], np.integer):
                d[field] = int(d[field])
            elif isinstance(d[field], np.floating):
                d[field] = float(d[field])
        return d


def _trailing_baseline(series: pd.Series) -> pd.Series:
    """Median of the prior 7-14 days, excluding the current day."""
    return series.shift(1).rolling(window=BASELINE_WINDOW, min_periods=MIN_BASELINE_DAYS).median()


def _pct_change(actual: float, expected: float) -> float:
    if expected == 0:
        return float("inf") if actual != 0 else 0.0
    return (actual - expected) / expected


def detect_anomalies(df: pd.DataFrame) -> list[dict]:
    """Runs the rule set over every client/day and returns a list of alert dicts."""
    alerts: list[dict] = []

    df = df.sort_values(["client", "date"]).copy()
    df["cost_per_lead"] = df["ad_spend"] / df["leads"].replace(0, pd.NA)

    for client, g in df.groupby("client"):
        g = g.sort_values("date").reset_index(drop=True)
        spend_baseline = _trailing_baseline(g["ad_spend"])
        leads_baseline = _trailing_baseline(g["leads"])
        visits_baseline = _trailing_baseline(g["website_visits"])
        cpl_baseline = _trailing_baseline(g["cost_per_lead"])

        for i in range(len(g)):
            b_spend, b_leads, b_visits, b_cpl = (
                spend_baseline[i],
                leads_baseline[i],
                visits_baseline[i],
                cpl_baseline[i],
            )
            if pd.isna(b_spend) or pd.isna(b_leads) or pd.isna(b_visits):
                continue  # not enough trailing history yet

            date_str = g.loc[i, "date"].strftime("%Y-%m-%d")
            spend, leads, visits = g.loc[i, "ad_spend"], g.loc[i, "leads"], g.loc[i, "website_visits"]
            cpl = g.loc[i, "cost_per_lead"]

            spend_pct = _pct_change(spend, b_spend)
            leads_pct = _pct_change(leads, b_leads)
            visits_pct = _pct_change(visits, b_visits)

            # spend near zero and spend spike are mutually exclusive outcomes of the same metric
            if b_spend > 0 and spend < SPEND_NEAR_ZERO_FRACTION * b_spend:
                alerts.append(
                    Alert(client, date_str, "spend_near_zero", spend, round(b_spend, 2), round(spend_pct, 3)).to_dict()
                )
            elif spend_pct > SPEND_SPIKE_PCT:
                alerts.append(
                    Alert(client, date_str, "spend_spike", spend, round(b_spend, 2), round(spend_pct, 3)).to_dict()
                )

            if leads_pct < LEADS_DROP_PCT and abs(spend_pct) <= SPEND_STABLE_BAND:
                alerts.append(
                    Alert(client, date_str, "leads_drop", leads, round(b_leads, 2), round(leads_pct, 3)).to_dict()
                )

            if visits_pct < VISITS_DROP_PCT:
                alerts.append(
                    Alert(client, date_str, "visits_drop", visits, round(b_visits, 2), round(visits_pct, 3)).to_dict()
                )

            if pd.notna(b_cpl) and b_cpl > 0 and pd.notna(cpl):
                cpl_pct = _pct_change(cpl, b_cpl)
                if cpl_pct > CPL_SPIKE_PCT:
                    alerts.append(
                        Alert(client, date_str, "cpl_spike", round(cpl, 2), round(b_cpl, 2), round(cpl_pct, 3)).to_dict()
                    )

    return alerts


if __name__ == "__main__":
    from data_loader import load_data

    found = detect_anomalies(load_data())
    for a in found:
        print(a)
    print(f"\n{len(found)} alerts")
