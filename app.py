"""Streamlit dashboard for the marketing alert agent.

Reads data/clients.csv (or the Google Sheet, via src/data_loader) and
alerts.json (written by src/main.py), and shows, per client, line charts
of spend/leads/visits with the days that triggered an alert marked in
red, plus a table of every alert with its AI-written explanation.
"""
import json
import os
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from data_loader import load_data  # noqa: E402

ALERTS_PATH = Path(__file__).resolve().parent / "alerts.json"

st.set_page_config(page_title="Marketing Alert Dashboard", layout="wide")


@st.cache_data
def get_data() -> pd.DataFrame:
    return load_data()


def get_alerts() -> list[dict]:
    if not ALERTS_PATH.exists():
        return []
    with open(ALERTS_PATH) as f:
        return json.load(f)


def metric_chart(df_client: pd.DataFrame, alert_dates: list[str], column: str, title: str) -> go.Figure:
    """Line chart of one metric, with alert days marked as red dots on the line."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df_client["date"], y=df_client[column], mode="lines", name=title, line=dict(width=2)))

    if alert_dates:
        marked = df_client[df_client["date"].isin(pd.to_datetime(alert_dates))]
        fig.add_trace(
            go.Scatter(
                x=marked["date"],
                y=marked[column],
                mode="markers",
                name="Alert day",
                marker=dict(color="crimson", size=10, symbol="circle", line=dict(width=1, color="white")),
            )
        )

    fig.update_layout(
        title=title,
        height=280,
        margin=dict(l=10, r=10, t=40, b=10),
        showlegend=False,
    )
    return fig


def format_alerts_table(alerts_client: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(alerts_client).sort_values("date", ascending=False).reset_index(drop=True)
    df["rule"] = df["rule"].str.replace("_", " ").str.title()
    df["pct_change"] = df["pct_change"].apply(lambda p: "n/a" if p in (float("inf"), float("-inf")) else f"{p:+.0%}")
    df["sent_to_slack"] = df["sent_to_slack"].map({True: "✅ sent", False: "pending"})
    return df.rename(
        columns={
            "date": "Date",
            "rule": "Rule",
            "actual": "Actual",
            "expected": "Expected",
            "pct_change": "% Change",
            "explanation": "Explanation",
            "sent_to_slack": "Slack",
        }
    )[["Date", "Rule", "Actual", "Expected", "% Change", "Explanation", "Slack"]]


def main():
    st.title("📊 Marketing Alert Dashboard")
    st.caption("Daily spend, leads and website visits per client, with anomaly days flagged by the detector.")

    data = get_data()
    alerts = get_alerts()

    clients = sorted(data["client"].unique())
    selected_client = st.sidebar.selectbox("Client", clients)
    st.sidebar.metric("Total alerts (all clients)", len(alerts))

    df_client = data[data["client"] == selected_client].sort_values("date")
    alerts_client = [a for a in alerts if a["client"] == selected_client]
    alert_dates = sorted({a["date"] for a in alerts_client})

    st.header(selected_client)
    c1, c2, c3 = st.columns(3)
    c1.metric("Days monitored", len(df_client))
    c2.metric("Alert days", len(alert_dates))
    c3.metric("Total alerts", len(alerts_client))

    col1, col2, col3 = st.columns(3)
    with col1:
        st.plotly_chart(metric_chart(df_client, alert_dates, "ad_spend", "Ad Spend ($)"), use_container_width=True)
    with col2:
        st.plotly_chart(metric_chart(df_client, alert_dates, "leads", "Leads"), use_container_width=True)
    with col3:
        st.plotly_chart(metric_chart(df_client, alert_dates, "website_visits", "Website Visits"), use_container_width=True)

    st.subheader("Alerts")
    if not alerts_client:
        st.info("No alerts for this client.")
    else:
        st.dataframe(format_alerts_table(alerts_client), use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
