"""Checks that detect_anomalies catches each planted anomaly in data/clients.csv
and stays quiet on ordinary days. See data/generate_data.py for what was planted.
"""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from data_loader import load_data
from detector import detect_anomalies


@pytest.fixture(scope="module")
def alerts():
    df = load_data()
    return detect_anomalies(df)


def rules_for(alerts, client, date):
    return {a["rule"] for a in alerts if a["client"] == client and a["date"] == date}


def test_leads_drop_caught_for_brightsmile(alerts):
    # BrightSmile Dental: leads cut to 25% on 2026-11-24..28 while spend is unchanged.
    assert "leads_drop" in rules_for(alerts, "BrightSmile Dental", "2026-11-25")


def test_spend_spike_caught_for_urbanfit(alerts):
    # UrbanFit Gym: ad spend tripled on 2026-11-20..22 with no extra leads.
    assert "spend_spike" in rules_for(alerts, "UrbanFit Gym", "2026-11-21")


def test_visits_drop_caught_for_sunrise(alerts):
    # Sunrise Bakery: website visits collapse to ~35% on 2026-11-27..30.
    assert "visits_drop" in rules_for(alerts, "Sunrise Bakery", "2026-11-28")


def test_spend_near_zero_caught_for_sunrise(alerts):
    # Sunrise Bakery: campaign accidentally paused, spend = 0 on 2026-11-14.
    assert "spend_near_zero" in rules_for(alerts, "Sunrise Bakery", "2026-11-14")


def test_cpl_spike_caught_for_technest(alerts):
    # TechNest Software: traffic spikes but leads nearly vanish on 2026-11-29..12-02.
    rules = rules_for(alerts, "TechNest Software", "2026-11-30")
    assert "cpl_spike" in rules
    assert "leads_drop" in rules


@pytest.mark.parametrize(
    "client,date",
    [
        ("BrightSmile Dental", "2026-11-18"),
        ("UrbanFit Gym", "2026-11-12"),
        ("Sunrise Bakery", "2026-11-20"),
        ("TechNest Software", "2026-11-15"),
    ],
)
def test_normal_days_not_flagged(alerts, client, date):
    assert rules_for(alerts, client, date) == set()


def test_alert_records_have_expected_fields(alerts):
    assert alerts, "expected at least one alert from the planted anomalies"
    for a in alerts:
        assert set(a.keys()) == {"client", "date", "rule", "actual", "expected", "pct_change"}


def test_no_alerts_without_enough_baseline_history():
    # The first 7 days for any client can't have a trailing baseline yet.
    df = load_data()
    first_client = sorted(df["client"].unique())[0]
    earliest_dates = df[df["client"] == first_client]["date"].sort_values().head(7)
    alerts = detect_anomalies(df)
    for d in earliest_dates:
        date_str = d.strftime("%Y-%m-%d")
        assert rules_for(alerts, first_client, date_str) == set()
