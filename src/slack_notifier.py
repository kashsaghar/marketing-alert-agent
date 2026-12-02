"""Posts alerts to a Slack incoming webhook.

Dedupe works off alerts.json: every alert that has already been posted
is marked sent_to_slack=True there, keyed by (client, date, rule). On a
rerun, main.py passes in the alerts it just detected/explained plus the
previously-saved alerts; this module only posts the ones that are new.
"""
import os

import requests
from dotenv import load_dotenv

load_dotenv()


def alert_key(alert: dict) -> str:
    return f"{alert['client']}|{alert['date']}|{alert['rule']}"


def already_sent_keys(existing_alerts: list[dict]) -> set[str]:
    """Keys of alerts that were already posted to Slack in a previous run."""
    return {alert_key(a) for a in existing_alerts if a.get("sent_to_slack")}


def _format_pct(pct_change: float) -> str:
    if pct_change in (float("inf"), float("-inf")):
        return "n/a"
    return f"{pct_change:+.0%}"


def format_message(alert: dict) -> dict:
    """Builds the Slack webhook JSON payload for one alert."""
    text = (
        f"*Marketing Alert: {alert['client']}*\n"
        f"*Date:* {alert['date']}\n"
        f"*What changed:* `{alert['rule']}` — actual {alert['actual']}, "
        f"expected {alert['expected']} ({_format_pct(alert['pct_change'])})\n"
        f"*Explanation:* {alert.get('explanation', 'No explanation available.')}"
    )
    return {"text": text}


def post_to_slack(alert: dict, webhook_url: str | None = None) -> bool:
    """Sends one alert to the Slack webhook. Returns True on success."""
    webhook_url = webhook_url or os.getenv("SLACK_WEBHOOK_URL")
    if not webhook_url:
        print("SLACK_WEBHOOK_URL not set; skipping Slack post.")
        return False
    try:
        resp = requests.post(webhook_url, json=format_message(alert), timeout=10)
        resp.raise_for_status()
        return True
    except Exception as e:
        print(f"Failed to post alert to Slack for {alert['client']} {alert['date']} {alert['rule']}: {e}")
        return False


def notify_new_alerts(alerts: list[dict], existing_alerts: list[dict], dry_run: bool = False) -> list[dict]:
    """Posts every alert not already marked sent, setting sent_to_slack on each in place.

    In dry_run mode nothing is posted and unsent alerts are left marked False, so a
    later real run will still send them.
    """
    sent_keys = already_sent_keys(existing_alerts)
    for alert in alerts:
        if alert_key(alert) in sent_keys:
            alert["sent_to_slack"] = True
        elif dry_run:
            alert.setdefault("sent_to_slack", False)
        else:
            alert["sent_to_slack"] = post_to_slack(alert)
    return alerts
