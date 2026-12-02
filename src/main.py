"""Runs the full marketing-alert pipeline: load data -> detect anomalies ->
explain them with Gemini -> post new ones to Slack -> save everything to alerts.json.

Flags:
  --dry-run       Don't post to Slack (alerts are still detected, explained and saved).
  --latest-only   Only consider alerts on the most recent date in the data.

Re-running is safe: alerts already saved in alerts.json keep their existing
explanation (no repeat Gemini calls) and are skipped by Slack (no repeat posts).
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))

from data_loader import load_data
from detector import detect_anomalies
from explainer import explain_alert
from slack_notifier import alert_key, notify_new_alerts

ALERTS_PATH = Path(__file__).resolve().parent.parent / "alerts.json"


def load_existing_alerts() -> list[dict]:
    if not ALERTS_PATH.exists():
        return []
    with open(ALERTS_PATH) as f:
        return json.load(f)


def save_alerts(alerts: list[dict]) -> None:
    with open(ALERTS_PATH, "w") as f:
        json.dump(alerts, f, indent=2, default=str)


def run(dry_run: bool = False, latest_only: bool = False) -> list[dict]:
    df = load_data()
    detected = detect_anomalies(df)

    if latest_only:
        latest_date = df["date"].max().strftime("%Y-%m-%d")
        detected = [a for a in detected if a["date"] == latest_date]

    existing = load_existing_alerts()
    existing_by_key = {alert_key(a): a for a in existing}

    # Reuse the explanation (and sent_to_slack flag) for alerts we've already processed,
    # so reruns don't repeat Gemini calls or Slack posts.
    for alert in detected:
        key = alert_key(alert)
        prior = existing_by_key.get(key)
        if prior and "explanation" in prior:
            alert["explanation"] = prior["explanation"]
        else:
            alert["explanation"] = explain_alert(alert, df)

    notify_new_alerts(detected, existing, dry_run=dry_run)

    # Merge: keep prior alerts not re-detected this run (e.g. when --latest-only
    # was used earlier), plus everything just processed.
    merged_by_key = {alert_key(a): a for a in existing}
    merged_by_key.update({alert_key(a): a for a in detected})
    merged = list(merged_by_key.values())

    save_alerts(merged)
    return detected


def main():
    parser = argparse.ArgumentParser(description="Run the marketing alert pipeline.")
    parser.add_argument("--dry-run", action="store_true", help="Detect and explain alerts, but don't post to Slack.")
    parser.add_argument("--latest-only", action="store_true", help="Only consider alerts on the most recent day.")
    args = parser.parse_args()

    detected = run(dry_run=args.dry_run, latest_only=args.latest_only)

    sent_count = sum(1 for a in detected if a.get("sent_to_slack"))
    print(f"Processed {len(detected)} alert(s) this run.")
    print(f"{sent_count} marked as sent to Slack (includes previously-sent ones skipped this run).")
    if args.dry_run:
        print("Dry run: no Slack messages were posted.")
    print(f"Saved full alert history to {ALERTS_PATH}")


if __name__ == "__main__":
    main()
