"""Calls Gemini to explain each detected alert in plain English.

For each alert we send the alert itself plus the client's last 7 days
of spend/leads/visits, and ask for a short explanation plus 1-2 fixes.
Falls back to a canned message if the call fails for any reason
(missing key, network error, bad response, etc) so the pipeline never
breaks just because the AI call did.
"""
import os
import time

import pandas as pd
from dotenv import load_dotenv

load_dotenv()

MODEL_NAME = "gemini-3.5-flash-lite"  # gemini-2.5-flash was requested but is deprecated for this API key
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 5  # doubled on each retry; covers free-tier per-minute rate limits

FALLBACK_EXPLANATION = (
    "We couldn't generate an AI explanation for this alert right now. "
    "Please review the numbers above and check with the account manager "
    "for recent changes to campaigns, budgets, or the site."
)

PROMPT_TEMPLATE = """You are explaining a marketing performance alert to a small business owner who is not a marketer.

Alert:
- Client: {client}
- Date: {date}
- Rule triggered: {rule}
- Actual value: {actual}
- Expected (baseline) value: {expected}
- Percent change vs baseline: {pct_change}

Here is this client's data for the last 7 days (most recent last):
{recent_data}

Write:
1. A plain-English explanation of what changed, in exactly 2 sentences. No marketing jargon - write for someone with no marketing background.
2. 1-2 concrete, specific suggested fixes, as a short bullet list.

Keep the whole response under 120 words. Interpret the numbers, don't just restate them.
"""


def _format_recent_data(df: pd.DataFrame, client: str, as_of_date: str, days: int = 7) -> str:
    """Returns the client's last `days` days of data up to and including as_of_date, as text lines."""
    client_df = df[df["client"] == client].sort_values("date")
    as_of = pd.to_datetime(as_of_date)
    recent = client_df[client_df["date"] <= as_of].tail(days)
    lines = [
        f"{row['date'].strftime('%Y-%m-%d')}: spend=${row['ad_spend']:.0f}, "
        f"leads={row['leads']:.0f}, visits={row['website_visits']:.0f}"
        for _, row in recent.iterrows()
    ]
    return "\n".join(lines)


def explain_alert(alert: dict, df: pd.DataFrame) -> str:
    """Returns a plain-English explanation + suggested fixes for one alert, or a fallback message."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return FALLBACK_EXPLANATION

    from google import genai

    client = genai.Client(api_key=api_key)
    prompt = PROMPT_TEMPLATE.format(
        client=alert["client"],
        date=alert["date"],
        rule=alert["rule"],
        actual=alert["actual"],
        expected=alert["expected"],
        pct_change=alert["pct_change"],
        recent_data=_format_recent_data(df, alert["client"], alert["date"]),
    )

    backoff = RETRY_BACKOFF_SECONDS
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
            text = (response.text or "").strip()
            return text if text else FALLBACK_EXPLANATION
        except Exception as e:
            is_rate_limited = "429" in str(e) or "503" in str(e)
            if is_rate_limited and attempt < MAX_RETRIES:
                print(f"Gemini busy for {alert['client']} {alert['date']} {alert['rule']}, retrying in {backoff}s...")
                time.sleep(backoff)
                backoff *= 2
                continue
            print(f"Gemini explanation failed for {alert['client']} {alert['date']} {alert['rule']}: {e}")
            return FALLBACK_EXPLANATION


def explain_alerts(alerts: list[dict], df: pd.DataFrame) -> list[dict]:
    """Adds an 'explanation' field to each alert dict in place, and returns the list."""
    for alert in alerts:
        alert["explanation"] = explain_alert(alert, df)
    return alerts


if __name__ == "__main__":
    from data_loader import load_data
    from detector import detect_anomalies

    data = load_data()
    found = detect_anomalies(data)
    for alert in found[:2]:  # smoke test on just the first 2 alerts
        alert["explanation"] = explain_alert(alert, data)
        print(alert)
        print("---")
